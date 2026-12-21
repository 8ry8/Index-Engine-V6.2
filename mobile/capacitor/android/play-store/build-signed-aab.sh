#!/usr/bin/env bash
#
# Builds a Google Play Store release Android App Bundle (.aab) for
# EFNAI Index Engine V9.1.0.1 (org.efnai.indexengine, versionCode 90101).
#
# Signing credentials are supplied strictly via environment variables so no
# keystore or password is ever committed to git:
#   EFNAI_KEYSTORE_PATH      Absolute path to your upload keystore (.jks / .keystore)
#   EFNAI_KEYSTORE_PASSWORD  Keystore password
#   EFNAI_KEY_ALIAS          Upload key alias
#   EFNAI_KEY_PASSWORD       Upload key password
#
# Usage:
#   bash mobile/capacitor/android/play-store/build-signed-aab.sh
#   bash mobile/capacitor/android/play-store/build-signed-aab.sh --unsigned-check
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ANDROID_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
CAP_DIR="$(cd "$ANDROID_DIR/.." && pwd)"
REPO_ROOT="$(cd "$CAP_DIR/../.." && pwd)"
AAB_PATH="$ANDROID_DIR/app/build/outputs/bundle/release/app-release.aab"

UNSIGNED_CHECK=0
for arg in "$@"; do
  case "$arg" in
    --unsigned-check)
      UNSIGNED_CHECK=1
      ;;
    -h|--help)
      sed -n '2,17p' "$0"
      exit 0
      ;;
    *)
      echo "error: unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

if [[ "$UNSIGNED_CHECK" -eq 0 ]]; then
  missing=()
  [[ -n "${EFNAI_KEYSTORE_PATH:-}" ]]     || missing+=("EFNAI_KEYSTORE_PATH")
  [[ -n "${EFNAI_KEYSTORE_PASSWORD:-}" ]] || missing+=("EFNAI_KEYSTORE_PASSWORD")
  [[ -n "${EFNAI_KEY_ALIAS:-}" ]]         || missing+=("EFNAI_KEY_ALIAS")
  [[ -n "${EFNAI_KEY_PASSWORD:-}" ]]      || missing+=("EFNAI_KEY_PASSWORD")
  if [[ "${#missing[@]}" -gt 0 ]]; then
    echo "error: missing required Play Store signing environment variables: ${missing[*]}" >&2
    echo "       export EFNAI_KEYSTORE_PATH, EFNAI_KEYSTORE_PASSWORD, EFNAI_KEY_ALIAS, EFNAI_KEY_PASSWORD" >&2
    echo "       or pass --unsigned-check to validate an unsigned release bundle build." >&2
    exit 1
  fi
  if [[ ! -f "$EFNAI_KEYSTORE_PATH" ]]; then
    echo "error: keystore file not found at EFNAI_KEYSTORE_PATH=$EFNAI_KEYSTORE_PATH" >&2
    exit 1
  fi
fi

echo "==> Verifying Capacitor project metadata and syncing V9.1.0.1 SPA"
npm --prefix "$CAP_DIR" test

echo "==> Building Release Android App Bundle (.aab)"
npm --prefix "$CAP_DIR" run android:release

if [[ ! -f "$AAB_PATH" ]]; then
  echo "error: expected AAB was not produced at $AAB_PATH" >&2
  exit 1
fi

echo "==> Release AAB ready: $AAB_PATH"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "$AAB_PATH"
elif command -v shasum >/dev/null 2>&1; then
  shasum -a 256 "$AAB_PATH"
fi

if [[ "$UNSIGNED_CHECK" -eq 1 ]]; then
  echo "note: --unsigned-check completed. Supply EFNAI_KEYSTORE_* env vars before uploading to Google Play Console."
else
  echo "Upload $AAB_PATH to Google Play Console (Internal / Closed / Production track)."
fi
