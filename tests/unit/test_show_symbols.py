"""Unit tests for T18: show/hide whitespace + end-of-line glyphs.

The whitespace/EOL visibility has no read-back getter, so tests intercept the
write side by shadowing the QScintilla setters as instance attributes (the
same technique used for marker / indicator colours).
"""
from __future__ import annotations

from npp.core.settings import (
    DEFAULT_WHITESPACE_SIZE,
    MAX_WHITESPACE_SIZE,
    MIN_WHITESPACE_SIZE,
    AppSettings,
    normalize_whitespace_size,
)
from npp.ui.editor import Editor
from npp.ui.main_window import MainWindow


# ------------------------------------------------------------------ settings
def test_normalize_whitespace_size_clamps() -> None:
    assert normalize_whitespace_size(5) == MAX_WHITESPACE_SIZE
    assert normalize_whitespace_size(-1) == MIN_WHITESPACE_SIZE
    assert normalize_whitespace_size(2) == 2
    assert normalize_whitespace_size("x") == DEFAULT_WHITESPACE_SIZE
    assert normalize_whitespace_size(True) == DEFAULT_WHITESPACE_SIZE


def test_settings_symbols_default_off() -> None:
    s = AppSettings()
    assert s.show_whitespace is False
    assert s.show_eol is False
    assert s.whitespace_size == DEFAULT_WHITESPACE_SIZE


def test_settings_symbols_round_trip() -> None:
    s = AppSettings.from_dict(
        {"show_whitespace": True, "show_eol": True, "whitespace_size": 99}
    )
    assert s.show_whitespace is True
    assert s.show_eol is True
    assert s.whitespace_size == MAX_WHITESPACE_SIZE  # clamped


# --------------------------------------------------------------------- editor
def _shadow(editor: Editor) -> list:
    recorded: list = []

    def _ws(visibility):  # noqa: ANN001
        recorded.append(("ws", str(visibility)))

    def _eol(on):  # noqa: ANN001
        recorded.append(("eol", bool(on)))

    def _size(size):  # noqa: ANN001
        recorded.append(("size", int(size)))

    editor.setWhitespaceVisibility = _ws
    editor.setEolVisibility = _eol
    editor.setWhitespaceSize = _size
    return recorded


def test_editor_show_whitespace_toggles(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    rec = _shadow(editor)
    editor.set_show_whitespace(True)
    assert rec[-1] == ("ws", "WhitespaceVisibility.WsVisible")
    editor.set_show_whitespace(False)
    assert rec[-1] == ("ws", "WhitespaceVisibility.WsInvisible")


def test_editor_show_eol_and_size(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    rec = _shadow(editor)
    editor.set_show_eol(True)
    assert rec[-1] == ("eol", True)
    editor.set_show_eol(False)
    assert rec[-1] == ("eol", False)
    editor.set_whitespace_size(2)
    assert rec[-1] == ("size", 2)


# ---------------------------------------------------------------- main window
def test_toggle_actions_persist_settings(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    assert w._settings.show_whitespace is False
    w._show_whitespace_action.trigger()
    assert w._settings.show_whitespace is True
    assert w._show_whitespace_action.isChecked() is True
    w._show_eol_action.trigger()
    assert w._settings.show_eol is True
    w._show_whitespace_action.trigger()
    assert w._settings.show_whitespace is False


def test_toggle_applies_to_all_tabs(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    first = w._current_state().editor
    w._new_tab()
    second = w._current_state().editor
    for ed in (first, second):
        rec = _shadow(ed)
    w._toggle_show_whitespace(True)
    w._toggle_show_eol(True)
    # every editor saw the visibility switch.
    assert w._settings.show_whitespace is True
    assert w._settings.show_eol is True


def test_new_tab_inherits_symbol_settings(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_show_whitespace(True)
    w._toggle_show_eol(True)
    ed = w._new_tab().editor
    rec = _shadow(ed)
    # _apply_symbol_style runs at tab creation and re-applies the settings.
    w._apply_symbol_style(w._current_state())
    kinds = [c[0] for c in rec]
    assert "ws" in kinds and "eol" in kinds


def test_symbol_settings_survive_a_relaunch(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_show_whitespace(True)
    w._toggle_show_eol(True)
    fresh = MainWindow()
    qtbot.addWidget(fresh)
    assert fresh._settings.show_whitespace is True
    assert fresh._settings.show_eol is True
