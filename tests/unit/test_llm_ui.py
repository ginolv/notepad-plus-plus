"""Unit tests for the LLM UI wiring (dialog, worker, main window).

KB261227 phase 4: the settings dialog is protocol-aware with presets,
multi-models and retry fields; the run dialog edits prompt/context/output
target; the main window routes through the failover orchestrator.
"""
from __future__ import annotations

from unittest.mock import patch

from npp.core.llm_client import LLMError
from npp.core.llm_config import (
    LLMConfig,
    LLMRule,
    OUTPUT_INSERT,
    OUTPUT_NEW_DOC,
    OUTPUT_SMART,
    PROTOCOL_ANTHROPIC_MESSAGES,
)
from npp.ui.llm_dialog import LLMSettingsDialog
from npp.ui.llm_run_dialog import LLMRunDialog
from npp.ui.llm_worker import LLMWorker
from npp.ui.main_window import MainWindow


# ---------------------------------------------------------------------------
# LLMSettingsDialog
# ---------------------------------------------------------------------------

def test_dialog_initial_values(qtbot) -> None:
    dlg = LLMSettingsDialog(
        LLMConfig(
            protocol=PROTOCOL_ANTHROPIC_MESSAGES, api_key="k-1", models="m-9",
            temperature=0.4, timeout_seconds=25,
        )
    )
    qtbot.addWidget(dlg)
    assert dlg.protocol_combo.currentData() == PROTOCOL_ANTHROPIC_MESSAGES
    assert dlg.base_url_edit.text() == "https://api.anthropic.com"
    assert dlg.models_edit.text() == "m-9"
    assert dlg.api_key_edit.text() == "k-1"
    assert dlg.temperature_spin.value() == 0.4
    assert dlg.timeout_spin.value() == 25
    assert dlg.retry_count_spin.value() == 2      # default retry policy
    assert dlg.retry_interval_spin.value() == 3.0


def test_dialog_result_config(qtbot) -> None:
    dlg = LLMSettingsDialog()
    qtbot.addWidget(dlg)
    dlg.base_url_edit.setText("https://proxy.example/v1")
    dlg.models_edit.setText("my-model fallback-model")
    dlg.api_key_edit.setText("  sk-abc  ")
    dlg.temperature_spin.setValue(1.2)
    dlg.timeout_spin.setValue(30)
    dlg.retry_count_spin.setValue(4)
    dlg.retry_interval_spin.setValue(1.5)
    cfg = dlg.result_config()
    assert cfg.api_key == "sk-abc"
    assert cfg.base_url == "https://proxy.example/v1"
    assert cfg.model_names() == ["my-model", "fallback-model"]
    assert cfg.temperature == 1.2
    assert cfg.timeout_seconds == 30
    assert cfg.retry_count == 4
    assert cfg.retry_interval == 1.5


def test_dialog_protocol_switch_snaps_defaults(qtbot) -> None:
    dlg = LLMSettingsDialog()
    qtbot.addWidget(dlg)
    assert dlg.base_url_edit.text() == "https://api.openai.com/v1"
    dlg.protocol_combo.setCurrentIndex(
        dlg.protocol_combo.findData(PROTOCOL_ANTHROPIC_MESSAGES)
    )
    assert dlg.base_url_edit.text() == "https://api.anthropic.com"
    assert dlg.models_edit.text() == "claude-3-5-haiku-latest"


def test_dialog_keeps_customised_url_on_switch(qtbot) -> None:
    dlg = LLMSettingsDialog()
    qtbot.addWidget(dlg)
    dlg.base_url_edit.setText("https://my-proxy.example/v1")
    dlg.models_edit.setText("custom-model")
    dlg.protocol_combo.setCurrentIndex(
        dlg.protocol_combo.findData(PROTOCOL_ANTHROPIC_MESSAGES)
    )
    assert dlg.base_url_edit.text() == "https://my-proxy.example/v1"
    assert dlg.models_edit.text() == "custom-model"


def test_dialog_preset_fills_protocol_and_url(qtbot) -> None:
    dlg = LLMSettingsDialog()
    qtbot.addWidget(dlg)
    idx = dlg.preset_combo.findData("https://open.bigmodel.cn/api/anthropic")
    assert idx > 0
    dlg.preset_combo.setCurrentIndex(idx)
    assert dlg.protocol_combo.currentData() == PROTOCOL_ANTHROPIC_MESSAGES
    assert dlg.base_url_edit.text() == "https://open.bigmodel.cn/api/anthropic"


# ---------------------------------------------------------------------------
# LLMRunDialog
# ---------------------------------------------------------------------------

def _run_dialog(qtbot):
    rules = [
        LLMRule(name="Polish", system_prompt="POLISH PROMPT"),
        LLMRule(name="Markdown", system_prompt="MD PROMPT"),
    ]
    dlg = LLMRunDialog(rules[0], rules, source_preview="source text")
    qtbot.addWidget(dlg)
    return dlg, rules


def test_run_dialog_edits_prompt_and_context(qtbot) -> None:
    dlg, _rules = _run_dialog(qtbot)
    dlg.prompt_edit.setPlainText("EDITED PROMPT")
    dlg.context_edit.setPlainText("focus on style")
    outcome = dlg.result_run()
    assert outcome["system_prompt"] == "EDITED PROMPT"
    assert outcome["extra_context"] == "focus on style"
    assert outcome["output"] == OUTPUT_SMART


def test_run_dialog_preset_picker_fills_prompt(qtbot) -> None:
    dlg, _rules = _run_dialog(qtbot)
    idx = dlg.rule_combo.findData("Markdown")
    dlg.rule_combo.setCurrentIndex(idx)
    assert dlg.prompt_edit.toPlainText() == "MD PROMPT"


def test_run_dialog_output_target_and_remember(qtbot) -> None:
    dlg, _rules = _run_dialog(qtbot)
    idx = dlg.target_combo.findData(OUTPUT_NEW_DOC)
    dlg.target_combo.setCurrentIndex(idx)
    dlg.remember_check.setChecked(False)
    outcome = dlg.result_run()
    assert outcome["output"] == OUTPUT_NEW_DOC
    assert outcome["remember"] is False


# ---------------------------------------------------------------------------
# LLMWorker
# ---------------------------------------------------------------------------

def test_worker_emits_succeeded(qtbot) -> None:
    done: list[str] = []
    failed: list[str] = []
    worker = LLMWorker(lambda: "RESULT")
    worker.succeeded.connect(lambda text: done.append(text))
    worker.failed.connect(lambda msg: failed.append(msg))
    worker.run()  # run inline: same-thread signals are delivered directly
    assert done == ["RESULT"]
    assert failed == []


def test_worker_emits_failed(qtbot) -> None:
    def boom() -> str:
        raise LLMError("kaput")

    done: list[str] = []
    failed: list[str] = []
    worker = LLMWorker(boom)
    worker.succeeded.connect(lambda text: done.append(text))
    worker.failed.connect(lambda msg: failed.append(msg))
    worker.run()
    assert failed == ["kaput"]
    assert done == []


# ---------------------------------------------------------------------------
# main window wiring
# ---------------------------------------------------------------------------

def _window_with_doc(qtbot, text: str) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText(text)
    win._llm_store.config = LLMConfig(
        api_key="sk-x", models="m", base_url="https://x.example"
    ).normalized()
    return win


def test_run_rule_replaces_whole_document(qtbot) -> None:
    win = _window_with_doc(qtbot, "hello world")
    msg = win._run_llm_rule("Polish", chat_fn=lambda cfg, msgs, **kw: "POLISHED")
    assert msg == "Applied LLM rule 'Polish'."
    assert win._current_state().editor.text() == "POLISHED"


def test_run_rule_replaces_selection_only(qtbot) -> None:
    win = _window_with_doc(qtbot, "aaa bbb ccc")
    state = win._current_state()
    state.editor.setSelection(0, 0, 0, 3)  # select "aaa"
    seen: dict = {}

    def fake(cfg, msgs, **kw):
        seen["user"] = msgs[-1]["content"]
        return "AAA"

    win._run_llm_rule("Polish", chat_fn=fake)
    assert seen["user"] == "aaa"
    assert state.editor.text() == "AAA bbb ccc"


def test_run_rule_extra_context_appended(qtbot) -> None:
    win = _window_with_doc(qtbot, "body")
    seen: dict = {}

    def fake(cfg, msgs, **kw):
        seen["user"] = msgs[-1]["content"]
        return "OUT"

    win._run_llm_rule(
        "Polish", chat_fn=fake, extra_context="focus on clarity"
    )
    assert seen["user"] == "body\n\nfocus on clarity"


def test_run_rule_prompt_override(qtbot) -> None:
    win = _window_with_doc(qtbot, "body")
    seen: dict = {}

    def fake(cfg, msgs, **kw):
        seen["system"] = msgs[0]["content"] if msgs[0]["role"] == "system" else None
        return "OUT"

    win._run_llm_rule(
        "Polish", chat_fn=fake, system_prompt="OVERRIDDEN"
    )
    assert seen["system"] == "OVERRIDDEN"


def test_run_rule_markdown_restyles_document(qtbot) -> None:
    win = _window_with_doc(qtbot, "raw notes")
    msg = win._run_llm_rule(
        "Convert to Markdown technical doc",
        chat_fn=lambda cfg, msgs, **kw: "# Doc\n\n- item",
    )
    state = win._current_state()
    assert msg == "Applied LLM rule 'Convert to Markdown technical doc'."
    assert state.editor.text() == "# Doc\n\n- item"
    assert state.language_id == "markdown"  # output is a markdown document


def test_run_rule_new_doc_output_opens_tab(qtbot) -> None:
    win = _window_with_doc(qtbot, "original stays")
    tabs_before = win._tabs.count()
    state = win._current_state()
    msg = win._run_llm_rule(
        "Polish", chat_fn=lambda cfg, msgs, **kw: "NEW TAB CONTENT",
        output=OUTPUT_NEW_DOC,
    )
    assert win._tabs.count() == tabs_before + 1
    assert win._current_state().editor.text() == "NEW TAB CONTENT"
    # the source tab is untouched (it is states[1]: the helper's untitled
    # tab 0 stays blank).
    assert "original stays" in [s.editor.text() for s in win._states]


def test_run_rule_smart_no_selection_opens_new_tab(qtbot) -> None:
    win = _window_with_doc(qtbot, "whole document")
    tabs_before = win._tabs.count()
    win._run_llm_rule("Polish", chat_fn=lambda cfg, msgs, **kw: "SMARTED")
    assert win._tabs.count() == tabs_before + 1      # smart: new tab
    # the source tab is untouched; the new tab (now active) has the result.
    assert "whole document" in [s.editor.text() for s in win._states]
    assert win._current_state().editor.text() == "SMARTED"


def test_run_rule_unknown_rule_and_empty_document(qtbot) -> None:
    win = _window_with_doc(qtbot, "text")
    assert "Unknown LLM rule" in win._run_llm_rule("nope", chat_fn=lambda cfg, msgs, **kw: "x")
    empty = _window_with_doc(qtbot, "")
    assert "Nothing to process" in empty._run_llm_rule("Polish", chat_fn=lambda cfg, msgs, **kw: "x")


def test_menu_action_without_api_key_reports_status(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()
    win._llm_store.config = LLMConfig().normalized()  # no api key
    seen: list[str] = []
    win._statusbar_message = seen.append  # type: ignore[method-assign]
    win._on_run_llm_rule("Polish")  # headless -> synchronous branch
    assert any("No API key" in m for m in seen)


def test_menu_action_runs_rule_headless(qtbot) -> None:
    win = _window_with_doc(qtbot, "draft")
    seen: list[str] = []
    win._statusbar_message = seen.append  # type: ignore[method-assign]
    # inject a fake chat fn via monkeypatching the failover entry used by main_window
    import npp.ui.main_window as mw

    mw.run_with_failover = lambda cfg, msgs, **kw: "OUT"  # type: ignore[assignment]
    try:
        win._on_run_llm_rule("Polish")
    finally:
        from npp.core import llm_failover

        mw.run_with_failover = llm_failover.run_with_failover  # type: ignore[assignment]
    assert win._current_state().editor.text() == "OUT"
    assert any("Applied LLM rule" in m for m in seen)


def test_menu_action_surfaces_client_error(qtbot) -> None:
    win = _window_with_doc(qtbot, "draft")
    seen: list[str] = []
    win._statusbar_message = seen.append  # type: ignore[method-assign]
    import npp.ui.main_window as mw

    def raise_client_error(cfg, msgs, **kw):
        raise LLMError("boom")

    mw.run_with_failover = raise_client_error  # type: ignore[assignment]
    try:
        win._on_run_llm_rule("Polish")
    finally:
        from npp.core import llm_failover

        mw.run_with_failover = llm_failover.run_with_failover  # type: ignore[assignment]
    assert any("boom" in m for m in seen)


def test_llm_settings_file_is_separate_from_app_settings(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._llm_settings_file().name == "llm-settings.json"
    assert win._settings_file().name == "editor-settings.json"
