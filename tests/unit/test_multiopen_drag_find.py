"""Multi-file open, drag & drop, and find-box pre-fill (feature 4).

* The Open File dialog picks multiple files and opens each one.
* Dropping external files (single or several) onto the window opens them.
* With an active selection, opening Find/Replace pre-fills the Find box with
  the selected text.
"""
from __future__ import annotations

from pathlib import Path

from npp.qt import QDropEvent, QEvent, QMimeData, QPointF, Qt, QUrl
from npp.ui.main_window import MainWindow


def _open_names(win: MainWindow) -> set[str]:
    return {Path(s.path).name for s in win._states if s.path}


def _open_one(win: MainWindow, tmp_path, name: str) -> str:
    path = tmp_path / name
    path.write_text(f"# {name}\n", encoding="utf-8")
    assert win._open_path(str(path)) is True
    return str(path)


def test_open_file_dialog_multiselect(qtbot, tmp_path, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("a\n", encoding="utf-8")
    b.write_text("b\n", encoding="utf-8")
    monkeypatch.setattr(
        "npp.ui.main_window.QFileDialog.getOpenFileNames",
        lambda *args, **kwargs: ([str(a), str(b)], ""),
    )
    before = win._tabs.count()
    win._open_file()
    # both picked files are open (the first may reuse the initial untitled tab).
    assert _open_names(win) >= {"a.txt", "b.txt"}
    assert win._tabs.count() >= before + 1


def test_open_file_dialog_empty_selection_noop(qtbot, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    monkeypatch.setattr(
        "npp.ui.main_window.QFileDialog.getOpenFileNames",
        lambda *args, **kwargs: ([], ""),
    )
    before = win._tabs.count()
    win._open_file()
    assert win._tabs.count() == before


def test_drop_event_opens_multiple_files(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("a\n", encoding="utf-8")
    b.write_text("b\n", encoding="utf-8")
    before = win._tabs.count()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(a)), QUrl.fromLocalFile(str(b))])
    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop,
    )
    win.dropEvent(event)
    # every dropped file is open (multi-file drag).
    assert _open_names(win) >= {"a.txt", "b.txt"}


def test_selection_prefills_find_box(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_one(win, tmp_path, "a.txt")
    editor = win._states[win._tabs.currentIndex()].editor
    editor.setText("hello world\n")
    editor.setSelection(0, 0, 0, 5)  # select "hello"
    assert win._selection_for_find() == "hello"
    win._on_find_replace()
    dlg = win._find_dialog
    assert dlg is not None
    assert dlg.needle() == "hello"


def test_no_selection_leaves_find_empty(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_one(win, tmp_path, "a.txt")
    editor = win._states[win._tabs.currentIndex()].editor
    editor.setText("hello world\n")
    assert win._selection_for_find() == ""
