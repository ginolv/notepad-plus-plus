#!/usr/bin/env bash
# Remove the per-user desktop entry + icon installed by install-desktop.sh.
set -euo pipefail

EXE="npp"
rm -f "$HOME/.local/bin/$EXE" \
      "$HOME/.local/share/applications/$EXE.desktop" \
      "$HOME/.local/share/icons/hicolor/256x256/apps/npp.png"
echo "removed per-user desktop entry for $EXE"
