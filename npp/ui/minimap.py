"""Minimap pane (UI layer).

A minimap is a second, read-only QScintilla view that shares the main editor's
Scintilla document pointer, zoomed way out, with the visible viewport painted
as a translucent round-box indicator.  This mirrors the C++ ``_minimapEditor``
implementation, which uses the same ``SCI_*`` messages.
"""
from __future__ import annotations

from npp.qt import QColor, QsciScintilla

from .editor import Editor

#: indicator slot reserved for the viewport rectangle (the main editor uses 2 and 3).
_MINIMAP_INDICATOR = 4
#: Scintilla caret styles.
_CARET_INVISIBLE = 0

#: how many zoom steps the minimap sits below the main editor (C++ uses -8).
_ZOOM_OFFSET = -8


def _indicator_value(style) -> int:
    """Scintilla indicator style as a plain int (enums expose ``.value``)."""
    return int(getattr(style, "value", style))


def create_minimap_editor(parent: "object | None" = None) -> Editor:
    """Build the read-only, zoomed-out companion editor."""
    minimap = Editor(parent)
    minimap.SendScintilla(QsciScintilla.SCI_SETREADONLY, 1)
    minimap.SendScintilla(QsciScintilla.SCI_SETMARGINWIDTHN, 0, 0)
    minimap.SendScintilla(QsciScintilla.SCI_SETCARETSTYLE, _CARET_INVISIBLE)
    minimap.SendScintilla(QsciScintilla.SCI_SETVSCROLLBAR, 0)
    minimap.SendScintilla(QsciScintilla.SCI_SETHSCROLLBAR, 0)
    minimap.SendScintilla(QsciScintilla.SCI_SETZOOM, _ZOOM_OFFSET)
    minimap.setMarginWidth(0, 0)
    minimap.hide()
    return minimap


def share_document(target: Editor, source: Editor) -> bool:
    """Make ``target`` display the same Scintilla document as ``source``."""
    pointer = source.SendScintilla(QsciScintilla.SCI_GETDOCPOINTER)
    if pointer <= 0:
        return False
    target.SendScintilla(QsciScintilla.SCI_SETDOCPOINTER, 0, pointer)
    return True


def has_same_document(a: Editor, b: Editor) -> bool:
    return a.SendScintilla(QsciScintilla.SCI_GETDOCPOINTER) == b.SendScintilla(
        QsciScintilla.SCI_GETDOCPOINTER
    )


def clear_viewport(minimap: Editor) -> None:
    """Drop the viewport rectangle."""
    length = minimap.SendScintilla(QsciScintilla.SCI_GETTEXTLENGTH)
    minimap.SendScintilla(QsciScintilla.SCI_SETINDICATORCURRENT, _MINIMAP_INDICATOR)
    minimap.SendScintilla(QsciScintilla.SCI_INDICATORCLEARRANGE, 0, length)


def update_viewport(minimap: Editor, main: Editor, accent: int = 0x007ACC) -> None:
    """Paint the round-box viewport highlight over the visible region.

    ``accent`` is a 0xRRGGBB theme color used for the indicator outline.  The
    indicator is translucent (alpha 40) with a stronger outline (alpha 90),
    exactly as in the C++ implementation.
    """
    length = minimap.SendScintilla(QsciScintilla.SCI_GETTEXTLENGTH)
    minimap.SendScintilla(QsciScintilla.SCI_SETINDICATORCURRENT, _MINIMAP_INDICATOR)
    minimap.SendScintilla(
        QsciScintilla.SCI_INDICSETSTYLE, _MINIMAP_INDICATOR,
        _indicator_value(QsciScintilla.IndicatorStyle.RoundBoxIndicator),
    )
    minimap.SendScintilla(
        QsciScintilla.SCI_INDICSETFORE, _MINIMAP_INDICATOR, accent
    )
    minimap.SendScintilla(
        QsciScintilla.SCI_INDICSETALPHA, _MINIMAP_INDICATOR, 40
    )
    minimap.SendScintilla(
        QsciScintilla.SCI_INDICSETOUTLINEALPHA, _MINIMAP_INDICATOR, 90
    )
    minimap.SendScintilla(QsciScintilla.SCI_INDICATORCLEARRANGE, 0, length)

    line_count = max(1, main.SendScintilla(QsciScintilla.SCI_GETLINECOUNT))
    first_line = max(0, main.SendScintilla(QsciScintilla.SCI_GETFIRSTVISIBLELINE))
    on_screen = max(1, main.SendScintilla(QsciScintilla.SCI_LINESONSCREEN))
    last_line = min(line_count - 1, first_line + on_screen)

    start_pos = minimap.SendScintilla(QsciScintilla.SCI_POSITIONFROMLINE, first_line)
    end_pos = minimap.SendScintilla(QsciScintilla.SCI_GETLINEENDPOSITION, last_line)
    minimap.SendScintilla(
        QsciScintilla.SCI_INDICATORFILLRANGE, start_pos, max(1, end_pos - start_pos + 1)
    )

    # keep the caret line centered in the zoomed-out view
    visible = max(1, minimap.SendScintilla(QsciScintilla.SCI_LINESONSCREEN))
    centered = first_line - visible // 2
    minimap_first = max(0, min(centered, max(0, line_count - visible)))
    minimap.SendScintilla(QsciScintilla.SCI_SETFIRSTVISIBLELINE, minimap_first)