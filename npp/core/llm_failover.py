"""Failover + retry orchestration (core, no Qt).

KB261227 phase 4: walks the configured model list in order, retrying
transient failures (network / timeout) up to ``retry_count`` times with
``retry_interval`` between attempts, and moving to the next model on
model-level failures (auth / unknown model / rate limit / 5xx).
Permanent failures (malformed request, content policy) abort the whole
chain -- another model is unlikely to help.

The sleep is injectable (``sleep_fn``) so tests run without waiting.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from .llm_backends import (
    LLMErrorKind,
    ProtocolBackend,
    classify_exception,
)
from .llm_client import LLMError
from .llm_config import LLMConfig


@dataclass
class ModelFailure:
    """One model's terminal failure reason (for the aggregated message)."""

    model: str
    reason: str


class LLMFailoverExhausted(LLMError):
    """Every configured model failed; ``failures`` carries the details."""

    def __init__(self, failures: list[ModelFailure]) -> None:
        self.failures = failures
        lines = [f"  {f.model}: {f.reason}" for f in failures]
        super().__init__("All models failed:\n" + "\n".join(lines))


def run_with_failover(
    config: LLMConfig,
    messages: list[dict],
    *,
    backends: list[ProtocolBackend] | None = None,
    sleep_fn=time.sleep,
) -> str:
    """Complete ``messages`` trying every model/backends combination.

    ``backends`` defaults to the protocol's SDK backend plus the requests
    fallback; each backend is tried with every model (an SDK-less backend
    raises and is simply recorded).  Returns the first successful text.
    """
    from .llm_backends import backend_chain_for_protocol

    config = config.normalized()
    if not config.configured:
        raise LLMError("No API key configured. Open Tools > AI > LLM Settings...")
    models = config.model_names()
    if not models:
        raise LLMError("No models configured.")
    chain = backends if backends is not None else backend_chain_for_protocol(config.protocol)

    failures: list[ModelFailure] = []
    for backend in chain:
        if not backend.available():
            failures.append(
                ModelFailure(
                    model="(backend)",
                    reason=f"{type(backend).__name__} unavailable",
                )
            )
            continue
        for model in models:
            outcome = _run_single_model(
                backend, config, model, messages, sleep_fn
            )
            if isinstance(outcome, str):
                return outcome
            failures.append(outcome)

    raise LLMFailoverExhausted(failures)


def _run_single_model(
    backend: ProtocolBackend,
    config: LLMConfig,
    model: str,
    messages: list[dict],
    sleep_fn,
) -> "str | ModelFailure":
    """One model against one backend, honouring the retry policy.

    Returns the assistant text on success, or a :class:`ModelFailure`
    describing why this model was given up on.
    """
    last_error: str = "unknown error"
    for attempt in range(config.retry_count + 1):
        try:
            return backend.complete(config, model, messages)
        except Exception as exc:  # noqa: BLE001 - classified below
            kind = classify_exception(exc)
            reason = _error_text(exc)
            if kind == LLMErrorKind.PERMANENT:
                # Abort the entire chain: surface this immediately.
                raise LLMError(f"{model}: {reason}") from exc
            last_error = reason
            if kind == LLMErrorKind.TRANSIENT and attempt < config.retry_count:
                sleep_fn(config.retry_interval)
                continue
            # MODEL_LEVEL, or retries exhausted: next model.
            break
    return ModelFailure(model=model, reason=last_error)


def _error_text(exc: BaseException) -> str:
    text = str(exc).strip()
    return text if text else type(exc).__name__
