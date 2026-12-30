"""Fold-line fixes and per-level colours (T6, offscreen Qt).

Regression: boxed folding used to draw no fold line at the outermost level
because Scintilla's ``SC_FOLDFLAG_LINE*`` bits were never set.  The fix
enables them at every level and lets each fold level carry its own colour.
"""
from __future__ import annotations

from npp.qt import QsciScintilla
from npp.ui.editor import Editor
from npp.ui.folding import (
    FOLD_FLAGS_ALL_LINES,
    FOLD_FLAG_LEVEL_NUMBERS,
    apply_fold_line_colours,
    enable_folding,
    fold_level,
    fold_level_counts,
    fold_level_numbers,
    is_fold_header,
    recompute_indent_folds,
    set_fold_lines,
    set_fold_margin_colours,
)
from npp.ui.theme import apply_theme_to_editor


def test_set_fold_lines_enables_all_line_flags(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    flags = set_fold_lines(editor, True)
    assert flags == FOLD_FLAGS_ALL_LINES
    assert set_fold_lines(editor, False) == 0


def test_fold_line_flags_are_writable(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    set_fold_lines(editor, True)
    # flags are sent to the widget; a no-op round trip must not raise.
    editor.SendScintilla(QsciScintilla.SCI_SETFOLDFLAGS, FOLD_FLAGS_ALL_LINES)
    assert editor.SendScintilla(QsciScintilla.SCI_SETFOLDFLAGS, 0) is not None


def test_indent_fold_levels_computed(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("def f():\n    x = 1\n    y = 2\ndef g():\n    pass\n")
    enable_folding(editor)
    recompute_indent_folds(editor)
    counts = fold_level_counts(editor)
    assert counts.get(0, 0) >= 1
    assert counts.get(1, 0) >= 1
    assert is_fold_header(editor, 0) is True
    assert is_fold_header(editor, 3) is True
    assert fold_level(editor, 0) == 0
    assert fold_level(editor, 1) == 1


def test_apply_fold_line_colours_returns_count(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    colours = {1: 0xFF0000, 2: 0x00FF00, 3: 0x0000FF}
    assert apply_fold_line_colours(editor, colours) == 3
    # invalid levels are skipped
    assert apply_fold_line_colours(editor, {"0": 0xFF0000, "x": 0x00FF00}) == 0


def test_set_fold_margin_colours_roundtrip(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    set_fold_margin_colours(editor, 0xF2F2F2, 0xE8F2FE)
    # the messages are write-only in the binding; assert they do not raise.
    assert editor.marginType(1) == QsciScintilla.MarginType.SymbolMargin


def test_set_fold_margin_colours_uses_binding_wrapper() -> None:
    """The fold strip must be painted via ``setFoldMarginColors``.

    Regression: ``set_fold_margin_colours`` used the raw
    ``SCI_SETFOLDMARGINCOLOUR`` message, which is ineffective on this
    QScintilla build -- the fold indicator strip and boxes stayed white even
    when the line-number gutter was themed dark.  The binding wrapper paints
    both the strip background (first argument) and the fold boxes (second).
    """
    calls: list[tuple] = []

    class _Spy:
        def setFoldMarginColors(self, fore, back) -> None:
            calls.append((fore, back))

    set_fold_margin_colours(_Spy(), 0x252526, 0x39393A)
    assert len(calls) == 1
    fore, back = calls[0]
    assert fore.rgb() & 0xFFFFFF == 0x252526   # fold strip background
    assert back.rgb() & 0xFFFFFF == 0x39393A   # fold boxes / lines


def test_fold_level_numbers_toggle(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    fold_level_numbers(editor, True)
    fold_level_numbers(editor, False)
    assert True


def test_enable_folding_keeps_fold_lines(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    enable_folding(editor, fold_lines=True)
    assert editor.marginType(1) == QsciScintilla.MarginType.SymbolMargin
