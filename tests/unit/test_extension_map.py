"""Syntax extension compatibility list (extension -> language mapping).

A user-editable list persists in ``AppSettings.extension_language_map``
(defaults to the built-in map: yaml/yml -> yaml, log -> logfile, ...).  The
core detector and the UI lexer registry honour it; once the user configures a
list it is *authoritative* (an extension absent from it falls back to plain
text), and an empty list recovers the built-ins.
"""
from __future__ import annotations

import pytest
from PyQt6.Qsci import QsciLexerCPP

from npp.core.languagedetect import (
    detect_by_extension,
    set_extension_overrides,
    system_extension_map,
)
from npp.core.settings import AppSettings
from npp.ui.editor import LexerRegistry
from npp.ui.preferences_dialog import PreferencesDialog


@pytest.fixture(autouse=True)
def _reset_overrides():
    """Restore the global override state after every test (isolation)."""
    yield
    set_extension_overrides({})
    LexerRegistry.set_extension_overrides({})


# ------------------------------------------------------------ system map
def test_system_extension_map_defaults() -> None:
    snap = system_extension_map()
    assert snap["yaml"] == "yaml"
    assert snap["yml"] == "yaml"
    assert snap["hpp"] == "cpp"
    assert snap["log"] == "logfile"


# --------------------------------------------------------- detect (core)
def test_detect_uses_user_override() -> None:
    set_extension_overrides({"inl": "cpp", "hpp": "rust"})
    assert detect_by_extension("/a/b.inl").language == "cpp"
    assert detect_by_extension("/a/b.hpp").language == "rust"  # overrides built-in


def test_detect_user_list_is_authoritative() -> None:
    # A configured user list replaces the built-ins: .yml is no longer yaml.
    set_extension_overrides({"inl": "cpp"})
    assert detect_by_extension("/a/b.yml") is None


def test_detect_empty_list_recovers_builtins() -> None:
    set_extension_overrides({})
    assert detect_by_extension("/a/b.yml").language == "yaml"
    assert detect_by_extension("/a/b.log").language == "logfile"


# -------------------------------------------------------- settings persist
def test_settings_default_to_system_map() -> None:
    settings = AppSettings().normalized()
    assert settings.extension_language_map["yaml"] == "yaml"
    assert settings.extension_language_map["log"] == "logfile"


def test_settings_from_dict_custom() -> None:
    settings = AppSettings.from_dict({"extension_language_map": {"inl": "cpp"}})
    assert settings.extension_language_map["inl"] == "cpp"


def test_settings_from_dict_empty_defaults_to_system() -> None:
    settings = AppSettings.from_dict({})
    assert settings.extension_language_map["yaml"] == "yaml"


def test_settings_cleans_extension_keys() -> None:
    settings = AppSettings.from_dict(
        {"extension_language_map": {" .HPP ": "Cpp", "bad": "", "ok": "Rust"}}
    )
    assert settings.extension_language_map["hpp"] == "cpp"
    assert settings.extension_language_map["ok"] == "rust"
    assert "bad" not in settings.extension_language_map


# ------------------------------------------------------ lexer registry
def test_registry_lexer_for_path_uses_override() -> None:
    LexerRegistry.set_extension_overrides({"inl": "cpp"})
    lexer = LexerRegistry.lexer_for_path("/a/b.inl")
    assert isinstance(lexer, QsciLexerCPP)
    assert LexerRegistry.language_name_for_path("/a/b.inl") == "C++"


def test_registry_authoritative_list() -> None:
    LexerRegistry.set_extension_overrides({"inl": "cpp"})
    assert LexerRegistry.lexer_for_path("/a/b.yml") is None
    assert LexerRegistry.language_name_for_path("/a/b.yml") == "Normal text"


def test_registry_empty_list_recovers_builtins() -> None:
    LexerRegistry.set_extension_overrides({})
    assert LexerRegistry.language_name_for_path("/a/b.yml") == "YAML"


# ------------------------------------------------------- preferences UI
def test_preferences_prefills_rows(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    assert dlg.extension_table.rowCount() == len(
        AppSettings().normalized().extension_language_map
    )


def test_preferences_result_settings_roundtrip(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg._add_extension_row("inl", "cpp")
    result = dlg.result_settings()
    assert result.extension_language_map["inl"] == "cpp"
