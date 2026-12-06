"""Unit tests for Gemini Vision event analyzer and Title Anti-Repetition Guard."""

import json
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.subtitles.event_analyzer import SubtitleGenerator, GameplayEvent
from src.publisher.title_manager import TitleManager, TitlePackage


@dataclass
class DummyEvent:
    description: str
    start_time: float
    action_type: str = "base"


def test_title_similarity_computation():
    tm = TitleManager()

    t1 = "Career Contract & Negotiation! | WR #65"
    t2 = "Career Contract & Negotiation! | WR #66"
    assert tm.calculate_title_similarity(t1, t2) >= 0.85

    t3 = "Backstage Promo & Gym Training! | WR #64"
    t4 = "Backstage Promo & Roster Prep! | WR #65"
    assert tm.calculate_title_similarity(t3, t4) >= 0.50

    t5 = "Fastest Way to Win Steel Cage | WR #66"
    assert tm.calculate_title_similarity(t1, t5) < 0.20


def test_title_anti_repetition_guard_triggers_rotation(tmp_path):
    tracker_file = tmp_path / "series_tracker.json"
    initial_tracker = {
        "series_name": "Wrestling Revolution",
        "current_episode": 66,
        "completed_episodes": [
            {
                "episode": 64,
                "title": "Backstage Locker Brawl & Promo! | WR #64",
                "video_id": "vid64",
            },
            {
                "episode": 65,
                "title": "Big Career Contract & Max Stat Gym Training! | WR #65",
                "video_id": "vid65",
            },
        ],
    }
    tracker_file.write_text(json.dumps(initial_tracker), encoding="utf-8")

    tm = TitleManager(
        tracker_file=tracker_file,
        title_style="action_hook",
        episode_numbering=True,
    )

    events = [
        DummyEvent(description="Big Career Contract", start_time=0.0),
        DummyEvent(description="Max Stat Gym Training", start_time=45.0),
    ]

    pkg = tm.generate_titles(events=events, episode_number=66)

    assert pkg.anti_repetition_applied is True
    assert pkg.similarity_score >= 0.50
    assert pkg.avoided_recent_title != ""
    assert pkg.primary_title != "Big Career Contract & Max Stat Gym Training! | WR #66"
    assert "#66" in pkg.primary_title


def test_title_anti_repetition_guard_passes_unique_title(tmp_path):
    tracker_file = tmp_path / "series_tracker.json"
    initial_tracker = {
        "series_name": "Wrestling Revolution",
        "current_episode": 66,
        "completed_episodes": [
            {
                "episode": 65,
                "title": "Big Career Contract & Max Stat Gym Training! | WR #65",
                "video_id": "vid65",
            },
        ],
    }
    tracker_file.write_text(json.dumps(initial_tracker), encoding="utf-8")

    tm = TitleManager(
        tracker_file=tracker_file,
        title_style="action_hook",
        episode_numbering=True,
    )

    events = [
        DummyEvent(description="Steel Cage Championship Match", start_time=10.0),
        DummyEvent(description="Top Rope Diving Finisher", start_time=60.0),
    ]

    pkg = tm.generate_titles(events=events, episode_number=66)
    assert pkg.anti_repetition_applied is False
    assert "Steel Cage" in pkg.primary_title


def test_gemini_vision_event_analyzer_success(tmp_path):
    video_path = tmp_path / "sample.mp4"
    video_path.touch()

    sub_engine = SubtitleGenerator(gemini_api_key="mock_api_key", model_name="gemini-2.5-flash")

    mock_json_response = json.dumps([
        {
            "timestamp": 0.0,
            "action_type": "entrance",
            "description": "Main Event Ring Entrance",
        },
        {
            "timestamp": 45.0,
            "action_type": "combat",
            "description": "Steel Cage Suplex Clash",
        },
        {
            "timestamp": 90.0,
            "action_type": "finisher",
            "description": "Top Rope Diving Finisher",
        },
    ])

    mock_resp = MagicMock()
    mock_resp.text = mock_json_response

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_resp

    with patch("src.subtitles.event_analyzer.SubtitleGenerator.extract_frame_bytes", return_value=b"fake_jpeg_bytes"):
        with patch("google.genai.Client", return_value=mock_client):
            events = sub_engine.analyze_events(video_path)

    assert len(events) == 3
    assert events[0].description == "Main Event Ring Entrance"
    assert events[0].action_type == "entrance"
    assert events[1].description == "Steel Cage Suplex Clash"
    assert events[1].action_type == "combat"
    assert events[2].description == "Top Rope Diving Finisher"
    assert events[2].action_type == "finisher"


def test_gemini_vision_event_analyzer_fallback_on_error(tmp_path):
    video_path = tmp_path / "sample.mp4"
    video_path.touch()

    sub_engine = SubtitleGenerator(gemini_api_key="mock_api_key", model_name="gemini-2.5-flash")

    with patch("src.subtitles.event_analyzer.SubtitleGenerator.extract_frame_bytes", return_value=b"fake_jpeg_bytes"):
        with patch("google.genai.Client", side_effect=Exception("Rate limit reached")):
            with patch("src.subtitles.event_analyzer.SubtitleGenerator.analyze_frame_signature", return_value=("Main Event Matchup", "combat")):
                events = sub_engine.analyze_events(video_path)

    assert len(events) > 0
    descriptions = [e.description for e in events]
    assert not any("Part 2" in d for d in descriptions)


def test_title_manager_prioritizes_high_impact_events_over_home_base(tmp_path):
    """Ensure Championship/Cage/Finisher events headline over initial Career Menu ops."""
    tracker_file = tmp_path / "series_tracker.json"
    tracker_file.write_text(json.dumps({"current_episode": 10, "completed_episodes": []}), encoding="utf-8")

    tm = TitleManager(tracker_file=tracker_file, max_title_length=55)
    events = [
        DummyEvent(description="Career Contract & Negotiation", start_time=0.0, action_type="career"),
        DummyEvent(description="Roster & Gimmick Prep", start_time=15.0, action_type="career"),
        DummyEvent(description="Gym Stat Training Session", start_time=45.0, action_type="training"),
        DummyEvent(description="Steel Cage Championship Match", start_time=180.0, action_type="championship"),
        DummyEvent(description="Top Rope Diving Splash", start_time=420.0, action_type="finisher"),
    ]
    pkg = tm.generate_titles(events=events, episode_number=10)
    assert "Contract" not in pkg.primary_title
    assert any(k in pkg.primary_title for k in ("Steel Cage", "Top Rope", "Championship"))
