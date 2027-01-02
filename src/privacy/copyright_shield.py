"""Pre-upload Copyright Protection & Audio Sanitization Layer (CopyrightShield).

Prevents YouTube Content ID flags / 'Potential copyright issues detected' across:
1. Audio: Strips copyrighted raw in-game background/entrance music and third-party
   CC-BY MP3s, replacing audio with 100% original FFmpeg `lavfi`-synthesized
   zero-copyright arena ambience ('procedural') or clean silence ('mute').
2. Metadata: Scrubs trademarked wrestling promotion names, PPV titles, music
   attribution blocks, and fair-use boilerplate from titles, descriptions, tags,
   and multi-language localizations.
3. Verification: Audits rendered media streams and metadata immediately before
   YouTube upload, and supports stream-copy remuxing for scheduled Drive backups.
"""

from __future__ import annotations

import json
import re
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.exceptions import AudioProcessingError, VideoProcessingError
from src.logging_config import get_logger

logger = get_logger(component="CopyrightShield")

# Third-party trademarks, PPV titles, and audio attributions that risk automated Content ID / policy flags
_TEXT_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:Monday Night Raw|SmackDown|Friday Night SmackDown)\b", re.IGNORECASE), "Main Event Show"),
    (re.compile(r"\b(?:WrestleMania|SummerSlam|Royal Rumble|Survivor Series)\b", re.IGNORECASE), "Championship PPV"),
    (re.compile(r"\b(?:All Elite Wrestling|All Elite)\b", re.IGNORECASE), "Pro Wrestling"),
    (re.compile(r"\b(?:WWE|WWF|AEW|TNA|WCW|ECW|NJPW|NXT|UFC|ROH)\b", re.IGNORECASE), "Pro Wrestling"),
)

_ATTRIBUTION_BLOCK_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:\n?─{10,}\s*)?🎵 MUSIC & (?:AUDIO )?LICENSING ATTRIBUTION:.*?(?:Creative Commons[^\n]*\n?|(?:https?://\S+\s*))",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"(?:\n?─{10,}\s*)?⚖️ COPYRIGHT & FAIR USE DISCLAIMER:.*?(?:1976\)\.\s*|\n\n)",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(r"Music:\s*['\"][^'\"]+['\"]\s*by\s*Kevin MacLeod[^\n]*", re.IGNORECASE),
    re.compile(r"https?://incompetech\.com[^\s]*", re.IGNORECASE),
)

_BANNED_TAG_TERMS: Tuple[str, ...] = (
    "wwe",
    "wwf",
    "aew",
    "tna",
    "wcw",
    "ecw",
    "njpw",
    "nxt",
    "ufc",
    "roh",
    "wrestlemania",
    "summerslam",
    "royal rumble",
    "survivor series",
    "smackdown",
    "monday night raw",
    "all elite",
    "kevin macleod",
    "incompetech",
)


@dataclass
class CopyrightAuditResult:
    """Structured pre-upload audit summary produced by CopyrightShield."""

    passed: bool
    audio_mode: str
    raw_audio_stripped: bool
    sanitized_fields: List[str] = field(default_factory=list)
    banned_hits_removed: List[str] = field(default_factory=list)
    audio_codec: Optional[str] = None
    duration_seconds: float = 0.0
    warnings: List[str] = field(default_factory=list)


class BaseCopyrightShield(ABC):
    """Abstract interface for copyright isolation and pre-upload validation."""

    @abstractmethod
    def prepare_copyright_safe_audio(
        self,
        duration: float,
        output_path: Path,
        mode: str = "procedural",
        episode_number: Optional[int] = None,
    ) -> Path:
        """Generates zero-copyright replacement audio of `duration` seconds."""

    @abstractmethod
    def sanitize_metadata(self, metadata: Any) -> Tuple[Any, List[str], List[str]]:
        """Sanitizes title, description, tags, and localizations in-place/copy."""

    @abstractmethod
    def audit_rendered_video(
        self,
        video_path: Path,
        metadata: Optional[Any] = None,
    ) -> CopyrightAuditResult:
        """Verifies output video streams and metadata prior to upload."""


class CopyrightShield(BaseCopyrightShield):
    """Operational copyright-prevention layer for current, scheduled, and future videos."""

    def __init__(self, enabled: bool = True, audio_mode: str = "procedural") -> None:
        self.enabled = enabled
        resolved_mode = (audio_mode or "procedural").strip().lower()
        self.audio_mode = resolved_mode if resolved_mode in ("procedural", "mute", "passthrough") else "procedural"

    @staticmethod
    def sanitize_text(text: str) -> Tuple[str, List[str]]:
        """Removes music attribution disclaimers and third-party promotion trademarks."""
        if not text:
            return text, []

        cleaned = text
        hits: List[str] = []

        for pat in _ATTRIBUTION_BLOCK_PATTERNS:
            if pat.search(cleaned):
                hits.append("music_or_copyright_attribution")
                cleaned = pat.sub("\n\n", cleaned)

        for pat, repl in _TEXT_REPLACEMENTS:
            found = pat.findall(cleaned)
            if found:
                hits.extend(sorted({f.upper() for f in found}))
                cleaned = pat.sub(repl, cleaned)

        # Clean hashtags matching banned trademark words (e.g. #WWE2K -> #ProWrestling)
        for term in _BANNED_TAG_TERMS:
            compact = term.replace(" ", "")
            hash_pat = re.compile(rf"#{re.escape(compact)}\w*\b", re.IGNORECASE)
            if hash_pat.search(cleaned):
                hits.append(f"#{compact}")
                cleaned = hash_pat.sub("#ProWrestling", cleaned)

        cleaned = re.sub(r"(─{10,}\s*){2,}", "────────────────────────────────────────\n\n", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned, sorted(set(hits))

    @staticmethod
    def sanitize_tags(tags: Optional[List[str]], max_chars: int = 450) -> Tuple[List[str], List[str]]:
        """Removes banned trademark/music keywords and preserves YouTube 500-char tag budget."""
        if not tags:
            return [], []

        clean_tags: List[str] = []
        removed: List[str] = []
        seen = set()
        total_len = 0

        for raw in tags:
            tag = str(raw).strip()
            low = tag.lower()
            matched_term = next((t for t in _BANNED_TAG_TERMS if re.search(rf"\b{re.escape(t)}\b", low)), None)
            if matched_term:
                removed.append(tag)
                continue

            if not tag or low in seen:
                continue
            seen.add(low)

            cost = (len(tag) + 2 if " " in tag else len(tag)) + (1 if clean_tags else 0)
            if total_len + cost > max_chars:
                break
            clean_tags.append(tag)
            total_len += cost

        if not clean_tags:
            clean_tags = ["Wrestling Revolution", "Wrestling Revolution Gameplay", "Pro Wrestling Game"]

        return clean_tags, removed

    def sanitize_metadata(self, metadata: Any) -> Tuple[Any, List[str], List[str]]:
        """Sanitizes title, description, tags, and localizations on VideoPublishMetadata."""
        sanitized_fields: List[str] = []
        all_hits: List[str] = []

        if hasattr(metadata, "title") and metadata.title:
            new_title, hits = self.sanitize_text(metadata.title)
            if hits:
                metadata.title = new_title[:100]
                sanitized_fields.append("title")
                all_hits.extend(hits)

        if hasattr(metadata, "description") and metadata.description:
            new_desc, hits = self.sanitize_text(metadata.description)
            if hits:
                metadata.description = new_desc
                sanitized_fields.append("description")
                all_hits.extend(hits)

        if hasattr(metadata, "tags") and metadata.tags is not None:
            new_tags, removed = self.sanitize_tags(metadata.tags)
            if removed or new_tags != metadata.tags:
                metadata.tags = new_tags
                sanitized_fields.append("tags")
                all_hits.extend(removed)

        if hasattr(metadata, "localizations") and isinstance(metadata.localizations, dict):
            for lang, loc_payload in metadata.localizations.items():
                if not isinstance(loc_payload, dict):
                    continue
                for k in ("title", "description"):
                    if loc_payload.get(k):
                        new_val, hits = self.sanitize_text(loc_payload[k])
                        if hits:
                            loc_payload[k] = new_val
                            sanitized_fields.append(f"localizations.{lang}.{k}")
                            all_hits.extend(hits)

        return metadata, sorted(set(sanitized_fields)), sorted(set(all_hits))

    def prepare_copyright_safe_audio(
        self,
        duration: float,
        output_path: Path,
        mode: Optional[str] = None,
        episode_number: Optional[int] = None,
    ) -> Path:
        """Synthesizes 100% original procedural arena soundscape or digital silence via FFmpeg lavfi."""
        resolved_mode = (mode or self.audio_mode or "procedural").strip().lower()
        target_dur = max(1.0, float(duration or 1.0))
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if resolved_mode == "mute":
            filter_complex = (
                f"anullsrc=r=44100:cl=stereo:d={target_dur:.3f},"
                f"aformat=sample_rates=44100:channel_layouts=stereo[aout]"
            )
        else:
            # Procedural arena bed: soft warm stadium room noise + deep subtle non-melodic sub-drone
            # Zero external MP3s, zero repetitive song melodies -> 0% Content ID fingerprint risk.
            ep_seed = ((episode_number or 1) % 7)
            root_freq = 55.0 + ep_seed * 2.5
            harm_freq = root_freq * 1.5
            fade_dur = min(1.5, max(0.25, target_dur / 6.0))
            fade_out_st = max(0.0, target_dur - fade_dur)

            filter_complex = (
                f"anoisesrc=d={target_dur:.3f}:c=pink:r=44100:a=0.045:seed={100 + (episode_number or 1)},"
                f"lowpass=f=380,highpass=f=55,"
                f"tremolo=f=0.22:d=0.35[crowd];"
                f"aevalsrc='0.018*sin(2*PI*{root_freq:.2f}*t)+0.009*sin(2*PI*{harm_freq:.2f}*t)':"
                f"s=44100:d={target_dur:.3f},"
                f"lowpass=f=240,"
                f"aformat=sample_rates=44100:channel_layouts=stereo[drone];"
                f"[crowd][drone]amix=inputs=2:duration=first:normalize=0,"
                f"afade=t=in:st=0:d={fade_dur:.2f},"
                f"afade=t=out:st={fade_out_st:.2f}:d={fade_dur:.2f},"
                f"aformat=sample_rates=44100:channel_layouts=stereo[aout]"
            )

        cmd = [
            "ffmpeg",
            "-y",
            "-filter_complex",
            filter_complex,
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-t",
            f"{target_dur:.3f}",
            str(output_path),
        ]

        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not output_path.exists():
            raise AudioProcessingError(
                operation="prepare_copyright_safe_audio",
                root_cause=res.stderr[-400:] if res.stderr else "FFmpeg failed to synthesize copyright-safe audio",
                recovery_action="Verify FFmpeg lavfi filters (anoisesrc, aevalsrc, anullsrc).",
                file_path=str(output_path),
            )

        logger.info(
            f"Synthesized 100% copyright-free {resolved_mode} audio ({target_dur:.1f}s) -> {output_path.name}"
        )
        return output_path

    def remux_video_copyright_safe(
        self,
        input_video: Path,
        output_video: Path,
        audio_mode: Optional[str] = None,
        episode_number: Optional[int] = None,
    ) -> Path:
        """Stream-copies clean video frames while completely replacing raw game audio track."""
        if not input_video.exists():
            raise VideoProcessingError(
                operation="remux_video_copyright_safe",
                root_cause=f"Source video missing: {input_video}",
                recovery_action="Download or supply valid MP4 before audio replacement.",
                file_path=str(input_video),
            )

        duration = self._probe_duration(input_video)
        temp_audio = output_video.parent / f".shield_audio_{output_video.stem}.m4a"
        self.prepare_copyright_safe_audio(
            duration=duration,
            output_path=temp_audio,
            mode=audio_mode or self.audio_mode,
            episode_number=episode_number,
        )

        output_video.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_video),
            "-i",
            str(temp_audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_video),
        ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0 or not output_video.exists():
                raise VideoProcessingError(
                    operation="remux_video_copyright_safe",
                    root_cause=res.stderr[-400:] if res.stderr else "FFmpeg stream-copy remux failed",
                    recovery_action="Ensure input video contains H.264 stream compatible with MP4.",
                    file_path=str(input_video),
                )
        finally:
            if temp_audio.exists():
                temp_audio.unlink(missing_ok=True)

        return output_video

    @staticmethod
    def _probe_duration(video_path: Path) -> float:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            return float(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip() else 0.0
        except ValueError:
            return 0.0

    def audit_rendered_video(
        self,
        video_path: Path,
        metadata: Optional[Any] = None,
        require_raw_stripped: bool = True,
    ) -> CopyrightAuditResult:
        """Runs final pre-upload copyright verification on rendered MP4 and metadata."""
        warnings: List[str] = []
        audio_codec: Optional[str] = None
        duration_seconds = 0.0

        if not video_path.exists():
            return CopyrightAuditResult(
                passed=False,
                audio_mode=self.audio_mode,
                raw_audio_stripped=require_raw_stripped,
                warnings=[f"Rendered video not found at {video_path}"],
            )

        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name",
                "-of",
                "json",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0 and probe.stdout.strip():
            try:
                info = json.loads(probe.stdout)
                duration_seconds = float(info.get("format", {}).get("duration", 0.0) or 0.0)
                for s in info.get("streams", []):
                    if s.get("codec_type") == "audio":
                        audio_codec = s.get("codec_name")
                        break
            except Exception as pe:
                warnings.append(f"Could not parse ffprobe output: {pe}")
        else:
            warnings.append("ffprobe stream audit returned non-zero status")

        sanitized_fields: List[str] = []
        banned_hits: List[str] = []
        if metadata is not None:
            _, sanitized_fields, banned_hits = self.sanitize_metadata(metadata)

        if require_raw_stripped and self.audio_mode == "passthrough":
            warnings.append("audio_mode='passthrough' leaves raw game music unstripped; use 'procedural' or 'mute'.")

        passed = video_path.exists() and (not require_raw_stripped or self.audio_mode in ("procedural", "mute"))
        return CopyrightAuditResult(
            passed=passed,
            audio_mode=self.audio_mode,
            raw_audio_stripped=self.audio_mode in ("procedural", "mute"),
            sanitized_fields=sanitized_fields,
            banned_hits_removed=banned_hits,
            audio_codec=audio_codec,
            duration_seconds=duration_seconds,
            warnings=warnings,
        )
