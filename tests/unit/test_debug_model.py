"""Unit tests for the breakpoint store and watch helpers (core/debug_model.py)."""
from __future__ import annotations

from npp.core.debug_model import BreakpointStore, add_unique, remove_value


def test_toggle_adds_then_removes():
    store = BreakpointStore()
    assert store.toggle("/a.c", 5) is True
    assert store.is_set("/a.c", 5)
    assert store.toggle("/a.c", 5) is False
    assert not store.is_set("/a.c", 5)


def test_toggle_rejects_non_positive_line():
    store = BreakpointStore()
    assert store.toggle("/a.c", 0) is False
    assert store.toggle("/a.c", -3) is False
    assert store.is_empty()


def test_add_remove_clear():
    store = BreakpointStore()
    store.add("/a.c", 3)
    store.add("/a.c", 9)
    assert store.lines_for("/a.c") == {3, 9}
    store.remove("/a.c", 3)
    assert store.lines_for("/a.c") == {9}
    store.clear()
    assert store.is_empty()


def test_remove_unknown_path_is_noop():
    store = BreakpointStore()
    store.remove("/nope", 1)  # no exception
    store.remove_path("/nope")
    assert store.is_empty()


def test_lines_for_returns_copy():
    store = BreakpointStore()
    store.add("/a.c", 4)
    lines = store.lines_for("/a.c")
    lines.add(99)
    assert store.lines_for("/a.c") == {4}


def test_all_is_deterministically_sorted():
    store = BreakpointStore()
    store.add("/b.c", 9)
    store.add("/a.c", 5)
    store.add("/a.c", 2)
    store.add("", 1)
    assert store.all() == [("", 1), ("/a.c", 2), ("/a.c", 5), ("/b.c", 9)]


def test_applied_locations_skip_unsaved():
    store = BreakpointStore()
    store.add("", 3)
    store.add("/a.c", 5)
    assert store.applied_locations() == [("/a.c", 5)]


def test_remove_path():
    store = BreakpointStore()
    store.add("/a.c", 1)
    store.add("/b.c", 2)
    store.remove_path("/a.c")
    assert store.all() == [("/b.c", 2)]


def test_len():
    store = BreakpointStore()
    store.add("/a.c", 1)
    store.add("/a.c", 2)
    store.add("/b.c", 3)
    assert len(store) == 3


def test_add_unique_and_remove_value():
    items: list[str] = []
    assert add_unique(items, "x") is True
    assert add_unique(items, "x") is False
    assert add_unique(items, "y") is True
    assert items == ["x", "y"]
    assert remove_value(items, "x") is True
    assert items == ["y"]
    assert remove_value(items, "missing") is False
