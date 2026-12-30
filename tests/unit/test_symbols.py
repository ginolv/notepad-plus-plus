"""Unit tests for the symbol index (M4)."""
from __future__ import annotations

from npp.core.symbols import (
    all_occurrences,
    build_symbols,
    definition_at,
    find_symbol,
    rename_symbol,
)


PY = "class Foo:\n    def bar(self):\n        return 1\n\nfoo = Foo()\nfoo.bar()\n"


def test_build_symbols_python() -> None:
    symbols = build_symbols(PY, "python")
    names = {(s.name, s.kind) for s in symbols}
    assert ("Foo", "class") in names
    assert ("bar", "function") in names
    assert ("foo", "variable") in names


def test_build_symbols_ordered_by_line() -> None:
    symbols = build_symbols(PY, "python")
    lines = [s.line for s in symbols]
    assert lines == sorted(lines)


def test_find_symbol_by_name() -> None:
    assert find_symbol(PY, "python", "bar").kind == "function"
    assert find_symbol(PY, "python", "nope") is None


def test_definition_at_jumps_to_def() -> None:
    # caret on the use of ``foo`` on line 5 -> definition on line 4
    symbol = definition_at(PY, "python", 5, 1)
    assert symbol is not None
    assert symbol.name == "foo"
    assert symbol.line == 4


def test_definition_at_on_definition_returns_it() -> None:
    symbol = definition_at(PY, "python", 0, 6)
    assert symbol is not None and symbol.name == "Foo"


def test_definition_at_no_identifier() -> None:
    # line 3 is the blank line, so there is no identifier under the caret
    assert definition_at(PY, "python", 3, 0) is None


def test_all_occurrences_whole_word() -> None:
    text = "cat scatter cat dog cat"
    ranges = all_occurrences(text, "python", 0, 1)
    assert len(ranges) == 3  # cat appears 3x, 'scatter' must not count


def test_rename_symbol_replaces_all_occurrences() -> None:
    text = "count = 1\nprint(count)\nprint(count + 1)\n"
    renamed = rename_symbol(text, "python", 0, 0, "total")
    assert renamed == "total = 1\nprint(total)\nprint(total + 1)\n"


def test_rename_symbol_noop_when_same_name() -> None:
    text = "count = 1\n"
    assert rename_symbol(text, "python", 0, 0, "count") == text


def test_generic_language_fallback() -> None:
    text = "function greet() { return 1; }\n"
    assert find_symbol(text, "c", "greet") is not None
