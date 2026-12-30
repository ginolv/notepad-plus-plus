"""Preferences dialog layout: tab pages scroll instead of squeezing controls.

Regression for the General tab "Window" group, where seven form rows were
compressed into a shorter QTabWidget viewport: QComboBoxes shrank to ~12 px
and their text was clipped.  Each category page now lives in a widget-resizable
QScrollArea, and combo boxes carry an explicit minimum height.
"""
from __future__ import annotations

from npp.core.settings import AppSettings
from npp.qt import QComboBox, QGroupBox, QScrollArea
from npp.ui.preferences_dialog import PreferencesDialog


def _page(dlg, index: int):
    """The scroll area backing a category tab."""
    return dlg.tabs.widget(index)


def test_every_tab_page_is_a_resizable_scroll_area(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    assert dlg.tabs.count() == 5
    for index in range(dlg.tabs.count()):
        page = _page(dlg, index)
        assert isinstance(page, QScrollArea)
        assert page.widgetResizable() is True
        assert page.widget() is not None


def test_general_window_controls_keep_their_natural_height(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.wait(10)
    inner = _page(dlg, 0).widget()
    # The page is never compressed below its own minimum size hint.
    assert inner.height() >= inner.minimumSizeHint().height()

    window_group = next(
        g for g in inner.findChildren(QGroupBox) if g.title() == "Window"
    )
    combos = window_group.findChildren(QComboBox)
    assert len(combos) == 6  # split, titlebar, channel, shortcuts, UI, Open With
    for combo in combos:
        assert combo.height() >= 22, f"{combo.currentText()!r} row is clipped"
    # Rows are separated, not overlapping.
    ys = sorted(combo.y() for combo in combos)
    gaps = [b - a for a, b in zip(ys, ys[1:])]
    assert gaps and min(gaps) >= 24


def test_all_combo_boxes_have_readable_minimum_height(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    combos = dlg.findChildren(QComboBox)
    assert combos
    assert all(combo.minimumHeight() >= 24 for combo in combos)


def test_shrinking_the_dialog_still_does_not_clip_rows(qtbot) -> None:
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.resize(680, dlg.minimumHeight())
    qtbot.wait(10)
    inner = _page(dlg, 0).widget()
    assert inner.height() >= inner.minimumSizeHint().height()
    for combo in inner.findChildren(QComboBox):
        assert combo.height() >= 22


def test_highlighting_page_needs_no_horizontal_scroll(qtbot) -> None:
    """Eight fold-colour swatches wrap 4x2 rather than widening the page."""
    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.tabs.setCurrentIndex(3)
    qtbot.wait(10)
    page = _page(dlg, 3)
    inner = page.widget()
    assert inner.minimumSizeHint().width() <= page.viewport().width()
    assert len(dlg.fold_color_buttons) == 8
