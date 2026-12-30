"""Ribbon-style command bar (UI layer).

A :class:`RibbonBar` mirrors an existing ``QMenuBar``: each top-level menu
becomes a tab, and the tab page lays out the menu's actions into horizontal
groups.  Sub-menus become single dropdown buttons (labelled with the sub-menu
title); plain actions become buttons.  The ribbon *reuses the very same
``QAction`` objects* that live in the menus, so every command, shortcut,
checked state and trigger handler stays in one place -- the ribbon is purely
a second view on the menu model (and therefore inherits the themed icons from
``npp.ui.menu_icons``).

Each tab scrolls horizontally when its groups are wider than the window, so
buttons never shrink below their natural label width.  Two view options are
supported:

* **minimized** -- only the tab row is shown; clicking a tab pops the commands
  out in a temporary panel (like a collapsed Office ribbon), so the editor
  regains the vertical space.
* **icon only** -- command buttons drop their text label and show just the
  icon (the label moves to the tooltip), giving a compact toolbar.

The bar is theme-neutral: it inherits the window palette and does not fight
the active skin.  It is mounted as the content of a dedicated, non-movable
``QToolBar`` (see ``MainWindow._build_ribbon``) so it can be shown in place of
the menu bar on every platform.
"""
from __future__ import annotations

from npp.qt import (
    QAction,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSize,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
    Qt,
    pyqtSignal,
)

#: standard icon size for ribbon buttons.
_ICON_SIZE = QSize(22, 22)
#: minimum button footprint (icon under text).
_BUTTON_MIN = QSize(42, 46)
#: footprint when the text label is hidden.
_ICON_ONLY_MIN = QSize(30, 30)


def _label(text: str) -> str:
    """Strip the ``&`` mnemonic marker for a display label."""
    return text.replace("&", "").strip()


def _text_width(button: QToolButton, text: str) -> int:
    return button.fontMetrics().horizontalAdvance(text)


def _new_button(action: QAction, parent: QWidget) -> QToolButton:
    """A single-action button bound to ``action`` (shared with the menu)."""
    button = QToolButton(parent)
    button.setDefaultAction(action)
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    button.setIconSize(_ICON_SIZE)
    button.setAutoRaise(True)
    width = max(_BUTTON_MIN.width(), _text_width(button, _label(action.text())) + 14)
    button.setMinimumWidth(width)
    button.setMinimumHeight(_BUTTON_MIN.height())
    button.setProperty("ribbon_full_width", width)
    button.setToolTip(_label(action.text()))
    return button


def _new_dropdown(action: QAction, parent: QWidget) -> QToolButton:
    """A dropdown button that opens ``action.menu()`` (the sub-menu)."""
    button = QToolButton(parent)
    button.setText(_label(action.text()))
    button.setIcon(action.icon())
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    button.setIconSize(_ICON_SIZE)
    button.setAutoRaise(True)
    button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    button.setMenu(action.menu())
    # reserve room for the label plus the popup arrow ("Recent Files" etc.).
    width = max(_BUTTON_MIN.width(), _text_width(button, _label(action.text())) + 34)
    button.setMinimumWidth(width)
    button.setMinimumHeight(_BUTTON_MIN.height())
    button.setProperty("ribbon_full_width", width)
    button.setToolTip(_label(action.text()))
    return button


class RibbonGroup(QWidget):
    """A labelled cluster of ribbon buttons (a vertical cell in a page)."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 2)
        self._layout.setSpacing(2)
        self._row = QHBoxLayout()
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(2)
        self._layout.addLayout(self._row)
        self._title: QLabel | None = None
        if title:
            self._title = QLabel(_label(title), self)
            self._title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self._title.setStyleSheet("font-size: 10px; color: palette(mid);")
            self._layout.addWidget(self._title)
        # a subtle vertical rule so adjacent groups read as separate cells.
        self.setStyleSheet(
            "RibbonGroup { border-right: 1px solid palette(midlight); }"
        )

    def add_action(self, action: QAction) -> QToolButton:
        button = _new_button(action, self)
        self._row.addWidget(button)
        return button

    def add_dropdown(self, action: QAction) -> QToolButton:
        button = _new_dropdown(action, self)
        self._row.addWidget(button)
        return button


class RibbonBar(QTabWidget):
    """A ribbon built from a ``QMenuBar`` (one tab per top-level menu)."""

    #: emitted when the user toggles minimization with the corner button.
    minimize_toggled = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setTabPosition(QTabWidget.TabPosition.North)
        self.setDocumentMode(True)
        self.setMovable(False)
        self.setUsesScrollButtons(True)
        self.setMinimumHeight(92)
        self._menus: list = []
        self._minimized = False
        self._icon_only = False
        self._popup: QFrame | None = None

        # Corner button: collapse / expand the ribbon (Office-style chevron).
        self._minimize_button = QToolButton(self)
        self._minimize_button.setObjectName("RibbonMinimizeButton")
        self._minimize_button.setAutoRaise(True)
        self._minimize_button.setArrowType(Qt.ArrowType.UpArrow)
        self._minimize_button.setToolTip("Minimize the Ribbon")
        self._minimize_button.clicked.connect(self._on_minimize_clicked)
        self.setCornerWidget(self._minimize_button, Qt.Corner.TopRightCorner)

        self.tabBarClicked.connect(self._on_tab_clicked)
        self.tabBarDoubleClicked.connect(self._on_minimize_clicked)

    # -- construction ------------------------------------------------------
    def add_menu_tab(self, title: str, menu) -> int:
        """Add a tab that mirrors ``menu``; returns the tab index."""
        # Each page lives in a horizontal scroll area so a wide menu (e.g.
        # File) never squeezes the buttons' labels; it scrolls instead.
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        content.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(content)
        layout.setContentsMargins(8, 6, 8, 4)
        layout.setSpacing(2)
        self._populate(layout, menu, content)
        layout.addStretch(1)
        scroll.setWidget(content)
        self._menus.append(menu)
        return self.addTab(scroll, _label(title))

    def _populate(self, layout: QHBoxLayout, menu, parent: QWidget) -> None:
        """Fill ``layout`` with groups derived from ``menu.actions()``."""
        group: RibbonGroup | None = None
        for action in menu.actions():
            if action.isSeparator():
                # a separator closes the current run; the next item starts a
                # fresh group.
                group = None
                continue
            if action.menu() is not None:
                # sub-menu -> a dropdown button in the current group (the
                # button carries its own label, so no group title).
                if group is None:
                    group = RibbonGroup("", parent)
                    layout.addWidget(group)
                group.add_dropdown(action)
                continue
            if group is None:
                group = RibbonGroup("", parent)
                layout.addWidget(group)
            group.add_action(action)
        if self._icon_only:
            self._apply_icon_only_to(parent.findChildren(QToolButton))

    # -- icon-only display -------------------------------------------------
    def set_icon_only(self, enabled: bool) -> None:
        """Show command buttons as icons only (labels move to tooltips)."""
        self._icon_only = bool(enabled)
        self._apply_icon_only_to(self.findChildren(QToolButton))
        # icon-only buttons are shorter: let the bar shrink accordingly.
        self.setMinimumHeight(56 if self._icon_only else 92)
        self.updateGeometry()

    def is_icon_only(self) -> bool:
        return self._icon_only

    def _apply_icon_only_to(self, buttons) -> None:
        for button in buttons:
            if button is self._minimize_button:
                continue
            # QTabWidget/QScrollArea expose internal QToolButtons (tab scroll
            # arrows); only real command buttons carry an action or a menu.
            if button.defaultAction() is None and button.menu() is None:
                continue
            if self._icon_only:
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setMinimumWidth(_ICON_ONLY_MIN.width())
                button.setMinimumHeight(_ICON_ONLY_MIN.height())
            else:
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                width = button.property("ribbon_full_width")
                button.setMinimumWidth(
                    int(width) if width is not None else _BUTTON_MIN.width()
                )
                button.setMinimumHeight(_BUTTON_MIN.height())
            button.updateGeometry()

    # -- minimization ------------------------------------------------------
    def set_minimized(self, minimized: bool) -> None:
        """Collapse the ribbon to its tab row (or restore the full bar)."""
        minimized = bool(minimized)
        self._minimized = minimized
        if minimized:
            self._hide_popup()
            # QTabWidget's page area is squeezed to zero by capping the height
            # at the tab bar's own height; the tabs stay visible and clickable.
            # ``minimumHeight`` must be released first, otherwise it wins over
            # ``maximumHeight`` and the page area is merely clipped.
            height = self.tabBar().sizeHint().height()
            self.setMinimumHeight(0)
            self.setMaximumHeight(max(height, 24))
        else:
            self.setMaximumHeight(16777215)  # QWIDGETSIZE_MAX
            self.setMinimumHeight(56 if self._icon_only else 92)
        self._minimize_button.setArrowType(
            Qt.ArrowType.DownArrow if minimized else Qt.ArrowType.UpArrow
        )
        self._minimize_button.setToolTip(
            "Expand the Ribbon" if minimized else "Minimize the Ribbon"
        )
        self.updateGeometry()

    def is_minimized(self) -> bool:
        return self._minimized

    def _on_minimize_clicked(self, *_args) -> None:
        self.set_minimized(not self._minimized)
        self.minimize_toggled.emit(self._minimized)

    def _on_tab_clicked(self, index: int) -> None:
        if self._minimized and 0 <= index < len(self._menus):
            self._show_popup(index)

    def _hide_popup(self) -> None:
        if self._popup is not None:
            self._popup.hide()
            self._popup.deleteLater()
            self._popup = None

    def _show_popup(self, index: int) -> None:
        """Pop the commands of ``index`` out from the collapsed tab row."""
        self._hide_popup()
        popup = QFrame(self, Qt.WindowType.Popup)
        popup.setObjectName("RibbonPopup")
        popup.setFrameShape(QFrame.Shape.StyledPanel)
        popup.setMinimumWidth(360)
        outer = QVBoxLayout(popup)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(2)
        title = QLabel(_label(self.tabText(index)), popup)
        title.setStyleSheet("font-weight: bold;")
        outer.addWidget(title)
        scroll = QScrollArea(popup)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        layout = QHBoxLayout(content)
        layout.setContentsMargins(2, 4, 2, 4)
        layout.setSpacing(2)
        self._populate(layout, self._menus[index], content)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        popup.adjustSize()
        # place the panel just below the clicked tab.
        bar = self.tabBar()
        rect = bar.tabRect(index)
        pos = bar.mapToGlobal(rect.bottomLeft())
        popup.move(pos)
        # clicking a plain command closes the pop-out (like a menu).
        for button in popup.findChildren(QToolButton):
            menu = button.menu()
            if menu is not None:
                menu.aboutToHide.connect(popup.hide)
            else:
                button.clicked.connect(popup.hide)
        self._popup = popup
        popup.show()
