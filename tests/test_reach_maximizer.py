"""Unit tests for the audience reach maximization features.

Covers:
- Search-friendly guide/tutorial titles (+37% retention formula).
- Context-aware pinned engagement comments and grind empathy prompts.
- Viral moments detection for YouTube Shorts (fails, panic, rare crate unboxing).
"""

from dataclasses import dataclass
from src.publisher.title_manager import TitleManager, TitlePackage
from src.publisher.youtube_client import YouTubeClient
from src.processor.shorts_generator import ShortsGenerator


@dataclass
class DummyEvent:
    description: str
    start_time: float


def test_title_manager_search_guide_formula():
    tm = TitleManager(title_style="search_guide", episode_numbering=True)

    # Test Steel Cage event
    events = [
        DummyEvent(description="Main Event Entrance", start_time=10.0),
        DummyEvent(description="Steel Cage Championship Match", start_time=45.0),
    ]
    pkg = tm.generate_titles(events=events, episode_number=5)

    assert "Fastest Way to Win Steel Cage" in pkg.search_guide
    assert pkg.primary_title == pkg.search_guide
    assert "#5" in pkg.primary_title
    assert len(pkg.primary_title) <= 100

    # Test Championship event
    events_title = [
        DummyEvent(description="World Championship Belt Match", start_time=20.0),
    ]
    pkg_title = tm.generate_titles(events=events_title, episode_number=6)
    assert "How to Win Championship Gold" in pkg_title.search_guide


def test_engagement_comment_context_selection():
    client = YouTubeClient()

    # When championship event is present
    title_events = [DummyEvent(description="World Championship Title Defense", start_time=30.0)]
    class FakeCommentThreads:
        def __init__(self):
            self.posted_text = []

        def insert(self, part, body):
            self.posted_text.append(body["snippet"]["topLevelComment"]["snippet"]["textOriginal"])
            class Exec:
                def execute(self):
                    return {"id": "comment_123"}
            return Exec()

    ct_instance = FakeCommentThreads()

    class FakeYouTube:
        def commentThreads(self):
            return ct_instance

    fake_yt = FakeYouTube()

    cid = client.post_engagement_comment(
        youtube=fake_yt,
        video_id="TEST_VID",
        episode_number=7,
        events=title_events,
    )

    assert cid == "comment_123"
    assert len(ct_instance.posted_text) == 1
    assert "championship belt" in ct_instance.posted_text[0].lower()


def test_shorts_generator_auto_detect_viral_moment():
    gen = ShortsGenerator()

    # Test knockout/hardcore detection
    fail_events = [
        DummyEvent(description="Ring Entrance", start_time=20.0),
        DummyEvent(description="Brutal Steel Chair Knockout at ringside", start_time=75.0),
    ]
    viral_data = gen.auto_detect_viral_moment(fail_events, min_start=30.0)

    assert viral_data["hook_type"] == "fail_panic"
    assert viral_data["headline"] == "BRUTAL BOTCH?!"
    assert viral_data["start_time"] == 75.0

    # Test championship / finisher detection
    loot_events = [
        DummyEvent(description="Promo segment", start_time=15.0),
        DummyEvent(description="World Championship Title Finisher Pinfall", start_time=60.0),
    ]
    loot_data = gen.auto_detect_viral_moment(loot_events, min_start=30.0)

    assert loot_data["hook_type"] == "rare_loot"
    assert loot_data["headline"] == "NEW CHAMPION?!"
    assert loot_data["start_time"] == 60.0
