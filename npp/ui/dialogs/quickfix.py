"""Quick Fixes dialog (modeless).

Lists the code actions available at the cursor; the user selects the ones to
apply and clicks "Apply Selected". The dialog stays open so several fixes can
be run in a row.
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


class QuickFixDialog(QDialog):
    #: emitted with the list of chosen :class:`CodeAction` objects.
    actions_requested = pyqtSignal(list)

    def __init__(self, parent=None, actions: list | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Quick Fixes")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._actions = list(actions or [])

        layout = QVBoxLayout(self)
        self.list = QListWidget()
        for action in self._actions:
            item = QListWidgetItem(action.title)
            item.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(item)
        layout.addWidget(self.list)

        buttons = QDialogButtonBox()
        apply_btn = buttons.addButton("Apply Selected", QDialogButtonBox.ButtonRole.ActionRole)
        close_btn = buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)

        apply_btn.clicked.connect(self._apply)
        close_btn.clicked.connect(self.close)

    def _apply(self) -> None:
        selected = [
            action
            for index, action in enumerate(self._actions)
            if index < self.list.count()
            and self.list.item(index).checkState() == Qt.CheckState.Checked
        ]
        if selected:
            self.actions_requested.emit(selected)
