"""Tests for P0-6 bracket matching (checklist M1-M7)."""
from __future__ import annotations

from npp.core.braces import find_matching_brace, matching_brace_for_caret
from npp.ui.main_window import MainWindow


def test_paren_match_forward() -> None:
    assert find_matching_brace("(abc)", 0) == 4          # M1


def test_nested_braces() -> None:
    text = "{ [x] }"                                     # M2
    assert find_matching_brace(text, 0) == 6
    assert find_matching_brace(text, 2) == 4


def test_closing_back_to_opening() -> None:
    assert find_matching_brace("(abc)", 4) == 0          # M3


def test_no_match_returns_none() -> None:
    assert find_matching_brace("(abc", 0) is None        # M4


def test_not_a_brace_returns_none() -> None:
    assert find_matching_brace("abc", 1) is None


def test_documents_no_lexical_skip() -> None:
    # M5: the pure scanner does not skip quoted strings -- documented limitation.
    assert find_matching_brace("('a)')", 0) == 3


def test_caret_resolver_tries_caret_and_previous() -> None:
    assert matching_brace_for_caret("(abc)", 0) == (0, 4)
    assert matching_brace_for_caret("(abc)", 1) == (0, 4)   # caret just after '('
    assert matching_brace_for_caret("abc", 1) is None


def _search_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Search":
            return act.menu()
    raise AssertionError("Search menu not found")


def _texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        if act.menu() is not None:
            out.extend(_texts(act.menu()))
        else:
            out.append(act.text().replace("&", ""))
    return out


def test_brace_menu_items(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    texts = _texts(_search_menu(win))
    assert any("Go to Matching Brace" in t for t in texts)      # M7
    assert any("Select Matching Braces" in t for t in texts)


def test_goto_matching_brace_ui(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("(abc)")
    state.editor.setCursorPosition(0, 0)
    win._on_go_to_matching_brace()
    assert state.editor.getCursorPosition() == (0, 4)


def test_goto_matching_brace_nested_multiline(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("{\n  [x]\n}")
    state.editor.setCursorPosition(0, 0)
    win._on_go_to_matching_brace()
    assert state.editor.getCursorPosition() == (2, 0)


def test_select_matching_braces_ui(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("(abc)")
    state.editor.setCursorPosition(0, 0)
    win._on_select_matching_braces()
    assert state.editor.selectedText() == "(abc)"              # M6


def test_goto_no_match_is_noop(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("(abc")
    state.editor.setCursorPosition(0, 0)
    win._on_go_to_matching_brace()
    assert state.editor.getCursorPosition() == (0, 0)
