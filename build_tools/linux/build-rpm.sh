#!/usr/bin/env bash
# Build an RPM package from the PyInstaller onedir bundle (M9).
#
# Prerequisites: `make release` has produced dist/notepad-plus-plus/,
# and rpmbuild is installed.  Run from the project root:
#
#     make release-rpm
#
# Output: dist/notepad-plus-plus_<version>_<arch>.rpm
set -euo pipefail

. "$(dirname "$0")/../common/common.sh"

npp_require_dist
npp_require_cmd rpmbuild "install rpm-build / rpm (Fedora/RHEL)"

VERSION="$(npp_version)"
ARCH="$(rpm --eval '%{_arch}' 2>/dev/null || echo x86_64)"
RPM="$NPP_ROOT/dist/${NPP_APP}-${VERSION}.${ARCH}.rpm"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

# rpmbuild expects this exact layout under its topdir.
mkdir -p "$STAGE"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
cp -a "$NPP_DIST" "$STAGE/BUILD/payload"
cp "$NPP_DESKTOP" "$STAGE/SOURCES/$NPP_EXE.desktop"
cp "$NPP_ICON" "$STAGE/SOURCES/npp.png"

cat > "$STAGE/SPECS/$NPP_APP.spec" <<EOF
Name: $NPP_APP
Version: $VERSION
Release: 1
Summary: Cross-platform Notepad++ implementation in Python + Qt6
License: GPLv3
BuildArch: $ARCH

%description
A feature-equivalent rewrite of Notepad++ in Python + PyQt6 + QScintilla.

%prep
:

%build
:

%install
mkdir -p %{buildroot}/opt/%{name}
cp -a payload/. %{buildroot}/opt/%{name}/
mkdir -p %{buildroot}/usr/bin
ln -sf /opt/%{name}/$NPP_EXE %{buildroot}/usr/bin/$NPP_EXE
mkdir -p %{buildroot}/usr/share/applications
cp %{_sourcedir}/$NPP_EXE.desktop %{buildroot}/usr/share/applications/$NPP_EXE.desktop
mkdir -p %{buildroot}/usr/share/icons/hicolor/256x256/apps
cp %{_sourcedir}/npp.png %{buildroot}/usr/share/icons/hicolor/256x256/apps/npp.png

%files
/opt/%{name}
/usr/bin/$NPP_EXE
/usr/share/applications/$NPP_EXE.desktop
/usr/share/icons/hicolor/256x256/apps/npp.png
EOF

rpmbuild -bb --define "_topdir $STAGE" "$STAGE/SPECS/$NPP_APP.spec" >/dev/null
FOUND="$(find "$STAGE/RPMS" -name '*.rpm' | head -1)"
[ -n "$FOUND" ] || { echo "error: rpmbuild produced no RPM" >&2; exit 1; }
cp "$FOUND" "$RPM"
echo "built: $RPM"
