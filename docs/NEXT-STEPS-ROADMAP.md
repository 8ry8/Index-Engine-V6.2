# EFNAI Index Engine V9.1.0.1 — Next Steps & Store Release Roadmap

**Updated:** 2026-12-20  
**Target platforms:** Web / GitHub Pages (PWA), macOS Universal Desktop (`.app`/`.dmg` + Mac App Store), iOS App Store (`.ipa`), Android Google Play Store (`.aab`), and Python CLI (`python_tools/`).

---

## 1. Completed in Session 9 (Unified V9.1.0.1 Implementation)

All engineering gaps identified across V6.2, V7.0, V8F (`v8f.pplx.app`), and V9.1.0.1 Master Sections 00–13 have been implemented and verified in this repository:

- **Canonical 9-Tab SPA (`v9/index.html`):** Dashboard + Demo Matter, Policy Tutor, Batch/Cloud/`.eml` Intake, 5-provider AI (Gemini, Claude, OpenRouter, OpenAI, zero-cloud Ollama), Faceted Search, 7-Category Cleanup & 6-State Retention (`INV-RET-01` `HOLD_LOCK`), Pure-JS PKZIP Case Package Builder, ISO QR Chain-of-Custody (V1–V14, independently decoded by `jsqr`), V8 Legal Pack (+28 codes), JSONL import/export, PowerShell `rename.ps1`, Dark/Light/System themes, mobile safe-areas & 44px touch targets.
- **Machine-Readable Taxonomy (`taxonomy/*.json`):** 166 master codes + 28 V8 legal codes verified byte-for-byte against `v9/index.html` and `python_tools/`.
- **Native Desktop & Mobile Layers:**
  - **Android:** `MainActivity.NativeExportBridge` (`window.EFNAINativeExport`) + `FileProvider` share sheet, ProGuard keep-rules, env-var release signing in `build.gradle`, and `mobile/capacitor/android/play-store/` release kit.
  - **iOS:** `PrivacyInfo.xcprivacy` (`CA92.1`, `C617.1`) wired into `project.pbxproj`, native `navigator.share` bridge, and `mobile/capacitor/ios/app-store/` release kit.
  - **macOS:** `PrivacyInfo.xcprivacy` wired into `project.pbxproj`, `Workspace` `Cmd+1..9` & File export/verify menus, opt-in `IndexEngine.online-ai.entitlements`, and `--enable-network-ai` flag in `sign-app.sh`.
  - **CI Fix:** Dynamic Capacitor version alignment in `mobile/capacitor/scripts/verify-project.mjs` (resolving Dependabot PR #24 / Issue #17).
- **Python CLI (`python_tools/`):** 11 stdlib-only modules with 10,000-name tests and byte-exact JS↔Python `rowHash` parity.
- **Comparison Matrix & Terminal Engine:** 4-sheet `docs/EFNAI-Feature-Comparison-Matrix.xlsx` (+ `.csv`) and 12-protocol `tools/terminal-engine.html`.

---

## 2. Immediate Next Steps Requiring External Signing Credentials / Build Hosts

These steps cannot run inside a headless Linux container because they require macOS/Xcode, Android SDK 36/JDK 21, and your Apple Developer / Google Play Console credentials:

### A. Android — Google Play Store Release (`.aab`)
1. Generate or locate your Play Upload Keystore (keep outside git):
   ```sh
   keytool -genkey -v -keystore ~/keys/efnai-upload.keystore -alias indexengine \
     -keyalg RSA -keysize 2048 -validity 10000
   ```
2. Export signing credentials and build the signed App Bundle (requires JDK 21 + Android SDK 36):
   ```sh
   export EFNAI_KEYSTORE_PATH="$HOME/keys/efnai-upload.keystore"
   export EFNAI_KEY_ALIAS="indexengine"
   export EFNAI_KEYSTORE_PASSWORD="<keystore-password>"
   export EFNAI_KEY_PASSWORD="<key-password>"
   bash mobile/capacitor/android/play-store/build-signed-aab.sh
   ```
3. Upload `mobile/capacitor/android/app/build/outputs/bundle/release/app-release.aab` to Google Play Console (Internal Testing → Closed Testing → Production).
4. Copy store metadata and privacy answers directly from:
   - [`mobile/capacitor/android/play-store/store-listing.json`](../mobile/capacitor/android/play-store/store-listing.json)
   - [`mobile/capacitor/android/play-store/data-safety-declaration.md`](../mobile/capacitor/android/play-store/data-safety-declaration.md)

### B. iOS — Apple App Store Connect Release (`.ipa`)
1. On macOS with **Xcode 26+**, sync and verify:
   ```sh
   npm --prefix mobile/capacitor ci
   npm --prefix mobile/capacitor run ios:sync
   npm --prefix mobile/capacitor test
   ```
2. Create your untracked `ExportOptions.plist` from the template (replacing `REPLACE_WITH_APPLE_TEAM_ID`):
   ```sh
   sed 's/REPLACE_WITH_APPLE_TEAM_ID/YOURTEAMID/' \
     mobile/capacitor/ios/app-store/ExportOptions.template.plist \
     > mobile/capacitor/ios/app-store/ExportOptions.plist
   ```
3. Archive and export the signed `.ipa`:
   ```sh
   xcodebuild -project mobile/capacitor/ios/App/App.xcodeproj -scheme App \
     -configuration Release -destination 'generic/platform=iOS' \
     -archivePath mobile/capacitor/ios/App/build/Index-Engine.xcarchive archive
   xcodebuild -exportArchive \
     -archivePath mobile/capacitor/ios/App/build/Index-Engine.xcarchive \
     -exportOptionsPlist mobile/capacitor/ios/app-store/ExportOptions.plist \
     -exportPath mobile/capacitor/ios/App/build/export
   ```
4. Upload to App Store Connect (TestFlight → App Review) using metadata and review notes in:
   - [`mobile/capacitor/ios/app-store/app-store-metadata.json`](../mobile/capacitor/ios/app-store/app-store-metadata.json)
   - [`mobile/capacitor/ios/app-store/privacy-nutrition-label.md`](../mobile/capacitor/ios/app-store/privacy-nutrition-label.md)

### C. macOS — Notarized Universal DMG & Mac App Store
1. On macOS with **Xcode 26+** and a Developer ID Application certificate installed:
   ```sh
   export SIGN_IDENTITY="Developer ID Application: Your Name (YOURTEAMID)"
   export NOTARY_PROFILE="index-engine"
   # Offline-only default (strictest sandbox, zero outbound network):
   bash mobile/macos/scripts/sign-app.sh
   # OR opt-in BYOK AI build (adds com.apple.security.network.client):
   bash mobile/macos/scripts/sign-app.sh --enable-network-ai
   ```
2. Verify Gatekeeper acceptance (`spctl --assess --type execute --verbose=4`) and smoke-test `Cmd+1..9` tabs, `Cmd+Shift+E` CSV export, and `Cmd+Shift+V` chain verify on Apple Silicon and Intel Macs.
3. For Mac App Store submission, open `mobile/macos/IndexEngine.xcodeproj` in Xcode, choose your App Store provisioning profile, archive, and upload via Organizer.

### D. Web / GitHub Pages & Tagged Release
1. Review `git status` and commit/push changes to `main` (or open a PR to exercise the hosted `CI and Lint` matrix on `ubuntu-24.04` and `macos-26`).
2. Confirm GitHub Pages publishes the updated 9-tab `v9/` SPA at `https://8ry8.github.io/Index-Engine-V6.2/`.
3. Tag `v9.1.0.1` once hardware smoke tests on Mac, iPhone, and Android pass to trigger `.github/workflows/release.yml` (checksums + SLSA provenance).

---

## 3. Future Phase Enhancements (Post-Store Launch)

1. **Direct Cloud OAuth Connectors (Optional Add-On):** Current cloud intake processes locally synced Drive/Dropbox/OneDrive/GitHub folders and `.eml` exports with zero stored cloud tokens. If direct API polling is needed later, implement an opt-in OAuth daemon in `python_tools/` separate from the offline SPA.
2. **Hardware Smoke Automation:** Add Playwright mobile/desktop E2E checks and XCUITest/Espresso UI smoke tests on hosted CI runners.
3. **Multi-User / Organizational WORM Backend (Enterprise Tier):** If deploying across a multi-attorney firm requiring RBAC, centralized audit retention, and S3 Object Lock / WORM storage, wrap `python_tools/policy.py` and `python_tools/ledger.py` behind an authenticated API gateway with SSO.
