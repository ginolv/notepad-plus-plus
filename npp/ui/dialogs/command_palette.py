"""Command palette dialog (ui).

A modeless palette that fuzzy-filters a flat list of :class:`Command` objects.
Typing narrows the list; Enter or double-click emits ``command_selected`` with
the chosen command.
"""
from __future__ import annotations

from npp.core.commandpalette import Command, filter_commands
from npp.qt import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    Qt,
    pyqtSignal,
)


class CommandPaletteDialog(QDialog):
    """Fuzzy command palette."""

    #: emitted with the chosen :class:`Command`.
    command_selected = pyqtSignal(object)

    def __init__(self, parent=None, commands: list[Command] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Command Palette")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(420, 380)
        self._commands = list(commands or [])
        self._visible: list[Command] = []

        layout = QVBoxLayout(self)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type a command...")
        self.input.textChanged.connect(self._refresh)
        layout.addWidget(self.input)

        self.list = QListWidget()
        layout.addWidget(self.list, 1)

        self.list.itemDoubleClicked.connect(lambda item: self._choose(item))
        self.list.itemActivated.connect(lambda item: self._choose(item))

        self._refresh("")

    def _refresh(self, text: str) -> None:
        self._visible = filter_commands(self._commands, text)
        self.list.clear()
        for command in self._visible:
            item = QListWidgetItem(command.display())
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.list.currentRow() >= 0:
            self._choose(self.list.currentItem())
            return
        if key == Qt.Key.Key_Down and self.list.currentRow() < self.list.count() - 1:
            self.list.setCurrentRow(self.list.currentRow() + 1)
            return
        if key == Qt.Key.Key_Up and self.list.currentRow() > 0:
            self.list.setCurrentRow(self.list.currentRow() - 1)
            return
        super().keyPressEvent(event)

    def _choose(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        index = self.list.row(item)
        if 0 <= index < len(self._visible):
            self.command_selected.emit(self._visible[index])
