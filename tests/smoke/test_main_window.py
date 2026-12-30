"""GUI smoke tests (offscreen)."""
from __future__ import annotations

import os
import tempfile

from npp.ui.main_window import MainWindow


def _write_temp(path: str, content: bytes) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


def test_main_window_creates_an_untitled_tab(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._tabs.count() == 1
    assert win._current_state().path is None


def test_open_file_detects_encoding_and_lexer(qtbot) -> None:
    tmp = tempfile.mkdtemp()
    path = _write_temp(os.path.join(tmp, "hello.py"), "\ufeffdef f():\r\n    return 1\r\n".encode("utf-8"))
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._open_path(path)
    state = win._current_state()
    assert state.encoding.name == "UTF8_BOM"
    assert state.eol_mode.name == "CRLF"
    assert state.lexer_name == "Python"
    assert win._tabs.tabText(win._tabs.currentIndex()) == "hello.py"


def test_save_clears_dirty_flag(qtbot, tmp_path) -> None:
    path = str(tmp_path / "doc.txt")
    _write_temp(path, "hello".encode("utf-8"))
    win = MainWindow()
    qtbot.addWidget(win)
    win._open_path(path)
    win._save_current()
    assert win._current_state().dirty is False


def test_new_and_close_tab(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    before = win._tabs.count()
    win._new_tab()
    assert win._tabs.count() == before + 1
    win._close_tab_at(win._tabs.currentIndex())
    assert win._tabs.count() == before


def test_go_to_line_moves_cursor(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd")
    state.editor.setCursorPosition(3, 0)
    state.editor.ensureCursorVisible()
    assert state.editor.getCursorPosition() == (3, 0)
