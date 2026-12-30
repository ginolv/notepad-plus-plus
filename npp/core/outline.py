"""Outline extraction (core, platform-agnostic).

Builds a lightweight, hierarchical outline (a tree) of a document for the
dockable Outline panel (T19).  Markdown uses heading levels; source code uses
definitions (functions / methods / classes / structs / targets) nested by
indentation or brace depth.

The tree is intentionally heuristic rather than a full parser -- it reuses the
regex ``build_symbols`` index from :mod:`npp.core.symbols` and mirrors the
"outline / document structure" view of the C++ port.  No Qt imports, so the
whole module is unit-testable in isolation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .symbols import build_symbols

#: Languages whose nesting is driven by ``{``/``}`` braces rather than by
#: leading indentation.
_BRACE_LANGS = frozenset(
    {"c", "cpp", "h", "java", "javascript", "typescript", "json", "css", "html"}
)

#: Symbol kinds surfaced in the outline.  Noisy "variable" assignments are
#: dropped so the panel shows structure, not every ``x = ...``.
_STRUCTURAL_KINDS = frozenset(
    {"function", "method", "class", "struct", "namespace", "heading", "target"}
)

#: Markdown ATX heading: ``#{1,6} text  #`` (closing hashes are optional).
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


@dataclass
class OutlineNode:
    """A single entry in the outline tree.

    ``level`` is the nesting key used to build the tree: a heading's ATX level
    for Markdown, the leading-whitespace width (columns) or brace depth for
    source code.  It is *not* a normalised indent -- it is only meaningful
    relative to the other nodes.
    """

    name: str
    kind: str
    level: int
    line: int
    children: list["OutlineNode"] = field(default_factory=list)

    def walk(self):
        """Yield ``(node, depth)`` pairs in document order (depth 0 = root)."""
        stack = [(self, 0)]
        while stack:
            node, depth = stack.pop()
            yield node, depth
            for child in reversed(node.children):
                stack.append((child, depth + 1))


def _indent_columns(line: str) -> int:
    """Leading-whitespace width in columns (a tab counts as 4 columns)."""
    cols = 0
    for ch in line:
        if ch == " ":
            cols += 1
        elif ch == "\t":
            cols += 4
        else:
            break
    return cols


def _brace_depths(lines: list[str]) -> list[int]:
    """Per-line brace nesting depth (approximate; ignores strings/comments)."""
    depths: list[int] = []
    depth = 0
    for line in lines:
        depths.append(depth)
        depth += line.count("{") - line.count("}")
    return depths


def _markdown_items(text: str) -> list[tuple[str, str, int, int]]:
    """``(name, kind, level, line)`` for every ATX heading."""
    items: list[tuple[str, str, int, int]] = []
    for i, line in enumerate(text.splitlines()):
        match = _MD_HEADING.match(line)
        if match:
            items.append((match.group(2).strip(), "heading", len(match.group(1)), i))
    return items


def _source_items(text: str, language: str) -> list[tuple[str, str, int, int]]:
    """``(name, kind, level, line)`` for structural definitions."""
    symbols = build_symbols(text, language)
    if not symbols:
        return []
    lines = text.splitlines()
    brace = language.lower() in _BRACE_LANGS
    brace_depths = _brace_depths(lines) if brace else []
    items: list[tuple[str, str, int, int]] = []
    for symbol in symbols:
        if symbol.kind not in _STRUCTURAL_KINDS:
            continue
        line_no = symbol.line
        if brace:
            level = brace_depths[line_no] if 0 <= line_no < len(brace_depths) else 0
        else:
            raw = lines[line_no] if 0 <= line_no < len(lines) else ""
            # Raw leading-whitespace columns are used directly as the nesting
            # key: the tree builder only compares them, so this works for any
            # indentation width (2-space, 4-space, tabs) without normalising.
            level = _indent_columns(raw)
        items.append((symbol.name, symbol.kind, level, line_no))
    return items


def _build_tree(items: list[tuple[str, str, int, int]]) -> list[OutlineNode]:
    """Nest a flat ``(name, kind, level, line)`` list into a tree.

    Each node becomes a child of the nearest preceding node with a strictly
    smaller ``level``; nodes with no such ancestor become roots.  This is the
    standard "outline" algorithm and works identically for Markdown heading
    levels and for source indentation / brace depths.
    """
    roots: list[OutlineNode] = []
    stack: list[OutlineNode] = []
    for name, kind, level, line in items:
        node = OutlineNode(name, kind, level, line)
        while stack and stack[-1].level >= level:
            stack.pop()
        if stack:
            stack[-1].children.append(node)
        else:
            roots.append(node)
        stack.append(node)
    return roots


def build_outline(text: str, language: str) -> list[OutlineNode]:
    """Return the top-level outline nodes for ``text`` in ``language``.

    Markdown documents are structured by heading level; other languages by
    their structural definitions.  Unknown / plain languages yield an empty
    list (no symbols to show).
    """
    lang = language.lower()
    if lang == "markdown":
        items = _markdown_items(text)
    elif lang in ("plain text", "plaintext", "text", "txt", ""):
        return []
    else:
        items = _source_items(text, lang)
    return _build_tree(items)
