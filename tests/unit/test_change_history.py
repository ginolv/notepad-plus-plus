"""Tests for P1-4 change history (checklist CH1-CH8)."""
from __future__ import annotations

from npp.core.changehistory import ChangeHistory
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


# ------------------------------------------------------------- pure core
def test_capture_dedupes() -> None:
    h = ChangeHistory()
    assert h.capture("a", 0) is True
    assert h.capture("a", 0) is False                                      # CH1
    assert len(h) == 1
    assert h.capture("a", 3) is True       # different cursor -> new snapshot
    assert len(h) == 2


def test_prev_next_navigation() -> None:
    h = ChangeHistory()
    h.capture("A")
    h.capture("B")
    h.capture("C")
    assert h.prev() == ("B", 0)                                            # CH2
    assert h.prev() == ("A", 0)
    assert h.prev() is None
    assert h.next() == ("B", 0)
    assert h.next() == ("C", 0)
    assert h.next() is None


def test_new_change_truncates_redo_tail() -> None:
    h = ChangeHistory()
    h.capture("A")
    h.capture("B")
    h.capture("C")
    h.prev()  # back to B
    h.prev()  # back to A
    h.capture("D")                                                         # CH3
    assert len(h) == 2
    assert h.current() == ("D", 0)
    assert h.prev() == ("A", 0)
    assert h.next() == ("D", 0)
    assert h.next() is None


def test_max_entries_capped() -> None:
    h = ChangeHistory(max_entries=50)
    for i in range(80):
        h.capture(f"t{i}")                                                # CH4
    assert len(h) <= 50
    assert h.current()[0] == "t79"


def test_clear() -> None:
    h = ChangeHistory()
    h.capture("A")
    h.capture("B")
    h.clear()                                                              # CH5
    assert len(h) == 0
    assert h.prev() is None and h.next() is None


# ------------------------------------------------------------------- UI
def test_ui_captures_on_text_change(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    before = len(state.change_history)
    state.editor.insert_text("first")                                      # CH6
    win._flush_change_history()
    state.editor.insert_text(" second")
    win._flush_change_history()
    assert len(state.change_history) == before + 2


def test_ui_capture_coalesces_multi_signal_edit(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.insert_text("one")
    win._flush_change_history()
    state.editor.selectAll()
    state.editor.replaceSelectedText("two")  # emits clear + insert signals
    win._flush_change_history()
    # one snapshot for the replacement (no transient empty snapshot)
    assert [entry[0] for entry in state.change_history._entries] == ["one", "two"]


def test_ui_prev_restores_without_polluting(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.insert_text("one")
    win._flush_change_history()
    state.editor.selectAll()
    state.editor.replaceSelectedText("two")
    win._flush_change_history()
    count = len(state.change_history)
    assert win._on_change_history_prev() is True                           # CH7
    assert state.editor.text() == "one"
    assert len(state.change_history) == count       # restore not recorded again
    assert win._on_change_history_next() is True
    assert state.editor.text() == "two"


def test_ui_prev_at_start_returns_false(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.insert_text("only")
    win._flush_change_history()
    assert win._on_change_history_prev() is False                          # at first entry


def _search_texts(win) -> list[str]:
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Search":
            out: list[str] = []

            def walk(menu) -> None:
                for sub in menu.actions():
                    out.append(sub.text().replace("&", ""))
                    if sub.menu() is not None:
                        walk(sub.menu())

            walk(act.menu())
            return out
    raise AssertionError("Search menu not found")


def test_change_history_menu_and_clear(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    texts = _search_texts(win)                                             # CH8
    for label in ("Change History", "Previous Change", "Next Change", "Clear Change History"):
        assert any(label in t for t in texts), label
    state.editor.insert_text("x")
    win._flush_change_history()
    win._on_change_history_clear()
    assert len(state.change_history) == 0
    assert win._on_change_history_prev() is False
