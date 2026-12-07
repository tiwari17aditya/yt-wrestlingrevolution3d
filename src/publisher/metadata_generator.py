"""Dynamic YouTube metadata and trending tags generator.

Generates:
- Around 50 dynamic, high-engagement trending hashtags for YouTube video descriptions.
- Dynamic video keyword tags for YouTube's tags metadata (under 500 chars).
- Context-aware video descriptions and chapter timestamps based on gameplay events.

Supports:
- Google Gemini API integration (when GEMINI_API_KEY is configured).
- Intelligent, deterministic dynamic algorithmic fallback with multi-cluster contextual matching
  and seeded rotation (when offline or without API key).
"""

import hashlib
import random
import re
from datetime import datetime
from typing import List, Dict, Any, Optional

from src.logging_config import get_logger

logger = get_logger(component="MetadataGenerator")


class DynamicTagGenerator:
    """Generates ~50 trending tags dynamically for YouTube descriptions and metadata."""

    # Core high-authority Wrestling Revolution pillar hashtags (always included at start)
    CORE_PILLAR_HASHTAGS = [
        "#WrestlingRevolution",
        "#WrestlingRevolutionGameplay",
        "#MDickie",
        "#WrestlingEmpire",
        "#WRGameplay",
        "#ProWrestlingGame",
        "#MobileWrestling",
    ]

    # Contextual gameplay clusters matched dynamically against video events & title
    EVENT_CLUSTERS: Dict[str, List[str]] = {
        "championship_title": [
            "#ChampionshipMatch",
            "#WorldChampion",
            "#TitleDefense",
            "#MainEvent",
            "#HeavyweightTitle",
            "#TitleShot",
            "#UndisputedChampion",
            "#BeltCollector",
        ],
        "hardcore_weapons": [
            "#HardcoreMatch",
            "#SteelChair",
            "#TableSmash",
            "#LadderMatch",
            "#NoDQ",
            "#ExtremeRules",
            "#RingsideChaos",
            "#BackstageBrawl",
        ],
        "steel_cage": [
            "#SteelCage",
            "#CageMatch",
            "#EscapeTheCage",
            "#SteelCageWar",
            "#CageShowdown",
            "#BrutalMatch",
        ],
        "finishers_moves": [
            "#Finisher",
            "#TopRopeMove",
            "#DivingSplash",
            "#SuplexCity",
            "#Pinfall",
            "#SubmissionHold",
            "#Knockout",
            "#HighFlyer",
        ],
        "career_booking": [
            "#WrestlingCareer",
            "#CareerMode",
            "#BookingMode",
            "#WrestlingSchool",
            "#ContractSigning",
            "#PromoSegment",
            "#RosterDraft",
            "#GymTraining",
        ],
        "pro_wrestling": [
            "#ProWrestling",
            "#Wrestling",
            "#WrestlingGames",
            "#ProWrestlingStyle",
            "#IndieWrestling",
            "#SquaredCircle",
            "#WrestlingHighlights",
            "#WrestlingClips",
            "#WrestlingFans",
            "#SportsEntertainment",
        ],
    }

    # Dynamic pool of high-velocity trending YouTube gaming tags for algorithmic reach
    TRENDING_GAMING_POOL = [
        "#MobileGaming",
        "#Gaming",
        "#Gamer",
        "#GamingCommunity",
        "#GameWalkthrough",
        "#AndroidGaming",
        "#iOSGaming",
        "#GamingClips",
        "#Gameplay",
        "#LetsPlay",
        "#YouTubeGaming",
        "#GamingVideos",
        "#Trending",
        "#ViralGaming",
        "#ExplorePage",
        "#GamingLife",
        "#ProGamer",
        "#MobileGames",
        "#GamingTips",
        "#Walkthrough",
        "#GameGuide",
        "#IndieGaming",
        "#TrendingGame",
        "#TopMobileGames",
        "#ActionGame",
        "#GamingReels",
        "#GameStreamer",
        "#EpicGaming",
        "#MobileGame2026",
        "#ProGameplay",
        "#GameMoments",
        "#GamerVibes",
        "#VideoGame",
        "#BestMobileGames",
        "#GamingShorts",
        "#GamingCreator",
        "#PlaythroughGuide",
        "#FightingGames",
        "#SportsGames",
        "#WrestlingGame",
        "#GamingContent",
        "#GamerNation",
    ]

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        gemini_model: str = "gemini-2.5-flash",
        target_hashtag_count: int = 50,
    ) -> None:
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model
        self.target_hashtag_count = target_hashtag_count

    def generate_dynamic_hashtags(
        self,
        video_title: str,
        events: List[Any],
        date_str: Optional[str] = None,
    ) -> List[str]:
        """Generates around 50 dynamic hashtags tailored to the video's gameplay content.
        
        Attempts Gemini AI generation first if configured, falling back to dynamic
        multi-cluster contextual algorithmic selection.
        """
        date_str = date_str or datetime.now().strftime("%d %b, %Y")

        # 1. Attempt Gemini AI Generation if configured
        if self._is_gemini_configured():
            try:
                ai_tags = self._generate_gemini_hashtags(video_title, events, date_str)
                if ai_tags and len(ai_tags) >= 40:
                    logger.info(
                        f"Generated {len(ai_tags)} dynamic trending hashtags via Gemini AI",
                        extra_data={"model": self.gemini_model},
                    )
                    return self._finalize_hashtag_list(ai_tags)
                else:
                    logger.warning("Gemini AI returned insufficient hashtags; falling back to dynamic algorithmic generator.")
            except Exception as e:
                logger.warning(f"Gemini AI tag generation failed ({e}); falling back to dynamic algorithmic generator.")

        # 2. Dynamic Algorithmic Engine (offline, deterministic, content-aware)
        return self._generate_algorithmic_hashtags(video_title, events, date_str)

    def _is_gemini_configured(self) -> bool:
        """Checks if a valid, non-placeholder Gemini API key is available."""
        if not self.gemini_api_key:
            return False
        cleaned = self.gemini_api_key.strip()
        return bool(cleaned and cleaned != "your-gemini-api-key-here" and len(cleaned) > 10)

    def _generate_gemini_hashtags(
        self,
        video_title: str,
        events: List[Any],
        date_str: str,
    ) -> List[str]:
        """Calls Google GenAI API to generate ~50 trending hashtags."""
        from google import genai

        event_descriptions = [getattr(ev, "description", str(ev)) for ev in events]
        chapters_text = ", ".join(event_descriptions) if event_descriptions else "Main Event Match, Finishers, Championship"

        prompt = (
            f"You are a YouTube Gaming SEO and algorithm optimization expert specializing in 'Wrestling Revolution' (by MDickie).\n\n"
            f"Video Title: {video_title}\n"
            f"Episode Date: {date_str}\n"
            f"Key Gameplay Events & Chapters: {chapters_text}\n\n"
            f"Generate exactly 50 trending, high-engagement YouTube hashtags (prefixed with #) for the description.\n"
            f"Guidelines:\n"
            f"1. Include core Wrestling Revolution hashtags (#WrestlingRevolution, #MDickie, #WrestlingRevolutionGameplay, etc.).\n"
            f"2. Include specific gameplay hashtags matching the exact actions above (e.g. steel cage, finisher, championship, chair).\n"
            f"3. Include high-velocity trending mobile gaming and pro wrestling game hashtags to maximize reach.\n"
            f"4. Format: space-separated hashtags only (e.g. #WrestlingRevolution #MDickie #ProWrestling ...).\n"
            f"5. Return ONLY the hashtags, no other text or explanation."
        )

        client = genai.Client(api_key=self.gemini_api_key)
        response = client.models.generate_content(
            model=self.gemini_model,
            contents=prompt,
        )
        text = response.text if hasattr(response, "text") else ""

        # Extract all hashtags
        raw_hashtags = re.findall(r"#\w+", text)
        return raw_hashtags

    def _generate_algorithmic_hashtags(
        self,
        video_title: str,
        events: List[Any],
        date_str: str,
    ) -> List[str]:
        """Generates dynamic hashtags by analyzing video content, events, and dynamic rotation."""
        combined_text = f"{video_title.lower()} " + " ".join(
            getattr(ev, "description", "").lower() for ev in events
        )

        # 1. Start with core pillar hashtags
        selected: List[str] = list(self.CORE_PILLAR_HASHTAGS)

        # 2. Identify relevant clusters based on event & title keywords
        contextual_cluster_tags: List[str] = []
        cluster_weights: Dict[str, int] = {}

        keyword_mappings = {
            "championship_title": ["title", "championship", "belt", "main event"],
            "hardcore_weapons": ["chair", "table", "ladder", "hardcore", "weapon", "backstage", "brawl"],
            "steel_cage": ["cage", "steel"],
            "finishers_moves": ["finisher", "top rope", "diving", "suplex", "pinfall", "submission", "ko", "knockout"],
            "career_booking": ["career", "contract", "booking", "gym", "training", "promo", "roster"],
            "pro_wrestling": ["wrestling", "match", "ring", "entrance", "taunt", "grapple"],
        }

        for cluster_name, keywords in keyword_mappings.items():
            matches = sum(1 for kw in keywords if kw in combined_text)
            if matches > 0:
                cluster_weights[cluster_name] = matches

        # Deterministic seed based on title, date, and events for dynamic yet reproducible rotation
        seed_str = f"{video_title}_{date_str}_{len(events)}_{combined_text[:50]}"
        seed_val = int(hashlib.md5(seed_str.encode()).hexdigest(), 16)
        rng = random.Random(seed_val)

        # Prioritize matching clusters
        sorted_clusters = sorted(cluster_weights.keys(), key=lambda c: cluster_weights[c], reverse=True)

        for cluster_name in sorted_clusters:
            tags = list(self.EVENT_CLUSTERS[cluster_name])
            rng.shuffle(tags)
            contextual_cluster_tags.extend(tags)

        # Also pull some tags from other clusters for variety
        for cluster_name, tags in self.EVENT_CLUSTERS.items():
            if cluster_name not in sorted_clusters:
                shuffled_tags = list(tags)
                rng.shuffle(shuffled_tags)
                contextual_cluster_tags.extend(shuffled_tags[:3])

        # 3. Pull from trending gaming pool with seeded rotation
        shuffled_trending = list(self.TRENDING_GAMING_POOL)
        rng.shuffle(shuffled_trending)

        # Combine: Core pillars -> High-priority contextual tags -> Rotated trending tags
        candidate_tags = selected + contextual_cluster_tags + shuffled_trending

        return self._finalize_hashtag_list(candidate_tags)

    def _finalize_hashtag_list(self, raw_tags: List[str]) -> List[str]:
        """Cleans, formats, deduplicates (case-insensitively), and trims/pads to target count."""
        seen_lower = set()
        deduped: List[str] = []

        for tag in raw_tags:
            tag = tag.strip()
            if not tag:
                continue
            if not tag.startswith("#"):
                tag = f"#{tag}"

            # Remove invalid characters
            tag = re.sub(r"[^#\w]", "", tag)
            if len(tag) <= 1:
                continue

            tag_lower = tag.lower()
            if tag_lower not in seen_lower:
                seen_lower.add(tag_lower)
                deduped.append(tag)

            if len(deduped) >= self.target_hashtag_count:
                break

        # If still short of target_hashtag_count, pad from backup pool
        if len(deduped) < self.target_hashtag_count:
            for tag in self.TRENDING_GAMING_POOL + self.CORE_PILLAR_HASHTAGS:
                tag_lower = tag.lower()
                if tag_lower not in seen_lower:
                    seen_lower.add(tag_lower)
                    deduped.append(tag)
                if len(deduped) >= self.target_hashtag_count:
                    break

        return deduped[: self.target_hashtag_count]

    def calculate_youtube_tags_length(self, tags: List[str]) -> int:
        """Calculates exact serialized length as evaluated by YouTube API v3.
        
        YouTube wraps keywords containing spaces in double quotes, and separates tags with commas.
        Example: ['WR', 'Wrestling Revolution'] -> 'WR,"Wrestling Revolution"' (length: 2 + 1 + 22 = 25).
        """
        if not tags:
            return 0
        return sum((len(t) + 2 if " " in t else len(t)) for t in tags) + (len(tags) - 1)

    def generate_video_tags(
        self,
        video_title: str,
        events: List[Any],
        hashtags: List[str],
        max_chars: int = 400,
    ) -> List[str]:
        """Generates dynamic keyword tags for YouTube's metadata.tags field (no #, <= 500 chars).
        
        YouTube API v3 constraints:
        - Total serialized tags string (including commas and quotation marks around multi-word tags)
          MUST not exceed 500 characters.
        - Angle brackets '<' and '>', commas, and quotes are forbidden in individual tag keywords.
        """
        base_tags = [
            "Wrestling Revolution",
            "Wrestling Revolution Gameplay",
            "WR",
            "MDickie",
            "Wrestling Game Mobile",
            "Pro Wrestling Game",
            "Mobile Gaming",
        ]

        # Extract words from events and hashtags
        extracted: List[str] = []
        for ev in events:
            desc = getattr(ev, "description", "")
            if desc:
                # Replace ampersands and sanitize
                clean_desc = desc.replace("&", "and")
                clean_desc = re.sub(r"[^\w\s-]", "", clean_desc).strip()
                clean_desc = re.sub(r"\s+", " ", clean_desc)
                if clean_desc and clean_desc not in extracted:
                    extracted.append(f"Wrestling Revolution {clean_desc}")
                    extracted.append(clean_desc)

        for ht in hashtags:
            clean = ht.lstrip("#")
            if clean.lower().startswith("wr") and len(clean) > 2 and clean[2].isupper():
                sub_part = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean[2:])
                spaced = f"WR {sub_part}".strip()
            else:
                spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean)

            spaced = re.sub(r"[^\w\s-]", "", spaced).strip()
            spaced = re.sub(r"\s+", " ", spaced)
            if spaced and len(spaced) > 2 and spaced not in extracted:
                extracted.append(spaced)

        all_candidate_tags = base_tags + extracted
        final_tags: List[str] = []
        total_len = 0
        seen = set()

        for t in all_candidate_tags:
            # Clean forbidden characters: commas, angle brackets, quotes, newlines
            t = re.sub(r'[<>,"]', "", t).strip()
            if not t or len(t) < 2 or len(t) > 60:
                continue

            t_lower = t.lower()
            if t_lower in seen:
                continue
            seen.add(t_lower)

            # Compute serialized YouTube cost: quotes for spaced tags + comma separator
            tag_cost = (len(t) + 2 if " " in t else len(t)) + (1 if final_tags else 0)
            if total_len + tag_cost > max_chars:
                break

            final_tags.append(t)
            total_len += tag_cost

        return final_tags

