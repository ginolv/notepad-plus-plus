"""GDB/MI debugger session (services, no Qt).

Python port of the C++ ``EnsureDebugProcessStarted`` / ``SendDebugMiCommand`` /
``StopDebugProcess`` / ``OnDebugRun`` / ``OnDebugStep*`` / ``ApplyDebuggerBreakpoints``
/ ``RefreshDebugWatchValues`` / ``CollectDebuggerVariables`` pair
(``ui/qt/MainWindow.cpp``).

The debugger is a *persistent* process speaking the GDB/MI protocol over
stdin/stdout, so -- like the LSP client -- it owns a real ``Popen`` with a
token-based request/response pump instead of the one-shot ``IProcessService.run``.
Protocol framing/parsing lives in ``npp.core.debug_protocol``.

Design note (D11): Linux speaks GDB/MI here; ``gdb_command`` selects the
front-end so macOS can drive ``lldb -b -o "gdb-mi ..."`` later, and Windows is a
placeholder for now.
"""
from __future__ import annotations

import select
import subprocess
import time
from pathlib import Path
from typing import Callable, Sequence

from npp.core import debug_protocol as mi

#: how long a request/response round trip may take before we give up.
DEFAULT_TIMEOUT_MS = 2000
#: startup handshake timeouts (mirror the C++ waitForStarted(3000)).
START_TIMEOUT_MS = 3000


def _default_spawn(argv: Sequence[str]):
    """Spawn a subprocess with piped stdio; stderr merged into stdout."""
    return subprocess.Popen(
        list(argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


ProcessFactory = Callable[[Sequence[str]], "subprocess.Popen"]


class GdbMiSession:
    """One live debugger process plus its MI command pump."""

    def __init__(self, gdb_command: str = "gdb", process_factory: ProcessFactory | None = None) -> None:
        self._gdb_command = gdb_command
        self._factory = process_factory or _default_spawn
        self._proc: subprocess.Popen | None = None
        self._token = 0
        self._executable = ""
        #: last reason observed from an async ``*stopped`` record.
        self._last_stop_reason: str | None = None
        #: last ``(file, line)`` seen on a ``*stopped`` breakpoint record.
        self._last_stop_location: tuple[str, int] | None = None
        #: the stop reason the caller has already been told about.
        self._acknowledged_stop: str | None = None

    # -- state ---------------------------------------------------------------
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def executable(self) -> str:
        """The program under debug, or ``""`` when none is set."""
        return self._executable

    def stop_reason(self) -> str | None:
        return self._last_stop_reason

    def stop_location(self) -> tuple[str, int] | None:
        """``(file, line)`` of the last observed breakpoint stop, if any."""
        return self._last_stop_location

    # -- lifecycle -----------------------------------------------------------
    def start(
        self,
        executable: str,
        timeout_ms: int = START_TIMEOUT_MS,
        apply_breakpoints: list[tuple[str, int]] | None = None,
    ) -> tuple[bool, str]:
        """Spawn the debugger for ``executable``.

        Returns ``(ok, message)``; ``message`` carries the failure reason.
        Mirrors ``EnsureDebugProcessStarted``: the path must exist, the debuggee
        front-end must start, then the async-target/pretty-printing handshake
        and the breakpoint set are applied.
        """
        if self.is_running():
            return True, "already running"
        if not executable:
            return False, "No executable selected."
        path = Path(executable)
        if not path.exists():
            return False, f"Executable path does not exist: {path}"

        argv = [self._gdb_command, "--quiet", "--interpreter=mi2", str(path)]
        try:
            self._proc = self._factory(argv)
        except OSError as exc:
            self._proc = None
            return False, f"Failed to start {self._gdb_command}: {exc}"

        self._executable = str(path)
        self._token = 0
        self._last_stop_reason = None
        self._last_stop_location = None
        self._acknowledged_stop = None
        if not self._is_alive():
            return False, f"Failed to start {self._gdb_command}.\nInstall {self._gdb_command} and retry."

        self.send("-gdb-set target-async on", timeout_ms)
        self.send("-enable-pretty-printing", timeout_ms)
        if apply_breakpoints:
            self.apply_breakpoints(apply_breakpoints)
        return True, ""

    def shutdown(self, timeout_ms: int = 1200) -> None:
        """Ask the debugger to exit, escalating to terminate/kill."""
        proc = self._proc
        if proc is None or proc.poll() is not None:
            self._proc = None
            return
        # Note: keep ``_proc`` set while sending so ``send()`` still sees a
        # running session (it no-ops otherwise, leaking a live process).
        try:
            self.send("-gdb-exit", timeout_ms)
        except Exception:  # pragma: no cover - defensive, never raise from teardown
            pass
        self._proc = None
        self._reap(proc, timeout_ms)

    # -- command pump --------------------------------------------------------
    def send(self, command: str, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> tuple[bool, str]:
        """Send one MI command and read until its token-prefixed result.

        Returns ``(ok, response)``; ``ok`` is False on an ``^error`` result, a
        write failure or a timeout.  ``response`` is the accumulated raw output.
        """
        if not self.is_running() or not command:
            return False, ""
        self._token += 1
        token = self._token
        try:
            assert self._proc is not None and self._proc.stdin is not None
            self._proc.stdin.write(mi.format_mi_command(token, command))
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            return False, str(exc)

        response, ok = self._read_until_token(token, timeout_ms)
        return ok, response

    def read_available(self) -> str:
        """Non-blocking read of pending output (async ``*stopped`` records)."""
        if not self.is_running():
            return ""
        assert self._proc is not None and self._proc.stdout is not None
        chunk, _ = self._read_until_token(-1, 0, consume=False)
        return chunk

    def poll_stop(self) -> str | None:
        """Drain pending output and report a *new* stop reason, if any.

        Returns each distinct observed stop reason exactly once, so the caller
        can react to ``*stopped`` records that may arrive in the same read chunk
        as the ``^running`` answer (avoiding a chunking race).
        """
        chunk = self.read_available()
        if chunk:
            reason = mi.parse_stop_reason(chunk)
            if reason is not None:
                self._last_stop_reason = reason
        if (
            self._last_stop_reason is not None
            and self._last_stop_reason != self._acknowledged_stop
        ):
            self._acknowledged_stop = self._last_stop_reason
            return self._last_stop_reason
        return None

    def _read_until_token(
        self, token: int, timeout_ms: int, consume: bool = True
    ) -> tuple[str, bool]:
        """Read output until the line answering ``token`` arrives.

        With ``token`` == -1 the loop is a zero-latency drain: one ``select`` and
        no waiting, used to peek at async records without blocking the UI.
        """
        proc = self._proc
        assert proc is not None and proc.stdout is not None
        buffer = ""
        deadline = time.monotonic() + max(0.0, timeout_ms) / 1000.0
        while True:
            data = b""
            try:
                ready, _, _ = select.select(
                    [proc.stdout], [], [], 0.05 if token >= 0 else 0.0
                )
            except (OSError, ValueError):  # pragma: no cover - select may not like some fds
                ready = []
            if ready:
                data = proc.stdout.read1(65536)
                if not data:
                    break  # EOF: the child closed stdout, no more replies
                buffer += data.decode("utf-8", "replace")
                if consume and token >= 0:
                    for line in buffer.splitlines():
                        if mi.is_result_line(line, token):
                            ok = not line.lstrip().startswith(f"{token}^error")
                            self._note_stop_reasons(buffer)
                            return buffer, ok
            if token < 0 or time.monotonic() >= deadline:
                break
            if proc.poll() is not None and not ready:
                break
        if token >= 0:
            self._note_stop_reasons(buffer)
        return buffer, False

    def _note_stop_reasons(self, buffer: str) -> None:
        reason = mi.parse_stop_reason(buffer)
        if reason is not None:
            self._last_stop_reason = reason
        location = mi.parse_breakpoint_hit(buffer)
        if location is not None:
            self._last_stop_location = location

    # -- run control (mirrors OnDebugRun / OnDebugStop / OnDebugStep*) --------
    def run(self) -> tuple[bool, str]:
        """Continue, falling back to ``-exec-run`` when nothing is running."""
        ok, response = self.send("-exec-continue", 2200)
        if not ok:
            ok, response = self.send("-exec-run", 3000)
        return ok, response

    def stop(self) -> tuple[bool, str]:
        """Interrupt, falling back to abort."""
        ok, response = self.send("-exec-interrupt", 2000)
        if not ok:
            ok, response = self.send("-exec-abort", 2000)
        return ok, response

    def step_into(self) -> tuple[bool, str]:
        return self.send("-exec-step", 2500)

    def step_over(self) -> tuple[bool, str]:
        return self.send("-exec-next", 2500)

    def step_out(self) -> tuple[bool, str]:
        return self.send("-exec-finish", 2500)

    # -- breakpoints / variables / watch (mirrors the C++ refresh paths) -----
    def apply_breakpoints(
        self, locations: list[tuple[str, int]], timeout_ms: int = 1800
    ) -> int:
        """Delete all then re-insert ``file:line`` breakpoints. Returns count."""
        if not self.is_running():
            return 0
        self.send("-break-delete", 1200)
        count = 0
        for path, line in locations:
            if not path:
                continue
            location = f"{path}:{line}"
            ok, _ = self.send(f'-break-insert "{mi.escape_mi_quoted(location)}"', timeout_ms)
            if ok:
                count += 1
        return count

    def list_variables(self, limit: int = 256) -> list[tuple[str, str]]:
        """Frame-scope variables via ``-stack-list-variables --simple-values``."""
        if not self.is_running():
            return []
        ok, response = self.send("-stack-list-variables --simple-values", 2500)
        if not ok:
            return []
        return mi.parse_stack_variables(response, limit)

    def evaluate(self, expression: str, timeout_ms: int = 2000) -> tuple[bool, str]:
        """Evaluate one watch expression -> ``(ok, value)``.

        ``value`` degrades to ``"<unavailable>"`` / ``"<error>"`` / ``"<ok>"``
        exactly like the C++ ``RefreshDebugWatchValues``.
        """
        if not expression or not self.is_running():
            return False, "<unavailable>"
        command = f'-data-evaluate-expression "{mi.escape_mi_quoted(expression)}"'
        ok, response = self.send(command, timeout_ms)
        if not ok:
            message = mi.extract_error_message(response)
            return False, message or "<error>"
        value = mi.extract_quoted_value(response)
        return True, value if value is not None else "<ok>"

    # -- helpers -------------------------------------------------------------
    def _is_alive(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None

    def _reap(self, proc: "subprocess.Popen", timeout_ms: int) -> None:
        """Wait, then terminate, then kill -- mirroring StopDebugProcess."""
        try:
            proc.wait(timeout_ms / 1000.0)
            return
        except subprocess.TimeoutExpired:
            pass
        try:
            proc.terminate()
            proc.wait(timeout_ms / 1000.0)
            return
        except (subprocess.TimeoutExpired, OSError):
            pass
        try:  # pragma: no cover - last resort
            proc.kill()
            proc.wait(0.5)
        except Exception:
            pass

    def __del__(self):  # pragma: no cover - GC safety net
        try:
            if self._proc is not None:
                self.shutdown()
        except Exception:
            pass


def select_front_end() -> str:
    """Pick the debug front-end for the current platform (D11)."""
    return "gdb"


def front_end_available(gdb_command: str = "gdb") -> bool:
    """True when the debug front-end binary is on PATH."""
    return _which(gdb_command) is not None


def _which(command: str) -> str | None:
    try:
        result = subprocess.run(
            ["which", command], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5
        )
        if result.returncode == 0:
            path = result.stdout.decode("utf-8", "replace").strip()
            if path:
                return path
    except (OSError, subprocess.TimeoutExpired):  # pragma: no cover
        pass
    return None
