"""Unit tests for the LLM configuration model (config + rules + store).

KB261227 phase 4: protocol-based, multi-model with retry policy; legacy
``provider``/``model`` configs migrate silently on load.
"""
from __future__ import annotations

import os
import stat

from npp.core.llm_config import (
    BUILTIN_LLM_RULES,
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    DEFAULT_RETRY_COUNT,
    DEFAULT_RETRY_INTERVAL,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT_SECONDS,
    LLMConfig,
    LLMRule,
    LLMStore,
    OUTPUT_INSERT,
    OUTPUT_MARKDOWN,
    OUTPUT_SMART,
    PROTOCOL_ANTHROPIC_MESSAGES,
    PROTOCOL_OPENAI_CHAT,
    PROTOCOL_OPENAI_RESPONSES,
    builtin_rule_names,
    model_list,
    normalize_api_key,
    normalize_base_url,
    normalize_models,
    normalize_protocol,
    normalize_retry_count,
    normalize_retry_interval,
    normalize_temperature,
    normalize_timeout,
)


# ---------------------------------------------------------------------------
# normalization
# ---------------------------------------------------------------------------

def test_normalize_protocol_defaults_to_openai_chat() -> None:
    assert normalize_protocol("anthropic-messages") == PROTOCOL_ANTHROPIC_MESSAGES
    assert normalize_protocol("ANTHROPIC-MESSAGES") == PROTOCOL_ANTHROPIC_MESSAGES
    assert normalize_protocol("openai-chat") == PROTOCOL_OPENAI_CHAT
    assert normalize_protocol("openai-responses") == PROTOCOL_OPENAI_RESPONSES
    assert normalize_protocol("unknown") == PROTOCOL_OPENAI_CHAT
    assert normalize_protocol(None) == PROTOCOL_OPENAI_CHAT


def test_normalize_base_url_keeps_custom_and_snaps_blank() -> None:
    # a customised URL is kept verbatim (trimmed, trailing slash stripped).
    assert normalize_base_url(PROTOCOL_OPENAI_CHAT, "https://open.bigmodel.cn/api/coding/paas/v4/") == \
        "https://open.bigmodel.cn/api/coding/paas/v4"
    # blank snaps to the protocol's own default.
    assert normalize_base_url(PROTOCOL_ANTHROPIC_MESSAGES, "") == DEFAULT_BASE_URLS[PROTOCOL_ANTHROPIC_MESSAGES]
    assert normalize_base_url(PROTOCOL_OPENAI_CHAT, "   ") == DEFAULT_BASE_URLS[PROTOCOL_OPENAI_CHAT]


def test_normalize_models_whitespace_split_and_default() -> None:
    assert normalize_models(PROTOCOL_OPENAI_CHAT, "glm-4.6  glm-4-plus") == "glm-4.6 glm-4-plus"
    assert normalize_models(PROTOCOL_ANTHROPIC_MESSAGES, "") == DEFAULT_MODELS[PROTOCOL_ANTHROPIC_MESSAGES]
    assert normalize_models(PROTOCOL_OPENAI_CHAT, ["a", " b ", ""]) == "a b"
    assert model_list("x y z") == ["x", "y", "z"]
    assert model_list("") == []


def test_normalize_api_key_trims() -> None:
    assert normalize_api_key("  sk-abc  ") == "sk-abc"
    assert normalize_api_key(None) == ""
    assert normalize_api_key(123) == ""


def test_normalize_temperature_and_timeout() -> None:
    assert normalize_temperature(1.5) == 1.5
    assert normalize_temperature(99) == 2.0
    assert normalize_temperature(-3) == 0.0
    assert normalize_temperature("junk") == DEFAULT_TEMPERATURE
    assert normalize_timeout(30) == 30
    assert normalize_timeout(9999) == 600
    assert normalize_timeout(0) == 1
    assert normalize_timeout("junk") == DEFAULT_TIMEOUT_SECONDS


def test_normalize_retry_fields() -> None:
    assert normalize_retry_count(0) == 0
    assert normalize_retry_count(5) == 5
    assert normalize_retry_count(99) == 10
    assert normalize_retry_count(-1) == 0
    assert normalize_retry_count("junk") == DEFAULT_RETRY_COUNT
    assert normalize_retry_interval(1.5) == 1.5
    assert normalize_retry_interval(999) == 60.0
    assert normalize_retry_interval("junk") == DEFAULT_RETRY_INTERVAL


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

def test_config_normalized_and_configured() -> None:
    c = LLMConfig(api_key="sk-x").normalized()
    assert c.protocol == PROTOCOL_OPENAI_CHAT
    assert c.configured is True
    assert LLMConfig().normalized().configured is False


def test_config_anthropic_defaults_snap() -> None:
    c = LLMConfig(protocol=PROTOCOL_ANTHROPIC_MESSAGES, api_key="key").normalized()
    assert c.base_url == DEFAULT_BASE_URLS[PROTOCOL_ANTHROPIC_MESSAGES]
    assert c.models == DEFAULT_MODELS[PROTOCOL_ANTHROPIC_MESSAGES]


def test_config_models_order_preserved() -> None:
    c = LLMConfig(models="m3 m1 m2", api_key="k").normalized()
    assert c.model_names() == ["m3", "m1", "m2"]


def test_config_roundtrip() -> None:
    c = LLMConfig(
        protocol=PROTOCOL_ANTHROPIC_MESSAGES, base_url="https://x.example",
        models="m1 m2", api_key="k", temperature=0.3, timeout_seconds=15,
        retry_count=4, retry_interval=1.5,
    )
    back = LLMConfig.from_dict(c.to_dict())
    assert back == c.normalized()


def test_config_from_dict_migrates_legacy_provider() -> None:
    back = LLMConfig.from_dict({"provider": "anthropic", "model": "claude-x", "bogus": 1})
    assert back.protocol == PROTOCOL_ANTHROPIC_MESSAGES
    assert back.models == "claude-x"


def test_config_from_dict_migrates_legacy_openai() -> None:
    back = LLMConfig.from_dict({"provider": "openai", "model": "gpt-x"})
    assert back.protocol == PROTOCOL_OPENAI_CHAT
    assert back.models == "gpt-x"


def test_config_from_dict_keeps_new_fields() -> None:
    back = LLMConfig.from_dict({"protocol": "openai-responses", "models": "a b"})
    assert back.protocol == PROTOCOL_OPENAI_RESPONSES
    assert back.model_names() == ["a", "b"]


# ---------------------------------------------------------------------------
# rules
# ---------------------------------------------------------------------------

def test_builtin_rules_present() -> None:
    names = builtin_rule_names()
    assert "Polish" in names
    assert "Convert to Markdown technical doc" in names
    polish = next(r for r in BUILTIN_LLM_RULES if r.name == "Polish")
    assert polish.output == OUTPUT_SMART
    assert polish.system_prompt
    markdown = next(r for r in BUILTIN_LLM_RULES if r.name == "Convert to Markdown technical doc")
    assert markdown.output == OUTPUT_MARKDOWN


def test_rule_normalized_defaults() -> None:
    r = LLMRule("  X  ", output="bad").normalized()
    assert r.name == "X"
    assert r.output == OUTPUT_SMART   # unknown output -> smart
    assert LLMRule("Y", output=OUTPUT_INSERT).normalized().output == OUTPUT_INSERT


def test_rule_roundtrip() -> None:
    r = LLMRule("My rule", description="d", system_prompt="p", output=OUTPUT_INSERT)
    assert LLMRule.from_dict(r.to_dict()) == r.normalized()


# ---------------------------------------------------------------------------
# store
# ---------------------------------------------------------------------------

def test_store_rules_order_and_lookup() -> None:
    store = LLMStore()
    store.add_rule(LLMRule("User rule", system_prompt="P"))
    names = store.all_rules_names()
    assert names == ["Polish", "Convert to Markdown technical doc", "User rule"]
    assert store.rule("Polish") is not None
    assert store.rule("User rule") is not None
    assert store.rule("nope") is None


def test_store_add_rule_replaces_by_name() -> None:
    store = LLMStore()
    store.add_rule(LLMRule("R", system_prompt="v1"))
    store.add_rule(LLMRule("R", system_prompt="v2"))
    assert len(store.rules) == 1
    assert store.rule("R").system_prompt == "v2"


def test_store_remove_rule_protects_builtins() -> None:
    store = LLMStore()
    store.add_rule(LLMRule("R"))
    assert store.remove_rule("Polish") is False  # built-in cannot be removed
    assert store.remove_rule("R") is True
    assert store.remove_rule("R") is False


def test_store_output_target_roundtrip() -> None:
    store = LLMStore(output_target="new_doc")
    assert store.output_target == "new_doc"
    back = LLMStore.from_dict(store.to_dict())
    assert back.output_target == "new_doc"
    assert LLMStore.from_dict({"output_target": "bogus"}).output_target == OUTPUT_SMART


def test_store_save_load_roundtrip_and_permissions(tmp_path) -> None:
    path = tmp_path / "llm-settings.json"
    store = LLMStore(
        config=LLMConfig(
            protocol=PROTOCOL_ANTHROPIC_MESSAGES, api_key="sk-secret", models="m1 m2",
        ),
        rules=[LLMRule(name="My rule", system_prompt="P")],
    )
    store.save(path)
    mode = stat.S_IMODE(os.stat(path).st_mode)
    # POSIX enforces 0o600; on Windows chmod only toggles the read-only bit,
    # so assert "owner write-only or better" portably.
    if os.name == "posix":
        assert mode == 0o600
    else:
        assert mode & 0o200            # owner may write (file was written)
    loaded = LLMStore.load(path)
    assert loaded.config.api_key == "sk-secret"
    assert loaded.config.protocol == PROTOCOL_ANTHROPIC_MESSAGES
    assert loaded.config.model_names() == ["m1", "m2"]
    assert loaded.rule("My rule") is not None
    assert loaded.all_rules_names() == ["Polish", "Convert to Markdown technical doc", "My rule"]


def test_store_load_missing_file_returns_default(tmp_path) -> None:
    assert LLMStore.load(tmp_path / "nope.json").config.configured is False


def test_store_load_corrupt_file_returns_default(tmp_path) -> None:
    path = tmp_path / "llm-settings.json"
    path.write_text("{not json")
    store = LLMStore.load(path)
    assert store.config.protocol == PROTOCOL_OPENAI_CHAT
