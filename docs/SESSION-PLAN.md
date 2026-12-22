# Session Plan — Index Engine v9.1.0.1 Delivery

**Why sessions:** the original single-shot request exceeded the execution budget. The work is therefore decomposed into **7 segregated sessions**, each with a **self-contained, independently runnable deliverable** and an **explicit acceptance gate**. No session depends on an un-finished sibling to be verifiable.

**Checkout-history reconciliation (2026-10-02).** The initial sandbox snapshot exposed only baseline `a8814bb`. Fetching the fixed Arena branch restored its existing Session 1–3 history through `070c422`; work continues on that same branch and does not rewrite those commits.

**Invariants for every session**

* **`INV-S1`** — Every session ships at least one **immediately runnable artifact** (open the file, it works). No placeholders, no `TODO`, no un-instantiated methods.
* **`INV-S2`** — The SPA-family artifact is a **single self-contained HTML file** (Tailwind + JS inline, no build step).
* **`INV-S3`** — The user-supplied V9.1.0.1 text is normative wherever editions conflict. Only accessible pasted text may be claimed as reviewed; the body of section 13 and the PDF binary were not accessed.
* **`INV-S4`** — Every session ends with a **commit** to `arena/01a0fc76-index-engine-v6-2` and a Markdown report in `docs/`. If a checkout is missing a previously reported commit, disclose the discrepancy and do not pretend it exists.

---

## Session Overview

| # | Session | Primary deliverable | Runtime artifact | Status |
|---|---|---|---|---|
| **1** | **Audit + Terminal Command Engine** | `docs/SPEC-AUDIT.md`, `docs/SESSION-PLAN.md`, report | `tools/terminal-engine.html` | ✅ **delivered; history recovery noted below** |
| **2** | **v9.1.0.1 Core Engine** | Superseding SPA aligned to accessible master text, report | `v9/index.html` | ✅ **delivered; history recovery noted below** |
| **3** | **SPA Deployment Guide** | Step-by-step SPA build → ship, report | `docs/GUIDE-SPA.md`, Pages workflow, PWA shell | ✅ **delivered; history recovery noted below** |
| **4** | **Cryptography + Ledger Hardening** | AES-GCM backup, hash-chained ledger, IndexedDB, report | `v9/index.html` (extended) | ✅ **complete** |
| **5** | **Android Application** | Capacitor wrapper (Kotlin/Compose alternative documented) | `docs/GUIDE-ANDROID.md`, `mobile/capacitor/android/` | ✅ committed (`cdc53a6`); debug APK gate passed in hosted Session 7 CI |
| **6** | **iOS Application** | Capacitor SPM wrapper (SwiftUI alternative documented) | `docs/GUIDE-IOS.md`, `mobile/capacitor/ios/` | ✅ committed (`1822dc6`); Simulator and unsigned archive gates passed in hosted CI |
| **7** | **CI/CD, Pages & Release** | SHA-pinned CI/Pages/mobile builds, checksum + provenance release, governance | `.github/workflows/lint.yml`, `pages.yml`, `release.yml` | ✅ hosted CI passed; post-merge Pages and tagged release gates pending |
| **8** | **macOS Application** | Native SwiftUI + WKWebView shell (Capacitor has no macOS platform) | `mobile/macos/`, `docs/GUIDE-MACOS.md` | ✅ universal Release built in hosted CI; device acceptance, notarization, MAS pending |
| **9** | **Unified V9.1.0.1 Release** | 9-tab SPA, `taxonomy/*.json`, `python_tools/`, store kits & bridges, comparison matrix, 12-protocol TCE | `v9/index.html`, `python_tools/`, `mobile/`, `docs/EFNAI-Feature-Comparison-Matrix.xlsx` | ✅ complete on Linux (all CI/test/audit/sync gates green); signed store uploads await external Mac/Android credentials |

---

## Session 1 — Audit + Terminal Command Engine ✅

**Goal.** Establish ground truth, surface every conflict, and ship the terminal-direction tool.

**Deliverables**

| File | Type | Contents |
|---|---|---|
| `docs/SPEC-AUDIT.md` | Markdown | Accessible-source scope, corrected 12-part contract, historical V6.2 conflicts, unresolved-property register, and Session 4 traceability |
| `docs/SESSION-PLAN.md` | Markdown | This file |
| `tools/terminal-engine.html` | **Self-contained SPA** | Copy-paste terminal command engine |

**Terminal Command Engine — capability matrix**

| Capability | Detail |
|---|---|
| **Recipe catalogue** | SPA→GitHub Pages, local dev, Android (Capacitor), Android (Kotlin/Compose), iOS (Capacitor), iOS (SwiftUI/IPA), ledger maintenance, security hardening |
| **Dual-shell output** | Every step renders **`bash/zsh`** *and* **`PowerShell`** variants |
| **Variable interpolation** | `{{PROJECT}}`, `{{GH_USER}}`, `{{BUNDLE_ID}}`, … substituted live into every command |
| **Per-step metadata** | Purpose, exact command, expected output, verification, failure recovery |
| **Copy ergonomics** | Per-command copy, whole-step copy, "copy all remaining" |
| **Progress state** | Checkbox per step, persisted per recipe in `localStorage` |
| **Self-contained delivery** | Inline JavaScript and generated Tailwind CSS; no external runtime assets or build step to open the HTML |

**Acceptance gate**

1. `tools/terminal-engine.html` opens in a browser and renders the recipe list. ✔
2. Changing a variable updates every dependent command **without reload**. ✔
3. Every rendered command is syntactically valid for its declared shell. ✔
4. Progress survives a page reload. ✔

---

## Session 2 — v9.1.0.1 Core Engine ✅ COMPLETE

**Goal.** Replace V6.2 behavior with a V9.1.0.1 engine aligned to the accessible master text and the operator-confirmed `Part2`/title-overflow rules.

**Delivered**

| # | Item | Invariant |
|---|---|---|
| 1 | Single serializer `buildName` / `parseName`; no inline concatenation anywhere | `INV-NOM-06` |
| 2 | Syntax-driven validator over the 12-slot contract | `INV-NOM-05`, `INV-NOM-07` |
| 3 | Sanitizer: Unicode fold, illegal chars, reserved names, trailing dots | U-04, U-08, U-09, U-10 |
| 4 | Tuple-exact dedup + re-tested `Part2` ordinal; review when title would overflow | `INV-DUP-01/02` |
| 5 | Smart Review Queue with 9 triggers and attributed adjudication | `INV-SRQ-01/02/03` |
| 6 | Hash-chained append-only ledger, pure-JS SHA-256 | U-18 |
| 7 | `max+1` ID allocation asserted unique at write time | `INV-ID-01` |
| 8 | V6.2 → v9.1.0.1 migration, additive and idempotent | `INV-MIG-01` |
| 9 | Local extraction remains available without an API key; optional AI resolves an expiring memory-only key at call time | `INV-AI-01/02`, `INV-SEC-02` |
| 10 | CSV (UTF-8 BOM), forward and **inverse** rename scripts | U-25 |

**Acceptance gate — all met:** 10 000-name round-trip property test passes with zero divergence; no emitted name exceeds 180 characters; no output contains an OS-illegal character; **99/99 headless assertions green**.

**Defect yield.** The round-trip property test caught the **parts-vs-fields** defect (12 semantic parts / 14 delimited fields) on its first run — precisely the class of error `INV-NOM-10` prevents. Additional defects surfaced and were fixed during implementation. See `docs/SESSION-2-REPORT.md` and the tests; no absent historical commit is assumed.

---

## Session 3 — SPA Deployment Guide ✅ COMPLETE

**Goal.** Deliver `docs/GUIDE-SPA.md`, a beginner-facing route from checkout to a live HTTPS Pages deployment.

**Delivered.** Canonical one-file vanilla SPA guidance; framework matrix; inline Tailwind v4 maintenance pipeline; IndexedDB/security guidance; optional PWA sidecars; `v9/` Pages workflow; HTTPS/custom-domain steps; CSP and Lighthouse budgets. Added a Node-only static server and removed the broken Nuxt workflow.

**Acceptance gate.** `npm run build:spa`, `npm test`, and syntax checks pass. The HTML has no runtime Tailwind CDN/script dependency. See `docs/SESSION-3-REPORT.md`.

---

## Session 4 — Cryptography + Ledger Hardening ✅ COMPLETE

**Goal.** Close the Session 4 security/storage gaps and reconcile the engine and audit with the accessible user-supplied V9.1.0.1 master text. Do not claim review of the inaccessible section 13 body or PDF binary.

**Delivered.** AES-256-GCM backup/restore using PBKDF2-SHA256 at 600,000 iterations with fresh salt/IV and authenticated metadata; memory-only 30-minute API key; IndexedDB primary storage with additive localStorage migration and journaled fallback; cross-tab serialization; complete-record ledger/audit chains; file SHA-256/metadata-only Integrity Vault; collision-safe max+1 IDs; escaped queue integrity/migration metadata; safely quoted forward/undo rename scripts; CSS inlined in the standalone SPA; corrected spec audit and plan.

**Acceptance gate — passed.** Tampered ledger/audit rows are detected without auto-repair; altered backups and wrong passphrases are rejected; local counters and restores never reduce the ID high-water mark; concurrent IndexedDB append transactions preserve unique IDs and a valid chain; migration is additive and preserves existing IDs. Combined tests: 21/21 Terminal + 24/24 V9; inline-script syntax check plus `npm run build:spa` and `npm run build:terminal` passed. See `docs/SESSION-4-REPORT.md` for exact scope and limits.

---

## Session 5 — Android Application ✅ ANDROID DEBUG APK BUILT IN HOSTED CI

**Goal.** Ship a native Android shell around the canonical V9 SPA, an exact beginner guide, and a clean-clone build path.

**Tracks.** Track A (Capacitor) is implemented in `mobile/capacitor/`. Track B (native Kotlin + Compose) is documented as an alternative architecture rather than a second divergent policy engine; it describes Room transactions, WorkManager, SAF URIs, and native exports.

**Delivered.** Locked Capacitor 8.4.3 dependencies, generated Android project/Gradle wrapper, V9 asset sync, debug/release scripts, API 24/36 config, least-permission manifest, disabled backup rules, branded adaptive icon, project verifier, and `docs/GUIDE-ANDROID.md`. The 8.4.3 pin has zero npm audit advisories; 8.5.2 produced moderate CLI dependency advisories at implementation time.

**Acceptance gate — passed in hosted CI.** Local project/config/security checks pass; this Linux workspace lacks JDK 21 and Android SDK, so no APK was built locally. Session 7 run [`37056486919`](https://github.com/8ry8/Index-Engine-V6.2/actions/runs/37056486919) built and uploaded `index-engine-android-debug-c4c0b3bebcd88c8c9ca3ee72959a942efeee65b0`. It is an unsigned debug verification artifact, not a Play Store release. See `docs/SESSION-5-REPORT.md` and `docs/SESSION-7-REPORT.md`.

---

## Session 6 — iOS Application ✅ SIMULATOR + UNSIGNED ARCHIVE BUILT IN HOSTED CI

**Goal.** Ship a native iOS shell around the canonical V9 SPA, with a beginner guide and an explicit archive acceptance path.

**Tracks.** Track A (Capacitor 8.4.3 + Swift Package Manager) is implemented in `mobile/capacitor/ios/`. Track B (native SwiftUI) is documented as an alternative architecture, including the iOS 15 Core Data vs. iOS 17 SwiftData distinction, security-scoped file URLs, key storage, and parity tests.

**Delivered.** iOS Xcode project with bundle ID `org.efnai.indexengine`, deployment target 15.0, version `9.1.0.1` / build `90101`, branded icon/launch art, sync/build/archive scripts, iOS static verification, and `docs/GUIDE-IOS.md`. The project pins native Capacitor 8.4.3 via SPM and has no CocoaPods requirement.

**Acceptance gate — passed in hosted CI.** Session 7 run [`37056486919`](https://github.com/8ry8/Index-Engine-V6.2/actions/runs/37056486919) passed both `npm run ios:simulator` and `npm run ios:archive:unsigned`, then uploaded `index-engine-ios-unsigned-archive-c4c0b3bebcd88c8c9ca3ee72959a942efeee65b0`. Linux local sync/config/audit checks also passed. The unsigned archive verifies compilation only; it is not a signed IPA. See `docs/SESSION-6-REPORT.md` and `docs/SESSION-7-REPORT.md`.

---

## Session 7 — CI/CD, Pages & Release ✅ HOSTED CI PASSED · PAGES/RELEASE GATES PENDING

**Goal.** Harden static deployment/CI, run the Android/iOS native acceptance jobs, and provide a verifiable, versioned release process.

**Delivered.** SHA-pinned `lint.yml`, `pages.yml`, and tag-triggered `release.yml`; HTML validation plus 21/21 Terminal and 24/24 V9 headless tests; root/mobile dependency audits; Android API 36 debug APK build/upload; Xcode 26+ Simulator build and unsigned archive/upload; cross-platform version checks; Gradle distribution and wrapper-JAR checksum validation; versioned SPA ZIP, SHA-256 file, and GitHub SLSA build provenance; `CODEOWNERS`, `SECURITY.md`, `CONTRIBUTING.md`, Dependabot, PR template, and release guide. Removed the inert `blank.yml`. The shipped SPA no longer needs CDN SRI because Tailwind is inlined.

**Acceptance gates.** Local lint, reproducible artifact builds, dependency audits, mobile sync/static checks, action-pin checks, workflow parsing/formatting, and release-package/checksum smoke all pass. Hosted `CI and Lint` run [`37056486919`](https://github.com/8ry8/Index-Engine-V6.2/actions/runs/37056486919) passed the Android APK and iOS Simulator/unsigned archive jobs and uploaded their artifacts. The Pages workflow deploys only `v9/` from `main`; its production URL gate can be marked passed only after merge and a green deployment at `https://<user>.github.io/Index-Engine-V6.2/`. No tagged release or hosted provenance attestation is claimed. See `docs/SESSION-7-REPORT.md` and `docs/GUIDE-RELEASE.md`.

---

---

## Session 8 — macOS Application ✅ UNIVERSAL RELEASE BUILT IN HOSTED CI

**Goal.** Ship a native macOS application around the canonical V9 SPA, with a
beginner guide, all three distribution paths, and an explicit build gate.

**Constraint that shaped the design.** Capacitor 8.4.3 ships iOS and Android
platforms only; there is no `@capacitor/macos` in the npm registry. Electron and
Tauri were rejected against the repository's minimal-dependency and
security-first rules, so the macOS shell is a native Xcode project with **zero
package dependencies**.

**Delivered.** `mobile/macos/IndexEngine.xcodeproj` (bundle ID
`org.efnai.indexengine`, macOS 13.0+, universal `arm64 x86_64`, version
`9.1.0.1` / build `90101`, hardened runtime, App Sandbox); a SwiftUI +
`WKWebView` shell; a loopback-only HTTP asset server that gives the bundled SPA
a real, trustworthy web origin so IndexedDB persists; native save/open panels
and alert/confirm/prompt bridges; a committed macOS AppIcon set rendered from
`v9/icon.svg`; sync, verify, package, and sign scripts; and
`docs/GUIDE-MACOS.md` covering ad-hoc, Developer ID + notarization, and Mac App
Store distribution.

**Acceptance gate.** `npm run macos:check` passes on Linux. The `macos-app` CI
job on `macos-26` builds the universal Release bundle, creates an unsigned
archive, verifies architectures and Info.plist identity, confirms the in-bundle
SPA is byte-identical to `v9/index.html`, and uploads a ZIP.

**Not delivered in this session:** launching on physical hardware, the section 9
device acceptance checklist, signed/notarized distribution, and Mac App Store
submission. See `docs/SESSION-8-REPORT.md`.

---

## Progress Ledger

| Session | Started | Completed | Artifact(s) | Gate |
|---|---|---|---|---|
| 1 | 2026-10-02 | 2026-10-02 | `docs/SPEC-AUDIT.md`, `docs/SESSION-1-REPORT.md`, `docs/SESSION-PLAN.md`, `tools/terminal-engine.html` | ✅ 21/21 terminal tests |
| 2 | 2026-10-02 | 2026-10-02 | `v9/index.html`, `tools/tests/v9-engine.test.js`, `docs/SESSION-2-REPORT.md` | ✅ current V9 suite included in 24/24 |
| 3 | 2026-10-02 | 2026-10-02 | `docs/GUIDE-SPA.md`, inline CSS/PWA sidecars, Pages workflow, `docs/SESSION-3-REPORT.md` | ✅ historical run recorded; current suite re-run in Session 4 |
| 4 | 2026-10-02 | 2026-10-02 | `v9/index.html`, corrected audit/plan, `docs/SESSION-4-REPORT.md` | ✅ 21/21 Terminal + 24/24 V9; both builds and syntax checks passed |
| 5 | 2026-10-02 | 2026-10-02 | `mobile/capacitor/`, `docs/GUIDE-ANDROID.md`, `docs/SESSION-5-REPORT.md` | ✅ local config/audit plus hosted APK build pass (run `37056486919`); commit `cdc53a6` |
| 6 | 2026-10-02 | 2026-10-02 | `mobile/capacitor/ios/`, `docs/GUIDE-IOS.md`, `docs/SESSION-6-REPORT.md` | ✅ local config/sync/audit and hosted Simulator/archive pass (run `37056486919`); commit `1822dc6` |
| 7 | 2026-10-02 | 2026-10-02 | SHA-pinned workflows, repository governance, version/checksum/provenance release process, `docs/SESSION-7-REPORT.md` | ✅ local validation + hosted CI passed; main Pages deployment and tagged release pending |
| 8 | 2026-10-06 | 2026-10-06 | `mobile/macos/`, `docs/GUIDE-MACOS.md`, `docs/SESSION-8-REPORT.md` | ✅ `npm run macos:check` on Linux; universal Release build, archive, and packaging in hosted CI |
| 9 | 2026-12-20 | 2026-12-20 | Unified 9-tab `v9/index.html`, `taxonomy/*.json`, `python_tools/`, Android/iOS/macOS store kits & bridges, 12-protocol `terminal-engine.html`, `docs/EFNAI-Feature-Comparison-Matrix.{xlsx,csv}`, `docs/SESSION-9-REPORT.md` | ✅ 41/41 V9 + 23/23 Terminal + 9 Python unittest suites + 10/10 CLI selftest + taxonomy/macos/capacitor/build/audit gates passed on Linux; signed store builds await macOS/Android SDK credentials |

