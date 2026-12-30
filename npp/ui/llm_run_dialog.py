"""AI run dialog (UI layer).

KB261227 phase 4: shown when a rule is triggered from the AI menu.  Lets
the user review / edit the system prompt (prefilled from a preset rule),
append extra context, and choose the output target -- then runs.

Core path is headless-friendly: :meth:`result_run` returns the edited
prompt / context / output target without any ``exec()``.
"""
from __future__ import annotations

from npp.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.llm_config import (
    LLMRule,
    OUTPUT_NEW_DOC,
    OUTPUT_REPLACE,
    OUTPUT_SMART,
    normalize_output,
)

#: smart -> resolved at apply time (selection: replace; whole doc: new tab).
_OUTPUT_LABELS = (
    ("Smart (selection: replace; whole document: new tab)", OUTPUT_SMART),
    ("Replace selection / document", OUTPUT_REPLACE),
    ("Write to a new document", OUTPUT_NEW_DOC),
)


class LLMRunDialog(QDialog):
    """Review-and-run dialog for one LLM rule."""

    def __init__(
        self,
        rule: LLMRule,
        rules: list[LLMRule],
        source_preview: str,
        output_target: str = OUTPUT_SMART,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"AI: {rule.name}")
        self._rule = rule
        self._rules = rules

        root = QVBoxLayout(self)

        # source preview (what will be processed)
        preview_label = QLabel(
            f"Input: {source_preview[:80]}..."
            if len(source_preview) > 80
            else f"Input: {source_preview}"
        )
        root.addWidget(preview_label)

        # preset rule picker
        self.rule_combo = QComboBox()
        self.rule_combo.addItem("(keep current prompt)", None)
        for r in rules:
            self.rule_combo.addItem(r.name, r.name)
        self.rule_combo.currentIndexChanged.connect(self._on_rule_picked)
        root.addWidget(self.rule_combo)

        # editable system prompt
        prompt_group = QGroupBox("System prompt (editable)")
        prompt_layout = QVBoxLayout(prompt_group)
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setPlainText(rule.system_prompt)
        self.prompt_edit.setMinimumHeight(120)
        prompt_layout.addWidget(self.prompt_edit)
        root.addWidget(prompt_group)

        # extra context appended to the user message
        context_group = QGroupBox("Extra context (appended to the input)")
        context_layout = QVBoxLayout(context_group)
        self.context_edit = QPlainTextEdit()
        self.context_edit.setPlaceholderText(
            "e.g. focus on the performance section; paste a style guide..."
        )
        self.context_edit.setMinimumHeight(70)
        context_layout.addWidget(self.context_edit)
        root.addWidget(context_group)

        # output target
        target_row = QHBoxLayout()
        target_row.addWidget(QLabel("Output:"))
        self.target_combo = QComboBox()
        for label, value in _OUTPUT_LABELS:
            self.target_combo.addItem(label, value)
        index = self.target_combo.findData(normalize_output(output_target))
        self.target_combo.setCurrentIndex(max(0, index))
        target_row.addWidget(self.target_combo)
        target_row.addStretch()
        root.addLayout(target_row)

        self.remember_check = QCheckBox("Remember this output choice")
        self.remember_check.setChecked(True)
        root.addWidget(self.remember_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Run")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _on_rule_picked(self, _index: int) -> None:
        """Fill the prompt from the picked preset rule (user may still edit)."""
        name = self.rule_combo.currentData()
        if not name:
            return
        for r in self._rules:
            if r.name == name:
                self.prompt_edit.setPlainText(r.system_prompt)
                break

    # -- results -----------------------------------------------------------

    def system_prompt(self) -> str:
        return self.prompt_edit.toPlainText()

    def extra_context(self) -> str:
        return self.context_edit.toPlainText().strip()

    def output_target(self) -> str:
        return normalize_output(self.target_combo.currentData())

    def remember_output(self) -> bool:
        return self.remember_check.isChecked()

    def result_run(self) -> dict:
        """The dialog's outcome without needing ``exec()`` (headless tests)."""
        return {
            "system_prompt": self.system_prompt(),
            "extra_context": self.extra_context(),
            "output": self.output_target(),
            "remember": self.remember_output(),
        }
