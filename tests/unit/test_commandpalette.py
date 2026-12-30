"""Unit tests for the command palette model (core.commandpalette)."""
from __future__ import annotations

from npp.core.commandpalette import Command, filter_commands, fuzzy_score, matches


def _cmd(cid, title, category="", shortcut=""):
    return Command(id=cid, title=title, category=category, shortcut=shortcut)


def test_fuzzy_score_zero_on_no_match():
    assert fuzzy_score("zzz", "hello") == 0.0


def test_fuzzy_score_positive_on_subsequence():
    assert fuzzy_score("gtod", "Go to Definition") > 0.0


def test_fuzzy_score_prefers_consecutive():
    # consecutive match beats scattered
    assert fuzzy_score("def", "def foo") > fuzzy_score("dfe", "def foo")


def test_matches_empty_query():
    assert matches("", _cmd("x", "New File"))


def test_filter_commands_empty_query_sorted():
    cmds = [_cmd("b", "Bravo", "Edit"), _cmd("a", "Alpha", "Edit")]
    out = filter_commands(cmds, "")
    assert [c.id for c in out] == ["a", "b"]


def test_filter_commands_subsequence():
    cmds = [
        _cmd("gd", "Go to Definition", "Navigate"),
        _cmd("fn", "Find Next", "Search"),
        _cmd("sr", "Search in Files", "Search"),
    ]
    out = filter_commands(cmds, "gtod")
    assert out and out[0].id == "gd"


def test_filter_commands_category_match():
    cmds = [_cmd("x", "Do a Thing", "Git")]
    out = filter_commands(cmds, "git")
    assert out and out[0].id == "x"
