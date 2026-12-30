"""Regression tests: opening a missing file from the recent-files list.

Clicking a stale recent-files entry used to raise ``NppError`` inside the
triggered-lambda and crash the app; the entry also stayed in the list.
"""
from __future__ import annotations

from unittest.mock import patch

from PyQt6.QtWidgets import QMessageBox

from npp.ui.main_window import MainWindow


def _open_two(win: MainWindow, tmp_path) -> None:
    for name in ("a.txt", "b.txt"):
        path = tmp_path / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        assert win._open_path(str(path)) is True


def test_open_missing_file_returns_false_no_crash(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    missing = str(tmp_path / "gone.txt")
    # Must not raise -- returns False instead.
    assert win._open_path(missing) is False


def test_open_missing_file_prunes_recent_list(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_two(win, tmp_path)
    missing = str(tmp_path / "a.txt")
    (tmp_path / "a.txt").unlink()
    assert missing in win._settings.recent_files
    with patch.object(QMessageBox, "warning"):
        win._open_path(missing)
    assert missing not in win._settings.recent_files
    # the surviving entry is untouched
    assert str(tmp_path / "b.txt") in win._settings.recent_files


def test_open_missing_file_rebuilds_menu_without_entry(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_two(win, tmp_path)
    (tmp_path / "a.txt").unlink()
    with patch.object(QMessageBox, "warning"):
        win._open_path(str(tmp_path / "a.txt"))
    labels = [a.text() for a in win._recent_menu.actions()]
    assert not any("a.txt" in lbl for lbl in labels)


def test_open_existing_file_still_records_recent(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_two(win, tmp_path)
    assert win._settings.recent_files[0] == str(tmp_path / "b.txt")
