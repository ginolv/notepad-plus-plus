"""Unit tests for multi-cursor helpers (core.multicursor)."""
from __future__ import annotations

from npp.core.multicursor import (
    Cursor,
    CursorSet,
    Selection,
    add_cursor_above_positions,
    add_cursor_below_positions,
    replace_selections,
)


def test_cursor_set_dedup_and_order():
    s = CursorSet([Cursor(2, 0), Cursor(1, 5), Cursor(2, 0), Cursor(0, 9)])
    assert [c for c in s] == [Cursor(0, 9), Cursor(1, 5), Cursor(2, 0)]
    assert len(s) == 3


def test_add_cursor_below_clamps():
    text = "line1\nline2\nline3"  # 3 lines
    out = add_cursor_below_positions(text, [Cursor(0, 2), Cursor(2, 4)])
    assert out == [Cursor(1, 2), Cursor(2, 4)]  # last line stays (clamped)


def test_add_cursor_above():
    text = "a\nb\nc"
    out = add_cursor_above_positions(text, [Cursor(0, 1), Cursor(2, 0)])
    assert out == [Cursor(0, 1), Cursor(1, 0)]


def test_replace_selections_descending():
    text = "hello world"
    out = replace_selections(text, [Selection(0, 5), Selection(6, 11)], "X")
    assert out == "X X"


def test_replace_selections_out_of_order():
    text = "abc"
    out = replace_selections(text, [Selection(1, 2), Selection(0, 1)], "_")
    assert out == "__c"


def test_replace_selections_clamps():
    text = "short"
    out = replace_selections(text, [Selection(10, 20)], "!")  # out of bounds
    assert out == "short"  # clamped to empty range -> unchanged content
