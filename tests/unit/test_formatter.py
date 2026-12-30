"""Unit tests for the language-aware formatter service."""
from __future__ import annotations

from pathlib import Path

from npp.platform.interfaces import ProcessResult
from npp.services.formatter import FormatterProfile, LanguageAwareFormatter


class FakeProcessService:
    def __init__(self, exit_code: int = 0, stdout: str = "", stderr: str = "", available: bool = True):
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.available = available
        self.calls: list[tuple[str, tuple[str, ...], str]] = []

    def run(self, command, args=(), cwd=None, stdin=None, timeout_ms=15000) -> ProcessResult:
        self.calls.append((command, tuple(args), stdin or ""))
        return ProcessResult(self.exit_code, self.stdout, self.stderr)

    def which(self, command):
        return Path(command) if self.available else None

    def is_available(self, command) -> bool:
        return self.available


def test_json_uses_builtin_engine() -> None:
    proc = FakeProcessService()
    f = LanguageAwareFormatter(proc)
    result = f.format_document('{"a":1}', "json", filename="x.json")
    assert result.ok is True
    assert '"a": 1' in result.text
    assert result.profile == "builtin-json"
    assert proc.calls == []  # no external process spawned


def test_external_formatter_success() -> None:
    proc = FakeProcessService(exit_code=0, stdout="FORMATTED\n")
    f = LanguageAwareFormatter(proc)
    result = f.format_document("def f( ):return 1", "python", filename="x.py")
    assert result.ok is True
    assert result.text == "FORMATTED\n"
    assert result.profile == "black"
    assert proc.calls == [("black", ("--quiet", "--stdin-filename", "x.py"), "def f( ):return 1")]


def test_external_formatter_resolves_stdin_filename() -> None:
    proc = FakeProcessService(exit_code=0, stdout="ok")
    f = LanguageAwareFormatter(proc)
    f.format_document("x", "javascript", filename="app.js")
    assert proc.calls[0][1] == ("--stdin-filepath", "app.js")


def test_external_formatter_not_available() -> None:
    proc = FakeProcessService(available=False)
    f = LanguageAwareFormatter(proc)
    result = f.format_document("x", "python", filename="x.py")
    assert result.ok is False
    assert "not available" in result.message
    assert proc.calls == []


def test_external_formatter_failure_reports_stderr() -> None:
    proc = FakeProcessService(exit_code=1, stderr="syntax error")
    f = LanguageAwareFormatter(proc, retry_count=0)
    result = f.format_document("bad", "python", filename="x.py")
    assert result.ok is False
    assert "syntax error" in result.message
    assert len(proc.calls) == 1  # no retry when retry_count=0


def test_retry_policy_is_honored() -> None:
    proc = FakeProcessService(exit_code=1, stderr="boom")
    f = LanguageAwareFormatter(proc, retry_count=2)
    result = f.format_document("bad", "python", filename="x.py")
    assert result.ok is False
    assert len(proc.calls) == 3  # initial + 2 retries


def test_unknown_language_has_no_profile() -> None:
    proc = FakeProcessService()
    f = LanguageAwareFormatter(proc)
    result = f.format_document("x", "normal text", filename="x.txt")
    assert result.ok is False
    assert "no formatter" in result.message


def test_available_languages_contains_builtin_and_custom() -> None:
    proc = FakeProcessService()
    f = LanguageAwareFormatter(proc)
    langs = f.available_languages()
    assert "python" in langs and "json" in langs


def test_custom_profile_override() -> None:
    proc = FakeProcessService(exit_code=0, stdout="done")
    custom = {"python": FormatterProfile("myfmt", "myfmt", ())}
    f = LanguageAwareFormatter(proc, profiles=custom)
    result = f.format_document("x", "python", filename="x.py")
    assert result.ok is True
    assert result.profile == "myfmt"
