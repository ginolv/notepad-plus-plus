"""Search / replace engine (core, platform-agnostic).

Pure-Python search logic used by Find-in-Files and available for unit tests.
In-editor find/replace uses QScintilla's native Scintilla engine for the best
behavior; this module backs cross-file scanning and replace-in-files.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchOptions:
    regex: bool = False
    match_case: bool = False
    whole_word: bool = False


@dataclass(frozen=True)
class SearchMatch:
    start: int
    end: int
    text: str


def _compile(needle: str, opts: SearchOptions) -> re.Pattern:
    flags = 0 if opts.match_case else re.IGNORECASE
    if opts.regex:
        pattern = needle
        if opts.whole_word:
            pattern = rf"\b(?:{needle})\b"
    else:
        pattern = re.escape(needle)
        if opts.whole_word:
            pattern = rf"(?<!\w){pattern}(?!\w)"
    return re.compile(pattern, flags)


def find_all(text: str, needle: str, opts: SearchOptions | None = None) -> list[SearchMatch]:
    """Return all non-overlapping matches of ``needle`` in ``text``."""
    if not needle:
        return []
    opts = opts or SearchOptions()
    try:
        rx = _compile(needle, opts)
    except re.error:
        return []
    return [SearchMatch(m.start(), m.end(), m.group(0)) for m in rx.finditer(text)]


def count_occurrences(text: str, needle: str, opts: SearchOptions | None = None) -> int:
    return len(find_all(text, needle, opts))


def current_match_index(positions: list[int], cursor_pos: int) -> int:
    """1-based index of the match the caret is on, or ``0`` when there are none.

    ``positions`` are match start offsets (ascending).  The "current" match is
    the one whose start is the greatest start that is ``<= cursor_pos`` — i.e.
    the match the caret sits in, or the one immediately before it.  Clamps to
    ``1`` when the caret sits before the first match, and to ``N`` when it sits
    after the last one.  Returns ``0`` for an empty ``positions`` list.
    """
    if not positions:
        return 0
    idx = bisect.bisect_right(positions, cursor_pos) - 1
    return idx + 1 if idx >= 0 else 1


def match_from(
    text: str, needle: str, opts: SearchOptions | None = None, cursor: int = 0
) -> SearchMatch | None:
    """First match starting at/after ``cursor``, wrapping around; else ``None``."""
    matches = find_all(text, needle, opts)
    if not matches:
        return None
    for match in matches:
        if match.start >= cursor:
            return match
    return matches[0]


def replace_all(
    text: str, needle: str, replacement: str, opts: SearchOptions | None = None
) -> tuple[str, int]:
    """Replace every occurrence; returns ``(new_text, count)``."""
    if not needle:
        return text, 0
    opts = opts or SearchOptions()
    try:
        rx = _compile(needle, opts)
    except re.error:
        return text, 0

    def _sub(match: re.Match) -> str:
        if opts.regex:
            return match.expand(replacement)
        return replacement

    new_text, count = rx.subn(_sub, text)
    return new_text, count


def file_matches(path: str, text: str, needle: str, opts: SearchOptions | None = None) -> list[SearchMatch]:
    """Matches with absolute offsets, used by Find-in-Files to locate lines."""
    return find_all(text, needle, opts)
