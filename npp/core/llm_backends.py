"""Protocol backends for the LLM integration (core, network boundary).

KB261227 phase 4: one backend per wire protocol, each backed by the
matching official SDK:

* :class:`OpenAIChatBackend`  -- openai SDK, ``chat.completions.create``
* :class:`OpenAIResponsesBackend` -- openai SDK, ``responses.create``
* :class:`AnthropicBackend`   -- anthropic SDK, ``messages.create``

Both SDKs accept a custom ``base_url``, which is what makes compatible
vendor endpoints (Zhipu, etc.) work without any vendor-specific SDK.

Failure classification (:class:`LLMErrorKind`) drives the failover
orchestrator:

* ``TRANSIENT``    -- network errors / timeouts: retry the SAME model.
* ``MODEL_LEVEL``  -- auth, unknown model, rate limit, server errors:
                       give up on this model, try the next one.
* ``PERMANENT``    -- malformed request (e.g. context too long) or content
                       policy: stop entirely, another model will not help.

When the SDKs are not installed, :class:`RequestsFallbackBackend` serves
``openai-chat`` and ``anthropic-messages`` through the legacy pure
``build_request`` / ``parse_response`` path; ``openai-responses`` is not
supported there and raises an :class:`LLMError` with install guidance.
"""
from __future__ import annotations

import enum
from typing import Protocol as _Protocol

from .llm_client import LLMError, LLMRequest, build_request, parse_response
from .llm_config import (
    LLMConfig,
    PROTOCOL_ANTHROPIC_MESSAGES,
    PROTOCOL_OPENAI_CHAT,
    PROTOCOL_OPENAI_RESPONSES,
)

#: messages are ``{"role": "system"|"user"|"assistant", "content": str}``.
Message = dict

#: importable SDK modules (None when the optional dependency is missing).
try:
    import openai as _openai_sdk
except ImportError:  # pragma: no cover - optional dependency guard
    _openai_sdk = None

try:
    import anthropic as _anthropic_sdk
except ImportError:  # pragma: no cover - optional dependency guard
    _anthropic_sdk = None


def openai_sdk_available() -> bool:
    return _openai_sdk is not None


def anthropic_sdk_available() -> bool:
    return _anthropic_sdk is not None


class LLMErrorKind(enum.Enum):
    TRANSIENT = "transient"
    MODEL_LEVEL = "model_level"
    PERMANENT = "permanent"


#: phrases gateways use when the requested model id does not exist.  These
#: arrive as HTTP 400 on some compatible endpoints (e.g. Zhipu), which is
#: why the raw status alone cannot decide PERMANENT vs MODEL_LEVEL.
_UNKNOWN_MODEL_MARKERS = (
    "模型不存在",
    "不存在",            # "模型xxx不存在" variants
    "model not found",
    "does not exist",
    "unknown model",
    "invalid model",
    "no such model",
    "not a valid model",
)


def _looks_like_unknown_model(text: str) -> bool:
    low = text.lower()
    return any(marker in low for marker in _UNKNOWN_MODEL_MARKERS)


def classify_exception(exc: BaseException) -> LLMErrorKind:
    """Map an SDK/network exception onto the failover taxonomy.

    Order matters: SDK API-status errors are inspected first, then the
    generic network/timeout shapes, then everything else (kept TRANSIENT
    so an unknown SDK hiccup retries rather than aborting the chain).
    """
    # --- openai SDK hierarchy -------------------------------------------
    # (import from the module so the optional-dependency guard holds)
    if _openai_sdk is not None:
        api_error = getattr(_openai_sdk, "APIStatusError", None)
        if api_error is not None and isinstance(exc, api_error):
            status = getattr(exc, "status_code", 0) or 0
            if status in (408, 429) or status >= 500:
                return LLMErrorKind.MODEL_LEVEL
            if status in (401, 403, 404):
                return LLMErrorKind.MODEL_LEVEL
            if 400 <= status < 500:
                # Some compatible gateways (Zhipu) report an unknown model
                # as HTTP 400 "模型不存在"; that IS model-level.  Context-
                # too-long / content-policy shapes stay permanent.
                text = str(getattr(exc, "message", "") or exc)
                if _looks_like_unknown_model(text):
                    return LLMErrorKind.MODEL_LEVEL
                return LLMErrorKind.PERMANENT
            return LLMErrorKind.MODEL_LEVEL
        api_conn = getattr(_openai_sdk, "APIConnectionError", None)
        if api_conn is not None and isinstance(exc, api_conn):
            return LLMErrorKind.TRANSIENT
        apitimeout = getattr(_openai_sdk, "APITimeoutError", None)
        if apitimeout is not None and isinstance(exc, apitimeout):
            return LLMErrorKind.TRANSIENT

    # --- anthropic SDK hierarchy ----------------------------------------
    if _anthropic_sdk is not None:
        api_error = getattr(_anthropic_sdk, "APIStatusError", None)
        if api_error is not None and isinstance(exc, api_error):
            status = getattr(exc, "status_code", 0) or 0
            if status in (408, 429) or status >= 500:
                return LLMErrorKind.MODEL_LEVEL
            if status in (401, 403, 404):
                return LLMErrorKind.MODEL_LEVEL
            if 400 <= status < 500:
                text = str(getattr(exc, "message", "") or exc)
                if _looks_like_unknown_model(text):
                    return LLMErrorKind.MODEL_LEVEL
                return LLMErrorKind.PERMANENT
            return LLMErrorKind.MODEL_LEVEL
        api_conn = getattr(_anthropic_sdk, "APIConnectionError", None)
        if api_conn is not None and isinstance(exc, api_conn):
            return LLMErrorKind.TRANSIENT
        apitimeout = getattr(_anthropic_sdk, "APITimeoutError", None)
        if apitimeout is not None and isinstance(exc, apitimeout):
            return LLMErrorKind.TRANSIENT

    # --- requests / generic (fallback path and unknown SDKs) -------------
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return LLMErrorKind.TRANSIENT
    if "connection" in name:
        return LLMErrorKind.TRANSIENT
    if isinstance(exc, LLMError):
        # Legacy client errors already carry an HTTP status in the message.
        text = str(exc)
        if "HTTP 4" in text or "HTTP 5" in text:
            if any(f"HTTP {code}" in text for code in (400, 422)):
                return LLMErrorKind.PERMANENT
            return LLMErrorKind.MODEL_LEVEL
        return LLMErrorKind.TRANSIENT
    return LLMErrorKind.TRANSIENT


# ---------------------------------------------------------------------------
# backend interface
# ---------------------------------------------------------------------------

class ProtocolBackend(_Protocol):
    """A protocol backend: one callable per chain, plus availability."""

    def available(self) -> bool:
        """Whether this backend can run (its SDK is importable)."""
        ...

    def complete(
        self, config: LLMConfig, model: str, messages: list[Message]
    ) -> str:
        """Send one request for ``model`` and return the assistant text.

        Raises on any failure; :func:`classify_exception` maps the raised
        exception onto the failover taxonomy.
        """
        ...


def _split_system(messages: list[Message]) -> tuple[str, list[dict]]:
    """Split ``messages`` into (system text, chat messages) for Anthropic."""
    system_parts = [m.get("content", "") for m in messages if m.get("role") == "system"]
    chat = [
        {"role": m.get("role", "user"), "content": m.get("content", "")}
        for m in messages
        if m.get("role") != "system"
    ]
    return "\n".join(system_parts), chat


# ---------------------------------------------------------------------------
# SDK backends
# ---------------------------------------------------------------------------

class OpenAIChatBackend:
    """Chat Completion protocol via the openai SDK."""

    def available(self) -> bool:
        return _openai_sdk is not None

    def complete(self, config: LLMConfig, model: str, messages: list[Message]) -> str:
        if _openai_sdk is None:
            raise LLMError("The 'openai' package is not installed.")
        client = _openai_sdk.OpenAI(
            base_url=config.base_url, api_key=config.api_key,
            timeout=config.timeout_seconds,
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": m.get("role", "user"), "content": m.get("content", "")}
                for m in messages
            ],
            temperature=config.temperature,
        )
        text = getattr(response.choices[0].message, "content", "") or ""
        if not text.strip():
            raise LLMError(f"Model {model} returned an empty completion.")
        return text


class OpenAIResponsesBackend:
    """Responses protocol via the openai SDK."""

    def available(self) -> bool:
        return _openai_sdk is not None

    def complete(self, config: LLMConfig, model: str, messages: list[Message]) -> str:
        if _openai_sdk is None:
            raise LLMError("The 'openai' package is not installed.")
        client = _openai_sdk.OpenAI(
            base_url=config.base_url, api_key=config.api_key,
            timeout=config.timeout_seconds,
        )
        # Responses API takes a flat input list; system prompts are carried
        # as instructions-style items.
        input_items = [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in messages
        ]
        response = client.responses.create(
            model=model, input=input_items, temperature=config.temperature,
        )
        text = getattr(response, "output_text", "") or ""
        if not text.strip():
            raise LLMError(f"Model {model} returned an empty completion.")
        return text


class AnthropicBackend:
    """Anthropic Messages protocol via the anthropic SDK."""

    def available(self) -> bool:
        return _anthropic_sdk is not None

    def complete(self, config: LLMConfig, model: str, messages: list[Message]) -> str:
        if _anthropic_sdk is None:
            raise LLMError("The 'anthropic' package is not installed.")
        system, chat = _split_system(messages)
        client = _anthropic_sdk.Anthropic(
            base_url=config.base_url, api_key=config.api_key,
            timeout=config.timeout_seconds,
        )
        kwargs: dict = {
            "model": model,
            "max_tokens": 4096,
            "temperature": config.temperature,
            "messages": chat,
        }
        if system:
            kwargs["system"] = system
        response = client.messages.create(**kwargs)
        parts = [
            block.text for block in response.content
            if getattr(block, "type", "") == "text"
        ]
        text = "\n".join(parts)
        if not text.strip():
            raise LLMError(f"Model {model} returned an empty completion.")
        return text


class RequestsFallbackBackend:
    """Legacy requests path (used when the SDKs are not installed).

    Supports ``openai-chat`` and ``anthropic-messages``; ``openai-responses``
    is not implemented here and always raises with install guidance.
    """

    def available(self) -> bool:
        return True

    def complete(self, config: LLMConfig, model: str, messages: list[Message]) -> str:
        if config.protocol == PROTOCOL_OPENAI_RESPONSES:
            raise LLMError(
                "The openai-responses protocol needs the 'openai' package. "
                "Install it with: pip install openai"
            )
        scoped = LLMConfig(
            protocol=config.protocol,
            base_url=config.base_url,
            models=model,
            api_key=config.api_key,
            temperature=config.temperature,
            timeout_seconds=config.timeout_seconds,
        ).normalized()
        request: LLMRequest = build_request(_legacy_compat_config(scoped), messages)
        text = _post_via_requests(request, scoped)
        if not text.strip():
            raise LLMError(f"Model {model} returned an empty completion.")
        return text


def _legacy_compat_config(config: LLMConfig) -> LLMConfig:
    """Shape the new-style config for the legacy provider-based builder."""
    provider = (
        "anthropic" if config.protocol == PROTOCOL_ANTHROPIC_MESSAGES else "openai"
    )
    return LLMConfig(
        provider=provider,
        base_url=config.base_url,
        model=config.models,
        api_key=config.api_key,
        temperature=config.temperature,
        timeout_seconds=config.timeout_seconds,
    ).normalized()


def _post_via_requests(request: LLMRequest, config: LLMConfig) -> str:
    """The thin HTTP hop of the legacy path (kept out of unit tests)."""
    import json as _json

    from .llm_client import requests as _requests  # may be None

    if _requests is None:  # pragma: no cover - optional dependency guard
        raise LLMError("The 'requests' package is required for LLM requests.")
    provider = (
        "anthropic" if config.protocol == PROTOCOL_ANTHROPIC_MESSAGES else "openai"
    )
    try:
        response = _requests.post(
            request.url, headers=request.headers, json=request.json,
            timeout=config.timeout_seconds,
        )
    except Exception as exc:
        raise LLMError(f"LLM request failed: {exc}") from exc
    try:
        payload = response.json()
    except (ValueError, _json.JSONDecodeError) as exc:
        raise LLMError(
            f"LLM returned a non-JSON response (HTTP {response.status_code})."
        ) from exc
    if response.status_code >= 400:
        message = (
            payload.get("error", {}).get("message", "")
            if isinstance(payload, dict) else ""
        )
        raise LLMError(f"LLM HTTP {response.status_code}: {message or response.reason}")
    return parse_response(payload, provider)


# ---------------------------------------------------------------------------
# backend factory
# ---------------------------------------------------------------------------

_BACKENDS = {
    PROTOCOL_OPENAI_CHAT: OpenAIChatBackend,
    PROTOCOL_OPENAI_RESPONSES: OpenAIResponsesBackend,
    PROTOCOL_ANTHROPIC_MESSAGES: AnthropicBackend,
}


def backend_for_protocol(protocol: object) -> ProtocolBackend:
    """The primary backend for ``protocol`` (SDK flavour)."""
    return _BACKENDS[normalize_protocol_safe(protocol)]()


def normalize_protocol_safe(protocol: object) -> str:
    from .llm_config import normalize_protocol
    return normalize_protocol(protocol)


def backend_chain_for_protocol(protocol: object) -> list[ProtocolBackend]:
    """Primary SDK backend first, then the requests fallback (chat/messages)."""
    protocol_id = normalize_protocol_safe(protocol)
    chain: list[ProtocolBackend] = [backend_for_protocol(protocol_id)]
    if protocol_id != PROTOCOL_OPENAI_RESPONSES:
        chain.append(RequestsFallbackBackend())
    return chain
