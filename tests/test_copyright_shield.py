"""Tests for CopyrightShield pre-upload audio isolation, metadata sanitization, and render safety."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

from src.privacy.copyright_shield import CopyrightShield
from src.processor.shorts_generator import ShortsGenerator
from src.processor.video_processor import VideoProcessor
from src.publisher.youtube_client import VideoPublishMetadata


def _make_sample_mp4(path: Path, duration: float = 2.0) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f", "lavfi", "-i", f"color=c=black:s=640x360:d={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-c:a", "aac",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"Sample MP4 failed: {res.stderr}"
    return path


def test_copyright_shield_sanitizes_trademarks_tags_and_localizations():
    shield = CopyrightShield(enabled=True, audio_mode="procedural")
    meta = VideoPublishMetadata(
        title="WWE WrestleMania Main Event | WR #12",
        description=(
            "Watch this AEW vs WWE clash!\n\n"
            "🎵 MUSIC & LICENSING ATTRIBUTION: 'Wallpaper' by Kevin MacLeod https://creativecommons.org/licenses/by/4.0/\n"
            "⚖️ COPYRIGHT & FAIR USE DISCLAIMER: protected under Fair Use (Section 107 of the US Copyright Act 1976).\n"
            "#WWE #AEW #WrestlingRevolution"
        ),
        tags=["Wrestling Revolution", "WWE", "WrestleMania", "AEW", "MDickie"],
        localizations={
            "es": {"title": "Combate WWE SmackDown", "description": "Mejor lucha WWE #WWE"},
        },
    )

    cleaned, fields, hits = shield.sanitize_metadata(meta)
    assert "WWE" not in cleaned.title
    assert "WrestleMania" not in cleaned.title
    assert "Kevin MacLeod" not in cleaned.description
    assert "FAIR USE" not in cleaned.description
    assert "WWE" not in cleaned.tags
    assert "WrestleMania" not in cleaned.tags
    assert "WWE" not in cleaned.localizations["es"]["title"]
    assert "title" in fields and "description" in fields and "tags" in fields
    assert len(hits) >= 3


def test_copyright_shield_synthesizes_audio_and_remuxes_video(tmp_path):
    shield = CopyrightShield(enabled=True, audio_mode="procedural")
    src_mp4 = _make_sample_mp4(tmp_path / "src_game.mp4", duration=2.0)
    out_mp4 = tmp_path / "clean_remux.mp4"

    shield.remux_video_copyright_safe(src_mp4, out_mp4, audio_mode="procedural", episode_number=5)
    assert out_mp4.exists()

    audit = shield.audit_rendered_video(out_mp4)
    assert audit.passed is True
    assert audit.raw_audio_stripped is True
    assert audit.audio_codec == "aac"
    assert audit.duration_seconds >= 1.5

    # Also test silent mode synthesis
    mute_audio = shield.prepare_copyright_safe_audio(1.5, tmp_path / "silent.m4a", mode="mute")
    assert mute_audio.exists() and mute_audio.stat().st_size > 0


def test_video_processor_mute_raw_audio_without_bgm_strips_raw_stream(tmp_path):
    vp = VideoProcessor()
    cmd = vp.build_ffmpeg_command(
        input_video=tmp_path / "in.mp4",
        output_video=tmp_path / "out.mp4",
        music_file=None,
        outro_video=None,
        mute_raw_audio=True,
    )
    joined = " ".join(cmd)
    assert "anullsrc=" in joined
    assert "0:a?" not in joined


def test_shorts_generator_supports_replacement_audio_and_mute(tmp_path):
    shield = CopyrightShield(enabled=True, audio_mode="procedural")
    src_mp4 = _make_sample_mp4(tmp_path / "main.mp4", duration=3.0)
    repl_audio = shield.prepare_copyright_safe_audio(2.0, tmp_path / "arena.m4a", mode="procedural")
    short_out = tmp_path / "short_clean.mp4"

    sg = ShortsGenerator(output_dir=tmp_path)
    sg.generate_short(
        input_video=src_mp4,
        output_path=short_out,
        start_time=0.0,
        duration=2.0,
        headline="MAIN EVENT",
        subtitle="CHAMPIONSHIP CLASH",
        episode_number=10,
        burn_captions=False,
        mute_raw_audio=True,
        replacement_audio=repl_audio,
    )
    assert short_out.exists()
    audit = shield.audit_rendered_video(short_out)
    assert audit.passed is True
    assert audit.audio_codec == "aac"
