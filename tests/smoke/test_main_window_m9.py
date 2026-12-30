"""GUI smoke tests for the M9 update-check wiring (offscreen)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from npp.qt import QAction
from npp.ui.main_window import MainWindow

APP_NAME = "notepad-plus-plus"


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    monkeypatch.setenv("NPP_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path


def _config_dir() -> Path:
    return Path(os.environ["NPP_CONFIG_DIR"]) / APP_NAME


def _manifest(version="0.2.0", **channel_extra):
    stable = {"version": version, "downloadUrl": "https://example.com/npp.tar.gz"}
    stable.update(channel_extra)
    return {
        "schemaVersion": 1,
        "app": APP_NAME,
        "channels": {"stable": stable},
    }


def _find_action(win, text_part: str) -> QAction | None:
    for action in win.menuBar().actions():
        if not action.menu():
            continue
        for sub in action.menu().actions():
            if text_part in sub.text():
                return sub
    return None


def test_help_menu_has_check_for_updates(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    action = _find_action(win, "Check for Updates")
    assert action is not None
    assert "Check for Updates" in action.text()


def test_check_update_reports_missing_manifest(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    report = win._on_check_update()
    assert "Update check failed" in report
    assert "manifest not found" in report


def test_check_update_reports_available(qtbot):
    config = _config_dir()
    config.mkdir(parents=True, exist_ok=True)
    (config / "update-manifest.json").write_text(
        json.dumps(_manifest("0.2.0")), encoding="utf-8"
    )
    win = MainWindow()
    qtbot.addWidget(win)
    report = win._on_check_update()
    assert "Update available: 0.2.0" in report
    # status bar carries the first line
    assert "Update available: 0.2.0" in win.statusBar().currentMessage()


def test_check_update_up_to_date(qtbot):
    config = _config_dir()
    config.mkdir(parents=True, exist_ok=True)
    (config / "update-manifest.json").write_text(
        json.dumps(_manifest("0.1.0")), encoding="utf-8"
    )
    win = MainWindow()
    qtbot.addWidget(win)
    report = win._on_check_update()
    assert "Up to date." in report


def test_check_update_candidate_falls_back_to_stable(qtbot):
    from npp.core.settings import CHANNEL_CANDIDATE

    config = _config_dir()
    config.mkdir(parents=True, exist_ok=True)
    (config / "update-manifest.json").write_text(
        json.dumps(_manifest("0.2.0")), encoding="utf-8"
    )
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.update_channel = CHANNEL_CANDIDATE
    report = win._on_check_update()
    # candidate channel not published -> stable used, still reports the update
    assert "Update available: 0.2.0" in report
    assert "on channel 'stable'" in report
