"""Tests for P1-3 macro recorder/playback (checklist MC1-MC10)."""
from __future__ import annotations

from npp.core.macro import (
    MacroRecorder,
    MacroStep,
    append_key,
    append_text,
    steps_from_dicts,
    steps_to_dicts,
)
from npp.qt import QEvent, QKeyEvent, Qt
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def _key_event(key, text) -> QKeyEvent:
    return QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)


# ------------------------------------------------------------- pure core
def test_append_text_merges() -> None:
    steps = append_text([], "ab")
    steps = append_text(steps, "c")
    assert steps == [MacroStep("text", "abc")]                              # MC1


def test_append_key() -> None:
    steps = append_text([], "a")
    steps = append_key(steps, "enter")
    assert steps[-1] == MacroStep("key", "enter")                           # MC2
    assert len(steps) == 2


def test_steps_serialization_roundtrip() -> None:
    steps = [MacroStep("text", "hi"), MacroStep("key", "enter")]
    assert steps_from_dicts(steps_to_dicts(steps)) == steps                 # MC3
    # junk entries dropped
    assert steps_from_dicts([{"kind": "text", "value": "a"}, {"bad": 1}, 5]) == [
        MacroStep("text", "a")
    ]


def test_recorder_start_stop() -> None:
    rec = MacroRecorder()
    rec.record_text("ignored")  # not recording
    assert rec.steps == []
    rec.start()                                                             # MC4
    assert rec.recording is True and rec.steps == []
    rec.record_text("x")
    rec.stop()                                                              # MC5
    assert rec.recording is False
    assert rec.steps == [MacroStep("text", "x")]


# ------------------------------------------------------------------- UI
def test_event_filter_records_keys(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    win._on_macro_start()                                                   # MC6
    win.eventFilter(state.editor, _key_event(Qt.Key.Key_A, "a"))
    assert win._macro_recorder.steps == [MacroStep("text", "a")]


def test_playback_inserts_text(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    win._on_macro_start()
    for ch in "abc":
        win.eventFilter(state.editor, _key_event(Qt.Key.Key_A, ch))
    win._on_macro_stop()
    state.editor.setText("")
    state.editor.setCursorPosition(0, 0)
    assert win._play_macro() >= 1                                          # MC7
    assert state.editor.text() == "abc"


def test_playback_enter_key(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    win._on_macro_start()
    win.eventFilter(state.editor, _key_event(Qt.Key.Key_Return, "\r"))      # MC8
    win._on_macro_stop()
    state.editor.setText("")
    state.editor.setCursorPosition(0, 0)
    win._play_macro()
    assert "\n" in state.editor.text()


def test_playback_empty_is_noop(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("keep")
    state.editor.setCursorPosition(0, 0)
    assert win._play_macro() == 0                                          # MC9
    assert state.editor.text() == "keep"


def test_macro_menu_items(qtbot) -> None:
    win = _win(qtbot)
    tools = None
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Tools":
            tools = act.menu()
            break
    texts: list[str] = []
    for act in tools.actions():
        if act.menu() is not None:
            texts.extend(a.text().replace("&", "") for a in act.menu().actions())
    for label in ("Start Recording", "Stop Recording", "Play Macro", "Clear Macro"):
        assert label in texts, label                                       # MC10
