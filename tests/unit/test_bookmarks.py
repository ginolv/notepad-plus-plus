"""Tests for P0-5 bookmarks (checklist K1-K10)."""
from __future__ import annotations

from npp.ui.editor import Editor
from npp.ui.main_window import MainWindow


def _editor(qtbot) -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setup_bookmarks()
    editor.setText("line0\nline1\nline2\nline3\nline4\nline5")
    return editor


def test_toggle_bookmark(qtbot) -> None:
    editor = _editor(qtbot)
    assert editor.toggle_bookmark(2) is True            # K1
    assert editor.has_bookmark(2) is True
    assert editor.toggle_bookmark(2) is False           # K2
    assert editor.has_bookmark(2) is False


def test_next_bookmark(qtbot) -> None:
    editor = _editor(qtbot)
    editor.set_bookmark(1)
    editor.set_bookmark(5)
    assert editor.next_bookmark(0) == 1                 # K3


def test_next_bookmark_wraps(qtbot) -> None:
    editor = _editor(qtbot)
    editor.set_bookmark(1)
    editor.set_bookmark(5)
    assert editor.next_bookmark(5) == 1                 # K4 wraps


def test_prev_bookmark(qtbot) -> None:
    editor = _editor(qtbot)
    editor.set_bookmark(1)
    editor.set_bookmark(5)
    assert editor.prev_bookmark(3) == 1                 # K5
    assert editor.prev_bookmark(0) == 5                 # wraps


def test_clear_bookmarks(qtbot) -> None:
    editor = _editor(qtbot)
    editor.set_bookmark(1)
    editor.set_bookmark(3)
    assert editor.clear_bookmarks() == 2                # K6
    assert editor.bookmarked_lines() == []
    assert editor.next_bookmark(0) is None


def test_bookmark_slot_independent(qtbot) -> None:
    editor = _editor(qtbot)                              # K7
    editor.setup_breakpoints()
    editor.setup_line_labels(0xFFC107)
    editor.set_breakpoint(1)
    editor.set_line_label(1)
    editor.toggle_bookmark(1)
    assert editor.has_bookmark(1) is True
    assert editor.has_breakpoint(1) is True
    assert editor.line_label(1) is True
    editor.toggle_bookmark(1)
    assert editor.has_bookmark(1) is False
    assert editor.has_breakpoint(1) is True
    assert editor.line_label(1) is True


def test_bookmarked_lines_bitmask_traversal(qtbot) -> None:
    editor = _editor(qtbot)                              # K8
    editor.set_bookmark(4)
    editor.set_bookmark(0)
    assert editor.bookmarked_lines() == [0, 4]


def _search_menu(win: MainWindow):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Search":
            return act.menu()
    raise AssertionError("Search menu not found")


def _menu_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        if act.menu() is not None:
            out.extend(_menu_texts(act.menu()))
        else:
            out.append(act.text().replace("&", ""))
    return out


def test_bookmark_menu_items(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    texts = _menu_texts(_search_menu(win))
    for label in (
        "Toggle Bookmark", "Next Bookmark", "Previous Bookmark", "Clear Bookmarks",
    ):
        assert any(label in t for t in texts), label            # K9


def test_bookmark_ui_toggle_and_navigate(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd")
    state.editor.setCursorPosition(1, 0)
    win._on_bookmark_toggle()                                    # K10
    win._on_bookmark_toggle()
    assert state.editor.has_bookmark(1) is False
    win._on_bookmark_toggle()
    assert state.editor.has_bookmark(1) is True
    state.editor.setCursorPosition(3, 0)
    win._on_bookmark_next()          # wraps to 1
    assert state.editor.getCursorPosition()[0] == 1
