# Apple App Store — Privacy Nutrition Label & Review Notes

**Application:** EFNAI Index Engine (`org.efnai.indexengine`)  
**Version:** `9.1.0.1` (`CURRENT_PROJECT_VERSION: 90101`)  
**Deployment Target:** iOS 16.0+

## 1. App Privacy Questionnaire Summary

- **Data Collection:** **No, we do not collect data from this app.**
- **App Privacy Label Displayed on Storefront:** **Data Not Collected**
- **Tracking (`NSPrivacyTracking`):** `false` (no App Tracking Transparency prompt required; no IDFA, ad SDKs, or third-party analytics).

## 2. Privacy Manifest (`PrivacyInfo.xcprivacy`) — Required Reason APIs

Bundled in `mobile/capacitor/ios/App/App/PrivacyInfo.xcprivacy` and compiled into the app target's `Resources` build phase:

| Required Reason API Category | Declared Reason Code | Justification |
|---|---|---|
| `NSPrivacyAccessedAPICategoryUserDefaults` | `CA92.1` | Accessed by Capacitor/WebKit strictly to persist app-local preferences (theme, Capacitor runtime settings) within the app's own container. |
| `NSPrivacyAccessedAPICategoryFileTimestamp` | `C617.1` | Accessed when reading file metadata inside the app container or user-selected files via the iOS Document Picker. |

## 3. App Review Notes (Copy into App Store Connect → App Review Information)

> **Demo Access / Sign-In:** No account or login is required. Tap **"Load Demo Matter"** on the Dashboard tab to populate 5 sample legal records (including 1 `UNDER_HOLD` Legal Hold record and 1 Smart Review Queue item) so reviewers can exercise every tab immediately without uploading personal files.
>
> **Offline-First & Optional BYOK AI:** The app operates 100% offline using local deterministic rules and client-side WebCrypto SHA-256/AES-GCM. Optional AI classification requires the user to manually paste their own API key (held only in volatile RAM for up to 30 minutes, never persisted) or connect to their own Ollama server; the developer operates no backend servers and collects no user data.
>
> **Exports:** Tap any export action (CSV Ledger, JSONL, Case Package ZIP, QR Code, or Encrypted Backup) to invoke the native iOS Share Sheet via `navigator.share`.
