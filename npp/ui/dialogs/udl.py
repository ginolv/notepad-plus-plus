"""User Defined Language (UDL) editor dialog (P1-2)."""
from __future__ import annotations

from npp.qt import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
)


class UdlDialog(QDialog):
    """Collect a new UDL definition: name, extensions, keywords, comment."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("User Defined Language")
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.name_edit = QLineEdit("")
        self.ext_edit = QLineEdit("")
        self.keywords_edit = QLineEdit("")
        self.comment_edit = QLineEdit("#")
        self.case_check = QCheckBox("Case sensitive")
        self.case_check.setChecked(True)
        form.addRow("Name:", self.name_edit)
        form.addRow("Extensions:", self.ext_edit)
        form.addRow("Keywords:", self.keywords_edit)
        form.addRow("Line comment:", self.comment_edit)
        form.addRow("", self.case_check)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict:
        return {
            "name": self.name_edit.text().strip(),
            "extensions": self.ext_edit.text(),
            "keywords": self.keywords_edit.text(),
            "line_comment": self.comment_edit.text(),
            "case_sensitive": self.case_check.isChecked(),
        }
