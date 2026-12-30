"""Snippet engine (core, platform-agnostic).

Port of the C++ snippet engine with tab stops and variable expansion.

Snippet syntax (VS Code / Notepad++ compatible):
    ``$1`` ``$2`` ... ``$9``   tab stops (zero-width)
    ``${1:default}``           tab stop whose placeholder text is selected
    ``$0``                     final cursor position
    ``${VAR}`` / ``$VAR``      variable expansion (see :func:`expand_variables`)
    ``\\$``                    literal dollar sign
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime

_DIGIT = re.compile(r"^\d$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class TabStop:
    index: int
    start: int
    end: int


@dataclass(frozen=True)
class Snippet:
    text: str
    tab_stops: list[TabStop]  # sorted by (index, start)
    final_cursor: int = -1


#: Built-in snippet templates (VS Code / Notepad++ compatible syntax).
BUILTIN_SNIPPETS: dict[str, str] = {
    "if": "if ${1:condition}:\n    $0",
    "for": "for ${1:item} in ${2:items}:\n    $0",
    "while": "while ${1:condition}:\n    $0",
    "func": "def ${1:name}(${2:args}):\n    $0",
    "class": "class ${1:Name}:\n    def __init__(self, ${2:self}):\n        $0",
    "try": "try:\n    $1\nexcept ${2:Exception} as ${3:e}:\n    $0",
    "main": "if __name__ == '__main__':\n    $0",
    "log": "console.log(${1:value});",
}


def expand_variables(raw: str, variables: dict[str, str] | None = None) -> str:
    """Expand ``${VAR}`` / ``$VAR`` tokens using the supplied variables."""
    vars_ = variables or {}
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n and raw[i + 1] == "$":
            out.append("$")
            i += 2
            continue
        if ch == "$" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt == "{":
                close = raw.find("}", i + 2)
                if close != -1:
                    name = raw[i + 2 : close]
                    out.append(vars_.get(name, name))
                    i = close + 1
                    continue
            elif nxt == "$":
                out.append("$")
                i += 2
                continue
            elif nxt.isalpha() or nxt == "_":
                j = i + 1
                while j < n and (raw[j].isalnum() or raw[j] == "_"):
                    j += 1
                name = raw[i + 1 : j]
                out.append(vars_.get(name, name))
                i = j
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def default_variables(
    filename: str | None = None,
    selected_text: str = "",
    clipboard: str = "",
    tab_size: int = 4,
    line_number: int = 1,
) -> dict[str, str]:
    """Populate the standard snippet variables."""
    now = datetime.now()
    base = os.path.splitext(os.path.basename(filename or ""))[0]
    directory = os.path.dirname(os.path.abspath(filename)) if filename else ""
    return {
        "TM_FILENAME": os.path.basename(filename or ""),
        "TM_FILENAME_BASE": base,
        "TM_FILEPATH": filename or "",
        "TM_DIRECTORY": directory,
        "TM_SELECTED_TEXT": selected_text,
        "CLIPBOARD": clipboard,
        "TM_LINE_NUMBER": str(line_number),
        "TM_CURRENT_LINE": "",
        "TM_LINE_INDEX": "0",
        "TM_TAB_SIZE": str(tab_size),
        "CURRENT_YEAR": str(now.year),
        "CURRENT_MONTH": f"{now.month:02d}",
        "CURRENT_DATE": f"{now.day:02d}",
        "CURRENT_TIME": now.strftime("%H:%M:%S"),
        "CURRENT_TIMESTAMP": now.strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_snippet(raw: str, variables: dict[str, str] | None = None) -> Snippet:
    """Parse a snippet string into text + tab stops + final cursor.

    Variable expansion happens inline so tab-stop offsets remain correct.
    """
    vars_ = variables or {}
    out: list[str] = []
    stops: list[TabStop] = []
    final_cursor = -1

    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n and raw[i + 1] == "$":
            out.append("$")
            i += 2
            continue
        if ch == "$" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt == "{":
                close = raw.find("}", i + 2)
                if close != -1:
                    inner = raw[i + 2 : close]
                    m = re.fullmatch(r"(\d+)(?::(.*))?", inner, re.S)
                    if m:
                        index = int(m.group(1))
                        default = m.group(2) or ""
                        expanded_default = expand_variables(default, vars_)
                        start = len("".join(out))
                        out.append(expanded_default)
                        end = len("".join(out))
                        if index == 0:
                            final_cursor = start
                        else:
                            stops.append(TabStop(index, start, end))
                    else:
                        out.append(vars_.get(inner, inner))
                    i = close + 1
                    continue
            elif nxt == "$":
                out.append("$")
                i += 2
                continue
            elif nxt.isdigit():
                index = int(nxt)
                pos = len("".join(out))
                if index == 0:
                    final_cursor = pos
                else:
                    stops.append(TabStop(index, pos, pos))
                i += 2
                continue
            elif nxt.isalpha() or nxt == "_":
                j = i + 1
                while j < n and (raw[j].isalnum() or raw[j] == "_"):
                    j += 1
                name = raw[i + 1 : j]
                out.append(vars_.get(name, name))
                i = j
                continue
        out.append(ch)
        i += 1

    text = "".join(out)
    stops.sort(key=lambda s: (s.index, s.start))
    return Snippet(text, stops, final_cursor)


def snippet_session_state(snippet: Snippet, current_stop: int = 0) -> dict:
    """Serialize the active snippet session (for editor integration)."""
    return {
        "text": snippet.text,
        "tab_stops": [{"index": s.index, "start": s.start, "end": s.end} for s in snippet.tab_stops],
        "final_cursor": snippet.final_cursor,
        "current_stop": current_stop,
    }
