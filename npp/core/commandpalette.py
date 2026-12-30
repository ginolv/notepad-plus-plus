"""Command model and fuzzy matching (core, platform-agnostic).

The command palette is built from a flat list of :class:`Command` objects; the
palette UI filters them with a subsequence fuzzy scorer so the user can type
"gotodef" and still match "Go to Definition".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    """A palette entry. The ``callback`` lives in the UI layer."""

    id: str
    title: str
    category: str = ""
    shortcut: str = ""

    def display(self) -> str:
        """Title with an optional trailing shortcut hint."""
        return f"{self.title}\t{self.shortcut}" if self.shortcut else self.title


def fuzzy_score(query: str, text: str) -> float:
    """Subsequence-match score of ``query`` inside ``text`` (0 = no match).

    Bonuses: consecutive characters, word/identifier boundaries, and matching
    the first character. Higher is better.
    """
    query = query.strip().lower()
    if not query:
        return 0.0
    text_low = text.lower()
    score = 0.0
    ti = 0
    last_match = -2
    for qi, qch in enumerate(query):
        found = text_low.find(qch, ti)
        if found < 0:
            return 0.0
        # boundary bonus: start of text or after a non-alnum separator.
        if found == 0 or not (text_low[found - 1].isalnum()):
            score += 6.0
        # consecutive bonus.
        if found == last_match + 1:
            score += 4.0
        score += 1.0
        last_match = found
        ti = found + 1
    # length penalty: prefer matches that consume less of the text.
    return score / (len(text_low) + 1)


def matches(query: str, command: Command) -> bool:
    """True when ``query`` is a fuzzy subsequence of title or category."""
    query = query.strip().lower()
    if not query:
        return True
    if query in command.title.lower() or query in command.category.lower():
        return True
    return fuzzy_score(query, command.title) > 0.0


def filter_commands(commands: list[Command], query: str) -> list[Command]:
    """Return commands matching ``query``, best matches first."""
    query = query.strip()
    if not query:
        return sorted(commands, key=lambda c: (c.category.lower(), c.title.lower()))
    scored = [
        (max(fuzzy_score(query, c.title), fuzzy_score(query, c.category)), c)
        for c in commands
        if matches(query, c)
    ]
    scored.sort(key=lambda pair: (-pair[0], pair[1].title.lower()))
    return [c for _, c in scored]
