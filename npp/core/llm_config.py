"""LLM integration configuration (core, platform-agnostic).

KB261227 phase 4 (AI refactor): protocol-aware, multi-model configuration.

Protocol replaces the old ``provider`` field: ``openai-chat`` (Chat
Completion API), ``openai-responses`` (Responses API) and
``anthropic-messages`` (Anthropic Messages API).  ``base_url`` is fully
customisable (any compatible endpoint, e.g. the Zhipu gateways).
``models`` holds a whitespace-separated list; the failover orchestrator
walks it in order.  Retry policy (``retry_count`` / ``retry_interval``)
covers transient failures (network / timeout).

Design notes
------------
* The API key lives in a **separate** file (``<config>/llm-settings.json``,
  written with ``0600`` permissions), NOT in ``editor-settings.json`` -- the
  latter is the shareable/exported app settings and must not carry secrets.
* Old configs (``provider`` + ``model``) are migrated silently on load.
* ``LLMStore`` keeps one active :class:`LLMConfig`, the ordered rule list
  (built-in rules first, then any user-added rules) and the persisted
  output-target preference.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

# ---------------------------------------------------------------------------
# protocols
# ---------------------------------------------------------------------------

PROTOCOL_OPENAI_CHAT = "openai-chat"          # POST {base}/chat/completions
PROTOCOL_OPENAI_RESPONSES = "openai-responses"  # POST {base}/responses
PROTOCOL_ANTHROPIC_MESSAGES = "anthropic-messages"  # POST {base}/v1/messages
_PROTOCOLS = (
    PROTOCOL_OPENAI_CHAT,
    PROTOCOL_OPENAI_RESPONSES,
    PROTOCOL_ANTHROPIC_MESSAGES,
)

#: legacy provider ids (migrated on load).
LEGACY_PROVIDER_OPENAI = "openai"
LEGACY_PROVIDER_ANTHROPIC = "anthropic"

#: official endpoints per protocol (UI suggestions, not enforced).
DEFAULT_BASE_URLS = {
    PROTOCOL_OPENAI_CHAT: "https://api.openai.com/v1",
    PROTOCOL_OPENAI_RESPONSES: "https://api.openai.com/v1",
    PROTOCOL_ANTHROPIC_MESSAGES: "https://api.anthropic.com",
}

#: well-known compatible endpoints offered as suggestions in the dialog.
PRESET_ENDPOINTS: tuple[tuple[str, str, str], ...] = (
    # (label, protocol, base_url)
    ("OpenAI (official)", PROTOCOL_OPENAI_CHAT, "https://api.openai.com/v1"),
    ("Anthropic (official)", PROTOCOL_ANTHROPIC_MESSAGES, "https://api.anthropic.com"),
    (
        "Zhipu - OpenAI Chat Completion",
        PROTOCOL_OPENAI_CHAT,
        "https://open.bigmodel.cn/api/coding/paas/v4",
    ),
    (
        "Zhipu - OpenAI Responses",
        PROTOCOL_OPENAI_RESPONSES,
        "https://open.bigmodel.cn/api/v1",
    ),
    (
        "Zhipu - Anthropic Messages",
        PROTOCOL_ANTHROPIC_MESSAGES,
        "https://open.bigmodel.cn/api/anthropic",
    ),
)

#: default model per protocol (used when ``models`` is blank).
DEFAULT_MODELS = {
    PROTOCOL_OPENAI_CHAT: "gpt-4o-mini",
    PROTOCOL_OPENAI_RESPONSES: "gpt-4o-mini",
    PROTOCOL_ANTHROPIC_MESSAGES: "claude-3-5-haiku-latest",
}

DEFAULT_TEMPERATURE = 0.7
TEMPERATURE_MIN = 0.0
TEMPERATURE_MAX = 2.0
DEFAULT_TIMEOUT_SECONDS = 60
TIMEOUT_MIN = 1
TIMEOUT_MAX = 600

#: transient-failure retry policy.
DEFAULT_RETRY_COUNT = 2
RETRY_COUNT_MIN = 0
RETRY_COUNT_MAX = 10
DEFAULT_RETRY_INTERVAL = 3.0     # seconds, fixed interval
RETRY_INTERVAL_MIN = 0.0
RETRY_INTERVAL_MAX = 60.0


def normalize_protocol(value: object) -> str:
    """A valid protocol id, defaulting to ``openai-chat``."""
    if isinstance(value, str):
        low = value.strip().lower()
        if low in _PROTOCOLS:
            return low
    return PROTOCOL_OPENAI_CHAT


def normalize_base_url(protocol: object, value: object) -> str:
    """A non-empty base URL, or the protocol's official default.

    Blank values snap to the protocol default so a fresh config works out
    of the box; any other value is kept verbatim (trimmed, trailing slash
    stripped) -- custom endpoints are the whole point.
    """
    protocol_id = normalize_protocol(protocol)
    if isinstance(value, str) and value.strip():
        cleaned = value.strip().rstrip("/")
        if cleaned:
            return cleaned
    return DEFAULT_BASE_URLS[protocol_id]


def normalize_models(protocol: object, value: object) -> str:
    """Whitespace-separated model list (cleaned), or the protocol default.

    Accepts a string (split on whitespace) or a list of names; always
    returns a single space-joined string.  Order is preserved (failover
    order).
    """
    protocol_id = normalize_protocol(protocol)
    names: list[str] = []
    if isinstance(value, str):
        names = value.split()
    elif isinstance(value, (list, tuple)):
        names = [str(item).strip() for item in value if str(item).strip()]
    names = [n for n in names if n]
    if names:
        return " ".join(names)
    return DEFAULT_MODELS[protocol_id]


def model_list(value: object) -> list[str]:
    """Split a ``models`` string into the ordered list (may be empty)."""
    if isinstance(value, str):
        return value.split()
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def normalize_api_key(value: object) -> str:
    """The API key as a trimmed string ('' when absent)."""
    if isinstance(value, str):
        return value.strip()
    return ""


def normalize_temperature(value: object) -> float:
    """Clamp a numeric temperature into ``0.0 .. 2.0``."""
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_TEMPERATURE
    return max(TEMPERATURE_MIN, min(TEMPERATURE_MAX, num))


def normalize_timeout(value: object) -> int:
    """Clamp a numeric timeout (seconds) into ``1 .. 600``."""
    try:
        num = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_SECONDS
    return max(TIMEOUT_MIN, min(TIMEOUT_MAX, num))


def normalize_retry_count(value: object) -> int:
    """Clamp a retry count into ``0 .. 10``."""
    try:
        num = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_RETRY_COUNT
    return max(RETRY_COUNT_MIN, min(RETRY_COUNT_MAX, num))


def normalize_retry_interval(value: object) -> float:
    """Clamp a retry interval (seconds) into ``0.0 .. 60.0``."""
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_RETRY_INTERVAL
    return max(RETRY_INTERVAL_MIN, min(RETRY_INTERVAL_MAX, num))


# ---------------------------------------------------------------------------
# legacy migration
# ---------------------------------------------------------------------------

def _migrate_legacy(data: dict) -> dict:
    """Map an old ``provider``/``model`` config onto the new fields."""
    migrated = dict(data)
    legacy_provider = str(migrated.pop("provider", "") or "").strip().lower()
    if legacy_provider:
        migrated.setdefault(
            "protocol",
            PROTOCOL_ANTHROPIC_MESSAGES
            if legacy_provider == LEGACY_PROVIDER_ANTHROPIC
            else PROTOCOL_OPENAI_CHAT,
        )
    legacy_model = migrated.pop("model", None)
    if legacy_model and not str(migrated.get("models", "") or "").strip():
        migrated["models"] = str(legacy_model)
    return migrated


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

@dataclass
class LLMConfig:
    """The active chat configuration (API key kept out of AppSettings)."""

    protocol: str = PROTOCOL_OPENAI_CHAT
    base_url: str = ""
    models: str = ""
    api_key: str = ""
    temperature: float = DEFAULT_TEMPERATURE
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    retry_count: int = DEFAULT_RETRY_COUNT
    retry_interval: float = DEFAULT_RETRY_INTERVAL

    def normalized(self) -> "LLMConfig":
        protocol = normalize_protocol(self.protocol)
        return LLMConfig(
            protocol=protocol,
            base_url=normalize_base_url(protocol, self.base_url),
            models=normalize_models(protocol, self.models),
            api_key=normalize_api_key(self.api_key),
            temperature=normalize_temperature(self.temperature),
            timeout_seconds=normalize_timeout(self.timeout_seconds),
            retry_count=normalize_retry_count(self.retry_count),
            retry_interval=normalize_retry_interval(self.retry_interval),
        )

    @property
    def configured(self) -> bool:
        """True when an API key is present (enough to attempt a chat)."""
        return bool(self.api_key)

    def model_names(self) -> list[str]:
        """The ordered failover list (never empty after ``normalized``)."""
        return model_list(self.models)

    def to_dict(self) -> dict:
        return asdict(self.normalized())

    @classmethod
    def from_dict(cls, data: dict | None) -> "LLMConfig":
        known = {f.name for f in fields(cls)}
        kwargs = _migrate_legacy(data or {})
        kwargs = {k: v for k, v in kwargs.items() if k in known}
        return cls(**kwargs).normalized()


# ---------------------------------------------------------------------------
# output targets
# ---------------------------------------------------------------------------

#: how the LLM output is placed back into the workspace.
OUTPUT_REPLACE = "replace"    # replace the selection / whole document
OUTPUT_INSERT = "insert"      # insert after the selection (or at the caret)
OUTPUT_MARKDOWN = "markdown"  # convert into a Markdown technical document
OUTPUT_NEW_DOC = "new_doc"    # open the result in a fresh untitled tab
OUTPUT_SMART = "smart"        # selection -> replace it; whole doc -> new tab
_OUTPUTS = (OUTPUT_REPLACE, OUTPUT_INSERT, OUTPUT_MARKDOWN, OUTPUT_NEW_DOC, OUTPUT_SMART)


def normalize_output(value: object) -> str:
    """A valid output mode, defaulting to ``smart``."""
    if isinstance(value, str) and value in _OUTPUTS:
        return value
    return OUTPUT_SMART


# ---------------------------------------------------------------------------
# prompt rules
# ---------------------------------------------------------------------------

@dataclass
class LLMRule:
    """A prompt rule: a named system prompt plus where the output goes."""

    name: str
    description: str = ""
    system_prompt: str = ""
    output: str = OUTPUT_SMART

    def normalized(self) -> "LLMRule":
        return LLMRule(
            name=(self.name or "").strip(),
            description=(self.description or "").strip(),
            system_prompt=self.system_prompt or "",
            output=normalize_output(self.output),
        )

    def to_dict(self) -> dict:
        return asdict(self.normalized())

    @classmethod
    def from_dict(cls, data: dict) -> "LLMRule":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        return cls(**kwargs).normalized()


#: built-in rules always present (read-only; user rules are appended after).
BUILTIN_LLM_RULES: tuple[LLMRule, ...] = (
    LLMRule(
        name="Polish",
        description="Polish the writing of the selected text / current document.",
        system_prompt=(
            "You are a meticulous writing editor. Rewrite the user's text to "
            "improve clarity, conciseness and correctness while preserving the "
            "original meaning, structure and tone. Return only the polished "
            "text, with no commentary, no code fences and no extra headings."
        ),
        output=OUTPUT_SMART,
    ),
    LLMRule(
        name="Convert to Markdown technical doc",
        description="Convert the current document into a structured Markdown technical document.",
        system_prompt=(
            "You are a senior technical writer. Convert the user's content into a "
            "well-structured Markdown technical document using clear headings "
            "(H1 title, H2/H3 sections), tables for structured data, fenced code "
            "blocks with language tags for code, and bullet/numbered lists. "
            "Preserve every technical fact; add short explanatory notes where the "
            "original is terse. Return only the Markdown document, no commentary."
        ),
        output=OUTPUT_MARKDOWN,
    ),
)


def builtin_rule_names() -> list[str]:
    return [rule.name for rule in BUILTIN_LLM_RULES]


# ---------------------------------------------------------------------------
# store (config + rules, persisted together)
# ---------------------------------------------------------------------------

class LLMStore:
    """The persisted LLM configuration and prompt rules.

    ``save()`` writes the JSON with ``0600`` permissions so the API key is not
    world-readable on a multi-user machine.
    """

    def __init__(
        self,
        config: LLMConfig | None = None,
        rules: list[LLMRule] | None = None,
        output_target: str = OUTPUT_SMART,
    ) -> None:
        self.config = (config or LLMConfig()).normalized()
        self.rules = list(rules) if rules else []
        self.output_target = normalize_output(output_target)

    def rule(self, name: str) -> LLMRule | None:
        """Find a rule by name (built-in first, then user rules)."""
        for rule in BUILTIN_LLM_RULES:
            if rule.name == name:
                return rule
        for rule in self.rules:
            if rule.name == name:
                return rule
        return None

    def add_rule(self, rule: LLMRule) -> None:
        """Add or replace a user rule by name."""
        name = (rule.name or "").strip()
        if not name:
            return
        for i, existing in enumerate(self.rules):
            if existing.name == name:
                self.rules[i] = rule.normalized()
                return
        self.rules.append(rule.normalized())

    def remove_rule(self, name: str) -> bool:
        """Drop a user rule by name; built-in rules cannot be removed."""
        if name in builtin_rule_names():
            return False
        before = len(self.rules)
        self.rules = [r for r in self.rules if r.name != name]
        return len(self.rules) != before

    def all_rules(self) -> list[LLMRule]:
        """Every rule: built-ins first, then user rules."""
        return list(BUILTIN_LLM_RULES) + list(self.rules)

    def all_rules_names(self) -> list[str]:
        """Names of every available rule (built-ins first)."""
        return [rule.name for rule in self.all_rules()]

    def to_dict(self) -> dict:
        return {
            "config": self.config.to_dict(),
            "rules": [rule.to_dict() for rule in self.rules],
            "output_target": normalize_output(self.output_target),
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "LLMStore":
        data = data or {}
        config = LLMConfig.from_dict(data.get("config") or {})
        rules = [LLMRule.from_dict(r) for r in data.get("rules") or []]
        output_target = normalize_output(data.get("output_target"))
        return cls(config=config, rules=rules, output_target=output_target)

    # -- file I/O ----------------------------------------------------------
    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        )
        # the API key should not be world-readable.
        try:
            os.chmod(path, 0o600)
        except OSError:  # pragma: no cover - not fatal on all platforms
            pass

    @classmethod
    def load(cls, path: Path) -> "LLMStore":
        path = Path(path)
        if not path.exists():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text()))
        except (ValueError, OSError):
            return cls()
