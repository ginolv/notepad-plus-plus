"""LLM chat client (core, network boundary).

T9: turns a :class:`~npp.core.llm_config.LLMConfig` into an OpenAI / Anthropic
compatible chat request, sends it, and parses the reply.

KB261227 phase 4: this module is now the *legacy / fallback* network path,
used when the official SDKs are not installed.  The primary path lives in
:mod:`npp.core.llm_backends`.  Provider constants remain as a compatibility
shim over the new protocol ids.

The network call is isolated behind an injectable ``session`` so the request
*building* and *response parsing* are pure and fully unit-testable without any
network access; the thin :func:`chat` wrapper only performs the HTTP POST and
raises :class:`LLMError` on any failure.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from .llm_config import (
    LLMConfig,
    LEGACY_PROVIDER_ANTHROPIC as PROVIDER_ANTHROPIC,
    LEGACY_PROVIDER_OPENAI as PROVIDER_OPENAI,
    normalize_api_key,
    normalize_protocol,
)

try:  # lazy: the app still runs (with a clear error) if requests is missing.
    import requests
except ImportError:  # pragma: no cover - optional dependency guard
    requests = None  # type: ignore[assignment]


class LLMError(Exception):
    """Raised when the chat request cannot be completed."""


#: messages are ``{"role": "system"|"user"|"assistant", "content": str}``.
Message = dict


@dataclass
class LLMRequest:
    """A fully-specified HTTP request (built without touching the network)."""

    url: str
    headers: dict[str, str]
    json: dict


def build_request(config: LLMConfig, messages: list[Message]) -> LLMRequest:
    """Build the protocol-appropriate HTTP request (pure, no I/O).

    Accepts both new-style configs (``protocol`` + ``models``) and legacy
    provider configs (``provider`` + ``model``): the protocol decides the
    wire shape, and the first model name (or the legacy ``model``) is sent.
    """
    config = config.normalized() if hasattr(config, "normalized") else config
    protocol = normalize_protocol(
        getattr(config, "protocol", None) or getattr(config, "provider", None)
    )
    model = getattr(config, "models", "") or getattr(config, "model", "")
    first_model = model.split()[0] if model.split() else getattr(config, "model", "")
    scoped = _scoped_config(config, protocol, first_model)
    if protocol == "anthropic-messages":
        return _build_anthropic(scoped, messages)
    return _build_openai(scoped, messages)


def _scoped_config(config: object, protocol: str, model: str) -> LLMConfig:
    """A legacy-shaped LLMConfig for the pure builders below."""
    provider = (
        PROVIDER_ANTHROPIC if protocol == "anthropic-messages" else PROVIDER_OPENAI
    )
    scoped = LLMConfig(
        protocol="anthropic-messages" if protocol == "anthropic-messages" else "openai-chat",
        base_url=getattr(config, "base_url", ""),
        models=model,
        api_key=getattr(config, "api_key", ""),
        temperature=getattr(config, "temperature", 0.7),
        timeout_seconds=getattr(config, "timeout_seconds", 60),
    ).normalized()
    # the builders below read the legacy field names.
    scoped.provider = provider          # type: ignore[attr-defined]
    scoped.model = model                # type: ignore[attr-defined]
    return scoped


def _build_openai(config: LLMConfig, messages: list[Message]) -> LLMRequest:
    key = normalize_api_key(config.api_key)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": config.model,
        "messages": [{"role": m.get("role", "user"), "content": m.get("content", "")} for m in messages],
        "temperature": config.temperature,
    }
    return LLMRequest(url=f"{config.base_url}/chat/completions", headers=headers, json=payload)


def _build_anthropic(config: LLMConfig, messages: list[Message]) -> LLMRequest:
    key = normalize_api_key(config.api_key)
    # Anthropic splits the system prompt out of the message list.
    system_parts = [m.get("content", "") for m in messages if m.get("role") == "system"]
    chat_messages = [
        {"role": m.get("role", "user"), "content": m.get("content", "")}
        for m in messages
        if m.get("role") != "system"
    ]
    headers = {"Content-Type": "application/json", "anthropic-version": "2023-06-01"}
    if key:
        headers["x-api-key"] = key
    payload: dict = {
        "model": config.model,
        "max_tokens": 4096,
        "temperature": config.temperature,
        "messages": chat_messages,
    }
    if system_parts:
        payload["system"] = "\n".join(system_parts)
    return LLMRequest(url=f"{config.base_url}/v1/messages", headers=headers, json=payload)


def parse_response(payload: object, provider: object) -> str:
    """Extract the assistant text from a provider/protocol response (pure).

    Accepts legacy provider ids ("openai"/"anthropic") and new protocol ids
    ("openai-chat"/"openai-responses"/"anthropic-messages").

    Raises :class:`LLMError` when the payload is malformed or reports an error.
    """
    provider_text = str(provider or "").strip().lower()
    if provider_text in ("anthropic", "anthropic-messages") or "anthropic" in provider_text:
        return _parse_anthropic(payload)
    return _parse_openai(payload)


def _parse_openai(payload: object) -> str:
    if not isinstance(payload, dict):
        raise LLMError("Malformed OpenAI response (expected a JSON object).")
    if "error" in payload:
        error = payload["error"]
        message = error.get("message") if isinstance(error, dict) else error
        raise LLMError(f"OpenAI error: {message}")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMError("OpenAI response contained no choices.")
    message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
    text = message.get("content", "")
    if not isinstance(text, str):
        text = str(text)
    if not text.strip():
        raise LLMError("OpenAI returned an empty completion.")
    return text


def _parse_anthropic(payload: object) -> str:
    if not isinstance(payload, dict):
        raise LLMError("Malformed Anthropic response (expected a JSON object).")
    if "error" in payload:
        error = payload["error"]
        message = error.get("message") if isinstance(error, dict) else error
        raise LLMError(f"Anthropic error: {message}")
    blocks = payload.get("content")
    if not isinstance(blocks, list):
        raise LLMError("Anthropic response contained no content blocks.")
    parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    text = "\n".join(parts)
    if not text.strip():
        raise LLMError("Anthropic returned an empty completion.")
    return text


def chat(
    config: LLMConfig,
    messages: list[Message],
    *,
    session: object | None = None,
    timeout: int | None = None,
) -> str:
    """Send a chat request and return the assistant text.

    ``session`` may be a ``requests.Session``-like object (injectable for tests);
    ``timeout`` overrides :attr:`LLMConfig.timeout_seconds`.
    """
    if requests is None:  # pragma: no cover - optional dependency guard
        raise LLMError(
            "The 'requests' package is required for LLM integration. "
            "Install it with: pip install requests"
        )
    config = config.normalized()
    if not config.configured:
        raise LLMError("No API key configured. Open Tools > AI > LLM Settings...")

    request = build_request(config, messages)
    sess = session if session is not None else requests.Session()
    effective_timeout = timeout if timeout is not None else config.timeout_seconds
    try:
        response = sess.post(request.url, headers=request.headers, json=request.json, timeout=effective_timeout)
    except requests.RequestException as exc:  # pragma: no cover - network path
        raise LLMError(f"LLM request failed: {exc}") from exc

    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError) as exc:  # pragma: no cover - bad body
        raise LLMError(f"LLM returned a non-JSON response (HTTP {response.status_code}).") from exc

    if response.status_code >= 400:
        message = payload.get("error", {}).get("message", "") if isinstance(payload, dict) else ""
        raise LLMError(f"LLM HTTP {response.status_code}: {message or response.reason}")

    provider = (
        "anthropic"
        if normalize_protocol(
            getattr(config, "protocol", None) or getattr(config, "provider", None)
        ) == "anthropic-messages"
        else "openai"
    )
    return parse_response(payload, provider)
