"""Tests for text-level marker highlights (word / selection / paragraph) + colours."""
from __future__ import annotations

from npp.core.highlight import (
    DEFAULT_MARKER_PEN_COLOR,
    MARKER_COLOR_PRESETS,
    blend_on_background,
    is_color,
)
from npp.qt import QApplication
from npp.ui.editor import Editor
from npp.ui.main_window import MainWindow
from npp.ui.markerhighlights import (
    MARKER_TEXT_INDICATORS,
    MarkerTextStore,
    apply_marker_text_highlights,
    paragraph_range,
    selection_range,
    word_range_at_cursor,
)
from npp.ui.tokenhighlights import editor_background_color


def _editor(qtbot, text: str) -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText(text)
    return editor


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


# ---------------------------------------------------------------- colours
def test_marker_color_presets_common_colours() -> None:
    names = [name for name, _colour in MARKER_COLOR_PRESETS]
    assert names == ["Yellow", "Green", "Blue", "Pink", "Orange", "Purple"]
    colours = [colour for _name, colour in MARKER_COLOR_PRESETS]
    assert len(set(colours)) == len(colours)
    assert all(is_color(colour) for colour in colours)
    assert DEFAULT_MARKER_PEN_COLOR == dict(MARKER_COLOR_PRESETS)["Yellow"]


# ---------------------------------------------------------------- store
def test_marker_text_store_toggle_remove_clear() -> None:
    store = MarkerTextStore()
    assert store.toggle(0, 4, 0xFFF59D) is True
    assert store.toggle(0, 4, 0xFFF59D) is False        # same range toggles off
    assert len(store) == 0
    assert store.toggle(3, 3, 0xFFF59D) is False        # empty range ignored
    assert store.toggle(0, 4, 0xFFF59D) is True
    assert store.toggle(6, 10, 0xC5E1A5) is True
    assert store.colors() == [0xFFF59D, 0xC5E1A5]
    assert store.remove_at(7) is True
    assert len(store) == 1
    assert store.remove_at(99) is False
    store.clear()
    assert len(store) == 0


# ---------------------------------------------------------------- painting
def test_apply_marker_text_highlights_per_colour_slots(qtbot) -> None:
    editor = _editor(qtbot, "hello world\nfoo bar")
    store = MarkerTextStore()
    store.toggle(0, 5, 0xFFF59D)      # "hello" (yellow)
    store.toggle(6, 11, 0xC5E1A5)     # "world" (green)
    store.toggle(12, 15, 0xFFF59D)    # "foo"   (yellow again)

    colors: dict[int, int] = {}
    fills: list[int] = []
    clears: list[int] = []
    editor.setIndicatorForegroundColor = (
        lambda color, ind: colors.__setitem__(ind, color.rgb() & 0xFFFFFF)
    )
    editor.fillIndicatorRange = lambda l1, c1, l2, c2, ind: fills.append(ind)
    editor.clearIndicatorRange = lambda l1, c1, l2, c2, ind: clears.append(ind)

    painted = apply_marker_text_highlights(editor, store, alpha=128)
    assert painted == 3
    background = editor_background_color(editor)
    # two distinct colours -> two distinct slots within the reserved range
    assert len(set(fills)) == 2
    assert all(slot in MARKER_TEXT_INDICATORS for slot in fills)
    yellow_slot, green_slot = fills[0], fills[1]
    assert colors[yellow_slot] == blend_on_background(0xFFF59D, background, 128)
    assert colors[green_slot] == blend_on_background(0xC5E1A5, background, 128)
    assert fills == [yellow_slot, green_slot, yellow_slot]  # same colour -> same slot
    assert set(MARKER_TEXT_INDICATORS) <= set(clears)


def test_apply_marker_text_highlights_empty_store_clears(qtbot) -> None:
    editor = _editor(qtbot, "abc")
    clears: list[int] = []
    editor.clearIndicatorRange = lambda l1, c1, l2, c2, ind: clears.append(ind)
    assert apply_marker_text_highlights(editor, MarkerTextStore()) == 0
    assert set(MARKER_TEXT_INDICATORS) <= set(clears)


# ---------------------------------------------------------------- ranges
def test_word_range_at_cursor(qtbot) -> None:
    editor = _editor(qtbot, "one  two")
    editor.setCursorPosition(0, 1)
    assert word_range_at_cursor(editor) == (0, 3)
    editor.setCursorPosition(0, 5)
    assert word_range_at_cursor(editor) == (5, 8)
    editor.setCursorPosition(0, 4)  # middle of the two-space gap
    assert word_range_at_cursor(editor) is None


def test_selection_range_multiline(qtbot) -> None:
    editor = _editor(qtbot, "line1\nline2\nline3")
    assert selection_range(editor) is None
    editor.setSelection(0, 0, 1, 5)
    assert selection_range(editor) == (0, 11)


def test_paragraph_range(qtbot) -> None:
    editor = _editor(qtbot, "para one\npara two\n\nother")
    editor.setCursorPosition(1, 2)
    assert paragraph_range(editor) == (0, 17)
    editor.setCursorPosition(2, 0)  # blank line -> nothing
    assert paragraph_range(editor) is None


# ---------------------------------------------------------------- UI
def test_ui_mark_word_toggle(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("one two three")
    state.editor.setCursorPosition(0, 5)
    win._on_marker_mark_word()
    marks = state.marker_text.marks()
    assert len(marks) == 1
    assert (marks[0].start, marks[0].end) == (4, 7)
    assert marks[0].color == win._settings.marker_pen_color
    win._on_marker_mark_word()  # toggle off
    assert state.marker_text.marks() == []


def test_ui_mark_selection_multiline(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("line1\nline2\nline3")
    state.editor.setSelection(0, 0, 1, 5)
    win._on_marker_mark_selection()
    marks = state.marker_text.marks()
    assert len(marks) == 1
    assert (marks[0].start, marks[0].end) == (0, 11)
    win._on_marker_mark_selection()
    assert state.marker_text.marks() == []


def test_ui_mark_selection_without_selection_is_noop(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("abc")
    state.editor.setCursorPosition(0, 0)
    win._on_marker_mark_selection()
    assert state.marker_text.marks() == []


def test_ui_mark_paragraph(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("p one\np two\n\nother")
    state.editor.setCursorPosition(1, 0)
    win._on_marker_mark_paragraph()
    marks = state.marker_text.marks()
    assert len(marks) == 1
    assert (marks[0].start, marks[0].end) == (0, 11)
    win._on_marker_mark_paragraph()
    assert state.marker_text.marks() == []


def test_ui_marker_colour_preset_applies_to_marks(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("alpha beta")
    state.editor.setCursorPosition(0, 1)
    win._on_marker_color_selected(0xC5E1A5)
    assert win._settings.marker_pen_color == 0xC5E1A5
    win._on_marker_mark_word()
    assert state.marker_text.marks()[0].color == 0xC5E1A5


def test_ui_clear_text_marks_and_clear_all(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("one two")
    state.editor.setCursorPosition(0, 0)
    win._on_marker_mark_word()
    state.editor.setCursorPosition(0, 0)
    win._on_marker_pen_toggle_current()
    assert len(state.marker_text) == 1
    assert state.editor.marked_lines() == [0]

    win._on_marker_text_clear()
    assert len(state.marker_text) == 0
    assert state.editor.marked_lines() == [0]  # line mark kept

    state.editor.setCursorPosition(0, 0)
    win._on_marker_mark_word()
    win._on_marker_pen_clear_all()
    assert state.editor.marked_lines() == []
    assert len(state.marker_text) == 0


def test_clear_text_marks_clears_indicators(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("one two")
    state.editor.setCursorPosition(0, 0)
    win._on_marker_mark_word()
    clears: list[int] = []
    state.editor.clearIndicatorRange = lambda l1, c1, l2, c2, ind: clears.append(ind)
    win._on_marker_text_clear()
    assert set(MARKER_TEXT_INDICATORS) <= set(clears)


def _find_menu(win, name: str):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == name:
            return act.menu()
    raise AssertionError(f"{name} menu not found")


def test_marker_menu_and_context_menu_items(qtbot) -> None:
    win = _win(qtbot)
    search_texts: list[str] = []
    marker_menu = None
    for act in _find_menu(win, "Search").actions():
        if act.menu() is not None and "Marker" in act.text():
            marker_menu = act.menu()
            break
    assert marker_menu is not None
    stack = [marker_menu]
    while stack:
        m = stack.pop()
        for a in m.actions():
            search_texts.append(a.text().replace("&", ""))
            if a.menu() is not None:
                stack.append(a.menu())
    for label in (
        "Mark/Unmark Current Line",
        "Mark/Unmark Word Under Cursor",
        "Mark/Unmark Selection",
        "Mark/Unmark Paragraph",
        "Marker Colours",
        "Clear All Marker Pens",
        "Clear Marker Text Highlights",
    ):
        assert label in search_texts, label
    for name, _colour in MARKER_COLOR_PRESETS:
        assert name in search_texts, name

    # context menu exposes the same Marker Pen actions
    state = win._current_state()
    ctx = win._editor_context_menu(state.editor)
    ctx_texts: list[str] = []
    for act in ctx.actions():
        ctx_texts.append(act.text().replace("&", ""))
        if act.menu() is not None:
            sub = act.menu()
            for inner in sub.actions():
                ctx_texts.append(inner.text().replace("&", ""))
    for label in (
        "Mark/Unmark Word Under Cursor",
        "Mark/Unmark Selection",
        "Mark/Unmark Paragraph",
        "Marker Colours",
    ):
        assert label in ctx_texts, label
