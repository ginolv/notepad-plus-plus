"""GUI smoke tests for find / replace / format (no modal dialogs)."""
from __future__ import annotations

import os
import tempfile

from npp.core.search import SearchOptions
from npp.ui.main_window import MainWindow


def test_find_forward_selects_match(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("cat dog cat")
    found = win._find_forward(state, "cat", SearchOptions())
    assert found is True
    assert state.editor.hasSelectedText()


def test_find_forward_match_case(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("Cat cat CAT")
    win._find_forward(state, "cat", SearchOptions(match_case=True))
    assert state.editor.selectedText() == "cat"


def test_replace_all_in_editor(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("cat dog cat cat")
    count = win._replace_all_in_editor(state, "cat", "fox", SearchOptions())
    assert count == 3
    assert state.editor.text() == "fox dog fox fox"
    assert state.dirty is True


def test_find_next_uses_stored_needle(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("needle here needle")
    win._find_needle = "needle"
    win._find_opts = SearchOptions()
    assert win._find_next() is True
    assert state.editor.hasSelectedText()


def test_find_dialog_stays_open_on_action(qtbot) -> None:
    """Regression: Find Next/Prev/Replace/Replace All must NOT close the dialog."""
    from npp.ui.dialogs.find_replace import FindReplaceDialog

    dlg = FindReplaceDialog()
    dlg.show()
    qtbot.addWidget(dlg)
    received: list[str] = []
    dlg.action_requested.connect(received.append)
    dlg.find_next_btn.click()
    assert received == [FindReplaceDialog.ACTION_FIND_NEXT]
    assert dlg.isVisible() is True  # dialog remains open


def test_main_window_find_dialog_is_modeless(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_find_replace()
    dlg = win._find_dialog
    assert dlg is not None
    dlg.show()
    dlg.find_edit.setText("cat")
    win._current_state().editor.setText("cat dog cat")
    dlg.find_next_btn.click()
    assert win._current_state().editor.hasSelectedText()
    assert dlg.isVisible() is True
    assert win._find_needle == "cat"
