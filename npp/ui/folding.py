"""Code folding modes (UI layer).

Port of the C++ fold-modes: syntax (lexer-driven), indent (indentation-based
levels computed in Python), and manual (user-toggled folds that persist).

QScintilla exposes `setFoldLevel` only via the low-level `SendScintilla`
message, so indent folding uses that path.  T6 adds the fold-line controls:
Scintilla draws the boxed fold *lines* only when ``SCI_SETFOLDFLAGS`` is set
with the four ``SC_FOLDFLAG_LINE*`` bits -- by default they are off, which is
why the outermost (level 1) folds showed no fold line.
"""
from __future__ import annotations

import enum
from typing import Mapping

from npp.qt import QColor, QsciScintilla

# Scintilla constants (QScintilla renumbers a subset; these are the binding's
# own values, which is what SendScintilla receives).
_SCI_SETFOLDLEVEL = 2222
_SCI_GETFOLDLEVEL = 2223
_SCI_SETFOLDFLAGS = 2233
#: fold-line colour is not wrapped by the binding, so use the raw Scintilla
#: message ids (stable across Scintilla 3.x..5.x).
_SCI_SETFOLDLINECOLOUR = 2399
_SC_FOLDLEVELBASE = 0x400  # 1024
_SC_FOLDLEVELHEADERFLAG = 0x2000  # 8192
_SC_FOLDLEVELNUMBERMASK = 0x0FFF

#: all four fold-line flags -> lines drawn before/after expanded/contracted
#: blocks at *every* fold level, including level 1.
FOLD_FLAG_LINE_BEFORE_EXPANDED = 2
FOLD_FLAG_LINE_BEFORE_CONTRACTED = 4
FOLD_FLAG_LINE_AFTER_EXPANDED = 8
FOLD_FLAG_LINE_AFTER_CONTRACTED = 16
FOLD_FLAG_LEVEL_NUMBERS = 64
FOLD_FLAGS_ALL_LINES = (
    FOLD_FLAG_LINE_BEFORE_EXPANDED
    | FOLD_FLAG_LINE_BEFORE_CONTRACTED
    | FOLD_FLAG_LINE_AFTER_EXPANDED
    | FOLD_FLAG_LINE_AFTER_CONTRACTED
)

#: legacy per-level fold-line gradient.  Kept as reference data; the active
#: default is the theme's ``foldLine`` (see ``MainWindow._fold_line_colour_table``),
#: so the fold gutter follows the active skin.
DEFAULT_FOLD_LEVEL_COLORS: dict[int, int] = {
    1: 0xB4D7FF,
    2: 0x9FBFEF,
    3: 0x86B2E6,
    4: 0x74A5DE,
    5: 0x6498D6,
    6: 0x558CCE,
    7: 0x477FC6,
    8: 0x3A72BE,
}


class FoldMode(enum.Enum):
    SYNTAX = "syntax"
    INDENT = "indent"
    MANUAL = "manual"


def _indent_width(text: str, tab_width: int = 4) -> int:
    """Compute indentation in columns (tabs count as tab_width)."""
    width = 0
    for ch in text:
        if ch == " ":
            width += 1
        elif ch == "\t":
            width += tab_width
        else:
            break
    return width


def enable_folding(
    editor: QsciScintilla,
    mode: FoldMode = FoldMode.SYNTAX,
    *,
    fold_lines: bool = True,
) -> None:
    """Turn on the folding margin for the given mode.

    The boxed *tree* variant is used rather than plain ``BoxedFoldStyle``: the
    plain style draws the expand/collapse boxes but none of the connecting fold
    lines, so the extent of a fold is invisible.  The tree variant draws both
    the vertical spine and the horizontal connectors.

    ``fold_lines`` additionally enables the boxed fold lines at every level
    (T6) -- without it the outermost level draws no fold line.
    """
    editor.setFolding(QsciScintilla.FoldStyle.BoxedTreeFoldStyle, 1)
    if fold_lines:
        set_fold_lines(editor, True)
    if mode == FoldMode.INDENT:
        recompute_indent_folds(editor)


def recompute_indent_folds(editor: QsciScintilla) -> None:
    """Set per-line fold levels from indentation (INDENT mode)."""
    tab_width = editor.tabWidth() or 4
    lines = editor.lines()
    indents = [_indent_width(editor.text(line), tab_width) for line in range(lines)]
    for line in range(lines):
        level = indents[line] // max(1, tab_width)
        sc_level = _SC_FOLDLEVELBASE + level
        if line + 1 < lines and indents[line + 1] > indents[line]:
            sc_level |= _SC_FOLDLEVELHEADERFLAG
        editor.SendScintilla(_SCI_SETFOLDLEVEL, line, sc_level)


# ---------------------------------------------------------------------------
# T6 -- fold lines and per-level colours
# ---------------------------------------------------------------------------

def set_fold_lines(editor: QsciScintilla, on: bool) -> int:
    """Show/hide the fold lines at every level. Returns the flags applied."""
    flags = FOLD_FLAGS_ALL_LINES if on else 0
    editor.SendScintilla(_SCI_SETFOLDFLAGS, flags)
    return flags


def fold_level_numbers(editor: QsciScintilla, on: bool) -> None:
    """Draw the fold level number inside the fold margin (or not)."""
    current = int(editor.SendScintilla(_SCI_SETFOLDFLAGS, 0) or 0)
    editor.SendScintilla(
        _SCI_SETFOLDFLAGS,
        (current | FOLD_FLAG_LEVEL_NUMBERS) if on else (current & ~FOLD_FLAG_LEVEL_NUMBERS),
    )


def set_fold_margin_colours(editor: QsciScintilla, colour: int, highlight: int) -> None:
    """Colour the fold margin background and its highlighted fold.

    The binding's ``setFoldMarginColors(fore, back)`` is used instead of the
    raw ``SCI_SETFOLDMARGINCOLOUR`` message: the raw message is ineffective on
    the current QScintilla build (the fold strip stayed white), whereas the
    wrapper paints both the strip background (first argument) and the fold
    boxes / lines (second argument).
    """
    editor.setFoldMarginColors(QColor(colour), QColor(highlight))


def apply_fold_line_colours(editor: QsciScintilla, colours: Mapping[int, int]) -> int:
    """Assign each fold level a fold-line colour. Returns the number applied."""
    applied = 0
    for level, colour in colours.items():
        try:
            level_i = int(level)
        except (TypeError, ValueError):
            continue
        if level_i < 1:
            continue
        editor.SendScintilla(_SCI_SETFOLDLINECOLOUR, level_i, int(colour))
        applied += 1
    return applied


def fold_level(editor: QsciScintilla, line: int) -> int:
    """The numeric fold level (0 = outermost) of ``line``."""
    raw = int(editor.SendScintilla(_SCI_GETFOLDLEVEL, line) or 0)
    return max(0, (raw & _SC_FOLDLEVELNUMBERMASK) - _SC_FOLDLEVELBASE)


def is_fold_header(editor: QsciScintilla, line: int) -> bool:
    """True when ``line`` starts a foldable block."""
    raw = int(editor.SendScintilla(_SCI_GETFOLDLEVEL, line) or 0)
    return bool(raw & _SC_FOLDLEVELHEADERFLAG)


def fold_level_counts(editor: QsciScintilla) -> dict[int, int]:
    """``{level: count}`` of every fold level present in the document."""
    counts: dict[int, int] = {}
    for line in range(max(0, editor.lines())):
        level = fold_level(editor, line)
        counts[level] = counts.get(level, 0) + 1
    return counts


def toggle_fold(editor: QsciScintilla, line: int) -> None:
    """Toggle the fold state of the line containing ``line``."""
    editor.foldLine(line)


def fold_all(editor: QsciScintilla) -> None:
    editor.foldAll(True)


def unfold_all(editor: QsciScintilla) -> None:
    editor.foldAll(False)
