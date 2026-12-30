"""LSP client service (services).

Two cooperating pieces:

* :class:`LspTransport` -- a stdio JSON-RPC client that spawns an external LSP
  server process and performs synchronous request/response with a timeout. It is
  process-injectable so tests can drive it against a fake server without any LSP
  installed.
* :class:`BuiltinLspEngine` -- an offline fallback that answers the M4 feature
  set (diagnostics, completion incl. snippets, hover, definition, symbols,
  references, rename, code actions) using the symbol index and diagnostics
  engine, so the editor is useful even with no external server present.

:class:`LanguageServerManager` routes a request to an external server when one
is registered for the language, otherwise to the built-in engine.
"""
from __future__ import annotations

import os
import select
import subprocess
import time
from typing import Callable, Sequence

from ..core.lsp import (
    CodeAction,
    CompletionItem,
    DiagnosticItem,
    HoverInfo,
    Location,
    Position,
    Range,
    RpcBuffer,
    RpcError,
    TextEdit,
    WorkspaceEdit,
    apply_edits,
    encode_message,
    identifier_at,
    line_of,
    make_notification,
    make_request,
    offset_to_position,
)
from ..core.snippet import BUILTIN_SNIPPETS
from ..core.symbols import all_occurrences, build_symbols, definition_at, find_symbol
from .diagnostics import diagnose


def _pretty_json(text: str) -> str | None:
    """Return ``text`` pretty-printed if it parses as JSON, else ``None``."""
    import json

    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return None
    return json.dumps(obj, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# stdio JSON-RPC transport
# ---------------------------------------------------------------------------

class LspTimeoutError(RpcError):
    def __init__(self, method: str) -> None:
        super().__init__(-32000, f"LSP request '{method}' timed out")


def _default_spawn(command: str, args: Sequence[str], cwd: str | None, env: dict | None):
    """Spawn a subprocess with binary stdin/stdout pipes (default factory)."""
    return subprocess.Popen(
        [command, *args],
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


class LspTransport:
    """Synchronous stdio JSON-RPC client for a single LSP server process."""

    def __init__(self, process_factory: Callable | None = None) -> None:
        self._factory = process_factory or _default_spawn
        self._proc = None
        self._buffer = RpcBuffer()
        self._next_id = 0
        self._notifications: list[dict] = []

    # -- lifecycle ----------------------------------------------------------
    def start(self, command: str, args: Sequence[str] = (), cwd: str | None = None,
              env: dict | None = None) -> None:
        self._proc = self._factory(command, args, cwd, env)
        self._buffer = RpcBuffer()
        self._next_id = 0

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self) -> None:
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            try:
                self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self._proc = None

    # -- messaging ----------------------------------------------------------
    def notify(self, method: str, params: dict | None = None) -> None:
        self._write(make_notification(method, params))

    def request(self, method: str, params: dict | None = None, timeout_ms: int = 5000) -> dict:
        self._next_id += 1
        message_id = self._next_id
        self._write(make_request(message_id, method, params))
        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            for message in self._drain(deadline - time.monotonic()):
                if message.get("id") == message_id:
                    if "error" in message:
                        err = message["error"]
                        raise RpcError(err.get("code", -1), err.get("message", "LSP error"), err.get("data"))
                    return message.get("result") or {}
                if "method" in message and "id" not in message:
                    self._notifications.append(message)
        raise LspTimeoutError(method)

    # -- internals ----------------------------------------------------------
    def _write(self, message: dict) -> None:
        if self._proc is None or self._proc.stdin is None:
            raise RpcError(-32001, "LSP transport not started")
        self._proc.stdin.write(encode_message(message))
        self._proc.stdin.flush()

    def _drain(self, timeout: float) -> list[dict]:
        messages = self._buffer.feed(self._read(timeout))
        return messages

    def _read(self, timeout: float) -> bytes:
        if self._proc is None or self._proc.stdout is None:
            return b""
        try:
            ready, _, _ = select.select([self._proc.stdout], [], [], max(0.0, timeout))
        except (OSError, ValueError):
            return b""
        if not ready:
            return b""
        chunk = self._proc.stdout.read1(4096)
        return chunk or b""


# ---------------------------------------------------------------------------
# built-in offline engine
# ---------------------------------------------------------------------------

#: keyword lists per language id (completion source).
_KEYWORDS: dict[str, list[str]] = {
    "python": ["and", "as", "assert", "async", "await", "break", "class", "continue", "def",
               "del", "elif", "else", "except", "finally", "for", "from", "global", "if",
               "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise",
               "return", "try", "while", "with", "yield", "True", "False", "None"],
    "javascript": ["async", "await", "break", "case", "catch", "class", "const", "continue",
                   "default", "delete", "do", "else", "export", "extends", "finally", "for",
                   "function", "if", "import", "in", "instanceof", "let", "new", "of",
                   "return", "static", "switch", "this", "throw", "try", "typeof", "var",
                   "while", "yield", "null", "undefined", "true", "false"],
    "typescript": ["interface", "type", "enum", "namespace", "readonly", "implements", "public",
                   "private", "protected", "as", "keyof", "infer", "abstract", "declare",
                   "async", "await", "class", "const", "export", "extends", "function", "import",
                   "let", "new", "return", "static", "switch", "throw", "try", "type", "var",
                   "null", "undefined", "true", "false"],
    "cpp": ["auto", "bool", "break", "case", "catch", "char", "class", "const", "constexpr",
            "continue", "default", "delete", "do", "double", "else", "enum", "explicit",
            "extern", "float", "for", "friend", "if", "inline", "int", "long", "namespace",
            "new", "nullptr", "operator", "private", "protected", "public", "return", "short",
            "sizeof", "static", "struct", "switch", "template", "this", "throw", "try",
            "typedef", "typename", "union", "unsigned", "using", "virtual", "void", "volatile",
            "while", "true", "false"],
    "java": ["abstract", "boolean", "break", "byte", "case", "catch", "char", "class", "const",
             "continue", "default", "do", "double", "else", "enum", "extends", "final",
             "finally", "float", "for", "if", "implements", "import", "instanceof", "int",
             "interface", "long", "native", "new", "package", "private", "protected", "public",
             "return", "short", "static", "strictfp", "super", "switch", "synchronized", "this",
             "throw", "throws", "transient", "try", "void", "volatile", "while", "true", "false"],
    "bash": ["if", "then", "else", "elif", "fi", "for", "in", "do", "done", "while", "until",
             "case", "esac", "function", "return", "exit", "local", "export", "echo", "source",
             "break", "continue"],
    "shell": ["if", "then", "else", "elif", "fi", "for", "in", "do", "done", "while", "until",
              "case", "esac", "function", "return", "exit", "local", "export", "echo", "source",
              "break", "continue"],
    "sql": ["SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE", "SET", "DELETE",
            "CREATE", "TABLE", "DROP", "ALTER", "JOIN", "LEFT", "RIGHT", "INNER", "OUTER",
            "ON", "GROUP", "BY", "ORDER", "HAVING", "LIMIT", "OFFSET", "UNION", "ALL",
            "DISTINCT", "AS", "AND", "OR", "NOT", "NULL", "IS", "IN", "EXISTS", "BETWEEN",
            "LIKE", "ASC", "DESC", "COUNT", "SUM", "AVG", "MIN", "MAX"],
}

#: priority used to order completion items by kind.
_KIND_PRIORITY = {"function": 0, "class": 1, "method": 1, "keyword": 2, "snippet": 3,
                  "variable": 4, "constant": 4, "text": 5}


class BuiltinLspEngine:
    """Offline language engine answering the M4 feature set."""

    def __init__(self, snippets: dict[str, str] | None = None) -> None:
        self._snippets = dict(BUILTIN_SNIPPETS) if snippets is None else snippets

    # -- requests -----------------------------------------------------------
    def diagnostics(self, language: str, text: str) -> list[DiagnosticItem]:
        return diagnose(language, text)

    def symbols(self, language: str, text: str) -> list[dict]:
        """Document outline as LSP ``DocumentSymbol[]``-shaped dicts."""
        from ..core.lsp import SymbolInfo

        return [
            SymbolInfo(
                s.name, s.kind, s.range,
                selection_range=s.range, container=_container(text, language, s),
            )
            for s in build_symbols(text, language)
        ]

    def hover(self, language: str, text: str, line: int, col: int,
              uri: str = "") -> HoverInfo | None:
        name = identifier_at(text, line, col)
        if not name:
            return None
        symbol = find_symbol(text, language, name)
        if symbol is not None:
            container = _container(text, language, symbol)
            prefix = f"{symbol.kind} " if symbol.kind != "target" else ""
            contents = f"{prefix}**{name}**"
            if container:
                contents += f" (in {container})"
            contents += f"\nline {symbol.line + 1}"
            return HoverInfo(contents, symbol.range)
        low = (language or "").lower()
        if name.lower() in {k.lower() for k in _KEYWORDS.get(low, [])}:
            return HoverInfo(f"**{name}**\n`{language}` keyword")
        return None

    def definition(self, language: str, text: str, line: int, col: int,
                   uri: str = "") -> Location | None:
        symbol = definition_at(text, language, line, col)
        if symbol is None:
            return None
        return Location(uri, symbol.range)

    def references(self, language: str, text: str, line: int, col: int) -> list[Range]:
        return all_occurrences(text, language, line, col)

    def completions(self, language: str, text: str, line: int, col: int,
                    limit: int = 60) -> list[CompletionItem]:
        prefix = identifier_at(text, line, col).lower()
        low = (language or "").lower()

        items: list[CompletionItem] = []
        for keyword in _KEYWORDS.get(low, []):
            if not prefix or keyword.lower().startswith(prefix):
                items.append(CompletionItem(keyword, "keyword", detail=f"{language} keyword"))

        for symbol in build_symbols(text, language):
            if not prefix or symbol.name.lower().startswith(prefix):
                kind = symbol.kind if symbol.kind in ("function", "class", "variable", "constant", "method") else "variable"
                items.append(CompletionItem(symbol.name, kind, detail=f"{symbol.kind} (line {symbol.line + 1})"))

        for name, body in self._snippets.items():
            if not prefix or name.startswith(prefix):
                items.append(CompletionItem(name, "snippet", detail="snippet", snippet=body))

        items.sort(key=lambda it: (_KIND_PRIORITY.get(it.kind, 9), it.label.lower()))
        return items[:limit]

    def rename(self, language: str, text: str, line: int, col: int, new_name: str,
               uri: str = "") -> WorkspaceEdit:
        if not new_name or new_name == identifier_at(text, line, col):
            return WorkspaceEdit()
        ranges = all_occurrences(text, language, line, col)
        edits = [TextEdit(r, new_name) for r in ranges]
        return WorkspaceEdit({uri: edits})

    def code_actions(self, language: str, text: str, line: int, col: int,
                     diagnostics: list[DiagnosticItem] | None = None,
                     uri: str = "") -> list[CodeAction]:
        items: list[CodeAction] = []
        diags = diagnostics if diagnostics is not None else self.diagnostics(language, text)
        codes = {d.code for d in diags}
        end_pos = offset_to_position(text, len(text))
        whole = Range(Position(0, 0), end_pos)
        low = (language or "").lower()

        # JSON: offer a reformat when the document parses but is not pretty.
        if low == "json":
            pretty = _pretty_json(text)
            if pretty is not None and pretty != text:
                items.append(CodeAction(
                    "Pretty print JSON", "source", [TextEdit(whole, pretty)],
                ))
        if "trailing-whitespace" in codes:
            # split("\n") (not splitlines()) keeps the final newline intact.
            cleaned = "\n".join(line.rstrip() for line in text.split("\n"))
            items.append(CodeAction(
                "Remove trailing whitespace", "source", [TextEdit(whole, cleaned)],
            ))
        if "missing-final-newline" in codes:
            items.append(CodeAction(
                "Add final newline", "source", [TextEdit(end_pos, "\n")],
            ))
        return items

    def apply_action(self, action: CodeAction, text: str) -> str:
        """Apply a code action's edits to ``text`` (single-uri helper)."""
        return apply_edits(text, action.edits)


def _container(text: str, language: str, symbol) -> str:
    from ..core.symbols import container_of

    return container_of(symbol, build_symbols(text, language))


# ---------------------------------------------------------------------------
# routing manager
# ---------------------------------------------------------------------------

class LanguageServerManager:
    """Route language-service requests to an external LSP or the built-in engine."""

    def __init__(self, engine: BuiltinLspEngine | None = None,
                 transport_factory: Callable | None = None) -> None:
        self._builtin = engine or BuiltinLspEngine()
        self._transport_factory = transport_factory or LspTransport
        self._servers: dict[str, tuple[str, tuple[str, ...]]] = {}
        self._transports: dict[str, LspTransport] = {}

    # -- server registration ------------------------------------------------
    def register_server(self, language: str, command: str, args: Sequence[str] = ()) -> None:
        self._servers[language.lower()] = (command, tuple(args))

    def uses_external(self, language: str) -> bool:
        return language.lower() in self._servers

    def configured_servers(self) -> dict[str, tuple[str, tuple[str, ...]]]:
        return dict(self._servers)

    # -- requests (built-in for now; external hooks reserved) ---------------
    def diagnostics(self, language: str, text: str) -> list[DiagnosticItem]:
        return self._builtin.diagnostics(language, text)

    def symbols(self, language: str, text: str) -> list[dict]:
        return self._builtin.symbols(language, text)

    def hover(self, language: str, text: str, line: int, col: int, uri: str = "") -> HoverInfo | None:
        return self._builtin.hover(language, text, line, col, uri)

    def definition(self, language: str, text: str, line: int, col: int, uri: str = "") -> Location | None:
        return self._builtin.definition(language, text, line, col, uri)

    def references(self, language: str, text: str, line: int, col: int) -> list[Range]:
        return self._builtin.references(language, text, line, col)

    def completions(self, language: str, text: str, line: int, col: int, limit: int = 60) -> list[CompletionItem]:
        return self._builtin.completions(language, text, line, col, limit)

    def rename(self, language: str, text: str, line: int, col: int, new_name: str, uri: str = "") -> WorkspaceEdit:
        return self._builtin.rename(language, text, line, col, new_name, uri)

    def code_actions(self, language: str, text: str, line: int, col: int,
                     diagnostics: list[DiagnosticItem] | None = None, uri: str = "") -> list[CodeAction]:
        return self._builtin.code_actions(language, text, line, col, diagnostics, uri)

    def apply_action(self, action: CodeAction, text: str) -> str:
        return self._builtin.apply_action(action, text)
