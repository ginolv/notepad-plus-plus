"""Indentation width: per-language defaults + editor application (KB261228).

* YAML indents by 2 spaces by default; Python and the other languages use the
  global default (4).
* The width drives both the auto-indent step and the tab display width.
* The Preferences dialog exposes a global step and a YAML override, and no
  longer drops un-widgeted settings fields (tab_width, style overrides, ...).
"""
from __future__ import annotations

from npp.core.settings import (
    DEFAULT_INDENT_BY_LANG,
    DEFAULT_INDENT_WIDTH,
    MAX_INDENT_WIDTH,
    MIN_INDENT_WIDTH,
    AppSettings,
    effective_indent_width,
    normalize_indent_width,
)
from npp.ui.main_window import MainWindow


def test_defaults_are_yaml_2_others_4() -> None:
    assert DEFAULT_INDENT_WIDTH == 4
    assert DEFAULT_INDENT_BY_LANG == {"yaml": 2}
    s = AppSettings()
    assert s.indent_width == 4
    assert s.indent_width_by_lang == {"yaml": 2}


def test_normalize_indent_width_clamps() -> None:
    assert normalize_indent_width(3) == 3
    assert normalize_indent_width(0) == MIN_INDENT_WIDTH
    assert normalize_indent_width(99) == MAX_INDENT_WIDTH
    assert normalize_indent_width("x") == DEFAULT_INDENT_WIDTH
    assert normalize_indent_width(True) == DEFAULT_INDENT_WIDTH
    assert normalize_indent_width(None) == DEFAULT_INDENT_WIDTH


def test_effective_indent_width_per_language() -> None:
    s = AppSettings()
    assert effective_indent_width(s, "yaml") == 2
    assert effective_indent_width(s, "python") == 4
    assert effective_indent_width(s, "cpp") == 4
    assert effective_indent_width(s, "") == 4
    assert effective_indent_width(s, None) == 4


def test_effective_indent_width_honours_user_override() -> None:
    s = AppSettings(indent_width=2, indent_width_by_lang={"python": 6})
    assert effective_indent_width(s, "python") == 6
    assert effective_indent_width(s, "json") == 2  # global fallback
    assert effective_indent_width(s, "yaml") == 2


def test_normalized_clamps_indent_widths() -> None:
    s = AppSettings(indent_width=0, indent_width_by_lang={"yaml": 99}).normalized()
    assert s.indent_width == MIN_INDENT_WIDTH
    assert s.indent_width_by_lang["yaml"] == MAX_INDENT_WIDTH


def test_editor_set_indent_width_updates_both(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.set_indent_width(2)
    assert state.editor.indentationWidth() == 2
    assert state.editor.tabWidth() == 2


def test_mainwindow_applies_per_language_indent(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "yaml")
    assert state.editor.indentationWidth() == 2
    win._apply_language(state, "python")
    assert state.editor.indentationWidth() == 4


def test_mainwindow_reapplies_indent_from_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "python")
    assert state.editor.indentationWidth() == 4
    win._settings.indent_width = 8
    win._apply_indent_all()
    assert state.editor.indentationWidth() == 8


def test_preferences_dialog_indent_spins(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    assert dlg.indent_width_spin.value() == DEFAULT_INDENT_WIDTH
    assert dlg.indent_yaml_spin.value() == 2
    dlg.indent_width_spin.setValue(6)
    dlg.indent_yaml_spin.setValue(3)
    r = dlg.result_settings()
    assert r.indent_width == 6
    assert r.indent_width_by_lang["yaml"] == 3


def test_result_settings_preserves_unwidgeted_fields(qtbot) -> None:
    """Saving Preferences must not reset settings with no widget (regression)."""
    from npp.ui.preferences_dialog import PreferencesDialog

    s = AppSettings(
        tab_width=2,
        style_overrides={"python": {"1": {"foreground": 0x112233}}},
        udls=[{"name": "MyLang", "tokens": []}],
    )
    dlg = PreferencesDialog(settings=s)
    qtbot.addWidget(dlg)
    r = dlg.result_settings()
    assert r.tab_width == 2
    assert r.style_overrides == {"python": {"1": {"foreground": 0x112233}}}
    # UDLs survive the round-trip (normalized by clean_udl_defs, name kept).
    assert r.udls and r.udls[0]["name"] == "MyLang"
