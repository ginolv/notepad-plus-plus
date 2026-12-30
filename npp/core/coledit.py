"""Column editing helpers (P0-12, core, platform-agnostic).

Pure functions that insert text or an incrementing number sequence at a fixed
column across a 0-based inclusive line range.
"""
from __future__ import annotations


def _insert_at(line: str, column: int, insert: str, pad: bool) -> str:
    if len(line) < column:
        if not pad:
            return line
        return line.ljust(column) + insert
    return line[:column] + insert + line[column:]


def _bounds(lines: list[str], start_line: int, end_line: int) -> tuple[int, int]:
    n = len(lines)
    if n == 0:
        return 0, 0
    start = max(0, min(int(start_line), n - 1))
    end = max(start, min(int(end_line), n - 1))
    return start, end


def column_insert(
    text: str,
    start_line: int,
    end_line: int,
    column: int,
    insert: str,
    pad: bool = True,
) -> str:
    """Insert ``insert`` at ``column`` on each line in the range.

    Short lines are space-padded up to ``column`` when ``pad`` is true, or left
    untouched when false.
    """
    lines = text.split("\n")
    start, end = _bounds(lines, start_line, end_line)
    column = max(0, int(column))
    return "\n".join(
        _insert_at(line, column, insert, pad) if start <= i <= end else line
        for i, line in enumerate(lines)
    )


def column_fill_numbers(
    text: str,
    start_line: int,
    end_line: int,
    start: int = 1,
    step: int = 1,
    column: int = 0,
    pad: bool = True,
) -> str:
    """Insert an incrementing number at ``column`` on each line in the range."""
    lines = text.split("\n")
    first, last = _bounds(lines, start_line, end_line)
    column = max(0, int(column))
    current = int(start)
    increment = int(step)
    out: list[str] = []
    for i, line in enumerate(lines):
        if first <= i <= last:
            out.append(_insert_at(line, column, str(current), pad))
            current += increment
        else:
            out.append(line)
    return "\n".join(out)
