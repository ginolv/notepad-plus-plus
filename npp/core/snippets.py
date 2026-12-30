"""T16: per-language snippet management (core, platform-agnostic).

Extends the snippet engine (``npp.core.snippet``) with a language namespace.
Built-in templates are classified by language; the user can add / edit /
delete their own snippets, which are persisted inside ``AppSettings``.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from .snippet import BUILTIN_SNIPPETS

#: language id -> built-in snippet names available for that language (T16).
BUILTIN_SNIPPET_LANGUAGES: dict[str, list[str]] = {
    "python": ["if", "for", "while", "func", "class", "try", "main"],
    "javascript": ["log"],
}

#: the language used when the active tab has no lexer / is "Normal text".
DEFAULT_LANGUAGE = "plain text"


def new_snippet_id() -> str:
    """A short unique snippet id."""
    return uuid.uuid4().hex[:8]


@dataclass
class SnippetEntry:
    id: str
    name: str
    body: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "body": self.body}

    @classmethod
    def from_dict(cls, data: dict) -> "SnippetEntry":
        name = str(data.get("name") or "").strip()
        return cls(
            id=str(data.get("id") or new_snippet_id()),
            name=name or "snippet",
            body=str(data.get("body") or ""),
        )


class SnippetStore:
    """Per-language snippet collection with built-in fallbacks.

    User snippets live in ``user_snippets`` (language -> list); built-ins are
    read-only and come from :data:`BUILTIN_SNIPPETS` / ``BUILTIN_SNIPPET_LANGUAGES``.
    """

    def __init__(
        self, user_snippets: dict[str, list[SnippetEntry]] | None = None
    ) -> None:
        self.user_snippets: dict[str, list[SnippetEntry]] = {
            str(lang): [SnippetEntry.from_dict(e.to_dict()) for e in entries]
            for lang, entries in (user_snippets or {}).items()
        }

    # -- construction -----------------------------------------------------
    @classmethod
    def from_settings(cls, data: dict | None) -> "SnippetStore":
        """Build a store from the persisted ``user_snippets`` dict.

        Only well-formed ``{"id", "name", "body"}`` dicts are kept; anything
        else (non-list values, non-dict entries) is dropped so the store never
        sees junk, mirroring ``AppSettings._clean_snippets``.
        """
        if not data:
            return cls()
        parsed: dict[str, list[SnippetEntry]] = {}
        for lang, entries in data.items():
            if not isinstance(entries, list):
                continue
            clean: list[SnippetEntry] = []
            for e in entries:
                if isinstance(e, dict):
                    clean.append(SnippetEntry.from_dict(e))
            if clean:
                parsed[str(lang)] = clean
        return cls(parsed)

    def to_dict(self) -> dict:
        """The persisted ``user_snippets`` dict (language -> list of dicts)."""
        return {
            lang: [e.to_dict() for e in entries]
            for lang, entries in sorted(self.user_snippets.items())
        }

    # -- built-ins --------------------------------------------------------
    def builtin_entries(self, language_id: str) -> list[SnippetEntry]:
        names = BUILTIN_SNIPPET_LANGUAGES.get(language_id, [])
        return [
            SnippetEntry(id=name, name=name, body=BUILTIN_SNIPPETS[name])
            for name in names
        ]

    # -- queries ----------------------------------------------------------
    def language_snippets(self, language_id: str) -> list[SnippetEntry]:
        """Built-ins + user snippets for ``language_id``."""
        return self.builtin_entries(language_id) + self.user_snippets.get(language_id, [])

    def languages(self) -> list[str]:
        """Every language that has at least one user snippet."""
        return sorted(self.user_snippets)

    def entry(self, entry_id: str) -> SnippetEntry | None:
        for entries in self.user_snippets.values():
            for entry in entries:
                if entry.id == entry_id:
                    return entry
        for names in BUILTIN_SNIPPET_LANGUAGES.values():
            if entry_id in names:
                return SnippetEntry(
                    id=entry_id, name=entry_id, body=BUILTIN_SNIPPETS[entry_id]
                )
        return None

    # -- mutations (user snippets only; built-ins are read-only) ----------
    def add(self, language_id: str, name: str, body: str) -> SnippetEntry:
        entry = SnippetEntry(id=new_snippet_id(), name=name, body=body)
        self.user_snippets.setdefault(language_id, []).append(entry)
        return entry

    def edit(
        self, language_id: str, entry_id: str, name: str | None = None, body: str | None = None
    ) -> SnippetEntry | None:
        for entry in self.user_snippets.get(language_id, []):
            if entry.id == entry_id:
                if name is not None:
                    entry.name = name
                if body is not None:
                    entry.body = body
                return entry
        return None

    def remove(self, language_id: str, entry_id: str) -> bool:
        entries = self.user_snippets.get(language_id, [])
        for i, entry in enumerate(entries):
            if entry.id == entry_id:
                del entries[i]
                return True
        return False