"""Intelligent title generation and series management for YouTube publishing."""

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional, Dict, Any
from src.logging_config import get_logger

logger = get_logger(component="TitleManager")


@dataclass
class TitlePackage:
    primary_title: str
    action_hook: str
    curiosity: str
    walkthrough: str
    episode_number: int = 1
    summary: str = ""
    search_guide: str = ""
    anti_repetition_applied: bool = False
    similarity_score: float = 0.0
    avoided_recent_title: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TitleManager:
    """Manages episode numbering, dynamic event-based title synthesis, and candidate generation."""

    def __init__(
        self,
        tracker_file: Path = Path("data/series_tracker.json"),
        series_name: str = "Wrestling Revolution",
        series_prefix: str = "WR",
        title_style: str = "action_hook",
        episode_numbering: bool = True,
        max_title_length: int = 55,
        anti_repetition_lookback: int = 30,
        sync_youtube: bool = False,
    ) -> None:
        self.tracker_file = tracker_file
        self.series_name = series_name
        self.series_prefix = series_prefix
        self.title_style = title_style
        self.episode_numbering = episode_numbering
        self.max_title_length = max_title_length
        self.anti_repetition_lookback = anti_repetition_lookback
        self.sync_youtube = sync_youtube
        self._synced_with_youtube = False
        self._ensure_tracker_exists()

    def _ensure_tracker_exists(self) -> None:
        self.tracker_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.tracker_file.exists():
            initial_data = {
                "series_name": self.series_name,
                "current_episode": 1,
                "completed_episodes": [],
            }
            try:
                self.tracker_file.write_text(json.dumps(initial_data, indent=2), encoding="utf-8")
                logger.info(f"Initialized new series tracker at {self.tracker_file}")
            except Exception as e:
                logger.warning(f"Could not initialize series tracker: {e}")

    def _read_tracker_episode(self) -> int:
        if not self.tracker_file.exists():
            return 1
        try:
            data = json.loads(self.tracker_file.read_text(encoding="utf-8"))
            return int(data.get("current_episode", 1))
        except Exception as e:
            logger.warning(f"Error reading current episode from tracker: {e}")
            return 1

    def _update_current_episode(self, episode_number: int) -> None:
        data = {
            "series_name": self.series_name,
            "current_episode": episode_number,
            "completed_episodes": [],
        }
        if self.tracker_file.exists():
            try:
                data = json.loads(self.tracker_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        data["current_episode"] = episode_number
        try:
            self.tracker_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning(f"Failed to update tracker with synced episode #{episode_number}: {e}")

    def sync_with_youtube(self, youtube_service: Optional[Any] = None) -> int:
        """Inspects YouTube channel/playlist to detect the highest published episode number.
        
        Ensures consecutive episode numbering across ephemeral runners (e.g. GitHub Actions)
        and updates local tracker file if YouTube reflects higher episode numbers.
        """
        self._synced_with_youtube = True
        try:
            if youtube_service is None:
                from src.google_auth import get_google_credentials
                from googleapiclient.discovery import build
                creds = get_google_credentials()
                if not creds:
                    return self._read_tracker_episode()
                youtube_service = build("youtube", "v3", credentials=creds, cache_discovery=False)

            highest_ep = 0

            # 1. Search in dedicated playlist
            try:
                p_req = youtube_service.playlists().list(part="snippet", mine=True, maxResults=50)
                p_res = p_req.execute()
                for p in p_res.get("items", []):
                    title = p.get("snippet", {}).get("title", "")
                    if "wrestling revolution" in title.lower() or re.search(rf"\b{re.escape(self.series_prefix)}\b", title, re.IGNORECASE):
                        pid = p["id"]
                        pi_req = youtube_service.playlistItems().list(part="snippet", playlistId=pid, maxResults=50)
                        while pi_req:
                            pi_res = pi_req.execute()
                            for item in pi_res.get("items", []):
                                t = item.get("snippet", {}).get("title", "")
                                match = re.findall(r"#(\d+)", t)
                                if match:
                                    highest_ep = max(highest_ep, int(match[-1]))
                            pi_req = youtube_service.playlistItems().list_next(pi_req, pi_res)
            except Exception as pe:
                logger.debug(f"Playlist check during YouTube episode sync encountered: {pe}")

            # 2. Search in channel recent uploads
            try:
                ch_resp = youtube_service.channels().list(mine=True, part="contentDetails").execute()
                if ch_resp.get("items"):
                    uploads_id = ch_resp["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
                    up_req = youtube_service.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=50)
                    up_res = up_req.execute()
                    for it in up_res.get("items", []):
                        t = it.get("snippet", {}).get("title", "")
                        if "wrestling revolution" in t.lower() or re.search(rf"\b{re.escape(self.series_prefix)}\b", t, re.IGNORECASE):
                            match = re.findall(r"#(\d+)", t)
                            if match:
                                highest_ep = max(highest_ep, int(match[-1]))
            except Exception as ue:
                logger.debug(f"Uploads check during YouTube episode sync encountered: {ue}")

            if highest_ep > 0:
                next_ep = highest_ep + 1
                tracker_ep = self._read_tracker_episode()
                if next_ep > tracker_ep:
                    logger.info(
                        f"Synchronized series episode with YouTube: highest published is #{highest_ep}. "
                        f"Updating tracker next episode from #{tracker_ep} to #{next_ep}"
                    )
                    self._update_current_episode(next_ep)
                    return next_ep
                return tracker_ep

            return self._read_tracker_episode()

        except Exception as e:
            logger.warning(f"Could not synchronize episode counter with YouTube: {e}")
            return self._read_tracker_episode()

    def get_current_episode(self, sync_youtube: Optional[bool] = None) -> int:
        should_sync = self.sync_youtube if sync_youtube is None else sync_youtube
        if should_sync and not self._synced_with_youtube:
            return self.sync_with_youtube()
        return self._read_tracker_episode()

    def advance_episode(
        self,
        title: str,
        video_id: Optional[str] = None,
        youtube_url: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> int:
        """Records the published episode with its video ID and increments the episode counter."""
        current_ep = 1
        data = {
            "series_name": self.series_name,
            "current_episode": 1,
            "completed_episodes": [],
        }
        if self.tracker_file.exists():
            try:
                data = json.loads(self.tracker_file.read_text(encoding="utf-8"))
                current_ep = int(data.get("current_episode", 1))
            except Exception as e:
                logger.warning(f"Failed to read tracker before increment: {e}")

        next_ep = current_ep + 1
        completed = data.get("completed_episodes", [])
        resolved_vid = video_id or job_id
        resolved_url = youtube_url or (f"https://youtu.be/{resolved_vid}" if resolved_vid and not resolved_vid.startswith("local") else "")

        completed.append({
            "episode": current_ep,
            "title": title,
            "video_id": resolved_vid,
            "youtube_url": resolved_url,
            "job_id": job_id or resolved_vid,
        })
        data["current_episode"] = next_ep
        data["completed_episodes"] = completed
        self._synced_with_youtube = True

        try:
            self.tracker_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
            logger.info(f"Advanced series episode from #{current_ep} to #{next_ep} (Video ID: {resolved_vid})")
        except Exception as e:
            logger.error(f"Failed to update series tracker: {e}")

        return next_ep

    def extract_key_activities(self, events: List[Any]) -> List[str]:
        """Filters mundane menu nav events and demotes generic menu screens behind ring action."""
        low_priority = ["loading", "navigation", "intro", "calendar screen", "settings menu"]
        mundane_menus = [
            "career contract & negotiation",
            "roster & gimmick prep",
            "career contract & roster menu",
            "booking card lineup",
            "gym stat training session",
        ]

        candidates: List[tuple[int, int, str]] = []
        seen: set[str] = set()

        for idx, ev in enumerate(events):
            desc = getattr(ev, "description", "")
            if not desc:
                continue
            clean = desc.strip()
            low = clean.lower()

            if any(k in low for k in low_priority):
                continue
            if clean in seen:
                continue
            seen.add(clean)

            if any(m in low for m in mundane_menus):
                tier = 1
            else:
                tier = 0
            candidates.append((tier, idx, clean))

        candidates.sort(key=lambda item: (item[0], item[1]))
        activities = [c[2] for c in candidates]

        if not activities and events:
            activities = [getattr(ev, "description", "").strip() for ev in events if getattr(ev, "description", "")]

        return activities

    def synthesize_hook_phrases(self, activities: List[str]) -> tuple[str, str]:
        """Transforms activity list into punchy, high-CTR action phrases in clean Title Case.

        Front-loads the exciting payoff and strips redundant filler words
        to keep titles under 55 characters for complete mobile screen visibility.
        """
        if not activities:
            return "Main Event Showdown", "Main Event Action"

        # Map common wrestling activities into punchy high-energy hook phrases (<= 32 chars)
        enhancements = {
            "steel cage": "Steel Cage Title War",
            "championship": "Championship Title Match",
            "title defense": "World Title Defense",
            "top rope": "Top Rope Finisher",
            "diving splash": "Top Rope Diving Splash",
            "adrenaline finisher": "Finisher & Pinfall Win",
            "steel chair": "Hardcore Chair Chaos",
            "table": "Table Smash Showdown",
            "backstage": "Backstage Locker Brawl",
            "contract": "Big Career Contract",
            "gym": "Max Stat Gym Training",
            "submission": "Brutal Submission Finish",
            "battle royal": "Battle Royal Chaos",
            "entrance": "Main Event Entrance",
            "suplex": "Heavy Suplex Clash",
        }

        upgraded = []
        for act in activities:
            matched = False
            for k, v in enhancements.items():
                if k in act.lower():
                    if v not in upgraded:
                        upgraded.append(v)
                    matched = True
                    break
            if not matched:
                clean_title = act.strip().title()
                clean_title = re.sub(r"\b(And|Plus|With)\b", "", clean_title, flags=re.IGNORECASE).strip()
                clean_title = re.sub(r"\s+", " ", clean_title)
                if clean_title and clean_title not in upgraded:
                    upgraded.append(clean_title)

        if len(upgraded) >= 2:
            first, second = upgraded[0], upgraded[1]
            separator = " + " if ("&" in first or "&" in second) else " & "
            combined = f"{first}{separator}{second}"
            if len(combined) <= 34:
                hook_lead = combined
            else:
                hook_lead = first
            sub_summary = f"{first} & {second}"
        else:
            hook_lead = upgraded[0] if upgraded else "Main Event Clash"
            sub_summary = hook_lead

        return hook_lead, sub_summary

    def generate_titles(
        self,
        events: List[Any],
        episode_number: Optional[int] = None,
    ) -> TitlePackage:
        """Generates 3 high-impact title candidates (Action Hook, Curiosity/Challenge, Clean Walkthrough)."""
        ep = episode_number if episode_number is not None else self.get_current_episode()
        activities = self.extract_key_activities(events)
        hook_lead, sub_summary = self.synthesize_hook_phrases(activities)

        ep_tag = f"#{ep}" if self.episode_numbering else ""

        # Formula 1: Action Hook (High CTR - Front-loads excitement)
        # e.g.: "Max Base Storage Setup! | LDoE #148" (~35 chars)
        if ep_tag:
            action_hook_raw = f"{hook_lead}! | {self.series_prefix} {ep_tag}".strip()
        else:
            action_hook_raw = f"{hook_lead}! | {self.series_prefix}".strip()
        action_hook = self._fit_title_length(action_hook_raw, ep_tag)

        # Formula 2: Curiosity / Challenge Hook (Front-loaded question)
        # e.g.: "Can We Win Steel Cage? | WR #1"
        curiosity_lead = f"Can We Win {hook_lead}?"
        if len(curiosity_lead) > 42:
            curiosity_lead = f"Can We Beat {hook_lead}?"
        if ep_tag:
            curiosity_raw = f"{curiosity_lead} | {self.series_prefix} {ep_tag}".strip()
        else:
            curiosity_raw = f"{curiosity_lead} | {self.series_prefix}".strip()
        curiosity = self._fit_title_length(curiosity_raw, ep_tag)

        # Formula 3: Clean Series Walkthrough / Guide (Zero filler words)
        # e.g.: "Week 1: Main Event Clash | WR #1"
        if ep_tag:
            walkthrough_lead = f"Week {ep}: {hook_lead}"
            walkthrough_raw = f"{walkthrough_lead} | {self.series_prefix} {ep_tag}".strip()
        else:
            walkthrough_lead = f"Career: {hook_lead}"
            walkthrough_raw = f"{walkthrough_lead} | {self.series_prefix}".strip()
        walkthrough = self._fit_title_length(walkthrough_raw, ep_tag)

        # Formula 4: Search-Optimized Tutorial / How-To Guide
        activities_lower = " ".join(activities).lower()
        if "cage" in activities_lower:
            guide_lead = "Fastest Way to Win Steel Cage"
        elif any(k in activities_lower for k in ["championship", "title", "belt"]):
            guide_lead = "How to Win Championship Gold"
        elif any(k in activities_lower for k in ["chair", "table", "hardcore", "ladder"]):
            guide_lead = "Best Hardcore Weapons Guide"
        elif any(k in activities_lower for k in ["finisher", "adrenaline", "pinfall"]):
            guide_lead = "How to Hit Finishers Fast"
        elif any(k in activities_lower for k in ["contract", "career", "booking"]):
            guide_lead = "Best Career Contract Tips"
        elif any(k in activities_lower for k in ["gym", "training", "stat"]):
            guide_lead = "Fastest Stat Training Guide"
        else:
            guide_lead = f"How to Master {hook_lead} Fast"

        if ep_tag:
            guide_raw = f"{guide_lead} | {self.series_prefix} {ep_tag}".strip()
        else:
            guide_raw = f"{guide_lead} | {self.series_prefix}".strip()
        search_guide = self._fit_title_length(guide_raw, ep_tag)

        # Select primary title according to configured title_style
        if self.title_style in ["search_guide", "tutorial_guide", "seo_guide"]:
            primary = search_guide
        elif self.title_style == "curiosity_story":
            primary = curiosity
        elif self.title_style == "clean_walkthrough":
            primary = walkthrough
        else:
            primary = action_hook

        # Anti-Repetition Guard: Cross-reference against recent episodes (lookback window)
        recent_titles = self.get_recent_published_titles(
            limit=self.anti_repetition_lookback,
            before_episode=ep,
        )
        anti_rep_applied = False
        similarity_score = 0.0
        avoided_title = ""

        is_rep, matched_recent, score = self.is_title_repetitive(primary, recent_titles, threshold=0.50)
        if is_rep:
            logger.info(
                f"Anti-Repetition Guard triggered for Episode #{ep}: primary title '{primary}' "
                f"is too similar to recent episode '{matched_recent}' (similarity: {score:.2f})"
            )
            anti_rep_applied = True
            similarity_score = score
            avoided_title = matched_recent

            # Check alternative formulas in order
            candidates = [search_guide, curiosity, walkthrough, action_hook]
            chosen_candidate = None

            for alt in candidates:
                if alt != primary:
                    alt_rep, _, _ = self.is_title_repetitive(alt, recent_titles, threshold=0.50)
                    if not alt_rep:
                        chosen_candidate = alt
                        logger.info(f"Anti-Repetition Guard selected non-repetitive alternative formula: '{alt}'")
                        break

            if chosen_candidate:
                primary = chosen_candidate
            else:
                primary = self.synthesize_dynamic_fallback(events, ep, recent_titles, ep_tag)
                logger.info(f"Anti-Repetition Guard synthesized fresh dynamic hook: '{primary}'")

        logger.info(
            f"Generated high-CTR title package for Episode #{ep}",
            extra_data={
                "primary": primary,
                "action_hook": action_hook,
                "curiosity": curiosity,
                "walkthrough": walkthrough,
                "search_guide": search_guide,
                "anti_repetition_applied": anti_rep_applied,
                "similarity_score": similarity_score,
                "avoided_recent_title": avoided_title,
            },
        )

        return TitlePackage(
            primary_title=primary,
            action_hook=action_hook,
            curiosity=curiosity,
            walkthrough=walkthrough,
            episode_number=ep,
            summary=sub_summary,
            search_guide=search_guide,
            anti_repetition_applied=anti_rep_applied,
            similarity_score=similarity_score,
            avoided_recent_title=avoided_title,
        )

    def extract_granular_event_highlights(self, events: List[Any]) -> List[str]:
        """Extracts high-specificity wrestling details (matches, moves, weapons, titles) from events."""
        highlights = []
        if not events:
            return highlights

        stipulation_map = {
            "steel cage": "Steel Cage Showdown",
            "battle royal": "Battle Royal Chaos",
            "hardcore": "Hardcore No-DQ Brawl",
            "championship": "Championship Title Defense",
            "title match": "World Title Match",
            "tag team": "Tag Team Main Event",
            "iron man": "Iron Man Match",
            "ladder": "Ladder Match Battle",
        }
        arena_map = {
            "backstage": "Backstage Locker Brawl",
            "locker room": "Locker Room Ambush",
            "gym": "Gym Stat Training",
            "press": "Press Conference Promo",
            "contract": "Big Contract Signing",
            "booking": "Booking Card Shakeup",
            "entrance": "Main Event Entrance",
        }
        move_map = {
            "finisher": "Adrenaline Finisher KO",
            "top rope": "Top Rope Diving Splash",
            "suplex": "Suplex City Exchange",
            "steel chair": "Steel Chair Takedown",
            "table": "Table Smash Spot",
            "submission": "Submission Tap Out",
            "pinfall": "Three-Count Pinfall",
            "knockout": "Referee Knockout Stop",
        }

        full_event_text = " ".join([getattr(ev, "description", "") for ev in events]).lower()

        for key, val in stipulation_map.items():
            if key in full_event_text and val not in highlights:
                highlights.append(val)

        for key, val in arena_map.items():
            if key in full_event_text and val not in highlights:
                highlights.append(val)

        for key, val in move_map.items():
            if key in full_event_text and val not in highlights:
                highlights.append(val)

        return highlights

    def synthesize_dynamic_fallback(
        self,
        events: List[Any],
        ep: int,
        recent_titles: List[str],
        ep_tag: str,
    ) -> str:
        """Synthesizes a unique, non-repetitive title dynamically extracted from actual gameplay events."""
        granular_highlights = self.extract_granular_event_highlights(events)
        candidates = []

        for hl in granular_highlights:
            candidates.append(f"{hl}!")
            candidates.append(f"Winning {hl}")
            candidates.append(f"Epic {hl}")

        procedural_themes = [
            "Squared Circle Main Event",
            "Championship Belt Chase",
            "Hardcore Ringside Brawl",
            "Career Contract Showdown",
            "Top Rope Title Defense",
            "Locker Room Rivalry Clash",
            "Undisputed Gold Pursuit",
            f"Career Week {ep} Main Event",
        ]
        candidates.extend(procedural_themes)

        for cand in candidates:
            if ep_tag:
                full_cand = self._fit_title_length(f"{cand} | {self.series_prefix} {ep_tag}", ep_tag)
            else:
                full_cand = self._fit_title_length(f"{cand} | {self.series_name}", ep_tag)

            is_rep, _, _ = self.is_title_repetitive(full_cand, recent_titles, threshold=0.40)
            if not is_rep:
                return full_cand

        final_lead = f"Championship Run Week {ep}"
        if ep_tag:
            return self._fit_title_length(f"{final_lead} | {self.series_prefix} {ep_tag}", ep_tag)
        return self._fit_title_length(f"{final_lead} | {self.series_name}", ep_tag)

    def get_recent_published_titles(
        self,
        limit: Optional[int] = None,
        before_episode: Optional[int] = None,
    ) -> List[str]:
        """Fetches the titles of the most recent N completed episodes from tracker file."""
        max_limit = limit if limit is not None else self.anti_repetition_lookback
        if not self.tracker_file.exists():
            return []
        try:
            data = json.loads(self.tracker_file.read_text(encoding="utf-8"))
            completed = data.get("completed_episodes", [])
            if before_episode is not None:
                completed = [ep for ep in completed if ep.get("episode", 0) < before_episode]
            recent = [ep.get("title", "") for ep in completed if ep.get("title")]
            return list(reversed(recent[-max_limit:]))
        except Exception as e:
            logger.warning(f"Could not read recent titles for anti-repetition check: {e}")
            return []

    def clean_title_for_comparison(self, title: str) -> str:
        """Strips series prefixes, episode numbers, and formatting to isolate core hook keywords."""
        if not title:
            return ""
        cleaned = re.sub(r"\|\s*(WR|Wrestling Revolution).*$", "", title, flags=re.IGNORECASE)
        cleaned = re.sub(r"#\d+", "", cleaned)
        cleaned = re.sub(r"[^\w\s]", " ", cleaned).lower()
        return " ".join(cleaned.split())

    def calculate_title_similarity(self, title_a: str, title_b: str) -> float:
        """Calculates token-overlap similarity between two titles (excluding boilerplate words)."""
        clean_a = self.clean_title_for_comparison(title_a)
        clean_b = self.clean_title_for_comparison(title_b)
        if not clean_a or not clean_b:
            return 0.0
        if clean_a == clean_b:
            return 1.0

        stop_words = {"and", "the", "with", "for", "plus", "part", "to", "how", "fast", "guide", "wrestling", "revolution", "wr", "can", "we"}
        words_a = [w for w in clean_a.split() if len(w) > 2 and w not in stop_words]
        words_b = [w for w in clean_b.split() if len(w) > 2 and w not in stop_words]
        tokens_a = set(words_a)
        tokens_b = set(words_b)

        if not tokens_a or not tokens_b:
            return 0.0

        intersection = tokens_a & tokens_b
        union = tokens_a | tokens_b
        jaccard = len(intersection) / len(union)
        containment = len(intersection) / min(len(tokens_a), len(tokens_b))
        score = max(jaccard, containment * 0.85)

        # Check for matching 2-word key bigrams (e.g., "steel cage", "top rope", "career contract")
        bigrams_a = {f"{words_a[i]} {words_a[i+1]}" for i in range(len(words_a) - 1)}
        bigrams_b = {f"{words_b[i]} {words_b[i+1]}" for i in range(len(words_b) - 1)}
        if bigrams_a and bigrams_b and (bigrams_a & bigrams_b):
            score = max(score, 0.55)

        return score

    def is_title_repetitive(
        self,
        candidate_title: str,
        recent_titles: List[str],
        threshold: float = 0.50,
    ) -> tuple[bool, str, float]:
        """Determines whether a candidate title is too repetitive against recently published episodes."""
        for idx, recent in enumerate(recent_titles):
            # For the most recent 3 episodes, use an even stricter threshold (0.38)
            effective_threshold = threshold if idx >= 3 else min(threshold, 0.38)
            score = self.calculate_title_similarity(candidate_title, recent)
            if score >= effective_threshold:
                return True, recent, score
        return False, "", 0.0

    def _fit_title_length(self, title: str, ep_suffix: str) -> str:
        """Ensures title strictly fits under max_title_length while preserving suffix."""
        if len(title) <= self.max_title_length:
            return title

        # Check if title has a pipe separator, e.g. "Lead Text! | LDoE #148"
        if " | " in title:
            main_part, suffix_part = title.rsplit(" | ", 1)
            suffix_str = f" | {suffix_part}"
        elif ep_suffix and ep_suffix in title:
            main_part = title.replace(ep_suffix, "").strip().rstrip("|").strip()
            suffix_str = f" | {ep_suffix}" if not ep_suffix.startswith("|") else f" {ep_suffix}"
        else:
            main_part = title
            suffix_str = f" {ep_suffix}".strip() if ep_suffix else ""

        allowed_main = self.max_title_length - len(suffix_str)
        if allowed_main <= 0:
            return title[: self.max_title_length]

        # Truncate main part at word boundary
        if len(main_part) > allowed_main:
            target_len = max(allowed_main - 3, 5)
            truncated = main_part[:target_len].rsplit(" ", 1)[0].rstrip(".,!?:;-")
            main_part = f"{truncated}..."

        fitted = f"{main_part}{suffix_str}".strip()
        if len(fitted) > self.max_title_length:
            return fitted[: self.max_title_length]
        return fitted
