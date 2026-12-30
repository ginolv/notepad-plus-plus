"""Unit tests for line operations (P0-1, P0-3, P0-4 core checklist cases)."""
from __future__ import annotations

import random

from npp.core.lineops import (
    DEFAULT_COMMENT_TOKEN,
    comment_token,
    duplicate_lines,
    insert_blank_line,
    join_lines,
    move_lines_down,
    move_lines_up,
    remove_any_duplicates,
    remove_consecutive_duplicates,
    remove_empty_lines,
    sort_lines,
    split_lines_at_column,
    toggle_line_comment,
    transpose_lines,
)


# ------------------------------------------------------------ P0-1 line edits
def test_duplicate_current_line() -> None:
    assert duplicate_lines("a\nb\nc", 1, 1) == "a\nb\nb\nc"          # L1


def test_duplicate_multi_line_selection() -> None:
    assert duplicate_lines("a\nb\nc", 0, 1) == "a\nb\na\nb\nc"       # L2


def test_move_lines_up() -> None:
    text, start, end = move_lines_up("a\nb\nc", 1, 1)                # L3
    assert text == "b\na\nc"
    assert (start, end) == (0, 0)


def test_move_lines_up_first_line_is_noop() -> None:
    text, start, end = move_lines_up("a\nb\nc", 0, 0)                # L4
    assert text == "a\nb\nc"
    assert (start, end) == (0, 0)


def test_move_lines_down() -> None:
    text, start, end = move_lines_down("a\nb\nc", 0, 0)              # L5
    assert text == "b\na\nc"
    assert (start, end) == (1, 1)


def test_move_lines_down_last_line_is_noop() -> None:
    text, start, end = move_lines_down("a\nb\nc", 2, 2)              # L6
    assert text == "a\nb\nc"
    assert (start, end) == (2, 2)


def test_move_multi_line_block_down() -> None:
    text, start, end = move_lines_down("a\nb\nc", 0, 1)              # L7
    assert text == "c\na\nb"
    assert (start, end) == (1, 2)


def test_split_lines_at_column() -> None:
    assert split_lines_at_column("abcdef", 0, 0, 3) == "abc\ndef"   # L8
    assert split_lines_at_column("ab", 0, 0, 5) == "ab"             # L9


def test_split_multiple_lines() -> None:
    assert split_lines_at_column("abcd\nefgh", 0, 1, 2) == "ab\ncd\nef\ngh"  # L10


def test_join_lines_inserts_space_between_words() -> None:
    assert join_lines("foo\nbar\nbaz", 0, 1) == "foo bar\nbaz"       # L11


def test_join_lines_no_extra_space_when_whitespace_present() -> None:
    assert join_lines("foo \n bar", 0, 1) == "foo  bar"             # L12


def test_join_single_line_is_noop() -> None:
    assert join_lines("foo\nbar", 0, 0) == "foo\nbar"               # L13


def test_transpose_middle_line() -> None:
    assert transpose_lines("a\nb\nc", 1) == "a\nc\nb"               # L14


def test_transpose_last_line_swaps_with_previous() -> None:
    assert transpose_lines("a\nb", 1) == "b\na"                    # L15


def test_transpose_single_line_doc_is_noop() -> None:
    assert transpose_lines("a", 0) == "a"                         # L16


# --------------------------------------------------------- P0-3 sort/dedup
def test_sort_lexicographic() -> None:
    assert sort_lines("b\na\nc", 0, 2, order="lex") == "a\nb\nc"   # S1
    assert sort_lines("b\na\nc", 0, 2, order="lex", reverse=True) == "c\nb\na"  # S2


def test_sort_case_insensitive() -> None:
    assert sort_lines("b\nA\nc", 0, 2, order="lex_ci") == "A\nb\nc"  # S3


def test_sort_integer() -> None:
    assert sort_lines("10\n2\n1", 0, 2, order="integer") == "1\n2\n10"  # S4
    assert sort_lines("10\n2\n1", 0, 2, order="integer", reverse=True) == "10\n2\n1"  # S5


def test_sort_length() -> None:
    assert sort_lines("ccc\na\nbb", 0, 2, order="length") == "a\nbb\nccc"  # S6
    assert sort_lines("ccc\na\nbb", 0, 2, order="length", reverse=True) == "ccc\nbb\na"  # S7


def test_sort_reverse_order() -> None:
    assert sort_lines("a\nb\nc", 0, 2, order="reverse") == "c\nb\na"  # S8


def test_sort_random_preserves_multiset() -> None:
    out = sort_lines("a\nb\nc\nd", 0, 3, order="random", rng=random.Random(3))  # S9
    assert sorted(out.split("\n")) == ["a", "b", "c", "d"]


def test_sort_respects_line_range() -> None:
    assert sort_lines("z\na\nc\nb", 1, 3, order="lex") == "z\na\nb\nc"  # S10


def test_remove_consecutive_duplicates() -> None:
    assert remove_consecutive_duplicates("a\na\nb\na", 0, 3) == "a\nb\na"  # S11


def test_remove_any_duplicates() -> None:
    assert remove_any_duplicates("a\nb\na\nb", 0, 3) == "a\nb"     # S12


def test_remove_empty_lines_only_empty() -> None:
    assert remove_empty_lines("a\n\nb\n  \n", 0, 4, remove_blank=False) == "a\nb\n  "  # S13


def test_remove_empty_lines_including_blank() -> None:
    assert remove_empty_lines("a\n\nb\n  \n", 0, 4, remove_blank=True) == "a\nb"  # S14


def test_insert_blank_line_above_and_below() -> None:
    assert insert_blank_line("a\nb", 1, above=True) == "a\n\nb"    # S15
    assert insert_blank_line("a\nb", 0, above=False) == "a\n\nb"   # S16


# ------------------------------------------------------------ P0-4 comments
def test_toggle_comment_add_remove_python() -> None:
    assert toggle_line_comment("x = 1", 0, 0, "#") == "# x = 1"     # B1
    assert toggle_line_comment("# x = 1", 0, 0, "#") == "x = 1"     # B2


def test_toggle_comment_keeps_indent() -> None:
    assert toggle_line_comment("  x", 0, 0, "#") == "  # x"         # B3


def test_toggle_comment_multi_line_add() -> None:
    assert toggle_line_comment("a\nb", 0, 1, "#") == "# a\n# b"     # B4


def test_toggle_comment_multi_line_remove() -> None:
    assert toggle_line_comment("# a\n# b", 0, 1, "#") == "a\nb"     # B5


def test_toggle_comment_mixed_adds_to_all() -> None:
    assert toggle_line_comment("# a\nb", 0, 1, "#") == "# a\n# b"   # B6


def test_toggle_comment_skips_blank_lines() -> None:
    assert toggle_line_comment("\nx", 0, 1, "#") == "\n# x"         # B7


def test_comment_token_mapping() -> None:
    assert comment_token("python") == "#"                          # B8
    assert comment_token("cpp") == "//"
    assert comment_token("javascript") == "//"
    assert comment_token("lua") == "--"
    assert comment_token("sql") == "--"
    assert comment_token("ini") == ";"
    assert comment_token("ruby") == "#"
    assert comment_token("bash") == "#"


def test_comment_token_unknown_default() -> None:
    assert comment_token("nosuchlang") == DEFAULT_COMMENT_TOKEN     # B9
