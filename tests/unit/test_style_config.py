"""Tests for P1-1 Style Configurator (checklist SC1-SC8)."""
from __future__ import annotations

from npp.core.settings import AppSettings
from npp.core.style_config import (
    clean_style_overrides,
    clear_style_override,
    set_style_override,
)
from npp.qt import QsciLexerPython, QsciScintilla
from npp.ui.dialogs.style_config import StyleConfiguratorDialog
from npp.ui.editor import Editor, LexerRegistry
from npp.ui.main_window import MainWindow


# ------------------------------------------------------------- pure core
def test_set_and_clear_style_override() -> None:
    base: dict = {}
    updated = set_style_override(base, "python", 1, foreground=0xFF0000, bold=True)  # SC1
    assert updated["python"]["1"] == {"foreground": 0xFF0000, "bold": True}
    assert base == {}  # input not mutated
    cleared = clear_style_override(updated, "python", 1)                              # SC2
    assert cleared == {}


def test_overrides_update_does_not_mutate_input() -> None:
    a = set_style_override({}, "python", 1, foreground=0x111111)
    b = set_style_override(a, "python", 1, italic=True)
    assert a["python"]["1"] == {"foreground": 0x111111}
    assert b["python"]["1"] == {"foreground": 0x111111, "italic": True}


def test_clean_style_overrides_drops_junk() -> None:
    cleaned = clean_style_overrides(                                                                # SC3
        {
            "python": {
                "1": {"foreground": 0x123456, "bold": True},
                "2": {"foreground": "bad", "italic": "no"},
                "nope": {"bold": True},
                "300": {"bold": True},
            },
            "bad_lang": "not a dict",
            5: {"bad": True},
        }
    )
    assert cleaned == {"python": {"1": {"foreground": 0x123456, "bold": True}}}


def test_settings_style_overrides_roundtrip() -> None:
    s = AppSettings.from_dict(
        {"style_overrides": {"python": {"1": {"foreground": 0x123456, "bold": True}}}}        # SC4
    )
    assert s.style_overrides == {"python": {"1": {"foreground": 0x123456, "bold": True}}}
    restored = AppSettings.from_dict(s.to_dict())
    assert restored.style_overrides == s.style_overrides


# ------------------------------------------------------------- editor apply
def _python_editor(qtbot) -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(QsciLexerPython())
    return editor


def test_apply_override_colors_lexer(qtbot) -> None:
    editor = _python_editor(qtbot)
    editor.set_style_overrides({"1": {"foreground": 0xFF0000}})                               # SC5
    assert editor.lexer().color(1).name().lower() == "#ff0000"


def test_override_survives_theme_reapply(qtbot) -> None:
    from npp.core.theme import light_theme

    editor = _python_editor(qtbot)
    editor.set_style_overrides({"1": {"foreground": 0x00FF00}})
    editor.set_theme(light_theme())                                                           # SC6
    assert editor.lexer().color(1).name().lower() == "#00ff00"


def test_override_bold_italic(qtbot) -> None:
    editor = _python_editor(qtbot)
    editor.set_style_overrides({"1": {"bold": True, "italic": True}})                         # SC7
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETBOLD, 1) == 1
    assert editor.SendScintilla(QsciScintilla.SCI_STYLEGETITALIC, 1) == 1


# ------------------------------------------------------------- dialog + menu
def test_dialog_set_and_result(qtbot) -> None:
    dlg = StyleConfiguratorDialog(language_id="python")                                       # SC8
    qtbot.addWidget(dlg)
    assert dlg.language() == "python"
    assert dlg.style_list.count() > 0
    dlg.set_style(1, foreground=0xFF0000, bold=True)
    result = dlg.result_overrides()
    assert result["python"]["1"] == {"foreground": 0xFF0000, "bold": True}


def test_dialog_clear_and_language_switch(qtbot) -> None:
    dlg = StyleConfiguratorDialog(language_id="python")
    qtbot.addWidget(dlg)
    dlg.set_style(1, foreground=0xFF0000)
    dlg.clear_style(1)
    assert "python" not in dlg.result_overrides()
    dlg.select_language("cpp")
    assert dlg.language() == "cpp"
    assert LexerRegistry.lexer_for_name("cpp") is not None


def _settings_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Settings":
            return act.menu()
    raise AssertionError("Settings menu not found")


def test_style_configurator_menu_item(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    texts = [a.text().replace("&", "") for a in _settings_menu(win).actions()]
    assert any("Style Configurator" in t for t in texts)


def test_mainwindow_applies_overrides_for_language(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.style_overrides = {"python": {"1": {"foreground": 0x112233}}}
    state = win._current_state()
    win._apply_language(state, "python")
    assert state.editor.lexer().color(1).name().lower() == "#112233"
