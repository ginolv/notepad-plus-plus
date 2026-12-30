"""Unit tests for the failover orchestrator + protocol backends.

All tests are offline: backends are fakes, sleep is recorded, never run.
"""
from __future__ import annotations

import pytest

from npp.core.llm_backends import (
    LLMErrorKind,
    RequestsFallbackBackend,
    backend_chain_for_protocol,
    classify_exception,
)
from npp.core.llm_client import LLMError
from npp.core.llm_config import (
    LLMConfig,
    PROTOCOL_ANTHROPIC_MESSAGES,
    PROTOCOL_OPENAI_CHAT,
    PROTOCOL_OPENAI_RESPONSES,
)
from npp.core.llm_failover import LLMFailoverExhausted, run_with_failover


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------

class FakeBackend:
    """Programmable backend: raises/fails per model in a script."""

    def __init__(self, script: dict[str, object], available: bool = True) -> None:
        self.script = script          # model -> str | Exception
        self._available = available
        self.calls: list[str] = []

    def available(self) -> bool:
        return self._available

    def complete(self, config, model, messages) -> str:
        self.calls.append(model)
        outcome = self.script[model]
        if isinstance(outcome, Exception):
            raise outcome
        return str(outcome)


class TransientError(Exception):
    pass


def _config(models: str, retry_count: int = 2, retry_interval: float = 0.0) -> LLMConfig:
    return LLMConfig(
        protocol=PROTOCOL_OPENAI_CHAT, models=models, api_key="k",
        retry_count=retry_count, retry_interval=retry_interval,
    ).normalized()


def _sleep_log(sleeps: list[float]):
    def sleep_fn(seconds: float) -> None:
        sleeps.append(seconds)
    return sleep_fn


# ---------------------------------------------------------------------------
# success paths
# ---------------------------------------------------------------------------

def test_first_model_success_no_retry() -> None:
    backend = FakeBackend({"m1": "OK"})
    out = run_with_failover(_config("m1"), [{"role": "user", "content": "x"}],
                            backends=[backend], sleep_fn=lambda s: None)
    assert out == "OK"
    assert backend.calls == ["m1"]


def test_failover_to_second_model() -> None:
    backend = FakeBackend({
        "m1": LLMError("LLM HTTP 404: no such model"),
        "m2": "FROM-M2",
    })
    out = run_with_failover(_config("m1 m2"), [{"role": "user", "content": "x"}],
                            backends=[backend], sleep_fn=lambda s: None)
    assert out == "FROM-M2"
    assert backend.calls == ["m1", "m2"]


def test_transient_retried_then_succeeds() -> None:
    sleeps: list[float] = []

    class FlakyOnce(FakeBackend):
        def complete(self, config, model, messages):
            self.calls.append(model)
            if len(self.calls) == 1:
                raise TransientError("connection reset")
            return "RECOVERED"

    backend = FlakyOnce({"m1": "x"})
    out = run_with_failover(
        _config("m1", retry_count=2, retry_interval=1.5),
        [{"role": "user", "content": "x"}],
        backends=[backend], sleep_fn=_sleep_log(sleeps),
    )
    assert out == "RECOVERED"
    assert backend.calls == ["m1", "m1"]
    assert sleeps == [1.5]


def test_transient_exhausted_moves_to_next_model() -> None:
    backend = FakeBackend({
        "m1": TransientError("down"),
        "m2": "M2-OK",
    })
    out = run_with_failover(
        _config("m1 m2", retry_count=2),
        [{"role": "user", "content": "x"}],
        backends=[backend], sleep_fn=lambda s: None,
    )
    assert out == "M2-OK"
    assert backend.calls == ["m1"] * 3 + ["m2"]   # 1 + 2 retries


def test_retry_zero_means_single_attempt() -> None:
    backend = FakeBackend({"m1": TransientError("down")})
    with pytest.raises(LLMFailoverExhausted) as excinfo:
        run_with_failover(_config("m1", retry_count=0),
                          [{"role": "user", "content": "x"}],
                          backends=[backend], sleep_fn=lambda s: None)
    assert backend.calls == ["m1"]
    assert "m1" in str(excinfo.value)


# ---------------------------------------------------------------------------
# failure aggregation
# ---------------------------------------------------------------------------

def test_all_failures_aggregated_per_model() -> None:
    backend = FakeBackend({
        "m1": LLMError("LLM HTTP 429: rate limit"),
        "m2": TransientError("timeout"),
    })
    with pytest.raises(LLMFailoverExhausted) as excinfo:
        run_with_failover(_config("m1 m2", retry_count=0),
                          [{"role": "user", "content": "x"}],
                          backends=[backend], sleep_fn=lambda s: None)
    text = str(excinfo.value)
    assert "All models failed" in text
    assert "m1" in text and "m2" in text


def test_permanent_failure_aborts_chain_immediately() -> None:
    backend = FakeBackend({
        "m1": LLMError("LLM HTTP 400: context too long"),
        "m2": "SHOULD-NOT-RUN",
    })
    with pytest.raises(LLMError, match="context too long"):
        run_with_failover(_config("m1 m2", retry_count=3),
                          [{"role": "user", "content": "x"}],
                          backends=[backend], sleep_fn=lambda s: None)
    assert backend.calls == ["m1"]           # m2 never attempted


def test_no_api_key_raises_before_any_call() -> None:
    backend = FakeBackend({"m1": "x"})
    cfg = LLMConfig(models="m1", api_key="").normalized()
    with pytest.raises(LLMError, match="No API key"):
        run_with_failover(cfg, [{"role": "user", "content": "x"}],
                          backends=[backend], sleep_fn=lambda s: None)
    assert backend.calls == []


def test_unavailable_backend_recorded_and_skipped() -> None:
    dead = FakeBackend({"m1": "x"}, available=False)
    live = FakeBackend({"m1": "LIVE"})
    out = run_with_failover(_config("m1"), [{"role": "user", "content": "x"}],
                            backends=[dead, live], sleep_fn=lambda s: None)
    assert out == "LIVE"


# ---------------------------------------------------------------------------
# exception classification
# ---------------------------------------------------------------------------

def test_classify_legacy_llm_errors() -> None:
    assert classify_exception(LLMError("LLM HTTP 429: r")) == LLMErrorKind.MODEL_LEVEL
    assert classify_exception(LLMError("LLM HTTP 404: no model")) == LLMErrorKind.MODEL_LEVEL
    assert classify_exception(LLMError("LLM HTTP 500: oops")) == LLMErrorKind.MODEL_LEVEL
    assert classify_exception(LLMError("LLM HTTP 400: too long")) == LLMErrorKind.PERMANENT
    assert classify_exception(LLMError("LLM HTTP 422: bad")) == LLMErrorKind.PERMANENT
    assert classify_exception(LLMError("LLM request failed: conn")) == LLMErrorKind.TRANSIENT


def test_classify_generic_exceptions() -> None:
    assert classify_exception(TimeoutError()) == LLMErrorKind.TRANSIENT
    assert classify_exception(ConnectionError()) == LLMErrorKind.TRANSIENT
    assert classify_exception(RuntimeError("mystery")) == LLMErrorKind.TRANSIENT


def test_classify_zhipu_unknown_model_400_is_model_level() -> None:
    """Regression (live test 2026-12-27): Zhipu reports an unknown model as
    HTTP 400 "模型不存在" -- must failover, not abort the chain."""
    from npp.core.llm_backends import _looks_like_unknown_model
    assert _looks_like_unknown_model("Error code: 400 - 模型不存在，请检查模型代码。")
    assert _looks_like_unknown_model("model not found: glm-x")
    assert not _looks_like_unknown_model("context length exceeded")


def test_classify_sdk_exceptions() -> None:
    openai = pytest.importorskip("openai")
    anthropic = pytest.importorskip("anthropic")
    httpx = pytest.importorskip("httpx")

    def _status_error(module, status: int):
        # The SDK constructors need a real httpx request/response pair.
        request = httpx.Request("POST", "https://example/v1")
        response = httpx.Response(status, request=request)
        exc = module.APIStatusError(message="x", response=response, body=None)
        assert exc.status_code == status
        return exc

    assert classify_exception(_status_error(openai, 429)) == LLMErrorKind.MODEL_LEVEL
    assert classify_exception(_status_error(openai, 400)) == LLMErrorKind.PERMANENT
    request = httpx.Request("POST", "https://example/v1")
    assert classify_exception(
        openai.APITimeoutError(request)          # needs an httpx request arg
    ) == LLMErrorKind.TRANSIENT
    assert classify_exception(
        openai.APIConnectionError(request=request)
    ) == LLMErrorKind.TRANSIENT
    assert classify_exception(_status_error(anthropic, 429)) == LLMErrorKind.MODEL_LEVEL


# ---------------------------------------------------------------------------
# backend chain
# ---------------------------------------------------------------------------

def test_backend_chain_for_chat_has_fallback() -> None:
    chain = backend_chain_for_protocol(PROTOCOL_OPENAI_CHAT)
    assert len(chain) == 2


def test_backend_chain_for_responses_is_sdk_only() -> None:
    chain = backend_chain_for_protocol(PROTOCOL_OPENAI_RESPONSES)
    assert len(chain) == 1            # requests fallback cannot do Responses


def test_fallback_backend_rejects_responses() -> None:
    fb = RequestsFallbackBackend()
    cfg = LLMConfig(protocol=PROTOCOL_OPENAI_RESPONSES, models="m", api_key="k").normalized()
    with pytest.raises(LLMError, match="openai"):
        fb.complete(cfg, "m", [{"role": "user", "content": "x"}])


def test_fallback_serves_anthropic_messages() -> None:
    fb = RequestsFallbackBackend()
    assert fb.available() is True
    cfg = LLMConfig(
        protocol=PROTOCOL_ANTHROPIC_MESSAGES, models="m", api_key="k"
    ).normalized()
    # build_request is pure; only the URL shape is asserted here.
    from npp.core.llm_client import build_request
    req = build_request(cfg, [{"role": "user", "content": "x"}])
    assert req.url.endswith("/v1/messages")
