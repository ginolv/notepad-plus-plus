"""Outline dock panel (T19).

A tree showing the current document's structure -- Markdown headings or source
definitions (functions / methods / classes).  Activating an entry navigates the
editor to that line.  The panel is deliberately dumb: it receives pre-built
:class:`OutlineNode` trees via :meth:`refresh` and emits the chosen line via
the :attr:`navigate` signal, so it can be driven headlessly in tests.
"""
from __future__ import annotations

from npp.core.outline import OutlineNode, build_outline
from npp.qt import (
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    Qt,
    pyqtSignal,
)


class OutlinePanel(QWidget):
    #: emitted with the 0-based line of the selected entry.
    navigate = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(1)
        layout.addWidget(self.tree)
        self.tree.itemClicked.connect(self._on_clicked)

    # -- public API --------------------------------------------------------
    def refresh(self, text: str, language: str) -> None:
        """Rebuild the tree from ``text`` structured as ``language``."""
        nodes = build_outline(text, language)
        self.tree.clear()
        for node in nodes:
            self._append(None, node)
        if not nodes:
            item = QTreeWidgetItem(["No symbols."])
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(item)

    def selected_line(self) -> int | None:
        """0-based line of the current item, or ``None`` if none selected."""
        item = self.tree.currentItem()
        if item is None:
            return None
        data = item.data(0, Qt.ItemDataRole.UserRole)
        return int(data) if data is not None else None

    # -- internals ---------------------------------------------------------
    def _append(self, parent: QTreeWidgetItem | None, node: OutlineNode) -> None:
        item = QTreeWidgetItem([node.name])
        item.setData(0, Qt.ItemDataRole.UserRole, node.line)
        if node.kind:
            item.setToolTip(0, node.kind)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        for child in node.children:
            self._append(item, child)

    def _on_clicked(self, item: QTreeWidgetItem) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data is not None:
            self.navigate.emit(int(data))
