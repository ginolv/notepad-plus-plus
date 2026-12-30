#!/usr/bin/env python3
"""Run PyInstaller with a shared-library Python (M9 packaging).

PyInstaller requires ``libpython`` to be a **shared** library (the interpreter
was built with ``--enable-shared``).  The project's default venv is frequently
created against a static standalone build of Python (pyenv / python-build), in
which case ``PyInstaller`` fails with::

    ERROR: Python was built without a shared library

This launcher transparently re-invokes PyInstaller under a system Python that
*does* ship ``libpython3.*.so``, pointing ``PYTHONPATH`` at the venv's
``site-packages`` so PyQt6 / QScintilla / PyInstaller (all abi3 wheels) are
importable.  All other arguments are forwarded unchanged.

Usage (from the Makefile)::

    .venv/bin/python build_tools/tools/run_pyinstaller.py <pyinstaller args...>
"""
from __future__ import annotations

import os
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

#: interpreters likely to have a shared library, tried in order.
_CANDIDATES = (
    "/usr/bin/python3",
    "/usr/local/bin/python3",
    "/usr/bin/python3.12",
    "/usr/bin/python3.11",
)


def _has_shared_lib(python: str) -> bool:
    try:
        out = subprocess.check_output(
            [
                python,
                "-c",
                "import sysconfig;print(int(sysconfig.get_config_var('Py_ENABLE_SHARED') or 0))",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return out == "1"
    except Exception:
        return False


def _venv_site_packages() -> Path:
    return (
        Path(sys.prefix)
        / "lib"
        / f"python{sys.version_info.major}.{sys.version_info.minor}"
        / "site-packages"
    )


def _shared_python_candidates() -> list[str]:
    cands: list[str] = []
    for path in _CANDIDATES:
        if os.path.exists(path):
            cands.append(path)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        cand = os.path.join(entry, "python3")
        if os.path.exists(cand) and cand not in cands:
            cands.append(cand)
    return cands


def main(argv: list[str]) -> int:
    if _has_shared_lib(sys.executable):
        cmd = [sys.executable, "-m", "PyInstaller", *argv]
        env = dict(os.environ)
    else:
        chosen = next(
            (c for c in _shared_python_candidates() if _has_shared_lib(c)), None
        )
        if not chosen:
            print(
                "error: no Python interpreter with a shared library "
                "(--enable-shared) found; cannot run PyInstaller",
                file=sys.stderr,
            )
            return 3
        site = _venv_site_packages()
        env = dict(os.environ)
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = str(site) + (os.pathsep + existing if existing else "")
        cmd = [chosen, "-m", "PyInstaller", *argv]
        print(
            f"PyInstaller via shared-lib python: {chosen} (PYTHONPATH={site})",
            file=sys.stderr,
        )
    result = subprocess.run(cmd, cwd=ROOT, env=env)
    return result.returncode


if __name__ == "__main__":  # pragma: no cover - exercised via `make release`
    raise SystemExit(main(sys.argv[1:]))
