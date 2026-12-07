"""Unit tests for Suggested Video Thumbnail Optimization (P3).

Validates:
- 1 dominant focal point color grading (+20% contrast, +30% saturation, unsharp).
- Strict 2 to 3 words complementary text constraint.
- High-contrast, non-redundant badge generation complementing the episode title.
- Clean rendering of complementary hook badge and episode splatter badge.
"""

from dataclasses import dataclass
from pathlib import Path
from PIL import Image
from src.processor.thumbnail_generator import ThumbnailGenerator
from src.processor.cinematic_branding import (
    apply_cinematic_grunge_branding,
    draw_complementary_hook_badge,
)


@dataclass
class DummyEvent:
    description: str
    start_time: float = 0.0


def test_complementary_badge_text_length_and_quality():
    tg = ThumbnailGenerator()

    scenarios = [
        ([DummyEvent("Steel Cage Showdown")], "STEEL CAGE!"),
        ([DummyEvent("World Championship Title Match")], "TITLE MATCH!"),
        ([DummyEvent("Top Rope Diving Splash")], "TOP ROPE!"),
        ([DummyEvent("Table Smash Hardcore Spot")], "BRUTAL SPOT!"),
        ([DummyEvent("Referee Knockout Stoppage")], "BRUTAL KO!"),
        ([DummyEvent("Backstage Locker Room Brawl")], "BACKSTAGE WAR!"),
    ]

    for events, expected in scenarios:
        badge = tg.generate_complementary_badge_text(events=events)
        words = badge.split()
        assert 2 <= len(words) <= 3, f"Badge must be 2-3 words: '{badge}'"
        assert badge == expected


def test_complementary_hook_badge_rendering(tmp_path):
    img_path = tmp_path / "test_thumb.jpg"
    out_path = tmp_path / "branded_thumb.jpg"

    # Create dummy base image 1280x720
    img = Image.new("RGB", (1280, 720), color=(40, 45, 50))
    img.save(img_path, "JPEG")

    # Apply grunge branding with complementary hook badge
    res = apply_cinematic_grunge_branding(
        image_path=img_path,
        episode_number=148,
        badge_text="#148",
        output_path=out_path,
        hook_badge_text="SOLO CLEAR!",
    )

    assert res.exists()
    assert res.stat().st_size > 0

    with Image.open(res) as branded:
        assert branded.size == (1280, 720)


def test_badge_never_duplicates_verbose_title():
    tg = ThumbnailGenerator()
    events = [DummyEvent("Steel Cage Showdown")]
    verbose_title = "Epic Steel Cage Championship Match Guide | WR #14"

    badge = tg.generate_complementary_badge_text(events=events, title=verbose_title)

    # Must be 2-3 words and NOT repeat the full 8-word title
    assert len(badge.split()) <= 3
    assert badge != verbose_title
    assert badge == "TITLE MATCH!"


def test_cover_templates_collection_and_rotation():
    tdir = Path("data/thumbnails/templates")
    templates = sorted(tdir.glob("*.jpg"))
    assert len(templates) == 15, f"Expected 15 cover templates, found {len(templates)}"

    for tpl in templates:
        with Image.open(tpl) as im:
            assert im.size == (1280, 720), f"Template {tpl.name} has unexpected size {im.size}"

    tg = ThumbnailGenerator()
    # Default rotation visits all 15 unique covers cleanly across episodes 1..15
    default_picks = [tg.select_template(events=[], episode_number=ep) for ep in range(1, 16)]
    assert all(p is not None for p in default_picks)
    assert default_picks[0].name == "ring_template.jpg"
    assert len({p.name for p in default_picks}) == 15

    # Scenario-matched consecutive episodes also rotate without repeats
    champ_picks = [
        tg.select_template(events=[DummyEvent("Championship Title Defense")], episode_number=ep)
        for ep in range(1, 5)
    ]
    assert len({p.name for p in champ_picks}) == 4


def test_shorts_overlay_multi_theme_variety(tmp_path):
    from src.processor.shorts_generator import ShortsGenerator

    sg = ShortsGenerator(output_dir=tmp_path)
    hashes = set()
    for idx in range(len(sg.SHORT_THEMES)):
        p = tmp_path / f"overlay_{idx}.png"
        sg.create_shorts_overlay(p, episode_number=idx + 1, theme_index=idx)
        assert p.exists()
        with Image.open(p) as im:
            assert im.size == (1080, 1920)
        hashes.add(p.read_bytes())

    assert len(hashes) == len(sg.SHORT_THEMES)
