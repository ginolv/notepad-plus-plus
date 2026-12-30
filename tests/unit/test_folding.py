"""Unit tests for folding modes (offscreen Qt, M3)."""
from __future__ import annotations

from npp.qt import QsciScintilla
from npp.ui.editor import Editor
from npp.ui.folding import (
    FoldMode,
    _indent_width,
    enable_folding,
    fold_all,
    recompute_indent_folds,
    toggle_fold,
    unfold_all,
)


def test_indent_width_counts_spaces_and_tabs() -> None:
    assert _indent_width("") == 0
    assert _indent_width("    def") == 4
    assert _indent_width("\t\t\t", tab_width=4) == 12
    assert _indent_width("  x  ", tab_width=4) == 2


def test_enable_folding_activates_margin(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    enable_folding(editor, FoldMode.SYNTAX)
    assert editor.marginType(1) == QsciScintilla.MarginType.SymbolMargin


def test_recompute_indent_folds_runs(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("def f():\n    return 1\n")
    enable_folding(editor, FoldMode.INDENT)
    recompute_indent_folds(editor)
    toggle_fold(editor, 0)


def test_fold_and_unfold_all(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("if True:\n    pass\nelif True:\n    pass\n")
    enable_folding(editor, FoldMode.INDENT)
    recompute_indent_folds(editor)
    fold_all(editor)
    unfold_all(editor)
