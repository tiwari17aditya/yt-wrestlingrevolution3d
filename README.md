# Automated Wrestling Revolution Video Pipeline

An automated, modular, cloud-friendly workflow for processing and publishing *Wrestling Revolution* gameplay videos to YouTube.

## Overview

The pipeline automates the end-to-end publishing journey:
1. **Google Drive & Local Ingestion**: Monitors incoming gameplay video uploads (`Input/`), paginating Drive queries and sorting chronologically by mobile device recording timestamp (`ScreenRecording_MM-DD-YYYY HH-MM-SS`) with automatic historical backfill priority and strict folder containment locked to `MyDrive -> youtube-projects -> Wrestling-Revolution`.
2. **Privacy Filter First (Optional Ad/Idle Trimming)**: Runs OCR privacy scanning (`PRIVACY_SCAN_ENABLED="true"`) to blur/redact sensitive notifications and personal popups while keeping idle/delayed-time trimming disabled by default (`REMOVE_IDLE_SEGMENTS="false"`).
3. **Gameplay Context & Native YouTube Closed Captions (CC)**: Generates synchronized chapter markers and `.srt` closed captions uploaded directly to YouTube's native CC player, keeping video frames clean without burned-in visual clutter (`BURN_IN_SUBTITLES="false"`).
4. **CopyrightShield & Procedural Zero-Copyright Audio (`COPYRIGHT_SHIELD_ENABLED="true"`)**: Strips copyrighted in-game theme/entrance music (`MUTE_RAW_AUDIO="true"`, `ENABLE_BGM_SOUNDTRACK="false"`) on both Long-Form videos and Shorts, synthesizing original FFmpeg `lavfi` procedural arena ambience with pre-upload stream & trademark sanitization (`src/privacy/copyright_shield.py`).
5. **Clean Video Entry (Profile Screen Disabled)**: Defaults to `INTRO_STYLE="none"` and `EXPOSE_PLAYER_PROFILE="false"` so gameplay starts directly without profile bumpers or overlays.
6. **Zero-Copyright Procedural Outro Tail**: Appends a 9.5s *Wrestling Revolution* animated Like/Share/Subscribe outro (`assets/animations/like_share_subscribe_endcredits.mp4`) backed by procedural FFmpeg chime/pad synthesis.
7. **FFmpeg Video Composite**: Renders high-definition `1080p` 60fps YouTube-optimized MP4 output with non-intrusive Like/Subscribe toast overlays (`<Title>_Processed_<DDMMYYYY>.mp4`).
8. **Automated Companion YouTube Shorts**: Extracts highlight gameplay moments into 9:16 vertical `1080x1920` mobile Shorts with blurred stadium backdrops, Frame-1 action cuts, urgency banners, and callout badges, assigned to `Wrestling Revolution — Shorts`.
9. **AI Metadata & Mobile Title Optimization**: Crafts front-loaded YouTube titles under 55 characters with anti-repetition guards, dynamic chapter timestamps, multi-language metadata localizations, and copyright/trademark-safe pro-wrestling hashtags.
10. **YouTube Publishing, 15 Numbered Cover Templates & Playlists**: Randomly selects a cover at runtime from the 15 numbered `1280x720` templates (`01_ring_classic.jpg`–`15_ppv_stadium.jpg`, indexed in `data/thumbnails/templates/covers_manifest.json`), stamps the paint-splatter `#EP` badge and 2–3 word hook pill at top-right, and assigns custom hero artwork to both dedicated playlists.
11. **Notifications & Periodic Reporting**: Delivers Gmail API alerts upon completion/failure, plus automated weekly and monthly reports.

---

## Directory Structure

```text
yt-wrestlingrevolution3d/
├── .github/workflows/          # GitHub Actions CI/CD & Cron jobs
├── config/
│   ├── music_library.json     # 20 curated royalty-free tracks catalog
│   └── settings.example.yaml  # YAML configuration template
├── data/                      # Persistent history and tracking records
├── docs/
│   ├── ARCHITECTURE.md        # Comprehensive technical architecture
│   └── DEVELOPMENT.md         # Local setup, testing & developer workflows
├── logs/                      # Machine-readable structured logs (daily rotated)
├── scripts/                   # CLI utilities, OAuth helpers & Google Apps Script
├── src/
│   ├── ingestion/             # Google Drive API downloader & archiver
│   ├── privacy/               # Sensitive data OCR detector & frame blurrer
│   ├── subtitles/             # Event analysis & ASS/SRT caption generator
│   ├── audio/                 # Music library selector & audio mixer
│   ├── processor/             # FFmpeg wrapper & composite engine
│   ├── publisher/             # YouTube uploader & metadata generator
│   ├── notifications/         # SMTP email dispatcher & report aggregator
│   ├── storage/               # Execution history tracker
│   ├── config.py              # Central environment configuration
│   ├── exceptions.py          # Unified structured error handling
│   ├── logging_config.py      # Structured machine-readable logger
│   └── main.py                # Pipeline CLI & workflow orchestrator
├── tests/                     # Unit and integration test suite
├── .env.example               # Environment variables template
├── .gitignore                 # Git ignore rules
├── CHANGELOG.md               # Version history
└── requirements.txt           # Python dependencies
```

---

## Quickstart

### Prerequisites
- Python 3.11+
- FFmpeg 6.0+ (compiled with `libass` and `libx264`)
- Google Cloud Project with Drive API, YouTube Data API v3, and Gmail API enabled

### Google Cloud Setup (One-Time)
1. Enable **Google Drive API**, **YouTube Data API v3**, and **Gmail API** in Google Cloud Console.
2. Create an OAuth 2.0 Desktop Application Client ID.
3. Run the interactive setup helper:
   ```bash
   python scripts/setup_google_auth.py
   ```
4. This helper guides one-time browser approval, creates `config/token.json`, and prints the GitHub Secrets to configure:
   - `GCP_CLIENT_ID`
   - `GCP_CLIENT_SECRET`
   - `GCP_REFRESH_TOKEN`
   - `NOTIFICATION_RECIPIENTS`

### Google Drive Folder Architecture
The pipeline enforces a strict folder containment rule locked to `MyDrive -> youtube-projects -> Wrestling-Revolution`:
- **Input Recordings**: Place new raw gameplay recordings in `Input/`.
- **Automatic Deletion on Processing**: Once a recording is rendered and published, it is permanently deleted from `Input/` immediately to prevent duplicate runs on subsequent scheduled cron cycles.
- **Output Storage**: Published videos and companion metadata JSON are uploaded to:
  - `Output/videos/YYYY/MM/video_ddmmyyyy.mp4`
  - `Output/metadata/YYYY/MM/metadata_ddmmyyyy.json`
- **Duplicate Prevention**: Multi-layered duplicate protection:
  - YouTube channel pre-flight duplicate check prevents re-uploading identical episode titles.
  - Native MD5 checksum scanning automatically filters duplicate uploads.
  - Automatic suffix disambiguation resolves same-day output collisions (`video_ddmmyyyy_1.mp4`).

### Dedicated YouTube Playlists
All published content is strictly segregated into dedicated, algorithmically optimized playlists:
- **Main Series Walkthroughs**: `Wrestling Revolution — Official Gameplay Series` (strictly long-form episodes in ascending order)
- **YouTube Shorts**: `Wrestling Revolution — Shorts` (viral 9:16 vertical clips, brutal knockouts, top-rope finishers, steel cage chaos)

To sync all historical and current Shorts into the dedicated Shorts playlist:
```bash
python scripts/sync_shorts_playlist.py
# or via main CLI:
python -m src.main sync-shorts
```

### Monthly Channel & Video Hygiene
Audit channel uploads for broken renders, truncations, duplicate titles, and playlist isolation on a 30-day recurring cadence:
```bash
# Check monthly hygiene cadence status
python -m src.main hygiene

# Run full hygiene audit and cleanup via skill
/channel-hygiene
```

### Running the Pipeline
```bash
# Continuous local watcher daemon (checks Google Drive Input every 60s)
python -m src.main watch --interval 60

# Inspect Drive Input without processing (dry run)
python -m src.main drive-cron --dry-run

# Run scheduled Drive ingestion and processing once
python -m src.main drive-cron --limit 1

# Process a specific local video directly (with optional --delete-input, --keep-input, or --premiere)
python -m src.main process --input "sample_gameplay.mp4" --local [--delete-input | --keep-input] [--force] [--premiere]

# Generate non-repetitive YouTube Community Tab poll & teaser draft
python -m src.main community-post
python scripts/generate_community_post.py --episode 164

# Automatically sync Google Cloud credentials to GitHub Actions repository secrets
python scripts/sync_github_secrets.py
```

### Production CLI Tools & Operations

```bash
# Playlist Management (Audit, Chronological Sorting #1 -> #N, and Deduplication)
python scripts/manage_playlist.py --audit
python scripts/manage_playlist.py --sort
python scripts/manage_playlist.py --dedup

# Vertical YouTube Shorts 2.0 (9:16 Safe-Zone, Burned Captions, Fit/Zoom) Auto-Clipper
python scripts/generate_short.py --video data/output/gameplay.mp4 --start 45.0 --duration 35.0 --episode 12 --crop-mode fit

# Inspect Scheduled YouTube Release Queue
python -m src.main queue-status
python -m src.main queue-status --sync

# Cinematic Animated Outro Tail with Smooth Fade-Out/In Transition
python scripts/generate_animated_outro.py

# Sync Static Video & Audio Assets with Google Drive
python -m src.main sync-assets --download   # Pull missing assets from Drive
python -m src.main sync-assets --upload     # Mirror local assets to Drive

# Channel Video Duration Distribution Analysis
python scripts/analyze_video_durations.py

# Channel Growth & Retention Performance Digest
python scripts/generate_channel_digest.py
python scripts/generate_channel_digest.py --email

# Creator Engagement First Comments Manager
python scripts/post_engagement_comments.py --video-id <ID> --episode <NUM>
python scripts/post_engagement_comments.py --all-episodes

# Multi-Language Closed Captions (.srt) Uploader (EN, RU, PT, ES)
python scripts/upload_video_captions.py --video-id <ID>

# Publish Reach-Maximized Sample Demonstration Video
python scripts/publish_sample_reach_video.py --privacy unlisted

# Weekly & Monthly Pipeline & Growth Reports
python scripts/generate_weekly_report.py --days 7 --email
python scripts/generate_monthly_report.py --days 30 --email

# Single-Folder Gmail Rules Cleanup & XML Sync
python scripts/setup_gmail_rules.py --apply

# High-CTR Cinematic Grunge Thumbnail Engine
python scripts/generate_thumbnail.py --episode 13 --upload --video-id <ID>
```

### GitHub Actions Automation
- **Video Processing & Scheduling** (`.github/workflows/scheduled_pipeline.yml`): Runs weekdays at **3:00 PM IST** (`09:30 UTC`) and **7:00 PM IST** (`13:30 UTC`), and weekends at **11:00 AM, 2:00 PM, 5:00 PM, and 8:00 PM IST** (`cron: '*/30 * * * *'` Drive polling). Connects to `MyDrive/youtube-projects/Wrestling-Revolution/Input`, renders with original gameplay audio, randomly picks from 15 numbered cover templates (`01`–`15`), schedules on YouTube (`2/day` weekdays, `3/day` weekends), cleans Drive `Input`, and emails notifications routed to the `Wrestling Revolution` Gmail folder.
- **Weekly & Monthly Reports** (`.github/workflows/weekly_report.yml` on Sundays `09:00 UTC` & `.github/workflows/monthly_report.yml` on the 1st of every month `09:00 UTC`): Archives Markdown reports to `reports/weekly/` and `reports/monthly/` and dispatches `[WEEKLY REPORT]` / `[MONTHLY REPORT]` HTML email summaries.

---

## Documentation Links

- [System Architecture](docs/ARCHITECTURE.md)
- [Copyright Protection & Remediation](docs/COPYRIGHT_PROTECTION.md)
- [Developer Guide & Testing](docs/DEVELOPMENT.md)
- [Gmail Single-Folder Filter Setup](docs/GMAIL_FILTER_SETUP.md)
- [Changelog](CHANGELOG.md)

---

## License

This project is licensed under the MIT Open Source License.
