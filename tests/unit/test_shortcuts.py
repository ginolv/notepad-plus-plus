"""Unit tests for the M6 shortcut presets."""
from __future__ import annotations

from npp.core.shortcuts import (
    DEFAULT_BINDINGS,
    bindings_for,
    preset_ids,
    presets,
    resolve,
)
from npp.core.settings import SHORTCUT_NOTEPAD, SHORTCUT_VSCODE


def test_two_presets_shipped() -> None:
    assert set(preset_ids()) == {SHORTCUT_NOTEPAD, SHORTCUT_VSCODE}
    assert presets()[SHORTCUT_NOTEPAD].name == "Notepad++"
    assert presets()[SHORTCUT_VSCODE].name == "VSCode"


def test_default_bindings_present() -> None:
    assert DEFAULT_BINDINGS["command.palette"] == "Ctrl+Shift+P"
    assert DEFAULT_BINDINGS["view.split.vertical"] == "Ctrl+Alt+1"
    assert DEFAULT_BINDINGS["view.minimap.toggle"] == "Ctrl+Alt+M"
    assert DEFAULT_BINDINGS["view.always_on_top"] is None


def test_notepad_preset_is_default() -> None:
    assert resolve(SHORTCUT_NOTEPAD, "edit.find") == "Ctrl+F"
    assert resolve(SHORTCUT_NOTEPAD, "view.split.vertical") == "Ctrl+Alt+1"


def test_vscode_overrides_split_keys() -> None:
    assert resolve(SHORTCUT_VSCODE, "view.split.vertical") == "Ctrl+\\"
    assert resolve(SHORTCUT_VSCODE, "view.split.none") == "Ctrl+1"
    assert resolve(SHORTCUT_VSCODE, "view.split.horizontal") == "Ctrl+2"
    assert resolve(SHORTCUT_VSCODE, "view.minimap.toggle") == "Ctrl+Alt+M"


def test_vscode_keeps_other_defaults() -> None:
    assert resolve(SHORTCUT_VSCODE, "edit.find") == "Ctrl+F"
    assert resolve(SHORTCUT_VSCODE, "command.palette") == "Ctrl+Shift+P"


def test_unbound_action_returns_none() -> None:
    assert resolve(SHORTCUT_NOTEPAD, "view.always_on_top") is None
    assert resolve(SHORTCUT_NOTEPAD, "does.not.exist") is None


def test_bindings_for_excludes_unbound() -> None:
    npp = bindings_for(SHORTCUT_NOTEPAD)
    assert "view.always_on_top" not in npp
    assert npp["edit.undo"] == "Ctrl+Z"

    vscode = bindings_for(SHORTCUT_VSCODE)
    assert vscode["view.split.vertical"] == "Ctrl+\\"
    assert vscode["edit.undo"] == "Ctrl+Z"


def test_unknown_preset_falls_back_to_notepad() -> None:
    assert resolve("emacs", "edit.find") == "Ctrl+F"