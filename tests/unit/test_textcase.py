"""Unit tests for text case conversions (P0-2, checklist C1-C11)."""
from __future__ import annotations

import random

from npp.core.textcase import (
    to_invert,
    to_lower,
    to_proper,
    to_random_case,
    to_sentence,
    to_upper,
)


def test_upper_lower() -> None:
    assert to_upper("foo Bar") == "FOO BAR"          # C1
    assert to_lower("foo Bar") == "foo bar"          # C2


def test_proper_force() -> None:
    assert to_proper("hello world") == "Hello World"          # C3
    assert to_proper("foo-bar baz") == "Foo-Bar Baz"          # C4
    assert to_proper("") == ""                                 # C11


def test_proper_blend() -> None:
    assert to_proper("hELLO wORLD", blend=True) == "HELLO WORLD"   # C5
    assert to_proper("hELLO wORLD", blend=False) == "Hello World"


def test_sentence_force() -> None:
    assert to_sentence("hello. world! again") == "Hello. World! Again"  # C6
    assert to_sentence("a\nb") == "A\nB"                                # C8


def test_sentence_blend() -> None:
    assert to_sentence("hello. wORLD", blend=True) == "Hello. WORLD"    # C7


def test_sentence_decimal_is_not_boundary() -> None:
    assert to_sentence("pi is 3.14 now") == "Pi is 3.14 now"


def test_invert_case() -> None:
    assert to_invert("AbC") == "aBc"                                   # C9


def test_random_case_deterministic() -> None:
    text = "abcdef ABC123"
    a = to_random_case(text, rng=random.Random(7))                     # C10
    b = to_random_case(text, rng=random.Random(7))
    assert a == b
    assert a.lower() == text.lower()
    assert len(a) == len(text)
    # non-letters untouched
    assert [c for c in a if not c.isalpha()] == [c for c in text if not c.isalpha()]
