"""Unit tests for the file browser tree model (core.filetree)."""
from __future__ import annotations

from npp.core.filetree import (
    TreeNode,
    build_tree,
    collect_paths,
    filter_tree,
    find_node,
    matches_filter,
    sort_tree,
)


def _make_node(name, path, is_dir=False, children=None):
    return TreeNode(name=name, path=path, is_dir=is_dir, children=children or [])


def test_build_tree_sorts_dirs_first(tmp_path):
    (tmp_path / "zdir").mkdir()
    (tmp_path / "adir").mkdir()
    (tmp_path / "b.txt").write_text("b")
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / ".hidden").write_text("h")
    root = build_tree(tmp_path)
    names = [c.name for c in root.children]
    assert names == ["adir", "zdir", "a.txt", "b.txt"]  # dirs first, alpha
    assert ".hidden" not in names


def test_build_tree_include_hidden(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".env").write_text("x")
    root = build_tree(tmp_path, include_hidden=True)
    names = [c.name for c in root.children]
    assert ".env" in names


def test_build_tree_ignores_vcs_and_caches(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "ok.txt").write_text("x")
    root = build_tree(tmp_path, include_hidden=True)
    names = [c.name for c in root.children]
    assert ".git" not in names
    assert "__pycache__" not in names
    assert "ok.txt" in names


def test_build_tree_respects_max_depth(tmp_path):
    (tmp_path / "a" / "b" / "c").mkdir(parents=True)
    (tmp_path / "a" / "b" / "c" / "deep.txt").write_text("x")
    root = build_tree(tmp_path, max_depth=2)
    a = find_node(root, str(tmp_path / "a"))
    assert a is not None
    b = find_node(root, str(tmp_path / "a" / "b"))
    assert b is not None
    c = find_node(root, str(tmp_path / "a" / "b" / "c"))
    assert c is None  # beyond max_depth


def test_filter_tree_keeps_paths(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("x")
    (tmp_path / "src" / "other.py").write_text("x")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "main.md").write_text("x")
    root = build_tree(tmp_path)
    filtered = filter_tree(root, "main")
    assert "main.py" in [c.name for c in find_node(filtered, str(tmp_path / "src")).children]
    assert "other.py" not in [c.name for c in find_node(filtered, str(tmp_path / "src")).children]


def test_matches_filter_empty_query():
    assert matches_filter("anything", "")
    assert matches_filter("anything", "   ")
    assert matches_filter("Main.py", "*.py")
    assert matches_filter("main.py", "MAIN.*")
    assert not matches_filter("x.py", "*.md")


def test_collect_paths_and_find():
    root = _make_node("root", "/r", True, children=[
        _make_node("a", "/r/a", True, children=[_make_node("f", "/r/a/f")]),
        _make_node("b", "/r/b"),
    ])
    assert collect_paths(root) == ["/r", "/r/a", "/r/a/f", "/r/b"]
    assert find_node(root, "/r/a/f").name == "f"
    assert find_node(root, "/nope") is None


def test_sort_tree_dirs_first():
    root = _make_node("r", "/r", True, children=[
        _make_node("b", "/r/b"),
        _make_node("a", "/r/a"),
        _make_node("d", "/r/d", True),
        _make_node("c", "/r/c", True),
    ])
    sort_tree(root)
    assert [c.name for c in root.children] == ["c", "d", "a", "b"]
