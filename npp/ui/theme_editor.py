"""Theme customisation dialog with live preview (T20).

Lets the user pick a shipped or custom theme, tweak any individual colour role
with fine granularity, watch a live preview, then either

* **Save (Overwrite)** the original theme (persisted as an override for shipped
  themes, or replacing the stored colours for a custom theme), or
* **Save as New** -- persist a brand-new custom theme alongside the shipped ones.

All persistence goes through :class:`~npp.core.theme_store.ThemeStore`.  The
dialog never opens a modal input dialog under ``offscreen`` -- tests drive
:meth:`save_as_new` / :meth:`set_role_color` directly.
"""
from __future__ import annotations

import os

from npp.core.theme import Theme, ensure_theme_readable, light_theme
from npp.core.theme_store import ThemeStore
from npp.qt import (
    QColor,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPainter,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)

from .colorbutton import ColorButton

#: (group title, roles) -- every Theme colour role is editable.
ROLE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Editor", ("background", "foreground", "caretLineBackground", "selectionBackground")),
    ("Line numbers", ("lineNumberBackground", "lineNumberForeground")),
    ("Syntax", ("comment", "keyword", "number", "string", "operator")),
    ("Markup / structured", ("tag", "attribute", "property", "selector", "value", "constant")),
    ("Markdown / semantic", ("header", "emphasis", "code", "link", "list", "quote")),
    ("Window chrome", ("windowBackground", "windowForeground", "accent")),
    ("Folding", ("foldMargin", "foldMarginHighlight", "foldLine")),
)

#: human-readable labels for the colour pickers.
ROLE_LABELS: dict[str, str] = {
    "background": "Background",
    "foreground": "Foreground",
    "caretLineBackground": "Caret line",
    "selectionBackground": "Selection",
    "lineNumberBackground": "Gutter background",
    "lineNumberForeground": "Gutter text",
    "comment": "Comment",
    "keyword": "Keyword",
    "number": "Number",
    "string": "String",
    "operator": "Operator",
    "tag": "Tag",
    "attribute": "Attribute",
    "property": "Property",
    "selector": "Selector",
    "value": "Value",
    "constant": "Constant",
    "header": "Header",
    "emphasis": "Emphasis",
    "code": "Code",
    "link": "Link",
    "list": "List",
    "quote": "Quote",
    "windowBackground": "Window background",
    "windowForeground": "Window text",
    "accent": "Accent",
    "foldMargin": "Fold margin",
    "foldMarginHighlight": "Fold margin (hover)",
    "foldLine": "Fold line",
}

#: all editable colour roles in display order.
ALL_ROLES: tuple[str, ...] = tuple(
    role for _title, roles in ROLE_GROUPS for role in roles
)


def _headless() -> bool:
    from .colorbutton import _headless as color_headless

    return color_headless()


def _copy_theme(theme: Theme) -> Theme:
    return Theme.from_dict(theme.to_dict())


class ThemePreview(QWidget):
    """A small live rendering of a :class:`Theme` (editor + gutter + chrome)."""

    def __init__(self, theme: Theme | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = ensure_theme_readable(_copy_theme(theme or light_theme()))
        self.setMinimumSize(300, 200)

    def theme(self) -> Theme:
        return self._theme

    def set_theme(self, theme: Theme) -> None:
        # ensure_theme_readable mutates its argument, so work on a copy.
        self._theme = ensure_theme_readable(_copy_theme(theme))
        self.update()

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        t = self._theme
        painter = QPainter(self)
        try:
            self._paint(painter, t)
        finally:
            painter.end()

    def _paint(self, painter: QPainter, t: Theme) -> None:
        width, height = self.width(), self.height()
        bar = 24
        gutter = 34
        # window chrome band
        painter.fillRect(0, 0, width, bar, QColor(t.windowBackground))
        painter.setPen(QColor(t.windowForeground))
        painter.drawText(8, 16, "Preview")
        # line-number gutter
        painter.fillRect(0, bar, gutter, height - bar, QColor(t.lineNumberBackground))
        painter.setPen(QColor(t.lineNumberForeground))
        # editor body
        painter.fillRect(gutter, bar, width - gutter, height - bar, QColor(t.background))
        # caret line + selection blocks
        row = 20
        painter.fillRect(gutter, bar + row, width - gutter, row, QColor(t.caretLineBackground))
        painter.fillRect(gutter + 46, bar + row * 3, 86, 15, QColor(t.selectionBackground))
        # sample lines: (text, colour)
        samples: tuple[tuple[str, int], ...] = (
            ("# comment", t.comment),
            ("def foo(x):", t.keyword),
            ("    return 42", t.number),
            ("    s = 'text'", t.string),
            ("    a + b", t.operator),
            ("# Title", t.header),
            ("*emphasis*", t.emphasis),
            ("`code`", t.code),
            ("[link](url)", t.link),
            ("- list item", t.list),
            ("> quote", t.quote),
        )
        painter.setPen(QColor(t.lineNumberForeground))
        for index in range(len(samples)):
            painter.drawText(8, bar + row * (index + 1) + 14, str(index + 1))
        for index, (text, colour) in enumerate(samples):
            painter.setPen(QColor(colour))
            painter.drawText(gutter + 8, bar + row * (index + 1) + 14, text)


class ThemeEditorDialog(QDialog):
    """Fine-grained theme editor: pick a theme, tweak colours, preview, save."""

    #: emitted with the saved :class:`Theme` after an overwrite / save-as-new.
    theme_saved = pyqtSignal(object)

    def __init__(
        self,
        parent: QWidget | None = None,
        store: ThemeStore | None = None,
        theme_id: str = "builtin.light",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Customize Theme")
        self.resize(780, 620)
        self._store = store or ThemeStore()
        self._theme_id = theme_id
        self._base = self._store.resolve(theme_id) or light_theme()
        self._working = _copy_theme(self._base)
        #: the last theme persisted by save_overwrite / save_as_new.
        self.saved_theme: Theme | None = None

        root = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        for tid in self._store.themes():
            self.theme_combo.addItem(self._store.display_name(tid), tid)
        self.theme_combo.currentIndexChanged.connect(self._on_combo_changed)
        top.addWidget(self.theme_combo, 1)
        root.addLayout(top)

        body = QHBoxLayout()
        # left: per-role colour pickers inside a scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        picker = QWidget()
        picker_layout = QVBoxLayout(picker)
        self.color_buttons: dict[str, ColorButton] = {}
        for title, roles in ROLE_GROUPS:
            group = QGroupBox(title)
            form = QFormLayout(group)
            for role in roles:
                button = ColorButton(getattr(self._working, role))
                button.color_changed.connect(
                    lambda color, r=role: self._on_color_picked(r, color)
                )
                form.addRow(ROLE_LABELS.get(role, role), button)
                self.color_buttons[role] = button
            picker_layout.addWidget(group)
        picker_layout.addStretch(1)
        scroll.setWidget(picker)
        body.addWidget(scroll, 1)

        # right: live preview
        preview_box = QVBoxLayout()
        preview_box.addWidget(QLabel("Preview"))
        self.preview = ThemePreview(self._working)
        preview_box.addWidget(self.preview, 1)
        body.addLayout(preview_box, 1)
        root.addLayout(body, 1)

        buttons = QHBoxLayout()
        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset_to_base)
        self.overwrite_button = QPushButton("Save (Overwrite)")
        self.overwrite_button.clicked.connect(self._on_overwrite_clicked)
        self.save_as_button = QPushButton("Save as New...")
        self.save_as_button.clicked.connect(self._on_save_as_clicked)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        buttons.addWidget(self.overwrite_button)
        buttons.addWidget(self.save_as_button)
        buttons.addWidget(self.cancel_button)
        root.addLayout(buttons)

        self._select_theme_in_combo(theme_id)

    # -- public API --------------------------------------------------------
    def working_theme(self) -> Theme:
        """A copy of the current (possibly edited) theme."""
        return _copy_theme(self._working)

    def set_role_color(self, role: str, color: int) -> None:
        """Set one role's colour, updating the preview and the picker."""
        button = self.color_buttons.get(role)
        if button is None:
            return
        button.apply_color(color)  # emits -> _on_color_picked updates working
        # ensure the working copy is in step even if the signal was blocked
        setattr(self._working, role, color)
        self.preview.set_theme(self._working)

    def select_theme(self, theme_id: str) -> None:
        """Load ``theme_id`` from the store into the editor."""
        theme = self._store.resolve(theme_id)
        if theme is None:
            return
        self._theme_id = theme_id
        self._base = theme
        self._working = _copy_theme(theme)
        for role, button in self.color_buttons.items():
            button.blockSignals(True)
            button.apply_color(getattr(self._working, role))
            button.blockSignals(False)
        self._select_theme_in_combo(theme_id)
        self.preview.set_theme(self._working)

    def reset_to_base(self) -> None:
        """Discard edits and reload the base theme."""
        self.select_theme(self._theme_id)

    def save_overwrite(self) -> Theme:
        """Persist the working theme over the current theme id; return it."""
        saved = self._store.overwrite(self._theme_id, self.working_theme())
        self.saved_theme = saved
        self._base = saved
        self._working = _copy_theme(saved)
        self.theme_saved.emit(saved)
        return saved

    def save_as_new(self, name: str) -> Theme:
        """Persist the working theme as a new custom theme; select and return it."""
        saved = self._store.save_new(name, self.working_theme())
        self.saved_theme = saved
        self._theme_id = saved.id
        self._base = saved
        self._working = _copy_theme(saved)
        if self.theme_combo.findData(saved.id) < 0:
            self.theme_combo.addItem(self._store.display_name(saved.id), saved.id)
        self._select_theme_in_combo(saved.id)
        self.preview.set_theme(self._working)
        self.theme_saved.emit(saved)
        return saved

    # -- internals ---------------------------------------------------------
    def _select_theme_in_combo(self, theme_id: str) -> None:
        index = self.theme_combo.findData(theme_id)
        if index >= 0:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(index)
            self.theme_combo.blockSignals(False)

    def _on_combo_changed(self, index: int) -> None:
        if index < 0:
            return
        theme_id = self.theme_combo.itemData(index)
        if isinstance(theme_id, str) and theme_id != self._theme_id:
            self.select_theme(theme_id)

    def _on_color_picked(self, role: str, color: int) -> None:
        setattr(self._working, role, color)
        self.preview.set_theme(self._working)

    def _on_overwrite_clicked(self) -> None:
        self.save_overwrite()
        self.accept()

    def _on_save_as_clicked(self) -> None:
        if _headless():
            return
        name, ok = QInputDialog.getText(
            self, "Save Theme As", "New theme name:", text="My Theme"
        )
        if ok and name.strip():
            self.save_as_new(name.strip())
            self.accept()
