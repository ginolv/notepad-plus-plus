#!/usr/bin/env python3
"""Minimal GDB/MI server for the debugger unit tests.

Reads ``<token><command>`` lines from stdin and writes a ``<token>^...`` result
line back.  Only stdlib is used and the real gdb is never required -- argv is
``[gdb, --quiet, --interpreter=mi2, <exe>]`` and ignored.

Set ``FAKE_MI_STOP=1`` to make ``-exec-continue`` also emit an async
``*stopped`` breakpoint record, exercising the stop-poll path.
"""
import os
import sys


def _response(command: str, token: str) -> list[str]:
    cmd = command.split(" ", 1)[0]
    if cmd == "-gdb-exit":
        return [f"{token}^exit", "QUIT"]
    if cmd in ("-exec-continue", "-exec-run", "-exec-next", "-exec-step", "-exec-finish"):
        lines = [f"{token}^running"]
        if cmd == "-exec-continue" and os.environ.get("FAKE_MI_STOP") == "1":
            lines.append('*stopped,reason="breakpoint-hit",bkpt={number="1",file="a.c",line="5"}')
        if cmd in ("-exec-next", "-exec-step", "-exec-finish"):
            lines.append('*stopped,reason="end-stepping-range",frame={file="a.c",line="7"}')
        return lines
    if cmd == "-break-delete":
        return [f"{token}^done"]
    if cmd == "-break-insert":
        return [f'{token}^done,bkpt={{number="1",file="a.c",line="5"}}']
    if cmd == "-stack-list-variables":
        return [f'{token}^done,variables=[{{name="x",value="5"}},{{name="y",value="42"}}]']
    if cmd == "-data-evaluate-expression":
        expr = command.split('"', 2)[1] if '"' in command else ""
        if expr == "missing":
            return [f'{token}^error,msg="No symbol \\"missing\\" in current context."']
        return [f'{token}^done,value="{expr}"']
    return [f"{token}^done"]


def main() -> None:
    for line in sys.stdin:
        line = line.rstrip("\n")
        if not line:
            continue
        i = 0
        while i < len(line) and line[i].isdigit():
            i += 1
        token, command = line[:i], line[i:].strip()
        for out in _response(command, token):
            if out == "QUIT":
                return
            print(out, flush=True)


if __name__ == "__main__":
    main()
