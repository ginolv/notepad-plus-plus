"""LLM settings dialog (UI layer).

KB261227 phase 4: protocol-aware configuration editor.

* Protocol dropdown (openai-chat / openai-responses / anthropic-messages)
  with well-known endpoint presets (OpenAI / Anthropic / Zhipu gateways).
* Models field holds a whitespace-separated list; order = failover order.
* Retry policy (count / interval) for transient failures.
* The dialog's core path is modal-free so headless tests can drive
  :meth:`result_config` directly (no ``QDialog.exec``).
"""
from __future__ import annotations

from npp.qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.llm_config import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    DEFAULT_RETRY_COUNT,
    DEFAULT_RETRY_INTERVAL,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT_SECONDS,
    LLMConfig,
    PRESET_ENDPOINTS,
    RETRY_COUNT_MAX,
    RETRY_COUNT_MIN,
    RETRY_INTERVAL_MAX,
    RETRY_INTERVAL_MIN,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    TIMEOUT_MAX,
    TIMEOUT_MIN,
    normalize_api_key,
    normalize_base_url,
    normalize_models,
    normalize_protocol,
    normalize_retry_count,
    normalize_retry_interval,
    normalize_temperature,
    normalize_timeout,
)

_PROTOCOL_LABELS = (
    ("OpenAI - Chat Completion", "openai-chat"),
    ("OpenAI - Responses", "openai-responses"),
    ("Anthropic - Messages", "anthropic-messages"),
)


def _headless() -> bool:
    from npp.qt import QApplication
    import os

    return (
        QApplication.platformName() == "offscreen"
        or os.environ.get("NPP_HEADLESS") == "1"
    )


class LLMSettingsDialog(QDialog):
    """Protocol configuration editor.  :meth:`result_config` returns the value."""

    def __init__(self, config: LLMConfig | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("LLM Settings")
        self._config = (config or LLMConfig()).normalized()

        root = QVBoxLayout(self)
        form = QFormLayout()

        self.protocol_combo = QComboBox()
        for label, protocol in _PROTOCOL_LABELS:
            self.protocol_combo.addItem(label, protocol)
        self._select_protocol(self._config.protocol)
        self.protocol_combo.currentIndexChanged.connect(self._on_protocol_changed)
        form.addRow("Protocol", self.protocol_combo)

        self.preset_combo = QComboBox()
        self.preset_combo.addItem("(custom base URL)", None)
        for label, _protocol, url in PRESET_ENDPOINTS:
            self.preset_combo.addItem(label, url)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_chosen)
        form.addRow("Endpoint preset", self.preset_combo)

        self.base_url_edit = QLineEdit(self._config.base_url)
        self.base_url_edit.setPlaceholderText("https://... (any compatible endpoint)")
        form.addRow("Base URL", self.base_url_edit)

        self.models_edit = QLineEdit(self._config.models)
        self.models_edit.setPlaceholderText(
            "glm-4.6 glm-4-plus   (space separated; order = failover)"
        )
        form.addRow("Models", self.models_edit)

        self.api_key_edit = QLineEdit(self._config.api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        form.addRow("API Key", self.api_key_edit)

        self.temperature_spin = QDoubleSpinBox()
        self.temperature_spin.setRange(TEMPERATURE_MIN, TEMPERATURE_MAX)
        self.temperature_spin.setSingleStep(0.1)
        self.temperature_spin.setValue(self._config.temperature)
        form.addRow("Temperature", self.temperature_spin)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(TIMEOUT_MIN, TIMEOUT_MAX)
        self.timeout_spin.setSuffix(" s")
        self.timeout_spin.setValue(self._config.timeout_seconds)
        form.addRow("Timeout", self.timeout_spin)

        self.retry_count_spin = QSpinBox()
        self.retry_count_spin.setRange(RETRY_COUNT_MIN, RETRY_COUNT_MAX)
        self.retry_count_spin.setValue(self._config.retry_count)
        self.retry_count_spin.setToolTip("Retries for network errors / timeouts (per model)")
        form.addRow("Retry count", self.retry_count_spin)

        self.retry_interval_spin = QDoubleSpinBox()
        self.retry_interval_spin.setRange(RETRY_INTERVAL_MIN, RETRY_INTERVAL_MAX)
        self.retry_interval_spin.setSingleStep(0.5)
        self.retry_interval_spin.setSuffix(" s")
        self.retry_interval_spin.setValue(self._config.retry_interval)
        form.addRow("Retry interval", self.retry_interval_spin)

        root.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _select_protocol(self, protocol: str) -> None:
        protocol_id = normalize_protocol(protocol)
        index = self.protocol_combo.findData(protocol_id)
        self.protocol_combo.setCurrentIndex(max(0, index))

    def _on_protocol_changed(self, _index: int) -> None:
        """Snap the base URL / models to the protocol default if not custom.

        A URL equal to *any* known official default counts as "not yet
        customised" (a fresh config inherits the OpenAI default at
        construction), so switching protocols re-snaps it.  Same for the
        model list: any single *known* default model is replaced by the
        new protocol's default; a real model list is kept.
        """
        protocol = normalize_protocol(self.protocol_combo.currentData())
        current_url = self.base_url_edit.text().strip().rstrip("/")
        official_defaults = {u.rstrip("/") for u in DEFAULT_BASE_URLS.values()}
        if not current_url or current_url in official_defaults:
            self.base_url_edit.setText(normalize_base_url(protocol, ""))
        current_models = self.models_edit.text().strip()
        known_defaults = {m for m in DEFAULT_MODELS.values()}
        if not current_models or (current_models in known_defaults):
            self.models_edit.setText(normalize_models(protocol, ""))

    def _on_preset_chosen(self, _index: int) -> None:
        """Fill the base URL (and protocol) from the chosen preset endpoint."""
        url = self.preset_combo.currentData()
        if not url:
            return
        for _label, protocol, preset_url in PRESET_ENDPOINTS:
            if preset_url == url:
                self._select_protocol(protocol)
                self.base_url_edit.setText(url)
                break

    def _on_save(self) -> None:
        if not self.api_key_edit.text().strip():
            if not _headless():
                QMessageBox.warning(self, "LLM Settings", "Please enter an API key.")
            return
        self.accept()

    def result_config(self) -> LLMConfig:
        """The config implied by the widgets (normalized)."""
        protocol = normalize_protocol(self.protocol_combo.currentData())
        return LLMConfig(
            protocol=protocol,
            base_url=normalize_base_url(protocol, self.base_url_edit.text()),
            models=normalize_models(protocol, self.models_edit.text()),
            api_key=normalize_api_key(self.api_key_edit.text()),
            temperature=normalize_temperature(self.temperature_spin.value()),
            timeout_seconds=normalize_timeout(self.timeout_spin.value()),
            retry_count=normalize_retry_count(self.retry_count_spin.value()),
            retry_interval=normalize_retry_interval(self.retry_interval_spin.value()),
        ).normalized()
