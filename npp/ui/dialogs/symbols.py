"""Document Symbols dialog (modeless).

Shows the outline (classes/functions/variables) of the current document.
Double-clicking an entry navigates the editor to that symbol.
"""
from __future__ import annotations

from npp.qt import (
    QDialog,
    QDialogButtonBox,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    Qt,
    pyqtSignal,
)


class SymbolsDialog(QDialog):
    #: emitted with a :class:`SymbolInfo` when the user activates a row.
    symbol_selected = pyqtSignal(object)

    def __init__(self, parent=None, symbols: list | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Document Symbols")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._symbols = list(symbols or [])

        layout = QVBoxLayout(self)
        self.list = QListWidget()
        for symbol in self._symbols:
            name = symbol.name
            kind = symbol.kind
            line = symbol.range.start.line + 1
            item = QListWidgetItem(f"{kind:<10} {name}   (line {line})")
            self.list.addItem(item)
        layout.addWidget(self.list)

        buttons = QDialogButtonBox()
        close_btn = buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)
        close_btn.clicked.connect(self.close)

        self.list.itemDoubleClicked.connect(self._on_activated)

    def _on_activated(self, item: QListWidgetItem) -> None:
        index = self.list.row(item)
        if 0 <= index < len(self._symbols):
            self.symbol_selected.emit(self._symbols[index])
