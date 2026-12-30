"""Unit tests for the M6 skin v1 importer."""
from __future__ import annotations

import json
from pathlib import Path

from npp.core.skin_import import (
    export_skin,
    load_skin,
    parse_hex_color,
    skin_v1_to_theme,
)
from npp.core.theme import is_readable, light_theme


def test_parse_hex_color_valid() -> None:
    assert parse_hex_color("#FF0000", 0) == 0xFF0000
    assert parse_hex_color("00FF00", 0) == 0x00FF00
    assert parse_hex_color("#1E1E1E", 0) == 0x1E1E1E


def test_parse_hex_color_invalid_falls_back() -> None:
    assert parse_hex_color("red", 0x123456) == 0x123456
    assert parse_hex_color("#FF00", 0x123456) == 0x123456
    assert parse_hex_color("#GGGGGG", 0x123456) == 0x123456
    assert parse_hex_color(None, 0x123456) == 0x123456
    assert parse_hex_color(12345, 0x123456) == 0x123456


def test_skin_v1_document_to_theme() -> None:
    doc = {
        "formatVersion": 1,
        "metadata": {"id": "custom.dark", "name": "My Dark"},
        "appChrome": {
            "windowBackground": "#2D2D30",
            "windowForeground": "#F1F1F1",
            "accent": "#007ACC",
        },
        "editor": {
            "background": "#1E1E1E",
            "foreground": "#D4D4D4",
            "comment": "#6A9955",
            "keyword": "#569CD6",
            "number": "#B5CEA8",
            "stringColor": "#CE9178",
            "operatorColor": "#D4D4D4",
        },
        "dialogs": {},
    }
    theme = skin_v1_to_theme(doc)
    assert theme.id == "custom.dark"
    assert theme.background == 0x1E1E1E
    assert theme.keyword == 0x569CD6
    assert theme.windowBackground == 0x2D2D30
    assert theme.accent == 0x007ACC
    assert is_readable(theme.foreground, theme.background)


def test_section_keys_beat_flat_keys() -> None:
    doc = {
        "background": "#111111",
        "editor": {"background": "#222222"},
        "appChrome": {"windowBackground": "#333333"},
    }
    theme = skin_v1_to_theme(doc)
    assert theme.background == 0x222222
    assert theme.windowBackground == 0x333333


def test_flat_legacy_keys_supported() -> None:
    doc = {
        "background": "#FFFFFF",
        "foreground": "#111111",
        "keyword": "#0000FF",
        "stringColor": "#A31515",
    }
    theme = skin_v1_to_theme(doc)
    assert theme.background == 0xFFFFFF
    assert theme.keyword == 0x0000FF
    assert theme.string == 0xA31515


def test_missing_values_fall_back_to_defaults() -> None:
    theme = skin_v1_to_theme({})
    default = light_theme()
    assert theme.background == default.background
    assert theme.keyword == default.keyword
    assert theme.id == default.id


def test_non_dict_input_returns_default() -> None:
    theme = skin_v1_to_theme("nonsense")
    assert theme.id == "builtin.light"


def test_export_round_trip() -> None:
    source = skin_v1_to_theme(
        {
            "metadata": {"id": "roundtrip", "name": "Round Trip"},
            "editor": {
                "background": "#101010",
                "foreground": "#E0E0E0",
                "comment": "#80A080",
            },
            "appChrome": {"windowBackground": "#202020", "accent": "#4FA3FF"},
        }
    )
    doc = export_skin(source, name="Round Trip")
    assert doc["formatVersion"] == 1
    assert doc["metadata"]["id"] == "roundtrip"
    restored = skin_v1_to_theme(doc)
    assert restored.background == source.background
    assert restored.comment == source.comment
    assert restored.accent == source.accent


def test_load_skin_from_disk(tmp_path: Path) -> None:
    p = tmp_path / "dark.json"
    p.write_text(
        json.dumps(
            {
                "metadata": {"id": "file.dark", "name": "File Dark"},
                "editor": {"background": "#15181E", "foreground": "#DDE3EE"},
            }
        )
    )
    theme = load_skin(p)
    assert theme.id == "file.dark"
    assert theme.background == 0x15181E


def test_load_skin_corrupt_raises(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text("{ nope")
    try:
        load_skin(p)
    except ValueError as exc:
        assert "invalid skin file" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError for corrupt skin file")