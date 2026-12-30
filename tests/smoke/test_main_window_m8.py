"""GUI smoke tests for the M8 debug features (offscreen).

Covers the Debug menu, breakpoint toggling (store + marker), the run/stop/step
wiring against a fake GDB/MI server, breakpoint application, the debug panel and
the clean-exit debugger shutdown.  No real gdb is required.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from npp.services.debugger import GdbMiSession
from npp.ui.main_window import MainWindow

APP_NAME = "notepad-plus-plus"
FAKE_GDB = str(Path(__file__).resolve().parent.parent / "fakes" / "fake_gdb.py")


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Keep every MainWindow's state out of the real home directory."""
    monkeypatch.setenv("NPP_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path


@pytest.fixture
def program(tmp_path) -> Path:
    prog = tmp_path / "prog"
    prog.write_text("not really an executable\n")
    return prog


@pytest.fixture
def fake_session():
    sess = GdbMiSession(gdb_command=FAKE_GDB)
    yield sess
    sess.shutdown()


# ------------------------------------------------------------- menu / actions

def test_debug_menu_actions_present(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    assert set(win._debug_actions) == {
        "toggleBreakpoint", "panel", "run", "stop", "stepInto", "stepOver", "stepOut",
    }
    # run is enabled initially; stop / step are gated on a live session.
    assert win._debug_actions["run"].isEnabled()
    assert not win._debug_actions["stop"].isEnabled()
    assert not win._debug_actions["stepInto"].isEnabled()
    # shortcut strings survive on the actions.
    assert win._debug_actions["toggleBreakpoint"].shortcut().toString() == "F9"
    assert win._debug_actions["panel"].shortcut().toString() == "Ctrl+Shift+D"


def test_toggle_breakpoint_sets_store_and_marker(qtbot, isolated_config):
    win = MainWindow()
    qtbot.addWidget(win)
    win._current_state().editor.setText("a\nb\nc\nd\ne\n")
    win._current_state().editor.setCursorPosition(2, 0)  # 0-based line 2 -> 1-based 3
    win._on_debug_toggle_breakpoint()
    assert win._breakpoints.is_set("", 3)
    assert win._current_state().editor.has_breakpoint(2)
    win._on_debug_toggle_breakpoint()
    assert not win._breakpoints.is_set("", 3)
    assert not win._current_state().editor.has_breakpoint(2)


def test_toggle_breakpoint_tracks_path(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "doc.txt"
    target.write_text("a\nb\nc\n")
    assert win._open_path(str(target))
    win._current_state().editor.setCursorPosition(1, 0)
    win._on_debug_toggle_breakpoint()
    assert win._breakpoints.all() == [(str(target), 2)]
    # markers are repainted for the open document.
    assert win._current_state().editor.has_breakpoint(1)


def test_breakpoints_dropped_when_last_tab_closes(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "gone.txt"
    target.write_text("a\nb\nc\n")
    assert win._open_path(str(target))
    win._current_state().editor.setCursorPosition(0, 0)
    win._on_debug_toggle_breakpoint()
    assert len(win._breakpoints) == 1
    win._close_tab_at(win._tabs.currentIndex())
    assert len(win._breakpoints) == 0


# ------------------------------------------------------------- run / stop

def test_run_without_executable_is_noop(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_debug_run()  # headless: no file dialog, no crash
    assert not win._debugger.is_running()


def test_run_starts_session_and_menu_stop_interrupts(qtbot, program, fake_session):
    win = MainWindow()
    qtbot.addWidget(win)
    win._debugger = fake_session
    win._debug_executable = str(program)
    win._on_debug_run()
    assert win._debugger.is_running()
    assert "running" in win.statusBar().currentMessage().lower()
    # menu Stop only interrupts -- the debugger session stays alive (C++).
    win._on_debug_stop()
    assert win._debugger.is_running()
    assert "stopped" in win.statusBar().currentMessage().lower()
    # a hard stop (Debug Panel Stop) terminates it.
    win._debug_stop_process()
    assert not win._debugger.is_running()


def test_run_with_breakpoints_applied(qtbot, program, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    win._debugger = GdbMiSession(gdb_command=FAKE_GDB)
    target = tmp_path / "dbg.c"
    target.write_text("int main() { return 0; }\n")
    assert win._open_path(str(target))
    win._current_state().editor.setCursorPosition(0, 0)
    win._on_debug_toggle_breakpoint()
    win._debug_executable = str(program)
    win._on_debug_run()
    # the breakpoint was pushed to the debugger during start.
    assert win._debugger.is_running()
    win._debugger.shutdown()
    assert not win._debugger.is_running()


def test_step_requires_live_session(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_debug_step_into()
    win._on_debug_step_over()
    win._on_debug_step_out()
    # no session -> no crash; status reports the gate.
    assert "Start the debugger" in win.statusBar().currentMessage()


def test_step_over_updates_stop_line(qtbot, program, fake_session):
    win = MainWindow()
    qtbot.addWidget(win)
    win._debugger = fake_session
    win._debug_executable = str(program)
    win._on_debug_run()
    win._on_debug_step_over()
    assert fake_session.stop_reason() == "end-stepping-range"


# ------------------------------------------------------------- panel / exit

def test_debug_panel_opens_headless(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_debug_open_panel()
    assert win._debug_panel is not None
    assert win._debug_panel._breakpoint_list is not None


def test_debug_panel_reflects_breakpoints(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "p.c"
    target.write_text("a\nb\nc\n")
    assert win._open_path(str(target))
    win._current_state().editor.setCursorPosition(1, 0)
    win._on_debug_toggle_breakpoint()
    win._on_debug_open_panel()
    items = [win._debug_panel._breakpoint_list.item(i).text()
             for i in range(win._debug_panel._breakpoint_list.count())]
    assert any("p.c:2" in text for text in items)


def test_close_event_shuts_down_debugger(qtbot, program, fake_session):
    win = MainWindow()
    qtbot.addWidget(win)
    win._debugger = fake_session
    win._debug_executable = str(program)
    win._on_debug_run()
    assert win._debugger.is_running()
    win.close()
    assert not win._debugger.is_running()
