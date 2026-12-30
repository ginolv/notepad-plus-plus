"""End-to-end verification that an EditorFont reaches a lexer-backed editor (T1).

The regression this guards: ``editor.setFont()`` is overridden by a lexer's own
per-style fonts, so a user-chosen font never visibly applied on syntax-highlighted
documents.  ``npp.ui.fonts.apply_font`` therefore rewrites the font of *every*
style index while preserving the bold/italic flags the theme had assigned.
"""
from __future__ import annotations

from npp.core.fonts import EditorFont
from npp.qt import QsciLexerPython
from npp.ui.editor import Editor
from npp.ui.fonts import apply_font, resolve_family

# Raw Scintilla messages used to inspect/reset the font flags.
_SCI_STYLEGETBOLD = 2483
_SCI_STYLEGETITALIC = 2484
_SCI_STYLESETBOLD = 2053
_SCI_STYLESETITALIC = 2054

_FAMILY = "DejaVu Sans Mono"
_SIZE = 13


def _attach_lexer(editor: Editor) -> QsciLexerPython:
    lexer = QsciLexerPython()
    editor.set_lexer(lexer)
    return lexer


def test_apply_font_on_plain_editor(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    apply_font(editor, EditorFont(_FAMILY, _SIZE))
    assert editor.lexer() is None
    assert editor.font().family() == _FAMILY
    assert editor.font().pointSize() == _SIZE


def test_apply_font_reaches_every_lexer_style(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = _attach_lexer(editor)
    apply_font(editor, EditorFont(_FAMILY, _SIZE))
    # Every style the lexer actually paints must now carry the chosen typeface.
    checked = 0
    for index in range(0, 64):
        if not lexer.description(index):
            continue  # a style the lexer never uses
        checked += 1
        assert lexer.font(index).family() == _FAMILY, f"style {index} family"
        assert lexer.font(index).pointSize() == _SIZE, f"style {index} size"
    assert checked > 0  # the lexer really does paint some styles


def test_apply_font_preserves_bold_and_italic(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = _attach_lexer(editor)
    editor.SendScintilla(_SCI_STYLESETBOLD, 0, 1)
    editor.SendScintilla(_SCI_STYLESETITALIC, 0, 1)
    apply_font(editor, EditorFont(_FAMILY, _SIZE))
    assert editor.SendScintilla(_SCI_STYLEGETBOLD, 0) == 1
    assert editor.SendScintilla(_SCI_STYLEGETITALIC, 0) == 1


def test_apply_font_on_lexer_renders_default_style(qtbot) -> None:
    # When a lexer is attached, QScintilla deliberately leaves the editor's
    # font readback to the lexer's per-style fonts, so the *effective* font is
    # the one stored on STYLE_DEFAULT (style 0) -- that is what must change.
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = _attach_lexer(editor)
    apply_font(editor, EditorFont(_FAMILY, _SIZE))
    style0 = lexer.font(0)
    assert style0.family() == _FAMILY
    assert style0.pointSize() == _SIZE


def test_resolve_family_prefers_monospace_available(qtbot) -> None:
    # The chosen family must be one that is actually available (no fallback).
    assert resolve_family(_FAMILY) == _FAMILY
