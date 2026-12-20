# Wrestling Revolution — Gmail Single-Folder Filter Import Guide

Clean, fail-safe Gmail filtering that skips your Inbox and organizes **100%** of Wrestling Revolution emails into **one single label (`Wrestling Revolution`)**.

---

## 1. Single Target Label (No Nested Sub-Folders)

```text
📁 Wrestling Revolution   <-- All upload notices, alerts, weekly/monthly reports,
                              channel digests, Drive notices, and GitHub Actions runs
```

Every rule in [`config/gmail_filters.xml`](../config/gmail_filters.xml) enforces:
- **Skip Inbox (Archive it):** `shouldArchive = true`
- **Single Folder:** `label = Wrestling Revolution`
- **Never mark as Important:** `shouldNeverMarkAsImportant = true`
- **Never send to Spam:** `shouldNeverSpam = true`

---

## 2. How to Import in Gmail Web (1 Minute)

1. Open **Gmail** -> click **Settings (⚙️)** -> **See all settings**.
2. Click the **Filters and Blocked Addresses** tab.
3. *(Recommended)* Delete any older broken `Wrestling Revolution` filters so there are no conflicts.
4. Scroll to the bottom and click **Import filters**.
5. Choose:
   ```text
   D:\youtube-projects\Wrestling Revolution\config\gmail_filters.xml
   ```
6. Click **Open file**, confirm the rules show **Skip Inbox**, **Apply label: Wrestling Revolution**, **Never send it to Spam**, **Never mark it as important**, and click **Create filters**.

---

## 3. Clean Already-Received Inbox Emails (Optional 5-Second Step)

Because Gmail applies newly imported XML filters automatically to **incoming** mail, paste this once into Gmail's top search bar to archive any older messages already sitting in your Inbox:

```text
in:inbox ("Wrestling Revolution" OR "Wrestling-Revolution" OR "| WR #" OR yt-wrestlingrevolution3d)
```

Select all results -> click **Labels** -> apply **`Wrestling Revolution`** -> click **Archive**.
