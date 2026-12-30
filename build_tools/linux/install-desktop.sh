#!/usr/bin/env bash
# Install a per-user desktop entry + icon for the frozen bundle (M9).
#
# Requires `make release` first (dist/notepad-plus-plus/).  Installs:
#   ~/.local/bin/npp      -> launcher shim
#   ~/.local/share/applications/npp.desktop
#   ~/.local/share/icons/hicolor/256x256/apps/npp.png
#
# Uninstall with `make desktop-uninstall`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP="notepad-plus-plus"
EXE="npp"
DIST="$ROOT/dist/$APP"
BIN="$HOME/.local/bin/$EXE"
APPS="$HOME/.local/share/applications/$EXE.desktop"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/npp.png"

if [ ! -x "$DIST/$EXE" ]; then
  echo "error: $DIST/$EXE not found -- run 'make release' first" >&2
  exit 1
fi

mkdir -p "$HOME/.local/bin" \
         "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/256x256/apps"

cat > "$BIN" <<EOF
#!/usr/bin/env bash
exec "$DIST/$EXE" "\$@"
EOF
chmod +x "$BIN"

cp "$ROOT/build_tools/$EXE.desktop" "$APPS"
cp "$ROOT/build_tools/icon/npp.png" "$ICON"

echo "installed launcher: $BIN"
echo "installed desktop entry: $APPS"
