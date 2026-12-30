"""Unit tests for token-highlight colour helpers (T2)."""
from __future__ import annotations

from npp.core.highlight import (
    COLOR_MAX,
    COLOR_MIN,
    PRESET_HIGHLIGHT_COLORS,
    color_to_hex,
    distance,
    hex_to_color,
    is_color,
    most_distant_color,
    next_preset_color,
    normalize_color,
)


def test_is_color_bounds() -> None:
    assert is_color(0) is True
    assert is_color(0xFFFFFF) is True
    assert is_color(0x1000000) is False
    assert is_color(-1) is False
    assert is_color(True) is False  # bools are not colours
    assert is_color("0xFF0000") is False


def test_normalize_color() -> None:
    assert normalize_color(0xFF0000) == 0xFF0000
    assert normalize_color(99999999, 0x123456) == 0x123456
    assert normalize_color("junk", 0x00FF00) == 0x00FF00
    assert normalize_color(None) is None


def test_color_to_hex() -> None:
    assert color_to_hex(0x00AABB) == "#00AABB"
    assert color_to_hex(0xFFFFFF) == "#FFFFFF"
    assert color_to_hex("bad") == ""


def test_hex_to_color() -> None:
    assert hex_to_color("#FF0000") == 0xFF0000
    assert hex_to_color("00FF00") == 0x00FF00
    assert hex_to_color("0x0000FF") == 0x0000FF
    assert hex_to_color("#abc") == 0xAABBCC  # 3-digit expands
    assert hex_to_color("#GGGGGG") is None
    assert hex_to_color("") is None
    assert hex_to_color(None) is None


def test_distance() -> None:
    assert distance(0x000000, 0xFFFFFF) > 400
    assert distance(0xFF0000, 0xFF0000) == 0.0
    assert distance("bad", 0) == 0.0


def test_next_preset_color_cycles() -> None:
    assert next_preset_color(0) == PRESET_HIGHLIGHT_COLORS[0]
    assert next_preset_color(1) == PRESET_HIGHLIGHT_COLORS[1]
    assert next_preset_color(-1) == PRESET_HIGHLIGHT_COLORS[-1]
    assert next_preset_color(len(PRESET_HIGHLIGHT_COLORS)) == PRESET_HIGHLIGHT_COLORS[0]


def test_most_distant_color_avoids_exclusions() -> None:
    chosen = most_distant_color([0x000000, 0xFFFFFF], [0x000000])
    assert chosen == 0xFFFFFF
    assert most_distant_color([], [0x000000]) == PRESET_HIGHLIGHT_COLORS[0]
