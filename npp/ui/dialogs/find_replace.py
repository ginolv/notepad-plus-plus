"""Find / Replace dialog (modeless).

The dialog stays open while the user clicks Find Next / Find Prev / Replace /
Replace All. Each button emits :attr:`action_requested` with the action key; the
owner performs the action and the dialog keeps its state. "Close" dismisses it.
"""
from __future__ import annotations

from npp.qt import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    Qt,
    pyqtSignal,
)

from ...core.search import SearchOptions


class FindReplaceDialog(QDialog):
    ACTION_FIND_NEXT = "find_next"
    ACTION_FIND_PREV = "find_prev"
    ACTION_REPLACE = "replace"
    ACTION_REPLACE_ALL = "replace_all"

    action_requested = pyqtSignal(str)
    #: emitted when the query text or any option changes (T14).  The owner
    #: recomputes the match count / current index and calls :meth:`set_match_status`.
    needle_changed = pyqtSignal()

    def __init__(
        self,
        parent=None,
        initial_needle: str = "",
        initial_replacement: str = "",
        show_replace: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find / Replace")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.find_edit = QLineEdit(initial_needle)
        self.replace_edit = QLineEdit(initial_replacement)
        form.addRow("Find:", self.find_edit)
        if show_replace:
            form.addRow("Replace with:", self.replace_edit)
        layout.addLayout(form)

        self.case_box = QCheckBox("Match case")
        self.word_box = QCheckBox("Whole word")
        self.regex_box = QCheckBox("Regular expression")
        self.wrap_box = QCheckBox("Wrap around")
        self.wrap_box.setChecked(True)
        layout.addWidget(self.case_box)
        layout.addWidget(self.word_box)
        layout.addWidget(self.regex_box)
        layout.addWidget(self.wrap_box)

        # T14: live match count / current index summary.
        self.match_status_label = QLabel("")
        self.match_status_label.setObjectName("matchStatus")
        layout.addWidget(self.match_status_label)

        buttons = QDialogButtonBox()
        self.find_next_btn = buttons.addButton("Find Next", QDialogButtonBox.ButtonRole.ActionRole)
        self.find_prev_btn = buttons.addButton("Find Prev", QDialogButtonBox.ButtonRole.ActionRole)
        if show_replace:
            self.replace_btn = buttons.addButton("Replace", QDialogButtonBox.ButtonRole.ActionRole)
            self.replace_all_btn = buttons.addButton("Replace All", QDialogButtonBox.ButtonRole.ActionRole)
        self.close_btn = buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)

        # Action buttons emit a request; they do NOT close the dialog.
        self.find_next_btn.clicked.connect(lambda: self._request(self.ACTION_FIND_NEXT))
        self.find_prev_btn.clicked.connect(lambda: self._request(self.ACTION_FIND_PREV))
        if show_replace:
            self.replace_btn.clicked.connect(lambda: self._request(self.ACTION_REPLACE))
            self.replace_all_btn.clicked.connect(lambda: self._request(self.ACTION_REPLACE_ALL))
        self.close_btn.clicked.connect(self.close)

        # T14: any query change invalidates the count / current index.
        self.find_edit.textChanged.connect(self._emit_needle_changed)
        self.case_box.stateChanged.connect(self._emit_needle_changed)
        self.word_box.stateChanged.connect(self._emit_needle_changed)
        self.regex_box.stateChanged.connect(self._emit_needle_changed)

    # -- match status ------------------------------------------------------
    def set_match_status(self, count: int, index: int) -> None:
        """Show ``共 N 个匹配，第 k 个`` (or ``无匹配``) in the dialog footer."""
        if count <= 0:
            self.match_status_label.setText("No matches")
        elif 1 <= index <= count:
            self.match_status_label.setText(
                f"{count} match{'es' if count != 1 else ''}, "
                f"current #{index}"
            )
        else:
            self.match_status_label.setText(
                f"{count} match{'es' if count != 1 else ''}"
            )

    def _emit_needle_changed(self, *_args) -> None:
        self.needle_changed.emit()

    # -- accessors ---------------------------------------------------------
    def needle(self) -> str:
        return self.find_edit.text()

    def replacement(self) -> str:
        return self.replace_edit.text()

    def search_options(self) -> SearchOptions:
        return SearchOptions(
            regex=self.regex_box.isChecked(),
            match_case=self.case_box.isChecked(),
            whole_word=self.word_box.isChecked(),
        )

    def wrap(self) -> bool:
        return self.wrap_box.isChecked()

    # -- slot --------------------------------------------------------------
    def _request(self, action: str) -> None:
        self.action_requested.emit(action)
