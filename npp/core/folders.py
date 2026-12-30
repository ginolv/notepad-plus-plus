"""Open a folder in the OS file manager (core).

T10: "open containing directory" -- build the platform-appropriate command and
launch it.  The command *selection* is pure and unit-testable; the launcher is
injectable so no GUI process is spawned during tests.
"""
from __future__ import annotations

import subprocess
import sys
from typing import Callable, Sequence

#: ``launcher(command, args) -> exit code`` (injectable for tests).
Launcher = Callable[[str, Sequence[str]], int | None]


def platform_name() -> str:
    """One of ``'linux'`` / ``'windows'`` / ``'macos'`` (no Qt dependency)."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def file_manager_command(platform: str, directory: str) -> tuple[str, list[str]]:
    """The ``(command, args)`` that opens ``directory`` in the OS file manager."""
    if platform == "windows":
        return ("explorer", [directory])
    if platform == "macos":
        return ("open", [directory])
    # Linux: the freedesktop handler is the most robust cross-desktop choice.
    return ("xdg-open", [directory])


def _popen_launcher(command: str, args: Sequence[str]) -> int:
    """Non-blocking launch so the UI never waits on the file manager."""
    try:
        subprocess.Popen([command, *[str(a) for a in args]])
        return 0
    except OSError:
        return 1


def open_in_file_manager(directory: str, *, launcher: Launcher | None = None) -> bool:
    """Open ``directory`` with the OS file manager.

    Returns ``True`` when a launch was attempted.  ``launcher`` is injectable
    (defaults to a non-blocking :func:`subprocess.Popen`).
    """
    if not directory:
        return False
    command, args = file_manager_command(platform_name(), directory)
    launcher_fn = launcher if launcher is not None else _popen_launcher
    try:
        launcher_fn(command, args)
        return True
    except OSError:
        return False
