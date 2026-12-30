"""Widget-level verification for tab-bar mouse interactions (BUG-4/BUG-5).

Unlike ``tests/unit/test_tab_actions.py`` (which synthesises events and
stubs ``tabAt``), these tests force the offscreen tab bar to have a REAL
geometry (resize + show), locate tabs via the genuine
``QTabBar::tabRect`` / ``QTabBar::tabAt`` hit-testing, and deliver clicks
through ``QTest.mouseClick`` / ``QTest.mouseDClick`` -- the same Qt event
pipeline a real user's mouse produces.

Key finding encoded here: two independent ``mouseClick`` calls are NOT
synthesised into a ``MouseButtonDblClick`` by Qt (timing/instance checks),
so double-click behaviour must be driven with ``QTest.mouseDClick``, which
is exactly the event Qt sends for a human double-click.

Covered:
* middle-click on a real tab closes THAT tab (BUG-5);
* double-click on a real tab closes THAT tab (BUG-4 extension);
* double-click on real blank area opens a new tab (BUG-4);
* single left-click still only *selects* a tab (no accidental close).
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPoint
from PyQt6.QtTest import QTest

from npp.qt import Qt
from npp.ui.main_window import MainWindow


def _setup(qtbot, tmp_path, names=("a.txt", "b.txt", "c.txt")) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(900, 600)
    win.show()
    qtbot.waitExposed(win)
    for name in names:
        path = tmp_path / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        assert win._open_path(str(path)) is True
    qtbot.wait(50)   # let the tab bar lay out after adding tabs
    return win


def test_middle_click_real_tab_closes_that_tab(qtbot, tmp_path) -> None:
    win = _setup(qtbot, tmp_path)
    bar = win._tabs.tabBar()
    assert win._tabs.count() == 3
    rect = bar.tabRect(1)                        # "b.txt"
    assert not rect.isNull(), "tab 1 has no geometry in offscreen mode"

    QTest.mouseClick(bar, Qt.MouseButton.MiddleButton, pos=rect.center())
    qtbot.wait(50)

    assert win._tabs.count() == 2
    names = [Path(s.path).name for s in win._states]
    assert names == ["a.txt", "c.txt"]


def test_double_click_real_tab_closes_that_tab(qtbot, tmp_path) -> None:
    win = _setup(qtbot, tmp_path, names=("x.txt", "y.txt"))
    bar = win._tabs.tabBar()
    rect = bar.tabRect(0)                        # "x.txt"
    assert not rect.isNull()

    QTest.mouseDClick(bar, Qt.MouseButton.LeftButton, pos=rect.center())
    qtbot.wait(50)

    assert win._tabs.count() == 1
    assert Path(win._states[0].path).name == "y.txt"


def test_double_click_real_blank_area_opens_new_tab(qtbot, tmp_path) -> None:
    win = _setup(qtbot, tmp_path, names=("only.txt",))
    bar = win._tabs.tabBar()
    before = win._tabs.count()

    pos = QPoint(bar.tabRect(0).right() + 30, bar.height() // 2)
    assert bar.tabAt(pos) < 0, "chosen point unexpectedly hits a tab"

    QTest.mouseDClick(bar, Qt.MouseButton.LeftButton, pos=pos)
    qtbot.wait(50)

    assert win._tabs.count() == before + 1
    assert win._states[-1].path is None          # fresh untitled tab active


def test_single_click_only_selects_never_closes(qtbot, tmp_path) -> None:
    win = _setup(qtbot, tmp_path, names=("x.txt", "y.txt"))
    bar = win._tabs.tabBar()
    rect = bar.tabRect(1)

    QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=rect.center())
    qtbot.wait(50)

    assert win._tabs.count() == 2                # nothing closed
    assert win._tabs.currentIndex() == 1         # selection moved
