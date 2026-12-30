"""GDB/MI protocol helpers (core, platform-agnostic).

Mirrors the C++ ``EscapeForGdbMiQuoted`` / ``SendDebugMiCommand`` framing and
the regex-based extraction used in ``RefreshDebugWatchValues`` /
``CollectDebuggerVariables`` (see ``MainWindow.cpp``).  No I/O here -- the
transport lives in ``npp.services.debugger``.

MI result line::

    <token>^<result-class>[,<variable>=<value>...]

where ``<result-class>`` is one of ``done`` / ``running`` / ``connected`` /
``error`` / ``exit`` and a ``<value>`` is a const, ``"quoted"`` string, ``[...]``
list, or ``{...}`` tuple.
"""
from __future__ import annotations

import re

#: token prefixes that indicate a failure result class.
_ERROR_CLASSES = frozenset({"error"})

_QUOTED_RE = re.compile(r'value="((?:[^"\\]|\\.)*)"')
_MSG_RE = re.compile(r'msg="((?:[^"\\]|\\.)*)"')
_NAME_VALUE_RE = re.compile(r'name="([^"]+)"[^\n]*?value="((?:[^"\\]|\\.)*)"')


def escape_mi_quoted(text: str) -> str:
    """Escape ``\\`` and ``"`` for a quoted GDB/MI argument."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def format_mi_command(token: int, command: str) -> bytes:
    """Frame one request as ``<token><command>\\n`` (UTF-8 bytes)."""
    return f"{token}{command}\n".encode("utf-8")


def is_result_line(line: str, token: int) -> bool:
    """True when ``line`` is the response to the request with ``token``."""
    return line.lstrip().startswith(f"{token}^")


def is_error_class(result_class: str) -> bool:
    return result_class in _ERROR_CLASSES


# ---------------------------------------------------------------------------
# structured parsing
# ---------------------------------------------------------------------------

def _split_top_level(text: str, sep: str) -> list[str]:
    """Split ``text`` on ``sep`` at bracket depth zero (respects quotes)."""
    parts: list[str] = []
    start = 0
    depth = 0
    in_quote = False
    i = 0
    while i < len(text):
        c = text[i]
        if in_quote:
            if c == "\\":
                i += 1
            elif c == '"':
                in_quote = False
        else:
            if c == '"':
                in_quote = True
            elif c in "[{(":
                depth += 1
            elif c in "]})":
                depth -= 1
            elif c == sep and depth == 0:
                parts.append(text[start:i])
                start = i + 1
        i += 1
    parts.append(text[start:])
    return parts


def _parse_mi_value(text: str):
    """Parse one GDB/MI value (const / quoted / list / tuple)."""
    text = text.strip()
    if not text:
        return None
    if text.startswith('"'):
        return _parse_quoted(text)
    if text.startswith("["):
        inner = text[1:-1] if text.endswith("]") else text[1:]
        return [_parse_mi_value(x) for x in _split_top_level(inner, ",") if x.strip()]
    if text.startswith("{"):
        inner = text[1:-1] if text.endswith("}") else text[1:]
        return parse_mi_results(inner)
    return text


def _parse_quoted(text: str) -> str:
    """Unescape a GDB/MI quoted string (``\\n`` / ``\\t`` / ``\\\\`` / ``\\"``)."""
    out: list[str] = []
    i = 1
    n = len(text)
    escapes = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "0": "\0"}
    while i < n:
        c = text[i]
        if c == '"':
            break
        if c == "\\" and i + 1 < n:
            nxt = text[i + 1]
            out.append(escapes.get(nxt, nxt))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def parse_mi_results(text: str) -> dict:
    """Parse a ``key=value,...`` tail into a dict (nested values supported)."""
    results: dict = {}
    for part in _split_top_level(text, ","):
        if not part.strip():
            continue
        if "=" in part:
            key, value = part.split("=", 1)
            results[key.strip()] = _parse_mi_value(value)
        else:
            results[part.strip()] = None
    return results


def parse_mi_result(line: str) -> tuple[str, dict] | None:
    """Parse a single ``<token>^<class>[,results]`` line.

    Returns ``(result_class, results_dict)`` or ``None`` if the line is not a
    token-prefixed result (e.g. an async ``*stopped`` or ``=event`` record).
    """
    match = re.match(r"^\s*(\d+)\^([a-zA-Z]+)(?:,(.*))?$", line.strip())
    if not match:
        return None
    result_class = match.group(2)
    results = parse_mi_results(match.group(3) or "")
    return result_class, results


def parse_async_record(line: str) -> tuple[str, dict] | None:
    """Parse an async record: ``*stopped,reason="x",...`` / ``=thread-created,...``.

    Returns ``(record_kind, results_dict)`` where ``record_kind`` is the token
    (``*stopped``, ``=thread-created`` ...).  ``None`` if not an async record.
    """
    match = re.match(r"^\s*([*=@]\w+)(?:,(.*))?$", line.strip())
    if not match:
        return None
    return match.group(1), parse_mi_results(match.group(2) or "")


# ---------------------------------------------------------------------------
# C++-style extraction (scans arbitrary response text)
# ---------------------------------------------------------------------------

def extract_quoted_value(text: str) -> str | None:
    """First ``value="..."`` anywhere in ``text`` (watch values)."""
    match = _QUOTED_RE.search(text)
    return match.group(1) if match else None


def extract_error_message(text: str) -> str | None:
    """First ``msg="..."`` anywhere in ``text`` (MI error payloads)."""
    match = _MSG_RE.search(text)
    return match.group(1) if match else None


def parse_stack_variables(response: str, limit: int = 256) -> list[tuple[str, str]]:
    """``-stack-list-variables`` -> ``[(name, value)]``.

    Prefers the structured ``variables=[{name=..,value=..}...]`` result; falls
    back to the C++ ``name="..." value="..."`` regex over raw text.
    """
    for line in response.splitlines():
        parsed = parse_mi_result(line)
        if parsed is None:
            continue
        result_class, results = parsed
        if is_error_class(result_class):
            return []
        variables = results.get("variables")
        if isinstance(variables, list):
            out: list[tuple[str, str]] = []
            for item in variables:
                if isinstance(item, dict) and "name" in item:
                    out.append((str(item.get("name", "")), str(item.get("value", ""))))
            return out[:limit]
    # regex fallback
    out = []
    for match in _NAME_VALUE_RE.finditer(response):
        out.append((match.group(1), match.group(2)))
        if len(out) >= limit:
            break
    return out


def parse_breakpoint_hit(response: str) -> tuple[str, int] | None:
    """Best-effort ``(file, line)`` from a ``*stopped`` breakpoint record.

    The async stop record is not token-prefixed, so it usually arrives after
    the ``^running`` result line; callers should pass the whole accumulated
    buffer and tolerate ``None`` when the stop has not been observed yet.
    """
    stop = re.search(
        r'\*stopped,.*?bkpt=\{.*?file="([^"]*)".*?line="(\d+)"', response
    )
    if stop:
        return stop.group(1), int(stop.group(2))
    return None


def parse_stop_reason(response: str) -> str | None:
    """``reason="..."`` from a ``*stopped`` record, if present."""
    stop = re.search(r"\*stopped,.*?reason=\"([^\"]+)\"", response)
    return stop.group(1) if stop else None
