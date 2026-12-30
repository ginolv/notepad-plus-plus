"""LSP wire protocol types and JSON-RPC framing (core, platform-agnostic).

This module is the protocol half of the M4 language services:

* typed result models (positions, ranges, locations, diagnostics, completions,
  hovers, symbols, code actions) -- plain dataclasses so they are trivially
  unit-testable and serializable,
* Content-Length framed JSON-RPC 2.0 encoding/decoding (:class:`RpcBuffer`
  decodes an arbitrary byte stream incrementally),
* small pure text helpers shared by the symbol index and the built-in engine
  (:func:`offset_to_position`, :func:`identifier_at`, ...).

Nothing in this module touches Qt, the filesystem, or a process, so it can be
exercised headlessly.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

#: severity ordering used when sorting diagnostics for display.
SEVERITY_ORDER: dict[str, int] = {"error": 0, "warning": 1, "info": 2, "hint": 3}


# ---------------------------------------------------------------------------
# JSON-RPC framing
# ---------------------------------------------------------------------------

class RpcError(Exception):
    """A JSON-RPC error object returned by a server."""

    def __init__(self, code: int, message: str, data: object = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


class RpcBuffer:
    """Incrementally decodes Content-Length framed JSON-RPC messages.

    ``feed()`` may be called with any chunk size and returns the messages that
    have become complete, retaining the partial remainder internally.
    """

    def __init__(self) -> None:
        self._buf = b""

    def feed(self, data: bytes) -> list[dict]:
        self._buf += data
        messages: list[dict] = []
        while True:
            header_end = self._buf.find(b"\r\n\r\n")
            if header_end == -1:
                if not self._buf:
                    break
                # tolerate a single LF-separated header (non-spec servers)
                if b"\n" not in self._buf[:64]:
                    break
                header_end = self._buf.find(b"\n\n")
                if header_end == -1:
                    break
                body_off = header_end + 2
                delim_len = 2
            else:
                body_off = header_end + 4
                delim_len = 4

            content_length = 0
            for line in self._buf[:header_end].decode("latin-1").splitlines():
                if line.lower().startswith("content-length:"):
                    try:
                        content_length = int(line.split(":", 1)[1].strip())
                    except ValueError:
                        content_length = 0
                    break
            if content_length <= 0:
                # malformed header: drop the header and resync
                self._buf = self._buf[body_off:]
                continue
            if len(self._buf) < body_off + content_length:
                break  # body not yet complete

            raw = self._buf[body_off : body_off + content_length]
            self._buf = self._buf[body_off + content_length :]
            try:
                messages.append(json.loads(raw.decode("utf-8")))
            except (ValueError, UnicodeDecodeError):
                messages.append({"error": {"code": -32700, "message": "parse error"}})
        return messages


def encode_message(payload: dict) -> bytes:
    """Encode ``payload`` as a Content-Length framed JSON-RPC message."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


def make_request(message_id: int, method: str, params: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "method": method, "params": params or {}}


def make_notification(method: str, params: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "method": method, "params": params or {}}


def make_response(message_id: int, result: object = None) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "result": result if result is not None else {}}


def make_error(message_id: int, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


# ---------------------------------------------------------------------------
# LSP result models
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Position:
    """A 0-based position inside a document."""

    line: int
    character: int


@dataclass(frozen=True)
class Range:
    start: Position
    end: Position


@dataclass(frozen=True)
class Location:
    """A position in a document, identified by a URI (``file:///...``)."""

    uri: str
    range: Range


@dataclass(frozen=True)
class TextEdit:
    range: Range
    new_text: str


@dataclass(frozen=True)
class DiagnosticItem:
    range: Range
    message: str
    severity: str = "warning"  # error | warning | info | hint
    source: str = "builtin"
    code: str = ""


@dataclass(frozen=True)
class CompletionItem:
    label: str
    kind: str = "text"  # text | keyword | function | class | variable | snippet
    detail: str = ""
    insert_text: str = ""
    snippet: str = ""  # populated when kind == 'snippet'

    def insertion(self) -> str:
        """Text to insert, falling back to the label."""
        return self.insert_text or self.label


@dataclass(frozen=True)
class HoverInfo:
    contents: str
    range: Range | None = None


@dataclass(frozen=True)
class SymbolInfo:
    name: str
    kind: str  # function | class | method | variable | constant | constructor
    range: Range
    selection_range: Range | None = None
    container: str = ""


@dataclass(frozen=True)
class CodeAction:
    title: str
    kind: str = "quickfix"  # quickfix | refactor | source
    edits: list[TextEdit] = field(default_factory=list)
    command: str = ""


@dataclass(frozen=True)
class WorkspaceEdit:
    """Rename / code action result: a map of ``uri -> edits``."""

    changes: dict[str, list[TextEdit]] = field(default_factory=dict)


def sort_diagnostics(items: list[DiagnosticItem]) -> list[DiagnosticItem]:
    """Sort diagnostics by severity, then document order."""
    return sorted(items, key=lambda d: (SEVERITY_ORDER.get(d.severity, 9), d.range.start.line, d.range.start.character))


# ---------------------------------------------------------------------------
# Pure text helpers
# ---------------------------------------------------------------------------

def identifier_at(text: str, line: int, col: int) -> str:
    """Return the identifier under ``text[line][col]`` (may be empty)."""
    try:
        line_text = text.split("\n", -1)[line]
    except IndexError:
        return ""
    start = min(max(col, 0), len(line_text))
    end = start
    while start > 0 and (line_text[start - 1].isalnum() or line_text[start - 1] in "_$"):
        start -= 1
    while end < len(line_text) and (line_text[end].isalnum() or line_text[end] in "_$"):
        end += 1
    if start == end:
        return ""
    return line_text[start:end]


def offset_to_position(text: str, offset: int) -> Position:
    """Convert a document offset to a 0-based ``(line, character)``."""
    before = text[: max(0, min(len(text), offset))]
    line = before.count("\n")
    character = offset - (before.rfind("\n") + 1)
    return Position(line, character)


def position_to_offset(text: str, position: Position) -> int:
    """Convert a 0-based ``(line, character)`` to a document offset."""
    lines = text.split("\n", -1)
    if position.line >= len(lines):
        return len(text)
    # sum of all preceding full lines + their separators
    offset = sum(len(line) + 1 for line in lines[: position.line])
    return min(len(text), offset + min(position.character, len(lines[position.line])))


def line_of(text: str, line: int) -> str:
    """Return ``text.splitlines()`` element ``line`` (empty when out of range)."""
    if 0 <= line < len(text.split("\n", -1)):
        return text.split("\n", -1)[line]
    return ""


def path_to_uri(path: str) -> str:
    """Convert a filesystem path to an LSP ``file://`` URI (POSIX form)."""
    import os

    absolute = os.path.abspath(path).replace(os.sep, "/")
    if not absolute.startswith("/"):
        absolute = "/" + absolute
    return "file://" + absolute


def uri_to_path(uri: str) -> str:
    """Inverse of :func:`path_to_uri` (POSIX paths; best effort elsewhere)."""
    import os

    path = uri.split("://", 1)[1] if "://" in uri else uri
    return path.replace("/", os.sep)


def apply_edits(text: str, edits: list[TextEdit]) -> str:
    """Apply ``edits`` (sorted by descending offset) to ``text``."""
    result = text
    for edit in sorted(edits, key=lambda e: position_to_offset(text, e.range.start), reverse=True):
        begin = position_to_offset(text, edit.range.start)
        end = position_to_offset(text, edit.range.end)
        result = result[:begin] + edit.new_text + result[end:]
    return result


def apply_workspace_edit(text_by_uri: dict[str, str], edit: WorkspaceEdit) -> dict[str, str]:
    """Apply a :class:`WorkspaceEdit` to a mapping of ``uri -> text``."""
    changed = dict(text_by_uri)
    for uri, edits in edit.changes.items():
        if uri in changed:
            changed[uri] = apply_edits(changed[uri], edits)
    return changed
