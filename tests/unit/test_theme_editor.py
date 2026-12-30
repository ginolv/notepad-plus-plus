"""Unit tests for the theme customisation dialog + live preview (T20)."""
from __future__ import annotations

from npp.core.theme import Theme, builtin_themes
from npp.core.theme_store import ThemeStore
from npp.ui.main_window import MainWindow
from npp.ui.preferences_dialog import PreferencesDialog
from npp.ui.theme_editor import ALL_ROLES, ThemeEditorDialog, ThemePreview


def _store(tmp_path):
    return ThemeStore(tmp_path / "themes.json")


def _dialog(qtbot, store, theme_id="builtin.light"):
    dlg = ThemeEditorDialog(store=store, theme_id=theme_id)
    qtbot.addWidget(dlg)
    return dlg


def test_dialog_exposes_every_theme_role(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    assert set(dlg.color_buttons) == set(ALL_ROLES)
    # every colour role of the Theme dataclass is editable
    expected = set(Theme.__dataclass_fields__) - {"id"}
    assert set(dlg.color_buttons) == expected


def test_dialog_theme_combo_lists_all_themes(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    assert dlg.theme_combo.count() == len(store.themes())
    assert dlg.theme_combo.currentData() == "builtin.light"
    assert dlg.working_theme().background == builtin_themes()["builtin.light"].background


def test_set_role_color_updates_working_and_preview(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    dlg.set_role_color("keyword", 0x123456)
    assert dlg.working_theme().keyword == 0x123456
    assert dlg.color_buttons["keyword"].color() == 0x123456
    assert dlg.preview.theme().keyword == 0x123456


def test_select_theme_loads_colors(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    monokai = builtin_themes()["vscode.monokai"]
    dlg.select_theme("vscode.monokai")
    assert dlg.working_theme().background == monokai.background
    assert dlg.color_buttons["background"].color() == monokai.background
    assert dlg.preview.theme().background == monokai.background
    assert dlg.theme_combo.currentData() == "vscode.monokai"


def test_combo_change_selects_theme(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    index = dlg.theme_combo.findData("vscode.dark")
    dlg.theme_combo.setCurrentIndex(index)
    assert dlg.theme_combo.currentData() == "vscode.dark"
    # the working theme tracks the newly selected theme
    dlg.set_role_color("comment", 0x00FF00)
    assert dlg.working_theme().comment == 0x00FF00


def test_reset_to_base_discards_edits(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    base = dlg.working_theme().keyword
    dlg.set_role_color("keyword", 0x000001)
    assert dlg.working_theme().keyword == 0x000001
    dlg.reset_to_base()
    assert dlg.working_theme().keyword == base
    assert dlg.color_buttons["keyword"].color() == base


def test_save_overwrite_persists_override(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    dlg.set_role_color("background", 0xFAFAF0)
    dlg.set_role_color("keyword", 0x123456)
    saved = dlg.save_overwrite()
    assert saved.id == "builtin.light"
    assert saved.background == 0xFAFAF0
    assert dlg.saved_theme is not None
    assert store.is_overridden("builtin.light") is True
    assert store.resolve("builtin.light").keyword == 0x123456
    # persisted to disk and reloadable
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert reloaded.resolve("builtin.light").background == 0xFAFAF0


def test_save_as_new_adds_custom_theme(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    before = dlg.theme_combo.count()
    dlg.set_role_color("keyword", 0xAA00BB)
    saved = dlg.save_as_new("My Theme")
    assert saved.id.startswith("custom.")
    assert saved.keyword == 0xAA00BB
    assert dlg.saved_theme is not None
    assert dlg.theme_combo.count() == before + 1
    assert dlg.theme_combo.currentData() == saved.id
    assert store.is_custom(saved.id) is True
    assert store.display_name(saved.id) == "My Theme"
    # the original shipped theme was NOT modified
    assert builtin_themes()["builtin.light"].keyword != 0xAA00BB


def test_theme_saved_signal_carries_theme(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    dlg = _dialog(qtbot, store)
    seen: list = []
    dlg.theme_saved.connect(seen.append)
    saved = dlg.save_as_new("Signal Theme")
    assert seen and seen[-1].id == saved.id


def test_preview_paints_without_error(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    preview = ThemePreview(builtin_themes()["builtin.dark"])
    qtbot.addWidget(preview)
    preview.resize(320, 220)
    image = preview.grab()
    assert not image.isNull()
    assert image.width() == 320
    # set_theme swaps the rendered theme
    preview.set_theme(builtin_themes()["builtin.light"])
    assert preview.theme().background == 0xFFFFFF


def test_selected_theme_resolves_from_store(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    # pre-seed a custom theme, then open the dialog on it
    saved = store.save_new("Warm", Theme(background=0xFFF4E0))
    dlg = _dialog(qtbot, store, theme_id=saved.id)
    assert dlg.theme_combo.currentData() == saved.id
    assert dlg.working_theme().background == 0xFFF4E0
    assert dlg.color_buttons["background"].color() == 0xFFF4E0


# --------------------------------------------------- main window integration
def _find_action(menu, needle: str):
    for action in menu.actions():
        if needle in action.text():
            return action
    return None


def test_mainwindow_theme_store_and_customize_menu(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._theme_store is not None
    assert win._theme_menu is not None
    ids = [act.data() for act in win._theme_group.actions()]
    assert set(ids) == set(win._theme_store.themes())
    assert _find_action(win._theme_menu, "Customize Theme") is not None


def test_mainwindow_rebuild_menu_includes_custom(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    saved = win._theme_store.save_new("Custom X", Theme(keyword=0x123456))
    win._rebuild_theme_menu()
    ids = [act.data() for act in win._theme_group.actions()]
    assert saved.id in ids
    win._on_set_theme(win._theme_store.resolve(saved.id))
    assert win._settings.theme_id == saved.id


def test_mainwindow_load_settings_applies_override(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    customised = Theme.from_dict(builtin_themes()["builtin.light"].to_dict())
    customised.background = 0xF0F0F0
    win._theme_store.overwrite("builtin.light", customised)
    win._settings.theme_id = "builtin.light"
    win._load_settings()
    assert win._theme.background == 0xF0F0F0


def test_apply_saved_theme_from_dialog(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    dlg = ThemeEditorDialog(store=win._theme_store, theme_id=win._theme.id)
    qtbot.addWidget(dlg)
    dlg.set_role_color("keyword", 0x654321)
    saved = dlg.save_as_new("Saved Via Dialog")
    win._apply_saved_theme(dlg)
    assert win._settings.theme_id == saved.id
    assert win._theme.keyword == 0x654321
    ids = [act.data() for act in win._theme_group.actions()]
    assert saved.id in ids


def test_preferences_lists_custom_themes(qtbot, tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("Mine", Theme())
    dlg = PreferencesDialog(themes=store.themes(), theme_names=store.names())
    qtbot.addWidget(dlg)
    ids = [dlg.theme_combo.itemData(i) for i in range(dlg.theme_combo.count())]
    assert saved.id in ids
    idx = dlg.theme_combo.findData(saved.id)
    assert dlg.theme_combo.itemText(idx) == "Mine"
