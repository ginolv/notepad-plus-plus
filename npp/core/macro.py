"""Macro recording / playback model (P1-3, core, platform-agnostic).

A macro is a sequence of :class:`MacroStep` items: either ``text`` (a run of
printable characters to insert) or ``key`` (a named special key such as
``"enter"`` / ``"backspace"``).  Adjacent text steps are merged so a typed word
is one step.  Recording/playback itself lives in the UI layer (event filter +
editor ops); this module is pure and unit-testable.
"""
from __future__ import annotations

from dataclasses import dataclass

VALID_KINDS = ("text", "key")


@dataclass(frozen=True)
class MacroStep:
    kind: str
    value: str

    def to_dict(self) -> dict:
        return {"kind": self.kind, "value": self.value}

    @classmethod
    def from_dict(cls, data: object) -> "MacroStep | None":
        if not isinstance(data, dict):
            return None
        kind = data.get("kind")
        value = data.get("value")
        if kind not in VALID_KINDS or not isinstance(value, str):
            return None
        return cls(kind, value)


def append_text(steps: list[MacroStep], text: str) -> list[MacroStep]:
    """Return a new step list with ``text`` appended (merging the last text)."""
    if not text:
        return list(steps)
    if steps and steps[-1].kind == "text":
        merged = MacroStep("text", steps[-1].value + text)
        return list(steps[:-1]) + [merged]
    return list(steps) + [MacroStep("text", text)]


def append_key(steps: list[MacroStep], key_name: str) -> list[MacroStep]:
    """Return a new step list with a named special key appended."""
    if not key_name:
        return list(steps)
    return list(steps) + [MacroStep("key", key_name)]


def steps_to_dicts(steps: list[MacroStep]) -> list[dict]:
    return [step.to_dict() for step in steps]


def steps_from_dicts(data: object) -> list[MacroStep]:
    if not isinstance(data, list):
        return []
    out: list[MacroStep] = []
    for item in data:
        step = MacroStep.from_dict(item)
        if step is not None:
            out.append(step)
    return out


class MacroRecorder:
    """Holds the current macro steps and whether recording is active."""

    def __init__(self) -> None:
        self.steps: list[MacroStep] = []
        self.recording = False

    def start(self) -> None:
        self.steps = []
        self.recording = True

    def stop(self) -> None:
        self.recording = False

    def record_text(self, text: str) -> None:
        if self.recording and text:
            self.steps = append_text(self.steps, text)

    def record_key(self, key_name: str) -> None:
        if self.recording and key_name:
            self.steps = append_key(self.steps, key_name)
