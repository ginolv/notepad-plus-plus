"""Unit tests for the LLM chat client (legacy requests path).

KB261227 phase 4: the module now speaks protocols; configs are built with
``protocol`` + ``models``.  The client still accepts legacy-shaped configs
through its compat shim.
"""
from __future__ import annotations

import pytest

from npp.core.llm_client import (
    LLMError,
    LLMRequest,
    build_request,
    chat,
    parse_response,
)
from npp.core.llm_config import (
    LLMConfig,
    PROTOCOL_ANTHROPIC_MESSAGES,
    PROTOCOL_OPENAI_CHAT,
)


def _config(protocol=PROTOCOL_OPENAI_CHAT, api_key="sk-test", **kw) -> LLMConfig:
    return LLMConfig(protocol=protocol, api_key=api_key, **kw).normalized()


# ---------------------------------------------------------------------------
# request building (pure)
# ---------------------------------------------------------------------------

def test_build_openai_request() -> None:
    req = build_request(
        _config(),
        [{"role": "system", "content": "S"}, {"role": "user", "content": "hi"}],
    )
    assert isinstance(req, LLMRequest)
    assert req.url == "https://api.openai.com/v1/chat/completions"
    assert req.headers["Authorization"] == "Bearer sk-test"
    assert req.headers["Content-Type"] == "application/json"
    assert req.json["model"] == "gpt-4o-mini"
    assert req.json["messages"] == [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "hi"},
    ]
    assert "temperature" in req.json


def test_build_openai_request_custom_endpoint() -> None:
    req = build_request(
        _config(base_url="https://open.bigmodel.cn/api/coding/paas/v4", models="glm-4.6"),
        [{"role": "user", "content": "hi"}],
    )
    assert req.url == "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
    assert req.json["model"] == "glm-4.6"      # first model of the list


def test_build_anthropic_request() -> None:
    req = build_request(
        _config(protocol=PROTOCOL_ANTHROPIC_MESSAGES, api_key="key-a"),
        [{"role": "system", "content": "S"}, {"role": "user", "content": "hi"}],
    )
    assert req.url == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == "key-a"
    assert req.headers["anthropic-version"] == "2023-06-01"
    assert req.json["system"] == "S"          # system pulled out of the list
    assert req.json["messages"] == [{"role": "user", "content": "hi"}]
    assert req.json["max_tokens"] == 4096


def test_build_anthropic_custom_endpoint_keeps_path() -> None:
    # Zhipu's Anthropic gateway: the vendor gateway accepts the /v1/messages
    # suffix appended by the client.
    req = build_request(
        _config(
            protocol=PROTOCOL_ANTHROPIC_MESSAGES,
            base_url="https://open.bigmodel.cn/api/anthropic",
            models="glm-4.6",
        ),
        [{"role": "user", "content": "hi"}],
    )
    assert req.url == "https://open.bigmodel.cn/api/anthropic/v1/messages"


def test_build_request_omits_auth_without_key() -> None:
    req = build_request(LLMConfig().normalized(), [{"role": "user", "content": "hi"}])
    assert "Authorization" not in req.headers
    assert "x-api-key" not in req.headers


# ---------------------------------------------------------------------------
# response parsing (pure)
# ---------------------------------------------------------------------------

def test_parse_openai_ok() -> None:
    assert parse_response({"choices": [{"message": {"content": "HI"}}]}, "openai") == "HI"


def test_parse_openai_error() -> None:
    with pytest.raises(LLMError, match="OpenAI error: boom"):
        parse_response({"error": {"message": "boom"}}, "openai")


def test_parse_openai_no_choices() -> None:
    with pytest.raises(LLMError):
        parse_response({"choices": []}, "openai")


def test_parse_openai_empty_content() -> None:
    with pytest.raises(LLMError):
        parse_response({"choices": [{"message": {"content": "  "}}]}, "openai")


def test_parse_anthropic_ok() -> None:
    payload = {"content": [{"type": "text", "text": "A"}, {"type": "text", "text": "B"}]}
    assert parse_response(payload, "anthropic") == "A\nB"


def test_parse_anthropic_error() -> None:
    with pytest.raises(LLMError, match="Anthropic error: bad key"):
        parse_response({"error": {"message": "bad key"}}, "anthropic")


def test_parse_anthropic_empty() -> None:
    with pytest.raises(LLMError):
        parse_response({"content": []}, "anthropic")


# ---------------------------------------------------------------------------
# chat() with an injected session (no network)
# ---------------------------------------------------------------------------

class _Resp:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.reason = "OK"

    def json(self):
        return self._payload


class _Session:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.resp


def test_chat_success_with_fake_session() -> None:
    sess = _Session(_Resp({"choices": [{"message": {"content": "FAKE"}}]}))
    out = chat(_config(), [{"role": "user", "content": "hi"}], session=sess)
    assert out == "FAKE"
    url, kw = sess.calls[0]
    assert url.endswith("/chat/completions")
    assert kw["timeout"] == 60


def test_chat_http_error_raises() -> None:
    sess = _Session(_Resp({"error": {"message": "rate limited"}}, status_code=429))
    with pytest.raises(LLMError, match="HTTP 429"):
        chat(_config(), [{"role": "user", "content": "hi"}], session=sess)


def test_chat_no_api_key_raises() -> None:
    with pytest.raises(LLMError, match="No API key"):
        chat(LLMConfig().normalized(), [{"role": "user", "content": "hi"}], session=_Session(_Resp({})))


def test_chat_respects_timeout_override() -> None:
    sess = _Session(_Resp({"choices": [{"message": {"content": "X"}}]}))
    chat(_config(), [{"role": "user", "content": "hi"}], session=sess, timeout=7)
    assert sess.calls[0][1]["timeout"] == 7
