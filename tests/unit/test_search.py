"""Unit tests for the search engine."""
from __future__ import annotations

from npp.core.search import (
    SearchOptions,
    count_occurrences,
    find_all,
    replace_all,
)


def test_find_all_plain() -> None:
    matches = find_all("hello world hello", "hello")
    assert len(matches) == 2
    assert matches[0].start == 0
    assert matches[1].start == 12


def test_find_all_case_insensitive_by_default() -> None:
    assert len(find_all("Hello HELLO hello", "hello")) == 3


def test_find_all_match_case() -> None:
    assert len(find_all("Hello HELLO hello", "hello", SearchOptions(match_case=True))) == 1


def test_find_all_whole_word() -> None:
    text = "cat scatter catalog cat"
    assert len(find_all(text, "cat", SearchOptions(whole_word=True))) == 2
    assert len(find_all(text, "cat")) == 4


def test_find_all_regex() -> None:
    matches = find_all("a1 b2 c3", r"\d", SearchOptions(regex=True))
    assert len(matches) == 3
    assert [m.text for m in matches] == ["1", "2", "3"]


def test_find_all_empty_needle() -> None:
    assert find_all("abc", "") == []


def test_count_occurrences() -> None:
    assert count_occurrences("a.a.a", "a") == 3


def test_replace_all_plain() -> None:
    text, count = replace_all("cat dog cat", "cat", "fox")
    assert count == 2
    assert text == "fox dog fox"


def test_replace_all_regex_group() -> None:
    text, count = replace_all("a1 b2", r"(\w)(\d)", r"\2\1", SearchOptions(regex=True))
    assert count == 2
    assert text == "1a 2b"


def test_replace_all_match_case() -> None:
    text, count = replace_all("Foo FOO foo", "foo", "bar", SearchOptions(match_case=True))
    assert count == 1
    assert text == "Foo FOO bar"


def test_replace_all_empty_needle_noop() -> None:
    text, count = replace_all("abc", "", "x")
    assert count == 0
    assert text == "abc"
