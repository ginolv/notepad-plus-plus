"""Directory tree model (core, platform-agnostic).

Feeds the file-browser panel: build a tree of :class:`TreeNode` from a root
directory, sort it (directories first, case-insensitive names) and filter it by
a name query. The module is pure (no ``Path`` I/O beyond ``os.scandir``) so it
can be driven by an injected directory listing in tests.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path


@dataclass
class TreeNode:
    """A node of the file browser tree."""

    name: str
    path: str
    is_dir: bool = False
    children: list["TreeNode"] = field(default_factory=list)

    def iter_files(self):
        """Yield every file node below this node (depth first)."""
        if not self.is_dir:
            yield self
            return
        for child in self.children:
            yield from child.iter_files()


#: names never shown in the browser (VCS internals, caches, thumbnails).
DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset({
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "node_modules",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "Thumbs.db",
})


def is_ignored(name: str, is_dir: bool, include_hidden: bool) -> bool:
    """Default ignore rules for the browser."""
    if not include_hidden and name.startswith("."):
        return True
    return is_dir and name in DEFAULT_IGNORED_DIRS


def _ignore(name: str, is_dir: bool, include_hidden: bool, ignored_dirs) -> bool:
    if not include_hidden and name.startswith("."):
        return True
    return is_dir and name in ignored_dirs


def matches_filter(name: str, query: str) -> bool:
    """Case-insensitive filter for the browser.

    A query containing glob characters (``*``/``?``/``[``) is treated as a
    ``fnmatch`` pattern; otherwise it is a substring match. An empty query
    matches everything.
    """
    query = (query or "").strip()
    if not query:
        return True
    if any(ch in query for ch in "*?["):
        return fnmatchcase(name.lower(), query.lower())
    return query.lower() in name.lower()


def build_tree(
    root: str | Path,
    *,
    include_hidden: bool = False,
    max_depth: int | None = 3,
    ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS,
    listdir=None,
) -> TreeNode:
    """Build the tree under ``root`` (lazily deep when ``max_depth`` allows)."""
    root = str(root)
    scan = listdir or os.scandir

    def _rec(path: str, depth: int) -> TreeNode:
        node = TreeNode(name=os.path.basename(path) or path, path=path, is_dir=True)
        if depth is not None and max_depth is not None and depth >= max_depth:
            return node
        try:
            entries = list(scan(path))
        except (OSError, FileNotFoundError):
            return node
        for entry in sorted(entries, key=lambda e: (not e.is_dir(), e.name.lower())):
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                is_dir = False
            name = entry.name
            if _ignore(name, is_dir, include_hidden, ignored_dirs):
                continue
            node.children.append(
                _rec(entry.path, depth + 1) if is_dir
                else TreeNode(name=name, path=entry.path, is_dir=False)
            )
        return node

    return _rec(root, 0)


def filter_tree(node: TreeNode, query: str) -> TreeNode:
    """Return a copy of ``node`` keeping only branches matching ``query``.

    Parent directories are kept (with a placeholder name) so the surviving
    paths remain navigable.
    """
    if not (query or "").strip():
        return _copy(node)
    kept = _copy(node)
    _prune(kept, query)
    return kept


def _copy(node: TreeNode) -> TreeNode:
    return TreeNode(node.name, node.path, node.is_dir, [_copy(c) for c in node.children])


def _prune(node: TreeNode, query: str) -> bool:
    """Keep children matching ``query`` (or containing a matching descendant)."""
    if not node.is_dir:
        return matches_filter(node.name, query)
    survivors = [_prune(child, query) for child in node.children]
    node.children = [child for child, kept in zip(node.children, survivors) if kept]
    return node.children != [] or matches_filter(node.name, query)


def sort_tree(node: TreeNode) -> TreeNode:
    """Sort children: directories first, then files, case-insensitive names."""
    if node.children:
        node.children.sort(key=lambda c: (not c.is_dir, c.name.lower(), c.name))
        for child in node.children:
            sort_tree(child)
    return node


def collect_paths(node: TreeNode) -> list[str]:
    """All descendant paths (files included)."""
    out = [node.path]
    for child in node.children:
        out.extend(collect_paths(child))
    return out


def find_node(node: TreeNode, path: str) -> TreeNode | None:
    """Depth-first search for the node whose path equals ``path``."""
    if node.path == str(path):
        return node
    for child in node.children:
        found = find_node(child, path)
        if found is not None:
            return found
    return None
