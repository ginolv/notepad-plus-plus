"""Keyboard shortcut presets (core, platform-agnostic).

M6 lets the user switch between two built-in schemes, mirroring the C++
``MainWindow`` action table and its VSCode compatibility overrides:

* ``notepad`` -- the Notepad++-style default bindings.
* ``vscode``  -- the same actions rebound to the VSCode muscle-memory keys
  that the C++ fork ships as ``overrides`` (``Ctrl+\\`` split vertical,
  ``Ctrl+1``/``Ctrl+2`` split none/horizontal, ``Ctrl+Alt+M`` minimap).

Actions are logical ids; key sequences are Qt strings (``Ctrl+Shift+P``) so the
UI can pass them straight to :class:`QAction`.  Resolution is a pure function
of ``(preset, action)``, so it needs no display server.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .settings import (
    SHORTCUT_NOTEPAD,
    SHORTCUT_VSCODE,
    normalize_shortcut_preset,
)

#: logical action id -> default (Notepad++-style) key sequence, or None if the
#: action has no fixed binding.  These mirror the C++ ``registerAction`` table.
DEFAULT_BINDINGS: dict[str, str | None] = {
    "file.open": "Ctrl+O",
    "file.save": "Ctrl+S",
    "file.save_as": "Ctrl+Shift+S",
    "file.close": "Ctrl+W",
    "edit.find": "Ctrl+F",
    "edit.replace": "Ctrl+H",
    "edit.find_in_files": "Ctrl+Shift+F",
    "edit.goto_line": "Ctrl+G",
    "edit.undo": "Ctrl+Z",
    "edit.redo": "Ctrl+Y",
    "edit.cut": "Ctrl+X",
    "edit.copy": "Ctrl+C",
    "edit.paste": "Ctrl+V",
    "edit.select_all": "Ctrl+A",
    "command.palette": "Ctrl+Shift+P",
    "view.split.none": "Ctrl+Alt+0",
    "view.split.vertical": "Ctrl+Alt+1",
    "view.split.horizontal": "Ctrl+Alt+2",
    "view.minimap.toggle": "Ctrl+Alt+M",
    "view.always_on_top": None,
    "view.wrap": "Alt+Z",
    "view.line_numbers": None,
    "layout.coding": None,
    "layout.writing": None,
    "layout.debugging": None,
    "multicursor.add_below": "Ctrl+Alt+Down",
    "multicursor.add_above": "Ctrl+Alt+Up",
    "multicursor.select_all_occurrences": "Alt+F3",
    "multicursor.add_next": "Ctrl+D",
    "multicursor.duplicate": "Ctrl+Shift+D",
}


@dataclass(frozen=True)
class ShortcutPreset:
    """A named scheme of bindings, layered on top of the defaults."""

    id: str
    name: str
    description: str = ""
    #: action id -> key sequence that replaces the default for this preset
    overrides: dict[str, str] = field(default_factory=dict)


#: VSCode muscle-memory rebinding (mirrors the C++ ``overrides`` map).
_VSCODE_OVERRIDES: dict[str, str] = {
    "view.split.vertical": "Ctrl+\\",
    "view.split.none": "Ctrl+1",
    "view.split.horizontal": "Ctrl+2",
    "view.minimap.toggle": "Ctrl+Alt+M",
}


def _presets() -> dict[str, ShortcutPreset]:
    return {
        SHORTCUT_NOTEPAD: ShortcutPreset(
            id=SHORTCUT_NOTEPAD,
            name="Notepad++",
            description="Classic Notepad++ bindings (default).",
        ),
        SHORTCUT_VSCODE: ShortcutPreset(
            id=SHORTCUT_VSCODE,
            name="VSCode",
            description="VSCode-style rebinding for split and minimap keys.",
            overrides=dict(_VSCODE_OVERRIDES),
        ),
    }


def preset_ids() -> list[str]:
    return list(_presets())


def presets() -> dict[str, ShortcutPreset]:
    return _presets()


def resolve(preset_id: str, action: str) -> str | None:
    """The key sequence for ``action`` under ``preset_id`` (or None if unbound)."""
    pid = normalize_shortcut_preset(preset_id)
    base = DEFAULT_BINDINGS.get(action)
    if pid == SHORTCUT_VSCODE and action in _VSCODE_OVERRIDES:
        return _VSCODE_OVERRIDES[action]
    return base


def bindings_for(preset_id: str) -> dict[str, str]:
    """All bound actions (id -> key sequence) for a preset."""
    pid = normalize_shortcut_preset(preset_id)
    result: dict[str, str] = {}
    for action, key in DEFAULT_BINDINGS.items():
        if key is not None:
            result[action] = key
    if pid == SHORTCUT_VSCODE:
        result.update(_VSCODE_OVERRIDES)
    return result