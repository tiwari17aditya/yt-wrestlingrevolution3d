"""Automated AI Voice Commentary Engine for Wrestling Revolution gameplay videos.

Provides high-engagement spoken commentary walkthrough personas (Casual, Energetic, Tactical)
synthesized via edge-tts neural voices, timeline audio positioning, broadcast-standard
audio normalization, and sidechain BGM ducking.
"""

import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import wave
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts

from src.exceptions import CommentaryError, AudioProcessingError
from src.logging_config import get_logger

logger = get_logger(component="CommentaryEngine")


class CommentaryPersona(str, Enum):
    """Available commentary personas and presentation styles."""
    CASUAL = "casual"         # Warm, conversational, friendly gameplay walkthrough (Style 2 - Recommended)
    SOFT = "soft"             # Soft-spoken, calm, relaxing survival companion (Gentle & Soothing)
    ENERGETIC = "energetic"   # High-excitement, hype gamer, fast reactions (Style 1)
    TACTICAL = "tactical"     # Pro-survival strategist, game mechanics & raid tips (Style 3)


@dataclass
class PersonaConfig:
    """Voice configuration settings for a specific commentary persona."""
    persona: CommentaryPersona
    voice: str
    rate: str
    pitch: str
    volume: str
    description: str


# Expressive V2 Multilingual / Conversational Neural profiles (human prosody, zero robotic pitch shift)
PERSONA_PROFILES: Dict[CommentaryPersona, PersonaConfig] = {
    CommentaryPersona.CASUAL: PersonaConfig(
        persona=CommentaryPersona.CASUAL,
        voice="en-US-BrianMultilingualNeural",
        rate="+0%",
        pitch="+0Hz",
        volume="+0%",
        description="Warm, approachable human gaming companion with natural conversational cadence.",
    ),
    CommentaryPersona.SOFT: PersonaConfig(
        persona=CommentaryPersona.SOFT,
        voice="en-US-AndrewMultilingualNeural",
        rate="-3%",
        pitch="+0Hz",
        volume="-2%",
        description="Calm, soothing, relaxed human survival companion with gentle pacing.",
    ),
    CommentaryPersona.ENERGETIC: PersonaConfig(
        persona=CommentaryPersona.ENERGETIC,
        voice="en-US-AndrewMultilingualNeural",
        rate="+5%",
        pitch="+1Hz",
        volume="+0%",
        description="Upbeat, expressive human creator reaction cadence without shrill distortion.",
    ),
    CommentaryPersona.TACTICAL: PersonaConfig(
        persona=CommentaryPersona.TACTICAL,
        voice="en-US-AndrewMultilingualNeural",
        rate="-1%",
        pitch="-1Hz",
        volume="+0%",
        description="Grounded, confident survival strategist explaining mechanics naturally.",
    ),
}

# Regional high-fidelity neural voices for global multi-language audio dubbing
REGIONAL_VOICE_MAP: Dict[str, Dict[str, str]] = {
    "de": {
        "voice": "de-DE-KillianNeural",
        "name": "German",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
    },
    "es": {
        "voice": "es-ES-AlvaroNeural",
        "name": "Spanish",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
    },
    "ru": {
        "voice": "ru-RU-SvetlanaNeural",
        "name": "Russian",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
    },
    "fr": {
        "voice": "fr-FR-HenriNeural",
        "name": "French",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
    },
    "hi": {
        "voice": os.getenv("REGIONAL_HINGLISH_VOICE", "en-IN-PrabhatNeural"),
        "name": "Hindi / Hinglish",
        "rate": os.getenv("REGIONAL_HINGLISH_RATE", "+2%"),
        "pitch": os.getenv("REGIONAL_HINGLISH_PITCH", "+0Hz"),
        "volume": "+0%",
    },
    "en": {
        "voice": "en-US-BrianMultilingualNeural",
        "name": "English",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
    },
}


@dataclass
class CommentaryCue:
    """Represents a timed commentary dialogue entry with optional word-level boundaries."""
    start_time: float
    text: str
    style: CommentaryPersona = CommentaryPersona.CASUAL
    duration: float = 0.0
    audio_path: Optional[Path] = None
    topic: str = ""  # Short chapter heading for YouTube description
    word_timings: List[Dict[str, Any]] = field(default_factory=list)


# Comprehensive pool of procedural commentary dialogue for Wrestling Revolution
PROCEDURAL_CASUAL_TOPICS = [
    {
        "category": "grapple",
        "topic": "Grapple Control & Timing",
        "text": "The biggest secret in Wrestling Revolution is timing your grapples cleanly. If you mash strike buttons blindly, the AI reverses and drops you on the mat.",
    },
    {
        "category": "career",
        "topic": "Career Mode Progression",
        "text": "Looking at our career journey so far, grinding from Wrestling School up to the major federations really tests your stamina, crowd popularity, and backstage politics.",
    },
    {
        "category": "adrenaline",
        "topic": "Adrenaline Bar & Finisher Prep",
        "text": "Watch that yellow adrenaline meter closely. Once it flashes full, one clean grapple sets up our signature finisher for a decisive three-count.",
    },
    {
        "category": "weapons",
        "topic": "Steel Chair & Table Tactics",
        "text": "In no-disqualification matches, weapons turn the tide fast. Just remember that swinging a steel chair drains stamina if your opponent ducks out of the way.",
    },
    {
        "category": "top_rope",
        "topic": "Top Rope High-Flying Spots",
        "text": "Climbing the turnbuckle is always high risk, high reward. Landing a diving splash brings the crowd to their feet, though missing hurts your own health bar.",
    },
    {
        "category": "reversals",
        "topic": "Counter & Reversal Mechanics",
        "text": "Staying patient on defense pays off. Blocking heavy strikes and countering straight into a suplex swings momentum right back in our corner.",
    },
    {
        "category": "stamina",
        "topic": "Health & Stamina Management",
        "text": "Always keep an eye on your health and stamina bars. Sprinting around ringside nonstop leaves you exhausted when it is time to kick out of a pinfall.",
    },
    {
        "category": "championship",
        "topic": "Championship Belt Pursuit",
        "text": "Chasing championship gold in Wrestling Revolution takes consistency. Winning clean main events boosts your star rating and keeps title contenders lined up.",
    },
    {
        "category": "training",
        "topic": "Gym Training & Stat Upgrades",
        "text": "Never skip gym sessions between shows. Boosting Strength and Agility makes your slams hit harder and helps you escape submissions faster.",
    },
    {
        "category": "contracts",
        "topic": "Contract & Clause Negotiation",
        "text": "Contract negotiations are huge in Career Mode. Securing creative control or downside guarantees protects your paycheck and your spot on the card.",
    },
    {
        "category": "backstage",
        "topic": "Backstage Locker Room Drama",
        "text": "You always have to stay alert backstage too. Rivalries erupt right in the locker room, and an unexpected ambush before your match can cost you health.",
    },
    {
        "category": "submission",
        "topic": "Submission Hold Strategy",
        "text": "Locking in a submission hold near the center of the ring is brutal. Always watch the ropes so your opponent cannot crawl for an easy rope break.",
    },
    {
        "category": "tag_team",
        "topic": "Tag Team & Interference Awareness",
        "text": "With managers or tag partners at ringside, keeping track of who is on the apron prevents cheap distractions right before the referee counts to three.",
    },
    {
        "category": "cage",
        "topic": "Steel Cage Escape Strategy",
        "text": "In a Steel Cage match, throwing your rival into the mesh softens them up fast before you decide whether to pin them or climb over the top.",
    },
    {
        "category": "booking",
        "topic": "Match Star Rating & Crowd Pop",
        "text": "Variety keeps the crowd hyped. Mixing aerial dives, apron grapples, and dramatic near-falls pushes the match rating toward five stars.",
    },
    {
        "category": "community",
        "topic": "Community Finisher Question",
        "text": "Quick question for all wrestling fans watching: what is your all-time favorite finisher or match stipulation in Wrestling Revolution? Drop it in the comments!",
    },
]

PROCEDURAL_ENERGETIC_TOPICS = [
    {
        "category": "hype",
        "topic": "Main Event Momentum",
        "text": "Alright wrestling fans, the energy in this arena is electric! Momentum is swinging fast and nobody is backing down!",
    },
    {
        "category": "finisher",
        "topic": "Adrenaline Finisher Surge",
        "text": "Look at that adrenaline bar flashing! One more clean grapple and we are hitting the finisher right in the center of the ring!",
    },
    {
        "category": "hardcore",
        "topic": "Hardcore Ringside Chaos",
        "text": "Chairs, tables, and pure chaos at ringside! The referee can barely keep up with the pace of this brawl!",
    },
    {
        "category": "nearfall",
        "topic": "Dramatic Two-Count Kickout",
        "text": "One, two... kickout right at two and a half! What resilience! This crowd is losing their minds!",
    },
    {
        "category": "clutch",
        "topic": "Comeback Rally",
        "text": "Health is running low, but we just reversed the Irish whip and turned the whole match around!",
    },
]

PROCEDURAL_TACTICAL_TOPICS = [
    {
        "category": "tactical_rule",
        "topic": "Stamina & Pinfall Defense",
        "text": "Key match rule: conserve stamina between heavy sequences so you retain enough burst energy to kick out of late-match pinfalls.",
    },
    {
        "category": "positioning",
        "topic": "Ring Center Positioning",
        "text": "Notice the ring positioning here. Executing finishers and submissions away from the ropes eliminates rope-break escapes cleanly.",
    },
    {
        "category": "limb_damage",
        "topic": "Focused Wear-Down Strategy",
        "text": "Target the opponent consistently before going for the pin. High-risk dives should wait until their health bar drops into the red zone.",
    },
    {
        "category": "referee",
        "topic": "Referee Line-of-Sight Awareness",
        "text": "Watch the referee's position during weapon spots. In standard rules matches, a single swing in front of the ref triggers an instant disqualification.",
    },
]

# Comprehensive pool of procedural commentary dialogue in authentic conversational Hinglish (Latin / Romanized script)
PROCEDURAL_CASUAL_TOPICS_HINGLISH = [
    {
        "category": "grapple",
        "topic": "Grapple Control & Timing",
        "text": "Wrestling Revolution me sabse bada secret hai grapple timing. Agar bina soche sirf punch spam karoge toh opponent counter karke mat pe patak dega.",
    },
    {
        "category": "career",
        "topic": "Career Mode Progression",
        "text": "Career mode dekh ke mazaa aata hai yaar. Wrestling School se shuru karke bade promotions aur championship belts tak pahunchne ka grind alag hi level ka hai.",
    },
    {
        "category": "adrenaline",
        "topic": "Adrenaline Bar & Finisher Prep",
        "text": "Yellow adrenaline bar pe nazar rakho dosto. Jaise hi full flash ho, ek clean grapple karke finisher lagao aur seedha one-two-three pinfall!",
    },
    {
        "category": "weapons",
        "topic": "Steel Chair & Table Tactics",
        "text": "No-DQ match me steel chair aur tables game palat dete hain. Bas dhyan rakho, agar weapon swing miss hua toh stamina waste ho jata hai.",
    },
    {
        "category": "top_rope",
        "topic": "Top Rope High-Flying Spots",
        "text": "Turnbuckle pe chadhna hamesha high-risk aur high-reward hota hai. Diving move connect ho gaya toh crowd crazy ho jata hai!",
    },
    {
        "category": "reversals",
        "topic": "Counter & Reversal Mechanics",
        "text": "Defense me thoda patience rakhna padta hai. Heavy strike block karke turant suplex ya DDT me convert karne se momentum wapas aa jata hai.",
    },
    {
        "category": "stamina",
        "topic": "Health & Stamina Management",
        "text": "Health aur stamina dono manage karna zaroori hai. Agar ringside pe lagatar bhagte rahoge toh pinfall ke time kickout karna mushkil ho jayega.",
    },
    {
        "category": "championship",
        "topic": "Championship Belt Pursuit",
        "text": "Championship title jeetne ke liye clean main event wins zaroori hain. Jitni high match rating hogi, utna hi jaldi title shot milega.",
    },
    {
        "category": "training",
        "topic": "Gym Training & Stat Upgrades",
        "text": "Shows ke beech me gym training kabhi skip mat karo. Strength aur Agility badhane se slams zyada deadly hote hain aur submissions se jaldi chhoot sakte ho.",
    },
    {
        "category": "contracts",
        "topic": "Contract & Clause Negotiation",
        "text": "Career mode me contract negotiation bohot important hoti hai. Creative control aur achi salary mil jaye toh promotion me position safe rehti hai.",
    },
    {
        "category": "backstage",
        "topic": "Backstage Locker Room Drama",
        "text": "Backstage me bhi alert rehna padta hai bhai. Kabhi bhi koi rival locker room me attack kar sakta hai aur match se pehle health down ho sakti hai.",
    },
    {
        "category": "submission",
        "topic": "Submission Hold Strategy",
        "text": "Ring ke bilkul center me submission lock karna sabse smart move hai. Ropes se door rahoge toh opponent rope break nahi le payega.",
    },
    {
        "category": "cage",
        "topic": "Steel Cage Escape Strategy",
        "text": "Steel Cage match me opponent ko cage wall pe throw karke pehle wear down karo, phir chahe pinfall karo ya upar se climb karke bahar niklo.",
    },
    {
        "category": "community",
        "topic": "Community Finisher Question",
        "text": "Ek sawal aap sabse: Wrestling Revolution me aapka favorite finisher aur match type kaunsa hai? Comments me zaroor batana!",
    },
]

PROCEDURAL_ENERGETIC_TOPICS_HINGLISH = [
    {
        "category": "hype",
        "topic": "Main Event Momentum",
        "text": "Chalo wrestling fans, arena ka mahol bilkul garma gaya hai! Dono wrestlers full energy ke sath bhid rahe hain!",
    },
    {
        "category": "finisher",
        "topic": "Adrenaline Finisher Surge",
        "text": "Adrenaline bar full flash ho raha hai! Bas ek clean grapple aur seedha finisher lagne wala hai ring ke beech me!",
    },
    {
        "category": "hardcore",
        "topic": "Hardcore Ringside Chaos",
        "text": "Steel chairs aur tables ke sath full hardcore chaos chal raha hai! Referee bhi dekh ke hairan hai!",
    },
    {
        "category": "nearfall",
        "topic": "Dramatic Two-Count Kickout",
        "text": "One, two... aur kya zabardast kickout! Itna close near-fall dekh ke crowd bilkul pagal ho gaya hai!",
    },
    {
        "category": "clutch",
        "topic": "Comeback Rally",
        "text": "Health kam thi par kya kamaal ka reversal mara! Ek hi counter ne pura match palat diya!",
    },
]

PROCEDURAL_TACTICAL_TOPICS_HINGLISH = [
    {
        "category": "tactical_rule",
        "topic": "Stamina & Pinfall Defense",
        "text": "Golden match rule: heavy combos ke beech stamina bacha ke rakho taaki late-match pinfall pe cleanly kickout kar sako.",
    },
    {
        "category": "positioning",
        "topic": "Ring Center Positioning",
        "text": "Ring positioning dekho dosto. Finisher aur submission hamesha center me lagao taaki opponent rope break se bach na sake.",
    },
    {
        "category": "limb_damage",
        "topic": "Focused Wear-Down Strategy",
        "text": "Pin try karne se pehle opponent ki health red zone me laao. Top rope high-risk moves tabhi try karo jab wo mat pe down ho.",
    },
    {
        "category": "referee",
        "topic": "Referee Line-of-Sight Awareness",
        "text": "Standard rules match me referee ki line of sight check karna zaroori hai, warna ek chair shot pe seedha disqualification ho jayega.",
    },
]


class CommentaryEngine:
    """Orchestrates script synthesis, voice generation, timeline alignment, and audio ducking."""

    def __init__(self, temp_dir: Path = Path("temp/commentary")) -> None:
        self.temp_dir = temp_dir
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.last_cues: List[CommentaryCue] = []
        self.primary_language: str = "hi"

    def get_persona_config(
        self,
        persona: CommentaryPersona,
        language: str = "en",
        voice: Optional[str] = None,
        rate: Optional[str] = None,
        pitch: Optional[str] = None,
    ) -> PersonaConfig:
        """Retrieve voice parameters for a specific persona and language."""
        base_profile = PERSONA_PROFILES.get(persona, PERSONA_PROFILES[CommentaryPersona.CASUAL])
        target_lang = (language or "en").lower().strip()

        if target_lang in ("hi", "hinglish"):
            target_voice = voice or os.getenv("REGIONAL_HINGLISH_VOICE", "en-IN-PrabhatNeural")
            target_rate = rate or os.getenv("REGIONAL_HINGLISH_RATE", "+2%")
            target_pitch = pitch or os.getenv("REGIONAL_HINGLISH_PITCH", "+0Hz")
            return PersonaConfig(
                persona=persona,
                voice=target_voice,
                rate=target_rate,
                pitch=target_pitch,
                volume=base_profile.volume,
                description=f"Hinglish ({persona.value}) human-cadence companion voice",
            )

        return PersonaConfig(
            persona=persona,
            voice=voice or base_profile.voice,
            rate=rate or base_profile.rate,
            pitch=pitch or base_profile.pitch,
            volume=base_profile.volume,
            description=base_profile.description,
        )

    def generate_script(
        self,
        events: Optional[List[Any]] = None,
        duration: float = 900.0,
        episode_number: Optional[int] = None,
        persona: CommentaryPersona = CommentaryPersona.CASUAL,
        min_cue_interval: float = 25.0,
        language: str = "hi",
    ) -> List[CommentaryCue]:
        """Synthesizes high-engagement, domain-grounded Wrestling Revolution commentary cues matching video duration.
        
        Dynamically distributes cues across the timeline with comfortable breathing room,
        grounding dialogue in detected gameplay events or procedural wrestling commentary topics.
        Supports both English and authentic Hinglish dialogue.
        Ensures continuous, interactive commentary during entrances, menus, and ring action.
        """
        ep_label = f"Episode {episode_number}" if episode_number else "our career series"
        cues: List[CommentaryCue] = []
        is_hinglish = (language or "en").lower().strip() in ("hi", "hinglish")

        # 1. Intro Hook (starts at 2.0s)
        if is_hinglish:
            if persona == CommentaryPersona.SOFT:
                intro_text = (
                    f"Hey wrestling fans, welcome back to Wrestling Revolution. Aaj {ep_label} me hum ek relaxed pace me "
                    "apna career card check karenge, backstage promo handle karenge aur main event match ladenge. Shanti se ring me utarte hain."
                )
                intro_topic = "Calm Intro & Fight Card"
            elif persona == CommentaryPersona.CASUAL:
                intro_text = (
                    f"Hey wrestling fans, welcome back to Wrestling Revolution! Aaj {ep_label} me hum backstage prep karenge, "
                    "title picture me aage badhenge, aur main event me tagda showdown ladenge. Dekhte hain aaj kya hota hai!"
                )
                intro_topic = "Introduction & Match Card"
            elif persona == CommentaryPersona.ENERGETIC:
                intro_text = (
                    f"Kese ho wrestling fans! Swagat hai Wrestling Revolution ke {ep_label} me! Aaj full action hone wala hai, "
                    "heavy slams, chair shots aur championship level chaos. Chalo ring bell bajate hain!"
                )
                intro_topic = "High-Energy Intro & Main Event"
            else:  # TACTICAL
                intro_text = (
                    f"Welcome wrestling fans. Ye hai Wrestling Revolution ka {ep_label}. Aaj ka focus hai stamina control, "
                    "grapple timing aur clean pinfall positioning. Let's execute the game plan."
                )
                intro_topic = "Strategic Match Briefing"
        else:
            if persona == CommentaryPersona.SOFT:
                intro_text = (
                    f"Hey everyone, welcome back to Wrestling Revolution. This is {ep_label}, and today we're taking a relaxed, "
                    "steady pace through our career schedule, checking backstage matchups, and stepping into the ring. Let's get to it."
                )
                intro_topic = "Calm Intro & Fight Card"
            elif persona == CommentaryPersona.CASUAL:
                intro_text = (
                    f"Hey everyone, welcome back to Wrestling Revolution! In {ep_label}, we're checking our career contracts, "
                    "building momentum backstage, and stepping into a big main event matchup. Let's see how this night plays out."
                )
                intro_topic = "Introduction & Match Card"
            elif persona == CommentaryPersona.ENERGETIC:
                intro_text = (
                    f"What is up wrestling fans! Welcome back to Wrestling Revolution, {ep_label}! Today we're chasing gold, "
                    "hitting huge top rope dives, and bringing nonstop action to the squared circle. Let's ring the bell!"
                )
                intro_topic = "High-Energy Intro & Main Event"
            else:  # TACTICAL
                intro_text = (
                    f"Welcome wrestling fans. This is {ep_label} of our Wrestling Revolution strategic playthrough. "
                    "Today's focus is grapple timing, stamina conservation, and center-ring finisher execution."
                )
                intro_topic = "Strategic Match Briefing"

        cues.append(CommentaryCue(start_time=2.0, text=intro_text, style=persona, topic=intro_topic))

        # 2. Outro Hook (starts ~20-22s before end)
        outro_time = max(15.0, duration - 22.0)
        if is_hinglish:
            if persona == CommentaryPersona.SOFT:
                outro_text = (
                    "Thank you so much aaj ka relaxed Wrestling Revolution episode dekhne ke liye. Agar ye match pasand aaya toh please like karein, "
                    "channel subscribe karein aur apne suggestions comments me share karein. Milte hain agle show me."
                )
            elif persona == CommentaryPersona.CASUAL:
                outro_text = (
                    "Aaj ka episode dekhne ke liye thank you so much dosto! Agar match pasand aaya toh video ko like karo, "
                    "subscribe karo daily wrestling updates ke liye, aur comments me batao aapka favorite finisher. Milte hain agle episode me!"
                )
            elif persona == CommentaryPersona.ENERGETIC:
                outro_text = (
                    "Kya dhamakedar main event tha guys! Agar maza aaya toh like thoko, daily matches ke liye subscribe karo "
                    "aur comments me batao: agla title match kiske saath hona chahiye? Catch you in the next one!"
                )
            else:  # TACTICAL
                outro_text = (
                    "Ye tha aaj ka tactical match breakdown. Aise aur Wrestling Revolution guides ke liye subscribe karein "
                    "aur apne sawal comments me drop karein. Stay sharp in the ring."
                )
        else:
            if persona == CommentaryPersona.SOFT:
                outro_text = (
                    "Thank you so much for hanging out and watching today's episode. If you enjoyed this Wrestling Revolution walkthrough, "
                    "please leave a like, subscribe to keep following our career run, and let me know your thoughts down below. See you next time."
                )
            elif persona == CommentaryPersona.CASUAL:
                outro_text = (
                    "Thanks so much for hanging out and watching today's match! If you enjoyed this episode, "
                    "please drop a thumbs up, subscribe to follow our championship chase, and comment your favorite finisher below. "
                    "Catch you all in the next one!"
                )
            elif persona == CommentaryPersona.ENERGETIC:
                outro_text = (
                    "What a main event! Drop a like if you enjoyed today's showdown, hit subscribe for daily wrestling episodes, "
                    "and let me know in the comments: who should we challenge for the title next? See you in the next one!"
                )
            else:  # TACTICAL
                outro_text = (
                    "That concludes today's tactical match breakdown. Remember to subscribe for more Wrestling Revolution guides, "
                    "and leave your questions in the comments below. Stay sharp in the ring."
                )
        outro_cue = CommentaryCue(start_time=round(outro_time, 1), text=outro_text, style=persona, topic="Episode Recap & Outro")

        # 3. Middle Dialogue Cues (continuous pacing across video timeline)
        if duration >= 45.0:
            usable_start = 25.0
            usable_end = outro_time - 20.0

            # Step 1: Collect detected gameplay events if provided
            event_cues: List[CommentaryCue] = []
            if events:
                last_ev_time = 0.0
                for ev in events:
                    ev_time = getattr(ev, "start_time", None)
                    if ev_time is None or not (usable_start <= ev_time <= usable_end):
                        continue

                    if last_ev_time > 0 and (ev_time - last_ev_time < min_cue_interval):
                        continue

                    ev_type = getattr(ev, "action_type", getattr(ev, "event_type", "nav"))
                    ev_desc = getattr(ev, "description", "")

                    cue_text, cue_topic = self._format_event_cue(ev_type, ev_desc, persona, language=language)
                    event_cues.append(
                        CommentaryCue(
                            start_time=float(ev_time),
                            text=cue_text,
                            style=persona,
                            topic=cue_topic,
                        )
                    )
                    last_ev_time = float(ev_time)

            # Combine intro, event cues, and outro to identify silence gaps
            anchor_cues = [cues[0]] + event_cues + [outro_cue]
            anchor_cues.sort(key=lambda c: c.start_time)

            # Step 2: Fill gaps continuously so roaming/free time has active strategy/advancement talk
            if is_hinglish:
                procedural_topics = (
                    PROCEDURAL_CASUAL_TOPICS_HINGLISH
                    if persona in (CommentaryPersona.CASUAL, CommentaryPersona.SOFT)
                    else PROCEDURAL_ENERGETIC_TOPICS_HINGLISH
                    if persona == CommentaryPersona.ENERGETIC
                    else PROCEDURAL_TACTICAL_TOPICS_HINGLISH
                )
            else:
                procedural_topics = (
                    PROCEDURAL_CASUAL_TOPICS
                    if persona in (CommentaryPersona.CASUAL, CommentaryPersona.SOFT)
                    else PROCEDURAL_ENERGETIC_TOPICS
                    if persona == CommentaryPersona.ENERGETIC
                    else PROCEDURAL_TACTICAL_TOPICS
                )

            final_cues: List[CommentaryCue] = [anchor_cues[0]]
            topic_idx = 0

            for i in range(len(anchor_cues) - 1):
                c_prev = anchor_cues[i]
                c_next = anchor_cues[i + 1]

                # Estimated speech duration of preceding cue (~8 seconds)
                prev_finish = c_prev.start_time + 8.0
                gap = c_next.start_time - prev_finish

                # If gap permits dialogue with natural breather, insert procedural commentary
                if gap >= (min_cue_interval + 4.0):
                    num_inserts = int(gap // (min_cue_interval + 3.0))
                    if num_inserts > 0:
                        interval = gap / (num_inserts + 1)
                        for k in range(1, num_inserts + 1):
                            insert_time = round(prev_finish + (interval * k), 1)
                            if insert_time <= usable_end:
                                item = procedural_topics[topic_idx % len(procedural_topics)]
                                topic_idx += 1
                                final_cues.append(
                                    CommentaryCue(
                                        start_time=insert_time,
                                        text=item["text"],
                                        style=persona,
                                        topic=item.get("topic", "Ring Strategy"),
                                    )
                                )

                final_cues.append(c_next)

            cues = final_cues
        else:
            cues.append(outro_cue)

        # Privacy Protection & natural spoken normalization:
        # Never read personal gamer tag aloud; normalize abbreviations so TTS sounds fluid and caption-aligned.
        for c in cues:
            if "adistar656" in c.text.lower():
                c.text = re.sub(r"(?i)\badistar656\b", "our wrestler", c.text)
            c.text = self._prepare_speech_text(c.text)

        # Sort cues strictly chronologically
        cues.sort(key=lambda c: c.start_time)
        return cues

    @staticmethod
    def _prepare_speech_text(text: str) -> str:
        """Normalizes acronyms/symbols into natural spoken words so voice and captions align 1:1."""
        cleaned = re.sub(r"\badistar656\b", "our wrestler", text or "", flags=re.IGNORECASE)
        cleaned = re.sub(r"\bWR\b", "Wrestling Revolution", cleaned)
        cleaned = re.sub(r"#(\d+)", r"Episode \1", cleaned)
        cleaned = re.sub(r"\s*&\s*", " and ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def humanize_cues_with_gemini(
        self,
        cues: List[CommentaryCue],
        language: str = "hi",
        persona: CommentaryPersona = CommentaryPersona.CASUAL,
        gemini_api_key: Optional[str] = None,
        gemini_model: str = "gemini-2.5-flash",
    ) -> List[CommentaryCue]:
        """Rewrites scripted cues into spontaneous human creator voiceover if Gemini API is configured."""
        api_key = gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        if not cues or not api_key or api_key == "your-gemini-api-key-here" or len(api_key) <= 10:
            return cues

        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            lang_label = "natural Indian Hinglish (conversational Latin/English mix)" if language in ("hi", "hinglish") else "natural conversational American English"
            raw_list = [c.text for c in cues]
            prompt = (
                f"You are a chill, relatable gaming YouTuber recording live commentary over 'Wrestling Revolution' gameplay in {lang_label}.\n"
                f"Persona style: {persona.value}.\n"
                f"Rewrite each line so it sounds 100% like an authentic human talking naturally on a microphone—never robotic or stiff.\n"
                f"Rules:\n"
                f"- Use contractions, casual flow, natural commas, and subtle pause punctuation ('...', '—').\n"
                f"- Keep all event names, episode numbers, and call-to-action intents (like/subscribe on the last line) intact.\n"
                f"- NEVER output the word 'adistar656'. Refer to the player as 'our wrestler' or 'we'.\n"
                f"- Return a strict JSON array of exact length {len(raw_list)}.\n"
                f"Input lines:\n{json.dumps(raw_list, ensure_ascii=False)}"
            )
            resp = client.models.generate_content(model=gemini_model, contents=prompt)
            raw_out = (getattr(resp, "text", "") or "").strip()
            if raw_out.startswith("```"):
                raw_out = re.sub(r"^```(?:json)?\s*", "", raw_out)
                raw_out = re.sub(r"\s*```$", "", raw_out)
            parsed = json.loads(raw_out)
            if isinstance(parsed, list) and len(parsed) == len(cues):
                for idx, rewritten in enumerate(parsed):
                    txt = self._prepare_speech_text(str(rewritten))
                    if txt:
                        cues[idx].text = txt
                logger.info(f"Polished {len(cues)} commentary cues with natural human prosody via Gemini")
        except Exception as e:
            logger.debug(f"Skipping Gemini script humanizer ({e}); using native conversational templates.")
        return cues

    def _format_event_cue(
        self,
        event_type: str,
        description: str,
        persona: CommentaryPersona,
        language: str = "en",
    ) -> Tuple[str, str]:
        """Adapts a gameplay event into natural human gamer reaction and returns (dialogue_text, topic_heading)."""
        desc_clean = description.strip() if description else "this objective"
        ev_type = (event_type or "").lower()
        is_hinglish = (language or "en").lower().strip() in ("hi", "hinglish")

        if is_hinglish:
            if persona in (CommentaryPersona.CASUAL, CommentaryPersona.SOFT):
                if any(k in ev_type for k in ["combat", "fight", "grapple", "brawl"]):
                    return (
                        f"Wait... yahan ring me action tez ho raha hai, {desc_clean}. Timing clean rakhni padegi warna counter lag sakta hai honestly.",
                        "Ring Combat & Reversals",
                    )
                elif any(k in ev_type for k in ["finisher", "pinfall", "submission"]):
                    return (
                        f"Ooh, adrenaline peak par hai... {desc_clean}! Ye move match khatam kar sakta hai yaar.",
                        "Finisher & Pinfall Attempt",
                    )
                elif any(k in ev_type for k in ["hardcore", "chair", "table", "cage", "weapon"]):
                    return (
                        f"Okay, hardcore chaos shuru ho gaya... {desc_clean}. Crowd bilkul craze ho rahi hai is spot par.",
                        "Hardcore & Stipulation Spot",
                    )
                elif any(k in ev_type for k in ["championship", "title", "belt"]):
                    return (
                        f"Title belt line par hai dosto—{desc_clean}. Yahan ek bhi galti mehengi pad sakti hai.",
                        "Championship Match Stakes",
                    )
                elif any(k in ev_type for k in ["career", "training", "contract", "gym"]):
                    return (
                        f"Backstage aur career prep dekh lete hain—{desc_clean}. Smart booking aur stats match jeetne me bohot help karte hain.",
                        "Career & Training Prep",
                    )
                else:
                    return (
                        f"Chalo, ab aage badhte hain... {desc_clean}. Crowd ka reaction dekhne layak hai.",
                        "Main Event Action",
                    )
            elif persona == CommentaryPersona.ENERGETIC:
                if any(k in ev_type for k in ["combat", "fight", "grapple", "finisher"]):
                    return (
                        f"Oh snap—kya tagda hit laga! {desc_clean}! Crowd bilkul jump kar rahi hai!",
                        "High-Intensity Ring Action",
                    )
                elif any(k in ev_type for k in ["hardcore", "chair", "table", "cage"]):
                    return (
                        f"Arre baap re, dekho ye hardcore spot: {desc_clean}! Pure ringside destruction!",
                        "Hardcore Chaos",
                    )
                else:
                    return (
                        f"Full speed se main event aage badh raha hai: {desc_clean}! Let's go!",
                        "Fast-Paced Showdown",
                    )
            else:  # TACTICAL
                return (
                    f"Alright, dhyan se dekho: {desc_clean}. Yahan ring center positioning aur stamina control sabse zyada zaroori hai.",
                    "Tactical Ring Control",
                )

        if persona in (CommentaryPersona.CASUAL, CommentaryPersona.SOFT):
            if any(k in ev_type for k in ["combat", "fight", "grapple", "brawl"]):
                return (
                    f"Okay, hold on—action is heating up right here, {desc_clean}. Let's time our grapples cleanly so we don't eat a reversal.",
                    "Ring Combat & Reversals",
                )
            elif any(k in ev_type for k in ["finisher", "pinfall", "submission"]):
                return (
                    f"Ooh, adrenaline is peaking right now... {desc_clean}. This could easily seal the three-count right here.",
                    "Finisher & Pinfall Attempt",
                )
            elif any(k in ev_type for k in ["hardcore", "chair", "table", "cage", "weapon"]):
                return (
                    f"Things just turned hardcore: {desc_clean}. The crowd is loving every second of this chaos.",
                    "Hardcore & Stipulation Spot",
                )
            elif any(k in ev_type for k in ["championship", "title", "belt"]):
                return (
                    f"Championship gold is on the line—{desc_clean}. One mistake here changes who walks out with the belt.",
                    "Championship Match Stakes",
                )
            elif any(k in ev_type for k in ["career", "training", "contract", "gym"]):
                return (
                    f"Checking in on our career prep here... {desc_clean}. Keeping our stats and contracts sharp pays off in big matches.",
                    "Career & Training Prep",
                )
            else:
                return (
                    f"Alright, moving into {desc_clean} now. Keeping an eye on stamina and crowd momentum.",
                    "Main Event Action",
                )
        elif persona == CommentaryPersona.ENERGETIC:
            if any(k in ev_type for k in ["combat", "fight", "grapple", "finisher"]):
                return (
                    f"Whoa—what an impact right there! {desc_clean}! The whole arena is shaking!",
                    "High-Intensity Ring Action",
                )
            elif any(k in ev_type for k in ["hardcore", "chair", "table", "cage"]):
                return (
                    f"Oh my goodness! Look at that hardcore spot: {desc_clean}! Pure mayhem at ringside!",
                    "Hardcore Chaos",
                )
            else:
                return (
                    f"Pushing straight into {desc_clean}—let's see who dominates this exchange!",
                    "Fast-Paced Showdown",
                )
        else:  # TACTICAL
            return (
                f"Alright, here's the play for {desc_clean}. Watch our spacing closely and don't waste weapon hits.",
                "Tactical Objective Execution",
            )

    async def _synthesize_single_cue(
        self,
        cue: CommentaryCue,
        config: PersonaConfig,
        output_path: Path,
        max_retries: int = 2,
    ) -> float:
        """Synthesizes text to an MP3 file via edge-tts capturing exact WordBoundary timings."""
        meta_path = output_path.with_suffix(".wb.jsonl")
        for attempt in range(max_retries + 1):
            try:
                communicate = edge_tts.Communicate(
                    text=cue.text,
                    voice=config.voice,
                    rate=config.rate,
                    pitch=config.pitch,
                    volume=config.volume,
                    boundary="WordBoundary",
                )
                try:
                    await asyncio.wait_for(
                        communicate.save(str(output_path), metadata_fname=str(meta_path)),
                        timeout=45.0,
                    )
                except TypeError:
                    # Compatibility fallback if a test mock overrides save() with single-arg signature
                    await asyncio.wait_for(
                        communicate.save(str(output_path)),
                        timeout=45.0,
                    )

                cue.word_timings = self._parse_word_boundaries(meta_path)
                dur = self._probe_audio_duration(output_path)
                cue.duration = dur
                cue.audio_path = output_path
                return dur
            except Exception as e:
                if attempt < max_retries:
                    logger.warning(
                        f"edge-tts attempt {attempt+1}/{max_retries+1} failed for cue: {e}. Retrying...",
                        extra_data={"text_preview": cue.text[:40]},
                    )
                    await asyncio.sleep(1.0)
                else:
                    logger.warning(
                        f"Failed to synthesize cue after {max_retries+1} attempts: {e}",
                        extra_data={
                            "operation": "synthesize_cue",
                            "component": "CommentaryEngine",
                            "root_cause": str(e),
                            "recovery_action": "Skipping failed dialogue cue; timeline will proceed seamlessly.",
                            "status": "DEGRADED",
                            "text_preview": cue.text[:50],
                        },
                    )
                    cue.audio_path = None
                    cue.duration = 0.0
                    cue.word_timings = []
                    return 0.0
            finally:
                if meta_path.exists():
                    meta_path.unlink(missing_ok=True)

    @staticmethod
    def _parse_word_boundaries(meta_path: Path) -> List[Dict[str, Any]]:
        """Parses edge-tts WordBoundary JSON-lines metadata into second-based word timings."""
        if not meta_path or not meta_path.exists():
            return []
        timings: List[Dict[str, Any]] = []
        try:
            for line in meta_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                if item.get("type") in ("WordBoundary", "SentenceBoundary"):
                    # edge-tts emits 100-nanosecond ticks -> divide by 1e7 for exact seconds
                    offset_s = round(float(item.get("offset", 0)) / 10_000_000.0, 3)
                    dur_s = round(float(item.get("duration", 0)) / 10_000_000.0, 3)
                    txt = str(item.get("text", "")).strip()
                    if txt:
                        timings.append({"text": txt, "offset": offset_s, "duration": max(0.05, dur_s)})
        except Exception as e:
            logger.debug(f"Could not parse word boundary metadata {meta_path}: {e}")
        return timings

    @staticmethod
    def align_cues_to_audio_durations(
        cues: List[CommentaryCue],
        total_duration: Optional[float] = None,
        min_gap: float = 0.5,
    ) -> List[CommentaryCue]:
        """De-overlaps cues using measured audio durations so PCM tracks and captions never collide."""
        if not cues:
            return cues
        cues.sort(key=lambda c: c.start_time)
        prev_end = 0.0
        for cue in cues:
            if cue.start_time < prev_end:
                cue.start_time = round(prev_end, 3)
            dur = cue.duration if (cue.duration and cue.duration > 0) else 0.0
            if total_duration is not None and cue.start_time + dur > total_duration:
                dur = max(0.0, round(total_duration - cue.start_time, 3))
                cue.duration = dur
            prev_end = cue.start_time + dur + (min_gap if dur > 0 else 0.0)
        return cues

    @staticmethod
    def shift_cues_and_events(
        cues: Optional[List[CommentaryCue]],
        events: Optional[List[Any]],
        offset_seconds: float,
    ) -> None:
        """Shifts cues and gameplay events forward when bumper intro or Premiere slate is prepended."""
        if offset_seconds <= 0.0:
            return
        if cues:
            for cue in cues:
                cue.start_time = round(cue.start_time + offset_seconds, 3)
        if events:
            for ev in events:
                if hasattr(ev, "start_time"):
                    ev.start_time = round(float(ev.start_time) + offset_seconds, 3)
                if hasattr(ev, "end_time"):
                    ev.end_time = round(float(ev.end_time) + offset_seconds, 3)

    @staticmethod
    def chunk_cue_to_phrases(
        cue: CommentaryCue,
        max_words: int = 8,
        max_chars: int = 56,
    ) -> List[Tuple[float, float, str]]:
        """Splits a commentary cue into phrase chunks locked to WordBoundary timestamps."""
        dur = cue.duration if (cue.duration and cue.duration > 0) else max(3.0, len(cue.text.split()) * 0.38)
        base_start = max(0.0, float(cue.start_time))

        # 1. Exact WordBoundary-locked chunking when telemetry exists
        w_timings = getattr(cue, "word_timings", None) or []
        if w_timings:
            phrases: List[Tuple[float, float, str]] = []
            buf: List[Dict[str, Any]] = []
            cur_len = 0
            for wt in w_timings:
                word = str(wt.get("text", "")).strip()
                if not word:
                    continue
                next_len = cur_len + len(word) + (1 if buf else 0)
                if buf and (len(buf) >= max_words or next_len > max_chars):
                    p_start = round(base_start + float(buf[0]["offset"]), 3)
                    last_end = float(buf[-1]["offset"]) + float(buf[-1]["duration"])
                    # Bridge neatly up to the start of next word to avoid flicker
                    p_end = round(base_start + max(last_end, float(wt["offset"])), 3)
                    phrases.append((p_start, p_end, " ".join(x["text"] for x in buf)))
                    buf = [wt]
                    cur_len = len(word)
                else:
                    buf.append(wt)
                    cur_len = next_len
            if buf:
                p_start = round(base_start + float(buf[0]["offset"]), 3)
                last_end = max(float(buf[-1]["offset"]) + float(buf[-1]["duration"]), dur)
                p_end = round(base_start + min(last_end, dur + 0.15), 3)
                phrases.append((p_start, max(p_start + 0.25, p_end), " ".join(x["text"] for x in buf)))
            if phrases:
                return phrases

        # 2. Clean proportional fallback when word timings are absent (e.g. offline unit mocks)
        words = cue.text.split()
        if len(words) <= max_words and len(cue.text) <= max_chars:
            return [(round(base_start, 3), round(base_start + dur, 3), cue.text)]

        chunks: List[List[str]] = []
        cur: List[str] = []
        for w in words:
            cand = " ".join(cur + [w])
            if cur and (len(cur) >= max_words or len(cand) > max_chars):
                chunks.append(cur)
                cur = [w]
            else:
                cur.append(w)
        if cur:
            chunks.append(cur)

        total_words = max(1, sum(len(c) for c in chunks))
        cursor = base_start
        fallback_phrases: List[Tuple[float, float, str]] = []
        for ch in chunks:
            slice_dur = dur * (len(ch) / float(total_words))
            fallback_phrases.append((round(cursor, 3), round(cursor + slice_dur, 3), " ".join(ch)))
            cursor += slice_dur
        return fallback_phrases

    def _probe_audio_duration(self, audio_path: Path) -> float:
        """Extracts exact audio duration in seconds using ffprobe."""
        cmd = [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(res.stdout.strip())
        except Exception as e:
            logger.warning(f"Could not probe audio duration for {audio_path}: {e}")
            return 3.0

    async def synthesize_all_cues_async(
        self,
        cues: List[CommentaryCue],
        persona: CommentaryPersona = CommentaryPersona.CASUAL,
        language: str = "en",
        voice: Optional[str] = None,
        rate: Optional[str] = None,
        pitch: Optional[str] = None,
    ) -> List[CommentaryCue]:
        """Asynchronously synthesizes all commentary audio cues."""
        config = self.get_persona_config(persona, language=language, voice=voice, rate=rate, pitch=pitch)
        for idx, cue in enumerate(cues):
            cue_file = self.temp_dir / f"cue_{language}_{persona.value}_{idx:03d}.mp3"
            dur = await self._synthesize_single_cue(cue, config, cue_file)
            if dur > 0.0:
                logger.info(
                    f"Generated {language.upper()} {persona.value} commentary cue #{idx+1} ({dur:.2f}s) at offset {cue.start_time:.1f}s"
                )
        return cues

    def synthesize_all_cues(
        self,
        cues: List[CommentaryCue],
        persona: CommentaryPersona = CommentaryPersona.CASUAL,
        language: str = "en",
        voice: Optional[str] = None,
        rate: Optional[str] = None,
        pitch: Optional[str] = None,
    ) -> List[CommentaryCue]:
        """Synchronous wrapper for synthesize_all_cues_async."""
        return asyncio.run(
            self.synthesize_all_cues_async(
                cues=cues,
                persona=persona,
                language=language,
                voice=voice,
                rate=rate,
                pitch=pitch,
            )
        )

    def build_timeline_commentary_track(
        self,
        cues: List[CommentaryCue],
        total_duration: float,
        output_path: Path,
        sample_rate: int = 44100,
    ) -> Path:
        """Assembles all timed commentary cues into a continuous master audio track with exact silence gaps."""
        output_path.parent.mkdir(parents=True, exist_ok=True)

        valid_cues = [c for c in cues if c.audio_path and c.audio_path.exists()]
        if not valid_cues:
            raise CommentaryError(
                operation="build_timeline_commentary_track",
                root_cause="No synthesized audio cues available to assemble master track.",
                recovery_action="Check edge-tts network connection or synthesis logs.",
                file_path=str(output_path),
            )

        # Convert each MP3 cue to 44100Hz mono WAV
        wav_cues: List[Tuple[float, Path, float]] = []
        for idx, cue in enumerate(valid_cues):
            wav_path = self.temp_dir / f"cue_{idx:03d}.wav"
            cmd = [
                "ffmpeg", "-y",
                "-i", str(cue.audio_path),
                "-ar", str(sample_rate),
                "-ac", "1",
                str(wav_path),
            ]
            try:
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                dur = self._probe_audio_duration(wav_path)
                wav_cues.append((cue.start_time, wav_path, dur))
            except Exception as fe:
                logger.warning(f"Failed to transcode cue #{idx} to WAV: {fe}")
                continue

        if not wav_cues:
            raise CommentaryError(
                operation="build_timeline_commentary_track",
                root_cause="All cue WAV transcodes failed.",
                file_path=str(output_path),
            )

        # Build full master timeline using Python standard wave module
        total_samples = int(total_duration * sample_rate)
        master_pcm = bytearray(total_samples * 2)  # 16-bit mono = 2 bytes per sample

        for start_t, wav_p, dur in wav_cues:
            start_sample = int(start_t * sample_rate)
            if start_sample >= total_samples:
                continue

            try:
                with wave.open(str(wav_p), "rb") as wf:
                    cue_pcm = wf.readframes(wf.getnframes())

                end_sample = min(total_samples, start_sample + len(cue_pcm) // 2)
                bytes_to_copy = (end_sample - start_sample) * 2
                master_pcm[start_sample * 2 : start_sample * 2 + bytes_to_copy] = cue_pcm[:bytes_to_copy]
            except Exception as we:
                logger.warning(f"Error reading PCM from {wav_p}: {we}")
                continue

        master_wav = self.temp_dir / "master_commentary.wav"
        with wave.open(str(master_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(master_pcm)

        # Encode master to high-quality AAC/M4A
        encode_cmd = [
            "ffmpeg", "-y",
            "-i", str(master_wav),
            "-c:a", "aac",
            "-b:a", "192k",
            str(output_path),
        ]
        subprocess.run(encode_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        logger.info(f"Master commentary audio track assembled: {output_path} ({total_duration:.1f}s)")
        return output_path

    def mix_commentary_with_bgm(
        self,
        commentary_audio: Path,
        bgm_audio: Path,
        output_audio_path: Path,
        raw_game_audio: Optional[Path] = None,
        ducking_ratio: float = 3.5,
        voice_volume_boost_db: str = "+1dB",
        bgm_volume_db: str = "-22dB",
        duration: Optional[float] = None,
    ) -> Path:
        """Applies gentle acoustic EQ, loudness normalization, and dynamic sidechain compression for soft, warm voice."""
        output_audio_path.parent.mkdir(parents=True, exist_ok=True)

        # Studio human vocal EQ: subtle chest warmth + presence clarity while preserving vocal air up to 13.5kHz
        soft_voice_filter = (
            f"highpass=f=85,lowpass=f=13500,"
            f"equalizer=f=190:t=q:w=1.1:g=1.5,"
            f"equalizer=f=4500:t=q:w=1.2:g=1.2,"
            f"volume={voice_volume_boost_db},loudnorm=I=-16:TP=-1.5:LRA=11"
        )

        audio_codec = "libmp3lame" if output_audio_path.suffix.lower() == ".mp3" else "aac"
        if raw_game_audio and raw_game_audio.exists():
            filtergraph = (
                f"[1:a]{soft_voice_filter},asplit=2[voice_sc][voice_mix];"
                f"[0:a]volume={bgm_volume_db}[bg_soft];"
                f"[bg_soft][voice_sc]sidechaincompress=threshold=0.02:ratio={ducking_ratio}:attack=100:release=700[bg_ducked];"
                f"[2:a]volume=-22dB[game_low];"
                f"[bg_ducked][voice_mix][game_low]amix=inputs=3:normalize=0:duration=first:dropout_transition=2,aformat=sample_rates=44100:channel_layouts=stereo[aout]"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", str(bgm_audio),
                "-i", str(commentary_audio),
                "-i", str(raw_game_audio),
                "-filter_complex", filtergraph,
                "-map", "[aout]",
                "-c:a", audio_codec,
                "-b:a", "256k",
            ]
        else:
            filtergraph = (
                f"[1:a]{soft_voice_filter},asplit=2[voice_sc][voice_mix];"
                f"[0:a]volume={bgm_volume_db}[bg_soft];"
                f"[bg_soft][voice_sc]sidechaincompress=threshold=0.02:ratio={ducking_ratio}:attack=100:release=700[bg_ducked];"
                f"[bg_ducked][voice_mix]amix=inputs=2:normalize=0:duration=first:dropout_transition=2,aformat=sample_rates=44100:channel_layouts=stereo[aout]"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", str(bgm_audio),
                "-i", str(commentary_audio),
                "-filter_complex", filtergraph,
                "-map", "[aout]",
                "-c:a", audio_codec,
                "-b:a", "256k",
            ]

        if duration:
            cmd.extend(["-t", str(duration)])
        cmd.append(str(output_audio_path))

        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        logger.info(f"Commentary mixed with ducked BGM successfully: {output_audio_path}")
        return output_audio_path

    def normalize_pure_voice_track(
        self,
        raw_voice_audio: Path,
        output_audio_path: Path,
        volume_boost_db: str = "+1dB",
    ) -> Path:
        """Applies warm acoustic EQ and loudness normalization (-16 LUFS) to pure spoken audio."""
        output_audio_path.parent.mkdir(parents=True, exist_ok=True)
        soft_voice_filter = (
            f"highpass=f=85,lowpass=f=13500,"
            f"equalizer=f=190:t=q:w=1.1:g=1.5,"
            f"equalizer=f=4500:t=q:w=1.2:g=1.2,"
            f"volume={volume_boost_db},loudnorm=I=-16:TP=-1.5:LRA=11,"
            f"aformat=sample_rates=44100:channel_layouts=stereo"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_voice_audio),
            "-filter:a", soft_voice_filter,
            "-c:a", "libmp3lame" if output_audio_path.suffix.lower() == ".mp3" else "aac",
            "-b:a", "192k",
            str(output_audio_path),
        ]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            logger.info(f"Normalized pure voice commentary track: {output_audio_path}")
            return output_audio_path
        except Exception as e:
            logger.warning(f"Loudnorm failed ({e}); falling back to copying raw commentary track.")
            shutil.copy2(str(raw_voice_audio), str(output_audio_path))
            return output_audio_path

    def generate_subtitles(
        self,
        cues: List[CommentaryCue],
        output_path: Path,
        events: Optional[List[Any]] = None,
    ) -> Path:
        """Generates synchronized ASS subtitles and closed-caption SRT files for commentary dialogue.

        Renders stylish, highly readable subtitles for spoken gameplay walkthrough cues
        along with unobtrusive action badges for game events at 1920x1080 canvas resolution.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        ass_header = (
            "[Script Info]\n"
            "Title: Wrestling Revolution Spoken Commentary Subtitles\n"
            "ScriptType: v4.00+\n"
            "PlayResX: 1920\n"
            "PlayResY: 1080\n"
            "ScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Commentary,Arial,42,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,3.0,1.5,2,80,80,48,1\n"
            "Style: ActionBadge,Arial,32,&H0000E5FF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,2.0,1.0,8,40,40,32,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )

        def format_ass_time(seconds: float) -> str:
            hrs = int(seconds // 3600)
            mins = int((seconds % 3600) // 60)
            secs = seconds % 60
            return f"{hrs:01d}:{mins:02d}:{secs:05.2f}"

        def format_srt_time(seconds: float) -> str:
            hrs = int(seconds // 3600)
            mins = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            millis = int(round((seconds - int(seconds)) * 1000))
            return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

        ass_lines = [ass_header]
        srt_entries: List[str] = []
        srt_idx = 1

        # 1. Spoken commentary dialogue cues (phrase-chunked using WordBoundary timings)
        for cue in cues:
            phrases = self.chunk_cue_to_phrases(cue, max_words=10, max_chars=72)
            for start_t, end_t, phrase_txt in phrases:
                start_ass = format_ass_time(start_t)
                end_ass = format_ass_time(end_t)
                ass_lines.append(f"Dialogue: 1,{start_ass},{end_ass},Commentary,,0,0,0,,{{\\fad(120,120)}}{phrase_txt}\n")

                start_srt = format_srt_time(start_t)
                end_srt = format_srt_time(end_t)
                srt_entries.append(f"{srt_idx}\n{start_srt} --> {end_srt}\n{phrase_txt}\n\n")
                srt_idx += 1

        # 2. Gameplay event badges (if present and distinct)
        if events:
            for ev in events:
                ev_start = getattr(ev, "start_time", 0.0)
                ev_end = getattr(ev, "end_time", ev_start + 1.2)
                ev_desc = getattr(ev, "description", "")
                if ev_desc:
                    start_ass = format_ass_time(ev_start)
                    end_ass = format_ass_time(ev_end)
                    ass_lines.append(f"Dialogue: 0,{start_ass},{end_ass},ActionBadge,,0,0,0,,{{\\fad(150,150)}}{ev_desc}\n")

        # Write ASS file
        with open(output_path, "w", encoding="utf-8") as f:
            f.writelines(ass_lines)

        # Write SRT file alongside
        srt_path = output_path.with_suffix(".srt")
        try:
            with open(srt_path, "w", encoding="utf-8") as f:
                f.writelines(srt_entries)
        except Exception as e:
            logger.warning(f"Could not write SRT closed captions: {e}")

        logger.info(f"Generated {len(cues)} commentary subtitle lines at: {output_path}")
        return output_path

    def generate_commentary_track(
        self,
        duration: float,
        output_path: Path,
        events: Optional[List[Any]] = None,
        episode_number: Optional[int] = None,
        persona: CommentaryPersona = CommentaryPersona.CASUAL,
        include_bgm: bool = True,
        bgm_audio: Optional[Path] = None,
        volume_boost_db: str = "+1dB",
        bgm_volume_db: str = "-22dB",
        ducking_ratio: float = 3.5,
        min_cue_interval: float = 25.0,
        raw_game_audio: Optional[Path] = None,
        language: str = "hi",
        voice: Optional[str] = None,
        rate: Optional[str] = None,
        pitch: Optional[str] = None,
    ) -> Path:
        """One-stop workflow: Generates script, synthesizes neural voice, and produces final master audio track."""
        try:
            self.primary_language = language
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # 1. Script generation (+ optional Gemini human prosody polish)
            cues = self.generate_script(
                events=events,
                duration=duration,
                episode_number=episode_number,
                persona=persona,
                min_cue_interval=min_cue_interval,
                language=language,
            )
            cues = self.humanize_cues_with_gemini(cues=cues, language=language, persona=persona)
            logger.info(
                f"Generated {len(cues)} commentary cues ({language.upper()}) for duration {duration:.1f}s ({persona.value})"
            )

            # 2. Synthesis (with WordBoundary capture) & exact non-overlapping duration alignment
            self.synthesize_all_cues(
                cues,
                persona=persona,
                language=language,
                voice=voice,
                rate=rate,
                pitch=pitch,
            )
            self.align_cues_to_audio_durations(cues=cues, total_duration=duration, min_gap=0.5)

            # 3. Synchronized subtitles generation (.ass and .srt)
            self.last_cues = cues
            try:
                sub_path = output_path.with_suffix(".ass")
                self.generate_subtitles(cues=cues, output_path=sub_path, events=events)
                logger.info(f"Generated synchronized commentary subtitles: {sub_path}")
            except Exception as se:
                logger.warning(f"Commentary subtitle generation degraded: {se}")

            # 4. Timeline assembly
            raw_voice_path = self.temp_dir / f"timeline_voice_{output_path.stem}.m4a"
            self.build_timeline_commentary_track(
                cues=cues,
                total_duration=duration,
                output_path=raw_voice_path,
            )

            # 5. Mix or Pure Voice
            if include_bgm and bgm_audio and bgm_audio.exists():
                logger.info(f"Mixing commentary with background music loop ({bgm_volume_db}) via sidechain ducking (ratio {ducking_ratio})...")
                return self.mix_commentary_with_bgm(
                    commentary_audio=raw_voice_path,
                    bgm_audio=bgm_audio,
                    output_audio_path=output_path,
                    raw_game_audio=raw_game_audio,
                    voice_volume_boost_db=volume_boost_db,
                    bgm_volume_db=bgm_volume_db,
                    ducking_ratio=ducking_ratio,
                    duration=duration,
                )
            else:
                logger.info("Normalizing pure voice commentary track (Zero added BGM)...")
                return self.normalize_pure_voice_track(
                    raw_voice_audio=raw_voice_path,
                    output_audio_path=output_path,
                    volume_boost_db=volume_boost_db,
                )

        except CommentaryError:
            raise
        except Exception as e:
            raise CommentaryError(
                operation="generate_commentary_track",
                root_cause=str(e),
                recovery_action="Fallback to standard background music loop.",
                file_path=str(output_path),
            )

    def render_commentary_video(
        self,
        video_input: Path,
        mixed_audio_input: Path,
        output_video_path: Path,
        duration: Optional[float] = None,
    ) -> Path:
        """Muxes the final mixed commentary audio with gameplay video."""
        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_input),
            "-i", str(mixed_audio_input),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
        ]
        if duration:
            cmd.extend(["-t", str(duration)])
        cmd.append(str(output_video_path))

        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        logger.info(f"Rendered final commentary video: {output_video_path}")
        return output_video_path

    def translate_cues(
        self,
        cues: List[CommentaryCue],
        target_lang: str,
        gemini_api_key: Optional[str] = None,
        gemini_model: str = "gemini-2.5-flash",
    ) -> List[CommentaryCue]:
        """Translates a list of commentary cues into a target regional language.

        Uses Gemini AI when an API key is available for authentic gaming idioms;
        falls back gracefully to offline deterministic gaming dictionary replacement.
        """
        target_clean = (target_lang or "en").lower().strip()
        current_primary = getattr(self, "primary_language", "hi")
        if not cues or target_clean == current_primary:
            return [
                CommentaryCue(
                    start_time=c.start_time,
                    text=c.text,
                    style=c.style,
                    duration=c.duration,
                    topic=c.topic,
                )
                for c in cues
            ]

        # 1. Attempt high-fidelity Gemini translation if configured
        api_key = gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        if api_key and api_key != "your-gemini-api-key-here" and len(api_key) > 10:
            try:
                from google import genai
                client = genai.Client(api_key=api_key)

                lang_names = {
                    "de": "German (Deutsch)",
                    "es": "Spanish (Español)",
                    "ru": "Russian (Русский)",
                    "fr": "French (Français)",
                    "en": "English",
                    "hi": "Hindi / Hinglish",
                }
                target_name = lang_names.get(target_lang, target_lang)

                texts_to_translate = [c.text for c in cues]
                prompt = (
                    f"You are a professional video game localization and dubbing director for 'Wrestling Revolution'.\n"
                    f"Translate the following spoken walkthrough commentary dialogue cues into {target_name}.\n"
                    f"Requirements:\n"
                    f"- Keep the tone natural, conversational, friendly, and engaging.\n"
                    f"- Maintain authentic pro wrestling gamer terminology (e.g., suplex, finisher, pinfall, steel cage, turnbuckle, championship belt, etc.).\n"
                    f"- Return a strict JSON array of translated strings with the exact same number of items ({len(texts_to_translate)} items):\n"
                    f"[\"translated cue 1\", \"translated cue 2\", ...]\n"
                    f"Original cues:\n"
                    f"{json.dumps(texts_to_translate, ensure_ascii=False)}"
                )

                response = client.models.generate_content(
                    model=gemini_model,
                    contents=prompt,
                )
                raw_text = response.text.strip()
                if raw_text.startswith("```"):
                    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                    raw_text = re.sub(r"\s*```$", "", raw_text)

                translated_texts = json.loads(raw_text)
                if isinstance(translated_texts, list) and len(translated_texts) == len(cues):
                    logger.info(f"Successfully translated {len(cues)} commentary cues to {target_name} via Gemini AI")
                    return [
                        CommentaryCue(
                            start_time=c.start_time,
                            text=str(translated_texts[idx]),
                            style=c.style,
                            duration=c.duration,
                            topic=c.topic,
                        )
                        for idx, c in enumerate(cues)
                    ]
            except Exception as e:
                logger.warning(
                    f"Gemini translation to {target_lang} degraded: {e}. Falling back to deterministic dictionary localization."
                )

        # 2. Resilient Fallback: Deterministic vocabulary replacement & contextual phrasing
        from src.publisher.localization import MetadataLocalizer
        localizer = MetadataLocalizer()

        translated_cues: List[CommentaryCue] = []
        for c in cues:
            localized_text = localizer.localize_text(c.text, target_lang)
            translated_cues.append(
                CommentaryCue(
                    start_time=c.start_time,
                    text=localized_text,
                    style=c.style,
                    duration=c.duration,
                    topic=c.topic,
                )
            )

        logger.info(
            f"Generated deterministic localized commentary cues for {target_lang.upper()} ({len(cues)} cues)"
        )
        return translated_cues

    async def synthesize_all_regional_cues_async(
        self,
        cues: List[CommentaryCue],
        lang: str,
    ) -> List[CommentaryCue]:
        """Asynchronously synthesizes all commentary audio cues for a regional voice."""
        reg_info = REGIONAL_VOICE_MAP.get(lang, REGIONAL_VOICE_MAP.get("de", {}))
        voice = reg_info.get("voice", "de-DE-KillianNeural")
        rate = reg_info.get("rate", "-3%")
        pitch = reg_info.get("pitch", "-2Hz")
        volume = reg_info.get("volume", "-2%")

        config = PersonaConfig(
            persona=CommentaryPersona.SOFT,
            voice=voice,
            rate=rate,
            pitch=pitch,
            volume=volume,
            description=f"Regional voice for {lang}",
        )
        for idx, cue in enumerate(cues):
            cue_file = self.temp_dir / f"cue_{lang}_{idx:03d}.mp3"
            dur = await self._synthesize_single_cue(cue, config, cue_file)
            if dur > 0.0:
                logger.info(
                    f"Generated {lang.upper()} commentary cue #{idx+1} ({dur:.2f}s) at offset {cue.start_time:.1f}s"
                )
        return cues

    def synthesize_regional_audio_track(
        self,
        cues: List[CommentaryCue],
        lang: str,
        total_duration: float,
        output_path: Path,
        bgm_audio: Optional[Path] = None,
        include_bgm: bool = True,
        volume_boost_db: str = "+1dB",
        bgm_volume_db: str = "-22dB",
        ducking_ratio: float = 3.5,
        events: Optional[List[Any]] = None,
    ) -> Tuple[Path, Path]:
        """Synthesizes a localized audio track and matching .srt closed-caption track.

        Returns:
            Tuple of (audio_path, srt_path)
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        # Synthesize cues with WordBoundary telemetry and de-overlap exact durations
        asyncio.run(self.synthesize_all_regional_cues_async(cues, lang))
        self.align_cues_to_audio_durations(cues=cues, total_duration=total_duration, min_gap=0.5)

        # Build timeline WAV
        raw_voice_path = self.temp_dir / f"timeline_voice_{lang}_{output_path.stem}.m4a"
        self.build_timeline_commentary_track(
            cues=cues,
            total_duration=total_duration,
            output_path=raw_voice_path,
        )

        # Mix or Pure Voice
        if include_bgm and bgm_audio and bgm_audio.exists():
            final_audio = self.mix_commentary_with_bgm(
                commentary_audio=raw_voice_path,
                bgm_audio=bgm_audio,
                output_audio_path=output_path,
                voice_volume_boost_db=volume_boost_db,
                bgm_volume_db=bgm_volume_db,
                ducking_ratio=ducking_ratio,
                duration=total_duration,
            )
        else:
            final_audio = self.normalize_pure_voice_track(
                raw_voice_audio=raw_voice_path,
                output_audio_path=output_path,
                volume_boost_db=volume_boost_db,
            )

        # Generate subtitles in ASS and SRT
        ass_path = output_path.with_suffix(".ass")
        self.generate_subtitles(cues=cues, output_path=ass_path, events=events)
        srt_path = output_path.with_suffix(".srt")

        logger.info(f"Regional track complete for {lang.upper()}: audio={final_audio}, srt={srt_path}")
        return final_audio, srt_path

    def generate_multilingual_package(
        self,
        duration: float,
        base_cues: List[CommentaryCue],
        output_dir: Path,
        target_languages: Optional[List[str]] = None,
        bgm_audio: Optional[Path] = None,
        events: Optional[List[Any]] = None,
        gemini_api_key: Optional[str] = None,
    ) -> Dict[str, Dict[str, Path]]:
        """Generates localized audio tracks and SRT subtitle files across all target languages.

        Returns:
            Mapping of language code -> dict(audio=Path, srt=Path)
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        langs = target_languages or ["de", "es", "ru", "fr"]
        package: Dict[str, Dict[str, Path]] = {}

        for lang in langs:
            try:
                logger.info(f"Generating multilingual audio and caption package for: {lang.upper()}")
                translated = self.translate_cues(
                    cues=base_cues,
                    target_lang=lang,
                    gemini_api_key=gemini_api_key,
                )
                lang_audio_path = output_dir / f"commentary_{lang}.m4a"
                audio_p, srt_p = self.synthesize_regional_audio_track(
                    cues=translated,
                    lang=lang,
                    total_duration=duration,
                    output_path=lang_audio_path,
                    bgm_audio=bgm_audio,
                    events=events,
                )
                package[lang] = {
                    "audio": audio_p,
                    "srt": srt_p,
                }
            except Exception as e:
                logger.warning(
                    f"Failed to generate multilingual package for {lang}: {e}",
                    extra_data={"operation": "generate_multilingual_package", "lang": lang},
                )

        # Write manifest
        manifest_data = {
            "duration": duration,
            "languages": {
                lang: {
                    "audio": str(paths["audio"].name),
                    "srt": str(paths["srt"].name),
                    "voice": REGIONAL_VOICE_MAP.get(lang, {}).get("voice", ""),
                }
                for lang, paths in package.items()
            },
        }
        manifest_path = output_dir / "multilingual_manifest.json"
        try:
            manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
        except Exception as me:
            logger.warning(f"Could not write multilingual manifest: {me}")

        return package
