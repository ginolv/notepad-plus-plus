"""GUI smoke tests for the M6 appearance-and-experience features (offscreen).

Covers the theme menu (13 skins), themed title bar, split view, minimap,
workspace presets, shortcut presets, settings persistence, skin import and the
headless-safe first-run onboarding.
"""
from __future__ import annotations

import json
import os

import pytest

from npp.core.settings import (
    SPLIT_HORIZONTAL,
    SPLIT_NONE,
    SPLIT_VERTICAL,
    AppSettings,
)
from npp.core.theme import builtin_themes
from npp.core.vscode_themes import VSCODE_THEME_COUNT, vscode_themes
from npp.ui.main_window import MainWindow
from npp.ui.preferences_dialog import PreferencesDialog


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Keep every MainWindow's settings out of the real home directory."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    return tmp_path


def test_theme_menu_lists_thirteen_skins(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    actions = win._theme_group.actions()
    assert len(actions) == 2 + VSCODE_THEME_COUNT
    assert len(vscode_themes()) == 11
    # the VSCode skins are exposed by friendly names
    labels = {a.text() for a in actions}
    assert "Monokai" in labels
    assert "Dark Modern" in labels


def test_set_theme_persists_and_paints(qtbot, isolated_config):
    win = MainWindow()
    qtbot.addWidget(win)
    monokai = builtin_themes()["vscode.monokai"]
    win._on_set_theme(monokai)
    assert win._theme.id == "vscode.monokai"
    assert win._current_state().editor.paper().name().lower() == "#272822"
    # persisted to editor-settings.json
    settings_file = win._settings_file()
    assert settings_file.exists()
    data = json.loads(settings_file.read_text())
    assert data["theme_id"] == "vscode.monokai"


def test_theme_action_checked_matches_current(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_set_theme(builtin_themes()["vscode.monokai"])
    checked = [a.data() for a in win._theme_group.actions() if a.isChecked()]
    assert checked == ["vscode.monokai"]


def test_theme_menu_uses_friendly_names(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    labels = {a.text() for a in win._theme_group.actions()}
    assert "Light" in labels and "Dark" in labels


def test_split_vertical_shares_document(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._current_state().editor.setText("alpha\nbeta\ngamma\n")
    win._set_split_mode(SPLIT_VERTICAL)
    assert win._settings.split_view_mode == SPLIT_VERTICAL
    assert win._split_editor is not None
    assert not win._split_editor.isHidden()
    # both panes display the same document
    assert win._split_editor.text() == win._current_state().editor.text()
    assert win._split_actions[SPLIT_VERTICAL].isChecked()
    assert win._split_actions[SPLIT_NONE].isChecked() is False


def test_split_horizontal_orientation(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._set_split_mode(SPLIT_HORIZONTAL)
    from npp.qt import Qt

    assert win._editor_splitter.orientation() == Qt.Orientation.Vertical


def test_split_none_hides_pane(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._set_split_mode(SPLIT_VERTICAL)
    win._set_split_mode(SPLIT_NONE)
    assert win._split_editor.isHidden()
    assert win._split_actions[SPLIT_NONE].isChecked()


def test_minimap_toggle_and_sync(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._current_state().editor.setText("line one\nline two\nline three\n")
    win._toggle_minimap(True)
    assert win._settings.minimap_enabled is True
    assert not win._minimap_editor.isHidden()
    assert win._minimap_action.isChecked()
    assert win._minimap_editor.text() == win._current_state().editor.text()
    win._toggle_minimap(False)
    assert win._minimap_editor.isHidden()
    assert win._minimap_action.isChecked() is False


def test_workspace_preset_applies_layout(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._apply_workspace_preset("coding")
    assert win._settings.split_view_mode == SPLIT_VERTICAL
    assert win._settings.minimap_enabled is True
    assert win._settings.wrap_enabled is False
    assert win._settings.show_line_numbers is True


def test_writing_preset_disables_split_and_minimap(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._apply_workspace_preset("coding")
    win._apply_workspace_preset("writing")
    assert win._settings.split_view_mode == SPLIT_NONE
    assert win._settings.minimap_enabled is False
    assert win._settings.wrap_enabled is True


def test_shortcut_preset_vscode_rebinds_actions(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.shortcut_preset = "vscode"
    win._apply_shortcut_preset()
    assert win._split_actions[SPLIT_VERTICAL].shortcut().toString() == "Ctrl+\\"
    assert win._minimap_action.shortcut().toString() == "Ctrl+Alt+M"
    # default (notepad) preset restores the classic binding
    win._settings.shortcut_preset = "notepad"
    win._apply_shortcut_preset()
    assert win._split_actions[SPLIT_VERTICAL].shortcut().toString() == "Ctrl+Alt+1"


def test_settings_persist_and_reload(qtbot, isolated_config):
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings = AppSettings(
        theme_id="vscode.cobalt",
        always_on_top=True,
        split_view_mode=SPLIT_VERTICAL,
        minimap_enabled=True,
        update_channel="candidate",
    )
    win._save_settings()
    reloaded = AppSettings.load(win._settings_file())
    assert reloaded.theme_id == "vscode.cobalt"
    assert reloaded.always_on_top is True
    assert reloaded.split_view_mode == SPLIT_VERTICAL
    assert reloaded.update_channel == "candidate"


def test_preferences_dialog_result_settings(qtbot):
    dlg = PreferencesDialog(settings=AppSettings(theme_id="vscode.monokai"))
    qtbot.addWidget(dlg)
    dlg.minimap_check.setChecked(True)
    dlg.wrap_check.setChecked(True)
    result = dlg.result_settings()
    assert result.theme_id == "vscode.monokai"
    assert result.minimap_enabled is True
    assert result.wrap_enabled is True
    assert result.status_widgets["encoding"] is True


def test_preferences_import_skin(qtbot, isolated_config):
    dlg = PreferencesDialog()
    qtbot.addWidget(dlg)
    skin_path = isolated_config / "imported.json"
    skin_path.write_text(
        json.dumps(
            {
                "formatVersion": 1,
                "metadata": {"id": "imported.dark", "name": "Imported Dark"},
                "appChrome": {"windowBackground": "#202020", "accent": "#4FA3FF"},
                "editor": {"background": "#15181E", "foreground": "#DDE3EE"},
            }
        )
    )
    theme = dlg.import_skin_from_path(skin_path)
    assert theme is not None
    assert theme.id == "imported.dark"
    assert theme.background == 0x15181E
    assert dlg.theme_combo.currentData() == "imported.dark"


def test_preferences_import_bad_file_reports_error(qtbot, isolated_config):
    dlg = PreferencesDialog()
    qtbot.addWidget(dlg)
    bad = isolated_config / "bad.json"
    bad.write_text("{ nope")
    assert dlg.import_skin_from_path(bad) is None
    assert "failed" in dlg._import_status.text().lower()


def test_onboarding_completed_headless(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    # offscreen platformName => onboarding is auto-completed, never blocks
    assert win._settings.onboarding_completed is True


def test_about_reports_update_channel(qtbot, monkeypatch):
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.update_channel = "candidate"
    captured = {}

    def fake_about(parent, title, text):
        captured["text"] = text

    from npp.qt import QMessageBox

    monkeypatch.setattr(QMessageBox, "about", staticmethod(fake_about))
    win._on_about()
    assert "Candidate" in captured["text"]