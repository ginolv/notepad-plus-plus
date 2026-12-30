"""Unit tests for the editor font model (T1)."""
from __future__ import annotations

from npp.core.fonts import (
    DEFAULT_FONT_FAMILY,
    DEFAULT_FONT_SIZE,
    EditorFont,
    FALLBACK_MONOSPACE_FAMILIES,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    is_monospace,
    monospace_names,
    normalize_font,
    pick_monospace,
)


def test_defaults() -> None:
    font = EditorFont()
    assert font.family == DEFAULT_FONT_FAMILY
    assert font.size == DEFAULT_FONT_SIZE
    assert font.fixed_pitch is True
    assert font == font.normalized()


def test_normalize_font_clamps_size() -> None:
    font = EditorFont("DejaVu Sans Mono", 999).normalized()
    assert font.size == MAX_FONT_SIZE
    font = EditorFont("", -3).normalized()
    assert font.size == MIN_FONT_SIZE
    assert font.family == DEFAULT_FONT_FAMILY


def test_normalize_font_accepts_mapping_and_none() -> None:
    assert normalize_font(None) == EditorFont()
    font = normalize_font({"family": "Consolas", "size": "14", "fixed_pitch": False})
    assert font.family == "Consolas"
    assert font.size == 14
    assert font.fixed_pitch is False
    assert normalize_font({"size": "junk"}).size == DEFAULT_FONT_SIZE


def test_is_monospace_case_insensitive() -> None:
    assert is_monospace("consolas", ["Consolas", "Courier New"]) is True
    assert is_monospace("  Fira Code ", ["fira code"]) is True
    assert is_monospace("Helvetica", ["Consolas"]) is False
    assert is_monospace("", ["Consolas"]) is False


def test_monospace_names_dedupes_and_sorts() -> None:
    names = monospace_names(["b", "A", "a", "B", "", "C"])
    assert names == ["A", "b", "C"]
    assert names[0] == "A" and names[1] == "b"


def test_pick_monospace_prefers_requested() -> None:
    assert pick_monospace("Consolas", ["Consolas", "DejaVu Sans Mono"]) == "Consolas"
    # case-insensitive requested match
    assert pick_monospace("consolas", ["Consolas"]) == "Consolas"


def test_pick_monospace_falls_back_to_preferred_list() -> None:
    # "Monospace" not present -> first FALLBACK that is available wins.
    assert pick_monospace("Nope", ["DejaVu Sans Mono", "Courier New"]) == "DejaVu Sans Mono"


def test_pick_monospace_last_resort() -> None:
    assert pick_monospace("Nope", []) == DEFAULT_FONT_FAMILY
    assert pick_monospace("Nope", ["Something Else"]) == "Something Else"


def test_fallback_list_is_populated() -> None:
    assert FALLBACK_MONOSPACE_FAMILIES
    assert "Monospace" in FALLBACK_MONOSPACE_FAMILIES
