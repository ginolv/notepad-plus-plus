"""Always-on-top fix (T4, offscreen Qt).

Regression: the hint used to be applied with ``setWindowFlags``, which tears
down the native window and resets geometry -- and the StaysOnTop hint was only
honoured after a re-map.  ``setWindowFlag`` + re-show + raise is the fix.
"""
from __future__ import annotations

from npp.qt import Qt
from npp.ui.main_window import MainWindow


def test_apply_always_on_top_sets_and_clears_flag(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win._apply_always_on_top(True)
    assert bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is True
    assert win.isVisible() is True
    win._apply_always_on_top(False)
    assert bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is False


def test_apply_always_on_top_when_hidden_does_not_show(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    # window not visible yet (matches the constructor / _load_settings path).
    assert win.isVisible() is False
    win._apply_always_on_top(True)
    # the flag is applied but the window stays hidden until the user shows it.
    assert bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is True
    assert win.isVisible() is False


def test_toggle_always_on_top_updates_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win._toggle_always_on_top(True)
    assert win._settings.always_on_top is True
    assert bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is True
    win._toggle_always_on_top(False)
    assert win._settings.always_on_top is False
    assert bool(win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is False
