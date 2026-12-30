"""Line-level editing operations (core, platform-agnostic).

Ports of the Windows Notepad++ Edit-menu line tools.  Every function works on
``\\n``-separated text plus a 0-based *inclusive* line range and returns the
new text (or ``(text, new_start, new_end)`` for the move operations).  Pure,
deterministic and fully unit-testable -- no Qt imports.
"""
from __future__ import annotations

import random

#: language id -> line-comment token (first match in the mapping wins).
_COMMENT_TOKENS: dict[str, str] = {
    "python": "#", "bash": "#", "shell": "#", "ruby": "#", "perl": "#",
    "r": "#", "tcl": "#", "cmake": "#", "makefile": "#", "dockerfile": "#",
    "lua": "--", "sql": "--", "ada": "--", "haskell": "--",
    "ini": ";", "properties": ";",
    "javascript": "//", "typescript": "//", "cpp": "//", "c": "//", "h": "//",
    "java": "//", "csharp": "//", "cs": "//", "css": "//", "php": "//",
    "go": "//", "golang": "//", "rust": "//", "swift": "//", "kotlin": "//",
    "scala": "//", "json5": "//",
}

#: fallback token for languages without a dedicated entry.
DEFAULT_COMMENT_TOKEN = "//"


def _lines(text: str) -> list[str]:
    return text.split("\n")


def _join(lines: list[str]) -> str:
    return "\n".join(lines)


def _clamp_range(lines: list[str], start: int, end: int) -> tuple[int, int]:
    n = len(lines)
    if n == 0:
        return 0, 0
    start = max(0, min(int(start), n - 1))
    end = max(start, min(int(end), n - 1))
    return start, end


# ---------------------------------------------------------------- line moves
def duplicate_lines(text: str, start_line: int, end_line: int) -> str:
    """Duplicate the line range (the copy is inserted right after it)."""
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    block = lines[start:end + 1]
    return _join(lines[:end + 1] + block + lines[end + 1:])


def move_lines_up(text: str, start_line: int, end_line: int) -> tuple[str, int, int]:
    """Move the line range up one line; returns ``(text, start, end)``."""
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    if start <= 0:
        return text, start, end
    block = lines[start:end + 1]
    above = [lines[start - 1]]
    new_lines = lines[:start - 1] + block + above + lines[end + 1:]
    return _join(new_lines), start - 1, end - 1


def move_lines_down(text: str, start_line: int, end_line: int) -> tuple[str, int, int]:
    """Move the line range down one line; returns ``(text, start, end)``."""
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    if end >= len(lines) - 1:
        return text, start, end
    block = lines[start:end + 1]
    below = [lines[end + 1]]
    new_lines = lines[:start] + below + block + lines[end + 2:]
    return _join(new_lines), start + 1, end + 1


def split_lines_at_column(text: str, start_line: int, end_line: int, column: int) -> str:
    """Split each selected line at ``column`` (a newline is inserted there)."""
    if column <= 0:
        return text
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    out: list[str] = []
    for i, line in enumerate(lines):
        if start <= i <= end and len(line) > column:
            out.append(line[:column])
            out.append(line[column:])
        else:
            out.append(line)
    return _join(out)


def join_lines(text: str, start_line: int, end_line: int) -> str:
    """Join the line range into one line (mirrors Scintilla SCI_LINESJOIN).

    A single space is inserted between two lines only when neither side of the
    join already has whitespace.
    """
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    if start == end:
        return text
    joined = lines[start]
    for nxt in lines[start + 1:end + 1]:
        if joined and nxt and not joined[-1].isspace() and not nxt[0].isspace():
            joined += " "
        joined += nxt
    return _join(lines[:start] + [joined] + lines[end + 1:])


def transpose_lines(text: str, line: int) -> str:
    """Swap ``line`` with the following line (or with the previous if last)."""
    lines = _lines(text)
    if len(lines) < 2:
        return text
    line = max(0, min(int(line), len(lines) - 1))
    a, b = (line, line + 1) if line < len(lines) - 1 else (line - 1, line)
    lines[a], lines[b] = lines[b], lines[a]
    return _join(lines)


# ------------------------------------------------------------------- sorting
def _integer_key(line: str) -> int:
    """Leading signed integer of a line (0 when absent), like C ``atoi``."""
    s = line.strip()
    sign = 1
    i = 0
    if i < len(s) and s[i] in "+-":
        if s[i] == "-":
            sign = -1
        i += 1
    j = i
    while j < len(s) and s[j].isdigit():
        j += 1
    return sign * int(s[i:j]) if j > i else 0


def _decimal_key(line: str, separator: str) -> float:
    s = line.strip().replace(separator, ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def sort_lines(
    text: str,
    start_line: int,
    end_line: int,
    order: str = "lex",
    reverse: bool = False,
    rng: random.Random | None = None,
) -> str:
    """Sort the line range by ``order``.

    ``order``: ``lex`` | ``lex_ci`` | ``integer`` | ``length`` |
    ``decimal_dot`` | ``decimal_comma`` | ``reverse`` | ``random``.
    ``reverse`` flips ascending/descending for the keyed orders.
    """
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    if start >= end:
        return text
    block = lines[start:end + 1]
    if order == "reverse":
        block = list(reversed(block))
    elif order == "random":
        r = rng or random
        r.shuffle(block)
    elif order == "lex":
        block = sorted(block, reverse=reverse)
    elif order == "lex_ci":
        block = sorted(block, key=str.lower, reverse=reverse)
    elif order == "integer":
        block = sorted(block, key=_integer_key, reverse=reverse)
    elif order == "length":
        block = sorted(block, key=len, reverse=reverse)
    elif order == "decimal_dot":
        block = sorted(block, key=lambda s: _decimal_key(s, "."), reverse=reverse)
    elif order == "decimal_comma":
        block = sorted(block, key=lambda s: _decimal_key(s, ","), reverse=reverse)
    else:
        block = sorted(block, key=str.lower, reverse=reverse)
    return _join(lines[:start] + block + lines[end + 1:])


# --------------------------------------------------------------- de-duplicate
def remove_consecutive_duplicates(text: str, start_line: int, end_line: int) -> str:
    """Remove duplicate adjacent lines (keeping one of each run)."""
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    out = lines[:start]
    prev: str | None = None
    for line in lines[start:end + 1]:
        if prev is None or line != prev:
            out.append(line)
        prev = line
    out.extend(lines[end + 1:])
    return _join(out)


def remove_any_duplicates(text: str, start_line: int, end_line: int) -> str:
    """Remove every duplicate line in the range (keeping the first occurrence)."""
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    seen: set[str] = set()
    kept: list[str] = []
    for line in lines[start:end + 1]:
        if line not in seen:
            seen.add(line)
            kept.append(line)
    return _join(lines[:start] + kept + lines[end + 1:])


# ------------------------------------------------------------------- blank lines
def remove_empty_lines(
    text: str, start_line: int, end_line: int, remove_blank: bool = True
) -> str:
    """Remove empty lines in the range.

    ``remove_blank=True`` also removes whitespace-only lines (mirrors N++
    ``IDM_EDIT_REMOVEEMPTYLINESWITHBLANK``); ``False`` removes only truly empty
    lines (``IDM_EDIT_REMOVEEMPTYLINES``).
    """
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    kept: list[str] = []
    for line in lines[start:end + 1]:
        if remove_blank:
            if line.strip() != "":
                kept.append(line)
        elif line != "":
            kept.append(line)
    return _join(lines[:start] + kept + lines[end + 1:])


def insert_blank_line(text: str, line: int, above: bool = True) -> str:
    """Insert an empty line above / below ``line``."""
    lines = _lines(text)
    line = max(0, min(int(line), len(lines) - 1))
    index = line if above else line + 1
    lines.insert(index, "")
    return _join(lines)


def extract_lines(text: str, line_numbers: list[int]) -> str:
    """The text of the given lines (ascending, 0-based), joined by newlines."""
    lines = _lines(text)
    wanted = sorted({i for i in line_numbers if 0 <= i < len(lines)})
    return _join([lines[i] for i in wanted])


def delete_lines(text: str, line_numbers: list[int]) -> str:
    """Remove the given 0-based lines from the text."""
    lines = _lines(text)
    drop = {i for i in line_numbers if 0 <= i < len(lines)}
    return _join([line for i, line in enumerate(lines) if i not in drop])


# ------------------------------------------------------------------ commenting
def comment_token(language: str) -> str:
    """Line-comment token for a language id (defaults to ``//``)."""
    return _COMMENT_TOKENS.get((language or "").lower(), DEFAULT_COMMENT_TOKEN)


def _is_commented(line: str, token: str) -> bool:
    return line.lstrip(" \t").startswith(token)


def toggle_line_comment(
    text: str, start_line: int, end_line: int, token: str
) -> str:
    """Toggle a line-comment prefix over the selected lines.

    Empty / whitespace-only lines are skipped.  If every non-empty line in the
    range is already commented the token (plus one following space) is removed;
    otherwise the token is added after each line's indentation.
    """
    lines = _lines(text)
    start, end = _clamp_range(lines, start_line, end_line)
    indices = [i for i in range(start, end + 1) if lines[i].strip() != ""]
    if not indices:
        return text
    all_commented = all(_is_commented(lines[i], token) for i in indices)
    for i in indices:
        line = lines[i]
        indent = line[: len(line) - len(line.lstrip(" \t"))]
        rest = line[len(indent):]
        if all_commented:
            if rest.startswith(token):
                stripped = rest[len(token):]
                if stripped.startswith(" "):
                    stripped = stripped[1:]
                lines[i] = indent + stripped
        elif not rest.startswith(token):
            lines[i] = indent + token + " " + rest
    return _join(lines)
