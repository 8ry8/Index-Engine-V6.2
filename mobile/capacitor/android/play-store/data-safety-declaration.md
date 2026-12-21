# Google Play Console — Data Safety Declaration

**Application:** EFNAI Index Engine (`org.efnai.indexengine`)  
**Version:** `9.1.0.1` (`versionCode: 90101`)  
**Target SDK:** API 36 (`minSdk: 24`)

## 1. Executive Summary for Play Console Questionnaire

| Play Console Question | Answer | Rationale |
|---|---|---|
| Does your app collect or share any of the required user data types? | **No** | The app has no developer backend, analytics SDK, ad SDK, crash telemetry, or account system. All archive data lives strictly on-device in the WebView's IndexedDB. |
| Is all of the user data collected by your app encrypted in transit? | **N/A (No developer data collection)** — optional BYOK AI calls use HTTPS/TLS only | `android:usesCleartextTraffic="false"` and `allowMixedContent: false` are enforced in `AndroidManifest.xml` and `capacitor.config.json`. |
| Do you provide a way for users to request that their data is deleted? | **Yes (local self-service)** | Operators can clear all local records directly inside Settings, uninstall the app, or clear app storage in Android Settings. Android cloud/device auto-backup is disabled (`android:allowBackup="false"`, `data_extraction_rules.xml` excludes root domain). |
| Does your app store source file contents? | **No** | Files chosen during ingestion are hashed locally (SHA-256) in memory and the `File` reference is dropped immediately. Only metadata and cryptographic digests are persisted. |

## 2. Optional User-Initiated AI Classification (BYOK Disclosure)

EFNAI Index Engine operates **100% offline** by default. If a user explicitly configures a Bring-Your-Own-Key (BYOK) provider (Google Gemini, Anthropic Claude, OpenRouter, or OpenAI) and taps **AI Refine**, the app transmits only the filename, optional operator-entered context, and a bounded text snippet (max 1,200 characters) directly from the user's device over HTTPS to the chosen third-party API endpoint under the user's own API credentials:

- **Developer never receives or proxies the API key or request payload.**
- **API keys are memory-only** with a 30-minute auto-expiry and are never written to `localStorage`, IndexedDB, encrypted backups, or logs.
- **No-cloud alternative:** Users can keep AI disabled (deterministic local heuristic engine) or point to a local Ollama instance.

## 3. Permissions & Storage Surface

- `android.permission.INTERNET`: Required only if the user opts into BYOK AI classification.
- **Zero broad storage permissions:** `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`, and `MANAGE_EXTERNAL_STORAGE` are intentionally omitted.
- **Exports:** Handled via `androidx.core.content.FileProvider` (`org.efnai.indexengine.fileprovider`) writing temporary export files only to private `cache/shared/` (pruned after 1 hour) and sharing via `Intent.ACTION_SEND` with `FLAG_GRANT_READ_URI_PERMISSION`.
- **Backups:** User-exported backups are encrypted client-side with AES-256-GCM and PBKDF2-SHA256 (310,000 iterations) before leaving the app.
