"""Crash-recovery journal (core, platform-agnostic).

The journal is a small JSON document written periodically while there are
*dirty* tabs.  On the next launch it is offered for recovery; on a clean exit
it is deleted.  This mirrors the C++ ``SaveCrashRecoveryJournal`` /
``RestoreCrashRecoveryJournal`` pair and its ``crash-recovery-journal.json``
layout (schemaVersion 1, capturedAtUtc, activeIndex, tabs[]).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1

#: how many tabs the journal is willing to remember (guards against runaway).
_MAX_TABS = 64
#: hard cap on journaled content per tab (bytes) -- keeps the file bounded.
_MAX_CONTENT_CHARS = 2_000_000


@dataclass
class CrashTab:
    """A single dirty document snapshot."""

    file_path: str = ""
    content: str = ""
    dirty: bool = True
    encoding: int = 0
    eol_mode: int = 0
    lexer_name: str = ""

    def to_dict(self) -> dict:
        # camelCase keys match the C++ journal (filePath / eolMode / lexerName).
        return {
            "filePath": self.file_path,
            "content": self.content,
            "dirty": self.dirty,
            "encoding": self.encoding,
            "eolMode": self.eol_mode,
            "lexerName": self.lexer_name,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "CrashTab":
        if not isinstance(data, dict):
            return cls()
        content = data.get("content", "")
        if isinstance(content, str):
            content = content[:_MAX_CONTENT_CHARS]
        return cls(
            file_path=str(data.get("filePath", data.get("file_path", ""))),
            content=content,
            dirty=bool(data.get("dirty", True)),
            encoding=int(data.get("encoding", 0) or 0),
            eol_mode=int(data.get("eolMode", data.get("eol_mode", 0)) or 0),
            lexer_name=str(data.get("lexerName", data.get("lexer_name", ""))),
        )


@dataclass
class CrashJournal:
    """The whole journal document."""

    schema_version: int = SCHEMA_VERSION
    captured_at_utc: str = ""
    active_index: int = 0
    tabs: list[CrashTab] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schemaVersion": self.schema_version,
            "capturedAtUtc": self.captured_at_utc,
            "activeIndex": self.active_index,
            "tabs": [tab.to_dict() for tab in self.tabs],
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "CrashJournal":
        if not isinstance(data, dict):
            return cls()
        tabs_raw = data.get("tabs", [])
        tabs = [CrashTab.from_dict(t) for t in tabs_raw if isinstance(t, dict)]
        return cls(
            schema_version=int(data.get("schemaVersion", data.get("schema_version", SCHEMA_VERSION)) or SCHEMA_VERSION),
            captured_at_utc=str(data.get("capturedAtUtc", data.get("captured_at_utc", ""))),
            active_index=max(0, int(data.get("activeIndex", data.get("active_index", 0)) or 0)),
            tabs=tabs[:_MAX_TABS],
        )

    # -- validation --------------------------------------------------------
    def is_valid(self) -> bool:
        return bool(self.tabs) and any(tab.dirty for tab in self.tabs)


# ---------------------------------------------------------------------------
# file I/O
# ---------------------------------------------------------------------------

def save_journal(journal: CrashJournal, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # atomic-ish write: write to a temp sibling then replace.
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(journal.to_dict(), ensure_ascii=False, indent=2))
    tmp.replace(path)


def load_journal(path: Path) -> CrashJournal | None:
    """Load and validate a journal. Returns ``None`` if absent or malformed."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except (ValueError, OSError):
        return None
    journal = CrashJournal.from_dict(data)
    return journal if journal.is_valid() else None


def clear_journal(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass