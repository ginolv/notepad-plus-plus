"""Snapshot-based change history (P1-4, core, platform-agnostic).

The QScintilla binding does not expose Scintilla's change-history messages, so
the port keeps a bounded ring of ``(text, cursor_offset)`` snapshots per editor.
``prev`` / ``next`` walk the ring; capturing a new change after stepping back
discards the redo tail.
"""
from __future__ import annotations

MAX_ENTRIES = 50


class ChangeHistory:
    def __init__(self, max_entries: int = MAX_ENTRIES) -> None:
        self.max_entries = max(1, int(max_entries))
        self._entries: list[tuple[str, int]] = []
        self._index = -1

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        self._entries = []
        self._index = -1

    def capture(self, text: str, cursor: int = 0) -> bool:
        """Append ``(text, cursor)`` if it differs from the current snapshot.

        Returns True when a new entry was appended.
        """
        if self._index >= 0:
            last_text, last_cursor = self._entries[self._index]
            if last_text == text and last_cursor == int(cursor):
                return False
        del self._entries[self._index + 1:]
        self._entries.append((text, int(cursor)))
        if len(self._entries) > self.max_entries:
            self._entries = self._entries[-self.max_entries:]
        self._index = len(self._entries) - 1
        return True

    def can_prev(self) -> bool:
        return self._index > 0

    def can_next(self) -> bool:
        return 0 <= self._index < len(self._entries) - 1

    def prev(self) -> tuple[str, int] | None:
        """Step to the previous snapshot and return it (or None at the start)."""
        if not self.can_prev():
            return None
        self._index -= 1
        return self._entries[self._index]

    def next(self) -> tuple[str, int] | None:
        """Step to the next snapshot and return it (or None at the end)."""
        if not self.can_next():
            return None
        self._index += 1
        return self._entries[self._index]

    def current(self) -> tuple[str, int] | None:
        if 0 <= self._index < len(self._entries):
            return self._entries[self._index]
        return None
