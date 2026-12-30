"""Tests for P0-8 view switches (checklist V1-V8)."""
from __future__ import annotations

from npp.qt import QApplication
from npp.ui.main_window import EDITOR_ZOOM_MAX, EDITOR_ZOOM_MIN, MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def test_fullscreen_toggle(qtbot) -> None:
    win = _win(qtbot)
    win.show()
    QApplication.processEvents()
    win._toggle_fullscreen(True)                              # V1
    assert win._fullscreen is True
    assert win.isFullScreen() is True
    win._toggle_fullscreen(False)
    assert win._fullscreen is False
    assert win.isFullScreen() is False


def test_distraction_free_toggle(qtbot) -> None:
    win = _win(qtbot)
    assert win.menuBar().isHidden() is False                   # V2
    win._toggle_distraction_free(True)
    assert win._distraction_free is True
    assert win.menuBar().isHidden() is True
    assert win.statusBar().isHidden() is True
    win._toggle_distraction_free(False)
    assert win.menuBar().isHidden() is False
    assert win.statusBar().isHidden() is False


def test_zoom_in_out_restore(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    calls: list[tuple[str, int]] = []
    state.editor.zoomIn = lambda n: calls.append(("in", n))
    state.editor.zoomOut = lambda n: calls.append(("out", n))
    win._on_zoom_in()                                          # V3
    assert win._zoom_level == 1
    assert calls[-1] == ("in", 1)
    win._on_zoom_out()                                         # V4
    assert win._zoom_level == 0
    assert calls[-1] == ("out", 1)
    win._on_zoom_in()
    win._on_zoom_in()
    assert win._zoom_level == 2
    calls.clear()
    win._on_zoom_restore()                                     # V5
    assert win._zoom_level == 0
    assert calls == [("out", 2)]


def test_zoom_bounds(qtbot) -> None:
    win = _win(qtbot)
    win._zoom_level = EDITOR_ZOOM_MAX
    win._on_zoom_in()
    assert win._zoom_level == EDITOR_ZOOM_MAX
    win._zoom_level = EDITOR_ZOOM_MIN
    win._on_zoom_out()
    assert win._zoom_level == EDITOR_ZOOM_MIN


def test_indent_guides_toggle(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    assert win._indent_guides is True
    assert state.editor.indentationGuides() is True
    win._toggle_indent_guides(False)                           # V6
    assert win._indent_guides is False
    assert state.editor.indentationGuides() is False
    win._toggle_indent_guides(True)
    assert state.editor.indentationGuides() is True


def test_new_tab_inherits_indent_guides(qtbot) -> None:
    win = _win(qtbot)
    win._toggle_indent_guides(False)
    state = win._new_tab()
    assert state.editor.indentationGuides() is False


def test_hide_and_show_lines(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd")
    state.editor.setSelection(1, 0, 2, 1)
    win._on_hide_selected_lines()                              # V7
    assert state.editor.line_visible(0) is True
    assert state.editor.line_visible(1) is False
    assert state.editor.line_visible(2) is False
    assert state.editor.line_visible(3) is True
    win._on_show_all_lines()
    assert all(state.editor.line_visible(i) for i in range(4))


def _view_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "View":
            return act.menu()
    raise AssertionError("View menu not found")


def _all_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        out.append(act.text().replace("&", ""))
        if act.menu() is not None:
            out.extend(_all_texts(act.menu()))
    return out


def test_view_menu_items(qtbot) -> None:
    win = _win(qtbot)
    texts = _all_texts(_view_menu(win))                        # V8
    for label in (
        "Full Screen", "Distraction-free Mode", "Zoom In", "Zoom Out",
        "Zoom Restore", "Indent Guides", "Hide Selected Lines", "Show All Lines",
    ):
        assert any(label in t for t in texts), label
