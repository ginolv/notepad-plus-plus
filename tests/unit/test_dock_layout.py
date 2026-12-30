"""Docking + follow-folder regression tests (KB261227 phase 3).

* File Browser and Outline dock on the SAME side and are tabified, so the
  user switches panels with tabs; both stay individually hideable.
* The File Browser's root follows the active document's folder; untitled
  tabs never re-root it.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt

from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def test_browser_and_outline_share_side_and_tabify(qtbot) -> None:
    win = _win(qtbot)
    win._apply_outline_state(True)
    win._toggle_file_browser(True)
    assert win._outline_dock is not None and win._file_browser_dock is not None
    area_o = win.dockWidgetArea(win._outline_dock)
    area_f = win.dockWidgetArea(win._file_browser_dock)
    assert area_o == area_f == Qt.DockWidgetArea.RightDockWidgetArea
    assert win._file_browser_dock in win.tabifiedDockWidgets(win._outline_dock)


def test_tabify_happens_whichever_panel_is_created_first(qtbot) -> None:
    win = _win(qtbot)
    win._toggle_file_browser(True)          # browser first
    win._apply_outline_state(True)          # then outline
    assert win._file_browser_dock in win.tabifiedDockWidgets(win._outline_dock)
    win2 = _win(qtbot)
    win2._apply_outline_state(True)         # outline first
    win2._toggle_file_browser(True)         # then browser
    assert win2._file_browser_dock in win2.tabifiedDockWidgets(win2._outline_dock)


def test_browser_follows_active_document_folder(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    win._toggle_file_browser(True)
    sub = tmp_path / "sub"
    sub.mkdir()
    p1 = sub / "deep.txt"
    p1.write_text("hello\n", encoding="utf-8")
    win._open_path(str(p1))
    assert Path(win._file_browser.current_root()) == sub


def test_untitled_tab_keeps_browser_root(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    win._toggle_file_browser(True)
    sub = tmp_path / "sub"
    sub.mkdir()
    p1 = sub / "deep.txt"
    p1.write_text("hello\n", encoding="utf-8")
    win._open_path(str(p1))
    before = win._file_browser.current_root()
    win._new_tab()                          # untitled: must NOT re-root
    assert win._file_browser.current_root() == before


def test_browser_reroots_on_tab_switch(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    win._toggle_file_browser(True)
    d1 = tmp_path / "one"; d1.mkdir()
    d2 = tmp_path / "two"; d2.mkdir()
    (d1 / "a.txt").write_text("a\n", encoding="utf-8")
    (d2 / "b.txt").write_text("b\n", encoding="utf-8")
    win._open_path(str(d1 / "a.txt"))
    win._open_path(str(d2 / "b.txt"))       # opens a new tab
    assert Path(win._file_browser.current_root()) == d2
    win._tabs.setCurrentIndex(0)
    assert Path(win._file_browser.current_root()) == d1


def test_browser_hide_and_show(qtbot) -> None:
    win = _win(qtbot)
    win._toggle_file_browser(True)
    assert not win._file_browser_dock.isHidden()
    win._toggle_file_browser(False)
    assert win._file_browser_dock.isHidden()
    win._toggle_file_browser(True)
    assert not win._file_browser_dock.isHidden()


def test_outline_toggle_still_hides_dock(qtbot) -> None:
    win = _win(qtbot)
    win._apply_outline_state(True)
    assert not win._outline_dock.isHidden()
    win._apply_outline_state(False)
    assert win._outline_dock.isHidden()
