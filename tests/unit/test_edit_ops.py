"""Integration tests for the P0 Edit-menu line/case/sort/comment actions."""
from __future__ import annotations

from npp.qt import QAction
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def _menu_actions(menu) -> list[QAction]:
    actions: list[QAction] = []
    for act in menu.actions():
        if act.menu() is not None:
            actions.extend(_menu_actions(act.menu()))
        else:
            actions.append(act)
    return actions


def _edit_menu(win: MainWindow):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Edit":
            return act.menu()
    raise AssertionError("Edit menu not found")


def _find(win: MainWindow, needle: str) -> QAction | None:
    for act in _menu_actions(_edit_menu(win)):
        if needle in act.text().replace("&", ""):
            return act
    return None


def test_edit_menu_p0_items_present(qtbot) -> None:
    win = _win(qtbot)
    for label in (
        "Duplicate Line", "Move Line Up", "Move Line Down", "Split Lines",
        "Join Lines", "Transpose Lines",
        # KB261227 phase 2: case conversion / comment moved to Format;
        # sort / cleanup families live in Format too (see test_menu_structure).
    ):
        assert _find(win, label) is not None, label


def test_format_menu_holds_moved_families(qtbot) -> None:
    """KB261227 phase 2: sort + cleanup live in Format now."""
    win = _win(qtbot)
    fmt = None
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Format":
            fmt = act.menu()
            break
    assert fmt is not None
    actions = _menu_actions(fmt)
    texts = [a.text().replace("&", "") for a in actions]
    for label in (
        "Lexicographic Ascending", "Lexicographic Descending",
        "Case-insensitive Ascending", "Integer Ascending",
        "By Length Ascending", "Reverse Order", "Randomly",
        "Remove Consecutive Duplicate Lines", "Remove Any Duplicate Lines",
        "Remove Empty Lines",
    ):
        assert any(label in t for t in texts), label
    # Insert Blank Line Above/Below intentionally stays in Edit (round 2).


def test_duplicate_line_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc")
    state.editor.setCursorPosition(1, 0)
    win._on_edit_duplicate_line()
    assert state.editor.text() == "a\nb\nb\nc"
    assert state.dirty is True


def test_move_line_up_down_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc")
    state.editor.setCursorPosition(1, 0)
    win._on_edit_move_line_up()
    assert state.editor.text() == "b\na\nc"
    win._on_edit_move_line_down()
    assert state.editor.text() == "a\nb\nc"


def test_split_lines_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("abcdef")
    state.editor.setCursorPosition(0, 3)
    win._on_edit_split_lines()
    assert state.editor.text() == "abc\ndef"


def test_join_lines_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("foo\nbar\nbaz")
    state.editor.setSelection(0, 0, 1, 3)
    win._on_edit_join_lines()
    assert state.editor.text() == "foo bar\nbaz"


def test_transpose_lines_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc")
    state.editor.setCursorPosition(1, 0)
    win._on_edit_transpose_lines()
    assert state.editor.text() == "a\nc\nb"


def test_case_upper_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("abc")
    state.editor.setSelection(0, 0, 0, 3)
    win._on_edit_case("upper")
    assert state.editor.text() == "ABC"
    assert state.dirty is True


def test_case_no_selection_is_noop(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("abc")
    state.editor.setCursorPosition(0, 1)
    win._on_edit_case("upper")
    assert state.editor.text() == "abc"


def test_case_proper_force_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("hello world")
    state.editor.setSelection(0, 0, 0, 11)
    win._on_edit_case("proper_force")
    assert state.editor.text() == "Hello World"


def test_sort_lines_ui_whole_document(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("b\na\nc")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_sort("lex", False)
    assert state.editor.text() == "a\nb\nc"


def test_sort_lines_ui_selection_range(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("z\na\nc\nb")
    state.editor.setSelection(1, 0, 3, 1)
    win._on_edit_sort("lex", False)
    assert state.editor.text() == "z\na\nb\nc"


def test_remove_duplicates_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\na\nb\na")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_remove_consecutive_dups()
    assert state.editor.text() == "a\nb\na"
    state.editor.setText("a\nb\na\nb")
    win._on_edit_remove_any_dups()
    assert state.editor.text() == "a\nb"


def test_remove_empty_lines_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\n\nb\n  \n")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_remove_empty_lines(False)
    assert state.editor.text() == "a\nb\n  "
    state.editor.setText("a\n\nb\n  \n")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_remove_empty_lines(True)
    assert state.editor.text() == "a\nb"


def test_insert_blank_line_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb")
    state.editor.setCursorPosition(1, 0)
    win._on_edit_insert_blank_line(True)
    assert state.editor.text() == "a\n\nb"
    state.editor.setText("a\nb")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_insert_blank_line(False)
    assert state.editor.text() == "a\n\nb"


def test_toggle_comment_python_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.language_id = "python"
    state.editor.setText("x = 1")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_toggle_comment()
    assert state.editor.text() == "# x = 1"
    win._on_edit_toggle_comment()
    assert state.editor.text() == "x = 1"


def test_toggle_comment_cpp_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.language_id = "cpp"
    state.editor.setText("int x;")
    state.editor.setCursorPosition(0, 0)
    win._on_edit_toggle_comment()
    assert state.editor.text() == "// int x;"
