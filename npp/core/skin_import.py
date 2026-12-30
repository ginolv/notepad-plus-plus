"""Skin v1 (de)serialization (core, platform-agnostic).

Implements the ``docs/skin-format-v1.md`` contract so a user can import a skin
JSON (first-party ``light.json`` / ``dark.json``, a VSCode export, or a legacy
flat file) and get a :class:`~npp.core.theme.Theme`.

Rules honoured:

* colors are ``#RRGGBB`` strings (``RRGGBB`` is accepted too);
* missing / invalid / malformed values fall back to the shipped defaults
  (the same lenient behaviour the C++ fork documents);
* skin v1 section keys (``appChrome`` / ``editor``) take precedence over
  legacy flat keys when both are present;
* the resulting theme is passed through the WCAG readability pass.
"""
from __future__ import annotations

import json
from pathlib import Path

from .theme import Theme, ensure_theme_readable, light_theme

_HEX_RE = set("0123456789abcdefABCDEF")


def parse_hex_color(value: object, default: int) -> int:
    """``#RRGGBB`` / ``RRGGBB`` -> 0xRRGGBB int, or ``default`` on any problem."""
    if not isinstance(value, str):
        return default
    text = value.strip().lstrip("#")
    if len(text) != 6 or any(ch not in _HEX_RE for ch in text):
        return default
    try:
        return int(text, 16)
    except ValueError:
        return default


def _as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def skin_v1_to_theme(data: object, fallback: Theme | None = None) -> Theme:
    """Convert a skin v1 document (or legacy flat dict) into a Theme.

    Unknown keys and unknown sections are ignored; any missing color falls
    back to ``fallback`` (or the built-in light theme).
    """
    base = fallback or light_theme()
    if not isinstance(data, dict):
        return ensure_theme_readable(Theme(id=base.id))

    editor = _as_dict(data.get("editor"))
    chrome = _as_dict(data.get("appChrome"))
    meta = _as_dict(data.get("metadata"))

    def pick(section: dict, flat_key: str, section_key: str | None = None) -> object:
        """v1 section key wins, else flat key."""
        if section_key is not None and section_key in section:
            return section[section_key]
        if flat_key in data:
            return data[flat_key]
        return None

    theme_id = meta.get("id")
    if not isinstance(theme_id, str) or not theme_id.strip():
        theme_id = base.id

    theme = Theme(
        id=theme_id,
        background=parse_hex_color(pick(editor, "background", "background"), base.background),
        foreground=parse_hex_color(pick(editor, "foreground", "foreground"), base.foreground),
        lineNumberBackground=parse_hex_color(
            pick(editor, "lineNumberBackground", "lineNumberBackground"),
            base.lineNumberBackground,
        ),
        lineNumberForeground=parse_hex_color(
            pick(editor, "lineNumberForeground", "lineNumberForeground"),
            base.lineNumberForeground,
        ),
        caretLineBackground=parse_hex_color(
            pick(editor, "caretLineBackground", "caretLineBackground"),
            base.caretLineBackground,
        ),
        selectionBackground=parse_hex_color(
            pick(editor, "selectionBackground", "selectionBackground"),
            base.selectionBackground,
        ),
        comment=parse_hex_color(pick(editor, "comment", "comment"), base.comment),
        keyword=parse_hex_color(pick(editor, "keyword", "keyword"), base.keyword),
        number=parse_hex_color(pick(editor, "number", "number"), base.number),
        string=parse_hex_color(
            pick(editor, "stringColor", "stringColor"), base.string
        ),
        operator=parse_hex_color(
            pick(editor, "operatorColor", "operatorColor"), base.operator
        ),
        windowBackground=parse_hex_color(
            pick(chrome, "windowBackground", "windowBackground"),
            base.windowBackground,
        ),
        windowForeground=parse_hex_color(
            pick(chrome, "windowForeground", "windowForeground"),
            base.windowForeground,
        ),
        accent=parse_hex_color(pick(chrome, "accent", "accent"), base.accent),
    )
    return ensure_theme_readable(theme)


def load_skin(path: Path | str) -> Theme:
    """Load and parse a skin JSON file from disk."""
    try:
        data = json.loads(Path(path).read_text())
    except (ValueError, OSError) as exc:
        raise ValueError(f"invalid skin file: {path}") from exc
    return skin_v1_to_theme(data)


def _hex(rgb: int) -> str:
    return f"#{rgb:06X}"


def export_skin(theme: Theme, name: str | None = None) -> dict:
    """Round-trip a Theme into the skin v1 document shape (for tests/preview)."""
    display = name or theme.id
    return {
        "formatVersion": 1,
        "metadata": {
            "id": theme.id,
            "name": display,
            "author": "notepad-plus-plus",
            "description": f"Exported skin '{display}'.",
        },
        "appChrome": {
            "windowBackground": _hex(theme.windowBackground),
            "windowForeground": _hex(theme.windowForeground),
            "accent": _hex(theme.accent),
        },
        "editor": {
            "background": _hex(theme.background),
            "foreground": _hex(theme.foreground),
            "lineNumberBackground": _hex(theme.lineNumberBackground),
            "lineNumberForeground": _hex(theme.lineNumberForeground),
            "caretLineBackground": _hex(theme.caretLineBackground),
            "selectionBackground": _hex(theme.selectionBackground),
            "comment": _hex(theme.comment),
            "keyword": _hex(theme.keyword),
            "number": _hex(theme.number),
            "stringColor": _hex(theme.string),
            "operatorColor": _hex(theme.operator),
        },
        "dialogs": {},
    }