# Wrestling Revolution — Copyright Protection & Remediation Guide

## Why "Potential Copyright Issues Detected" Occurred
*Wrestling Revolution 3D* gameplay recordings (`MUTE_RAW_AUDIO=false`) pass through raw in-game background theme music and entrance songs into both full episodes and Shorts. YouTube's pre-publish Content ID Check flags those in-game audio loops across uploaded and scheduled videos.

---

## 1. Future Videos — Automatic `CopyrightShield` Layer
Enabled by default in [src/config.py](../src/config.py), `.env`, `.env.example`, and [.github/workflows/scheduled_pipeline.yml](../.github/workflows/scheduled_pipeline.yml):

```env
COPYRIGHT_SHIELD_ENABLED="true"
COPYRIGHT_AUDIO_MODE="procedural"   # procedural (0% Content ID risk) | mute
COPYRIGHT_SANITIZE_METADATA="true"
MUTE_RAW_AUDIO="true"
ENABLE_BGM_SOUNDTRACK="false"
```

Every future long-form episode and companion Short runs through [CopyrightShield](../src/privacy/copyright_shield.py):
1. **Audio Isolation:** Strips raw game audio `[0:a]` (and avoids third-party CC-BY MP3s), replacing it with a `44.1 kHz` stereo **procedural arena soundscape** synthesized locally via FFmpeg `lavfi` (`anoisesrc` + soft `aevalsrc` harmonic drone) — zero external music samples.
2. **Metadata Sanitizer:** Scrubs third-party wrestling promotion trademarks (`WWE`, `AEW`, `WWF`, `WrestleMania`, etc.) and music/fair-use boilerplate from `title`, `description`, `tags`, and `localizations`.
3. **Pre-Upload Stream Audit:** Runs `ffprobe` and enforces audio-replacement compliance before `YouTubeClient.upload_video()`.

---

## 2. Scheduled & Published Video Remediation (`scripts/remediate_copyright.py`)

### A. Generate Full Audit & Studio Copyright Links
```powershell
python scripts/remediate_copyright.py --audit
```
Outputs `reports/copyright/copyright_remediation_plan.md` with direct `https://studio.youtube.com/video/<id>/copyright` links for every public and scheduled video plus archived Drive backup inventory.

### B. Clean Metadata & Tags Across All Live/Scheduled Videos
```powershell
python scripts/remediate_copyright.py --sanitize-metadata
```

### C. Clean Audio on Drive-Backed Scheduled Videos (`#20`–`#33`)
```powershell
python scripts/remediate_copyright.py --remux-scheduled --limit 14
```
Stream-copies 1080p60 visuals (`-c:v copy`) while swapping audio cleanly into `output/copyright_clean/` without re-encoding video.

### D. Existing Published Public Videos (`#1`–`#20`)
Because YouTube Data API v3 cannot swap audio in place on an existing `video_id`, use the generated Studio Copyright link (`https://studio.youtube.com/video/<id>/copyright`) → **Select action → Mute song** (or **Replace song**) to clear the check while keeping existing views, comments, Playlists, and Short links intact.
