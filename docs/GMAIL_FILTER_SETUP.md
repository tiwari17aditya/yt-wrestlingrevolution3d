# Wrestling Revolution — Gmail Rules & Filter Setup Guide

Automated categorization, hierarchical Gmail labels, and inbox-hygiene filter rules matching the **Pulse Vector** mail organization standard.

---

## 1. Hierarchical Gmail Labels Created

```text
📁 Wrestling Revolution
   ├── 📂 Success           (YouTube upload & scheduled confirmation alerts)
   ├── 📂 Weekly Reports    (Weekly pipeline & analytics digests)
   ├── 📂 Monthly Reports   (Monthly pipeline & analytics digests)
   ├── 📂 Alerts            (Pipeline failures & CI/CD failure alerts)
   └── 📂 GitHub Actions    (tiwari17aditya/yt-wrestlingrevolution3d workflow notices)
```

---

## 2. Inbox Hygiene Policy (Matching Pulse Vector)

All filter rules in [`config/gmail_filters.xml`](../config/gmail_filters.xml) enforce:
- **Skip Inbox (Archive it):** `shouldArchive = true`
- **Never mark as Important:** `shouldNeverMarkAsImportant = true`
- **Never send to Spam:** `shouldNeverSpam = true`

This keeps your main Inbox clean while silently filing all Wrestling Revolution pipeline emails and GitHub Actions notices into their dedicated sub-labels.

---

## 3. 1-Click Filter Rule Import (`config/gmail_filters.xml`)

Because Google restricts programmatic filter creation (`gmail.settings.basic`) on standard desktop tokens, import the filter rules once in Gmail Web Settings:

1. Open **Gmail** -> **Settings (⚙️)** -> **See all settings**.
2. Open the **Filters and Blocked Addresses** tab.
3. Scroll down and click **Import filters**.
4. Select `config/gmail_filters.xml` from `D:\youtube-projects\Wrestling Revolution\config\gmail_filters.xml`.
5. Check **Apply to existing conversations** and click **Create filters**.

---

## 4. Retroactive Label & Maintenance Script

To re-scan your mailbox and file/archive any unlabeled emails anytime (requires `SMTP_USER` and `SMTP_APP_PASSWORD` in `.env`):

```bash
python scripts/setup_gmail_rules.py
```
