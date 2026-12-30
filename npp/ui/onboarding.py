"""First-run onboarding dialog (UI layer).

Shown once, on the very first launch, so the user can pick a handful of
defaults.  Selecting any option marks onboarding as completed (the C++ fork
shows the dialog unless ``_editorSettings.onboardingCompleted``).
"""
from __future__ import annotations

from npp.qt import Qt, QDialog, QCheckBox, QLabel, QComboBox, QVBoxLayout


class FirstRunDialog(QDialog):
    """A compact setup wizard for the first launch."""

    def __init__(
        self,
        parent: "object | None" = None,
        auto_detect: bool = True,
        format_on_save: bool = False,
        channels: tuple[str, ...] = ("stable", "candidate"),
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Welcome to Notepad++")
        self.resize(520, 360)

        layout = QVBoxLayout(self)
        title = QLabel("<h3>First-run setup</h3>")
        title.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(title)

        description = QLabel(
            "Pick a few defaults now. You can change all of these later in Preferences."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        self.auto_detect_check = QCheckBox("Enable automatic language detection")
        self.auto_detect_check.setChecked(auto_detect)
        layout.addWidget(self.auto_detect_check)

        self.format_on_save_check = QCheckBox("Enable format on save")
        self.format_on_save_check.setChecked(format_on_save)
        layout.addWidget(self.format_on_save_check)

        channel_box = QLabel("Update channel")
        layout.addWidget(channel_box)
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(list(channels))
        layout.addWidget(self.channel_combo)

        layout.addStretch(1)

    # -- results -----------------------------------------------------------
    def auto_detect(self) -> bool:
        return self.auto_detect_check.isChecked()

    def format_on_save(self) -> bool:
        return self.format_on_save_check.isChecked()

    def channel(self) -> str:
        return self.channel_combo.currentText()

    def was_accepted(self) -> bool:
        """True when the user finished the wizard (cancelling skips onboarding)."""
        return self.result() == QDialog.DialogCode.Accepted

    def accept(self) -> None:  # noqa: D102 - Qt override
        super().accept()

    def done(self, result: "int") -> None:  # noqa: D102 - Qt override
        super().done(result)