"""Vue single-file-component classifier (P2-5): template/script/style styles.

``npp.core.vue_sfc`` is a pure (Qt-free) classifier so the three block kinds of
a ``.vue`` file -- ``<template>`` (HTML), ``<script>`` (JavaScript) and
``<style>`` (CSS) -- can be unit-tested without a widget.  QScintilla's HTML
lexer embeds JavaScript but has no CSS styles, so a ``<style>`` block used to
render monochrome; ``VueSfcLexer`` wraps this classifier to fix that.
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

SAMPLE = (
    '<template>\n'
    '<div :class="card" class="c">Hi &amp;</div>\n'
    '</template>\n'
    '<script>\n'
    '// a comment\n'
    'export default {\n'
    '  data() { return { n: 42, ok: true }; }\n'
    '}\n'
    '</script>\n'
    '<style>\n'
    '.card { color: red; margin: 0 10px; }\n'
    '@media (max-width: 600px) { .card { display: none !important; } }\n'
    '</style>\n'
)


def _spans(text: str):
    """A mapping from token text to the styles assigned to it."""
    result: dict[str, int] = {}
    for start, length, style in classify(text):
        token = text[start:start + length]
        result[token] = style
    return result


def test_classify_is_contiguous_and_covers_whole_text() -> None:
    for text in (SAMPLE, "", "plain text", "<script></script>"):
        spans = classify(text)
        pos = 0
        for start, length, _style in spans:
            assert start == pos, f"gap at {pos}->{start}"
            pos += length
        assert pos == len(text), "spans must cover the whole text"


def test_template_block_styles() -> None:
    styles = _spans(SAMPLE)
    assert styles["<div"] == STYLE_TAG
    assert styles["</div"] == STYLE_TAG
    assert styles["class"] == STYLE_ATTRIBUTE
    # the quoted value of an attribute is a string ('.card' in <style> later
    # re-uses the bare word 'card', so assert the quoted form instead).
    assert styles['"card"'] == STYLE_STRING
    assert styles["&amp;"] == STYLE_CONSTANT


def test_script_block_styles() -> None:
    styles = _spans(SAMPLE)
    assert styles["// a comment"] == STYLE_COMMENT
    assert styles["export"] == STYLE_KEYWORD
    assert styles["default"] == STYLE_KEYWORD
    assert styles["return"] == STYLE_KEYWORD
    assert styles["42"] == STYLE_NUMBER
    assert styles["true"] == STYLE_CONSTANT


def test_style_block_styles() -> None:
    styles = _spans(SAMPLE)
    # the leading '.' of a class selector merges into the surrounding default
    # span; the word after it is what carries the selector style.
    assert styles["card"] == STYLE_SELECTOR
    assert styles["color"] == STYLE_PROPERTY
    assert styles["margin"] == STYLE_PROPERTY
    assert styles["red"] == STYLE_VALUE
    assert styles["10px"] == STYLE_VALUE
    assert styles["@media"] == STYLE_CONSTANT
    assert styles["!important"] == STYLE_CONSTANT


def test_style_block_is_not_monochrome() -> None:
    """The regression: a <style> block must not collapse onto one style."""
    block = SAMPLE[SAMPLE.index("<style>"):SAMPLE.index("</style>")]
    span_styles = {style for _s, _l, style in classify(block) if style != STYLE_DEFAULT}
    assert len(span_styles) >= 4, "CSS block should use several distinct styles"


def test_non_sfc_text_stays_default() -> None:
    styles = _spans("no tags here")
    assert styles["no tags here"] == STYLE_DEFAULT
