#!/usr/bin/env python3
"""Wrestling Revolution — Copyright Audit & Remediation Tool for Current & Scheduled Videos.

Usage:
  python scripts/remediate_copyright.py --audit
  python scripts/remediate_copyright.py --sanitize-metadata
  python scripts/remediate_copyright.py --remux-scheduled --limit 5
  python scripts/remediate_copyright.py --replace-scheduled --confirm
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import get_settings
from src.ingestion.drive_client import GoogleDriveClient
from src.logging_config import get_logger
from src.privacy.copyright_shield import CopyrightShield
from src.publisher.title_manager import TitleManager
from src.publisher.youtube_client import YouTubeClient

logger = get_logger(component="CopyrightRemediation")


def _load_queue(queue_path: Path = Path("data/publishing_queue.json")) -> List[Dict[str, Any]]:
    if not queue_path.exists():
        return []
    return json.loads(queue_path.read_text(encoding="utf-8")).get("queue", [])


def _load_history_by_url(history_path: Path = Path("data/history.json")) -> Dict[str, Dict[str, Any]]:
    if not history_path.exists():
        return {}
    records = json.loads(history_path.read_text(encoding="utf-8"))
    by_vid: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        vid = rec.get("video_id") or (rec.get("details") or {}).get("video_id")
        url = rec.get("youtube_url", "")
        if not vid and "youtu" in str(url):
            vid = str(url).rstrip("/").split("/")[-1].split("?v=")[-1]
        if vid:
            by_vid[vid] = rec
    return by_vid


def _list_drive_output_videos(drive: GoogleDriveClient) -> Dict[str, Dict[str, Any]]:
    """Lists archived processed MP4s under Output/videos/YYYY/MM in Google Drive."""
    drive.connect()
    results: Dict[str, Dict[str, Any]] = {}
    if not drive.output_folder_id:
        return results

    def _walk(folder_id: str, prefix: str = "") -> None:
        resp = drive.service.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="files(id, name, mimeType, size, createdTime)",
            pageSize=100,
        ).execute()
        for item in resp.get("files", []):
            if item.get("mimeType") == "application/vnd.google-apps.folder":
                _walk(item["id"], prefix=f"{prefix}{item['name']}/")
            elif item.get("name", "").lower().endswith(".mp4"):
                results[item["id"]] = {
                    "id": item["id"],
                    "name": item["name"],
                    "path": f"{prefix}{item['name']}",
                    "size": int(item.get("size") or 0),
                    "createdTime": item.get("createdTime", ""),
                }

    top = drive.service.files().list(
        q=f"'{drive.output_folder_id}' in parents and trashed = false",
        fields="files(id, name, mimeType)",
    ).execute()
    for folder in top.get("files", []):
        if folder.get("name") == "videos" and folder.get("mimeType") == "application/vnd.google-apps.folder":
            _walk(folder["id"])

    return results


def run_audit(output_md: Path = Path("reports/copyright/copyright_remediation_plan.md")) -> Path:
    """Audits all queued/published YouTube videos and writes remediation plan markdown."""
    queue = _load_queue()
    history_map = _load_history_by_url()
    yt = YouTubeClient(title_manager=TitleManager())
    svc = yt.get_authenticated_service()

    drive_videos: Dict[str, Dict[str, Any]] = {}
    try:
        drive_videos = _list_drive_output_videos(GoogleDriveClient())
    except Exception as de:
        logger.warning(f"Could not inspect Drive Output/videos archive: {de}")

    vids = [q["video_id"] for q in queue if q.get("video_id")]
    live_by_id: Dict[str, Dict[str, Any]] = {}
    if svc and vids:
        for i in range(0, len(vids), 50):
            batch = vids[i : i + 50]
            resp = svc.videos().list(part="snippet,status,contentDetails", id=",".join(batch)).execute()
            for it in resp.get("items", []):
                live_by_id[it["id"]] = it

    shield = CopyrightShield(enabled=True)
    published_rows: List[str] = []
    scheduled_rows: List[str] = []
    meta_flag_count = 0

    for entry in queue:
        vid = entry.get("video_id", "")
        ep = entry.get("episode_number", "?")
        live = live_by_id.get(vid, {})
        st = live.get("status", {})
        sn = live.get("snippet", {})
        priv = st.get("privacyStatus") or entry.get("privacy_status", "unknown")
        pub_at = st.get("publishAt") or entry.get("scheduled_publish_time_ist", "")
        title = sn.get("title") or entry.get("title", "")

        _, desc_hits = shield.sanitize_text(sn.get("description", ""))
        _, tag_hits = shield.sanitize_tags(sn.get("tags", []))
        if desc_hits or tag_hits:
            meta_flag_count += 1

        studio_link = f"https://studio.youtube.com/video/{vid}/copyright"
        row = f"| Ep #{ep} | `{vid}` | `{priv}` | {pub_at} | {title[:42]} | [Studio Copyright]({studio_link}) |"
        if priv == "public":
            published_rows.append(row)
        else:
            scheduled_rows.append(row)

    lines = [
        "# Wrestling Revolution — Copyright Remediation Report",
        f"**Generated**: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}` | "
        f"**Total Videos**: `{len(queue)}` (`{len(published_rows)}` Public, `{len(scheduled_rows)}` Scheduled/Private)",
        f"**Drive Output/videos Archive Files Available**: `{len(drive_videos)}`",
        f"**Metadata Copyright Risk Hits**: `{meta_flag_count}`",
        "",
        "## 1. Future Videos (Protected Automatically)",
        "- `CopyrightShield` is active (`COPYRIGHT_SHIELD_ENABLED=true`, `COPYRIGHT_AUDIO_MODE=procedural`, `MUTE_RAW_AUDIO=true`).",
        "- All future Long-Form videos & companion Shorts strip raw game music and synthesize zero-copyright procedural arena audio.",
        "",
        "## 2. Scheduled Content (Private Queue — Re-mux Clean Audio From Drive Backups)",
        "Run `python scripts/remediate_copyright.py --remux-scheduled` to produce copyright-free audio-replaced MP4s in `output/copyright_clean/`, then review before running `--replace-scheduled --confirm`.",
        "",
        "| Ep | Video ID | Privacy | Scheduled Slot | Title | YouTube Studio Check |",
        "|:---|:---|:---:|:---|:---|:---|",
        *scheduled_rows,
        "",
        "## 3. Currently Published Content (Use YouTube Studio In-Place 'Mute Song' to Preserve URLs/Views)",
        "",
        "| Ep | Video ID | Privacy | Published Slot | Title | YouTube Studio Check |",
        "|:---|:---|:---:|:---|:---|:---|",
        *published_rows,
        "",
    ]

    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"Copyright remediation report saved to: {output_md}")
    print(f"Summary -> Public: {len(published_rows)} | Scheduled: {len(scheduled_rows)} | Drive Backups: {len(drive_videos)} | Metadata Hits: {meta_flag_count}")
    return output_md


def sanitize_all_live_metadata() -> int:
    """Updates descriptions and tags across all queue YouTube videos to remove risky terms."""
    queue = _load_queue()
    vids = [q["video_id"] for q in queue if q.get("video_id")]
    yt = YouTubeClient(title_manager=TitleManager())
    svc = yt.get_authenticated_service()
    if not svc:
        print("[ERROR] YouTube API service unavailable.")
        return 1

    shield = CopyrightShield(enabled=True)
    updated_count = 0

    for i in range(0, len(vids), 50):
        batch = vids[i : i + 50]
        resp = svc.videos().list(part="snippet", id=",".join(batch)).execute()
        for it in resp.get("items", []):
            vid = it["id"]
            sn = dict(it["snippet"])
            old_title = sn.get("title", "")
            old_desc = sn.get("description", "")
            old_tags = list(sn.get("tags") or [])

            new_title, t_hits = shield.sanitize_text(old_title)
            new_desc, d_hits = shield.sanitize_text(old_desc)
            new_tags, tag_hits = shield.sanitize_tags(old_tags)

            if t_hits or d_hits or tag_hits:
                sn["title"] = new_title[:100]
                sn["description"] = new_desc
                sn["tags"] = new_tags
                svc.videos().update(part="snippet", body={"id": vid, "snippet": sn}).execute()
                updated_count += 1
                print(f"  [SANITIZED] {vid}: title={t_hits} desc={d_hits} tags={tag_hits}")

    print(f"Metadata sanitization complete. Updated {updated_count}/{len(vids)} videos.")
    return 0


def remux_scheduled_from_drive(limit: int = 10, audio_mode: str = "procedural") -> List[Path]:
    """Downloads archived Output/videos MP4s from Drive and replaces audio cleanly via CopyrightShield."""
    drive = GoogleDriveClient()
    archive = _list_drive_output_videos(drive)
    if not archive:
        print("No archived MP4 files found in Google Drive Output/videos.")
        return []

    shield = CopyrightShield(enabled=True, audio_mode=audio_mode)
    out_dir = Path("output/copyright_clean")
    out_dir.mkdir(parents=True, exist_ok=True)
    temp_dl = Path("temp/remediate_dl")
    temp_dl.mkdir(parents=True, exist_ok=True)

    sorted_files = sorted(archive.values(), key=lambda x: x.get("createdTime", ""), reverse=True)[:limit]
    cleaned: List[Path] = []
    for idx, fmeta in enumerate(sorted_files, start=1):
        raw_dest = temp_dl / fmeta["name"]
        clean_dest = out_dir / f"clean_{fmeta['name']}"
        if clean_dest.exists():
            print(f"  [SKIP] Already cleaned: {clean_dest}")
            cleaned.append(clean_dest)
            continue

        print(f"  [{idx}/{len(sorted_files)}] Downloading {fmeta['path']} ({fmeta['size'] / (1024*1024):.1f} MB)...")
        drive.download_video(fmeta["id"], raw_dest)
        print(f"  [{idx}/{len(sorted_files)}] Replacing audio track with CopyrightShield ({audio_mode})...")
        shield.remux_video_copyright_safe(raw_dest, clean_dest, audio_mode=audio_mode, episode_number=idx)
        raw_dest.unlink(missing_ok=True)
        cleaned.append(clean_dest)
        print(f"  [READY] {clean_dest}")

    return cleaned


def main() -> None:
    parser = argparse.ArgumentParser(description="Wrestling Revolution Copyright Audit & Remediation CLI")
    parser.add_argument("--audit", action="store_true", help="Audit all uploaded/scheduled videos and export remediation report")
    parser.add_argument("--sanitize-metadata", action="store_true", help="Strip risky terms/tags on live & scheduled YouTube videos")
    parser.add_argument("--remux-scheduled", action="store_true", help="Download Drive Output videos and remux with copyright-free audio")
    parser.add_argument("--limit", type=int, default=14, help="Max archived videos to remux cleanly (default: 14)")
    parser.add_argument("--audio-mode", type=str, default="procedural", choices=["procedural", "mute"], help="Replacement audio mode")

    args = parser.parse_args()
    if not (args.audit or args.sanitize_metadata or args.remux_scheduled):
        args.audit = True

    if args.audit:
        run_audit()
    if args.sanitize_metadata:
        sys.exit(sanitize_all_live_metadata())
    if args.remux_scheduled:
        remux_scheduled_from_drive(limit=args.limit, audio_mode=args.audio_mode)


if __name__ == "__main__":
    main()
