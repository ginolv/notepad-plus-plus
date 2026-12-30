"""Classic menu bar <-> ribbon UI switch.

* The ribbon mirrors every top-level menu into a tab.
* Ribbon buttons reuse the very same ``QAction`` objects as the menus, so
  commands stay in sync with the (possibly hidden) menu bar.
* ``_apply_ui_mode`` shows exactly one of menu bar / ribbon; ``_toggle_ui_mode``
  flips and persists the ``ui_mode`` setting.
* Sub-menus surface as dropdown buttons; settings normalise invalid modes.
"""
from __future__ import annotations

from npp.core.settings import UI_CLASSIC, UI_RIBBON, normalize_ui_mode
from npp.qt import QToolButton
from npp.ui.main_window import MainWindow
from npp.ui.preferences_dialog import PreferencesDialog
from npp.ui.ribbon import RibbonBar, RibbonGroup


def _ribbon_buttons(widget) -> list[QToolButton]:
    """Collect every QToolButton in the ribbon (recursively)."""
    buttons: list[QToolButton] = []
    for child in widget.findChildren(QToolButton):
        buttons.append(child)
    return buttons


def test_ribbon_mirrors_all_menus(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert isinstance(win._ribbon, RibbonBar)
    menu_titles = [a.text().replace("&", "") for a in win._menubar.actions() if a.menu()]
    assert win._ribbon.count() == len(menu_titles)
    for i, title in enumerate(menu_titles):
        assert win._ribbon.tabText(i) == title


def test_ribbon_reuses_menu_actions(qtbot) -> None:
    """The ribbon's buttons share the menu's QAction objects (not copies)."""
    win = MainWindow()
    qtbot.addWidget(win)
    file_menu = next(a.menu() for a in win._menubar.actions() if a.menu() and a.text() == "&File")
    new_action = next(a for a in file_menu.actions() if a.text() == "&New")
    # find the ribbon button bound to the very same action object.
    bound = [
        b for b in _ribbon_buttons(win._ribbon) if b.defaultAction() is new_action
    ]
    assert bound, "the ribbon must expose the File > New action"
    assert bound[0].defaultAction() is new_action


def test_ribbon_submenu_becomes_dropdown(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    buttons = _ribbon_buttons(win._ribbon)
    dropdowns = [b for b in buttons if b.menu() is not None and b.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup]
    assert dropdowns, "sub-menus must surface as dropdown ribbon buttons"


def test_ribbon_group_layout(qtbot) -> None:
    group = RibbonGroup("Editor")
    assert group._title is not None and group._title.text() == "Editor"
    unlabelled = RibbonGroup("")
    assert unlabelled._title is None


def test_apply_ui_mode_switches(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win._settings.ui_mode = UI_CLASSIC
    win._apply_ui_mode()
    assert win._menubar.isVisible() and not win._ribbon_toolbar.isVisible()
    win._settings.ui_mode = UI_RIBBON
    win._apply_ui_mode()
    assert win._ribbon_toolbar.isVisible() and not win._menubar.isVisible()


def test_toggle_ui_mode_persists(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.ui_mode = UI_CLASSIC
    win._ribbon_action.setChecked(True)
    win._toggle_ui_mode()
    assert win._settings.ui_mode == UI_RIBBON
    assert win._ribbon_action.isChecked() is True
    # saved back to the settings file.
    reloaded = type(win._settings).load(win._settings_file())
    assert reloaded.ui_mode == UI_RIBBON


def test_normalize_ui_mode() -> None:
    assert normalize_ui_mode(UI_CLASSIC) == UI_CLASSIC
    assert normalize_ui_mode("RIBBON") == UI_RIBBON
    assert normalize_ui_mode("tabs") == UI_CLASSIC
    assert normalize_ui_mode(None) == UI_CLASSIC


def test_preferences_ui_style_roundtrip(qtbot) -> None:
    dlg = PreferencesDialog(settings=MainWindow()._settings.__class__())
    qtbot.addWidget(dlg)
    assert dlg.uistyle_combo.currentData() == UI_CLASSIC
    dlg.uistyle_combo.setCurrentIndex(dlg.uistyle_combo.findData(UI_RIBBON))
    assert dlg.result_settings().ui_mode == UI_RIBBON


# ---------------------------------------------------------------------------
# Ribbon view options: minimized + icon-only commands
# ---------------------------------------------------------------------------

def _ribbon_command_buttons(win):
    """All command buttons (excluding internal tab-scroll / corner buttons)."""
    corner = win._ribbon._minimize_button
    return [
        b for b in _ribbon_buttons(win._ribbon)
        if b is not corner and (b.defaultAction() is not None or b.menu() is not None)
    ]


def test_ribbon_minimize_collapses_to_tab_row(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win._ribbon.set_minimized(True)
    assert win._ribbon.is_minimized() is True
    assert win._ribbon.maximumHeight() <= win._ribbon.tabBar().sizeHint().height()
    assert win._ribbon.minimumHeight() == 0
    win._ribbon.set_minimized(False)
    assert win._ribbon.is_minimized() is False
    assert win._ribbon.minimumHeight() >= 56


def test_ribbon_minimize_button_emits_signal(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    seen = []
    win._ribbon.minimize_toggled.connect(seen.append)
    win._ribbon._minimize_button.click()
    assert seen == [True]
    assert win._ribbon._minimize_button.toolTip() == "Expand the Ribbon"
    win._ribbon._minimize_button.click()
    assert seen == [True, False]


def test_minimized_tab_click_opens_popup(qtbot) -> None:
    from npp.qt import QFrame

    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win._ribbon.set_minimized(True)
    win._ribbon._on_tab_clicked(0)
    popup = win._ribbon._popup
    assert isinstance(popup, QFrame)
    assert popup.objectName() == "RibbonPopup"
    assert popup.isVisible()
    # the pop-out reuses the menu's actions (no copies).
    assert _ribbon_buttons(popup), "the pop-out must expose the tab's commands"
    win._ribbon._hide_popup()
    assert win._ribbon._popup is None


def test_icon_only_hides_labels(qtbot) -> None:
    from npp.qt import Qt

    win = MainWindow()
    qtbot.addWidget(win)
    buttons = _ribbon_command_buttons(win)
    assert buttons
    win._ribbon.set_icon_only(True)
    assert win._ribbon.is_icon_only() is True
    for button in buttons:
        assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
        assert button.toolTip(), "label must move to the tooltip"
    win._ribbon.set_icon_only(False)
    for button in buttons:
        assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextUnderIcon


def test_apply_ribbon_options_from_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.ribbon_minimized = True
    win._settings.ribbon_icon_only = True
    win._apply_ribbon_options()
    assert win._ribbon.is_minimized() is True
    assert win._ribbon.is_icon_only() is True
    assert win._ribbon_minimize_action.isChecked() is True
    assert win._ribbon_icon_only_action.isChecked() is True


def test_toggle_ribbon_options_persists(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._ribbon_minimize_action.setChecked(True)
    win._toggle_ribbon_minimized()
    win._ribbon_icon_only_action.setChecked(True)
    win._toggle_ribbon_icon_only()
    assert win._ribbon.is_minimized() and win._ribbon.is_icon_only()
    reloaded = type(win._settings).load(win._settings_file())
    assert reloaded.ribbon_minimized is True
    assert reloaded.ribbon_icon_only is True


def test_corner_button_persists_via_signal(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._ribbon._minimize_button.click()
    assert win._settings.ribbon_minimized is True
    assert type(win._settings).load(win._settings_file()).ribbon_minimized is True


def test_preferences_ribbon_options_roundtrip(qtbot) -> None:
    dlg = PreferencesDialog(settings=MainWindow()._settings.__class__())
    qtbot.addWidget(dlg)
    assert dlg.ribbon_minimized_check.isChecked() is False
    assert dlg.ribbon_icon_only_check.isChecked() is False
    dlg.ribbon_minimized_check.setChecked(True)
    dlg.ribbon_icon_only_check.setChecked(True)
    result = dlg.result_settings()
    assert result.ribbon_minimized is True
    assert result.ribbon_icon_only is True


def test_preferences_is_tabbed_and_compact(qtbot) -> None:
    from npp.qt import QTabWidget

    dlg = PreferencesDialog(settings=MainWindow()._settings.__class__())
    qtbot.addWidget(dlg)
    assert isinstance(dlg.tabs, QTabWidget)
    titles = [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())]
    assert titles == ["General", "Appearance", "Editor", "Highlighting", "Languages"]
    # no single tall column: the dialog fits a modest window.
    assert dlg.minimumHeight() <= 460
    assert dlg.height() < 620
