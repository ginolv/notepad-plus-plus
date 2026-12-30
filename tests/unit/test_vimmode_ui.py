"""Unit tests for T17: Vim mode UI wiring.

Covers :mod:`npp.ui.vimbridge` (key mapping + the editor bridge, driven with a
fake editor) and the ``MainWindow`` event-filter / settings plumbing.  The pure
engine is tested in :mod:`tests.unit.test_vimmode`.
"""
from __future__ import annotations

from npp.qt import QApplication, QEvent, QKeyEvent, Qt
from npp.ui.vimbridge import VimBridge, vim_key_from_event
from npp.ui.main_window import MainWindow


# --------------------------------------------------------------------- helper
class FakeEditor:
    """Duck-typed stand-in for the QScintilla :class:`Editor`."""

    def __init__(self, text: str) -> None:
        self._text = text
        self.pos = 0
        self.edits: list[tuple[int, int, str]] = []
        self.highlighted = ""
        self.highlight_calls: list[str] = []

    def text(self) -> str:
        return self._text

    def cursor_offset(self) -> int:
        return self.pos

    def apply_edit(self, start: int, end: int, new: str) -> None:
        self.edits.append((start, end, new))
        self._text = self._text[:start] + new + self._text[end:]

    def set_cursor_offset(self, pos: int) -> None:
        self.pos = pos

    def undo(self) -> None:
        self.edits.append((-1, -1, "undo"))

    def redo(self) -> None:
        self.edits.append((-1, -1, "redo"))

    def highlight_search(self, pattern: str) -> int:
        import re
        self.highlighted = pattern
        self.highlight_calls.append(pattern)
        return len(re.findall(re.escape(pattern), self._text)) if pattern else 0

    def clear_search_highlight(self) -> None:
        self.highlighted = ""
        self.highlight_calls.append("")


def _bridge(actions=None, statuses=None) -> VimBridge:
    return VimBridge(
        on_action=actions.append if actions is not None else (lambda _a: None),
        on_status=(lambda m, s: statuses.append((m, s)))
        if statuses is not None
        else (lambda _m, _s: None),
    )


def _key_event(key: int, text: str) -> QKeyEvent:
    return QKeyEvent(
        QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text
    )


# ------------------------------------------------------------ key key mapping
def test_vim_key_from_event_controls(qtbot) -> None:
    assert vim_key_from_event(
        _key_event(Qt.Key.Key_Escape, "\x1b")
    ) == "\x1b"
    assert vim_key_from_event(
        _key_event(Qt.Key.Key_Backspace, "")
    ) == "\x08"
    assert vim_key_from_event(
        _key_event(Qt.Key.Key_Return, "\r")
    ) == "\r"
    assert vim_key_from_event(_key_event(Qt.Key.Key_Tab, "\t")) == "\t"


def test_vim_key_from_event_arrows_and_chars(qtbot) -> None:
    assert vim_key_from_event(_key_event(Qt.Key.Key_Left, "")) == "h"
    assert vim_key_from_event(_key_event(Qt.Key.Key_Right, "")) == "l"
    assert vim_key_from_event(_key_event(Qt.Key.Key_Up, "")) == "k"
    assert vim_key_from_event(_key_event(Qt.Key.Key_Down, "")) == "j"
    assert vim_key_from_event(_key_event(0, "a")) == "a"


def test_vim_key_from_event_ignores_unknown(qtbot) -> None:
    # A press with no text and an unmapped key is ignored (returns None).
    event = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier, ""
    )
    assert vim_key_from_event(event) is None
    # Non-key events are ignored too.
    assert vim_key_from_event(QEvent(QEvent.Type.FocusOut)) is None


# ------------------------------------------------------------------- bridge
def test_bridge_dw_applies_edit_and_caret(qtbot) -> None:
    ed = FakeEditor("hello world\nfoo\n")
    b = _bridge()
    assert b.handle_key(ed, "d") is True
    assert b.handle_key(ed, "w") is True
    assert ed.text() == "world\nfoo\n"
    assert ed.pos == 0
    assert b.state.register == "hello "
    assert b.state.register_linewise is False
    assert b.state.mode == "normal"


def test_bridge_dd_deletes_line(qtbot) -> None:
    ed = FakeEditor("hello world\nfoo\n")
    b = _bridge()
    b.handle_key(ed, "d")
    b.handle_key(ed, "d")
    assert ed.text() == "foo\n"
    assert b.state.register == "hello world\n"
    assert b.state.register_linewise is True


def test_bridge_dd_on_last_line_does_not_crash(qtbot) -> None:
    # Regression: the old engine addressed one offset past the buffer end on
    # the final line; the edit must stay within bounds.
    ed = FakeEditor("one\ntwo")
    b = _bridge()
    ed.pos = 4
    b.handle_key(ed, "d")
    b.handle_key(ed, "d")
    assert ed.text() == "one\n"
    assert ed.pos == 4


def test_bridge_9yy_yanks_nine_lines(qtbot) -> None:
    ed = FakeEditor("l1\nl2\nl3\n")
    b = _bridge()
    for k in "9yy":
        b.handle_key(ed, k)
    assert b.state.register == "l1\nl2\nl3\n"
    assert b.state.register_linewise is True
    assert ed.text() == "l1\nl2\nl3\n"      # yank never modifies the buffer


def test_bridge_yy_p_pastes_line_below(qtbot) -> None:
    # Regression: p inserted at the caret instead of opening a new line.
    ed = FakeEditor("one\ntwo\n")
    b = _bridge()
    b.handle_key(ed, "y")
    b.handle_key(ed, "y")
    b.handle_key(ed, "p")
    assert ed.text() == "one\none\ntwo\n"


def test_bridge_yy_P_pastes_line_above(qtbot) -> None:
    # P opens a line ABOVE the caret line.
    ed = FakeEditor("one\ntwo\n")
    b = _bridge()
    ed.pos = 4                              # caret on line 1 ("two")
    b.handle_key(ed, "y")
    b.handle_key(ed, "y")                   # yanks "two\n" linewise
    b.handle_key(ed, "P")
    assert ed.text() == "one\ntwo\ntwo\n"   # inserted before "two"
    assert ed.pos == 4


def test_bridge_insert_mode_typed_keys_pass_through(qtbot) -> None:
    ed = FakeEditor("ab")
    b = _bridge()
    assert b.handle_key(ed, "i") is True          # consumed -> INSERT
    assert b.state.mode == "insert"
    assert b.handle_key(ed, "x") is False          # let Scintilla type it
    assert b.handle_key(ed, "\x1b") is True        # Esc returns to NORMAL
    assert b.state.mode == "normal"


def test_bridge_visual_delete(qtbot) -> None:
    ed = FakeEditor("hello world\n")
    b = _bridge()
    b.handle_key(ed, "v")
    b.handle_key(ed, "l")
    b.handle_key(ed, "d")
    assert ed.text() == "ello world\n"
    assert b.state.register == "h"
    assert b.state.mode == "normal"


def test_bridge_search_prompt_and_n(qtbot) -> None:
    ed = FakeEditor("xx foo yy foo\n")
    b = _bridge()
    assert b.handle_key(ed, "/") is True
    assert b.state.pending_search is True
    b.handle_key(ed, "f")
    b.handle_key(ed, "o")
    b.handle_key(ed, "o")
    b.handle_key(ed, "\r")
    assert b.state.search == "foo"
    assert b.state.pending_search is False
    assert ed.pos == 3          # Enter jumps to the first match (Vim behaviour)
    b.handle_key(ed, "n")
    assert ed.pos == 10
    b.handle_key(ed, "n")
    assert ed.pos == 3          # wraps around


def test_bridge_undo_action(qtbot) -> None:
    ed = FakeEditor("abc")
    actions: list[str] = []
    b = _bridge(actions=actions)
    b.handle_key(ed, "x")
    assert ed.text() == "bc"
    b.handle_key(ed, "u")
    assert "undo" in [c[2] for c in ed.edits]
    assert actions == []      # 'u' is a local undo, not a window action


def test_bridge_ex_actions_dispatch(qtbot) -> None:
    ed = FakeEditor("abc")
    actions: list[str] = []
    statuses: list[tuple] = []
    b = _bridge(actions=actions, statuses=statuses)
    # ":wq<Enter>" -> single write-quit action.
    for k in (":", "w", "q", "\r"):
        b.handle_key(ed, k)
    assert actions == ["wq"]
    # ":w<Enter>" -> save.
    for k in (":", "w", "\r"):
        b.handle_key(ed, k)
    assert actions == ["wq", "save"]
    assert statuses and all(isinstance(s, str) for _m, s in statuses)


# ------------------------------------------------------- main-window wiring
def test_toggle_vim_mode_persists(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    assert w._vim_action.isChecked() is False
    w._toggle_vim_mode(True)
    assert w._settings.vim_mode_enabled is True
    assert w._vim_mode_active() is True
    w._toggle_vim_mode(False)
    assert w._settings.vim_mode_enabled is False
    assert w._vim_mode_active() is False


def test_vim_action_toggle_routes_to_slot(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    # trigger() simulates a user click: it auto-toggles the check state and
    # emits triggered(checked) with the NEW state, so no setChecked first.
    w._vim_action.trigger()
    assert w._settings.vim_mode_enabled is True
    assert w._vim_mode_active() is True
    w._vim_action.trigger()
    assert w._settings.vim_mode_enabled is False


def test_event_filter_routes_keys_when_vim_active(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_vim_mode(True)
    editor = w._current_state().editor
    event = _key_event(Qt.Key.Key_Left, "")
    # 'h' would move the caret left; nothing is typed by Scintilla.
    assert w.eventFilter(editor, event) is True
    assert w._vim.state.mode == "normal"


def test_event_filter_ignores_keys_when_vim_inactive(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    assert w._settings.vim_mode_enabled is False
    editor = w._current_state().editor
    event = _key_event(Qt.Key.Key_Left, "")
    # Not consumed -> Scintilla handles the key normally.
    assert w.eventFilter(editor, event) is False


def test_vim_status_reported_to_statusbar_text(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_vim_mode(True)
    assert w._vim_status_text.startswith("[NORMAL]")
    ed = w._current_state().editor
    w._vim.handle_key(ed, "i")
    assert "[INSERT]" in w._vim_status_text


def test_bridge_J_joins_lines(qtbot) -> None:
    ed = FakeEditor("hello\nworld\n")
    ed.pos = 2
    b = _bridge()
    assert b.handle_key(ed, "J") is True
    assert ed.text() == "hello world\n"
    assert ed.pos == 5
    assert b.state.mode == "normal"


def test_bridge_5O_opens_five_blank_lines(qtbot) -> None:
    ed = FakeEditor("first\nsecond\n")
    ed.pos = 6
    b = _bridge()
    for k in "5O":
        assert b.handle_key(ed, k) is True
    assert ed.text() == "first\n\n\n\n\n\nsecond\n"
    assert b.state.mode == "insert"


def test_vim_key_from_event_uppercase_J_O(qtbot) -> None:
    assert vim_key_from_event(_key_event(Qt.Key.Key_J, "J")) == "J"
    assert vim_key_from_event(_key_event(Qt.Key.Key_O, "O")) == "O"


def test_vim_key_from_event_ctrl_r(qtbot) -> None:
    event = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier, "\x12"
    )
    assert vim_key_from_event(event) == "\x12"
    # Other Ctrl combos stay with Scintilla.
    other = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier, "\x16"
    )
    assert vim_key_from_event(other) is None


def test_bridge_ctrl_r_redo(qtbot) -> None:
    ed = FakeEditor("abc")
    actions: list[str] = []
    b = _bridge(actions=actions)
    b.handle_key(ed, "x")
    assert ed.text() == "bc"
    b.handle_key(ed, "u")
    b.handle_key_event(
        ed, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier, "\x12")
    )
    assert ed.edits[-1] == (-1, -1, "redo")
    assert actions == []


def test_bridge_question_mark_backward_search(qtbot) -> None:
    ed = FakeEditor("xx foo yy foo\n")
    ed.pos = 14
    statuses: list[tuple] = []
    b = _bridge(statuses=statuses)
    assert b.handle_key(ed, "?") is True
    assert b.state.pending_search is True and b.state.search_forward is False
    for k in "foo\r":
        b.handle_key(ed, k)
    assert b.state.search == "foo"
    assert ed.pos == 10
    assert statuses[-1][1] == "?foo"


def test_bridge_ex_substitute_and_undo_redo(qtbot) -> None:
    ed = FakeEditor("a\na\n")
    b = _bridge()
    for k in ":%s/a/b/g\r":
        assert b.handle_key(ed, k) is True
    assert ed.text() == "b\nb\n"
    b.handle_key(ed, "u")
    assert ed.edits[-1] == (-1, -1, "undo")
    b.handle_key(ed, "\x12")
    assert ed.edits[-1] == (-1, -1, "redo")


def test_bridge_J_dot_repeat_and_ex_join(qtbot) -> None:
    ed = FakeEditor("a\nb\nc\n")
    b = _bridge()
    b.handle_key(ed, "J")
    assert ed.text() == "a b\nc\n"
    b.handle_key(ed, ".")
    assert ed.text() == "a b c\n"
    ed2 = FakeEditor("x\ny\nz\n")
    b2 = _bridge()
    for k in ":1,3j!\r":
        b2.handle_key(ed2, k)
    assert ed2.text() == "xyz\n"


# --------------------------------------------------- search highlight lifecycle
def test_vim_key_from_event_ctrl_r_still_mapped(qtbot) -> None:
    event = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier, "\x12"
    )
    assert vim_key_from_event(event) == "\x12"


def test_bridge_search_highlights_while_typing_and_commit(qtbot) -> None:
    ed = FakeEditor("xx foo yy foo\n")
    b = _bridge()
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == "foo"
    assert b.search_matches == [(3, 6), (10, 13)]
    assert ed.highlighted == "foo"
    assert ed.pos == 3                  # / searches downward


def test_bridge_backward_search_highlights_all_matches(qtbot) -> None:
    ed = FakeEditor("xx foo yy foo\n")
    ed.pos = 12
    b = _bridge()
    for k in "?foo\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == "foo"
    assert b.search_matches == [(3, 6), (10, 13)]
    assert ed.pos == 10                 # ? searches upward
    assert b.state.search_forward is False


def test_bridge_search_incremental_then_esc_clears(qtbot) -> None:
    ed = FakeEditor("foo foo\n")
    b = _bridge()
    b.handle_key(ed, "/")
    b.handle_key(ed, "f")
    assert b.highlight_pattern == "f"
    assert b.search_matches == [(0, 1), (4, 5)]
    b.handle_key(ed, "o")
    assert b.highlight_pattern == "fo"
    b.handle_key(ed, "\x1b")
    assert b.highlight_pattern == ""
    assert b.search_matches == []
    assert ed.highlighted == ""


def test_bridge_new_search_replaces_previous_highlight(qtbot) -> None:
    ed = FakeEditor("foo bar\n")
    b = _bridge()
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == "foo"
    for k in "/bar\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == "bar"
    assert b.search_matches == [(4, 7)]
    assert ed.highlight_calls[-1] == "bar"


def test_bridge_noh_and_explicit_clear(qtbot) -> None:
    ed = FakeEditor("foo foo\n")
    b = _bridge()
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == "foo"
    for k in ":noh\r":
        b.handle_key(ed, k)
    assert b.highlight_pattern == ""
    assert ed.highlighted == ""
    for k in "/foo\r":
        b.handle_key(ed, k)
    b.clear_highlight()                 # used on Vim-off / tab switch
    assert b.highlight_pattern == "" and ed.highlighted == ""


def test_bridge_highlight_refreshes_after_edit(qtbot) -> None:
    ed = FakeEditor("foo foo\n")
    b = _bridge()
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert b.search_matches == [(0, 3), (4, 7)]
    b.handle_key(ed, "x")               # delete 'f' at caret (second match)
    assert b.search_matches == [(0, 3)]
    assert ed.highlighted == "foo"


def test_main_window_vim_off_and_tab_switch_clear_highlight(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_vim_mode(True)
    ed = w._current_state().editor
    ed.setText("foo foo\n")
    for k in "/foo\r":
        w._vim.handle_key(ed, k)
    assert w._vim.highlight_pattern == "foo"
    w._toggle_vim_mode(False)
    assert w._vim.highlight_pattern == ""
    w._toggle_vim_mode(True)
    for k in "/foo\r":
        w._vim.handle_key(ed, k)
    assert w._vim.highlight_pattern == "foo"
    w._new_tab()
    assert w._vim.highlight_pattern == ""
