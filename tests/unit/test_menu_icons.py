"""Unit tests for T11: menu item icons (Qt standard pixmaps, no asset deps)."""
from __future__ import annotations

from npp.qt import QAction
from npp.ui.main_window import MainWindow


def _all_actions(win) -> list[QAction]:
    out: list[QAction] = []

    def walk(acts):
        for a in acts:
            if a.isSeparator():
                continue
            if a.menu():
                walk(a.menu().actions())
            else:
                out.append(a)

    walk(win.menuBar().actions())
    return out


def _action_by_text(win, text: str) -> QAction | None:
    for a in _all_actions(win):
        if a.text() == text:
            return a
    return None


def test_set_menu_icon_valid_pixmap(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    action = QAction("Test", win)
    win._set_menu_icon(action, "SP_FileIcon")
    assert not action.icon().isNull()


def test_set_menu_icon_unknown_name_noops(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    action = QAction("Test", win)
    win._set_menu_icon(action, "SP_DoesNotExist")  # must not raise
    assert action.icon().isNull()


def test_key_file_menu_items_have_icons(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    for text in ("&New", "&Open...", "&Save", "E&xit"):
        action = _action_by_text(win, text)
        assert action is not None
        assert not action.icon().isNull()


def test_search_menu_items_have_icons(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    for text in ("&Find...", "Find &Next", "&Replace..."):
        action = _action_by_text(win, text)
        assert action is not None
        assert not action.icon().isNull()


def test_help_about_has_icon(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    action = _action_by_text(win, "&About")
    assert action is not None
    assert not action.icon().isNull()


def test_icon_coverage_is_substantial(qtbot) -> None:
    """A curated set of common menu items should carry a standard icon."""
    win = MainWindow()
    qtbot.addWidget(win)
    with_icon = [a for a in _all_actions(win) if not a.icon().isNull()]
    assert len(with_icon) >= 20
