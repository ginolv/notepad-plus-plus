"""Unit tests for the LSP protocol layer (framing + types + text helpers)."""
from __future__ import annotations

from npp.core.lsp import (
    DiagnosticItem,
    Position,
    Range,
    RpcBuffer,
    TextEdit,
    apply_edits,
    apply_workspace_edit,
    encode_message,
    identifier_at,
    make_error,
    make_notification,
    make_request,
    make_response,
    offset_to_position,
    path_to_uri,
    position_to_offset,
    sort_diagnostics,
    uri_to_path,
    WorkspaceEdit,
)


def test_encode_decode_roundtrip() -> None:
    payload = make_request(1, "textDocument/hover", {"a": 1})
    messages = RpcBuffer().feed(encode_message(payload))
    assert len(messages) == 1
    assert messages[0]["id"] == 1
    assert messages[0]["method"] == "textDocument/hover"
    assert messages[0]["params"] == {"a": 1}


def test_buffer_partial_feed_accumulates() -> None:
    raw = encode_message(make_request(1, "x", {}))
    buffer = RpcBuffer()
    assert buffer.feed(raw[:10]) == []
    messages = buffer.feed(raw[10:])
    assert len(messages) == 1
    assert messages[0]["id"] == 1


def test_buffer_multiple_messages() -> None:
    stream = encode_message(make_request(1, "a")) + encode_message(make_notification("b"))
    messages = RpcBuffer().feed(stream)
    assert any(m.get("id") == 1 for m in messages)
    assert any(m.get("method") == "b" for m in messages)


def test_helpers_build_valid_shapes() -> None:
    assert make_response(3, {"ok": True})["id"] == 3
    err = make_error(4, -32601, "method not found")
    assert err["error"]["code"] == -32601


def test_offset_to_position() -> None:
    text = "a\nbc\ndef"
    assert offset_to_position(text, 0) == Position(0, 0)
    assert offset_to_position(text, 3) == Position(1, 1)
    assert offset_to_position(text, 8) == Position(2, 3)


def test_position_to_offset_roundtrip() -> None:
    text = "a\nbc\ndef\n"
    for offset in range(len(text)):
        pos = offset_to_position(text, offset)
        assert position_to_offset(text, pos) == offset


def test_identifier_at() -> None:
    text = "def hello_world():"
    assert identifier_at(text, 0, 6) == "hello_world"
    assert identifier_at(text, 0, 3) == "def"
    assert identifier_at(text, 0, 20) == ""


def test_apply_edits_descending() -> None:
    text = "one two one"
    edits = [
        TextEdit(Range(Position(0, 0), Position(0, 3)), "ONE"),
        TextEdit(Range(Position(0, 8), Position(0, 11)), "ONE"),
    ]
    assert apply_edits(text, edits) == "ONE two ONE"


def test_apply_workspace_edit() -> None:
    uri = "file:///tmp/x.py"
    edit = WorkspaceEdit({uri: [TextEdit(Range(Position(0, 0), Position(0, 1)), "y")]})
    assert apply_workspace_edit({uri: "x = 1"}, edit)[uri] == "y = 1"


def test_sort_diagnostics_by_severity_then_position() -> None:
    items = [
        DiagnosticItem(Range(Position(3, 0), Position(3, 1)), "info", "info"),
        DiagnosticItem(Range(Position(0, 0), Position(0, 1)), "err", "error"),
        DiagnosticItem(Range(Position(1, 0), Position(1, 1)), "warn", "warning"),
    ]
    ordered = sort_diagnostics(items)
    assert [d.severity for d in ordered] == ["error", "warning", "info"]


def test_path_uri_roundtrip() -> None:
    assert path_to_uri("/tmp/a.py") == "file:///tmp/a.py"
    assert uri_to_path("file:///tmp/a.py") == "/tmp/a.py"
