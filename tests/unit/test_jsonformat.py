"""Unit tests for the JSON formatter."""
from __future__ import annotations

from npp.core.jsonformat import is_valid_json, pretty_print_json


def test_pretty_print_valid_json() -> None:
    text, ok = pretty_print_json('{"a":1,"b":[1,2]}')
    assert ok is True
    assert text.count("\n") >= 2
    assert '"a": 1' in text


def test_pretty_print_preserves_unicode() -> None:
    text, ok = pretty_print_json('{"k":"\u4e2d\u6587"}')
    assert ok is True
    assert "\u4e2d\u6587" in text
    assert "\\u4e2d" not in text


def test_pretty_print_invalid_falls_back() -> None:
    text, ok = pretty_print_json("{ not json }")
    assert ok is False
    assert "not json" in text


def test_is_valid_json() -> None:
    assert is_valid_json('[1,2]') is True
    assert is_valid_json('{oops') is False
