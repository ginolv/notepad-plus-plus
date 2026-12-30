"""Unit tests for the built-in diagnostics engine (M4)."""
from __future__ import annotations

from npp.services.diagnostics import diagnose, json_error_position, try_fix_json


def _codes(items) -> list[str]:
    return sorted(d.code for d in items)


def test_clean_python_has_no_diagnostics() -> None:
    assert diagnose("python", "def f():\n    return 1\n") == []


def test_valid_json_has_no_diagnostics() -> None:
    assert diagnose("json", '{"a": 1}\n') == []


def test_invalid_json_reported() -> None:
    assert "invalid-json" in _codes(diagnose("json", '{"a": 1,}\n'))


def test_unbalanced_brace_reported() -> None:
    items = diagnose("python", "def f():\n    return (1\n")
    assert "unbalanced-brace" in _codes(items)


def test_braces_inside_strings_ignored() -> None:
    # '{' and '}' inside a literal must not count as unbalanced
    assert diagnose("python", 'def f():\n    return "{ }"\n') == []


def test_trailing_whitespace_reported() -> None:
    assert "trailing-whitespace" in _codes(diagnose("python", "x = 1   \n"))


def test_missing_final_newline_reported() -> None:
    assert "missing-final-newline" in _codes(diagnose("python", "x = 1"))


def test_mixed_indent_reported() -> None:
    items = diagnose("python", "if True:\n\t    pass\n")
    assert "mixed-indent" in _codes(items)


def test_inconsistent_indent_reported() -> None:
    items = diagnose("python", "def f():\n   return 1\n")
    assert "inconsistent-indent" in _codes(items)


def test_non_code_language_is_ignored() -> None:
    # 'normal text' has no structural rules at all
    assert diagnose("plain text", "anything { goes\nhere\n") == []


def test_diagnostics_sorted_by_severity() -> None:
    items = diagnose("python", "def f():\n    return (1\n")
    severities = [d.severity for d in items]
    assert severities == sorted(severities, key={"error": 0, "warning": 1, "info": 2, "hint": 3}.get)


def test_json_error_position() -> None:
    assert json_error_position('{"a": 1}\n') is None
    assert json_error_position('{"a": 1,}\n').line == 0


def test_try_fix_json() -> None:
    text, ok = try_fix_json('{"a":1,"b":[1,2]}')
    assert ok
    assert '"a": 1' in text and "  " in text
    assert try_fix_json("{not json}")[1] is False
