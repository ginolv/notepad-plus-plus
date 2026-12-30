"""LogLexer: fixed-colour log-level highlighting (UI layer).

Wraps :func:`npp.core.logfile.tokenize_log` in a ``QsciLexerCustom``.  The
``fixed_colors`` class attribute tells
:func:`npp.ui.theme.apply_theme_to_lexer` to keep the semantic level colours
across a theme switch -- only the paper follows the theme background, so the
red/amber/green level colours stay legible on any skin.
"""
from __future__ import annotations

from npp.core.logfile import (
    DEBUG_COLOR,
    ERROR_COLOR,
    INFO_COLOR,
    PASS_COLOR,
    STYLE_DEBUG,
    STYLE_DEFAULT,
    STYLE_ERROR,
    STYLE_INFO,
    STYLE_PASS,
    STYLE_TIMESTAMP,
    STYLE_TRACE,
    STYLE_WARN,
    TIMESTAMP_COLOR,
    TRACE_COLOR,
    WARN_COLOR,
    tokenize_log,
)
from npp.qt import QColor, QsciLexerCustom


class LogLexer(QsciLexerCustom):
    """Highlights log files by level with fixed semantic colours."""

    #: ``apply_theme_to_lexer`` preserves our colours (paper still re-themes).
    fixed_colors = True

    STYLE_NAMES = {
        STYLE_DEFAULT: "Default",
        STYLE_TIMESTAMP: "Timestamp",
        STYLE_ERROR: "Error level",
        STYLE_WARN: "Warning level",
        STYLE_PASS: "Pass level",
        STYLE_INFO: "Info level",
        STYLE_DEBUG: "Debug level",
        STYLE_TRACE: "Trace level",
    }

    COLORS = {
        STYLE_TIMESTAMP: TIMESTAMP_COLOR,
        STYLE_ERROR: ERROR_COLOR,
        STYLE_WARN: WARN_COLOR,
        STYLE_PASS: PASS_COLOR,
        STYLE_INFO: INFO_COLOR,
        STYLE_DEBUG: DEBUG_COLOR,
        STYLE_TRACE: TRACE_COLOR,
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDefaultColor(QColor("#1A1A1A"))
        self.setDefaultPaper(QColor("#FFFFFF"))
        self.apply_colors()

    def language(self) -> str:
        return "Log file"

    def description(self, style: int) -> str:
        return self.STYLE_NAMES.get(style, "")

    def apply_colors(self) -> None:
        """Set the fixed semantic colours (re-applied after a theme switch)."""
        for style, rgb in self.COLORS.items():
            self.setColor(QColor(rgb), style)

    def styleText(self, start: int, end: int) -> None:  # noqa: N802 - Qt override
        editor = self.editor()
        if editor is None:
            return
        text = editor.text()
        segment = text[start:end]
        self.startStyling(start)
        for _offset, length, style in tokenize_log(segment):
            self.setStyling(length, style)
