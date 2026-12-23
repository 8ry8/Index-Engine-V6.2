#!/usr/bin/env bash
#
# Builds an iOS App Store Release archive (.xcarchive) and, when APPLE_TEAM_ID
# is provided, exports a signed App Store Connect .ipa for EFNAI Index Engine
# V9.1.0.1 (org.efnai.indexengine, build 90101).
#
# Requires macOS with Xcode 26+ and Node.js 22+.
#
# Optional environment:
#   APPLE_TEAM_ID   Your 10-character Apple Developer Team ID (signed IPA path)
#
# Usage:
#   APPLE_TEAM_ID=YOURTEAMID bash mobile/capacitor/ios/app-store/build-app-store-ipa.sh
#   bash mobile/capacitor/ios/app-store/build-app-store-ipa.sh --archive-only
#   bash mobile/capacitor/ios/app-store/build-app-store-ipa.sh --open-organizer
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IOS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
CAP_DIR="$(cd "$IOS_DIR/.." && pwd)"
PROJECT="$IOS_DIR/App/App.xcodeproj"
ARCHIVE_PATH="$IOS_DIR/App/build/Index-Engine.xcarchive"
EXPORT_DIR="$IOS_DIR/App/build/export"
TEMPLATE_PLIST="$SCRIPT_DIR/ExportOptions.template.plist"
RUNTIME_PLIST="$SCRIPT_DIR/ExportOptions.plist"

ARCHIVE_ONLY=0
OPEN_ORGANIZER=0
for arg in "$@"; do
  case "$arg" in
    --archive-only)
      ARCHIVE_ONLY=1
      ;;
    --open-organizer)
      OPEN_ORGANIZER=1
      ;;
    -h|--help)
      sed -n '2,18p' "$0"
      exit 0
      ;;
    *)
      echo "error: unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "error: iOS Xcode archive/export requires macOS with Xcode 26+." >&2
  exit 1
fi

if [[ ! -d "$CAP_DIR/node_modules" ]]; then
  echo "==> Installing locked Capacitor dependencies"
  npm --prefix "$CAP_DIR" ci
fi

echo "==> Syncing V9.1.0.1 SPA into iOS project and verifying metadata"
npm --prefix "$CAP_DIR" run ios:sync
npm --prefix "$CAP_DIR" test

mkdir -p "$IOS_DIR/App/build"
rm -rf "$ARCHIVE_PATH" "$EXPORT_DIR"

if [[ -n "${APPLE_TEAM_ID:-}" && "$ARCHIVE_ONLY" -eq 0 ]]; then
  echo "==> Archiving signed iOS Release build for Apple Team $APPLE_TEAM_ID"
  sed "s/REPLACE_WITH_APPLE_TEAM_ID/$APPLE_TEAM_ID/" "$TEMPLATE_PLIST" > "$RUNTIME_PLIST"
  xcodebuild \
    -project "$PROJECT" \
    -scheme App \
    -configuration Release \
    -destination 'generic/platform=iOS' \
    -derivedDataPath "$IOS_DIR/DerivedData" \
    -archivePath "$ARCHIVE_PATH" \
    -allowProvisioningUpdates \
    DEVELOPMENT_TEAM="$APPLE_TEAM_ID" \
    archive

  echo "==> Exporting App Store Connect IPA"
  xcodebuild \
    -exportArchive \
    -archivePath "$ARCHIVE_PATH" \
    -exportOptionsPlist "$RUNTIME_PLIST" \
    -exportPath "$EXPORT_DIR" \
    -allowProvisioningUpdates

  IPA_FILE="$(find "$EXPORT_DIR" -maxdepth 1 -name '*.ipa' | head -n 1 || true)"
  if [[ -n "$IPA_FILE" ]]; then
    echo "==> Signed App Store IPA ready: $IPA_FILE"
    shasum -a 256 "$IPA_FILE"
  else
    echo "==> Archive exported to $EXPORT_DIR"
  fi
  if [[ "$OPEN_ORGANIZER" -eq 1 ]]; then
    open "$ARCHIVE_PATH"
  fi
else
  echo "==> Building unsigned Release archive (set APPLE_TEAM_ID for automatic signed IPA export)"
  xcodebuild \
    -project "$PROJECT" \
    -scheme App \
    -configuration Release \
    -destination 'generic/platform=iOS' \
    -derivedDataPath "$IOS_DIR/DerivedData" \
    -archivePath "$ARCHIVE_PATH" \
    CODE_SIGNING_ALLOWED=NO \
    archive

  echo "==> Release archive ready: $ARCHIVE_PATH"
  if [[ "$OPEN_ORGANIZER" -eq 1 ]]; then
    echo "==> Opening archive in Xcode Organizer (click Distribute App -> App Store Connect)"
    open "$ARCHIVE_PATH"
  else
    echo "Next: open \"$ARCHIVE_PATH\" in Xcode Organizer, or re-run with APPLE_TEAM_ID=YOURTEAMID."
  fi
fi
