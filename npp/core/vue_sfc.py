"""Vue single-file-component classifier (P2-5, core).

QScintilla's HTML lexer embeds JavaScript inside ``<script>`` but has **no**
CSS styles, so a Vue ``<style>`` block would render monochrome.  A Vue SFC is
three languages in one file, so this module classifies the ``<template>``
(HTML), ``<script>`` (JavaScript) and ``<style>`` (CSS) blocks with a single
pure scanner; ``npp/ui/vue_sfc_lexer.py`` wraps it in a ``QsciLexerCustom``.

Style ids are shared with the theme layer (see ``_STRUCTURED_OVERRIDES``):

* ``STYLE_DEFAULT``   = 0   default
* ``STYLE_TAG``       = 1   markup tags (``<div>``)
* ``STYLE_ATTRIBUTE`` = 2   attribute names / CSS property names
* ``STYLE_STRING``    = 3   quoted strings
* ``STYLE_COMMENT``   = 4   comments (``<!-- -->``, ``//``, ``/* */``)
* ``STYLE_KEYWORD``   = 5   JS / language keywords
* ``STYLE_NUMBER``    = 6   numeric literals
* ``STYLE_SELECTOR``  = 7   CSS selectors
* ``STYLE_PROPERTY``  = 8   CSS property names
* ``STYLE_VALUE``     = 9   CSS values / HTML attribute values
* ``STYLE_CONSTANT``  = 10  constants (``@media``, ``true``/``false``/``null``,
                            ``!important``, ``&entity;``)
"""
from __future__ import annotations

STYLE_DEFAULT = 0
STYLE_TAG = 1
STYLE_ATTRIBUTE = 2
STYLE_STRING = 3
STYLE_COMMENT = 4
STYLE_KEYWORD = 5
STYLE_NUMBER = 6
STYLE_SELECTOR = 7
STYLE_PROPERTY = 8
STYLE_VALUE = 9
STYLE_CONSTANT = 10

#: the three SFC block kinds we recognise.
_BLOCK_KINDS = ("template", "script", "style")

#: JavaScript keywords (ES2017+, matching the QScintilla JS lexer's set).
_JS_KEYWORDS = frozenset(
    """break case catch class const continue debugger default delete do else
    export extends finally for function if import in instanceof let new
    return super switch this throw try typeof var void while with yield
    async await of static get set implements interface private protected
    public enum""".split()
)

#: JS literals that read as constants (VSCode paints them `constant`).
_JS_CONSTANTS = frozenset(("true", "false", "null", "undefined", "NaN", "Infinity"))


def _push(spans: list, start: int, length: int, style: int) -> None:
    if length <= 0:
        return
    if spans and spans[-1][2] == style and spans[-1][0] + spans[-1][1] == start:
        s0, l0, st = spans[-1]
        spans[-1] = (s0, l0 + length, st)
    else:
        spans.append((start, length, style))


def _word_span(text: str, i: int, n: int) -> int:
    """End index of a ``[A-Za-z0-9_-]`` word starting at ``i``."""
    j = i + 1
    while j < n and (text[j].isalnum() or text[j] in "_-"):
        j += 1
    return j


def _find_blocks(text: str) -> list[tuple[str, int, int]]:
    """Return ``(kind, content_start, content_end)`` for each SFC block.

    Blocks are matched by their opening ``<kind ...>`` and closing
    ``</kind>`` tags; content excludes the tags.  Unclosed blocks run to the
    end of the file.  Nesting is not tracked (SFC blocks do not nest).
    """
    blocks: list[tuple[str, int, int]] = []
    pos = 0
    n = len(text)
    while pos < n:
        best: tuple[int, str] | None = None
        for kind in _BLOCK_KINDS:
            idx = text.find(f"<{kind}", pos)
            if idx >= 0 and (best is None or idx < best[0]):
                best = (idx, kind)
        if best is None:
            break
        idx, kind = best
        gt = text.find(">", idx)
        if gt < 0:
            break
        end = text.find(f"</{kind}", gt + 1)
        if end < 0:
            end = n
        blocks.append((kind, gt + 1, end))
        pos = max(end + 1, idx + 1)
    return blocks


def _scan_html(text: str, start: int, end: int, spans: list) -> None:
    """Classify a ``<template>`` region (HTML subset)."""
    i = start
    n = end
    while i < n:
        if text.startswith("<!--", i):
            j = text.find("-->", i + 4)
            j = n if j < 0 else j + 3
            _push(spans, i, j - i, STYLE_COMMENT)
            i = j
            continue
        if text[i] == "<":
            j = i + 1
            if j < n and text[j] == "/":
                k = _word_span(text, j + 1, n)
                _push(spans, i, k - i, STYLE_TAG)
                i = k
                continue
            # a tag / doctype / declaration
            k = j
            while k < n and text[k] not in "> \t\n":
                k += 1
            if k > j:
                _push(spans, i, k - i, STYLE_TAG)
                i = k
                continue
            _push(spans, i, 1, STYLE_DEFAULT)
            i += 1
            continue
        if text[i] in "'\"":
            j = _scan_string(text, i, n)
            _push(spans, i, j - i, STYLE_STRING)
            i = j
            continue
        if text[i] == "&":
            j = text.find(";", i)
            if 0 <= j < i + 10:
                _push(spans, i, j - i + 1, STYLE_CONSTANT)
                i = j + 1
                continue
        # attribute names: word followed by '=' (or inside a tag)
        if text[i].isalpha() or text[i] in "_-":
            j = _word_span(text, i, n)
            k = j
            while k < n and text[k] in " \t":
                k += 1
            if k < n and text[k] == "=":
                _push(spans, i, j - i, STYLE_ATTRIBUTE)
                i = j
                continue
        _push(spans, i, 1, STYLE_DEFAULT)
        i += 1


def _scan_string(text: str, i: int, n: int) -> int:
    """End index of a quoted string starting at ``i`` (includes the quote)."""
    quote = text[i]
    j = i + 1
    while j < n:
        c = text[j]
        if c == "\\" and j + 1 < n:
            j += 2
            continue
        if c == quote:
            return j + 1
        if c == "\n" and quote != "`":
            return j
        j += 1
    return n


def _scan_js(text: str, start: int, end: int, spans: list) -> None:
    """Classify a ``<script>`` region (JavaScript subset)."""
    i = start
    n = end
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            _push(spans, i, j - i, STYLE_COMMENT)
            i = j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            _push(spans, i, j - i, STYLE_COMMENT)
            i = j
            continue
        if text[i] in "'\"`":
            j = _scan_string(text, i, n)
            _push(spans, i, j - i, STYLE_STRING)
            i = j
            continue
        if text[i].isdigit():
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "._"):
                j += 1
            _push(spans, i, j - i, STYLE_NUMBER)
            i = j
            continue
        if text[i].isalpha() or text[i] in "_$":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_$"):
                j += 1
            word = text[i:j]
            if word in _JS_CONSTANTS:
                style = STYLE_CONSTANT
            elif word in _JS_KEYWORDS:
                style = STYLE_KEYWORD
            else:
                style = STYLE_DEFAULT
            _push(spans, i, j - i, style)
            i = j
            continue
        _push(spans, i, 1, STYLE_DEFAULT)
        i += 1


def _scan_css(text: str, start: int, end: int, spans: list) -> None:
    """Classify a ``<style>`` region (CSS subset).

    A small state machine tracks whether we are inside a declaration's value
    (between ``:`` and ``;``/``{``/``}``).  Without it a bare word value such
    as ``red`` in ``color: red`` would be misread as a selector, because a word
    is only a property when it is followed by ``:``.
    """
    i = start
    n = end
    in_value = False
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            _push(spans, i, j - i, STYLE_COMMENT)
            i = j
            continue
        if text[i] in "'\"":
            j = _scan_string(text, i, n)
            _push(spans, i, j - i, STYLE_STRING)
            i = j
            continue
        if text[i] == "@":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_-"):
                j += 1
            _push(spans, i, j - i, STYLE_CONSTANT)
            i = j
            continue
        if text[i] == "!":
            # '!important' reads as a constant; any other '!' is default.
            if text[i:i + 10].lower() == "!important":
                _push(spans, i, 10, STYLE_CONSTANT)
                i += 10
                continue
            _push(spans, i, 1, STYLE_DEFAULT)
            i += 1
            continue
        if text[i] in ";{}":
            in_value = False
            _push(spans, i, 1, STYLE_DEFAULT)
            i += 1
            continue
        if text[i].isdigit():
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in ".%#"):
                j += 1
            _push(spans, i, j - i, STYLE_VALUE)
            i = j
            continue
        if text[i] == "#":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_-"):
                j += 1
            _push(spans, i, j - i, STYLE_VALUE)
            i = j
            continue
        if text[i].isalpha() or text[i] in "_-":
            j = _word_span(text, i, n)
            word = text[i:j]
            if word.lower() == "important":
                _push(spans, i, j - i, STYLE_CONSTANT)
                i = j
                continue
            if in_value:
                _push(spans, i, j - i, STYLE_VALUE)
                i = j
                continue
            # property when followed (after spaces) by ':' -> enter value mode.
            k = j
            while k < n and text[k] in " \t":
                k += 1
            if k < n and text[k] == ":":
                _push(spans, i, j - i, STYLE_PROPERTY)
                in_value = True
            else:
                _push(spans, i, j - i, STYLE_SELECTOR)
            i = j
            continue
        _push(spans, i, 1, STYLE_DEFAULT)
        i += 1


def classify(text: str) -> list[tuple[int, int, int]]:
    """Classify ``text`` into contiguous ``(start, length, style)`` spans.

    Spans always cover the whole string (sum of lengths == ``len(text)``).
    Only the three SFC blocks are scanned; gaps between them stay default.
    """
    n = len(text)
    if not n:
        return []
    raw: list[tuple[int, int, int]] = []
    for kind, start, end in _find_blocks(text):
        scanner = {"template": _scan_html, "script": _scan_js, "style": _scan_css}[kind]
        scanner(text, start, end, raw)
    # Block spans never overlap (blocks are disjoint); sort by start, then
    # build a contiguous cover, filling gaps with default.
    raw.sort(key=lambda s: s[0])
    out: list[tuple[int, int, int]] = []
    cursor = 0
    for start, length, style in raw:
        s = max(start, cursor)
        e = min(start + length, n)
        if e <= s:
            continue
        if s > cursor:
            _push(out, cursor, s - cursor, STYLE_DEFAULT)
        _push(out, s, e - s, style)
        cursor = e
    if cursor < n:
        _push(out, cursor, n - cursor, STYLE_DEFAULT)
    return out
