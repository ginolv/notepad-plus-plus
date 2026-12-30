"""Markdown syntax-highlighting fix (T5, offscreen Qt).

Regression: the theme pass used to overwrite *every* lexer style with the
theme foreground, and Markdown's style descriptions ("Level 1 header",
"Strong emphasis...", "Code between backticks") matched none of the generic
comment/keyword/number/string roles -- so Markdown rendered monochrome.
"""
from __future__ import annotations

from npp.core.theme import dark_theme, light_theme
from npp.qt import QsciScintilla
from npp.ui.editor import Editor, LexerRegistry
from npp.ui.theme import _desc_role, _style_count, apply_theme_to_lexer


def test_markdown_style_descriptions_map_to_roles() -> None:
    assert _desc_role("Level 1 header") == "header"
    assert _desc_role("Level 3 header") == "header"
    assert _desc_role("Strong emphasis using double asterisks") == "emphasis"
    assert _desc_role("Emphasis using single underscores") == "emphasis"
    assert _desc_role("Strike out") == "emphasis"
    assert _desc_role("Code between backticks") == "code"
    assert _desc_role("Code block") == "code"
    assert _desc_role("Unordered list item") == "list"
    assert _desc_role("Ordered list item") == "list"
    assert _desc_role("Link") == "link"
    assert _desc_role("Block quote") == "quote"
    assert _desc_role("Comment") == "comment"
    assert _desc_role("Keyword") == "keyword"
    assert _desc_role("Horizontal rule") is None
    assert _desc_role("") is None


def test_markdown_roles_get_distinct_colours(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("markdown")
    editor.set_lexer(lexer)
    theme = light_theme()
    apply_theme_to_lexer(lexer, theme)

    assert lexer.color(6).rgb() & 0xFFFFFF == theme.header      # Level 1 header
    assert lexer.color(2).rgb() & 0xFFFFFF == theme.emphasis    # Strong emphasis
    assert lexer.color(19).rgb() & 0xFFFFFF == theme.code       # Code between backticks
    assert lexer.color(13).rgb() & 0xFFFFFF == theme.list       # Unordered list item
    assert lexer.color(18).rgb() & 0xFFFFFF == theme.link       # Link
    assert lexer.color(15).rgb() & 0xFFFFFF == theme.quote      # Block quote
    # roles are distinguishable from the plain foreground
    distinct = {
        theme.header, theme.emphasis, theme.code, theme.list, theme.link,
    }
    assert len(distinct) >= 3


def test_markdown_header_is_bold(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("markdown")
    editor.set_lexer(lexer)
    apply_theme_to_lexer(lexer, dark_theme())
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETBOLD, 6) == 1   # header
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETBOLD, 0) == 0   # default
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETITALIC, 4) == 1  # emphasis


def test_markdown_emphasis_is_italic_but_strong_is_bold(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("markdown")
    editor.set_lexer(lexer)
    apply_theme_to_lexer(lexer, light_theme())
    # style 2 = "Strong emphasis using double asterisks" -> bold, not italic
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETBOLD, 2) == 1
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETITALIC, 2) == 0


def test_theme_role_fields_exist_on_both_builtins() -> None:
    for theme in (light_theme(), dark_theme()):
        for role in ("header", "emphasis", "code", "link", "list", "quote"):
            assert getattr(theme, role, None) is not None


def test_apply_theme_returns_style_count(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("markdown")
    editor.set_lexer(lexer)
    applied = apply_theme_to_lexer(lexer, light_theme())
    assert applied >= _style_count(lexer)
