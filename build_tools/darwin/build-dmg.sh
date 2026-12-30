#!/usr/bin/env bash
# Build a macOS .dmg from the PyInstaller onedir bundle (M9).
#
# Prerequisites: `make release` has produced dist/notepad-plus-plus/,
# and macOS with hdiutil (always present).  Run from the project root:
#
#     make release-dmg
#
# Output: dist/notepad-plus-plus_<version>_<arch>.dmg
set -euo pipefail

. "$(dirname "$0")/../common/common.sh"

npp_require_dist
npp_require_cmd hdiutil "this script only runs on macOS"

VERSION="$(npp_version)"
ARCH="$(uname -m)"
DMG="$NPP_ROOT/dist/${NPP_APP}-${VERSION}-${ARCH}.dmg"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

APPBUNDLE="$STAGE/$NPP_APP.app"
CONTENTS="$APPBUNDLE/Contents"
MACOS="$CONTENTS/MacOS"
RES="$CONTENTS/Resources"

mkdir -p "$MACOS" "$RES"

# The onedir (binary + _internal) becomes the bundle's MacOS payload; the
# PyInstaller bootloader finds _internal next to the executable.
cp -a "$NPP_DIST/." "$MACOS/"

# --- app icon (.icns), best-effort ----------------------------------------
if npp_require_cmd iconutil >/dev/null 2>&1; then
  ICONSET="$STAGE/icon.iconset"
  mkdir -p "$ICONSET"
  for s in 16 32 128 256 512; do
    sips -z "$s" "$s" "$NPP_ICON" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
    d=$((s * 2))
    sips -z "$d" "$d" "$NPP_ICON" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET" -o "$RES/icon.icns" 2>/dev/null || true
fi

# --- Info.plist ------------------------------------------------------------
cat > "$CONTENTS/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>io.github.notepad-plus-plus</string>
  <key>CFBundleName</key><string>$(printf '%s' "$NPP_APP")</string>
  <key>CFBundleDisplayName</key><string>Notepad++</string>
  <key>CFBundleExecutable</key><string>$(printf '%s' "$NPP_EXE")</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$(printf '%s' "$VERSION")</string>
  <key>CFBundleVersion</key><string>$(printf '%s' "$VERSION")</string>
  <key>CFBundleIconFile</key><string>icon.icns</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
</dict></plist>
EOF

chmod +x "$MACOS/$NPP_EXE"

hdiutil create \
  -volname "$NPP_APP" \
  -srcfolder "$APPBUNDLE" \
  -ov -format UDZO \
  "$DMG" >/dev/null
echo "built: $DMG"
