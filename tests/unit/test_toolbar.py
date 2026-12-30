"""Highlight / marker toolbar tests (KB261229 "highlight toolbar").

Locks in the dockable toolbar that mirrors the Search-menu highlight and
marker-pen command groups:

* the toolbar exists, is movable/floatable, and uses 16x16 icons;
* every action is wired to the correct handler (token highlight, marker
  line / word / selection / paragraph, clear groups);
* marker actions carry a colour swatch icon that follows the pen colour.
"""
from __future__ import annotations

from npp.core.highlight import MARKER_COLOR_PRESETS
from npp.qt import QColor, QColorDialog, QSize, QToolBar, QToolButton, Qt
from npp.ui.main_window import MainWindow


def _toolbar(win: MainWindow) -> QToolBar:
    tb = win.findChild(QToolBar, "HighlightToolBar")
    assert tb is not None, "HighlightToolBar not found"
    return tb


def _actions(win: MainWindow):
    # The marker-colour picker is a QWidgetAction with no text; keep the eight
    # command actions only.
    return [
        a
        for a in _toolbar(win).actions()
        if not a.isSeparator() and a.text()
    ]


def test_toolbar_exists_and_is_dockable(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    tb = _toolbar(win)
    assert tb.isMovable()
    assert tb.isFloatable()
    assert tb.iconSize() == QSize(16, 16)
    assert tb.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    assert win._highlight_toolbar is tb


def test_toolbar_action_labels(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    labels = [a.text().replace("&", "") for a in _actions(win)]
    assert labels == [
        "Highlight Token",
        "Clear Token Highlights",
        "Mark/Unmark Line",
        "Mark Word",
        "Mark Selection",
        "Mark Paragraph",
        "Clear All Marker Pens",
        "Clear Marker Text",
    ]


def test_toolbar_actions_wired_to_correct_handlers(qtbot, monkeypatch) -> None:
    """Every action triggers its own handler (and not a neighbour's)."""
    calls: list[str] = []

    def make(name: str):
        def _recorder(self) -> None:
            calls.append(name)
        return _recorder

    for name in (
        "_on_style_all_occurrences",
        "_on_clear_token_highlights",
        "_on_marker_pen_toggle_current",
        "_on_marker_mark_word",
        "_on_marker_mark_selection",
        "_on_marker_mark_paragraph",
        "_on_marker_pen_clear_all",
        "_on_marker_text_clear",
    ):
        monkeypatch.setattr(MainWindow, name, make(name))

    win = MainWindow()
    qtbot.addWidget(win)

    action_text_to_handler = {
        "Highlight Token": "_on_style_all_occurrences",
        "Clear Token Highlights": "_on_clear_token_highlights",
        "Mark/Unmark Line": "_on_marker_pen_toggle_current",
        "Mark Word": "_on_marker_mark_word",
        "Mark Selection": "_on_marker_mark_selection",
        "Mark Paragraph": "_on_marker_mark_paragraph",
        "Clear All Marker Pens": "_on_marker_pen_clear_all",
        "Clear Marker Text": "_on_marker_text_clear",
    }
    by_label = {a.text().replace("&", ""): a for a in _actions(win)}

    for label, handler in action_text_to_handler.items():
        calls.clear()
        by_label[label].trigger()
        assert calls == [handler], f"{label} -> {calls}"


def test_toolbar_actions_have_icons(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    for a in _actions(win):
        assert not a.icon().isNull(), a.text()


def test_marker_swatch_icon_renders_pen_color(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    icon = win._marker_swatch_icon(0xC5E1A5)
    assert not icon.isNull()
    img = icon.pixmap(QSize(16, 16)).toImage()
    c = img.pixelColor(8, 8)
    assert abs(c.red() - 0xC5) <= 6
    assert abs(c.green() - 0xE1) <= 6
    assert abs(c.blue() - 0xA5) <= 6


def test_marker_color_selected_syncs_toolbar_swatch(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    before = win._marker_line_action.icon().pixmap(QSize(16, 16)).toImage()
    win._on_marker_color_selected(0xC5E1A5)
    after = win._marker_line_action.icon().pixmap(QSize(16, 16)).toImage()
    assert before != after
    # Sample inside the pen-coloured band but off the overlaid text line.
    c = after.pixelColor(8, 6)
    assert abs(c.green() - 0xE1) <= 6


def test_marker_color_button_exists(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    btn = win.findChild(QToolButton, "MarkerColorButton")
    assert btn is not None
    assert btn.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup
    assert btn.iconSize() == QSize(16, 16)
    assert win._marker_color_button is btn
    # The button's default action carries a non-null colour well icon.
    assert not btn.defaultAction().icon().isNull()


def test_marker_color_menu_lists_presets_and_custom(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    menu = win._marker_color_menu
    assert menu is not None
    items = [a for a in menu.actions() if not a.isSeparator()]
    # 6 presets + "Custom Colour...".
    assert len(items) == len(MARKER_COLOR_PRESETS) + 1
    labels = [a.text() for a in items]
    assert labels[: len(MARKER_COLOR_PRESETS)] == [
        name for name, _ in MARKER_COLOR_PRESETS
    ]
    assert labels[-1] == "Custom Colour..."


def test_marker_color_preset_triggers_selection(qtbot, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    seen: list[int] = []
    monkeypatch.setattr(win, "_on_marker_color_selected", lambda c: seen.append(c))
    first = win._marker_color_menu.actions()[0]
    first.trigger()
    assert seen == [MARKER_COLOR_PRESETS[0][1]]


def test_marker_color_custom_prompts_and_applies(qtbot, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    monkeypatch.setattr(MainWindow, "_headless", staticmethod(lambda: False))
    monkeypatch.setattr(
        QColorDialog,
        "getColor",
        staticmethod(lambda *a, **k: QColor(0x12, 0xAB, 0xEF)),
    )
    win._on_marker_color_custom()
    assert win._settings.marker_pen_color == 0x12ABEF
