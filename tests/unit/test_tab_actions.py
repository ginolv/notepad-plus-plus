"""Tab close interactions (T3, offscreen Qt).

Blank-area double-click closes the active tab, right-click opens the tab menu,
and the batch actions (close others / to the right / all) work from the File
menu as well as the tab context menu.
"""
from __future__ import annotations

from pathlib import Path

from npp.qt import QEvent, QMenu, QMouseEvent, QPointF, Qt
from npp.ui.main_window import MainWindow


def _open_files(win: MainWindow, tmp_path: Path, names=("a.txt", "b.txt", "c.txt")) -> None:
    for name in names:
        path = tmp_path / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        assert win._open_path(str(path)) is True


def _dblclick_at(x: float, y: float, button=Qt.MouseButton.LeftButton) -> QMouseEvent:
    return QMouseEvent(
        QEvent.Type.MouseButtonDblClick,
        QPointF(x, y),
        button,
        button,
        Qt.KeyboardModifier.NoModifier,
    )


def _rightclick_at(x: float, y: float) -> QMouseEvent:
    return QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(x, y),
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _middleclick_at(x: float, y: float) -> QMouseEvent:
    return QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(x, y),
        Qt.MouseButton.MiddleButton,
        Qt.MouseButton.MiddleButton,
        Qt.KeyboardModifier.NoModifier,
    )


def test_tab_context_menu_has_all_actions(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    actions = win._tab_context_actions()
    labels = [label for label, _ in actions]
    assert labels == ["Close", "Close Others", "Close to the Right", "Close All Tabs"]
    assert all(callable(handler) for _, handler in actions)
    menu = win._build_tab_menu()
    assert isinstance(menu, QMenu)
    assert len(menu.actions()) == 4


def test_close_other_tabs(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    assert win._tabs.count() == 3
    win._tabs.setCurrentIndex(1)
    win._close_other_tabs()
    assert win._tabs.count() == 1
    assert win._states[0].path is not None
    assert Path(win._states[0].path).name == "b.txt"


def test_close_tabs_to_right(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    win._tabs.setCurrentIndex(0)
    win._close_tabs_to_right()
    assert win._tabs.count() == 1
    assert Path(win._states[0].path).name == "a.txt"


def test_close_all_tabs_leaves_a_fresh_tab(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    win._close_all_tabs()
    assert win._tabs.count() == 1
    assert win._states[0].path is None
    assert win._states[0].editor.text() == ""


def test_blank_area_double_click_opens_new_tab(qtbot, tmp_path) -> None:
    # Regression: the old behaviour CLOSED the active tab on blank double-click;
    # Notepad++ semantics open a new tab instead.
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    before = win._tabs.count()
    bar = win._tabs.tabBar()
    consumed = win.eventFilter(bar, _dblclick_at(-20, -20))
    assert consumed is True
    assert win._tabs.count() == before + 1
    assert win._states[-1].path is None     # the fresh untitled tab is active


def test_blank_area_double_click_respects_setting(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    win._settings.new_tab_on_empty_dblclick = False
    before = win._tabs.count()
    bar = win._tabs.tabBar()
    consumed = win.eventFilter(bar, _dblclick_at(-20, -20))
    assert consumed is False
    assert win._tabs.count() == before


def test_tab_double_click_closes_that_tab(qtbot, tmp_path) -> None:
    # Offscreen tab bars have empty geometry, so feed the filter a position
    # the way tabAt would resolve it: over "tab 1" via a stubbed tabAt.
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    bar = win._tabs.tabBar()
    before = win._tabs.count()
    original = bar.tabAt

    def _stub_tab_at(_pos):
        return 1

    bar.tabAt = _stub_tab_at  # type: ignore[method-assign]
    try:
        consumed = win.eventFilter(bar, _dblclick_at(5, 5))
    finally:
        bar.tabAt = original  # type: ignore[method-assign]
    assert consumed is True
    assert win._tabs.count() == before - 1
    assert Path(win._states[0].path).name == "a.txt"   # tab 0 survives
    assert Path(win._states[1].path).name == "c.txt"   # old tab 2 shifted


def test_tab_middle_click_closes_that_tab(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    bar = win._tabs.tabBar()
    before = win._tabs.count()
    original = bar.tabAt

    def _stub_tab_at(_pos):
        return 2

    bar.tabAt = _stub_tab_at  # type: ignore[method-assign]
    try:
        consumed = win.eventFilter(bar, _middleclick_at(5, 5))
    finally:
        bar.tabAt = original  # type: ignore[method-assign]
    assert consumed is True
    assert win._tabs.count() == before - 1
    assert Path(win._states[0].path).name == "a.txt"
    assert Path(win._states[1].path).name == "b.txt"   # tab "c.txt" closed


def test_right_click_on_tab_is_handled(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    _open_files(win, tmp_path)
    bar = win._tabs.tabBar()
    # position over the blank area (offscreen geometry is empty) -> no consume.
    assert win.eventFilter(bar, _rightclick_at(-40, -40)) is False
    # an explicit context-menu request must not raise either.
    win._show_tab_context_menu(bar.mapToGlobal(bar.rect().topLeft()))
