"""Full themed icon coverage for every menu action (menu + Ribbon share it)."""
from __future__ import annotations

from npp.core.settings import AppSettings
from npp.qt import QColor
from npp.ui.main_window import MainWindow
from npp.ui.menu_icons import GLYPHS, apply_menu_icons, glyph_for, icon_for, render_icon


def _all_actions(win):
    out = []

    def walk(actions):
        for action in actions:
            if action.isSeparator():
                continue
            out.append(action)
            if action.menu() is not None:
                walk(action.menu().actions())

    for action in win._menubar.actions():
        out.append(action)
        if action.menu() is not None:
            walk(action.menu().actions())
    return out


def test_every_menu_action_has_an_icon(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    actions = _all_actions(win)
    assert len(actions) > 300, "the full menu tree must be walked"
    without = [a.text() for a in actions if a.icon().isNull()]
    assert not without, f"actions without an icon: {without}"


def test_submenu_triggers_have_icons(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    subs = [a for a in _all_actions(win) if a.menu() is not None]
    assert len(subs) > 20
    assert all(not a.icon().isNull() for a in subs)


def test_ribbon_buttons_inherit_menu_icons(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    buttons = [
        b for b in win._ribbon.findChildren(type(win._ribbon._minimize_button))
        if b.defaultAction() is not None
    ]
    assert buttons
    assert all(not b.icon().isNull() for b in buttons)


def test_glyph_library_renders(qtbot) -> None:
    assert len(GLYPHS) > 100
    for name in GLYPHS:
        icon = render_icon(name, QColor("#202020"), QColor("#0078d4"), "A")
        assert not icon.isNull(), name
        assert not icon.pixmap(32, 32).toImage().isNull(), name


def test_glyph_mapping_never_empty() -> None:
    for text in ("&New", "[A]", "Python", "C++", "Minimize &Ribbon",
                 "&Find...", "", "!!!"):
        glyph, letter = glyph_for(text)
        assert glyph in GLYPHS
        assert glyph != ""


def test_icon_changes_with_theme_colours() -> None:
    dark = icon_for("&New", QColor("#101010"), QColor("#ff0000"))
    light = icon_for("&New", QColor("#f0f0f0"), QColor("#0000ff"))
    assert dark.pixmap(32, 32).toImage() != light.pixmap(32, 32).toImage()


def test_apply_menu_icons_returns_count(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    count = apply_menu_icons(win._menubar, QColor("#202020"), QColor("#0078d4"))
    assert count == len(_all_actions(win))


def test_ribbon_settings_normalize() -> None:
    s = AppSettings(ribbon_minimized="yes", ribbon_icon_only=0)
    assert s.normalized().ribbon_minimized is True
    assert s.normalized().ribbon_icon_only is False
    assert AppSettings.from_dict({"ribbon_minimized": 1}).ribbon_minimized is True
