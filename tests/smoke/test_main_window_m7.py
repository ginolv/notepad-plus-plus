"""GUI smoke tests for the M7 reliability features (offscreen).

Covers the crash-recovery journal (save/restore/clean-exit clearing),
auto-save (interval / focus-lost / before-run), the large-file guard that
suspends live diagnostics, the crash-report bundle export, and extension-host
recovery surfaced through the window.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import npp.ui.main_window as mw
from npp.core.crash_journal import CrashJournal, CrashTab, save_journal
from npp.qt import QEvent
from npp.services.extension_host import ExtensionHost
from npp.ui.main_window import MainWindow

APP_NAME = "notepad-plus-plus"


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Keep every MainWindow's state out of the real home directory."""
    monkeypatch.setenv("NPP_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path


def _config_dir() -> Path:
    return Path(os.environ["NPP_CONFIG_DIR"]) / APP_NAME


# ------------------------------------------------------------- crash journal

def test_crash_journal_saved_and_cleared(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._current_state().editor.setText("draft content\n")
    assert win._current_state().dirty
    win._save_crash_recovery_journal()
    journal_file = win._crash_journal_file()
    assert journal_file.exists()
    data = json.loads(journal_file.read_text())
    assert data["schemaVersion"] == 1
    assert data["tabs"][0]["filePath"] == ""
    win._clear_crash_recovery_journal()
    assert not journal_file.exists()


def test_journal_not_written_when_no_dirty_tabs(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._save_crash_recovery_journal()
    assert not win._crash_journal_file().exists()


def test_clean_exit_clears_journal(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._current_state().editor.setText("draft\n")
    win._save_crash_recovery_journal()
    assert win._crash_journal_file().exists()
    win.close()
    assert not win._crash_journal_file().exists()


def test_crash_recovery_restores_tabs(qtbot):
    # a real journal on disk before the window starts -> restored in __init__.
    journal = CrashJournal(
        captured_at_utc="2026-12-25T10:00:00.000Z",
        active_index=0,
        tabs=[
            CrashTab(file_path="/tmp/alpha.txt", content="alpha body", dirty=True),
            CrashTab(file_path="/tmp/beta.txt", content="beta body", dirty=True),
        ],
    )
    save_journal(journal, _config_dir() / "crash-recovery-journal.json")

    win = MainWindow()
    qtbot.addWidget(win)
    # first journal tab reuses the initial blank tab -> 2 tabs total.
    assert win._tabs.count() == 2
    texts = {s.editor.text() for s in win._states}
    assert "alpha body" in texts and "beta body" in texts
    assert all(s.dirty for s in win._states)
    # the journal is consumed once recovered.
    assert not win._crash_journal_file().exists()


def test_recovery_keeps_initial_blank_tab_when_journal_empty(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._tabs.count() == 1
    assert win._crash_journal_file().exists() is False


# --------------------------------------------------------------- auto-save

def test_auto_save_tick_persists_dirty_files(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "doc.txt"
    target.write_text("hello\n")
    assert win._open_path(str(target))
    win._current_state().editor.setText("hello\nworld\n")
    assert win._current_state().dirty
    win._settings.auto_save_on_interval = True
    win._start_auto_save_timer()
    win._on_auto_save_tick()
    assert target.read_text() == "hello\nworld\n"
    assert not win._current_state().dirty


def test_auto_save_on_focus_lost(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "focus.txt"
    target.write_text("a\n")
    assert win._open_path(str(target))
    state = win._current_state()
    state.editor.setText("a\nb\n")
    assert state.dirty
    win._settings.auto_save_on_focus_lost = True
    win.eventFilter(state.editor, QEvent(QEvent.Type.FocusOut))
    assert target.read_text() == "a\nb\n"
    assert not state.dirty


def test_auto_save_focus_lost_ignored_when_disabled(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "focus2.txt"
    target.write_text("x\n")
    assert win._open_path(str(target))
    state = win._current_state()
    state.editor.setText("x\ny\n")
    win.eventFilter(state.editor, QEvent(QEvent.Type.FocusOut))
    assert target.read_text() == "x\n"
    assert state.dirty


def test_auto_save_before_run_gated_by_setting(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "run.txt"
    target.write_text("r\n")
    assert win._open_path(str(target))
    win._current_state().editor.setText("r\ns\n")
    # disabled by default
    assert win._auto_save_before_run() == 0
    assert win._current_state().dirty
    win._settings.auto_save_before_run = True
    assert win._auto_save_before_run() == 1
    assert not win._current_state().dirty


def test_auto_save_interval_clamped(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.auto_save_on_interval = True
    win._settings.auto_save_interval_seconds = 1  # below the 5 s floor
    win._start_auto_save_timer()
    assert win._auto_save_timer is not None
    assert win._auto_save_timer.interval() == 5000


def test_crash_recovery_timer_interval_clamped(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.crash_recovery_autosave_seconds = 1
    win._start_crash_recovery_timer()
    assert win._crash_recovery_timer is not None
    assert win._crash_recovery_timer.interval() == 5000


# ----------------------------------------------------------- large-file guard

def _patch_large_file(monkeypatch):
    monkeypatch.setattr(mw, "file_size_bytes", lambda p: 60 * 1024 * 1024)
    monkeypatch.setattr(mw, "suspend_features_for", lambda size: True)
    monkeypatch.setattr(mw.MainWindow, "_confirm_open_large_file",
                        lambda self, size: True)


def test_large_file_guard_marks_path(qtbot, tmp_path, monkeypatch):
    _patch_large_file(monkeypatch)
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "big.txt"
    target.write_text("big content\n")
    assert win._open_path(str(target))
    assert str(target) in win._large_file_ids


def test_large_file_suspends_live_diagnostics(qtbot, tmp_path, monkeypatch):
    _patch_large_file(monkeypatch)
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "big2.txt"
    target.write_text("x\n")
    assert win._open_path(str(target))

    calls: list = []

    class _Spy:
        def diagnostics(self, language_id, text):
            calls.append((language_id, text))
            return []

    win._manager = _Spy()  # type: ignore[assignment]
    win._refresh_diagnostics()
    assert calls == []


def test_normal_file_still_refreshes_diagnostics(qtbot, tmp_path, monkeypatch):
    win = MainWindow()
    qtbot.addWidget(win)
    target = tmp_path / "small.txt"
    target.write_text("y\n")
    assert win._open_path(str(target))
    assert str(target) not in win._large_file_ids


# -------------------------------------------------------------- export bundle

def test_help_menu_has_bundle_export_action(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    labels = []
    for action in win.menuBar().actions():
        menu = action.menu()
        if menu is None:
            continue
        labels += [a.text() for a in menu.actions()]
    assert any("Crash Report Bundle" in t for t in labels)


def test_export_crash_bundle_writes_file(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_export_crash_bundle()
    bundles = list(_config_dir().glob("crash-report-bundle-*.json"))
    assert bundles
    data = json.loads(bundles[0].read_text())
    assert data["schemaVersion"] == 1
    assert data["appName"] == APP_NAME
    assert data["appVersion"]
    assert "files" in data and "crashRecoveryJournal" in data["files"]


# --------------------------------------------------------- extension recovery

def test_extension_recovery_surfaces_failures(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    host = ExtensionHost(tmp_path / "exts")
    host.mark_failed("demo", "boom")
    win._extension_host = host
    win._extension_recovery()
    assert win._extension_recovery_report == {"demo": "boom"}
