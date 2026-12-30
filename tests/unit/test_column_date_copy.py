"""Tests for P0-12 column editor / date-time insert / copy marked lines (D1-D10)."""
from __future__ import annotations

import datetime

from npp.core import coledit, lineops, texttools
from npp.ui.main_window import MainWindow


class FakeClipboard:
    def __init__(self) -> None:
        self.text = ""

    def set_text(self, text: str) -> None:
        self.text = text

    def get_text(self) -> str:
        return self.text


def _win(qtbot, clipboard: FakeClipboard | None = None) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    win.services.clipboard = clipboard or FakeClipboard()
    return win


NOW = datetime.datetime(2026, 12, 26, 7, 5, 9)


# ------------------------------------------------------------- pure core
def test_format_datetime_short_long() -> None:
    assert texttools.format_datetime("short", now=NOW) == "2026-12-26 07:05"  # D1
    assert texttools.format_datetime("long", now=NOW) == "2026-12-26 07:05:09"  # D2
    assert texttools.format_datetime("custom", now=NOW, pattern="%Y") == "2026"


def test_column_insert() -> None:
    text = "a\nbb\nccc"
    assert coledit.column_insert(text, 0, 2, 1, "X") == "aX\nbXb\ncXcc"       # D4


def test_column_insert_pads_short_lines() -> None:
    assert coledit.column_insert("a\nb", 0, 1, 3, "X") == "a  X\nb  X"
    assert coledit.column_insert("a\nb", 0, 1, 3, "X", pad=False) == "a\nb"


def test_column_fill_numbers() -> None:
    assert coledit.column_fill_numbers("a\nb\nc", 0, 2, start=1, step=1, column=0) == "1a\n2b\n3c"  # D5
    assert coledit.column_fill_numbers("a\nb", 0, 1, start=10, step=5, column=1) == "a10\nb15"


def test_extract_and_delete_lines() -> None:
    assert lineops.extract_lines("a\nb\nc\nd", [1, 3]) == "b\nd"
    assert lineops.delete_lines("a\nb\nc\nd", [1, 3]) == "a\nc"


# ------------------------------------------------------------------- UI
def test_insert_datetime_ui_short_and_long(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("")
    state.editor.setCursorPosition(0, 0)
    win._on_insert_datetime("short", now=NOW)                                # D1
    assert state.editor.text() == "2026-12-26 07:05"
    state.editor.setText("")
    state.editor.setCursorPosition(0, 0)
    win._on_insert_datetime("long", now=NOW)                                 # D2
    assert state.editor.text() == "2026-12-26 07:05:09"


def test_insert_datetime_replaces_selection(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("xx")
    state.editor.setSelection(0, 0, 0, 2)
    win._on_insert_datetime("short", now=NOW)                                # D3
    assert state.editor.text() == "2026-12-26 07:05"


def test_column_editor_apply_text(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc")
    state.editor.setSelection(0, 0, 2, 1)
    assert win._apply_column_editor(mode="text", text="X", column=0) is True  # D4
    assert state.editor.text() == "Xa\nXb\nXc"


def test_column_editor_apply_numbers(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc")
    state.editor.setSelection(0, 0, 2, 1)
    assert win._apply_column_editor(mode="numbers", start=1, step=1, column=1) is True  # D5
    assert state.editor.text() == "a1\nb2\nc3"


def test_column_editor_empty_text_is_noop(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb")
    assert win._apply_column_editor(mode="text", text="") is False            # D10
    assert state.editor.text() == "a\nb"


def test_copy_marked_lines(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd")
    state.editor.set_marker_pen(0)
    state.editor.set_marker_pen(2)
    win._on_copy_marked_lines()                                              # D6
    assert cb.text == "a\nc"


def test_cut_marked_lines(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd")
    state.editor.set_marker_pen(1)
    state.editor.set_marker_pen(3)
    win._on_cut_marked_lines()                                               # D7
    assert cb.text == "b\nd"
    assert state.editor.text() == "a\nc"
    assert state.editor.marked_lines() == []


def test_copy_selection(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("hello world")
    state.editor.setSelection(0, 0, 0, 5)
    win._on_copy_selection()                                                 # D8
    assert cb.text == "hello"


def test_copy_marked_lines_without_marks_is_noop(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("a")
    win._on_copy_marked_lines()
    assert cb.text == ""


def _all_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        out.append(act.text().replace("&", ""))
        if act.menu() is not None:
            out.extend(_all_texts(act.menu()))
    return out


def _menu(win, name: str):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == name:
            return act.menu()
    raise AssertionError(f"{name} menu not found")


def test_p0_12_menu_items(qtbot) -> None:
    win = _win(qtbot)
    edit_texts = _all_texts(_menu(win, "Edit"))                              # D9
    assert any("Insert Date/Time (short)" in t for t in edit_texts)
    assert any("Insert Date/Time (long)" in t for t in edit_texts)
    assert any("Column Editor" in t for t in edit_texts)
    assert any("Copy Selection to Clipboard" in t for t in edit_texts)
    search_texts = _all_texts(_menu(win, "Search"))
    assert any("Copy Marked Lines" in t for t in search_texts)
    assert any("Cut Marked Lines" in t for t in search_texts)
