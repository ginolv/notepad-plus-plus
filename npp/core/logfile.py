"""Log-file lexing: fixed semantic colours for log levels (core).

A log line is tokenised into a leading timestamp, a log-level word (or one of
its synonyms) and the remainder.  Levels carry *fixed* semantic colours -- red
for errors, amber for warnings, green for success, blue for info, grey for
debug/trace -- so developers can spot faults at a glance regardless of the
active theme.  The UI layer wraps this in a :class:`~npp.ui.logfile_lexer.LogLexer`
which sets ``fixed_colors`` so a theme switch re-paints the paper but never the
level colours.

Style ids:

* ``STYLE_DEFAULT``   = 0
* ``STYLE_TIMESTAMP`` = 1
* ``STYLE_ERROR``     = 2  (red)
* ``STYLE_WARN``      = 3  (amber)
* ``STYLE_PASS``      = 4  (green)
* ``STYLE_INFO``      = 5  (blue)
* ``STYLE_DEBUG``     = 6  (grey)
* ``STYLE_TRACE``     = 7  (dim grey)
"""
from __future__ import annotations

import re

STYLE_DEFAULT = 0
STYLE_TIMESTAMP = 1
STYLE_ERROR = 2
STYLE_WARN = 3
STYLE_PASS = 4
STYLE_INFO = 5
STYLE_DEBUG = 6
STYLE_TRACE = 7

#: fixed semantic colours (readable on both light and dark papers).
ERROR_COLOR = 0xFF5555
WARN_COLOR = 0xFFB86C
PASS_COLOR = 0x50FA7B
INFO_COLOR = 0x8BE9FD
DEBUG_COLOR = 0xB0B0B0
TRACE_COLOR = 0x808080
TIMESTAMP_COLOR = 0xC586C0

#: ``(label, keywords, style)`` -- matched case-insensitively as whole words.
#: The first group that contains a keyword wins (``_LEVEL_MAP`` is built in
#: order, later groups override earlier ones only on an exact keyword clash,
#: which is avoided by construction).
LEVEL_GROUPS: tuple[tuple[str, tuple[str, ...], int], ...] = (
    (
        "error",
        ("ERROR", "FAIL", "FAILED", "FAILURE", "EXCEPTION", "FATAL",
         "CRITICAL", "SEVERE", "PANIC", "ABORT", "TRACEBACK"),
        STYLE_ERROR,
    ),
    ("warn", ("WARN", "WARNING"), STYLE_WARN),
    ("pass", ("SUCCEED", "SUCCEEDED", "SUCCESS", "PASS", "PASSED"), STYLE_PASS),
    ("info", ("INFO", "NOTICE"), STYLE_INFO),
    ("debug", ("DEBUG", "DBG"), STYLE_DEBUG),
    ("trace", ("TRACE", "VERBOSE"), STYLE_TRACE),
)

#: lowercased keyword -> style.
_LEVEL_MAP: dict[str, int] = {}
for _label, _keywords, _style in LEVEL_GROUPS:
    for _kw in _keywords:
        _LEVEL_MAP[_kw.lower()] = _style

#: timestamps: ``2026-12-29 17:16:56``, ``[2026-12-29 17:16:56]``,
#: ``2026/12/29 17:16:56.123``, ``17:16:56`` (ISO / slash / time-only).
_TIMESTAMP_RE = re.compile(
    r"(?:\[\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?\]"
    r"|\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?"
    r"|\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?)"
)


def tokenize_log(text: str) -> list[tuple[int, int, int]]:
    """Tokenise ``text`` into contiguous ``(start, length, style)`` spans.

    Adjacent spans of the same style are merged and the spans always cover the
    whole string (sum of lengths == ``len(text)``).  Timestamps are matched
    only at a word boundary (start of line or preceded by whitespace/punct)
    so a date inside an identifier is not mis-coloured.
    """
    spans: list[tuple[int, int, int]] = []
    n = len(text)

    def push(start: int, length: int, style: int) -> None:
        if length <= 0:
            return
        if spans and spans[-1][2] == style and spans[-1][0] + spans[-1][1] == start:
            s0, l0, st = spans[-1]
            spans[-1] = (s0, l0 + length, st)
        else:
            spans.append((start, length, style))

    i = 0
    while i < n:
        ch = text[i]
        if ch == "\n":
            push(i, 1, STYLE_DEFAULT)
            i += 1
            continue
        if ch in " \t":
            push(i, 1, STYLE_DEFAULT)
            i += 1
            continue
        at_boundary = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
        if at_boundary:
            m = _TIMESTAMP_RE.match(text, i)
            if m is not None and m.end() > i:
                push(i, m.end() - i, STYLE_TIMESTAMP)
                i = m.end()
                continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            push(i, j - i, _LEVEL_MAP.get(text[i:j].lower(), STYLE_DEFAULT))
            i = j
            continue
        push(i, 1, STYLE_DEFAULT)
        i += 1
    return spans
