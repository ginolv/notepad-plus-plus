"""Unit tests for the snippet engine (M3)."""
from __future__ import annotations

from npp.core.snippet import (
    BUILTIN_SNIPPETS,
    build_snippet,
    default_variables,
    expand_variables,
)


def test_expand_variables_braced() -> None:
    assert expand_variables("${NAME}!", {"NAME": "hi"}) == "hi!"


def test_expand_variables_bare() -> None:
    assert expand_variables("$YEAR", {"YEAR": "2026"}) == "2026"


def test_expand_variables_missing_kept_as_name() -> None:
    assert expand_variables("${NOPE}", {}) == "NOPE"


def test_expand_variables_escaped_dollar() -> None:
    assert expand_variables(r"\$5", {}) == "$5"


def test_build_snippet_plain_text() -> None:
    snippet = build_snippet("hello")
    assert snippet.text == "hello"
    assert snippet.tab_stops == []
    assert snippet.final_cursor == -1


def test_build_snippet_tab_stop_with_selection() -> None:
    snippet = build_snippet("def ${1:name}():\n    pass\n    $0")
    assert snippet.text == "def name():\n    pass\n    "
    assert len(snippet.tab_stops) == 1
    stop = snippet.tab_stops[0]
    assert stop.index == 1
    assert snippet.text[stop.start : stop.end] == "name"
    assert snippet.final_cursor > stop.end


def test_build_snippet_variable_inside_default() -> None:
    snippet = build_snippet(
        "def ${1:$TM_FILENAME_BASE}(): pass", {"TM_FILENAME_BASE": "run"}
    )
    assert snippet.text == "def run(): pass"


def test_build_snippet_literal_dollar() -> None:
    snippet = build_snippet(r"price: \$100")
    assert snippet.text == "price: $100"


def test_default_variables_populated() -> None:
    variables = default_variables(filename="/tmp/dir/script.py")
    assert variables["TM_FILENAME"] == "script.py"
    assert variables["TM_FILENAME_BASE"] == "script"
    assert variables["TM_DIRECTORY"] == "/tmp/dir"
    assert len(variables["CURRENT_YEAR"]) == 4
    assert variables["TM_LINE_NUMBER"] == "1"


def test_builtin_snippets_are_parseable() -> None:
    assert BUILTIN_SNIPPETS, "at least one built-in snippet must exist"
    for name, raw in BUILTIN_SNIPPETS.items():
        snippet = build_snippet(raw)
        assert snippet.text, name
        assert snippet.text != raw or not snippet.tab_stops, name
