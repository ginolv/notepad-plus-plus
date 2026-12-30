"""Smoke tests: Vim-mode edits against a REAL QScintilla widget.

The unit tests drive the bridge with FakeEditor, which cannot catch
binding-level problems (e.g. ``SCI_REPLACETEXT`` missing from
PyQt6-QScintilla).  These tests run the same key sequences through the
actual :class:`~npp.ui.editor.Editor` so a broken Scintilla message fails
loudly here instead of crashing the app for real users.

``qtbot`` is required in every test: it owns the QApplication instance.
Without it the first ``Editor()`` construction segfaults under offscreen.
"""
from __future__ import annotations

from npp.ui.editor import Editor
from npp.ui.vimbridge import VimBridge


def _make(qtbot, text: str) -> tuple[Editor, VimBridge]:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText(text)
    bridge = VimBridge()
    return editor, bridge


def test_real_editor_dd_deletes_first_line(qtbot) -> None:
    ed, b = _make(qtbot, "hello world\nfoo\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "d")
    b.handle_key(ed, "d")
    assert ed.text() == "foo\n"
    assert b.state.register == "hello world\n"


def test_real_editor_dd_on_last_line_no_crash(qtbot) -> None:
    # Regression for the original crash report: final line, no trailing NL.
    ed, b = _make(qtbot, "abc\ndef")
    ed.setCursorPosition(1, 0)
    b.handle_key(ed, "d")
    b.handle_key(ed, "d")
    assert ed.text() == "abc\n"


def test_real_editor_9yy_yanks_lines_then_p_pastes_below(qtbot) -> None:
    text = "l1\nl2\nl3\nl4\n"
    ed, b = _make(qtbot, text)
    ed.setCursorPosition(0, 0)          # caret on line 0
    for k in "9yy":
        b.handle_key(ed, k)
    assert b.state.register == text     # only 4 lines exist; all yanked
    b.handle_key(ed, "p")
    # p pastes BELOW the caret line: "l1\n" + register + "l2\nl3\nl4\n"
    assert ed.text() == "l1\n" + text + "l2\nl3\nl4\n"


def test_real_editor_yy_P_pastes_above(qtbot) -> None:
    ed, b = _make(qtbot, "one\ntwo\n")
    ed.setCursorPosition(1, 0)          # caret on "two"
    b.handle_key(ed, "y")
    b.handle_key(ed, "y")
    b.handle_key(ed, "P")
    assert ed.text() == "one\ntwo\ntwo\n"


def test_real_editor_multibyte_yy_and_paste(qtbot) -> None:
    # UTF-8 byte offsets vs Python char offsets: with CJK text the two
    # coordinate systems diverge; yy + p must round-trip cleanly.
    ed, b = _make(qtbot, "第一行\nsecond\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "y")
    b.handle_key(ed, "y")
    b.handle_key(ed, "p")
    assert ed.text() == "第一行\n第一行\nsecond\n"


def test_real_editor_dw_and_x_still_work(qtbot) -> None:
    ed, b = _make(qtbot, "hello world\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "d")
    b.handle_key(ed, "w")
    assert ed.text() == "world\n"
    b.handle_key(ed, "x")
    assert ed.text() == "orld\n"


def test_real_editor_undo_after_dd(qtbot) -> None:
    ed, b = _make(qtbot, "hello world\nfoo\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "d")
    b.handle_key(ed, "d")
    assert ed.text() == "foo\n"
    ed.undo()
    assert ed.text() == "hello world\nfoo\n"


def test_real_editor_J_undo_and_redo(qtbot) -> None:
    from npp.qt import QEvent, QKeyEvent, Qt

    ed, b = _make(qtbot, "hello\nworld\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "J")
    assert ed.text() == "hello world\n"
    assert ed.cursor_offset() == 5
    b.handle_key(ed, "u")
    assert ed.text() == "hello\nworld\n"
    event = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier, "\x12"
    )
    assert b.handle_key_event(ed, event) is True
    assert ed.text() == "hello world\n"


def test_real_editor_ex_substitute(qtbot) -> None:
    ed, b = _make(qtbot, "foo bar\nfoo baz\n")
    ed.setCursorPosition(0, 0)
    for k in ":%s/foo/qux/g\r":
        b.handle_key(ed, k)
    assert ed.text() == "qux bar\nqux baz\n"
    b.handle_key(ed, "u")
    assert ed.text() == "foo bar\nfoo baz\n"


def test_real_editor_search_and_percent(qtbot) -> None:
    ed, b = _make(qtbot, "(a(b)c)\nfoo\n")
    ed.setCursorPosition(0, 0)
    b.handle_key(ed, "%")
    assert ed.cursor_offset() == 6
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert ed.cursor_offset() == 8
    b.handle_key(ed, "?")
    for k in "(\r":
        b.handle_key(ed, k)
    assert ed.cursor_offset() == 2


def test_real_editor_search_highlights_all_matches_and_clears(qtbot) -> None:
    from npp.qt import QsciScintilla

    ed, b = _make(qtbot, "foo bar foo\n")
    ed.setCursorPosition(0, 11)
    slot = 1 << Editor._VIM_SEARCH_INDICATOR
    for k in "/foo\r":
        b.handle_key(ed, k)
    assert ed.cursor_offset() == 0
    assert b.search_matches == [(0, 3), (8, 11)]
    for i in range(len(ed.text())):
        marked = bool(
            int(ed.SendScintilla(QsciScintilla.SCI_INDICATORALLONFOR, i) or 0) & slot
        )
        assert marked == (i in (0, 1, 2, 8, 9, 10))
    # Exiting via :noh clears every indicator range.
    for k in ":noh\r":
        b.handle_key(ed, k)
    assert not any(
        int(ed.SendScintilla(QsciScintilla.SCI_INDICATORALLONFOR, i) or 0) & slot
        for i in range(len(ed.text()))
    )
    # ? upward search also highlights all matches.
    ed.setCursorPosition(0, 11)
    for k in "?foo\r":
        b.handle_key(ed, k)
    assert ed.cursor_offset() == 8
    assert bool(int(ed.SendScintilla(QsciScintilla.SCI_INDICATORALLONFOR, 0) or 0) & slot)
    b.clear_highlight()
    assert not any(
        int(ed.SendScintilla(QsciScintilla.SCI_INDICATORALLONFOR, i) or 0) & slot
        for i in range(len(ed.text()))
    )
