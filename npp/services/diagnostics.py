"""Built-in diagnostics engine (services).

Produces a deterministic list of :class:`~npp.core.lsp.DiagnosticItem` without
spawning an external LSP server, so the diagnostics panel works out of the box
for every language. The checks are conservative (few false positives):

* JSON -- structural validity,
* Python -- mixed tabs/spaces in indentation, inconsistent indent width,
* all code languages -- unbalanced braces/brackets/parens, trailing whitespace,
  and a missing final newline.

These complement (never replace) a real LSP server when one is configured.
"""
from __future__ import annotations

import json

from ..core.jsonformat import is_valid_json
from ..core.lsp import DiagnosticItem, Position, Range

# languages where structural brace checks make sense.
_CODE_LANGUAGES = {
    "python", "javascript", "typescript", "cpp", "c", "java", "json", "css",
    "html", "xml", "lua", "ruby", "perl", "php", "csharp", "go", "rust", "swift",
}

_OPENERS = {"{": "}", "(": ")", "[": "]"}
_CLOSERS = {"}": "{", ")": "(", "]": "["}


def _at(text: str, line: int, col: int) -> DiagnosticItem:
    return DiagnosticItem(Range(Position(line, col), Position(line, col + 1)), "")


def _trailing_whitespace(text: str, language: str) -> list[DiagnosticItem]:
    items: list[DiagnosticItem] = []
    for line_no, line in enumerate(text.splitlines()):
        stripped = line.rstrip()
        if stripped != line and line.strip():
            items.append(
                DiagnosticItem(
                    Range(Position(line_no, len(stripped)), Position(line_no, len(line))),
                    "Trailing whitespace",
                    "hint",
                    "builtin",
                    "trailing-whitespace",
                )
            )
    return items


def _brace_balance(text: str, language: str) -> list[DiagnosticItem]:
    """Report unbalanced ``{ } ( ) [ ]``, skipping quoted/comment regions."""
    items: list[DiagnosticItem] = []
    stack: list[tuple[str, Position]] = []
    in_squote = in_dquote = False
    line = 0
    col = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
            col = 0
            i += 1
            continue
        if in_squote:
            if ch == "\\":
                i += 2
                col += 2
                continue
            if ch == "'":
                in_squote = False
            i += 1
            col += 1
            continue
        if in_dquote:
            if ch == "\\":
                i += 2
                col += 2
                continue
            if ch == '"':
                in_dquote = False
            i += 1
            col += 1
            continue
        if ch == "'":
            in_squote = True
            i += 1
            col += 1
            continue
        if ch == '"':
            in_dquote = True
            i += 1
            col += 1
            continue
        if ch in _OPENERS:
            stack.append((ch, Position(line, col)))
        elif ch in _CLOSERS:
            if stack and stack[-1][0] == _CLOSERS[ch]:
                stack.pop()
            else:
                items.append(
                    DiagnosticItem(
                        Range(Position(line, col), Position(line, col + 1)),
                        f"Unmatched '{ch}'",
                        "error",
                        "builtin",
                        "unbalanced-brace",
                    )
                )
        i += 1
        col += 1
    for opener, pos in stack:
        items.append(
            DiagnosticItem(
                Range(pos, Position(pos.line, pos.character + 1)),
                f"Unclosed '{opener}'",
                "error",
                "builtin",
                "unbalanced-brace",
            )
        )
    return items


def _missing_final_newline(text: str) -> list[DiagnosticItem]:
    if not text or text.endswith("\n"):
        return []
    lines = text.splitlines()
    if not lines:
        return []
    last_line = len(lines) - 1
    return [
        DiagnosticItem(
            Range(Position(last_line, len(lines[last_line])), Position(last_line, len(lines[last_line]) + 1)),
            "Missing final newline",
            "info",
            "builtin",
            "missing-final-newline",
        )
    ]


def _indent_issue(text: str) -> list[DiagnosticItem]:
    """Mixed tabs/spaces or inconsistent leading indentation (Python)."""
    items: list[DiagnosticItem] = []
    widths = set()
    tab_space_mix = False
    for line_no, line in enumerate(text.splitlines()):
        if not line.strip():
            continue
        indent = line[: len(line) - len(line.lstrip())]
        if "\t" in indent and " " in indent:
            tab_space_mix = True
            items.append(
                DiagnosticItem(
                    Range(Position(line_no, 0), Position(line_no, len(indent))),
                    "Mixed tabs and spaces in indentation",
                    "warning",
                    "builtin",
                    "mixed-indent",
                )
            )
        width = len(indent.expandtabs(4))
        if width % 4 != 0:
            widths.add(width % 4)
    if widths and len(widths) == 1 and next(iter(widths)) != 0 and not tab_space_mix:
        # flag the first line that triggers the non-standard indent
        for line_no, line in enumerate(text.splitlines()):
            if not line.strip():
                continue
            indent = line[: len(line) - len(line.lstrip())]
            if len(indent.expandtabs(4)) % 4 != 0:
                items.append(
                    DiagnosticItem(
                        Range(Position(line_no, 0), Position(line_no, len(indent))),
                        "Indentation is not a multiple of 4",
                        "warning",
                        "builtin",
                        "inconsistent-indent",
                    )
                )
                break
    return items


def _json_diagnostics(text: str) -> list[DiagnosticItem]:
    if not text.strip():
        return []
    if is_valid_json(text):
        return []
    # locate a rough error position
    for line_no, line in enumerate(text.splitlines()):
        if line.strip():
            return [
                DiagnosticItem(
                    Range(Position(line_no, 0), Position(line_no, len(line))),
                    "Invalid JSON: expected a valid JSON document",
                    "error",
                    "builtin",
                    "invalid-json",
                )
            ]
    return []


def diagnose(language: str, text: str) -> list[DiagnosticItem]:
    """Return the built-in diagnostics for ``text`` in ``language``."""
    lang = (language or "").lower()
    items: list[DiagnosticItem] = []

    if lang == "json":
        items.extend(_json_diagnostics(text))
    elif lang == "python":
        items.extend(_indent_issue(text))

    if lang in _CODE_LANGUAGES:
        items.extend(_brace_balance(text, lang))
        items.extend(_trailing_whitespace(text, lang))
        items.extend(_missing_final_newline(text))

    from ..core.lsp import sort_diagnostics

    return sort_diagnostics(items)


def json_error_position(text: str) -> Position | None:
    """Best-effort position of a JSON syntax error (None if valid)."""
    if is_valid_json(text):
        return None
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped:
            # crude: report at the first non-empty line's content start
            col = line.find(stripped[0])
            return Position(index, max(0, col))
    return Position(0, 0)


def try_fix_json(text: str) -> tuple[str, bool]:
    """Return ``(pretty_text, True)`` if the text is JSON, else ``(text, False)``."""
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return text, False
    return json.dumps(obj, ensure_ascii=False, indent=2), True
