"""Unit tests for the M6 settings model and workspace presets."""
from __future__ import annotations

from pathlib import Path

from npp.core.settings import (
    AppSettings,
    CHANNEL_CANDIDATE,
    CHANNEL_STABLE,
    SPLIT_HORIZONTAL,
    SPLIT_NONE,
    SPLIT_VERTICAL,
    SHORTCUT_NOTEPAD,
    SHORTCUT_VSCODE,
    WORKSPACE_PRESETS,
    apply_workspace_preset,
    normalize_shortcut_preset,
    normalize_split_mode,
    normalize_update_channel,
    split_mode_label,
    update_channel_label,
)


# ---------------------------------------------------------------------------
# normalizers
# ---------------------------------------------------------------------------

def test_normalize_split_mode_clamps() -> None:
    assert normalize_split_mode("vertical") == SPLIT_VERTICAL
    assert normalize_split_mode("  Horizontal  ") == SPLIT_HORIZONTAL
    assert normalize_split_mode("diagonal") == SPLIT_NONE
    assert normalize_split_mode(123) == SPLIT_NONE


def test_split_mode_label() -> None:
    assert split_mode_label(SPLIT_VERTICAL) == "Vertical Split"
    assert split_mode_label("bogus") == "No Split"


def test_normalize_update_channel() -> None:
    assert normalize_update_channel("candidate") == CHANNEL_CANDIDATE
    assert normalize_update_channel("CANDIDATE") == CHANNEL_CANDIDATE
    assert normalize_update_channel("beta") == CHANNEL_STABLE
    assert normalize_update_channel(None) == CHANNEL_STABLE
    assert update_channel_label("candidate") == "Candidate"
    assert update_channel_label("stable") == "Stable"


def test_normalize_shortcut_preset() -> None:
    assert normalize_shortcut_preset("vscode") == SHORTCUT_VSCODE
    assert normalize_shortcut_preset("VSCODE") == SHORTCUT_VSCODE
    assert normalize_shortcut_preset("emacs") == SHORTCUT_NOTEPAD


# ---------------------------------------------------------------------------
# serialization round-trip + clamping
# ---------------------------------------------------------------------------

def test_settings_roundtrip_dict(tmp_path: Path) -> None:
    settings = AppSettings(
        theme_id="vscode.monokai",
        always_on_top=True,
        split_view_mode=SPLIT_VERTICAL,
        minimap_enabled=True,
        update_channel=CHANNEL_CANDIDATE,
        wrap_enabled=True,
        shortcut_preset=SHORTCUT_VSCODE,
    )
    restored = AppSettings.from_dict(settings.to_dict())
    assert restored.theme_id == "vscode.monokai"
    assert restored.always_on_top is True
    assert restored.split_view_mode == SPLIT_VERTICAL
    assert restored.minimap_enabled is True
    assert restored.update_channel == CHANNEL_CANDIDATE
    assert restored.shortcut_preset == SHORTCUT_VSCODE


def test_m7_autosave_fields_default() -> None:
    s = AppSettings()
    assert s.auto_save_on_focus_lost is False
    assert s.auto_save_on_interval is False
    assert s.auto_save_before_run is False
    assert s.auto_save_interval_seconds == 30
    assert s.crash_recovery_autosave_seconds == 15


def test_m7_autosave_interval_clamped() -> None:
    s = AppSettings.from_dict(
        {
            "auto_save_interval_seconds": 1,  # below 5 -> clamped to 5
            "crash_recovery_autosave_seconds": 90000,  # above 600 -> 600
        }
    )
    assert s.auto_save_interval_seconds == 5
    assert s.crash_recovery_autosave_seconds == 600


def test_m7_autosave_interval_non_numeric_falls_back_to_min() -> None:
    s = AppSettings.from_dict({"auto_save_interval_seconds": "soon"})
    assert s.auto_save_interval_seconds == 5


def test_settings_from_dict_clamps_bad_values() -> None:
    settings = AppSettings.from_dict(
        {"split_view_mode": "spiral", "update_channel": "nightly", "shortcut_preset": "vi"}
    )
    assert settings.split_view_mode == SPLIT_NONE
    assert settings.update_channel == CHANNEL_STABLE
    assert settings.shortcut_preset == SHORTCUT_NOTEPAD


def test_settings_unknown_keys_ignored() -> None:
    settings = AppSettings.from_dict({"theme_id": "vscode.dark", "nope": 42})
    assert settings.theme_id == "vscode.dark"


def test_settings_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    settings = AppSettings.load(tmp_path / "absent.json")
    assert settings.theme_id == "builtin.light"
    assert settings.split_view_mode == SPLIT_NONE


def test_settings_load_corrupt_file_returns_defaults(tmp_path: Path) -> None:
    p = tmp_path / "settings.json"
    p.write_text("{ not json")
    assert AppSettings.load(p).theme_id == "builtin.light"


def test_settings_save_load_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "editor-settings.json"
    AppSettings(theme_id="vscode.monokai", always_on_top=True).save(p)
    loaded = AppSettings.load(p)
    assert loaded.theme_id == "vscode.monokai"
    assert loaded.always_on_top is True
    assert loaded.status_widgets["encoding"] is True


# ---------------------------------------------------------------------------
# workspace presets
# ---------------------------------------------------------------------------

def test_three_workspace_presets_exist() -> None:
    assert set(WORKSPACE_PRESETS) == {"coding", "writing", "debugging"}
    assert WORKSPACE_PRESETS["coding"].name == "Coding"
    assert WORKSPACE_PRESETS["writing"].name == "Writing"
    assert WORKSPACE_PRESETS["debugging"].name == "Debugging"


def test_coding_preset_layout() -> None:
    applied = apply_workspace_preset(AppSettings(), "coding")
    assert applied is not None
    assert applied.wrap_enabled is False
    assert applied.show_line_numbers is True
    assert applied.split_view_mode == SPLIT_VERTICAL
    assert applied.minimap_enabled is True
    assert applied.status_widgets["diagnostics"] is True


def test_writing_preset_layout() -> None:
    applied = apply_workspace_preset(AppSettings(), "writing")
    assert applied is not None
    assert applied.wrap_enabled is True
    assert applied.show_line_numbers is False
    assert applied.split_view_mode == SPLIT_NONE
    assert applied.minimap_enabled is False
    assert applied.status_widgets["language"] is True
    assert applied.status_widgets["diagnostics"] is False


def test_debugging_preset_layout() -> None:
    applied = apply_workspace_preset(AppSettings(), "debugging")
    assert applied is not None
    assert applied.split_view_mode == SPLIT_HORIZONTAL
    assert applied.minimap_enabled is False


def test_unknown_preset_returns_none() -> None:
    assert apply_workspace_preset(AppSettings(), "quantum") is None
    assert apply_workspace_preset(AppSettings(), 42) is None


def test_preset_preserves_unrelated_fields() -> None:
    applied = apply_workspace_preset(
        AppSettings(theme_id="vscode.cobalt", always_on_top=True), "coding"
    )
    assert applied is not None
    assert applied.theme_id == "vscode.cobalt"
    assert applied.always_on_top is True