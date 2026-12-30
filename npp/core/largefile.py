"""Large-file guard (core, platform-agnostic).

The design spec's performance gate (§8.5) requires that files of at least
50 MB can be opened and edited without freezing.  QScintilla loads the whole
document into memory, so past a threshold we:

1. warn the user before opening (they can cancel),
2. enter **large-file mode**: expensive services (LSP, live diagnostics,
   token highlighting, minimap) are suspended to keep typing responsive.
"""
from __future__ import annotations

from pathlib import Path

#: a file at or above this many bytes is "large" (matches the perf gate).
LARGE_FILE_THRESHOLD_BYTES = 50 * 1024 * 1024  # 50 MiB
#: a file at or above this many bytes is "huge" -- read-only is strongly advised.
HUGE_FILE_THRESHOLD_BYTES = 200 * 1024 * 1024  # 200 MiB

#: size classes returned by :func:`classify`.
NORMAL = "normal"
LARGE = "large"
HUGE = "huge"

_ORDER = {NORMAL: 0, LARGE: 1, HUGE: 2}


def classify(size_bytes: int, large: int = LARGE_FILE_THRESHOLD_BYTES, huge: int = HUGE_FILE_THRESHOLD_BYTES) -> str:
    """Bucket a byte count into normal / large / huge."""
    if size_bytes >= huge:
        return HUGE
    if size_bytes >= large:
        return LARGE
    return NORMAL


def is_large(size_bytes: int, large: int = LARGE_FILE_THRESHOLD_BYTES) -> bool:
    return classify(size_bytes, large) != NORMAL


def should_warn(size_bytes: int, threshold: int = LARGE_FILE_THRESHOLD_BYTES) -> bool:
    """True when opening the file warrants a confirmation prompt."""
    return is_large(size_bytes, threshold)


def file_size(path: Path | str) -> int:
    """Size in bytes, or 0 when the file cannot be stat'ed."""
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def suspend_features(size_bytes: int, threshold: int = LARGE_FILE_THRESHOLD_BYTES) -> bool:
    """True when expensive editor features should be suspended for this file."""
    return is_large(size_bytes, threshold)


def describe(size_bytes: int) -> str:
    """A human-readable warning for the open confirmation."""
    if classify(size_bytes) == HUGE:
        return (
            f"This file is {_human(size_bytes)} -- opening it may be slow and "
            "expensive features (LSP, live diagnostics) will be disabled."
        )
    return (
        f"This file is {_human(size_bytes)} (>= 50 MB). Open it anyway?\n"
        "Live language services will be suspended to keep editing responsive."
    )


def _human(size_bytes: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size_bytes < 1024 or unit == "GiB":
            value = f"{size_bytes:.1f}" if unit != "B" else str(size_bytes)
            return f"{value} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} GiB"