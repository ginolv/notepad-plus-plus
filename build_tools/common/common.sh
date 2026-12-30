#!/usr/bin/env bash
# Shared helpers for the packaging scripts (M9 cross-platform distribution).
#
# Source this file from a build script -- it defines no side effects:
#
#     . "$(dirname "$0")/../common/common.sh"
#
# Provided:
#   $NPP_ROOT     project root (parent of build_tools/)
#   $NPP_APP      product / onedir bundle name
#   $NPP_EXE      executable name
#   $NPP_DIST     the PyInstaller onedir directory (dist/<app>/)
#   $NPP_ICON     the 256px app icon
#   $NPP_DESKTOP  the .desktop template
#   npp_python()        interpreter that can `import npp`
#   npp_version()       the project version
#   npp_require_dist()  bail if `make release` has not run
#   npp_require_cmd()   bail if a tool is missing

NPP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NPP_APP="notepad-plus-plus"
NPP_EXE="npp"
NPP_DIST="$NPP_ROOT/dist/$NPP_APP"
NPP_ICON="$NPP_ROOT/build_tools/icon/npp-256.png"
NPP_DESKTOP="$NPP_ROOT/build_tools/$NPP_EXE.desktop"

# Print an interpreter that can `import npp`.  Prefer an explicit NPP_PYTHON,
# then the repo venv, then whatever `python3` the CI job has (CI installs the
# project with `pip install -e .`, so `npp` is importable on any of them).
npp_python() {
  if [ -n "${NPP_PYTHON:-}" ]; then
    printf '%s\n' "$NPP_PYTHON"
    return 0
  fi
  if [ -x "$NPP_ROOT/.venv/bin/python" ]; then
    printf '%s\n' "$NPP_ROOT/.venv/bin/python"
    return 0
  fi
  command -v python3 || printf 'python3\n'
}

npp_version() {
  PYTHONPATH="${NPP_ROOT}${PYTHONPATH:+:$PYTHONPATH}" \
    "$(npp_python)" -c 'import npp; print(npp.__version__)' 2>/dev/null || printf '0.0.0\n'
}

npp_require_dist() {
  if [ ! -x "$NPP_DIST/$NPP_EXE" ]; then
    echo "error: $NPP_DIST/$NPP_EXE not found -- run 'make release' first" >&2
    exit 1
  fi
}

npp_require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "error: $1 not found -- $2" >&2
    exit 1
  fi
}
