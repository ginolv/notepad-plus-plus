"""Project root resolution (core, platform-agnostic).

Port of the C++ `ResolveProjectRootForPath`: given a file (or directory) path,
walk up the ancestor chain looking for a version-control marker directory. The
project root drives the file browser's default directory, Git integration
(scope of `git status`/`diff`) and per-project settings.

Markers are checked in priority order; the first hit wins.
"""
from __future__ import annotations

from pathlib import Path

#: directory names that mark a project root, in priority order.
VCS_MARKERS: tuple[str, ...] = (".git", ".hg", ".svn", ".bzr")

#: extra markers (files or dirs) that also pin a project root.
EXTRA_MARKERS: tuple[str, ...] = ("package.json", "pyproject.toml", "setup.py", "Makefile")


def _stops_at(home: Path) -> bool:
    """True when ``home`` exists and is not the filesystem root."""
    return home != home.parent


def resolve_project_root(
    path: str | Path,
    *,
    markers: tuple[str, ...] = VCS_MARKERS,
    include_extra_markers: bool = True,
    stop_at_home: bool = True,
) -> Path | None:
    """Return the closest ancestor of ``path`` that contains a project marker.

    ``None`` when no marker is found (or ``path`` does not exist).
    """
    target = Path(path)
    if target.is_file():
        target = target.parent
    if not target.exists():
        return None

    stop = Path.home() if stop_at_home else None
    for ancestor in (target, *target.parents):
        for marker in markers:
            if (ancestor / marker).exists():
                return ancestor
        if include_extra_markers:
            for marker in EXTRA_MARKERS:
                if (ancestor / marker).is_file():
                    return ancestor
        if stop is not None and _stops_at(stop) and ancestor == stop:
            break
    return None


def is_within(root: str | Path | None, path: str | Path) -> bool:
    """True when ``path`` lives inside ``root`` (False for a missing root)."""
    if root is None:
        return False
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
    except ValueError:
        return False
    return True


def relative_to_root(root: str | Path | None, path: str | Path) -> str:
    """``path`` relative to ``root`` (absolute path as a fallback)."""
    if root is None:
        return str(path)
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(path)
