"""Batch-close confirmation (Yes to All / No to All).

Closing two or more dirty documents shows a single "Yes to All / No to All /
Cancel" box instead of asking per document.  A single dirty document keeps the
per-file Save/Discard/Cancel prompt; a clean batch closes without any prompt.
"""
from __future__ import annotations

from npp.qt import QMessageBox
from npp.ui.main_window import MainWindow


def _open_files(win: MainWindow, tmp_path, names=("a.txt", "b.txt", "c.txt")) -> None:
    for name in names:
        path = tmp_path / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        assert win._open_path(str(path)) is True


def _mark_dirty(win: MainWindow, indices) -> None:
    for i in indices:
        win._states[i].dirty = True


def test_batch_yes_to_all_saves_every_dirty(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    _mark_dirty(win, [0, 2])  # tab 1 is clean
    saved = []
    monkeypatch.setattr(win, "_confirm_batch_close", lambda n: "yes_all")
    monkeypatch.setattr(win, "_save_current", lambda: saved.append(1) or True)
    win._close_all_tabs()
    assert len(saved) == 2  # both dirty documents saved
    assert win._tabs.count() == 1  # a fresh tab remains


def test_batch_no_to_all_discards_without_saving(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    _mark_dirty(win, [0, 1, 2])
    saved = []
    monkeypatch.setattr(win, "_confirm_batch_close", lambda n: "no_all")
    monkeypatch.setattr(win, "_save_current", lambda: saved.append(1) or True)
    win._close_all_tabs()
    assert saved == []  # nothing saved
    assert win._tabs.count() == 1


def test_batch_cancel_aborts_close(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    _mark_dirty(win, [0, 1])
    monkeypatch.setattr(win, "_confirm_batch_close", lambda n: "cancel")
    win._close_all_tabs()
    assert win._tabs.count() == 3  # nothing closed


def test_batch_confirm_shown_once_for_multiple_dirty(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    _mark_dirty(win, [0, 2])
    seen = []
    monkeypatch.setattr(win, "_confirm_batch_close", lambda n: seen.append(n) or "no_all")
    win._close_all_tabs()
    assert seen == [2]  # one decision for the two dirty documents


def test_single_dirty_keeps_per_file_prompt(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    _mark_dirty(win, [1])
    asked = []
    monkeypatch.setattr(
        "npp.ui.main_window.QMessageBox.question",
        lambda *a, **k: asked.append(1) or QMessageBox.StandardButton.Discard,
    )
    win._close_all_tabs()
    assert asked == [1]  # one per-file prompt for the single dirty document
    assert win._tabs.count() == 1


def test_clean_batch_closes_without_prompt(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    asked = []
    monkeypatch.setattr(
        "npp.ui.main_window.QMessageBox.question",
        lambda *a, **k: asked.append(1) or QMessageBox.StandardButton.Discard,
    )
    win._close_all_tabs()  # no dirty document -> no prompt at all
    assert asked == []
    assert win._tabs.count() == 1
