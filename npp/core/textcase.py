"""Text case conversions (core, platform-agnostic).

Port of the Windows Notepad++ ``ScintillaEditView::changeCase`` family:
upper, lower, proper (force/blend), sentence (force/blend), invert and random.
All functions are pure and operate on a string.
"""
from __future__ import annotations

import random

_SENTENCE_END = ".!?"


def to_upper(text: str) -> str:
    return text.upper()


def to_lower(text: str) -> str:
    return text.lower()


def to_proper(text: str, blend: bool = False) -> str:
    """Capitalise the first letter of every word.

    ``blend=False`` (N++ ``PROPERCASE_FORCE``) also lower-cases the remaining
    letters of each word; ``blend=True`` (``PROPERCASE_BLEND``) leaves them
    untouched.
    """
    out: list[str] = []
    prev_alnum = False
    for ch in text:
        if ch.isalpha():
            if not prev_alnum:
                out.append(ch.upper())
            elif blend:
                out.append(ch)
            else:
                out.append(ch.lower())
            prev_alnum = True
        else:
            out.append(ch)
            prev_alnum = ch.isalnum()
    return "".join(out)


def to_sentence(text: str, blend: bool = False) -> str:
    """Upper-case the first letter of every sentence.

    A sentence boundary is a run of ``.``/``!``/``?`` followed by whitespace or
    end of text, or a newline.  ``blend=True`` only raises the sentence-initial
    letter and leaves the rest untouched.
    """
    out: list[str] = []
    new_sentence = True
    length = len(text)
    for i, ch in enumerate(text):
        if ch.isalpha():
            if new_sentence:
                out.append(ch.upper())
                new_sentence = False
            elif blend:
                out.append(ch)
            else:
                out.append(ch.lower())
        else:
            out.append(ch)
        if ch == "\n":
            new_sentence = True
        elif ch in _SENTENCE_END:
            nxt = text[i + 1] if i + 1 < length else ""
            if not nxt or nxt.isspace():
                new_sentence = True
    return "".join(out)


def to_invert(text: str) -> str:
    """Swap the case of every cased letter."""
    return text.swapcase()


def to_random_case(text: str, rng: random.Random | None = None) -> str:
    """Randomise the case of every letter (``rng`` injectable for tests)."""
    r = rng or random
    out: list[str] = []
    for ch in text:
        if ch.isalpha():
            out.append(ch.upper() if r.random() < 0.5 else ch.lower())
        else:
            out.append(ch)
    return "".join(out)
