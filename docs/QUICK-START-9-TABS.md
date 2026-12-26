# EFNAI Index Engine v9.1.0.1 — Quick-Start 9-Tab Summary

**Live App:** [8ry8.github.io/Index-Engine-V6.2](https://8ry8.github.io/Index-Engine-V6.2/) · **Full Manual:** [`INSTRUCTIONAL-MANUAL.md`](INSTRUCTIONAL-MANUAL.md)

EFNAI turns messy filenames into standardized, court-ready 12-part names completely **offline on your device**:

```text
DATE.CASE.TYPE.TYPE2.TITLE.VER.PRIV.PRIV2.ORIGIN.ORIGIN2.AUTHOR.FILE########.ext
```

Your actual file contents are never uploaded, saved to browser storage, or included in backups.

> **Quick Navigation:** Press keys **`1`–`9`** in the browser (or **`Cmd+1`–`Cmd+9`** in the macOS app) to jump between tabs. Use **`Theme: Dark`** in the top bar to cycle Dark / Light / System mode, and click the amber **`SRQ`** badge anytime to jump to items waiting for review.
>
> **Interactive Welcome Tour & Tab Certification (`Tour 0/9`):** New users are guided hands-on through all 9 tabs with **offline voice narration and synchronized on-screen subtitles (CC)**. Every tour stop requires live user input (clicking controls, typing a custom nomenclature `TITLE`, or choosing dropdown codes), followed by an **End-of-Tab Interactive Capstone Lab** and a **12-question certification quiz requiring at least 85% (`11/12`)** to unlock full interactive access to each tab. Click **`Tour X/9`** in the top bar anytime to replay tours, labs, or quizzes.

---

## All 9 Workspace Tabs at a Glance

| Tab | What It Does | How to Use It in 30 Seconds |
|---|---|---|
| **`01 · Dashboard`** | Your home screen & health monitor | Click **Load Demo Matter (5 Records)** to try the app risk-free, toggle **Beginner Guide**, and check your 6 live KPI cards (Committed records, Pending SRQ, Legal Holds, Chain Integrity, Policy Alerts, and Custom Codes). |
| **`02 · Constructor`** | Build & validate one filename manually | Fill in the 12 slots (or click **Load sample**), enter the file extension (e.g., `pdf`), watch **Live Policy Tutor** explain rules and flag mistakes, then click **Copy name**, **Commit**, or **Send to Smart Review Queue**. |
| **`03 · Ingestion`** | Batch-process folders & emails at once | Pick your **Intake Source** (e.g., Gmail, Google Drive, Court Portal), add optional matter context, drag-and-drop files, click **Run local extraction** (and optionally **Refine with AI**), then click **Commit all ready** and **Queue all flagged**. |
| **`04 · Review Queue`** | Safe holding desk for uncertain files | Files with missing/ambiguous dates, unknown codes, or titles over 35 characters wait here instead of being guessed or cut off. Shorten titles inline (**Shorten & resolve**), tweak fields via **Load into constructor**, **Accept as-is (override)**, or **Discard**. |
| **`05 · Search`** | Find anything across your archive | Filter live by keyword, matter, author, `TYPE`/`PRIV`/`ORIGIN`, date range, retention state, or SHA-256 hash prefix. Click **QR** for a custody card, **+Pkg** / **Send matches to Case Package** to bundle exhibits, or export filtered CSV/JSON. |
| **`06 · Cleanup & Hold`** | Catch risks & lock Legal Holds | Review automated policy alerts (exact hash duplicates, `Part2` collisions, privilege mismatches) and export compliance reports. Below it, select any record, pick a retention state (e.g., **`UNDER_HOLD`** blocks voiding), enter a justification, and click **Record Transition**. |
| **`07 · Case Packages`** | Build court & hearing exhibit packets | Filter by matter and click **Load all matching matter records** (or send rows from Search), click **Auto-sort chronological**, edit Exhibit `#` labels or reorder with `↑`/`↓`, check the red privilege/hold warning banner, and click **Download Case Package (.zip)**. |
| **`08 · Ledger & QR`** | Permanent record, rename scripts & backups | Search committed rows, click **QR** to download offline Chain-of-Custody SVG/PNG certificates, run **Verify chain**, download OS-safe **`rename.sh` / `rename.ps1` / `rename.bat`** (plus **`undo.sh`**) to rename files on disk, import V6.2 or JSONL, and create/restore **AES-256-GCM Encrypted Backups**. |
| **`09 · Schema & Settings`** | Rules, taxonomy, AI keys & self-test | View the 12-part schema, search or add custom taxonomy codes (or click **Load V8 Legal Pack (+28)**), optionally hold a cloud AI API key in memory for 30 minutes (or select key-free **Local Ollama**), and click **Run suite** (`Ctrl+R`) to verify every invariant on your device. |

---

## Key Rules to Remember
1. **`NA` is only for secondary slots:** `TYPE2`, `PRIV2`, and `ORIGIN2`.
2. **Never truncated, never guessed:** Titles over 35 chars and uncertain items go safely to **04 · Review Queue**.
3. **Renames are explicit:** Committing records the mapping in the hash-chained Ledger; download `rename.sh`, `rename.ps1`, or `rename.bat` in **08 · Ledger & QR** to rename files on disk safely.
4. **Legal Holds lock records:** `UNDER_HOLD` blocks transitioning a record to `VOIDED`.
5. **Back up with a passphrase you save separately:** Encrypted backups (`AES-256-GCM`) cannot be recovered without the passphrase.
