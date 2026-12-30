"""Multi-cursor helpers (core, platform-agnostic).

The editor's multi-selection capability itself is provided by Scintilla
(``SCI_SETMULTIPLESELECTION`` / ``SCI_ADDSELECTION``), which the editor wrapper
exposes. These pure helpers compute the *sets* of caret positions and the text
edits to apply to every selection, so the behaviour is unit-testable without a
widget.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Cursor:
    """A caret at ``(line, col)``; ordering is by line then column."""

    line: int
    col: int


class CursorSet:
    """An ordered, de-duplicated collection of carets."""

    def __init__(self, initial: list[Cursor] | None = None) -> None:
        self._items: list[Cursor] = []
        for cur in initial or []:
            self.add(cur)

    def add(self, cursor: Cursor) -> None:
        if cursor not in self._items:
            self._items.append(cursor)
            self._items.sort()

    def extend(self, cursors) -> None:
        for cur in cursors:
            self.add(cur)

    def positions(self) -> list[Cursor]:
        return list(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self):
        return iter(self._items)


def add_cursor_below_positions(
    text: str, positions: list[Cursor], *, column: int | None = None
) -> list[Cursor]:
    """Return new carets one line below each input caret (same column).

    The column is preserved from the input caret unless ``column`` is given.
    Lines past the end of the document are clamped to the last line.
    """
    lines = text.split("\n")
    result: CursorSet = CursorSet()
    for cur in positions:
        target_line = cur.line + 1
        if target_line >= len(lines):
            target_line = len(lines) - 1
        target_col = cur.col if column is None else column
        target_col = max(0, min(target_col, len(lines[target_line])))
        result.add(Cursor(target_line, target_col))
    return result.positions()


def add_cursor_above_positions(
    text: str, positions: list[Cursor], *, column: int | None = None
) -> list[Cursor]:
    """Return new carets one line above each input caret (same column)."""
    lines = text.split("\n")
    result: CursorSet = CursorSet()
    for cur in positions:
        target_line = max(0, cur.line - 1)
        target_col = cur.col if column is None else column
        target_col = max(0, min(target_col, len(lines[target_line])))
        result.add(Cursor(target_line, target_col))
    return result.positions()


@dataclass(frozen=True)
class Selection:
    """A half-open character range ``[start, end)`` in the document."""

    start: int
    end: int


def replace_selections(text: str, selections: list[Selection], new_text: str) -> str:
    """Replace every selection with ``new_text`` (applied last-to-first).

    Selections are clamped to the document bounds and applied in descending
    start order so earlier offsets stay valid.
    """
    ranges = []
    for s in selections:
        start = max(0, min(s.start, len(text)))
        end = max(start, min(s.end, len(text)))
        if start >= len(text):
            continue  # entirely outside the document -> skip
        ranges.append(Selection(start, end))
    ordered = sorted(ranges, key=lambda s: s.start, reverse=True)
    for sel in ordered:
        text = text[: sel.start] + new_text + text[sel.end:]
    return text
