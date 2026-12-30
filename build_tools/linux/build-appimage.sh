#!/usr/bin/env bash
# Build an AppImage from the PyInstaller onedir bundle (M9).
#
# Prerequisites: `make release` has produced dist/notepad-plus-plus/.
# appimagetool is downloaded on demand from GitHub into the user cache, so the
# script works on a clean CI runner (no FUSE needed thanks to
# APPIMAGE_EXTRACT_AND_RUN=1).
#
# Run from the project root:
#
#     make release-appimage
#
# Output: dist/notepad-plus-plus_<version>_<arch>.AppImage
set -euo pipefail

. "$(dirname "$0")/../common/common.sh"

npp_require_dist

VERSION="$(npp_version)"
ARCH="$(uname -m)"
APPIMAGE="$NPP_ROOT/dist/${NPP_APP}-${VERSION}-${ARCH}.AppImage"

# --- obtain appimagetool ---------------------------------------------------
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/npp-appimagetool"
TOOL="$CACHE/appimagetool-${ARCH}.AppImage"
if [ ! -x "$TOOL" ]; then
  mkdir -p "$CACHE"
  case "$ARCH" in
    x86_64) URL="https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage" ;;
    aarch64) URL="https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-aarch64.AppImage" ;;
    *) echo "error: unsupported arch for AppImage: $ARCH" >&2; exit 1 ;;
  esac
  echo "downloading appimagetool: $URL"
  curl -fL --retry 3 -o "$TOOL" "$URL"
  chmod +x "$TOOL"
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APPDIR="$STAGE/AppDir"

# --- assemble AppDir (binary + _internal must stay side by side) -----------
LIBDIR="$APPDIR/usr/lib/$NPP_APP"
mkdir -p "$LIBDIR" "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"

cp -a "$NPP_DIST/_internal" "$LIBDIR/_internal"
cp -a "$NPP_DIST/$NPP_EXE" "$LIBDIR/$NPP_EXE"
ln -sf "../lib/$NPP_APP/$NPP_EXE" "$APPDIR/usr/bin/$NPP_EXE"

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
SELF_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec "$SELF_DIR/usr/lib/notepad-plus-plus/npp" "$@"
EOF
chmod +x "$APPDIR/AppRun"

# Desktop entry + icon at the AppImage-standard locations (and root-level
# copies for maximum appimagetool compatibility).
cp "$NPP_DESKTOP" "$APPDIR/usr/share/applications/$NPP_EXE.desktop"
cp "$NPP_ICON" "$APPDIR/usr/share/icons/hicolor/256x256/apps/npp.png"
cp "$NPP_DESKTOP" "$APPDIR/$NPP_EXE.desktop"
cp "$NPP_ICON" "$APPDIR/npp.png"
# AppImage desktop entries must exec AppRun.
sed -i 's|^Exec=.*|Exec=AppRun|' "$APPDIR/$NPP_EXE.desktop" \
      "$APPDIR/usr/share/applications/$NPP_EXE.desktop"

# --- produce the AppImage --------------------------------------------------
echo "running appimagetool"
APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" "$APPDIR" "$APPIMAGE" >/dev/null
echo "built: $APPIMAGE"
