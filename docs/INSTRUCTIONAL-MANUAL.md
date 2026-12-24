# EFNAI Index Engine v9.1.0.1 — Complete Instructional Manual

**Applies to:** Live Web/PWA ([8ry8.github.io/Index-Engine-V6.2](https://8ry8.github.io/Index-Engine-V6.2/)), macOS Native App, iOS App, and Android App  
**Canonical Engine:** [`v9/index.html`](../v9/index.html)  
**Standard:** EFNAI Master Nomenclature & Governance Specification `v9.1.0.1`

> **100% Local-First & Privacy-Preserving:** EFNAI runs entirely on your device. Raw file bytes are hashed in memory to compute SHA-256 digests and immediately released — **document contents are never uploaded, saved to browser storage, or included in backups.** Optional cloud AI refinement sends only filenames/metadata snippets when you explicitly click **Refine with AI**, and API keys expire from memory automatically after 30 minutes.

---

## 1. Core Concepts & The 12-Part Filename Standard

Every committed record receives an immutable, chronologically sortable filename consisting of **12 semantic parts** (14 dot-separated fields because `DATE` uses `YYYY.MM.DD`), followed by the original file extension outside the 12 parts:

```text
YYYY.MM.DD.CASE.TYPE.TYPE2.TITLE.VER.PRIV.PRIV2.ORIGIN.ORIGIN2.AUTHOR.FILE########.ext
```

**Example:**
```text
2026.03.05.DemoMatter2026.RECT.COMP.AnnualIncomeReviewPacket.FINAL.CONF.BENF.HOUS.HFGD.BKing.FILE00000002.pdf
```

| # | Slot | Format / Limit | Example | Rule |
|---|---|---|---|---|
| 1 | `DATE` | `YYYY.MM.DD` (3 dot-fields) | `2026.03.05` | Document/filing date. File modification time (`mtime`) is never silently substituted. |
| 2 | `CASE` | PascalCase, 1–24 chars | `DemoMatter2026` | Stable matter or case identifier (alphanumeric only). |
| 3 | `TYPE` | Controlled code, 2–8 uppercase | `RECT` | Primary document category from the V9.1.0.1 master taxonomy. |
| 4 | `TYPE2` | Controlled code or `NA` | `COMP` | Refining subtype; use `NA` if none applies. |
| 5 | `TITLE` | PascalCase, 1–35 chars | `AnnualIncomeReviewPacket` | Human-readable title. Over 35 chars is **never truncated** — it routes to Review Queue. |
| 6 | `VER` | `v01`–`v99`, `DRAFT`, `FINAL`, `REV`, `EXE` | `FINAL` | Version or execution state. |
| 7 | `PRIV` | Controlled code, 2–8 uppercase | `CONF` | Primary confidentiality/privilege tier (e.g., `PUBL`, `CONF`, `PRIV`, `ATTY`, `HIPA`). |
| 8 | `PRIV2` | Controlled code or `NA` | `BENF` | Specific sensitivity marker (e.g., `PII`, `HLTH`, `LITG`, `HOLD`) or `NA`. |
| 9 | `ORIGIN` | Controlled code, 2–8 uppercase | `HOUS` | Broad intake source family (e.g., `USER`, `EMAL`, `CLOD`, `COUR`, `HOUS`, `FIRM`). |
| 10 | `ORIGIN2` | Controlled code or `NA` | `HFGD` | Specific source marker (e.g., `GMAL`, `GDRV`, `LNCR`, `HFGD`) or `NA`. |
| 11 | `AUTHOR` | PascalCase, 2–24 chars | `BKing` | Stable author, sender, signer, or filer tag. |
| 12 | `ID` | `FILE########` (8 digits) | `FILE00000002` | Auto-minted immutable archive ID (`max + 1`). Never reused or rewritten. |
| Meta | Extension | Plain suffix (not a 13th part) | `pdf`, `docx`, `tar.gz` | Preserved original file extension. |

### Four Golden Rules Enforced Automatically
1. **`NA` Is Secondary-Only:** `NA` is allowed **only** in `TYPE2`, `PRIV2`, and `ORIGIN2` so every filename keeps exact 12-part arity (`INV-NOM-07`).
2. **Never Guess, Never Truncate (`INV-SRQ-01` / `INV-SRQ-02`):** Ambiguous dates, low-confidence extractions, unknown taxonomy codes, or titles exceeding 35 characters are quarantined in **04 · Review Queue** instead of silently altered.
3. **Collision-Safe Deduplication:** If two files share the exact same first 11 parts, the engine automatically appends `Part2`, `Part3`, etc. (no hyphen) to `TITLE` while minting a brand-new `FILE########` ID.
4. **Append-Only Cryptographic Integrity:** The Master Ledger, Audit Log, and Retention Lifecycle Log are each SHA-256 hash-chained. Records placed under `UNDER_HOLD` (Legal Hold) are cryptographically blocked from being transitioned to `VOIDED` (`INV-RET-01`).

---

## 2. End-to-End Workspace Workflow

```text
01 · Dashboard (Overview & Demo Matter)
   ├──► 02 · Constructor (Single-File Naming) ──► Valid ────────────────► 08 · Ledger & QR
   │                                          └──► Uncertain / >35 chars ─┐
   └──► 03 · Ingestion (Batch Drop + AI)     ──► READY ──────────────────► 08 · Ledger & QR
                                              └──► Flagged ──────────────► 04 · Review Queue
                                                                             └──► Resolved ──► 08 · Ledger & QR

08 · Ledger & QR ──► 05 · Search (Multi-Facet Discovery) ──► +Pkg / Send Matches ──► 07 · Case Packages (ZIP)
                 └──► 06 · Cleanup & Hold (Anomalies & Legal Holds)

09 · Schema & Settings (Taxonomy, AI Keys, Self-Test) ── governs rules across Tabs 02 & 03
```

---

## 3. Top Header Bar & Keyboard Shortcuts

Across every tab, the sticky top bar gives you three instant tools:
- **Theme Switcher (`Theme: Dark`):** Click to cycle `Dark → Light → System`. Your theme choice is saved locally.
- **SRQ Counter (`SRQ 0`):** Amber badge showing how many quarantined items await review. Click it from anywhere to jump straight to **04 · Review Queue**.
- **Live Filename Preview (desktop/wide screens):** Displays the currently active canonical filename being built in **02 · Constructor**.

| Action | Web / PWA (outside text inputs) | macOS Native App Menu |
|---|---|---|
| Jump to Tabs `01`–`09` | Press keys `1` through `9` | `Cmd+1` through `Cmd+9` (**Workspace** menu) |
| Run Invariant Self-Test | `Ctrl+R` | Open Tab `09` → **Run suite** |
| Export Ledger CSV | Open Tab `08` → **Export CSV** | `Cmd+Shift+E` |
| Verify Hash Chain | Open Tab `08` → **Verify chain** | `Cmd+Shift+V` |
| Reload Engine | Browser reload | `Cmd+R` |

---

## 4. Tab-by-Tab Detailed Walkthrough

### Tab `01 · Dashboard` — Archive Governance Dashboard
**Purpose:** Your executive control room. View archive health, review bottlenecks, legal holds, and recent audit activity at a glance — or load sample data to learn the app risk-free.

#### Controls & Panels
- **Beginner Guide** button: Shows or hides the 4-card Quick-Start banner at the top of the dashboard.
- **Load Demo Matter (5 Records)** button: Seeds 5 realistic `DemoMatter2026` records into your ledger (including 1 `UNDER_HOLD` Legal Hold record) plus 1 `TITLE_OVERFLOW` record in the Smart Review Queue so you can test every tab immediately.
- **6 KPI Cards:**
  - `Committed` — Total records in the Master Ledger.
  - `Pending SRQ` — Items waiting in **04 · Review Queue** (amber when > 0).
  - `Legal Holds` — Records currently locked in `UNDER_HOLD` (rose when > 0).
  - `Chain Integrity` — Real-time cryptographic status (`INTACT` or `BROKEN`) across Ledger, Audit, and Retention chains.
  - `Policy Alerts` — Live count of anomalies detected by **06 · Cleanup & Hold**.
  - `Custom Codes` — Number of added taxonomy codes beyond the 166 master codes.
- **Live Breakdown Charts:** Visual distribution bars for **Primary TYPE**, **Confidentiality (PRIV)**, **Retention States**, and **Intake Sources (`ORIGIN.ORIGIN2`)**.
- **Recent Hash-Chained Activity:** Last 12 audit events (`COMMIT`, `ENQUEUE`, `RETENTION`, `DISCARD`, `TAXONOMY`, `RESTORE`, etc.) with each entry's SHA-256 hash prefix and an overall integrity badge.

#### Recommended First-Time Steps
1. Click **Load Demo Matter (5 Records)** to explore a live archive.
2. Check that **Chain Integrity** reads `INTACT`, **Legal Holds** reads `1`, and **Pending SRQ** reads `1`.
3. Click the amber **SRQ** badge in the top bar (or press `4`) to practice resolving the sample queued item.

---

### Tab `02 · Constructor` — 12-Part Constructor
**Purpose:** Manually build, validate, understand, and commit a single canonical V9.1.0.1 filename with instant real-time coaching.

#### Step-by-Step Workflow
1. *(Optional)* Click **Load sample** to pre-populate all 12 slots with a valid reference example.
2. Fill in the **12-Part Constructor** grid (Slots 1–11; Slot 12 `FILE########` is previewed and minted automatically at commit):
   - Use the controlled dropdowns for `TYPE`, `TYPE2`, `VER`, `PRIV`, `PRIV2`, `ORIGIN`, and `ORIGIN2`.
   - Enter `Date` (`YYYY.MM.DD`), `Case / Matter` (auto-sanitized to PascalCase), `TITLE` (max 35 chars for direct commit), and `AUTHOR`.
3. Enter the **File extension** below the grid (e.g., `pdf`, `docx`, `tar.gz`). This is preserved metadata, not a 13th semantic part.
4. Review the three live feedback panels:
   - **Diagnostics:** Shows blocking validation errors (e.g., invalid date, `NA` in a primary slot, unknown code, or `TITLE > 35`) and OS warnings (e.g., Windows reserved names).
   - **Why This Value? · Live Policy Tutor:** Explains the exact V9.1.0.1 rule behind your current selections — and flashes a red **PRIVILEGE UNDERSTATEMENT** alert if you accidentally pair `PRIV = PUBL` with a sensitive `TYPE` (like `MEDC`, `DEPO`, `TXRT`) or `PRIV2` (like `SSN`, `HLTH`, `PII`, `LITG`).
   - **Sticky Right Panel (`Serialized Output`, `Live Invariants`, `Ledger Topology`):** Displays the color-coded filename preview, individual segment pills, live invariant pass/fail checklist, and next archive ID.
5. Choose your action:
   - **Copy name:** Copies the serialized canonical filename to your clipboard.
   - **Commit:** Mints the next sequential `FILE########` ID, appends the row to the SHA-256 hash-chained Master Ledger, and records an audit event. *(Blocked if validation errors exist.)*
   - **Send to Smart Review Queue:** Explicitly quarantines an uncertain or over-limit entry into **04 · Review Queue** for later adjudication.

> **Tip:** You can type spaces or hyphens in `Case / Matter`, `TITLE`, or `AUTHOR` — the sanitizer automatically converts them to clean ASCII PascalCase (e.g., `annual income review` → `AnnualIncomeReview`).

---

### Tab `03 · Ingestion` — Batch Ingestion & Cloud Source Tagging
**Purpose:** Drop dozens of local files, emails (`.eml`), PDFs, spreadsheets, or notes at once; compute intake SHA-256 hashes locally; extract draft 12-part names automatically; optionally refine with an AI provider; and commit or quarantine in bulk.

#### Step-by-Step Workflow
1. **Set Provenance (`Intake Source`):** Choose where this batch came from (e.g., `USER.NA` Manual upload, `EMAL.GMAL` Gmail, `EMAL.MSFT` Outlook/365, `CLOD.GDRV` Google Drive, `CLOD.MSFT` OneDrive/SharePoint, `REPO.GTHB` GitHub, `COUR.LNCR` Court E-Filing, or `HOUS.HFGD` Housing).
2. **Add Context *(optional)*:** Type a folder name, email subject, or matter hint into **Folder / Email Subject / Matter Context** (e.g., `Matter: SanchezHousing · Subject: Annual Income Recertification`). Both the local extractor and optional AI use this hint to populate `CASE`, `TYPE`, and `PRIV`.
3. **Stage Files:** Drag and drop files onto the dashed drop zone, or click it to browse.
   - Supported for automatic in-memory text/header snippet extraction: `.pdf`, `.eml` (parses RFC-822 `From`, `To`, `Subject`, `Date` headers), `.txt`, `.md`, `.csv`, `.json`, `.ipynb`, plus filename analysis for `.docx`, images, and any other MIME type.
   - Raw file bytes are hashed in memory and discarded immediately after extraction — only metadata and SHA-256 digests are persisted.
4. **Click `Run local extraction`:** Runs the 100% offline deterministic classifier. Each file appears in the **Extraction Envelope** with:
   - A green **`READY`** pill (all 12 parts valid and confidence ≥ 0.55), OR
   - An amber **trigger pill** (e.g., `DATE_UNKNOWN`, `DATE_AMBIGUOUS`, `TITLE_OVERFLOW`, `LOW_CONFIDENCE`) explaining why it needs review.
5. *(Optional)* **Click `Refine with AI`:**
   - Select your **AI Provider** (`Google Gemini`, `Anthropic Claude`, `OpenRouter`, `OpenAI Compatible`, or `Local Ollama · Zero-Cloud`) and **Model ID**.
   - For cloud providers, first load a temporary 30-minute memory-only API key in **09 · Schema & Settings** (Local Ollama at `http://localhost:11434` requires no key).
   - AI output is strictly validated against your V9.1.0.1 taxonomy before updating envelope previews — AI can never bypass invariants.
6. **Commit or Route Files:**
   - **Per-file buttons:** Click **Edit** (loads the file into **02 · Constructor** for manual tweaking), **Commit** (commits if `READY`, or safely routes to SRQ if flagged), or **Queue** (sends directly to **04 · Review Queue**).
   - **Batch buttons:** Click **Commit all ready** to commit every green `READY` file in one click, **Queue all flagged** to quarantine every amber item into **04 · Review Queue**, or **Clear** to empty the staging envelope.

> **Note:** Committing in Tab 03 records the canonical mapping in your Ledger — it does **not** directly alter files on your hard drive. When you are ready to rename the actual files on disk safely, go to **08 · Ledger & QR** and download `rename.sh`, `rename.ps1`, or `rename.bat` (plus `undo.sh`).

---

### Tab `04 · Review Queue` — Smart Review Queue (SRQ)
**Purpose:** Human-in-the-loop quarantine desk. Any record with ambiguity, length overflow, unknown taxonomy, missing hash, or legacy V6.2 migration overflow waits here until a human makes an attributed decision (`INV-SRQ-03`).

#### Common Quarantine Triggers
| Trigger Code | Meaning | How to Resolve |
|---|---|---|
| `TITLE_OVERFLOW` | Title exceeds 35 characters | Type a concise ≤ 35-char title inline and click **Shorten & resolve**. |
| `DISAMBIGUATION_OVERFLOW` | Adding `Part2`/`Part3` pushed title over 35 chars | Shorten the base title inline and click **Shorten & resolve**. |
| `DATE_UNKNOWN` / `DATE_AMBIGUOUS` / `DATE_IMPLAUSIBLE` | Missing, `MM/DD` vs `DD/MM` ambiguous, or OCR-corrupt date | Click **Load into constructor**, set exact `YYYY.MM.DD`, and commit. |
| `LOW_CONFIDENCE` | Automatic extraction confidence < 0.55 | Verify all fields via **Load into constructor**, or click **Accept as-is (override)** if accurate. |
| `TAXONOMY_UNKNOWN` | Code not in loaded V9.1.0.1 taxonomy | Choose an approved code in Constructor, or add the custom code in Tab `09`. |
| `ARITY_OVERFLOW` | Legacy V6.2 record had unmapped extra segments | Click **Load into constructor**, assign `TYPE2`/`PRIV2`/`ORIGIN2`, and commit (preserves legacy ID). |
| `INTEGRITY_FAILED` | Source file could not be read/hashed | Re-ingest a readable copy, or discard and document exception. |

#### Step-by-Step Workflow
1. Use the **All triggers** dropdown at the top right to filter by trigger type (e.g., review all `TITLE_OVERFLOW` items together).
2. For title-overflow items, use the inline text box with the live `XX/35` character counter and click **Shorten & resolve** to immediately validate and commit.
3. For other items, choose one of four attributed actions on the card:
   - **Shorten & resolve** *(title overflows only)* — Validates the new ≤ 35-char title and commits cleanly.
   - **Accept as-is (override)** — Commits the record with an explicit `OVERRIDE` badge in the Ledger and audit log.
   - **Load into constructor** — Copies all fields (and extension) into **02 · Constructor** for full manual editing.
   - **Discard** — Permanently removes the item from the queue and writes an attributed `DISCARD` entry to the audit chain.
4. Click **Batch approve clean items** to commit all queued items whose fields currently pass every validation rule with zero triggers.

---

### Tab `05 · Search` — Archive Intelligence Search
**Purpose:** Fast, multi-facet legal discovery across your entire committed archive. Combines free-text search, structured 12-slot filters, date ranges, retention state filtering, and SHA-256 hash prefix lookup.

#### Step-by-Step Workflow
1. Narrow results using any combination of the 12 live filters (results update immediately as you type or select):
   - **Full-Text Query:** Searches canonical filename, title, case, author, original filename, and in-session extracted text snippets.
   - **Case / Matter** & **Author:** Substring filters on Slots 2 and 11.
   - **Taxonomy Dropdowns:** Filter by `TYPE`, `TYPE2`, `PRIV`, `PRIV2`, and `ORIGIN`.
   - **Date From** / **Date To:** Inclusive calendar range filter on Slot 1 (`DATE`).
   - **Retention State:** Filter to `ACTIVE`, `ARCHIVED`, `UNDER_HOLD`, `REVIEW_FOR_RETENTION`, `VOIDED`, or `REDACTED_MASTER`.
   - **SHA-256 Prefix:** Paste the first 6–16 characters of an intake file hash or ledger chain hash to locate an exact artifact.
2. Act on individual matches in the results table:
   - Click **QR** on any row to open its offline **QR Chain-of-Custody Certificate**.
   - Click **+Pkg** on any row to append that record directly to **07 · Case Packages**.
3. Act on the full filtered result set using the toolbar buttons:
   - **Reset filters:** Clears every search input and dropdown.
   - **Export filtered CSV** / **Export filtered JSON:** Downloads only the currently matched rows (CSV is formula-injection hardened for Excel/Sheets).
   - **Send matches to Case Package:** Sends every matching record straight into **07 · Case Packages** and switches you to Tab 07.

---

### Tab `06 · Cleanup & Hold` — Policy Cleanup & Retention Lifecycle
**Purpose:** Audit your archive for governance risks and manage the cryptographically hash-chained **6-State Retention Lifecycle**, including Legal Holds (`UNDER_HOLD`).

#### Part A: Policy Cleanup & Anomaly Scanner
Automatically scans your Ledger, Smart Review Queue, Taxonomy, and Retention Log across 6 risk categories:
1. **Exact Hash Duplicates (`EXACT_HASH_DUPLICATE`):** Two or more ledger records share an identical intake SHA-256 digest.
2. **Part2 / Stem Collisions (`STEM_COLLISION_SERIES`):** Records disambiguated via `Part2`/`Part3` suffixes — review to verify whether they are distinct exhibits or accidental duplicates.
3. **Privilege Understatement (`PRIVILEGE_UNDERSTATEMENT`):** High-severity alert when `PRIV = PUBL` is paired with sensitive `TYPE` or `PRIV2` markers.
4. **Custom Taxonomy Drift (`CUSTOM_TAXONOMY_DRIFT`):** Flags codes outside the 166 core V9.1.0.1 master codes so custom extensions stay audited.
5. **Missing Intake SHA-256 (`MISSING_INTAKE_HASH`):** Highlights manually entered records that lack a source-file byte hash.
6. **Legal Holds & Stale SRQ (`UNDER_HOLD_REVIEW` / `STALE_SRQ`):** Tracks active legal holds and queue items awaiting attention.

Click **Export report JSON** or **Export report CSV** at any time to archive a compliance snapshot.

#### Part B: 6-State Retention Lifecycle Manager (`INV-RET-01`)
Every committed record starts in `ACTIVE`. Transitions never overwrite historical rows — they append to a separate SHA-256 hash-chained log (`ie9.retention`).

| State | Meaning & Governance Rule |
|---|---|
| `ACTIVE` | Normal active working record (default for all new commits). |
| `ARCHIVED` | Closed/historical archive record. |
| `UNDER_HOLD` | **Legal Preservation Hold.** Cryptographically blocks transitioning this record to `VOIDED`. |
| `REVIEW_FOR_RETENTION` | Flagged for scheduled retention/disposition review. |
| `VOIDED` | Retired/superseded record. **Strictly rejected if currently `UNDER_HOLD`.** |
| `REDACTED_MASTER` | Designates an approved redacted production master. |

**How to Apply a Hold or Transition:**
1. Pick the record in **Target Archive Record**.
2. Choose the **New Retention State** (e.g., `UNDER_HOLD (Legal Hold)`).
3. Type a **Mandatory Governance Justification / Hold Order Reference** (required — cannot be blank, e.g., `Preservation hold pursuant to Case 24CV10992 discovery notice`).
4. Click **Record Transition**. Confirm the new row appears in the **Retention lifecycle history** table and the badge reads `N transitions intact`.

---

### Tab `07 · Case Packages` — Case Package & Hearing Packet Builder
**Purpose:** Assemble court-ready or audit-ready exhibit chronologies by matter, check for privileged or held materials before external sharing, and export a deterministic, zero-dependency `.zip` bundle.

#### Step-by-Step Workflow
1. **Configure Packet Metadata:**
   - Choose a matter in **Filter by Matter (CASE)** (or keep `All matters`).
   - Fill in **Package Title**, **Forum / Recipient** (e.g., `Lane County Circuit Court`), **Preparer**, and optional **Packet Notes / Scope** (e.g., Bates prefix or redaction log summary).
2. **Populate & Order Exhibits:**
   - Click **Load all matching matter records** (or add hand-picked records from **05 · Search** via **+Pkg** / **Send matches to Case Package**).
   - Click **Auto-sort chronological** to sort exhibits by `DATE` and auto-renumber `EXH-001`, `EXH-002`, etc.
   - Fine-tune manually: edit any **Exhibit #** text box directly (e.g., `EXH-A`, `BATES-001`), reorder rows with **↑** / **↓**, or remove rows with **✕** (or **Clear selection** to start over).
3. **Check the Privilege & Legal Hold Redaction Warning Banner:**
   - If any selected exhibit carries `PRIV` in `{ATTY, WORK, PRIV, SECR, SEAL, HIPA, MEDI}` or retention state `UNDER_HOLD`, a prominent red warning banner lists every sensitive exhibit so you verify redactions before external production.
4. **Export Your Deliverable:**
   - **Download Case Package (.zip):** Generates a deterministic, CRC-32 verified ZIP archive containing 5 files:
     1. `MANIFEST.json` — Full structured metadata, exhibit array, Ledger chain tip, and `manifestSha256` integrity hash.
     2. `CHRONOLOGY.csv` — Formula-safe exhibit table ready for Excel/Google Sheets.
     3. `HEARING_PACKET_INDEX.html` — Clean, printable cover sheet & exhibit index with an embedded offline verification QR code.
     4. `collect-package.sh` — macOS/Linux script that safely copies (`cp -n`) your renamed files into `./exhibits/EXH-001__<canonical-name>`.
     5. `collect-package.ps1` — Windows PowerShell equivalent (`Copy-Item -LiteralPath`).
   - Or download individual files directly via **Manifest JSON**, **Chronology CSV**, or **Printable Packet HTML**.

---

### Tab `08 · Ledger & QR` — Master Ledger, Rename Scripts, QR Custody & Encrypted Backups
**Purpose:** Your permanent system of record. Inspect every committed row, generate offline QR Chain-of-Custody certificates, export OS-safe rename/undo scripts, verify cryptographic hash chains, migrate V6.2 archives, and create AES-256-GCM encrypted backups.

#### Section A: Master Ledger & Toolbar Actions
- **4 KPI Cards:** `Committed` row count, `Chain` status (`INTACT` / `BROKEN`), `Next ID` (`FILE########`), and `Conformance` percentage.
- **Quick Filter Bar:** Type any ID, filename, case, or type to filter rows live.
- **Row Badges & Custody Button:**
  - Badges highlight `NON-CONFORMANT`, `OVERRIDE` (accepted via SRQ override), or `Part2`/`Part3` disambiguations.
  - Click **QR** on any row to open the **QR Chain-of-Custody Certificate** modal (encodes version, Archive ID, canonical filename, intake SHA-256, ledger chain hash prefix, retention state, and ISO timestamp as a scannable offline QR code). Inside the modal, click **Download QR SVG**, **Download QR PNG**, or **Copy Custody JSON**.
- **Export, Script & Verification Buttons:**
  - **Export CSV** — Full Ledger spreadsheet (formula-injection hardened).
  - **Export JSONL** / **Import JSONL** — Interoperable JSON Lines format compatible with the EFNAI Python CLI (`python_tools`).
  - **`rename.sh`** (macOS/Linux Bash), **`rename.ps1`** (Windows PowerShell, supports `-WhatIf` dry run), **`rename.bat`** (Windows CMD) — Safe, collision-guarded scripts that rename your original files on disk to their canonical V9.1.0.1 filenames.
  - **`undo.sh`** — Exact inverse script generated from the same Ledger to revert renames cleanly if ever needed.
  - **Verify chain** — Independently recomputes and verifies the SHA-256 hash links across every row in the Ledger, Audit Log, and Retention Log.
  - **Import V6.2** — Migrates legacy EFNAI V6.2 records (`INV-MIG-01`), preserving original `FILE` IDs and routing any title overflows or unclassified segments safely to **04 · Review Queue**.
  - **Clear inputs** — Resets only transient form fields and staged files; **never** erases your append-only Ledger or audit history.

#### Section B: Distribution by TYPE & Integrity Vault
- **Distribution by TYPE:** Bar breakdown of all committed records by primary `TYPE`.
- **Integrity Vault:** Displays the last 50 intake metadata records (`Original name`, `SHA-256`, `Bytes`, `Source`, `Captured`). Click **Verify metadata** to check every vault entry for structural integrity and missing/altered digests.

#### Section C: Encrypted Backup & Restore (AES-256-GCM)
> **Store Your Passphrase Separately:** Backups use `AES-256-GCM` with `PBKDF2-SHA256` (≥ 600,000 iterations) and a unique salt and IV per export. EFNAI never saves your passphrase — if you lose it, the encrypted backup cannot be recovered.

- **To Back Up:** Enter a passphrase (12+ characters) in both fields and click **Download encrypted backup**. Saves an `.efnai-vault.json` envelope containing your Ledger, Smart Review Queue, Retention Log, Taxonomy, ID high-water mark, and Audit Chain (never raw file bytes or API keys).
- **To Restore / Move Devices:** Select the `.efnai-vault.json` file under **Encrypted backup file**, enter the passphrase, and click **Verify and restore backup**. EFNAI verifies authentication tags and chain integrity before prompting for confirmation, logs a `RESTORE` audit event, and never lowers the ID high-water mark.

---

### Tab `09 · Schema & Settings` — Schema, Taxonomy, AI Credentials & Self-Test
**Purpose:** Inspect the live 12-part schema, manage controlled taxonomy dictionaries (including the V8F Litigation & Discovery pack), configure optional memory-only AI credentials, and run the built-in cryptographic invariant self-test suite.

#### Section A: Segment Schema
Read-only reference table displaying all 12 data-driven slots (`#`, `Slot`, `Pattern`, `Max`, `Required`, `Group`) directly powering the validator and serializer.

#### Section B: Master Taxonomy & Extensions
- Displays all 7 controlled dictionaries (`166` master V9.1.0.1 codes synced with [`taxonomy/`](../taxonomy/)): `TYPE`, `TYPE2`, `VER`, `PRIV`, `PRIV2`, `ORIGIN`, and `ORIGIN2`.
- Use the search box (**Search all 7 taxonomy dictionaries by code or description…**) to find any code instantly.
- **Load V8 Legal Pack (+28):** Idempotently adds 28 specialized Litigation & Discovery codes (e.g., `DEPO`, `DISC`, `INTR`, `RFPD`, `SUBP`, `EXHB`, `MOTN`, `ORDR`, etc.) from [`extensions_v8_legal.json`](../taxonomy/extensions_v8_legal.json).
- **Add Custom Code:** In any dictionary card, type a 2–8 character uppercase code and description to add an audited custom entry (logged in the audit chain).
- **Export JSON** / **Export CSV:** Export your current taxonomy snapshot for team standardization or CLI sync.
- **Reset custom codes:** Removes user-added/extension codes while keeping all 166 core V9.1.0.1 master codes intact.

#### Section C: Multi-Provider AI Credential (`INV-SEC-02`)
- Choose among 5 providers: **Google Gemini**, **Anthropic Claude**, **OpenRouter**, **OpenAI Compatible**, or **Local Ollama** (`http://localhost:11434`, zero-cloud, no key required).
- Enter the **Model ID** and (for cloud providers) paste your API key and click **Hold 30 min**.
- The key stays strictly in volatile JavaScript memory for up to 30 minutes (never written to IndexedDB, `localStorage`, or encrypted backups). Click **Forget** at any moment to wipe it immediately.

#### Section D: Invariant Self-Test
Click **Run suite** (or press `Ctrl+R`) to execute the built-in diagnostic test harness directly inside your browser/app, verifying 12-part round-trips, `NA` secondary-only enforcement, title-overflow routing, `Part2` deduplication, SHA-256 hash-chain tamper detection, `UNDER_HOLD` lock enforcement, ZIP/QR generation, and AES-256-GCM encryption on your device.

---

## 5. Practical End-to-End Playbooks

### Playbook A: Rename a Folder of 20 Client Files Safely on Your Mac/PC
1. Open **03 · Ingestion**, set **Intake Source** (e.g., `CLOD.GDRV`), and enter a **Matter Context** (e.g., `Matter: SmithVWong`).
2. Drop all 20 files into the drop zone and click **Run local extraction** (optionally click **Refine with AI**).
3. Click **Commit all ready** for clean files, then **Queue all flagged** for any amber items.
4. Switch to **04 · Review Queue** (`4`), shorten any `TITLE_OVERFLOW` names or fix missing dates, and resolve every remaining item until the badge reads `SRQ 0`.
5. Switch to **08 · Ledger & QR** (`8`), click **Verify chain**, and download **`rename.sh`** (macOS/Linux) or **`rename.ps1`** (Windows) plus **`undo.sh`**.
6. Put the script in the folder with your original files and run it (on PowerShell, preview safely first with `-WhatIf`).

### Playbook B: Place Evidence on Legal Hold & Assemble a Hearing Packet
1. Open **05 · Search** (`5`) and filter by **Case / Matter** and **Date From / To**.
2. Note the Archive ID (`FILE########`) of any critical record that must be preserved, open **06 · Cleanup & Hold** (`6`), select it under **Target Archive Record**, choose `UNDER_HOLD (Legal Hold)`, enter the court/order reference, and click **Record Transition**.
3. Return to **05 · Search** (`5`), verify your filtered results, and click **Send matches to Case Package**.
4. In **07 · Case Packages** (`7`), enter the **Package Title**, **Forum / Recipient**, and **Preparer**, click **Auto-sort chronological**, review the red **Privilege & Legal Hold Redaction Warning** banner, and click **Download Case Package (.zip)**.

### Playbook C: Move Your Archive Between Browser, Mac, iPhone, and Android
1. On Device 1, open **08 · Ledger & QR** (`8`), scroll to **Encrypted Backup**, enter a strong 12+ character passphrase twice, and click **Download encrypted backup** (on iOS/Android, save via the native Share Sheet).
2. Transfer the `.efnai-vault.json` file to Device 2 via AirDrop, Drive, or Files.
3. On Device 2, open **08 · Ledger & QR** (`8`), choose the file under **Encrypted backup file**, enter the passphrase, and click **Verify and restore backup**.

---

## 6. Quick Troubleshooting & FAQ

- **Why didn't EFNAI rename the file on my computer when I clicked Commit?**  
  By design, web browsers and sandboxed mobile apps never silently mutate your files. EFNAI records the immutable canonical mapping first, then generates deterministic, collision-safe **`rename.sh`**, **`rename.ps1`**, **`rename.bat`**, and **`undo.sh`** scripts in **08 · Ledger & QR** so you stay in full control of disk changes.
- **Why was my file sent to Review Queue instead of committed?**  
  EFNAI refuses to guess or clip metadata (`INV-SRQ-01` / `INV-SRQ-02`). Check the amber trigger badge in **04 · Review Queue** — the most common causes are `TITLE > 35` characters, an ambiguous or missing date, or low automatic confidence.
- **Why did EFNAI reject setting a record to `VOIDED`?**  
  That record is currently in `UNDER_HOLD` (`INV-RET-01`). Legal holds cryptographically block voiding until an authorized operator records an explicit transition out of `UNDER_HOLD` with a written justification.
- **Does `Clear inputs` in Tab 08 delete my archive?**  
  No. **Clear inputs** clears only unsaved form fields and staged ingestion envelopes; your committed Ledger, Vault, Retention Log, and Audit Chain are strictly append-only.
- **Where are my AI API keys stored?**  
  Nowhere on disk. They live solely in volatile memory for 30 minutes (or until you click **Forget** or close/reload the app) and are never included in encrypted backups.
