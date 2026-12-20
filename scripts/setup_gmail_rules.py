#!/usr/bin/env python3
"""Wrestling Revolution - Unified Single-Folder Gmail Rules & Filter Exporter.

1. Creates ONE single Gmail folder/label ("Wrestling Revolution") via IMAP so all
   project mails stay easy to manage in one place.
2. Retroactively labels all matching Wrestling Revolution, YouTube, Drive, and
   GitHub Actions emails into "Wrestling Revolution" and archives them out of Inbox.
3. Generates clean Gmail import XML (config/gmail_filters.xml) for 1-click setup.
"""

import email
import imaplib
import json
import os
import pathlib
import sys
import xml.sax.saxutils
from datetime import datetime, timezone
from email.header import decode_header
from typing import Any, Dict, List

import dotenv

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
dotenv.load_dotenv(ROOT_DIR / ".env")

PARENT_LABEL = "Wrestling Revolution"
TARGET_LABELS = [
    PARENT_LABEL,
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


def ensure_labels_imap(m: imaplib.IMAP4_SSL) -> List[str]:
    """Ensures all hierarchical labels exist in Gmail via IMAP."""
    print(f"Checking and creating Gmail labels under '{PARENT_LABEL}'...")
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


def organize_existing_emails_imap(m: imaplib.IMAP4_SSL) -> Dict[str, int]:
    """Scans All Mail and Spam, labels matching emails, archives from Inbox, and unmarks Important."""
    print("\nScanning All Mail to label, archive, and unmark existing Wrestling Revolution emails...")
    counts = {
        "success": 0,
        "weekly": 0,
        "monthly": 0,
        "alerts": 0,
        "github": 0,
        "general": 0,
    }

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

            labels_to_add = [f'"{PARENT_LABEL}"']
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

            label_arg = f"({' '.join(labels_to_add)})"
            store_res, _ = m.store(mid, "+X-GM-LABELS", label_arg)
            m.store(mid, "-X-GM-LABELS", "(\\Inbox)")
            m.store(mid, "-X-GM-LABELS", "(\\Important)")
            if box == '"[Gmail]/Spam"':
                m.store(mid, "-X-GM-LABELS", "(\\Spam)")
            if store_res == "OK":
                counts[cat] += 1
                print(f"  [FILED:{cat.upper()}] {subject[:60]} -> {', '.join(labels_to_add)}")

    print("\nSummary of Organized Emails:")
    for k, v in counts.items():
        print(f"  - {k}: {v}")
    return counts


def generate_gmail_filters_xml(output_path: pathlib.Path) -> pathlib.Path:
    """Generates clean Gmail-importable XML bound strictly to ONE label with Skip Inbox enabled."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries = [
        {
            "id": "wr_all_pipeline_mails",
            "title": "All Wrestling Revolution Pipeline, Digest, Report, Upload & Drive Emails",
            "hasTheWord": '"Wrestling Revolution" OR "Wrestling-Revolution" OR "WrestlingRevolution" OR "| WR #"',
            "label": PARENT_LABEL,
        },
        {
            "id": "wr_all_github_mails",
            "title": "All Wrestling Revolution GitHub Actions & Repo Notifications",
            "hasTheWord": 'yt-wrestlingrevolution3d OR "tiwari17aditya/yt-wrestlingrevolution3d" OR "wr-video-processing-pipeline"',
            "label": PARENT_LABEL,
        },
    ]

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

    for e in entries:
        xml_lines.extend([
            "  <entry>",
            "    <category term='filter'></category>",
            f"    <title>{xml.sax.saxutils.escape(e['title'])}</title>",
            f"    <id>tag:mail.google.com,2008:filter:{e['id']}</id>",
            f"    <updated>{now_iso}</updated>",
            "    <content></content>",
        ])
        for prop_name in ("from", "subject", "hasTheWord"):
            if prop_name in e:
                val = xml.sax.saxutils.escape(e[prop_name], {'"': "&quot;", "'": "&apos;"})
                xml_lines.append(f"    <apps:property name='{prop_name}' value='{val}'/>")
        xml_lines.extend([
            f"    <apps:property name='label' value='{xml.sax.saxutils.escape(e['label'])}'/>",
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
    print("=" * 65)
    print("  Wrestling Revolution - Gmail Rules & Labels Automation")
    print("=" * 65)

    user = os.getenv("SMTP_USER", "")
    app_pw = os.getenv("SMTP_APP_PASSWORD", "")

    if not user or not app_pw:
        print("[ERROR] Set SMTP_USER and SMTP_APP_PASSWORD in .env (Gmail App Password) to run IMAP setup.")
        sys.exit(1)

    m = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        m.login(user, app_pw)
        ensure_labels_imap(m)
        organize_existing_emails_imap(m)
    finally:
        try:
            m.logout()
        except Exception:
            pass

    generate_gmail_filters_xml(ROOT_DIR / "config" / "gmail_filters.xml")


if __name__ == "__main__":
    main()
