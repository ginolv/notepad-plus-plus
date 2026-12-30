"""Column editor dialog (P0-12).

Collects a column operation to apply to the selected line range: either insert
a literal text at a fixed column, or fill the column with an incrementing
number sequence.
"""
from __future__ import annotations

from npp.qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)


class ColumnEditorDialog(QDialog):
    def __init__(self, parent=None, initial_column: int = 0) -> None:
        super().__init__(parent)
        self.setWindowTitle("Column Editor")
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Insert text", "text")
        self.mode_combo.addItem("Fill numbers", "numbers")
        self.text_edit = QLineEdit("")
        self.start_spin = QSpinBox()
        self.start_spin.setRange(-1_000_000_000, 1_000_000_000)
        self.start_spin.setValue(1)
        self.step_spin = QSpinBox()
        self.step_spin.setRange(-1_000_000_000, 1_000_000_000)
        self.step_spin.setValue(1)
        self.column_spin = QSpinBox()
        self.column_spin.setRange(0, 1_000_000)
        self.column_spin.setValue(max(0, int(initial_column)))

        form.addRow("Mode", self.mode_combo)
        form.addRow("Text", self.text_edit)
        form.addRow("Start", self.start_spin)
        form.addRow("Increment", self.step_spin)
        form.addRow("Column (0-based)", self.column_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict:
        """The chosen operation as a dict ready for ``_apply_column_editor``."""
        return {
            "mode": self.mode_combo.currentData() or "text",
            "text": self.text_edit.text(),
            "start": self.start_spin.value(),
            "step": self.step_spin.value(),
            "column": self.column_spin.value(),
        }
