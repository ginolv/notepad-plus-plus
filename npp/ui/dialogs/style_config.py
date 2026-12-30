"""Style Configurator dialog (P1-1): per-language / per-style overrides."""
from __future__ import annotations

from npp.core.style_config import clear_style_override, set_style_override
from npp.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from ..colorbutton import ColorButton
from ..editor import LexerRegistry

_MAX_STYLES = 128


class StyleConfiguratorDialog(QDialog):
    """Choose a language, pick a lexer style, override foreground/bold/italic."""

    def __init__(
        self,
        parent=None,
        language_id: str = "python",
        overrides: dict | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Style Configurator")
        self.resize(620, 520)
        self._overrides: dict[str, dict[str, dict]] = {
            lang: {k: dict(v) for k, v in styles.items()}
            for lang, styles in (overrides or {}).items()
        }
        self._lexer = None
        self._styles: list[tuple[int, str]] = []

        root = QVBoxLayout(self)
        top = QFormLayout()
        self.language_combo = QComboBox()
        for lang in LexerRegistry.ids():
            self.language_combo.addItem(LexerRegistry.display_name(lang), lang)
        top.addRow("Language:", self.language_combo)
        root.addLayout(top)

        body = QHBoxLayout()
        self.style_list = QListWidget()
        body.addWidget(self.style_list, 1)

        side = QVBoxLayout()
        fg_row = QHBoxLayout()
        fg_row.addWidget(QLabel("Foreground:"))
        self.foreground_button = ColorButton(0x000000)
        fg_row.addWidget(self.foreground_button)
        side.addLayout(fg_row)
        self.bold_check = QCheckBox("Bold")
        self.italic_check = QCheckBox("Italic")
        side.addWidget(self.bold_check)
        side.addWidget(self.italic_check)
        self.apply_button = QPushButton("Apply to Style")
        self.apply_button.clicked.connect(self._on_apply_clicked)
        side.addWidget(self.apply_button)
        self.reset_button = QPushButton("Reset Style")
        self.reset_button.clicked.connect(self._on_reset_clicked)
        side.addWidget(self.reset_button)
        side.addStretch(1)
        body.addLayout(side)
        root.addLayout(body, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.language_combo.currentIndexChanged.connect(lambda _i: self._on_language_changed())
        self.style_list.currentRowChanged.connect(lambda _r: self._on_style_selected())
        self.select_language(language_id)

    # -- public API --------------------------------------------------------
    def language(self) -> str:
        data = self.language_combo.currentData()
        return str(data) if data else "plain text"

    def select_language(self, language_id: str) -> None:
        index = self.language_combo.findData(language_id)
        if index >= 0:
            self.language_combo.blockSignals(True)
            self.language_combo.setCurrentIndex(index)
            self.language_combo.blockSignals(False)
        self._load_styles(language_id)

    def set_style(
        self,
        style_index: int,
        *,
        foreground: int | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
    ) -> None:
        self._overrides = set_style_override(
            self._overrides,
            self.language(),
            style_index,
            foreground=foreground,
            bold=bold,
            italic=italic,
        )
        if self._current_style_index() == style_index:
            self._refresh_side()

    def clear_style(self, style_index: int) -> None:
        self._overrides = clear_style_override(self._overrides, self.language(), style_index)
        if self._current_style_index() == style_index:
            self._refresh_side()

    def result_overrides(self) -> dict[str, dict[str, dict]]:
        return {
            lang: {k: dict(v) for k, v in styles.items()}
            for lang, styles in self._overrides.items()
        }

    # -- internals ---------------------------------------------------------
    def _load_styles(self, language_id: str) -> None:
        self._styles = []
        self._lexer = LexerRegistry.lexer_for_name(language_id)
        if self._lexer is not None:
            self._lexer.setParent(self)
            for index in range(_MAX_STYLES):
                description = self._lexer.description(index)
                if not description:
                    break
                self._styles.append((index, description))
        if not self._styles:
            self._styles.append((0, "Default"))
        self.style_list.blockSignals(True)
        self.style_list.clear()
        for index, description in self._styles:
            self.style_list.addItem(f"{index}: {description}")
        self.style_list.setCurrentRow(0)
        self.style_list.blockSignals(False)
        self._refresh_side()

    def _on_language_changed(self) -> None:
        self._load_styles(self.language())

    def _current_style_index(self) -> int | None:
        row = self.style_list.currentRow()
        if 0 <= row < len(self._styles):
            return self._styles[row][0]
        return None

    def _on_style_selected(self) -> None:
        self._refresh_side()

    def _refresh_side(self) -> None:
        index = self._current_style_index()
        if index is None:
            return
        spec = self._overrides.get(self.language(), {}).get(str(index), {})
        self.bold_check.setChecked(bool(spec.get("bold", False)))
        self.italic_check.setChecked(bool(spec.get("italic", False)))
        if "foreground" in spec:
            self.foreground_button.apply_color(spec["foreground"])

    def _on_apply_clicked(self) -> None:
        index = self._current_style_index()
        if index is None:
            return
        self.set_style(
            index,
            foreground=self.foreground_button.color(),
            bold=self.bold_check.isChecked(),
            italic=self.italic_check.isChecked(),
        )

    def _on_reset_clicked(self) -> None:
        index = self._current_style_index()
        if index is not None:
            self.clear_style(index)
