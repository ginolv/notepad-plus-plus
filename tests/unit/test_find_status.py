"""Unit tests for T14: find/replace match count & current-index display."""
from __future__ import annotations

import pytest

from npp.core.search import (
    SearchOptions,
    count_occurrences,
    current_match_index,
    find_all,
)
from npp.ui.dialogs.find_replace import FindReplaceDialog
from npp.ui.main_window import MainWindow


# -------------------------------------------------------------- pure function
def test_current_match_index_empty_positions_is_zero() -> None:
    assert current_match_index([], 0) == 0
    assert current_match_index([], 100) == 0


def test_current_match_index_inside_a_match() -> None:
    # matches start at 0, 6, 12 (alpha, beta, alpha)
    positions = [0, 6, 12]
    assert current_match_index(positions, 0) == 1   # caret at start of #1
    assert current_match_index(positions, 3) == 1   # caret inside #1
    assert current_match_index(positions, 6) == 2   # caret at start of #2
    assert current_match_index(positions, 8) == 2
    assert current_match_index(positions, 12) == 3


def test_current_match_index_before_first_is_clamped_to_one() -> None:
    positions = [10, 20, 30]
    assert current_match_index(positions, 0) == 1
    assert current_match_index(positions, 5) == 1
    assert current_match_index(positions, 9) == 1


def test_current_match_index_after_last_is_clamped_to_last() -> None:
    positions = [10, 20, 30]
    assert current_match_index(positions, 30) == 3
    assert current_match_index(positions, 100) == 3
    assert current_match_index(positions, 9999) == 3


def test_current_match_index_between_matches_takes_the_preceding_one() -> None:
    positions = [0, 10, 20]
    assert current_match_index(positions, 5) == 1
    assert current_match_index(positions, 15) == 2


def test_current_match_index_handles_duplicate_starts() -> None:
    # whole-word style overlapping matches can share a start offset; the last
    # match at that offset wins.
    assert current_match_index([5, 5, 9], 5) == 2
    assert current_match_index([5, 5, 9], 9) == 3


@pytest.mark.parametrize(
    "needle,opts,count",
    [
        ("alpha", SearchOptions(), 3),
        ("ALPHA", SearchOptions(match_case=True), 0),
        ("alpha", SearchOptions(match_case=True), 3),
        (r"a\w+", SearchOptions(regex=True), 4),  # alpha x3 + "amma" inside gamma
        ("alpha", SearchOptions(whole_word=True), 3),
        ("beta", SearchOptions(whole_word=True), 1),
        ("", SearchOptions(), 0),
    ],
)
def test_count_occurrences_matrix(needle: str, opts: SearchOptions, count: int) -> None:
    text = "alpha beta alpha gamma alpha"
    assert count_occurrences(text, needle, opts) == count


# ------------------------------------------------------------------- dialog
def _dialog(qtbot, **kwargs) -> FindReplaceDialog:
    dlg = FindReplaceDialog(**kwargs)
    qtbot.addWidget(dlg)
    return dlg


def test_dialog_match_status_shows_no_matches(qtbot) -> None:
    dlg = _dialog(qtbot)
    dlg.set_match_status(0, 0)
    assert dlg.match_status_label.text() == "No matches"


def test_dialog_match_status_shows_count_and_index(qtbot) -> None:
    dlg = _dialog(qtbot)
    dlg.set_match_status(5, 2)
    assert dlg.match_status_label.text() == "5 matches, current #2"


def test_dialog_match_status_shows_count_without_index(qtbot) -> None:
    dlg = _dialog(qtbot)
    dlg.set_match_status(3, 0)
    assert dlg.match_status_label.text() == "3 matches"


def test_dialog_match_status_singular_wording(qtbot) -> None:
    dlg = _dialog(qtbot)
    dlg.set_match_status(1, 1)
    assert dlg.match_status_label.text() == "1 match, current #1"


def test_dialog_emits_needle_changed_on_query_change(qtbot) -> None:
    dlg = _dialog(qtbot)
    seen: list[bool] = []
    dlg.needle_changed.connect(lambda: seen.append(True))
    dlg.find_edit.setText("alpha")
    dlg.case_box.setChecked(True)
    dlg.word_box.setChecked(True)
    dlg.regex_box.setChecked(True)
    assert len(seen) >= 3


# ---------------------------------------------------------------- main window
def test_main_window_refreshes_find_status(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText("alpha beta alpha gamma alpha")
    dlg = FindReplaceDialog(win, initial_needle="alpha")
    dlg.show()
    qtbot.addWidget(dlg)
    win._find_dialog = dlg
    count, index = win._refresh_find_status(dlg)
    assert count == 3
    # caret at the very start -> current match #1.
    state.editor.setSelection(0, 0, 0, 5)
    count, index = win._refresh_find_status(dlg)
    assert count == 3 and index == 1
    assert dlg.match_status_label.text() == "3 matches, current #1"
    assert win._status_labels["match"].text() == "Match 1/3"


def test_main_window_find_status_zero_matches(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText("alpha beta alpha")
    dlg = FindReplaceDialog(win, initial_needle="zzz")
    dlg.show()
    qtbot.addWidget(dlg)
    win._find_dialog = dlg
    count, index = win._refresh_find_status(dlg)
    assert (count, index) == (0, 0)
    assert dlg.match_status_label.text() == "No matches"
    assert win._status_labels["match"].text() == "No matches"


def test_main_window_status_match_widget_toggled_by_status_widgets(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    # isVisible() is unreliable for unshown windows -> assert on isHidden().
    win._settings.status_widgets = {"match": False}
    win._sync_status_widget_visibility()
    assert win._status_labels["match"].isHidden() is True
    win._settings.status_widgets = {"match": True}
    win._sync_status_widget_visibility()
    assert win._status_labels["match"].isHidden() is False


def test_main_window_find_action_updates_status(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText("alpha beta alpha")
    dlg = FindReplaceDialog(win, initial_needle="alpha")
    dlg.show()
    qtbot.addWidget(dlg)
    win._find_dialog = dlg
    # simulate the owner wiring like _on_find_replace
    dlg.action_requested.connect(lambda action: win._do_search_action(action, dlg))
    dlg.needle_changed.connect(lambda: win._refresh_find_status(dlg))
    win._refresh_find_status(dlg)
    assert dlg.match_status_label.text() == "2 matches, current #1"
    # navigate forward from inside the first match -> caret lands on #2.
    state.editor.setCursorPosition(0, 1)
    win._do_search_action(FindReplaceDialog.ACTION_FIND_NEXT, dlg)
    assert dlg.match_status_label.text().endswith("current #2")