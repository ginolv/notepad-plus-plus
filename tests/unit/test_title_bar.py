"""Custom-drawn title bar (Linux frameless window) tests.

Covers the three sub-features behind "dark theme leaves a light title bar":
* ``_TitleBarButton`` draws themed min/max/close glyphs (no system pixmaps).
* ``_TitleBar`` themes its background/text and emits the three window signals.
* ``MainWindow`` mounts the bar + an independent QMenuBar and overrides
  ``menuBar()`` so every consumer sees the on-screen bar.
"""
from __future__ import annotations

import pytest

from npp.qt import QColor, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from npp.ui import main_window as mw

# Windows/macOS keep the native title bar; the custom bar is Linux-only.
linux_only = pytest.mark.skipif(
    not mw._USE_CUSTOM_TITLE_BAR, reason="custom title bar is Linux-only"
)


def _mouse_event(kind, local, global_pos, button, buttons):
    return QMouseEvent(
        kind,
        QPointF(local),
        QPointF(global_pos),
        button,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )


@linux_only
def test_titlebar_constructs_three_buttons(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    assert bar._min_btn is not None
    assert bar._max_btn is not None
    assert bar._close_btn is not None
    assert bar.height() == mw._TitleBar.HEIGHT
    assert bar._min_btn.width() == 46
    assert bar._min_btn._kind == mw._TitleBarButton.KIND_MIN
    assert bar._max_btn._kind == mw._TitleBarButton.KIND_MAX
    assert bar._close_btn._kind == mw._TitleBarButton.KIND_CLOSE


@linux_only
def test_titlebar_signals_emit(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    got: list[str] = []
    bar.minimize_requested.connect(lambda: got.append("min"))
    bar.maximize_requested.connect(lambda: got.append("max"))
    bar.close_requested.connect(lambda: got.append("close"))
    bar._min_btn.click()
    bar._max_btn.click()
    bar._close_btn.click()
    assert got == ["min", "max", "close"]


@linux_only
def test_titlebar_set_theme_updates_colors(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    bar.set_theme(0x2D2D30, 0xF1F1F1, 0x007ACC)
    assert bar._bg == QColor(0x2D2D30)
    assert bar._fg == QColor(0xF1F1F1)
    assert bar._accent == QColor(0x007ACC)
    # every button glyph tracks the foreground colour
    assert bar._min_btn._glyph == QColor(0xF1F1F1)
    assert bar._max_btn._glyph == QColor(0xF1F1F1)
    assert bar._close_btn._glyph == QColor(0xF1F1F1)
    # the close button gets a red hover regardless of skin
    assert bar._close_btn._hover_bg == QColor(0xE8, 0x11, 0x23)


@linux_only
def test_titlebar_set_title(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    bar.set_title("hello.py*")
    assert bar._title == "hello.py*"
    assert bar.toolTip() == "hello.py*"


@linux_only
def test_titlebar_max_button_restore_glyph(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    assert bar._max_btn._restore is False
    bar.set_maximized(True)
    assert bar._max_btn._restore is True
    bar.set_maximized(False)
    assert bar._max_btn._restore is False


@linux_only
def test_titlebar_button_paint_does_not_crash(qtbot) -> None:
    bar = mw._TitleBar()
    qtbot.addWidget(bar)
    bar.set_theme(0x2D2D30, 0xF1F1F1, 0x007ACC)
    # paint offscreen: glyph paths (min line / max square / restore / close X)
    bar._max_btn.set_restore(True)
    bar._min_btn.repaint()
    bar._max_btn.repaint()
    bar._close_btn.repaint()


@linux_only
def test_mainwindow_mounts_custom_bar_and_menubar(qtbot) -> None:
    win = mw.MainWindow()
    qtbot.addWidget(win)
    # frameless window
    assert bool(win.windowFlags() & Qt.WindowType.FramelessWindowHint)
    # the overridden menuBar() returns the bar we mounted, not QMainWindow's
    assert win.menuBar() is win._menubar
    # the whole menu area is replaced by the container holding bar + menubar
    container = win.menuWidget()
    assert container is not None
    assert container is not win._menubar
    assert win._title_bar is not None
    # both the title bar and the menu bar are mounted inside the container
    assert win._title_bar.parent() is container
    assert win._menubar.parent() is container


@linux_only
def test_update_title_keeps_custom_bar_in_sync(qtbot, tmp_path) -> None:
    win = mw.MainWindow()
    qtbot.addWidget(win)
    p = tmp_path / "sample.py"
    p.write_text("x = 1\n", encoding="utf-8")
    win._open_path(str(p))
    assert win.windowTitle() == "sample.py - Notepad++"
    assert win._title_bar._title == "sample.py"
    # dirty marker propagates to the custom bar too
    state = win._current_state()
    state.dirty = True
    win._update_title()
    assert win._title_bar._title == "sample.py*"


@linux_only
def test_apply_theme_recolours_custom_bar(qtbot) -> None:
    win = mw.MainWindow()
    qtbot.addWidget(win)
    dark = mw.Theme(
        id="test-dark", windowBackground=0x2D2D30,
        windowForeground=0xF1F1F1, accent=0x007ACC,
    )
    win._apply_themed_title_bar(dark)
    assert win._title_bar._bg == QColor(0x2D2D30)
    assert win._title_bar._fg == QColor(0xF1F1F1)


@linux_only
def test_toggle_maximize_flips_state(qtbot) -> None:
    win = mw.MainWindow()
    qtbot.addWidget(win)
    win._toggle_maximize()
    assert win.isMaximized()
    assert win._title_bar._max_btn._restore is True
    win._toggle_maximize()
    assert not win.isMaximized()
    assert win._title_bar._max_btn._restore is False


@linux_only
def test_titlebar_drag_moves_window_via_fallback(qtbot) -> None:
    """Regression: pressing the title bar and dragging must move the window.

    ``startSystemMove`` is unavailable under the offscreen platform (it
    returns False), so the manual ``move()`` fallback path is what runs here --
    the same path a WM that refuses the move protocol takes.  The window has
    to move by the drag delta.
    """
    win = mw.MainWindow()
    qtbot.addWidget(win)
    win.show()
    tb = win._title_bar
    start = QPoint(200, 100)
    press = _mouse_event(
        QMouseEvent.Type.MouseButtonPress, QPoint(40, 15), start,
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
    )
    tb.mousePressEvent(press)
    assert tb._drag_offset == start
    assert tb._system_move_started is False  # offscreen: no OS move
    before = win.pos()
    target = QPoint(260, 130)  # drag by (+60, +30)
    move = _mouse_event(
        QMouseEvent.Type.MouseMove, QPoint(100, 45), target,
        Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
    )
    tb.mouseMoveEvent(move)
    assert win.pos() == before + QPoint(60, 30)
    rel = _mouse_event(
        QMouseEvent.Type.MouseButtonRelease, QPoint(100, 45), target,
        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
    )
    tb.mouseReleaseEvent(rel)
    assert tb._drag_offset is None
    assert tb._system_move_started is False


@linux_only
def test_titlebar_double_click_toggles_maximize(qtbot) -> None:
    """Regression: double-clicking the title bar must toggle maximize/restore
    (the same gesture a native title bar supports)."""
    win = mw.MainWindow()
    qtbot.addWidget(win)
    tb = win._title_bar
    got: list[bool] = []
    tb.maximize_requested.connect(lambda: got.append(True))
    dbl = _mouse_event(
        QMouseEvent.Type.MouseButtonDblClick, QPoint(40, 15), QPoint(200, 100),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
    )
    tb.mouseDoubleClickEvent(dbl)
    assert got == [True]
    # the connected MainWindow handler flips the maximize state
    assert win.isMaximized()
    assert tb._max_btn._restore is True
    # second double-click restores
    tb.mouseDoubleClickEvent(dbl)
    assert not win.isMaximized()
    assert tb._max_btn._restore is False


def test_mainwindow_nonlinux_keeps_native_frame() -> None:
    if mw._USE_CUSTOM_TITLE_BAR:
        pytest.skip("custom title bar active on this platform")
    # On Windows/macOS the bar stays None and the native frame is untouched.
    win = mw.MainWindow()
    assert win._title_bar is None
