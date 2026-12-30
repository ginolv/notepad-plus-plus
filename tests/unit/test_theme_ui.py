"""Unit tests for applying a core Theme to Qt widgets (offscreen, M3)."""
from __future__ import annotations

from npp.core.theme import dark_theme, light_theme
from npp.qt import QsciLexerPython
from npp.ui.editor import Editor
from npp.ui.theme import apply_theme_to_editor, apply_theme_to_lexer


def test_apply_theme_to_editor_chrome(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    apply_theme_to_editor(editor, dark_theme())
    assert editor.paper().name().lower() == "#1e1e1e"
    assert editor.color().name().lower() == "#d4d4d4"
    apply_theme_to_editor(editor, light_theme())
    assert editor.paper().name().lower() == "#ffffff"


def test_apply_theme_to_lexer_paints_every_style(qtbot) -> None:
    lexer = QsciLexerPython()
    applied = apply_theme_to_lexer(lexer, dark_theme())
    assert applied > 0
    assert lexer.defaultColor(-1).name().lower() == "#d4d4d4"
    assert lexer.defaultPaper(-1).name().lower() == "#1e1e1e"
    # Every style index gets the theme paper, not just the default.
    assert lexer.paper(0).name().lower() == "#1e1e1e"


def test_editor_set_theme_helper(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    # No lexer: the widget chrome reflects the theme.
    editor.set_theme(light_theme())
    assert editor.paper().name().lower() == "#ffffff"
    editor.set_theme(dark_theme())
    assert editor.paper().name().lower() == "#1e1e1e"
    # With a lexer: the lexer styling reflects the theme (the widget-level
    # paper() getter is unreliable once a lexer owns the styles).
    editor.set_lexer(QsciLexerPython())
    editor.set_theme(dark_theme())
    assert editor.lexer() is not None
    assert editor.lexer().defaultPaper(-1).name().lower() == "#1e1e1e"
    assert editor.lexer().paper(0).name().lower() == "#1e1e1e"
