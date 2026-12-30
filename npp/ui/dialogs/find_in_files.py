"""Find in Files dialog.

Collects the search directory, include globs, needle and options, then hands the
query to the caller which runs :func:`npp.core.filesearch.find_in_files`.
"""
from __future__ import annotations

from npp.qt import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from ...core.filesearch import DEFAULT_INCLUDES
from ...core.search import SearchOptions


class FindInFilesDialog(QDialog):
    def __init__(self, parent=None, initial_needle: str = "", initial_dir: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Find in Files")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.find_edit = QLineEdit(initial_needle)
        self.replace_edit = QLineEdit("")
        self.dir_edit = QLineEdit(initial_dir)
        self.include_edit = QLineEdit(", ".join(DEFAULT_INCLUDES))

        browse_btn = QPushButton("Browse...")
        self._browse_button = browse_btn
        form.addRow("Find:", self.find_edit)
        form.addRow("Replace:", self.replace_edit)
        form.addRow("In directory:", self.dir_edit)
        form.addRow("File patterns:", self.include_edit)
        layout.addLayout(form)
        layout.addWidget(browse_btn)

        self.case_box = QCheckBox("Match case")
        self.word_box = QCheckBox("Whole word")
        self.regex_box = QCheckBox("Regular expression")
        layout.addWidget(self.case_box)
        layout.addWidget(self.word_box)
        layout.addWidget(self.regex_box)

        self._mode = "find"
        buttons = QDialogButtonBox()
        self._find_button = buttons.addButton(
            "Find", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self._replace_button = buttons.addButton(
            "Replace", QDialogButtonBox.ButtonRole.ActionRole
        )
        buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        self._find_button.clicked.connect(lambda: self._accept_with("find"))
        self._replace_button.clicked.connect(lambda: self._accept_with("replace"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        browse_btn.clicked.connect(self._browse)

    def _accept_with(self, mode: str) -> None:
        self._mode = mode
        self.accept()

    def _browse(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Search Directory", self.dir_edit.text())
        if directory:
            self.dir_edit.setText(directory)

    # -- accessors ---------------------------------------------------------
    def needle(self) -> str:
        return self.find_edit.text()

    def replacement(self) -> str:
        return self.replace_edit.text()

    def mode(self) -> str:
        return self._mode

    def directory(self) -> str:
        return self.dir_edit.text()

    def include_patterns(self) -> list[str]:
        return [p.strip() for p in self.include_edit.text().split(",") if p.strip()]

    def search_options(self) -> SearchOptions:
        return SearchOptions(
            regex=self.regex_box.isChecked(),
            match_case=self.case_box.isChecked(),
            whole_word=self.word_box.isChecked(),
        )
