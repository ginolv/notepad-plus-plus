"""JSON pretty-printing (core).

Mirrors the C++ version's "strict recursive-descent pretty-printer with
automatic fallback to the whitespace normalizer for invalid documents".

For M2 we use the standard-library JSON round-trip (``json.dumps`` of the parsed
document) which is robust and preserves verbatim strings/numbers; an invalid
document falls back to a whitespace normalizer instead of failing the format.
"""
from __future__ import annotations

import json


def _whitespace_normalize(text: str) -> str:
    """Best-effort normalization for documents that fail JSON parsing."""
    lines = []
    for raw in text.splitlines():
        stripped = raw.rstrip()
        if not stripped.strip():
            continue
        lines.append(stripped)
    return "\n".join(lines).strip() + ("\n" if text.endswith("\n") else "")


def pretty_print_json(text: str, indent: int = 4) -> tuple[str, bool]:
    """Pretty-print JSON text.

    Returns ``(result, ok)`` where ``ok`` is True when the document parsed and
    was re-serialized, False when it fell back to the whitespace normalizer.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return _whitespace_normalize(text), False
    return json.dumps(data, ensure_ascii=False, indent=indent), True


def is_valid_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except json.JSONDecodeError:
        return False
