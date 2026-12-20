# Wrestling Revolution — Unified Single-Folder Gmail Rules Setup

Clean, fail-safe Gmail filtering that skips your Inbox, moves **100%** of Wrestling Revolution emails into **one single folder (`Wrestling Revolution`)**, and **automatically deletes all older/broken project rules & nested sub-labels**.

---

## Option A — 1-Command Automatic Setup (Deletes Old Rules & Sub-Labels)

Because Gmail's manual XML import format (`config/gmail_filters.xml`) only *creates* rules and cannot delete existing ones, run this once to replace everything automatically via the Gmail REST API:

```bash
python scripts/setup_gmail_rules.py --apply
```

What `--apply` does automatically:
1. Ensures the single folder **`Wrestling Revolution`** exists.
2. **Deletes all existing Wrestling Revolution Gmail filters** (any legacy multi-folder, `Success`, `Alerts`, `Weekly Reports`, `Monthly Reports`, `GitHub Actions`, `wrestlingRevolution-yt`, or broken rules for this project — other personal Gmail filters remain untouched).
3. **Installs** the 2 clean unified Skip-Inbox rules pointing strictly to **`Wrestling Revolution`**.
4. **Moves all matching existing emails** (from Inbox and old sub-labels) into **`Wrestling Revolution`** and removes them from Inbox/Important/Spam.
5. **Deletes obsolete nested sub-labels** (`Wrestling Revolution/Success`, `Alerts`, etc.) so only **one folder** remains.

---

## Option B — Manual XML Import (`config/gmail_filters.xml`)

If you prefer manual import in Gmail Web Settings:
1. Open **Gmail** -> **Settings (⚙️)** -> **See all settings** -> **Filters and Blocked Addresses**.
2. Delete any older `Wrestling Revolution` filters listed there.
3. Click **Import filters** -> select `D:\youtube-projects\Wrestling Revolution\config\gmail_filters.xml` -> click **Create filters**.
4. *(Optional cleanup for Inbox mail)* Search once in Gmail:
   ```text
   in:inbox ("Wrestling Revolution" OR "Wrestling-Revolution" OR "| WR #" OR yt-wrestlingrevolution3d)
   ```
   Select all -> **Labels** -> **`Wrestling Revolution`** -> **Archive**.
