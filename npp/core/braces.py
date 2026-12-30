"""Bracket matching (core, platform-agnostic).

QScintilla in this binding does not export ``braceMatch`` (verified), so the
matching-brace lookup is implemented as a small pure scanner over the document
text.  It handles the three common bracket pairs and arbitrary nesting.
"""
from __future__ import annotations

#: opener -> closer.
OPENERS: dict[str, str] = {"(": ")", "[": "]", "{": "}"}
#: closer -> opener.
CLOSERS: dict[str, str] = {v: k for k, v in OPENERS.items()}


def find_matching_brace(text: str, offset: int) -> int | None:
    """Return the offset of the bracket matching the one at ``offset``.

    Returns ``None`` if ``offset`` is not on a bracket or no match exists.
    ``offset`` may be either on the bracket itself; a caller whose caret sits
    just *after* a bracket can pass ``caret - 1`` (see
    :func:`matching_brace_for_caret`).
    """
    if offset < 0 or offset >= len(text):
        return None
    char = text[offset]
    if char in OPENERS:
        want_open, want_close = char, OPENERS[char]
        depth = 0
        for i in range(offset, len(text)):
            ch = text[i]
            if ch == want_open:
                depth += 1
            elif ch == want_close:
                depth -= 1
                if depth == 0:
                    return i
        return None
    if char in CLOSERS:
        want_close, want_open = char, CLOSERS[char]
        depth = 0
        for i in range(offset, -1, -1):
            ch = text[i]
            if ch == want_close:
                depth += 1
            elif ch == want_open:
                depth -= 1
                if depth == 0:
                    return i
        return None
    return None


def matching_brace_for_caret(text: str, caret_offset: int) -> tuple[int, int] | None:
    """Resolve the bracket at/just before the caret.

    Tries the character at the caret first, then the character just before it
    (many editors treat "caret sits right after a bracket" as on that bracket).
    Returns ``(bracket_offset, match_offset)`` or ``None``.
    """
    for candidate in (caret_offset, caret_offset - 1):
        if 0 <= candidate < len(text) and (
            text[candidate] in OPENERS or text[candidate] in CLOSERS
        ):
            match = find_matching_brace(text, candidate)
            if match is not None:
                return candidate, match
    return None
