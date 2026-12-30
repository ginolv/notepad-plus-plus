"""File browser panel (ui).

A dockable sidebar that shows the directory tree rooted at the current project
(or the current file's folder). The panel provides a path input, an "up" button
and a name filter, and emits ``file_activated`` when the user opens a file.
"""
from __future__ import annotations

import os

from npp.core.filetree import TreeNode, build_tree, filter_tree, find_node
from npp.qt import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)


class FileBrowserPanel(QWidget):
    """Directory tree with path navigation and filtering."""

    #: emitted with the absolute path of a file the user activated.
    file_activated = pyqtSignal(str)

    def __init__(self, parent=None, listdir=None) -> None:
        super().__init__(parent)
        self._listdir = listdir  # injectable for tests
        self._root: str | None = None
        self._tree: TreeNode | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        nav = QHBoxLayout()
        self.up_button = QPushButton()
        self.up_button.setFixedWidth(28)
        up_icon = self._standard_icon("SP_ArrowUp")
        if up_icon is not None:
            self.up_button.setIcon(up_icon)
            self.up_button.setText("")   # icon only, no ".." text
        self.up_button.setToolTip("Parent directory")
        self.up_button.clicked.connect(self._go_up)
        self.path_edit = QLineEdit()
        self.path_edit.returnPressed.connect(self._go_to_path)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("filter")
        self.filter_edit.textChanged.connect(self._apply_filter)
        nav.addWidget(self.up_button)
        nav.addWidget(self.path_edit, 1)
        nav.addWidget(self.filter_edit, 1)
        layout.addLayout(nav)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemDoubleClicked.connect(self._on_item_activated)
        self.tree.itemExpanded.connect(lambda item: self._set_dir_icon(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._set_dir_icon(item, False))
        layout.addWidget(self.tree, 1)

    # -- public -------------------------------------------------------------
    def set_root(self, root: str) -> None:
        """Point the browser at ``root`` and rebuild the tree."""
        self._root = root
        self.path_edit.setText(root)
        self._rebuild()

    def current_root(self) -> str | None:
        return self._root

    def refresh(self) -> None:
        self._rebuild()

    # -- internals ----------------------------------------------------------
    def _rebuild(self) -> None:
        self.tree.clear()
        if not self._root or not os.path.isdir(self._root):
            return
        self._tree = build_tree(self._root, listdir=self._listdir)
        self._populate(self._tree, None)
        self.path_edit.setText(self._root)

    def _standard_icon(self, name: str):
        """A QStyle standard icon by ``StandardPixmap`` name, or ``None``."""
        sp = getattr(QStyle.StandardPixmap, name, None)
        if sp is None:
            return None
        icon = self.style().standardIcon(sp)
        return None if icon.isNull() else icon

    def _populate(self, node: TreeNode, parent_item: QTreeWidgetItem | None) -> None:
        for child in node.children:
            item = QTreeWidgetItem([child.name])
            item.setData(0, 0x0100, child.path)  # Qt.UserRole
            item.setData(0, 0x0101, child.is_dir)  # role 0x0101: is-directory flag
            icon = self._standard_icon("SP_DirIcon" if child.is_dir else "SP_FileIcon")
            if icon is not None:
                item.setIcon(0, icon)
            if child.is_dir:
                self._populate(child, item)
            if parent_item is None:
                self.tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)

    def _set_dir_icon(self, item: QTreeWidgetItem, is_open: bool) -> None:
        """Swap a directory item between the closed/open folder icon."""
        if not item.data(0, 0x0101):  # not a directory
            return
        icon = self._standard_icon("SP_DirOpenIcon" if is_open else "SP_DirIcon")
        if icon is not None:
            item.setIcon(0, icon)

    def _on_item_activated(self, item: QTreeWidgetItem, _column: int) -> None:
        path = item.data(0, 0x0100)
        if path and os.path.isfile(path):
            self.file_activated.emit(path)

    def _go_up(self) -> None:
        if not self._root:
            return
        parent = os.path.dirname(self._root)
        if parent and parent != self._root:
            self.set_root(parent)

    def _go_to_path(self) -> None:
        text = self.path_edit.text().strip()
        if text and os.path.isdir(text):
            self.set_root(text)

    def _apply_filter(self, text: str) -> None:
        if self._tree is None:
            return
        self.tree.clear()
        filtered = filter_tree(self._tree, text) if text.strip() else self._tree
        self._populate(filtered, None)
