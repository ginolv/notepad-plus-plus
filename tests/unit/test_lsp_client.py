"""Unit tests for the LSP client (built-in engine + stdio transport)."""
from __future__ import annotations

import sys

import pytest

from npp.services.lsp_client import BuiltinLspEngine, LspTimeoutError, LspTransport, LanguageServerManager


# ---------------------------------------------------------------------------
# built-in engine
# ---------------------------------------------------------------------------

def test_completions_keywords_and_snippets() -> None:
    engine = BuiltinLspEngine()
    items = engine.completions("python", "de", 0, 2)
    labels = [i.label for i in items]
    assert "def" in labels
    # snippets appear when the prefix is empty (they do not start with 'de')
    all_items = engine.completions("python", "", 0, 0)
    assert any(i.kind == "snippet" for i in all_items)


def test_completions_include_symbols() -> None:
    engine = BuiltinLspEngine()
    items = engine.completions("python", "def myfunc():\n    myf", 1, 3)
    assert any(i.label == "myfunc" and i.kind == "function" for i in items)


def test_completions_limited() -> None:
    engine = BuiltinLspEngine()
    items = engine.completions("python", "", 0, 0, limit=10)
    assert len(items) <= 10


def test_hover_on_symbol() -> None:
    engine = BuiltinLspEngine()
    info = engine.hover("python", "def main():\n    return 1\n", 0, 4)
    assert info is not None
    assert "main" in info.contents
    assert "function" in info.contents


def test_hover_on_unknown_returns_none() -> None:
    engine = BuiltinLspEngine()
    assert engine.hover("python", "x = 1\n", 0, 8) is None


def test_definition_location() -> None:
    engine = BuiltinLspEngine()
    text = "def main():\n    return 1\n\nmain()\n"
    loc = engine.definition("python", text, 3, 1, uri="file:///x.py")
    assert loc is not None
    assert loc.uri == "file:///x.py"
    assert loc.range.start.line == 0


def test_references_whole_word() -> None:
    engine = BuiltinLspEngine()
    text = "cat scatter cat\n"
    assert len(engine.references("python", text, 0, 1)) == 2


def test_rename_returns_edits() -> None:
    engine = BuiltinLspEngine()
    text = "count = 1\nprint(count)\n"
    edit = engine.rename("python", text, 0, 0, "total", uri="file:///x.py")
    assert len(edit.changes["file:///x.py"]) == 2


def test_rename_noop_for_same_name() -> None:
    engine = BuiltinLspEngine()
    assert engine.rename("python", "a = 1\n", 0, 0, "a").changes == {}


def test_symbols_outline() -> None:
    engine = BuiltinLspEngine()
    symbols = engine.symbols("python", "class A:\n    def m(self):\n        pass\n")
    assert any(s.name == "A" and s.kind == "class" for s in symbols)
    assert any(s.name == "m" and s.kind == "function" for s in symbols)


def test_code_actions_pretty_json() -> None:
    engine = BuiltinLspEngine()
    text = '{"a":1,"b":[1,2]}\n'
    actions = engine.code_actions("json", text, 0, 0)
    assert any(a.title == "Pretty print JSON" for a in actions)
    pretty = engine.apply_action(actions[0], text)
    assert '"a": 1' in pretty and "  " in pretty


def test_code_actions_invalid_json_no_mechanical_fix() -> None:
    engine = BuiltinLspEngine()
    assert engine.code_actions("json", '{"a":1,}\n', 0, 0) == []


def test_code_actions_trailing_whitespace() -> None:
    engine = BuiltinLspEngine()
    actions = engine.code_actions("python", "x = 1   \n", 0, 0)
    assert any(a.title == "Remove trailing whitespace" for a in actions)
    assert engine.apply_action(actions[0], "x = 1   \n") == "x = 1\n"


# ---------------------------------------------------------------------------
# routing manager
# ---------------------------------------------------------------------------

def test_manager_routes_to_builtin_by_default() -> None:
    manager = LanguageServerManager()
    assert manager.uses_external("python") is False
    assert manager.diagnostics("python", "x = 1   \n")
    assert manager.completions("python", "de", 0, 2)
    assert manager.hover("python", "def f():\n    pass\n", 0, 4) is not None


def test_manager_server_registration() -> None:
    manager = LanguageServerManager()
    manager.register_server("python", "pylsp", ("-v",))
    assert manager.uses_external("python") is True
    assert manager.configured_servers()["python"] == ("pylsp", ("-v",))


# ---------------------------------------------------------------------------
# stdio transport against a fake JSON-RPC server
# ---------------------------------------------------------------------------

_FAKE_SERVER = r'''
import json, sys

def read_frame():
    header = b""
    while b"\r\n\r\n" not in header:
        c = sys.stdin.buffer.read(1)
        if not c:
            return None
        header += c
    head, rest = header.split(b"\r\n\r\n", 1)
    length = 0
    for line in head.split(b"\r\n"):
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
    body = rest
    while len(body) < length:
        chunk = sys.stdin.buffer.read(length - len(body))
        if not chunk:
            break
        body += chunk
    try:
        return json.loads(body[:length].decode("utf-8"))
    except Exception:
        return None

def write_frame(msg):
    body = json.dumps(msg).encode("utf-8")
    sys.stdout.buffer.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
    sys.stdout.buffer.flush()

while True:
    msg = read_frame()
    if msg is None:
        break
    if "id" not in msg:
        continue  # notification: no response
    method = msg.get("method")
    if method == "initialize":
        write_frame({"jsonrpc": "2.0", "id": msg["id"], "result": {"capabilities": {"x": 1}}})
    elif method == "shutdown":
        write_frame({"jsonrpc": "2.0", "id": msg["id"], "result": None})
        break
    else:
        write_frame({"jsonrpc": "2.0", "id": msg["id"], "result": {"echo": True}})
'''


@pytest.fixture
def fake_server(tmp_path):
    script = tmp_path / "fake_lsp.py"
    script.write_text(_FAKE_SERVER, encoding="utf-8")
    return str(script)


def test_transport_request_roundtrip(fake_server) -> None:
    transport = LspTransport()
    transport.start(sys.executable, [fake_server])
    try:
        result = transport.request("initialize", {})
        assert result["capabilities"]["x"] == 1
        assert transport.request("textDocument/definition", {})["echo"] is True
    finally:
        transport.stop()


def test_transport_notification_does_not_block(fake_server) -> None:
    transport = LspTransport()
    transport.start(sys.executable, [fake_server])
    try:
        transport.notify("initialized", {})
        result = transport.request("shutdown", {})
        assert result is not None
    finally:
        transport.stop()


def test_transport_times_out(tmp_path) -> None:
    silent = tmp_path / "silent.py"
    silent.write_text("import sys\nwhile True:\n    sys.stdin.buffer.read(1)\n", encoding="utf-8")
    transport = LspTransport()
    transport.start(sys.executable, [str(silent)])
    try:
        with pytest.raises(LspTimeoutError):
            transport.request("never", {}, timeout_ms=300)
    finally:
        transport.stop()
