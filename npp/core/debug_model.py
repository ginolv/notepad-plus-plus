"""Debug session state (core, platform-agnostic).

Holds the breakpoint model the UI drives and the debugger applies.  The C++
side keys breakpoints by editor pointer (``_breakpointsByEditor``); the Python
port keys them by *file path* instead, which survives tab reuse and makes the
split-view editors share a breakpoint set for the same file.  Files without a
path (``""``) are allowed but are never applied to the debugger, matching the
C++ ``ApplyDebuggerBreakpoints`` which skips editors with an empty path.
"""
from __future__ import annotations


class BreakpointStore:
    """Set of 1-based breakpoint lines keyed by file path."""

    def __init__(self) -> None:
        self._by_path: dict[str, set[int]] = {}

    def toggle(self, path: str, line: int) -> bool:
        """Flip the breakpoint at ``line``. Returns ``True`` when added."""
        if line <= 0:
            return False
        lines = self._by_path.setdefault(path, set())
        if line in lines:
            lines.discard(line)
            if not lines:
                self._by_path.pop(path, None)
            return False
        lines.add(line)
        return True

    def add(self, path: str, line: int) -> None:
        if line > 0:
            self._by_path.setdefault(path, set()).add(line)

    def remove(self, path: str, line: int) -> None:
        lines = self._by_path.get(path)
        if not lines:
            return
        lines.discard(line)
        if not lines:
            self._by_path.pop(path, None)

    def remove_path(self, path: str) -> None:
        self._by_path.pop(path, None)

    def clear(self) -> None:
        self._by_path.clear()

    def is_set(self, path: str, line: int) -> bool:
        return line in self._by_path.get(path, ())

    def lines_for(self, path: str) -> set[int]:
        return set(self._by_path.get(path, ()))

    def all(self) -> list[tuple[str, int]]:
        """Every ``(path, line)``, deterministically sorted by path then line."""
        out: list[tuple[str, int]] = []
        for path in sorted(self._by_path):
            out.extend((path, line) for line in sorted(self._by_path[path]))
        return out

    def applied_locations(self) -> list[tuple[str, int]]:
        """Breakpoints eligible for the debugger (non-empty path)."""
        return [(path, line) for path, line in self.all() if path]

    def __len__(self) -> int:
        return sum(len(lines) for lines in self._by_path.values())

    def is_empty(self) -> bool:
        return not self._by_path


def add_unique(items: list[str], value: str) -> bool:
    """Append ``value`` once. Returns ``True`` when newly added."""
    if value and value not in items:
        items.append(value)
        return True
    return False


def remove_value(items: list[str], value: str) -> bool:
    """Remove every occurrence of ``value``. Returns ``True`` if any removed."""
    if value in items:
        while value in items:
            items.remove(value)
        return True
    return False
