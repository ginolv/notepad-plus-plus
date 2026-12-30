"""Optimization settings: T1/T2/T6 fields + preferences wiring (offscreen Qt)."""
from __future__ import annotations

from npp.core.fonts import DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE, EditorFont
from npp.core.settings import AppSettings
from npp.ui.colorbutton import ColorButton
from npp.ui.main_window import MainWindow
from npp.ui.preferences_dialog import PreferencesDialog


# ---------------------------------------------------------------------------
# settings model
# ---------------------------------------------------------------------------

def test_font_fields_default_to_monospace() -> None:
    s = AppSettings()
    assert s.font_family == DEFAULT_FONT_FAMILY
    assert s.font_size == DEFAULT_FONT_SIZE
    assert s.highlight_color == 0xB4D7FF
    assert s.fold_lines_enabled is True
    assert s.fold_line_colors == {}
    assert s.close_tab_on_empty_click is True   # legacy field, unused
    assert s.new_tab_on_empty_dblclick is True


def test_normalized_clamps_font_and_colours() -> None:
    s = AppSettings(
        font_family="",
        font_size=999,
        highlight_color=0xFFFFFFF,  # out of range
        fold_line_colors={"1": 0xFF0000, "9": 0x00FF00, "x": 0x0000FF, "2": 0x123456},
    ).normalized()
    assert s.font_family == DEFAULT_FONT_FAMILY
    assert s.font_size == 72  # clamped to MAX_FONT_SIZE
    assert s.highlight_color == 0xB4D7FF  # invalid -> default
    assert s.fold_line_colors == {"1": 0xFF0000, "2": 0x123456}  # level 9 / junk dropped


def test_settings_roundtrip(tmp_path) -> None:
    path = tmp_path / "editor-settings.json"
    source = AppSettings(
        font_family="Consolas",
        font_size=14,
        highlight_color=0xFFE1A8,
        fold_lines_enabled=False,
        fold_line_colors={"1": 0x112233, "2": 0x445566},
        close_tab_on_empty_click=False,
    )
    source.save(path)
    loaded = AppSettings.load(path)
    assert loaded.font_family == "Consolas"
    assert loaded.font_size == 14
    assert loaded.highlight_color == 0xFFE1A8
    assert loaded.fold_lines_enabled is False
    assert loaded.fold_line_colors == {"1": 0x112233, "2": 0x445566}
    assert loaded.close_tab_on_empty_click is False
    assert loaded.new_tab_on_empty_dblclick is True


# ---------------------------------------------------------------------------
# color button
# ---------------------------------------------------------------------------

def test_color_button_swatch_and_signal(qtbot) -> None:
    button = ColorButton(0xFF0000)
    qtbot.addWidget(button)
    assert button.color() == 0xFF0000
    assert button.text() == "#FF0000"
    received: list[int] = []
    button.color_changed.connect(received.append)
    button.apply_color(0x00FF00)
    assert received == [0x00FF00]
    # invalid colours are ignored
    button.apply_color(0xFFFFFFF)
    assert button.color() == 0x00FF00


# ---------------------------------------------------------------------------
# preferences dialog
# ---------------------------------------------------------------------------

def test_preferences_font_and_fold_fields(qtbot) -> None:
    settings = AppSettings(
        font_family="Consolas", font_size=16, highlight_color=0xFFE1A8,
        fold_lines_enabled=False, fold_line_colors={"1": 0x112233},
    )
    dlg = PreferencesDialog(settings=settings)
    qtbot.addWidget(dlg)
    # the font combo is populated and the size spinbox holds the chosen value
    assert dlg.font_combo.count() >= 1
    assert dlg.font_size_spin.value() == 16
    assert dlg.font_size_spin.minimum() == 6
    assert dlg.highlight_color_button.color() == 0xFFE1A8
    assert dlg.fold_lines_check.isChecked() is False
    assert dlg.fold_color_buttons[1].color() == 0x112233
    assert 1 in dlg.fold_color_buttons and 8 in dlg.fold_color_buttons


def test_preferences_result_settings_includes_new_fields(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.font_size_spin.setValue(13)
    dlg.fold_lines_check.setChecked(True)
    dlg.fold_color_buttons[1].apply_color(0xABCDEF)
    result = dlg.result_settings()
    assert result.font_size == 13
    assert result.fold_lines_enabled is True
    assert result.fold_line_colors["1"] == 0xABCDEF
    assert result.highlight_color == dlg.highlight_color_button.color()
    assert result.font_family  # non-empty


# ---------------------------------------------------------------------------
# main window integration
# ---------------------------------------------------------------------------

def test_main_window_applies_font_and_fold_style(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.font_family = "Consolas"
    win._settings.font_size = 12
    win._settings.fold_lines_enabled = False
    win._apply_font_settings()
    win._apply_fold_style()
    editor = win._states[0].editor
    assert editor.font().pointSize() == 12
    # fold-line flags turned off
    assert win._fold_lines_action.isChecked() is False


def test_toggle_fold_lines_updates_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._settings.fold_lines_enabled is True
    win._toggle_fold_lines(False)
    assert win._settings.fold_lines_enabled is False
    assert win._fold_lines_action.isChecked() is False
    win._toggle_fold_lines(True)
    assert win._settings.fold_lines_enabled is True


def test_fold_line_colour_table_from_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.fold_line_colors = {"1": 0x112233}
    table = win._fold_line_colour_table()
    assert table[1] == 0x112233
    assert table[2] != 0x112233  # others fall back to defaults
    assert len(table) == 8


def test_style_token_with_color_create_then_update(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("alpha beta alpha")
    verb = win._style_token_with_color("alpha", 0xFF0000)
    assert verb == "Styled"
    rule = state.highlight_store.find("alpha")
    assert rule.color == 0xFF0000
    verb2 = win._style_token_with_color("alpha", 0x00FF00)
    assert verb2 == "Recoloured"
    assert state.highlight_store.find("alpha").color == 0x00FF00


def test_clear_current_token_highlight(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("alpha alpha")
    win._style_token_with_color("alpha", 0xFF0000)
    assert state.highlight_store.has("alpha") is True
    state.editor.setCursorPosition(0, 0)
    win._on_clear_current_token_highlight()
    assert state.highlight_store.has("alpha") is False


def test_editor_font_helper(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.font_family = "Liberation Mono"
    win._settings.font_size = 15
    font = win._editor_font()
    assert isinstance(font, EditorFont)
    assert font.family == "Liberation Mono"
    assert font.size == 15


# ---------------------------------------------------------------------------
# T7: highlight alpha / random colour mode
# ---------------------------------------------------------------------------

def test_settings_defaults_highlight_alpha_and_random() -> None:
    s = AppSettings()
    assert s.highlight_alpha == 160
    assert s.highlight_random_colors is True


def test_settings_normalized_clamps_alpha() -> None:
    s = AppSettings(highlight_alpha=9999, highlight_random_colors=False).normalized()
    assert s.highlight_alpha == 255
    assert s.highlight_random_colors is False
    s = AppSettings(highlight_alpha=-4).normalized()
    assert s.highlight_alpha == 0
    s = AppSettings(highlight_alpha="junk").normalized()
    assert s.highlight_alpha == 160


def test_settings_roundtrip_highlight_style(tmp_path) -> None:
    path = tmp_path / "editor-settings.json"
    AppSettings(highlight_alpha=200, highlight_random_colors=False).save(path)
    loaded = AppSettings.load(path)
    assert loaded.highlight_alpha == 200
    assert loaded.highlight_random_colors is False


def test_preferences_alpha_slider_and_random_check(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings(highlight_alpha=128, highlight_random_colors=False))
    qtbot.addWidget(dlg)
    assert dlg.highlight_alpha_slider.value() == 128
    assert dlg.highlight_random_check.isChecked() is False
    dlg.highlight_alpha_slider.setValue(64)
    dlg.highlight_random_check.setChecked(True)
    result = dlg.result_settings()
    assert result.highlight_alpha == 64
    assert result.highlight_random_colors is True


def test_preferences_alpha_slider_updates_percent_label(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings(highlight_alpha=0))
    qtbot.addWidget(dlg)
    assert dlg._highlight_alpha_label.text() == "0%"
    dlg.highlight_alpha_slider.setValue(255)
    assert dlg._highlight_alpha_label.text() == "100%"


def test_main_window_applies_highlight_style_to_stores(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.highlight_store.add("alpha", 0xFF0000)
    win._settings.highlight_alpha = 100
    win._settings.highlight_random_colors = False
    win._settings.highlight_color = 0xC0FF99
    win._apply_highlight_style()
    store = state.highlight_store
    assert store.alpha == 100
    assert store.random_colors is False
    assert store.find("alpha").alpha == 100  # existing rule re-synced
    # with random off, a bare add uses the configured default colour.
    store.add("beta")
    assert store.find("beta").color == 0xC0FF99


def test_main_window_random_highlights_are_distinct(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._settings.highlight_random_colors = True
    win._apply_highlight_style()
    store = state.highlight_store
    for token in ("alpha", "beta", "gamma", "delta"):
        store.add(token)
    colours = [rule.color for rule in store.rules()]
    assert len(set(colours)) == 4  # each token got its own colour


# ---------------------------------------------------------------------------
# T8: marker pen settings / wiring
# ---------------------------------------------------------------------------

def test_settings_marker_pen_defaults_and_roundtrip(tmp_path) -> None:
    from npp.core.highlight import DEFAULT_MARKER_PEN_ALPHA, DEFAULT_MARKER_PEN_COLOR
    from npp.core.settings import AppSettings

    s = AppSettings()
    assert s.marker_pen_color == DEFAULT_MARKER_PEN_COLOR
    assert s.marker_pen_alpha == DEFAULT_MARKER_PEN_ALPHA
    custom = AppSettings(marker_pen_color=0x00AA55, marker_pen_alpha=64)
    back = AppSettings.from_dict(custom.to_dict())
    assert back.marker_pen_color == 0x00AA55
    assert back.marker_pen_alpha == 64


def test_preferences_marker_pen_controls(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings(marker_pen_color=0x123456, marker_pen_alpha=200))
    qtbot.addWidget(dlg)
    assert dlg.marker_pen_color_button.color() == 0x123456
    assert dlg.marker_pen_alpha_slider.value() == 200
    assert dlg._marker_pen_alpha_label.text() == "78%"


def test_main_window_applies_marker_pen_to_editors(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()
    win._settings.marker_pen_color = 0x00AA55
    win._settings.marker_pen_alpha = 200
    win._apply_marker_pen_style()
    for s in win._states:
        assert s.editor.marginMarkerMask(0) & (1 << s.editor._MARKER_PEN_MARKER)
