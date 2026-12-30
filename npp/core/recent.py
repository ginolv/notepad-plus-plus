"""Recent-files (MRU) list helpers (core, platform-agnostic).

P0-10: the File menu's Recent Files submenu.  The list is persisted through
``AppSettings.recent_files`` (most-recent first, de-duplicated, capped).
"""
from __future__ import annotations

#: default cap on the MRU list length.
MAX_RECENT_FILES = 10


def add_recent(files: list[str], path: str, limit: int = MAX_RECENT_FILES) -> list[str]:
    """Return a new MRU list with ``path`` moved to the front."""
    if not path:
        return list(files)
    result = [path] + [item for item in files if item != path]
    return result[: max(0, int(limit))]


def remove_recent(files: list[str], path: str) -> list[str]:
    """Return a new MRU list without ``path``."""
    return [item for item in files if item != path]


def clean_recent(value: object, limit: int = MAX_RECENT_FILES) -> list[str]:
    """Normalise a persisted value: strings only, de-duplicated, capped."""
    if not isinstance(value, (list, tuple)):
        return []
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            continue
        if item not in result:
            result.append(item)
        if len(result) >= limit:
            break
    return result
