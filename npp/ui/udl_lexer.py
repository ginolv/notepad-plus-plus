"""UdlLexer: a QsciLexerCustom driven by a UdlDefinition (P1-2, UI layer)."""
from __future__ import annotations

from npp.core.udl import (
    STYLE_COMMENT,
    STYLE_DEFAULT,
    STYLE_FIELD,
    STYLE_KEYWORD,
    STYLE_SECTION,
    STYLE_STRING,
    UdlDefinition,
    tokenize,
)
from npp.qt import QColor, QsciLexerCustom


class UdlLexer(QsciLexerCustom):
    """Highlights text using a user-defined language's keywords/comment/string.

    Built-in languages set :attr:`UdlDefinition.theme_aware` so their colours
    come from the active theme (role-mapped in ``npp/ui/theme.py``); a
    user-defined language keeps the colours the user picked.
    """

    STYLE_NAMES = {
        STYLE_DEFAULT: "Default",
        STYLE_KEYWORD: "Keyword",
        STYLE_COMMENT: "Comment",
        STYLE_STRING: "String",
        STYLE_FIELD: "Field",
        STYLE_SECTION: "Section",
    }

    def __init__(self, definition: UdlDefinition, parent=None) -> None:
        super().__init__(parent)
        self.definition = definition
        self.setDefaultColor(QColor("#1A1A1A"))
        self.setDefaultPaper(QColor("#FFFFFF"))
        self.apply_colors()

    def language(self) -> str:
        return f"User Defined Language: {self.definition.name}"

    def description(self, style: int) -> str:
        return self.STYLE_NAMES.get(style, "")

    def apply_colors(self) -> None:
        """Apply the definition's colours (re-called after a theme change).

        A theme-aware (built-in) definition leaves the colours to the theme
        that ``apply_theme_to_lexer`` already painted; only user-defined
        languages re-assert their own colours here.
        """
        if self.definition.theme_aware:
            return
        self.setColor(QColor(self.definition.keyword_color), STYLE_KEYWORD)
        self.setColor(QColor(self.definition.comment_color), STYLE_COMMENT)
        self.setColor(QColor(self.definition.string_color), STYLE_STRING)
        self.setColor(QColor(self.definition.field_color), STYLE_FIELD)
        self.setColor(QColor(self.definition.section_color), STYLE_SECTION)

    def styleText(self, start: int, end: int) -> None:  # noqa: N802 - Qt override
        editor = self.editor()
        if editor is None:
            return
        text = editor.text()
        segment = text[start:end]
        self.startStyling(start)
        for _offset, length, style in tokenize(segment, self.definition):
            self.setStyling(length, style)
