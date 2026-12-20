#!/usr/bin/env python3
"""Wrestling Revolution - Automated Single-Folder Gmail Rules & Cleanup Engine.

1. Replaces ALL existing Wrestling Revolution Gmail filters (deleting legacy
   multi-folder/stale rules via Gmail REST API `users.settings.filters`).
2. Installs clean unified single-folder rules bound strictly to ONE label
   ("Wrestling Revolution") with Skip Inbox, Never Spam, and Never Important.
3. Migrates all matching existing emails (Inbox + legacy sub-labels) into
   "Wrestling Revolution" and deletes obsolete nested sub-labels.
4. Keeps `config/gmail_filters.xml` updated for optional manual XML import.
"""

import argparse
import email
import imaplib
import json
import os
import pathlib
import sys
import xml.sax.saxutils
from datetime import datetime, timezone
from email.header import decode_header
from typing import Any, Dict, List, Optional, Set, Tuple

import dotenv

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
dotenv.load_dotenv(ROOT_DIR / ".env")

PARENT_LABEL = "Wrestling Revolution"
TARGET_LABELS = [PARENT_LABEL]

PROJECT_FILTER_KEYWORDS = (
    "wrestling revolution",
    "wrestling-revolution",
    "wrestlingrevolution",
    "wr-video-processing-pipeline",
    "yt-wrestlingrevolution3d",
    "| wr #",
    "wrestlingrevolution-yt",
)

LEGACY_LABEL_PREFIXES = (
    "wrestling revolution/",
    "wrestlingrevolution-yt",
)

FILTER_DEFINITIONS = [
    {
        "id": "wr_all_pipeline_mails",
        "title": "All Wrestling Revolution Pipeline, Digest, Report, Upload & Drive Emails",
        "query": '"Wrestling Revolution" OR "Wrestling-Revolution" OR "WrestlingRevolution" OR "| WR #"',
    },
    {
        "id": "wr_all_github_mails",
        "title": "All Wrestling Revolution GitHub Actions & Repo Notifications",
        "query": 'yt-wrestlingrevolution3d OR "tiwari17aditya/yt-wrestlingrevolution3d" OR "wr-video-processing-pipeline"',
    },
]

GMAIL_RULE_SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.settings.basic",
]


def _clean_header(val: str) -> str:
    if not val:
        return ""
    res = []
    for part, enc in decode_header(val):
        if isinstance(part, bytes):
            res.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            res.append(str(part))
    return "".join(res)


def is_legacy_project_label(label_name: str) -> bool:
    """Returns True for obsolete nested WR sub-labels slated for removal."""
    low = (label_name or "").strip().lower()
    return any(low.startswith(pref) for pref in LEGACY_LABEL_PREFIXES)


def is_project_filter(filter_obj: Dict[str, Any], project_label_ids: Optional[Set[str]] = None) -> bool:
    """Returns True if an existing Gmail filter belongs to Wrestling Revolution."""
    criteria = filter_obj.get("criteria") or {}
    action = filter_obj.get("action") or {}
    label_ids = project_label_ids or set()

    for lbl_id in action.get("addLabelIds", []) or []:
        if lbl_id in label_ids:
            return True

    haystack = " ".join(str(criteria.get(k, "") or "") for k in ("query", "from", "to", "subject", "negatedQuery")).lower()
    return any(kw in haystack for kw in PROJECT_FILTER_KEYWORDS)


def cleanup_and_install_gmail_api(service: Any) -> Dict[str, int]:
    """Deletes old WR filters & nested sub-labels, creates unified rules, and archives matching mails."""
    labels_api = service.users().labels()
    existing_labels = labels_api.list(userId="me").execute().get("labels", [])

    wr_label_id: Optional[str] = None
    legacy_labels: List[Tuple[str, str]] = []
    project_label_ids: Set[str] = set()

    for lbl in existing_labels:
        name = lbl.get("name", "")
        lid = lbl.get("id", "")
        if name == PARENT_LABEL:
            wr_label_id = lid
            project_label_ids.add(lid)
        elif is_legacy_project_label(name):
            legacy_labels.append((lid, name))
            project_label_ids.add(lid)

    if not wr_label_id:
        created = labels_api.create(userId="me", body={"name": PARENT_LABEL}).execute()
        wr_label_id = created["id"]
        project_label_ids.add(wr_label_id)
        print(f"  [CREATED] Single folder label: '{PARENT_LABEL}' ({wr_label_id})")
    else:
        print(f"  [EXISTS] Single folder label: '{PARENT_LABEL}' ({wr_label_id})")

    # 1. Delete EVERY existing Wrestling Revolution Gmail filter rule
    filters_api = service.users().settings().filters()
    current_filters = filters_api.list(userId="me").execute().get("filter", [])
    deleted_filters = 0
    for flt in current_filters:
        if is_project_filter(flt, project_label_ids=project_label_ids):
            filters_api.delete(userId="me", id=flt["id"]).execute()
            deleted_filters += 1
            print(f"  [DELETED FILTER] Old rule {flt['id']}: {flt.get('criteria', {})}")

    # 2. Install clean single-folder Skip-Inbox filters
    created_filters = 0
    for rule in FILTER_DEFINITIONS:
        body = {
            "criteria": {"query": rule["query"]},
            "action": {
                "addLabelIds": [wr_label_id],
                "removeLabelIds": ["INBOX", "SPAM", "IMPORTANT"],
            },
        }
        res = filters_api.create(userId="me", body=body).execute()
        created_filters += 1
        print(f"  [CREATED FILTER] {rule['title']} -> '{PARENT_LABEL}' ({res.get('id', 'ok')})")

    # 3. Migrate all matching messages into single folder & skip Inbox
    msgs_api = service.users().messages()
    search_query = (
        '"Wrestling Revolution" OR "Wrestling-Revolution" OR "WrestlingRevolution" '
        'OR "| WR #" OR yt-wrestlingrevolution3d'
    )
    msg_ids: List[str] = []
    page_token: Optional[str] = None
    while True:
        resp = msgs_api.list(userId="me", q=search_query, pageToken=page_token, maxResults=500).execute()
        msg_ids.extend(m["id"] for m in resp.get("messages", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    legacy_ids = [lid for lid, _ in legacy_labels]
    if msg_ids:
        remove_ids = ["INBOX", "SPAM", "IMPORTANT"] + legacy_ids
        for i in range(0, len(msg_ids), 1000):
            msgs_api.batchModify(
                userId="me",
                body={
                    "ids": msg_ids[i : i + 1000],
                    "addLabelIds": [wr_label_id],
                    "removeLabelIds": remove_ids,
                },
            ).execute()
        print(f"  [FILED] Moved {len(msg_ids)} existing messages to '{PARENT_LABEL}' and removed from Inbox.")

    # 4. Delete obsolete nested sub-labels so only one folder remains
    deleted_labels = 0
    for lid, lname in legacy_labels:
        try:
            labels_api.delete(userId="me", id=lid).execute()
            deleted_labels += 1
            print(f"  [DELETED LABEL] Legacy folder '{lname}'")
        except Exception as exc:
            print(f"  [WARN] Could not delete label '{lname}': {exc}")

    return {
        "deleted_filters": deleted_filters,
        "created_filters": created_filters,
        "migrated_messages": len(msg_ids),
        "deleted_labels": deleted_labels,
    }


def _obtain_gmail_service() -> Any:
    """Authenticates and returns Gmail API v1 client with filter management scopes."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token_path = ROOT_DIR / "config" / "token.json"
    creds: Optional[Credentials] = None

    if token_path.exists():
        try:
            loaded = Credentials.from_authorized_user_file(str(token_path), GMAIL_RULE_SCOPES)
            loaded.refresh(Request())
            if loaded.has_scopes(GMAIL_RULE_SCOPES):
                creds = loaded
        except Exception:
            creds = None

    if not creds:
        candidate_secrets = list((ROOT_DIR / "config").glob("client_secret*.json"))
        secrets_path = candidate_secrets[0] if candidate_secrets else ROOT_DIR / "config" / "client_secrets.json"
        if secrets_path.exists():
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), GMAIL_RULE_SCOPES)
        else:
            cid = os.getenv("GCP_CLIENT_ID", "")
            sec = os.getenv("GCP_CLIENT_SECRET", "")
            if not cid or not sec:
                raise RuntimeError("Missing GCP_CLIENT_ID/GCP_CLIENT_SECRET or config/client_secrets.json")
            flow = InstalledAppFlow.from_client_config(
                {
                    "installed": {
                        "client_id": cid,
                        "client_secret": sec,
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                        "redirect_uris": ["http://localhost"],
                    }
                },
                GMAIL_RULE_SCOPES,
            )
        creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("gmail", "v1", credentials=creds)


def ensure_labels_imap(m: imaplib.IMAP4_SSL) -> List[str]:
    """Ensures the single 'Wrestling Revolution' Gmail label exists via IMAP."""
    print(f"Checking and creating Gmail label '{PARENT_LABEL}'...")
    _, folders_raw = m.list()
    existing_folders = set()
    for f in folders_raw:
        folder_str = f.decode("utf-8", errors="replace")
        parts = folder_str.split(' "/" ')
        if len(parts) == 2:
            existing_folders.add(parts[1].strip('"'))
        else:
            existing_folders.add(folder_str.strip('"'))

    created: List[str] = []
    for label in TARGET_LABELS:
        if label not in existing_folders:
            res, data = m.create(f'"{label}"')
            if res == "OK":
                print(f"  [CREATED] Label: '{label}'")
                created.append(label)
            else:
                print(f"  [WARN] Could not create '{label}': {data}")
        else:
            print(f"  [EXISTS] Label: '{label}'")
    return created


def cleanup_legacy_labels_imap(m: imaplib.IMAP4_SSL) -> int:
    """Deletes obsolete nested sub-folders (Wrestling Revolution/*) via IMAP."""
    _, folders_raw = m.list()
    deleted = 0
    for f in folders_raw:
        folder_str = f.decode("utf-8", errors="replace")
        parts = folder_str.split(' "/" ')
        fname = parts[1].strip('"') if len(parts) == 2 else folder_str.strip('"')
        if is_legacy_project_label(fname):
            res, _ = m.delete(f'"{fname}"')
            if res == "OK":
                deleted += 1
                print(f"  [DELETED FOLDER] Legacy IMAP folder '{fname}'")
    return deleted


def organize_existing_emails_imap(m: imaplib.IMAP4_SSL) -> Dict[str, int]:
    """Scans All Mail and Spam, labels matching emails under single folder, archives from Inbox."""
    print("\nScanning All Mail to file and archive existing Wrestling Revolution emails...")
    counts = {"success": 0, "weekly": 0, "monthly": 0, "alerts": 0, "github": 0, "general": 0}

    all_ids_by_box: Dict[str, set] = {}
    for box in ('"[Gmail]/All Mail"', '"[Gmail]/Spam"'):
        st, _ = m.select(box, readonly=False)
        if st != "OK":
            continue
        matched = set()
        for q in (
            'BODY "Wrestling Revolution"',
            'SUBJECT "Wrestling Revolution"',
            'TEXT "Wrestling-Revolution"',
            'TEXT "yt-wrestlingrevolution3d"',
            'TEXT "| WR #"',
        ):
            r, d = m.search(None, q)
            if r == "OK" and d and d[0]:
                for mid in d[0].split():
                    matched.add(mid)
        all_ids_by_box[box] = matched

    for box, mids in all_ids_by_box.items():
        if not mids:
            continue
        m.select(box, readonly=False)
        for mid in sorted(list(mids), key=lambda x: int(x), reverse=True):
            res, msg_data = m.fetch(mid, "(X-GM-LABELS RFC822.HEADER)")
            if res != "OK":
                continue

            raw_header = b""
            for item in msg_data:
                if isinstance(item, tuple) and len(item) > 1 and isinstance(item[1], bytes):
                    raw_header = item[1]

            msg = email.message_from_bytes(raw_header)
            subject = _clean_header(msg.get("Subject", ""))
            sub_lower = subject.lower()

            cat = "general"
            if "[alert]" in sub_lower or "[failed]" in sub_lower or "pipeline failed" in sub_lower or "run failed" in sub_lower:
                cat = "alerts"
            elif "yt-wrestlingrevolution3d" in sub_lower:
                cat = "github"
            elif "weekly report" in sub_lower or "[weekly report]" in sub_lower:
                cat = "weekly"
            elif "monthly report" in sub_lower or "[monthly report]" in sub_lower:
                cat = "monthly"
            elif "[success]" in sub_lower or "published" in sub_lower:
                cat = "success"

            store_res, _ = m.store(mid, "+X-GM-LABELS", f'("{PARENT_LABEL}")')
            m.store(mid, "-X-GM-LABELS", "(\\Inbox)")
            m.store(mid, "-X-GM-LABELS", "(\\Important)")
            if box == '"[Gmail]/Spam"':
                m.store(mid, "-X-GM-LABELS", "(\\Spam)")
            if store_res == "OK":
                counts[cat] += 1
                print(f"  [FILED:{cat.upper()}] {subject[:60]} -> '{PARENT_LABEL}'")

    print("\nSummary of Organized Emails:")
    for k, v in counts.items():
        print(f"  - {k}: {v}")
    return counts


def generate_gmail_filters_xml(output_path: pathlib.Path) -> pathlib.Path:
    """Generates clean Gmail-importable XML bound strictly to ONE label with Skip Inbox enabled."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    xml_lines = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        "<feed xmlns='http://www.w3.org/2005/Atom' xmlns:apps='http://schemas.google.com/apps/2006'>",
        "  <title>Mail Filters</title>",
        "  <id>tag:mail.google.com,2008:filters:</id>",
        f"  <updated>{now_iso}</updated>",
        "  <author>",
        "    <name>Gmail</name>",
        "    <email>no-reply@gmail.com</email>",
        "  </author>",
    ]

    for rule in FILTER_DEFINITIONS:
        val = xml.sax.saxutils.escape(rule["query"], {'"': "&quot;", "'": "&apos;"})
        xml_lines.extend([
            "  <entry>",
            "    <category term='filter'></category>",
            f"    <title>{xml.sax.saxutils.escape(rule['title'])}</title>",
            f"    <id>tag:mail.google.com,2008:filter:{rule['id']}</id>",
            f"    <updated>{now_iso}</updated>",
            "    <content></content>",
            f"    <apps:property name='hasTheWord' value='{val}'/>",
            f"    <apps:property name='label' value='{xml.sax.saxutils.escape(PARENT_LABEL)}'/>",
            "    <apps:property name='shouldArchive' value='true'/>",
            "    <apps:property name='shouldNeverMarkAsImportant' value='true'/>",
            "    <apps:property name='shouldNeverSpam' value='true'/>",
            "  </entry>",
        ])
    xml_lines.append("</feed>")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(xml_lines) + "\n", encoding="utf-8")
    print(f"\nGenerated Gmail filter XML at: {output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Wrestling Revolution single-folder Gmail rules manager")
    parser.add_argument("--apply", action="store_true", help="Replace & delete old project filters via Gmail REST API")
    parser.add_argument("--imap", action="store_true", help="Consolidate emails & delete old nested labels via IMAP")
    parser.add_argument("--xml-only", action="store_true", help="Only regenerate config/gmail_filters.xml")
    args = parser.parse_args()

    print("=" * 65)
    print("  Wrestling Revolution - Unified Gmail Rules & Cleanup")
    print("=" * 65)

    generate_gmail_filters_xml(ROOT_DIR / "config" / "gmail_filters.xml")
    if args.xml_only:
        return

    if args.apply or not args.imap:
        try:
            service = _obtain_gmail_service()
            stats = cleanup_and_install_gmail_api(service)
            print("\nGmail API Cleanup Summary:", json.dumps(stats))
            return
        except Exception as api_err:
            if args.apply:
                print(f"[ERROR] Gmail API cleanup failed: {api_err}")
                sys.exit(1)
            print(f"[INFO] Gmail API unavailable ({api_err}); checking IMAP fallback...")

    user = os.getenv("SMTP_USER", "")
    app_pw = os.getenv("SMTP_APP_PASSWORD", "")
    if not user or not app_pw:
        print("[INFO] SMTP_USER / SMTP_APP_PASSWORD not set. Use config/gmail_filters.xml or run with --apply.")
        return

    m = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        m.login(user, app_pw)
        ensure_labels_imap(m)
        organize_existing_emails_imap(m)
        cleanup_legacy_labels_imap(m)
    finally:
        try:
            m.logout()
        except Exception:
            pass


if __name__ == "__main__":
    main()
