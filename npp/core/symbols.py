"""Symbol index (core, platform-agnostic).

A lightweight, regex-based outline of the definitions in a document, used by
the built-in language engine to answer hover, go-to-definition, document
symbols and rename requests without an external LSP server.

The index is intentionally simple and language-aware rather than a full parser;
it mirrors the heuristic level of the C++ port's "symbol table" and is fully
unit-testable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .lsp import Position, Range, SymbolInfo, identifier_at, line_of, offset_to_position

#: language id -> list of (regex, kind). Each regex must have one named group
#: ``name`` for the symbol identifier.
_DEFINITIONS: dict[str, list[tuple[re.Pattern, str]]] = {
    "python": [
        (re.compile(r"^\s*def\s+([A-Za-z_]\w*)\s*\(", re.M), "function"),
        (re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*[\(:]", re.M), "class"),
        (re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*[^=]", re.M), "variable"),
    ],
    "javascript": [
        (re.compile(r"^\s*(?:function|const|let|var)\s+([A-Za-z_$]\w*)\s*(?:=|\(|:)", re.M), "function"),
        (re.compile(r"^\s*class\s+([A-Za-z_$]\w*)", re.M), "class"),
    ],
    "typescript": [
        (re.compile(r"^\s*(?:function|const|let|var)\s+([A-Za-z_$]\w*)\s*(?:=|\(|:|<)", re.M), "function"),
        (re.compile(r"^\s*class\s+([A-Za-z_$]\w*)", re.M), "class"),
    ],
    "cpp": [
        (re.compile(r"^\s*(?:[A-Za-z_]\w*\s+)+(?:\w+\s*\()", re.M), "function"),
        (re.compile(r"^\s*class\s+([A-Za-z_]\w*)", re.M), "class"),
        (re.compile(r"^\s*(?:int|void|char|double|float|bool|auto)\s+([A-Za-z_]\w*)\s*\(", re.M), "function"),
    ],
    "java": [
        (re.compile(r"^\s*(?:public|private|protected|static)?\s*(?:[\w<>,\[\] ]+\s+)?([A-Za-z_]\w*)\s*\(", re.M), "method"),
        (re.compile(r"^\s*class\s+([A-Za-z_]\w*)", re.M), "class"),
    ],
    "ruby": [
        (re.compile(r"^\s*def\s+([A-Za-z_]\w*)", re.M), "method"),
        (re.compile(r"^\s*class\s+([A-Za-z_]\w*)", re.M), "class"),
    ],
    "perl": [
        (re.compile(r"^\s*sub\s+([A-Za-z_]\w*)", re.M), "function"),
    ],
    "lua": [
        (re.compile(r"^\s*function\s+([A-Za-z_]\w*)", re.M), "function"),
    ],
    "bash": [
        (re.compile(r"^\s*([A-Za-z_]\w*)\s*\(\s*\)\s*\{", re.M), "function"),
    ],
    "shell": [
        (re.compile(r"^\s*([A-Za-z_]\w*)\s*\(\s*\)\s*\{", re.M), "function"),
    ],
    "makefile": [
        (re.compile(r"^([A-Za-z_][\w.\-]*)\s*:", re.M), "target"),
    ],
    "markdown": [
        (re.compile(r"^#{1,6}\s+(.+)$", re.M), "heading"),
    ],
}

#: fallback used for any language not listed above.
_GENERIC: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^\s*(?:def|function|func|sub|class|struct)\s+([A-Za-z_]\w*)", re.M), "function"),
    (re.compile(r"^\s*(?:class|struct)\s+([A-Za-z_]\w*)", re.M), "class"),
]


@dataclass(frozen=True)
class Symbol:
    """A definition found in the document (name + location + kind)."""

    name: str
    kind: str
    range: Range
    line: int


def _patterns(language: str) -> list[tuple[re.Pattern, str]]:
    return _DEFINITIONS.get(language.lower(), _GENERIC)


def build_symbols(text: str, language: str) -> list[Symbol]:
    """Collect every definition in ``text`` for ``language``."""
    symbols: list[Symbol] = []
    for pattern, kind in _patterns(language):
        for match in pattern.finditer(text):
            try:
                name = match.group("name") if "name" in match.groupdict() else match.group(1)
            except (IndexError, KeyError):
                continue
            start = match.start(1)
            end = match.end(1)
            symbols.append(
                Symbol(
                    name,
                    kind,
                    Range(offset_to_position(text, start), offset_to_position(text, end)),
                    offset_to_position(text, start).line,
                )
            )
    # stable, deduplicated by (name, kind, line)
    seen = set()
    ordered: list[Symbol] = []
    for symbol in symbols:
        key = (symbol.name, symbol.kind, symbol.line)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(symbol)
    ordered.sort(key=lambda s: (s.line, s.range.start.character))
    return ordered


def find_symbol(text: str, language: str, name: str) -> Symbol | None:
    """First definition of ``name`` in ``text``."""
    for symbol in build_symbols(text, language):
        if symbol.name == name:
            return symbol
    return None


def definition_at(text: str, language: str, line: int, col: int) -> Symbol | None:
    """Resolve the definition of the identifier under ``(line, col)``.

    A candidate is acceptable if it is a definition of the same identifier that
    appears on an earlier line (or an earlier column on the same line). If the
    caret is already on the definition itself, that definition is returned.
    """
    name = identifier_at(text, line, col)
    if not name:
        return None
    candidates = [s for s in build_symbols(text, language) if s.name == name]
    if not candidates:
        return None
    # prefer a definition strictly before the caret
    for symbol in candidates:
        if symbol.line < line or (symbol.line == line and symbol.range.start.character < col):
            return symbol
    # otherwise the earliest definition (or the caret one)
    return candidates[0]


def all_occurrences(text: str, language: str, line: int, col: int) -> list[Range]:
    """Ranges of every occurrence of the identifier under the caret.

    Used for rename (and Find References). Whole-word, case-sensitive.
    """
    name = identifier_at(text, line, col)
    if not name:
        return []
    import re as _re

    pattern = _re.compile(r"\b" + _re.escape(name) + r"\b")
    ranges: list[Range] = []
    for match in pattern.finditer(text):
        ranges.append(Range(offset_to_position(text, match.start()), offset_to_position(text, match.end())))
    return ranges


def rename_symbol(text: str, language: str, line: int, col: int, new_name: str) -> str:
    """Rename the identifier under ``(line, col)`` throughout ``text``."""
    name = identifier_at(text, line, col)
    if not name or not new_name or new_name == name:
        return text
    import re as _re

    return _re.sub(r"\b" + _re.escape(name) + r"\b", lambda _m: new_name, text)


def container_of(symbol: Symbol, symbols: list[Symbol]) -> str:
    """Best-effort enclosing container (e.g. class name) for a symbol."""
    for parent in symbols:
        if parent is symbol:
            continue
        if (
            parent.kind in ("class", "struct", "namespace")
            and parent.range.start.line <= symbol.line
            and parent.range.end.line >= symbol.line
        ):
            return parent.name
    return ""
