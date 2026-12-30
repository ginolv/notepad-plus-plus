"""Unit tests for project root resolution (core.project)."""
from __future__ import annotations

import os

from npp.core.project import is_within, relative_to_root, resolve_project_root


def test_resolves_git_root_from_file(tmp_path):
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    f = root / "src" / "main.py"
    f.write_text("x = 1\n")
    assert resolve_project_root(str(f)) == root


def test_resolves_hg_and_svn(tmp_path):
    for marker in (".hg", ".svn"):
        root = tmp_path / marker[1:]
        (root / marker).mkdir(parents=True)
        f = root / "a.txt"
        f.write_text("hi\n")
        assert resolve_project_root(str(f)) == root


def test_none_when_no_marker(tmp_path):
    d = tmp_path / "norepo"
    d.mkdir()
    f = d / "x.txt"
    f.write_text("hi\n")
    assert resolve_project_root(str(f)) is None


def test_extra_marker_pyproject(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname='x'\n")
    f = root / "m.py"
    f.write_text("x=1\n")
    assert resolve_project_root(str(f)) == root


def test_include_extra_markers_can_be_disabled(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "Makefile").write_text("all:\n\ttrue\n")
    f = root / "m.py"
    f.write_text("x=1\n")
    assert resolve_project_root(str(f), include_extra_markers=True) == root
    assert resolve_project_root(str(f), include_extra_markers=False) is None


def test_is_within_and_relative():
    assert is_within("/repo", "/repo/src/a.py")
    assert not is_within("/repo", "/other/a.py")
    assert not is_within(None, "/a/b")
    assert relative_to_root("/repo", "/repo/src/a.py") == os.path.join("src", "a.py")
    assert relative_to_root(None, "/x") == "/x"
