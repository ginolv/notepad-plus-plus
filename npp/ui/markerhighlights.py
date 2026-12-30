"""Text-level marker-pen highlights (inline words / selections / paragraphs).

T8's marker pen paints whole lines with a Scintilla marker
(``MarkerSymbol.Background``).  This module adds the text-range half of the
requirement: highlighting the word under the cursor, the current selection (may
span multiple lines = paragraph) and the current paragraph, rendered with
Scintilla indicators -- one indicator slot per distinct marker colour
(slots 5..11; token highlights use 1 and 12..31, diagnostics 2, references 3,
minimap 4).
"""
from __future__ import annotations

from dataclasses import dataclass

from npp.qt import QColor, QsciScintilla

from ..core.highlight import (
    DEFAULT_MARKER_PEN_ALPHA,
    blend_on_background,
    normalize_alpha,
    normalize_color,
)
from .tokenhighlights import _offset_to_line_col, editor_background_color

#: Indicator slots reserved for marker-pen text highlights (7 distinct colours).
MARKER_TEXT_INDICATORS: tuple[int, ...] = tuple(range(5, 12))

#: Maximum distinct marker colours rendered at once per editor.
MAX_MARKER_TEXT_COLORS = len(MARKER_TEXT_INDICATORS)


@dataclass
class MarkerTextMark:
    start: int  # absolute offset, inclusive
    end: int  # absolute offset, exclusive
    color: int  # 0xRRGGBB pen colour


class MarkerTextStore:
    """Per-editor list of temporary text-range marker highlights."""

    def __init__(self) -> None:
        self._marks: list[MarkerTextMark] = []

    def __len__(self) -> int:
        return len(self._marks)

    def marks(self) -> list[MarkerTextMark]:
        return list(self._marks)

    def toggle(self, start: int, end: int, color: int) -> bool:
        """Toggle a text range: remove an identical range (False) or add (True)."""
        start, end = sorted((int(start), int(end)))
        if end <= start:
            return False
        for mark in list(self._marks):
            if mark.start == start and mark.end == end:
                self._marks.remove(mark)
                return False
        colour = normalize_color(color)
        if colour is None:
            return False
        self._marks.append(MarkerTextMark(start, end, colour))
        return True

    def remove_at(self, offset: int) -> bool:
        """Remove the first mark containing ``offset``; True when removed."""
        for mark in list(self._marks):
            if mark.start <= offset < mark.end:
                self._marks.remove(mark)
                return True
        return False

    def clear(self) -> None:
        self._marks = []

    def colors(self) -> list[int]:
        """Distinct colours in insertion order."""
        out: list[int] = []
        for mark in self._marks:
            if mark.color not in out:
                out.append(mark.color)
        return out


def apply_marker_text_highlights(
    editor: QsciScintilla,
    store: MarkerTextStore,
    alpha: int = DEFAULT_MARKER_PEN_ALPHA,
) -> int:
    """Repaint the text-range marker highlights.  Returns painted ranges."""
    last_line = max(0, editor.lines() - 1)
    last_col = editor.lineLength(last_line) + 1
    for slot in MARKER_TEXT_INDICATORS:
        editor.clearIndicatorRange(0, 0, last_line, last_col, slot)
    marks = store.marks()
    if not marks:
        return 0
    background = editor_background_color(editor)
    alpha_value = normalize_alpha(alpha)
    text = editor.text()
    color_slots: dict[int, int] = {}
    painted = 0
    for mark in marks:
        slot = color_slots.get(mark.color)
        if slot is None:
            if len(color_slots) >= MAX_MARKER_TEXT_COLORS:
                break  # more distinct colours than reserved slots
            slot = MARKER_TEXT_INDICATORS[len(color_slots)]
            color_slots[mark.color] = slot
            editor.indicatorDefine(QsciScintilla.IndicatorStyle.StraightBoxIndicator, slot)
            editor.setIndicatorDrawUnder(True, slot)
            visible = blend_on_background(mark.color, background, alpha_value)
            editor.setIndicatorForegroundColor(QColor(visible), slot)
        line, col = _offset_to_line_col(text, mark.start)
        end_line, end_col = _offset_to_line_col(text, mark.end)
        editor.fillIndicatorRange(line, col, end_line, end_col, slot)
        painted += 1
    return painted


def word_range_at_cursor(editor) -> tuple[int, int] | None:
    """Absolute ``(start, end)`` offsets of the word at/near the caret."""
    line, col = editor.getCursorPosition()
    text = editor.text(line)
    if not text:
        return None
    if col < len(text) and (text[col].isalnum() or text[col] == "_"):
        anchor = col
    elif col > 0 and (text[col - 1].isalnum() or text[col - 1] == "_"):
        anchor = col - 1
    else:
        return None
    start = anchor
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    end = anchor
    while end < len(text) and (text[end].isalnum() or text[end] == "_"):
        end += 1
    offset = editor.positionFromLineIndex(line, start)
    return offset, offset + (end - start)


def selection_range(editor) -> tuple[int, int] | None:
    """Absolute ``(start, end)`` offsets of the current selection, or None."""
    if not editor.hasSelectedText():
        return None
    line_from, index_from, line_to, index_to = editor.getSelection()
    start = editor.positionFromLineIndex(line_from, index_from)
    end = editor.positionFromLineIndex(line_to, index_to)
    if end < start:
        start, end = end, start
    return (start, end) if end > start else None


def paragraph_range(editor) -> tuple[int, int] | None:
    """Absolute offsets of the paragraph (contiguous non-blank lines) at caret."""
    total = editor.lines()
    if total <= 0:
        return None
    line = editor.current_line_0based()
    if not editor.text(line).strip():
        return None  # a blank line has no paragraph
    first = line
    last = line
    while first > 0 and editor.text(first - 1).strip():
        first -= 1
    while last + 1 < total and editor.text(last + 1).strip():
        last += 1
    start = editor.positionFromLineIndex(first, 0)
    # ``editor.text(last)`` may keep the trailing newline; strip line endings.
    end_col = len(editor.text(last).rstrip("\r\n"))
    end = editor.positionFromLineIndex(last, end_col)
    if end <= start:
        return None
    return start, end
