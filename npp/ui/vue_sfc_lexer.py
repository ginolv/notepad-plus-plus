"""VueSfcLexer: a QsciLexerCustom for Vue single-file components (P2-5, UI).

A ``.vue`` SFC packs three languages into one file -- ``<template>`` (HTML),
``<script>`` (JavaScript) and ``<style>`` (CSS).  QScintilla's HTML lexer only
embeds JavaScript (no CSS), and its ``styleText`` is a C++ method that a Python
subclass cannot override, so subclassing ``QsciLexerHTML`` cannot highlight
``<style>``.  This lexer is therefore built on ``QsciLexerCustom`` (the only
QScintilla lexer that dispatches ``styleText`` to a Python override) and is
driven by the pure :mod:`npp.core.vue_sfc` classifier.

The style descriptions intentionally mirror the theme roles so
``apply_theme_to_lexer`` paints them through ``_STRUCTURED_OVERRIDES`` (see
``npp/ui/theme.py``).  No ``apply_colors()`` is defined on purpose: the theme
must own the colours, so ``set_theme`` does not clobber them with hard-coded
defaults (unlike ``UdlLexer``, which keeps its definition's own colours).
"""
from __future__ import annotations

from npp.core.vue_sfc import (
    STYLE_ATTRIBUTE,
    STYLE_COMMENT,
    STYLE_CONSTANT,
    STYLE_DEFAULT,
    STYLE_KEYWORD,
    STYLE_NUMBER,
    STYLE_PROPERTY,
    STYLE_SELECTOR,
    STYLE_STRING,
    STYLE_TAG,
    STYLE_VALUE,
    classify,
)
from npp.qt import QColor, QsciLexerCustom


class VueSfcLexer(QsciLexerCustom):
    """Highlights the template/script/style blocks of a Vue SFC."""

    STYLE_NAMES = {
        STYLE_DEFAULT: "Default",
        STYLE_TAG: "Tag",
        STYLE_ATTRIBUTE: "Attribute",
        STYLE_STRING: "String",
        STYLE_COMMENT: "Comment",
        STYLE_KEYWORD: "Keyword",
        STYLE_NUMBER: "Number",
        STYLE_SELECTOR: "CSS selector",
        STYLE_PROPERTY: "CSS property",
        STYLE_VALUE: "CSS value",
        STYLE_CONSTANT: "Constant",
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDefaultColor(QColor("#1A1A1A"))
        self.setDefaultPaper(QColor("#FFFFFF"))

    def language(self) -> str:
        return "Vue"

    def description(self, style: int) -> str:
        return self.STYLE_NAMES.get(style, "")

    def styleText(self, start: int, end: int) -> None:  # noqa: N802 - Qt override
        editor = self.editor()
        if editor is None:
            return
        # classify() needs the whole document: a <style> block may begin well
        # before the requested [start, end) window, so slicing here would miss
        # it.  The spans are contiguous, so clamping each one to the window
        # reproduces exactly [start, end).
        text = editor.text()
        self.startStyling(start)
        for pos, length, style in classify(text):
            s = max(pos, start)
            e = min(pos + length, end)
            if e > s:
                self.setStyling(e - s, style)
