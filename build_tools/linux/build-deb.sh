#!/usr/bin/env bash
# Build a Debian package (.deb) from the PyInstaller onedir bundle (M9).
#
# Prerequisites: `make release` has produced dist/notepad-plus-plus/,
# and dpkg-deb is installed.  Run from the project root:
#
#     make release-deb
#
# Output: dist/notepad-plus-plus_<version>_<arch>.deb
set -euo pipefail

. "$(dirname "$0")/../common/common.sh"

npp_require_dist
npp_require_cmd dpkg-deb "install dpkg (Debian/Ubuntu)"

VERSION="$(npp_version)"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
DEB="$NPP_ROOT/dist/${NPP_APP}_${VERSION}_${ARCH}.deb"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

PKG="$STAGE/pkg"
mkdir -p "$PKG/opt/$NPP_APP" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/DEBIAN"

cp -a "$NPP_DIST/." "$PKG/opt/$NPP_APP/"
ln -s "/opt/$NPP_APP/$NPP_EXE" "$PKG/usr/bin/$NPP_EXE"
cp "$NPP_DESKTOP" "$PKG/usr/share/applications/$NPP_EXE.desktop"
cp "$NPP_ICON" "$PKG/usr/share/icons/hicolor/256x256/apps/npp.png"

INSTALLED_SIZE="$(du -sk "$PKG/opt/$NPP_APP" | awk '{print $1}')"
cat > "$PKG/DEBIAN/control" <<EOF
Package: $NPP_APP
Version: $VERSION
Section: editors
Priority: optional
Architecture: $ARCH
Installed-Size: $INSTALLED_SIZE
Maintainer: notepad-plus-plus maintainers <noreply@example.invalid>
Depends: libc6 (>= 2.17)
Description: Cross-platform Notepad++ implementation in Python + Qt6
 A feature-equivalent rewrite of Notepad++ in Python + PyQt6 + QScintilla.
EOF

dpkg-deb --build --root-owner-group "$PKG" "$DEB" >/dev/null
echo "built: $DEB"
