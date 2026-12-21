#!/usr/bin/env python3
"""Stdlib-only OpenXML (.xlsx) and CSV generator for the EFNAI Feature Comparison Matrix.

Produces:
  - docs/EFNAI-Feature-Comparison-Matrix.xlsx (4 styled worksheets)
  - docs/EFNAI-Feature-Comparison-Matrix.csv  (Sheet 1 flat export)
"""

from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path
from typing import Dict, List, Sequence, Tuple
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parent.parent
TAX_DIR = REPO_ROOT / "taxonomy"
OUT_XLSX = REPO_ROOT / "docs" / "EFNAI-Feature-Comparison-Matrix.xlsx"
OUT_CSV = REPO_ROOT / "docs" / "EFNAI-Feature-Comparison-Matrix.csv"

# ─────────────────────────────────────────────────────────────────────────────
# Sheet 1: 60-row Cross-Source Feature Comparison Matrix
# Columns: ID, Domain, Feature, V6 / V6.2, V7.0, V8 / V8F Live, V9.1.0.1 Master Spec,
#          Repo Before (9b724fc), Repo Now (Unified V9.1.0.1), Implementation & Evidence
# ─────────────────────────────────────────────────────────────────────────────
FEATURE_HEADERS = [
    "ID",
    "Domain",
    "Feature / Capability",
    "V6 / V6.2",
    "V7.0",
    "V8 / V8F Live",
    "V9.1.0.1 Master Spec",
    "Repo Before (9b724fc)",
    "Repo Now (Unified V9.1.0.1)",
    "Implementation & Code Reference",
]

FEATURE_ROWS: List[List[str]] = [
    # Nomenclature & Policy
    ["F-01", "Nomenclature", "12-part / 14-dot-field canonical structure (DATE..AUTHOR.ID)", "Missing (9-part)", "Partial (10-part)", "Partial (8–9 part legal)", "Full (Authoritative)", "Full", "Full", "v9/index.html (SEGMENTS, LAYOUT), python_tools/policy.py"],
    ["F-02", "Nomenclature", "Strict secondary-only NA rule (TYPE2, PRIV2, ORIGIN2 only)", "Missing", "Missing", "Missing", "Full (INV-NOM-03)", "Full", "Full", "v9/index.html (validate), python_tools/policy.py (validate)"],
    ["F-03", "Nomenclature", "TITLE > 35 chars preserved verbatim & routed to SRQ (never truncated)", "Missing (truncated)", "Partial (warn)", "Missing (truncated)", "Full (INV-SRQ-02)", "Full", "Full", "v9/index.html (sanitize/validate), python_tools/policy.py"],
    ["F-04", "Nomenclature", "Duplicate collision suffix Part2/Part3 (no hyphen, re-tested)", "Missing (_dup)", "Partial (-v2)", "Partial (_copy)", "Full (INV-DUP-02)", "Full", "Full", "v9/index.html (disambiguate), python_tools/policy.py (disambiguate)"],
    ["F-05", "Nomenclature", "Monotonic 8-digit FILE######## ID with high-water protection", "Partial (6-digit)", "Partial (6-digit)", "Partial (counter)", "Full (INV-ID-01)", "Full", "Full", "v9/index.html (nextIdFull), python_tools/ledger.py (idHighWater)"],
    ["F-06", "Nomenclature", "Multi-part file extension preserved outside 12 semantic parts (.tar.gz)", "Partial", "Partial", "Partial", "Full (INV-NOM-06)", "Full", "Full", "v9/index.html (normalizeExtension, buildFilename), python_tools/policy.py"],
    ["F-07", "Nomenclature", "Windows reserved device name guard (CON/PRN/AUX/NUL/COM1..LPT9)", "Missing", "Partial", "Missing", "Full (U-09)", "Full", "Full", "v9/index.html (guard), python_tools/policy.py (guard)"],
    ["F-08", "Nomenclature", "180-character canonical filename length budget enforcement", "Missing", "Partial", "Missing", "Full", "Full", "Full", "v9/index.html (commitRecord), python_tools/ledger.py (commit_record)"],
    ["F-09", "Nomenclature", "Legacy V6.2 -> V9.1.0.1 lossless additive migration (IDs preserved)", "N/A", "Partial", "Missing", "Full (INV-MIG-01)", "Full", "Full", "v9/index.html (migrateV62)"],
    ["F-10", "Nomenclature", "10,000-record deterministic round-trip invariant test", "Missing", "Missing", "Missing", "Full", "Full (JS)", "Full (JS + Python)", "tools/tests/v9-engine.test.js, python_tools/tests/test_efnai_v9.py"],

    # Taxonomy Governance
    ["F-11", "Taxonomy", "166 governed V9.1.0.1 master codes across 7 controlled slots", "Partial (~40)", "Partial (~68)", "Partial (~75)", "Full (166 master)", "Full (inline only)", "Full (JSON + JS + Py)", "taxonomy/*.json, tools/check-taxonomy.mjs, v9/index.html"],
    ["F-12", "Taxonomy", "Standalone machine-readable taxonomy/*.json dictionaries with CI parity gate", "Missing", "Partial (YAML)", "Missing", "Full (Sec 06)", "Missing", "Full", "taxonomy/{types,types2,privileges,privileges2,origins,origins2,versions}.json"],
    ["F-13", "Taxonomy", "Optional V8F Litigation & Discovery Extension Pack (+28 non-conflicting codes)", "Missing", "Missing", "Full (native V8F)", "Optional Ext", "Missing", "Full (Opt-in Pack)", "taxonomy/extensions_v8_legal.json, v9/index.html (loadV8LegalExtensionPack)"],
    ["F-14", "Taxonomy", "Safe reset of unreferenced custom codes (retains codes used by ledger/SRQ)", "Missing", "Missing", "Missing", "Full", "Missing", "Full", "v9/index.html (resetCustomTaxonomy)"],
    ["F-15", "Taxonomy", "Live taxonomy dictionary search & JSON export", "Missing", "Missing", "Partial", "Full", "Partial", "Full", "v9/index.html (Settings tab taxonomy explorer)"],

    # UI & User Experience
    ["F-16", "Workbench UI", "Unified 9-tab workbench (Dashboard..Settings)", "Partial (3 tabs)", "Partial (4 tabs)", "Partial (6 tabs)", "Full (Sec 01–13)", "Partial (5 tabs)", "Full (9 tabs)", "v9/index.html (nav[role=tablist], 9 views)"],
    ["F-17", "Workbench UI", "Executive Dashboard with KPIs, bar breakdowns, recent activity & quick actions", "Missing", "Partial", "Full", "Full (Sec 12)", "Missing", "Full", "v9/index.html (view-dashboard, renderDashboard)"],
    ["F-18", "Workbench UI", "One-click Demo Matter (5 legal records, 1 UNDER_HOLD, 1 SRQ example)", "Missing", "Missing", "Full (sample pack)", "Full", "Missing", "Full", "v9/index.html (loadDemoMatter)"],
    ["F-19", "Workbench UI", "Policy Tutor ('Why This Value?') live slot-by-slot compliance explainer", "Missing", "Missing", "Partial (tooltips)", "Full (Sec 12)", "Missing", "Full", "v9/index.html (explainSlotPolicy)"],
    ["F-20", "Workbench UI", "Tri-state Dark / Light / System color theme toggle with persisted pref", "Missing", "Missing", "Partial (dark/light)", "Full", "Missing (dark only)", "Full", "v9/index.html (applyTheme, #btnTheme)"],
    ["F-21", "Workbench UI", "Mobile-safe viewport-fit=cover, safe-area insets & 44px touch targets", "Missing", "Missing", "Partial", "Full", "Partial", "Full", "v9/index.html (CSS safe-area & pointer:coarse rules)"],
    ["F-22", "Workbench UI", "Single self-contained HTML SPA with inlined Tailwind (zero CDN runtime)", "Partial (CDN)", "Partial (CDN)", "Missing (external)", "Full", "Full", "Full", "v9/index.html, tools/inline-tailwind.mjs, tools/check-build.mjs"],

    # Ingestion, AI & Cloud Intake
    ["F-23", "Intake & AI", "SHA-256 intake hashing with immediate File byte discard (zero raw bytes stored)", "Missing", "Partial", "Missing", "Full (INV-SEC-01)", "Full", "Full", "v9/index.html (runExtraction), python_tools/cloud_intake.py"],
    ["F-24", "Intake & AI", "Client-side text/HTML/PDF/ipynb/.eml snippet extraction (<=1,200 chars, RAM-only)", "Missing", "Partial", "Partial", "Full (Sec 08)", "Missing", "Full", "v9/index.html (extractSnippetFromBytes), python_tools/ai_namer.py"],
    ["F-25", "Intake & AI", "RFC-822 .eml email header & MIME attachment parser", "Missing", "Partial", "Missing", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (parseEmlHeaders), python_tools/cloud_intake.py (ingest_eml)"],
    ["F-26", "Intake & AI", "Cloud intake source tagging (Gmail, Outlook, Drive, Dropbox, OneDrive, GitHub)", "Missing", "Partial", "Partial", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (#intakeSource), python_tools/cloud_intake.py"],
    ["F-27", "Intake & AI", "Multi-provider AI classification (Gemini, Claude, OpenRouter, OpenAI, Ollama)", "Partial (Gemini)", "Partial (OpenAI)", "Partial (Perplexity)", "Full (BYOK + Local)", "Partial (Gemini only)", "Full (5 providers)", "v9/index.html (callAiProvider), python_tools/ai_namer.py (classify_with_ai)"],
    ["F-28", "Intake & AI", "Memory-only AI API key with 30-minute auto-expiry (never in storage/backups)", "Missing (localStorage)", "Partial", "Missing", "Full (C-05 fix)", "Full", "Full", "v9/index.html (S.apiKey, S.apiKeyExpiresAt)"],
    ["F-29", "Intake & AI", "Zero-cloud local Ollama classification (http://127.0.0.1:11434, no API key)", "Missing", "Missing", "Missing", "Full", "Missing", "Full (SPA + Py)", "v9/index.html (callAiProvider ollama), python_tools/ai_namer.py"],
    ["F-30", "Intake & AI", "Smart Review Queue (SRQ) with attributed human resolution & audit events", "Missing", "Partial", "Partial", "Full (INV-SRQ-01/03)", "Full", "Full", "v9/index.html (enqueue/resolveQueue), python_tools/ledger.py"],

    # Search, Governance & Retention
    ["F-31", "Search & Audit", "Faceted archive search (TYPE/PRIV/ORIGIN/retention/date/hash/case/snippet)", "Partial (text filter)", "Partial", "Full", "Full (Sec 10)", "Partial (basic filter)", "Full (SPA + FTS5)", "v9/index.html (searchArchive), python_tools/search_index.py"],
    ["F-32", "Search & Audit", "SQLite FTS5 full-text search index over ledgers & metadata", "Missing", "Partial", "Missing", "Full (Sec 10)", "Missing", "Full (Python)", "python_tools/search_index.py (ArchiveSearchIndex)"],
    ["F-33", "Search & Audit", "7-category automated policy anomaly scanner (duplicates, PUBL+SSN, drift, etc.)", "Missing", "Partial", "Partial", "Full (Sec 11)", "Missing", "Full (SPA + Py)", "v9/index.html (analyzePolicyAnomalies), python_tools/search_index.py"],
    ["F-34", "Retention", "6-state Retention Lifecycle (ACTIVE/ARCHIVED/UNDER_HOLD/REVIEW/VOIDED/REDACTED)", "Missing", "Partial (3 states)", "Partial (hold flag)", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (RETENTION_STATES), python_tools/ledger.py"],
    ["F-35", "Retention", "INV-RET-01 Legal Hold Lock (UNDER_HOLD -> VOIDED hard-blocked with HOLD_LOCK)", "Missing", "Missing", "Missing", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (makeRetentionEntry), python_tools/ledger.py"],
    ["F-36", "Retention", "Separate append-only hash-chained retention log (never mutates ledger rows)", "Missing", "Missing", "Missing", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (Store.K.retention), python_tools/ledger.py"],

    # Cryptographic Integrity & Packaging
    ["F-37", "Cryptography", "V2 SHA-256 hash-chained Master Ledger & Audit Log with tamper detection", "Missing", "Partial (hash only)", "Partial", "Full (U-18)", "Full", "Full (JS=Py parity)", "v9/index.html (rowHash/verifyChain), python_tools/policy.py (row_hash)"],
    ["F-38", "Cryptography", "AES-256-GCM / PBKDF2-SHA256 encrypted backup export & verified restore", "Missing", "Missing", "Missing", "Full", "Full", "Full", "v9/index.html (encryptBackup/decryptBackup/restoreEncryptedBackup)"],
    ["F-39", "Cryptography", "Multi-tab serialized IndexedDB transactions + localStorage journal fallback", "Missing", "Missing", "Missing", "Full", "Full", "Full", "v9/index.html (Store.transact)"],
    ["F-40", "Cryptography", "Pure-JS ISO/IEC 18004 QR Code encoder (ECC L, V1–V14) for chain-of-custody", "Missing", "Missing", "Partial (CDN QR)", "Full (Sec 12)", "Missing", "Full (jsQR verified)", "v9/index.html (encodeQrMatrix, renderQrSvg, openQrCustody)"],
    ["F-41", "Packaging", "Pure-JS CRC-32 PKZIP builder & Case Package ZIP bundler", "Missing", "Partial (Python)", "Partial", "Full (Sec 12/13)", "Missing", "Full (SPA + Py)", "v9/index.html (buildZipArchive/buildCasePackageBundle), python_tools/package_builder.py"],
    ["F-42", "Packaging", "Case Package MANIFEST.json SHA-256, CSV chronology, printable HTML packet", "Missing", "Partial", "Partial", "Full (Sec 13)", "Missing", "Full (SPA + Py)", "v9/index.html (buildCasePackageBundle), python_tools/package_builder.py"],

    # Exports & Cross-OS Scripting
    ["F-43", "Exports", "CSV ledger export with UTF-8 BOM & spreadsheet formula-injection guard", "Partial", "Partial", "Full", "Full", "Full", "Full (SPA + Py)", "v9/index.html (exportCSV), python_tools/ledger.py (export_csv)"],
    ["F-44", "Exports", "JSONL ledger export and round-trip JSONL import", "Missing", "Partial", "Missing", "Full", "Missing", "Full (SPA + Py)", "v9/index.html (JSONL handlers), python_tools/ledger.py (export/import_jsonl)"],
    ["F-45", "Exports", "Cross-OS rename scripts: rename.sh, rename.bat, undo-rename.sh", "Partial (sh)", "Full", "Partial", "Full", "Full", "Full (SPA + Py)", "v9/index.html (renameScript/undoScript), python_tools/batch_renamer.py"],
    ["F-46", "Exports", "PowerShell rename.ps1 (-WhatIf SupportsShouldProcess, collision-safe)", "Missing", "Partial", "Missing", "Full", "Missing", "Full (SPA + Py)", "v9/index.html (buildRenamePs1, psQuote), python_tools/batch_renamer.py"],

    # Python Automation & Operations
    ["F-47", "Python CLI", "Zero-dependency stdlib Python automation package (`python3 -m python_tools`)", "Missing", "Partial (pip deps)", "Missing", "Full (Sec 09/13)", "Missing", "Full (11 modules)", "python_tools/__main__.py + 10 submodules"],
    ["F-48", "Python CLI", "Dry-run default directory batch renamer with SHA-256 verified rollback manifest", "Missing", "Partial", "Missing", "Full", "Missing", "Full", "python_tools/batch_renamer.py (batch_rename_directory, rollback_from_manifest)"],
    ["F-49", "Python CLI", "Inbox folder watcher (`--once` & daemon mode) with hash dedup & quarantine", "Missing", "Partial (watchdog)", "Missing", "Full (Sec 09)", "Missing", "Full", "python_tools/watcher.py (watch_inbox, process_inbox_once)"],
    ["F-50", "Python CLI", "Scheduled governance audit runner + cron / launchd / systemd / schtasks templates", "Missing", "Partial", "Missing", "Full (Sec 13)", "Missing", "Full", "python_tools/scheduler.py (run_governance_audit, generate_schedule_template)"],
    ["F-51", "Operations", "Self-contained Terminal Command Engine (parameterized Unix + PowerShell)", "Missing", "Missing", "Missing", "Optional", "Full (8 recipes)", "Full (12 recipes)", "tools/terminal-engine.html, tools/tests/terminal-engine.test.js"],

    # Native Desktop & Mobile Store Readiness (Mac, iOS, Android)
    ["F-52", "macOS App", "Universal macOS SwiftUI/WKWebView app (arm64+x86_64) bundling canonical SPA", "Missing", "Missing", "Missing", "Full", "Full (basic menu)", "Full (Workspace+Privacy)", "mobile/macos/IndexEngine/*.swift, mobile/macos/IndexEngine.xcodeproj"],
    ["F-53", "macOS App", "macOS Workspace menu (Cmd+1..9 tabs), Export CSV (Cmd+Shift+E), Verify (Cmd+Shift+V)", "Missing", "Missing", "Missing", "Full", "Missing", "Full", "mobile/macos/IndexEngine/{IndexEngineApp,BrowserModel,BrowserController}.swift"],
    ["F-54", "macOS App", "macOS offline-by-default sandbox + opt-in BYOK AI entitlements & PrivacyInfo.xcprivacy", "Missing", "Missing", "Missing", "Full", "Partial (offline only)", "Full", "mobile/macos/IndexEngine/{IndexEngine.online-ai.entitlements,PrivacyInfo.xcprivacy}, sign-app.sh"],
    ["F-55", "Android App", "Capacitor Android project (API 24–36) with native FileProvider export/share bridge", "Missing", "Missing", "Missing", "Full", "Partial (no bridge)", "Full", "mobile/capacitor/android/app/src/main/java/org/efnai/indexengine/MainActivity.java"],
    ["F-56", "Android App", "Env-var Play Store release signing (.aab), ProGuard bridge keep-rules & Data Safety kit", "Missing", "Missing", "Missing", "Full", "Missing", "Full", "mobile/capacitor/android/app/{build.gradle,proguard-rules.pro}, play-store/*"],
    ["F-57", "iOS App", "Capacitor iOS 15+ App Store project with PrivacyInfo.xcprivacy (CA92.1, C617.1)", "Missing", "Missing", "Missing", "Full", "Partial (no privacy)", "Full", "mobile/capacitor/ios/App/App/PrivacyInfo.xcprivacy, project.pbxproj"],
    ["F-58", "iOS App", "iOS Share Sheet native export bridge + App Store Connect metadata & ExportOptions template", "Missing", "Missing", "Missing", "Full", "Missing", "Full", "v9/index.html (download iOS share), mobile/capacitor/ios/app-store/*"],
    ["F-59", "CI & Quality", "Dynamic Capacitor version alignment check (resolves Dependabot PR #24 / Issue #17)", "Missing", "Missing", "Missing", "Full", "Missing (hardcoded)", "Full", "mobile/capacitor/scripts/verify-project.mjs"],
    ["F-60", "CI & Quality", "Full automated CI verification: HTML validate, SHA-pinned workflows, JS+Python tests", "Missing", "Partial", "Missing", "Full", "Full (JS only)", "Full (JS + Py + Tax)", "package.json, .github/workflows/lint.yml, tools/check-*.mjs"],
]

# ─────────────────────────────────────────────────────────────────────────────
# Sheet 2: Version Lineage & Best-of-the-Best Synthesis
# ─────────────────────────────────────────────────────────────────────────────
LINEAGE_HEADERS = [
    "Version / Source",
    "Primary Artifact",
    "Core Strengths Adopted",
    "Limitations Superseded",
    "Disposition in Unified V9.1.0.1",
]
LINEAGE_ROWS = [
    ["V6.0 / V6.2", "Version_6._Code SPA & Index Engine V6.2 Code", "Simple single-file browser deployment, initial taxonomy picker, baseline legal matter naming.", "9-part schema, localStorage API key (C-05), truncated titles, no hash chain, CDN Tailwind dependency.", "Preserved lossless additive migration (`migrateV62`); superseded by 12-part V9.1.0.1 schema."],
    ["V7.0", "V7.0 README, Copilot & Aug-2026 Deployment Guides", "Python automation vision (batch renamer, watcher, search index, scheduler, PowerShell scripts), multi-platform ops mindset.", "Heavy external pip dependencies, 10-part transitional schema, unverified hash chains.", "Rebuilt as zero-dependency stdlib `python_tools/` with exact V9.1.0.1 JS parity and 10,000-name tests."],
    ["V8 / V8F Live", "https://v8f.pplx.app/index.html & file_namer_Version_8.zip", "Executive Dashboard KPIs, Demo Matter onboarding, rich faceted search, Policy Tutor tooltips, 28 specialized litigation/discovery codes (DEPO, MOTN, EYES, AEO, OPPC, etc.).", "Non-canonical 8–9 part names, external CDN dependencies, no append-only hash chains, no mobile/macOS packaging.", "Best UI/UX workflows and all 28 non-conflicting legal codes integrated cleanly via opt-in V8 Legal Extension Pack."],
    ["V9.1.0.1 Master Spec", "MASTER Enterprise File Namer V9.1.0.1 Doc (Sections 00–13) + Perplexity V9.0.1 Package", "Authoritative 12-part / 14-dot-field nomenclature, strict secondary-only NA rule, Part2 no-hyphen dedup, TITLE>35 SRQ routing, 166 master codes, 6-state Retention + INV-RET-01 Legal Hold, Case Package ZIPs, .eml/cloud intake.", "Documentation-only specification and prototype snippets requiring unified cross-platform implementation.", "Adopted as authoritative specification across Web, macOS, iOS, Android, and Python CLI."],
    ["GitHub Repo Before (9b724fc)", "8ry8/Index-Engine-V6.2 (Sessions 1–8)", "Rock-solid 5-tab single-file SPA, IndexedDB transactions, AES-GCM backups, V2 hash chains, macOS SwiftUI shell, Capacitor Android/iOS skeletons, SHA-pinned CI.", "Missing Dashboard, Search, Cleanup/Retention, Case Packages, QR codes, multi-provider AI, taxonomy JSONs, Python CLI, Android export bridge, Apple PrivacyInfo manifests, store release kits; hardcoded Capacitor 8.7.1 check.", "Upgraded in-place to Unified V9.1.0.1 while keeping 100% of existing invariants and CI gates green."],
    ["Repo Now (Session 9 Unified)", "Unified V9.1.0.1 Cross-Platform Release", "9-tab single-file SPA + 166/28 taxonomy JSONs + Android FileProvider bridge & Play kit + iOS/macOS PrivacyInfo & App Store kits + macOS Workspace menus + 11-module Python CLI + 12-recipe Terminal Engine + XLSX comparison matrix.", "Binary signing/notarization and store console uploads require external Apple/Google developer credentials outside Linux CI.", "Production-ready unified codebase across Web/PWA, macOS, iOS, Android, and Python CLI."],
]

# ─────────────────────────────────────────────────────────────────────────────
# Sheet 3: Platform & Store Readiness Matrix
# ─────────────────────────────────────────────────────────────────────────────
PLATFORM_HEADERS = [
    "Platform / Target",
    "App ID / Package",
    "Version / Build",
    "Engine Parity",
    "Native Integration Implemented",
    "Privacy & Security Compliance",
    "Local Build / Verify Command",
    "External Store Submission Steps (Credentials Required)",
]
PLATFORM_ROWS = [
    ["Web / GitHub Pages (PWA)", "8ry8.github.io/Index-Engine-V6.2", "9.1.0.1 (sw shell-v2)", "Canonical (v9/index.html)", "9-tab SPA, offline service worker, WebCrypto AES-GCM/SHA-256, Pure-JS ZIP & ISO QR.", "Strict CSP, zero external CDN scripts, memory-only AI keys (30m TTL), zero raw file bytes stored.", "npm run build:spa && npm run lint && npm run check:build", "Push to main to trigger GitHub Pages deployment workflow."],
    ["macOS Universal Desktop", "org.efnai.indexengine (macOS 13.0+, arm64+x86_64)", "9.1.0.1 (90101)", "Byte-identical copy of v9/index.html", "SwiftUI + WKWebView loopback server, NSSavePanel, Workspace Cmd+1..9 menus, Cmd+Shift+E/V commands.", "App Sandbox, Hardened Runtime, PrivacyInfo.xcprivacy (CA92.1/C617.1), offline default entitlements + opt-in online-ai entitlements.", "npm run macos:check (Linux); npm run macos:build && bash mobile/macos/scripts/sign-app.sh (macOS)", "On macOS with Apple Developer ID: export SIGN_IDENTITY & NOTARY_PROFILE -> run sign-app.sh (or --enable-network-ai) for notarized DMG / Mac App Store upload."],
    ["iOS App Store", "org.efnai.indexengine (iOS 15.0+)", "9.1.0.1 (90101)", "Byte-identical copy of v9/index.html", "Capacitor iOS shell, native iOS Share Sheet export bridge (navigator.share), 1024px AppIcon & Splash.", "PrivacyInfo.xcprivacy wired in Resources (Data Not Collected, CA92.1/C617.1), ITSAppUsesNonExemptEncryption=false, zero camera/mic/location perms.", "npm --prefix mobile/capacitor run ios:sync && npm --prefix mobile/capacitor test (Linux); npm run ios:archive:unsigned (macOS)", "On macOS with Xcode 26+: copy ExportOptions.template.plist -> ExportOptions.plist with Team ID, archive & upload via Xcode Organizer / xcrun altool / App Store Connect."],
    ["Android Google Play Store", "org.efnai.indexengine (minSdk 24, targetSdk 36)", "9.1.0.1 (90101)", "Byte-identical copy of v9/index.html", "Capacitor Android shell, MainActivity NativeExportBridge (window.EFNAINativeExport) + FileProvider ACTION_SEND chooser.", "allowBackup=false, usesCleartextTraffic=false, data_extraction_rules.xml, ProGuard bridge keep-rules, zero broad storage perms, Data Safety declaration.", "npm --prefix mobile/capacitor run android:sync && npm --prefix mobile/capacitor test", "With Android SDK 36 + JDK 21 + upload keystore env vars (EFNAI_KEYSTORE_*): run bash mobile/capacitor/android/play-store/build-signed-aab.sh and upload app-release.aab to Play Console."],
    ["Python CLI Automation", "python_tools (stdlib-only, Python 3.11+)", "9.1.0.1", "Byte-exact parity (taxonomy JSON + rowHash)", "Batch renamer + rollback, inbox watcher, .eml MIME & cloud folder intake, SQLite FTS5 search, 7 anomalies, Case Package ZIP, cron/launchd/systemd/schtasks.", "Zero third-party packages, atomic temp+fsync ledger writes, env-var-only AI keys, zero raw file bytes in ledger.", "npm run test:python && python3 -m python_tools selftest", "No store submission; install or invoke directly via `python3 -m python_tools <command>` on macOS, Linux, or Windows."],
]


def _col_letter(idx: int) -> str:
    res = ""
    n = idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _status_style(val: str) -> int:
    """Returns style index for cell value: 1=header, 2=body, 3=green, 4=amber, 5=red, 6=neutral."""
    v = val.strip().lower()
    if v.startswith(("full", "canonical", "byte-identical", "byte-exact", "master")):
        return 3
    if v.startswith(("partial", "optional", "extension")):
        return 4
    if v.startswith("missing"):
        return 5
    if v.startswith("n/a"):
        return 6
    return 2


def _build_taxonomy_sheet() -> Tuple[List[str], List[List[str]]]:
    headers = ["Slot", "Dictionary", "Code", "Description", "Tier", "NA Allowed in Slot", "Fallback Code", "Parity (JSON / JS / Python)"]
    rows: List[List[str]] = []
    files = [
        ("TYPE", "types.json"),
        ("TYPE2", "types2.json"),
        ("VER", "versions.json"),
        ("PRIV", "privileges.json"),
        ("PRIV2", "privileges2.json"),
        ("ORIGIN", "origins.json"),
        ("ORIGIN2", "origins2.json"),
    ]
    for slot, fname in files:
        data = json.loads((TAX_DIR / fname).read_text(encoding="utf-8"))
        allow_na = "Yes (Secondary)" if data.get("allowNA") else "No (Primary)"
        fallback = str(data.get("fallback") or "")
        for code, desc in data["codes"].items():
            rows.append([slot, fname, code, desc, "Master V9.1.0.1", allow_na, fallback, "Full (100% Parity)"])

    ext = json.loads((TAX_DIR / "extensions_v8_legal.json").read_text(encoding="utf-8"))
    slot_map = {"types": "TYPE", "types2": "TYPE2", "privs": "PRIV", "origins": "ORIGIN"}
    for cat, mapping in ext["slots"].items():
        slot = slot_map.get(cat, cat.upper())
        allow_na = "Yes (Secondary)" if slot.endswith("2") else "No (Primary)"
        for code, desc in mapping.items():
            rows.append([slot, "extensions_v8_legal.json", code, desc, "Extension Pack (V8F Legal)", allow_na, "—", "Full (Opt-in Pack)"])
    return headers, rows


def _make_sheet_xml(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    col_widths: Sequence[float],
    status_cols: Sequence[int],
) -> str:
    ncols = len(headers)
    nrows = len(rows) + 1
    last_col = _col_letter(ncols)

    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(col_widths, start=1)
    )

    row_xml_parts: List[str] = []
    # Header row
    h_cells = "".join(
        f'<c r="{_col_letter(c)}1" t="inlineStr" s="1"><is><t>{escape(str(val))}</t></is></c>'
        for c, val in enumerate(headers, start=1)
    )
    row_xml_parts.append(f'<row r="1" ht="28" customHeight="1">{h_cells}</row>')

    status_set = set(status_cols)
    for r_idx, row in enumerate(rows, start=2):
        cells = []
        max_lines = 1
        for c_idx, val in enumerate(row, start=1):
            text = str(val)
            style = _status_style(text) if (c_idx - 1) in status_set else 2
            width = max(10, int(col_widths[c_idx - 1]))
            est_lines = max(1, (len(text) // width) + 1)
            max_lines = max(max_lines, est_lines)
            cells.append(
                f'<c r="{_col_letter(c_idx)}{r_idx}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{escape(text)}</t></is></c>'
            )
        row_ht = min(96, max(20, max_lines * 15))
        row_xml_parts.append(f'<row r="{r_idx}" ht="{row_ht}" customHeight="1">{"".join(cells)}</row>')

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{last_col}{nrows}"/>'
        '<sheetViews><sheetView tabSelected="1" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="20"/>'
        f'<cols>{cols_xml}</cols>'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        f'<autoFilter ref="A1:{last_col}{nrows}"/>'
        '</worksheet>'
    )


def _styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="3">'
        '<font><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="7">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0F172A"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFDCFCE7"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/></patternFill></fill>'
        '</fills>'
        '<borders count="2">'
        '<border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border>'
        '<left style="thin"><color rgb="FFCBD5E1"/></left>'
        '<right style="thin"><color rgb="FFCBD5E1"/></right>'
        '<top style="thin"><color rgb="FFCBD5E1"/></top>'
        '<bottom style="thin"><color rgb="FFCBD5E1"/></bottom>'
        '<diagonal/>'
        '</border>'
        '</borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="7">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="6" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
        '</cellXfs>'
        '</styleSheet>'
    )


def generate() -> Dict[str, int]:
    tax_headers, tax_rows = _build_taxonomy_sheet()
    sheets = [
        ("1_Feature_Matrix", FEATURE_HEADERS, FEATURE_ROWS, [8, 16, 46, 18, 18, 20, 22, 22, 24, 48], [3, 4, 5, 6, 7, 8]),
        ("2_Version_Lineage", LINEAGE_HEADERS, LINEAGE_ROWS, [24, 34, 46, 42, 42], []),
        ("3_Platform_Store_Readiness", PLATFORM_HEADERS, PLATFORM_ROWS, [24, 30, 18, 26, 44, 44, 40, 48], [3]),
        ("4_Taxonomy_Dictionary_Audit", tax_headers, tax_rows, [12, 26, 12, 34, 24, 18, 14, 22], [4, 7]),
    ]

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    fixed_dt = (1980, 1, 1, 0, 0, 0)

    def _put(zf: zipfile.ZipFile, name: str, content: str) -> None:
        zi = zipfile.ZipInfo(name, date_time=fixed_dt)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(zi, content.encode("utf-8"))

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        + "".join(
            f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _, _, _, _) in enumerate(sheets, start=1)
        )
        + "</sheets></workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        + "</Relationships>"
    )

    with zipfile.ZipFile(OUT_XLSX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _put(zf, "[Content_Types].xml", content_types)
        _put(zf, "_rels/.rels", root_rels)
        _put(zf, "xl/workbook.xml", wb_xml)
        _put(zf, "xl/_rels/workbook.xml.rels", wb_rels)
        _put(zf, "xl/styles.xml", _styles_xml())
        for idx, (_, headers, rows, widths, status_cols) in enumerate(sheets, start=1):
            _put(zf, f"xl/worksheets/sheet{idx}.xml", _make_sheet_xml(headers, rows, widths, status_cols))

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(FEATURE_HEADERS)
        writer.writerows(FEATURE_ROWS)

    return {
        "featureRows": len(FEATURE_ROWS),
        "lineageRows": len(LINEAGE_ROWS),
        "platformRows": len(PLATFORM_ROWS),
        "taxonomyRows": len(tax_rows),
    }


if __name__ == "__main__":
    counts = generate()
    print(f"Generated {OUT_XLSX.relative_to(REPO_ROOT)} and {OUT_CSV.relative_to(REPO_ROOT)}: {json.dumps(counts)}")
