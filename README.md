# Index Engine — EFNAI V9.1.0.1 (Unified Cross-Platform Suite)

An offline-first enterprise & legal document nomenclature, cryptographic hash-chained ledger, retention governance, and evidentiary case-packaging suite targeting **Web/PWA, macOS, iOS App Store, Android Google Play Store, and Python CLI**.

The canonical browser and mobile runtime is the single self-contained 9-tab SPA at [`v9/index.html`](v9/index.html), bundled byte-for-byte into the native macOS (`mobile/macos/`), iOS (`mobile/capacitor/ios/`), and Android (`mobile/capacitor/android/`) apps. The companion zero-dependency Python automation suite lives in [`python_tools/`](python_tools/) and shares the exact [`taxonomy/`](taxonomy/) JSON dictionaries and V2 SHA-256 hash-chain contract. Historical V6.2 files (`index.html`, `Index Engine V6.2  Code`) remain untouched for archival reference.

## Normative Specification (V9.1.0.1 Sections 00–13)

The **MASTER Enterprise File Namer V9.1.0.1 Documentation (Updated 19 Dec 2026, Sections 00–13 including Addendum)** is the authoritative specification and supersedes V6.0, V6.2, V7.0, and V8F wherever they conflict. Best-of-breed capabilities from V7.0 (Python batch/watcher/search automation) and V8F (`v8f.pplx.app`: Dashboard KPIs, Demo Matter, Policy Tutor, and 28 non-conflicting legal/discovery taxonomy codes) are integrated cleanly without altering the canonical V9.1.0.1 contract. See [`docs/SPEC-AUDIT.md`](docs/SPEC-AUDIT.md) (Rev 4) and [`docs/EFNAI-Feature-Comparison-Matrix.xlsx`](docs/EFNAI-Feature-Comparison-Matrix.xlsx).

The canonical 12-part order is:

```text
DATE, CASE, TYPE, TYPE2, TITLE, VER, PRIV, PRIV2, ORIGIN, ORIGIN2, AUTHOR, ID
```

Because `DATE` is `YYYY.MM.DD`, 12 semantic parts occupy **14 period-delimited fields**. File extensions (`.pdf`, `.docx`, `.tar.gz`) follow `ID` and are external metadata.

- **`NA` scope:** permitted **only** in secondary slots (`TYPE2`, `PRIV2`, `ORIGIN2`).
- **Title overflow (`INV-SRQ-02`):** `TITLE > 35` characters is preserved verbatim and routed to the Smart Review Queue — never silently truncated.
- **Deduplication (`INV-DUP-01/02`):** exact non-ID tuple collisions append `Part2`, `Part3`, … with **no hyphen**, re-tested on every candidate.
- **Archive IDs (`INV-ID-01`):** monotonic 8-digit `FILE00000001` IDs backed by a persistent high-water mark; legacy IDs are preserved verbatim during migration.
- **Retention lifecycle (`INV-RET-01`):** 6 states (`ACTIVE`, `ARCHIVED`, `UNDER_HOLD`, `REVIEW_FOR_RETENTION`, `VOIDED`, `REDACTED_MASTER`) stored in a separate append-only hash chain so committed ledger rows are never mutated and `UNDER_HOLD -> VOIDED` is hard-blocked (`HOLD_LOCK`).

## What Is Included

| Surface | Path | Key Capabilities |
|---|---|---|
| **Canonical 9-Tab SPA (Web/PWA)** | [`v9/index.html`](v9/index.html) | All 9 workspace tabs unlocked by default + optional Interactive 9-Tab Welcome Tour (offline Web Speech voice narration + word-synchronized CC subtitles, hands-on stops, End-of-Tab Capstone Labs, and 12-question `≥85%` certification quizzes), **Administrator Governance Console** (one-click Unlock All / Quiz-Lock All / Hard-Lock All + per-tab locks, paywall enforcement & quota controls, Stripe Payment Links, and activation/promo code generator), Dashboard + Demo Matter, Constructor + Policy Tutor, Batch/Cloud/`.eml` Ingestion, 5-provider AI (Gemini, Claude, OpenRouter, OpenAI, zero-cloud Ollama), Smart Review Queue, Faceted Search, 7-Category Cleanup & Retention Lifecycle, Pure-JS Case Package ZIP Builder, Master Ledger + ISO QR Chain-of-Custody (V1–V14), Settings + V8 Legal Pack (+28 codes), AES-256-GCM Backup, Dark/Light/System theme. |
| **Taxonomy Dictionaries** | [`taxonomy/`](taxonomy/) | 7 master JSON dictionaries (166 codes) + `extensions_v8_legal.json` (28 codes) verified by `npm run check:taxonomy`. |
| **macOS Universal App** | [`mobile/macos/`](mobile/macos/) | Native SwiftUI + WKWebView loopback shell (`arm64` + `x86_64`, macOS 13+), `Workspace` `Cmd+1..9` tab menu, `Cmd+Shift+E`/`V` export & chain verify, `PrivacyInfo.xcprivacy`, offline-by-default entitlements + opt-in `--enable-network-ai` signing flag. |
| **iOS App Store App** | [`mobile/capacitor/ios/`](mobile/capacitor/ios/) | Capacitor 9.2.1 + SwiftPM (iOS 16+), native StoreKit 2 IAP bridge (`EfnaiPurchasesPlugin`), iOS Share Sheet export bridge, `PrivacyInfo.xcprivacy` (`CA92.1`, `C617.1`), App Store metadata, `ExportOptions.template.plist`, and Privacy Nutrition Label. |
| **Android Google Play App** | [`mobile/capacitor/android/`](mobile/capacitor/android/) | Capacitor 9.2.1 (API 24–36), Google Play Billing v7 IAP bridge (`EfnaiPurchasesPlugin`), `MainActivity` `NativeExportBridge` (`window.EFNAINativeExport`) + `FileProvider` share sheet, ProGuard keep-rules, env-var release signing (`.aab`), Play Store listing & Data Safety declaration. |
| **Python Automation Suite** | [`python_tools/`](python_tools/) | Zero-dependency stdlib CLI (`python3 -m python_tools`): policy, atomic hash-chained ledger, batch renamer + SHA-256 rollback, inbox watcher, `.eml` MIME & cloud folder intake, SQLite FTS5 search, 7-category anomalies, Case Package ZIP builder, `cron`/`launchd`/`systemd`/`schtasks` templates. |
| **Terminal Command Engine** | [`tools/terminal-engine.html`](tools/terminal-engine.html) | Self-contained 12-protocol bash/zsh + PowerShell command generator (including Python batch/watcher/search/packages and Mac/iOS/Play Store release workflows). |
| **Comparison Matrix** | [`docs/EFNAI-Feature-Comparison-Matrix.xlsx`](docs/EFNAI-Feature-Comparison-Matrix.xlsx) | 4-sheet styled workbook (60 features across V6/V6.2/V7/V8F/V9.1.0.1/Repo Before/Now, Version Lineage, Platform Store Readiness, 194-code Taxonomy Audit) + flat CSV. |

## Quick Start

### 1. Run the SPA (no install required)
Open `v9/index.html` directly in any modern browser, or serve locally:

```sh
npm run serve
```

### 2. Run the Python CLI (stdlib-only, Python 3.11+)
```sh
python3 -m python_tools selftest
python3 -m python_tools batch-rename ./inbox --ledger ./efnai-ledger.json --case DemoMatter2026
python3 -m python_tools watch --inbox ./inbox --archive ./archive --ledger ./efnai-ledger.json --once
python3 -m python_tools search --ledger ./efnai-ledger.json --cs DemoMatter2026
python3 -m python_tools package --ledger ./efnai-ledger.json --matter DemoMatter2026 --out ./DemoMatter2026.zip
```

### 3. Run All Development & CI Verification Gates
Requires Node.js 22+ and Python 3.11+:

```sh
npm ci
npm --prefix mobile/capacitor ci
npm run lint
npm run check:build
npm --prefix mobile/capacitor run android:sync
npm --prefix mobile/capacitor run ios:sync
npm --prefix mobile/capacitor test
```

Optional maintenance-time CSS rebuilds (both shipped HTML files already contain inlined Tailwind CSS):

```sh
npm run build:spa
npm run build:terminal
```

## Documentation & Guides

- [`docs/SPEC-AUDIT.md`](docs/SPEC-AUDIT.md): Rev 4 normative V9.1.0.1 contract (Sections 00–13) and cross-version reconciliation.
- [`docs/EFNAI-Feature-Comparison-Matrix.xlsx`](docs/EFNAI-Feature-Comparison-Matrix.xlsx) & [`docs/EFNAI-Feature-Comparison-Matrix.csv`](docs/EFNAI-Feature-Comparison-Matrix.csv): full feature, lineage, platform, and taxonomy comparison matrix.
- [`docs/NEXT-STEPS-ROADMAP.md`](docs/NEXT-STEPS-ROADMAP.md): exact commands for macOS notarization, iOS App Store Connect, and Google Play Console release plus post-release priorities.
- [`docs/GUIDE-SPA.md`](docs/GUIDE-SPA.md), [`docs/GUIDE-MACOS.md`](docs/GUIDE-MACOS.md), [`docs/GUIDE-IOS.md`](docs/GUIDE-IOS.md), [`docs/GUIDE-ANDROID.md`](docs/GUIDE-ANDROID.md), [`docs/GUIDE-RELEASE.md`](docs/GUIDE-RELEASE.md).
- [`docs/SESSION-PLAN.md`](docs/SESSION-PLAN.md) & [`docs/SESSION-9-REPORT.md`](docs/SESSION-9-REPORT.md).

## Accounts, Administrator Governance & Paywall

- **Default workspace state:** All 9 workspace tabs are **unlocked by default**. The voice-narrated 9-Tab Welcome Tour, End-of-Tab Capstone Labs, and 12-question quizzes remain available anytime from the **Tour** header button.
- **Administrator Governance Console:** Authorized Admin accounts (including `B@pulselaw.me`, `brian.kingbsk@gmail.com`, `brianking00999@gmail.com`, and `briansking@me.com`, plus any account granted the Firebase custom claim `admin: true` or Firestore `users/{uid}.role == "admin"`) see an **Admin** header button that opens the Governance Console to:
  - Lock or unlock all 9 tabs with one click (**Unlock All**, **Lock All · Require ≥85% Quiz**, or **Hard-Lock All**) or configure each tab individually (`unlocked` | `quiz` | `hard`), with a live **Preview locks as regular user** toggle.
  - Toggle paywall enforcement, adjust the free-tier file quota (default **15 distinct files**) and trial days (default **7 days**), configure direct **Stripe Payment Links** (`https://buy.stripe.com/...`), and generate single- or multi-use **Activation / Promo Codes** (`EFNAI-ANN-XXXXXXXX`).
- **Login portal:** Email/password, Google, and Apple sign-in (Firebase Auth in cloud mode; PBKDF2-SHA256 local accounts in on-device demo mode). Each user receives an isolated archive namespace, tour progress, and plan state.
- **Paywall & Store IAPs:** Supports Stripe Checkout Sessions + Customer Portal (`backend/functions/`), zero-backend Stripe Payment Links, Admin activation codes, Apple StoreKit 2 JWS verification, and Google Play Billing v7 verification for `org.efnai.indexengine.{daily,weekly,monthly,annual}`. See [`backend/README.md`](backend/README.md) for production credential setup.
