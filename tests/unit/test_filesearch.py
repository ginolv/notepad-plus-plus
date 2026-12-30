"""Unit tests for recursive file searching."""
from __future__ import annotations

from npp.core.filesearch import find_in_files, matches_include, search_file_with_positions
from npp.core.search import SearchOptions


def _write(tmp_path, name: str, content: str) -> str:
    target = tmp_path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return str(target)


def test_find_in_files_recurses(tmp_path) -> None:
    _write(tmp_path, "a.txt", "alpha beta\n")
    _write(tmp_path, "sub/b.txt", "gamma alpha\n")
    matches = find_in_files(str(tmp_path), "alpha")
    assert len(matches) == 2
    assert sorted(os.path.basename(m.path) for m in matches) == ["a.txt", "b.txt"]


import os  # noqa: E402


def test_find_in_files_line_and_column(tmp_path) -> None:
    _write(tmp_path, "x.txt", "one\ntwo alpha\nthree\n")
    matches = find_in_files(str(tmp_path), "alpha")
    assert len(matches) == 1
    assert matches[0].line_one_based == 2
    assert matches[0].col_one_based == 5  # 0-based col 4 ("two alpha": a is the 5th char)


def test_find_in_files_include_filter(tmp_path) -> None:
    _write(tmp_path, "a.txt", "needle here\n")
    _write(tmp_path, "b.md", "needle here\n")
    matches = find_in_files(str(tmp_path), "needle", include_patterns=["*.txt"])
    assert len(matches) == 1
    assert matches[0].path.endswith("a.txt")


def test_find_in_files_match_case(tmp_path) -> None:
    _write(tmp_path, "a.txt", "Hello hello HELLO\n")
    assert len(find_in_files(str(tmp_path), "hello")) == 3
    assert len(find_in_files(str(tmp_path), "hello", SearchOptions(match_case=True))) == 1


def test_search_file_with_positions(tmp_path) -> None:
    path = _write(tmp_path, "y.txt", "abc def abc\n")
    positions = search_file_with_positions(path, "abc")
    assert [(l, c) for l, c, _ in positions] == [(0, 0), (0, 8)]


def test_matches_include_case_insensitive() -> None:
    assert matches_include("A.B.C", ["*.b.*"]) is True
    assert matches_include("a.b.c", ["*.x"]) is False
