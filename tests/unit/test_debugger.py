"""Unit tests for the GDB/MI debugger session (services/debugger.py).

The transport is exercised against a tiny in-repo fake MI server
(``tests/fakes/fake_gdb.py``), so the suite never needs a real debugger.
A small real-gdb integration test is gated on ``gdb`` being on PATH.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from npp.services.debugger import GdbMiSession, _default_spawn

FAKE_GDB = str(Path(__file__).resolve().parent.parent / "fakes" / "fake_gdb.py")


@pytest.fixture
def program(tmp_path) -> Path:
    prog = tmp_path / "prog"
    prog.write_text("not really an executable\n")
    return prog


@pytest.fixture
def session(program):
    sess = GdbMiSession(gdb_command=FAKE_GDB)
    yield sess
    sess.shutdown()


def test_start_spawns_and_handshakes(session, program):
    ok, message = session.start(str(program))
    assert ok, message
    assert session.is_running()
    assert session.executable() == str(program)


def test_start_rejects_missing_executable(session, tmp_path):
    ok, message = session.start(str(tmp_path / "nope"))
    assert not ok
    assert "does not exist" in message
    assert not session.is_running()


def test_start_rejects_empty_executable(session):
    ok, message = session.start("")
    assert not ok
    assert not session.is_running()


def test_factory_receives_expected_argv(program):
    captured: list[list[str]] = []

    def factory(argv):
        captured.append(list(argv))
        # the injected front-end replaces argv[0], but the args are preserved.
        return _default_spawn([FAKE_GDB, *argv[1:]])

    sess = GdbMiSession(gdb_command="/custom/gdb", process_factory=factory)
    try:
        ok, message = sess.start(str(program))
        assert ok, message
        assert captured == [["/custom/gdb", "--quiet", "--interpreter=mi2", str(program)]]
    finally:
        sess.shutdown()


def test_run_returns_running(session, program):
    session.start(str(program))
    ok, response = session.run()
    assert ok
    assert "^running" in response


def test_step_over_reports_stop_reason(session, program):
    session.start(str(program))
    ok, _ = session.step_over()
    assert ok
    assert session.poll_stop() == "end-stepping-range"
    assert session.stop_reason() == "end-stepping-range"


def test_stop_interrupts(session, program):
    session.start(str(program))
    ok, _ = session.stop()
    assert ok


def test_apply_breakpoints_reports_count(session, program):
    session.start(str(program))
    count = session.apply_breakpoints([("/a.c", 5), ("/b.c", 10)])
    assert count == 2


def test_apply_breakpoints_skips_unsaved(session, program):
    session.start(str(program))
    count = session.apply_breakpoints([("", 3), ("/a.c", 5)])
    assert count == 1


def test_list_variables_parsed(session, program):
    session.start(str(program))
    variables = session.list_variables()
    assert variables == [("x", "5"), ("y", "42")]


def test_evaluate_watch_value(session, program):
    session.start(str(program))
    ok, value = session.evaluate("a + b")
    assert ok and value == "a + b"


def test_evaluate_missing_symbol_reports_error(session, program):
    session.start(str(program))
    ok, value = session.evaluate("missing")
    assert not ok
    assert "No symbol" in value


def test_evaluate_without_run_is_unavailable(session):
    ok, value = session.evaluate("x")
    assert not ok and value == "<unavailable>"


def test_send_when_not_running(session):
    ok, response = session.send("-exec-continue")
    assert not ok and response == ""


def test_shutdown_is_idempotent(session, program):
    session.start(str(program))
    session.shutdown()
    assert not session.is_running()
    session.shutdown()  # second call is a no-op
    assert not session.is_running()


@pytest.mark.skipif(not shutil.which("gdb"), reason="gdb is not installed")
def test_real_gdb_start_and_shutdown():
    """Smoke test against a real GDB/MI front-end.

    Exercises the transport (start, handshake, breakpoint round-trip) without
    executing an inferior -- note that running a program additionally needs
    ``ptrace`` permission, which sandboxed/CI environments often deny
    (``ptrace: 不允许的操作``), so the fake-gdb tests cover run/step.
    """
    sess = GdbMiSession()
    try:
        ok, message = sess.start("/bin/true", timeout_ms=5000)
        assert ok, message
        assert sess.is_running()
        # the handshake ran; the front-end is alive and answering
        ok, _ = sess.send("-gdb-set target-async on", 3000)
        assert ok
        # a breakpoint command round-trips (done OR error -- either is a valid
        # token-prefixed result, proving request/response framing works).
        _, response = sess.send('-break-insert "main"', 3000)
        assert response.lstrip().startswith("4^") or "^" in response
    finally:
        sess.shutdown()
    assert not sess.is_running()
