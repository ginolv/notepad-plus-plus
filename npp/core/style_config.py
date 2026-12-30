"""Per-language style overrides (P1-1 Style Configurator, core).

Data model: ``{language_id: {style_index_str: {"foreground": int,
"bold": bool, "italic": bool}}}``.  It lives alongside the global themes
(T20): a theme paints every lexer style by role, then these per-language
overrides are applied on top so a user can tweak individual styles (e.g. make
Python's ``ClassName`` style purple and bold).
"""
from __future__ import annotations

_STYLE_FIELDS = ("foreground", "bold", "italic")

# ---------------------------------------------------------------------------
# Built-in per-language style defaults
# ---------------------------------------------------------------------------

#: YAML: the ``Identifier`` style (2) carries mapping keys (a `key: value`
#: pair's left-hand side is lexed as style 2 by the bundled Scintilla lexer).
YAML_KEY_STYLE = 2

#: default YAML key colour -- deep sea blue.
YAML_KEY_COLOR_LIGHT_BG = 0x00567E

#: YAML key colour on dark backgrounds (a readable sea blue; the plain deep
#: sea blue has too little contrast on near-black papers).
YAML_KEY_COLOR_DARK_BG = 0x5FA8DC


def yaml_key_color(background: int | None = None) -> int:
    """Deep sea blue by default; brightened when the paper is dark."""
    if background is None:
        return YAML_KEY_COLOR_LIGHT_BG
    bg = int(background)
    r = (bg >> 16) & 0xFF
    g = (bg >> 8) & 0xFF
    b = bg & 0xFF
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return YAML_KEY_COLOR_LIGHT_BG if luminance > 128 else YAML_KEY_COLOR_DARK_BG


def builtin_language_style_defaults(
    language_id: str | None, background: int | None = None
) -> dict[str, dict]:
    """Built-in (non-user) style defaults for a language.

    Returns ``{style_index_str: {"foreground": int}}`` -- YAML keys are deep
    sea blue by default (brightened on dark backgrounds).  User overrides from
    :attr:`AppSettings.style_overrides` are merged on top of these.
    """
    if language_id == "yaml":
        return {str(YAML_KEY_STYLE): {"foreground": yaml_key_color(background)}}
    return {}


def clean_style_overrides(value: object) -> dict[str, dict[str, dict]]:
    """Sanitize persisted overrides; drop unknown languages / bad values."""
    result: dict[str, dict[str, dict]] = {}
    if not isinstance(value, dict):
        return result
    for language, styles in value.items():
        if not isinstance(language, str) or not language or not isinstance(styles, dict):
            continue
        cleaned_styles: dict[str, dict] = {}
        for raw_index, spec in styles.items():
            if not isinstance(spec, dict):
                continue
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                continue
            if index < 0 or index > 255:
                continue
            entry: dict = {}
            fg = spec.get("foreground")
            if isinstance(fg, int) and not isinstance(fg, bool) and 0 <= fg <= 0xFFFFFF:
                entry["foreground"] = fg
            if isinstance(spec.get("bold"), bool):
                entry["bold"] = spec["bold"]
            if isinstance(spec.get("italic"), bool):
                entry["italic"] = spec["italic"]
            if entry:
                cleaned_styles[str(index)] = entry
        if cleaned_styles:
            result[language] = cleaned_styles
    return result


def _copy_overrides(overrides: dict[str, dict[str, dict]]) -> dict[str, dict[str, dict]]:
    return {lang: {k: dict(v) for k, v in styles.items()} for lang, styles in overrides.items()}


def set_style_override(
    overrides: dict[str, dict[str, dict]],
    language: str,
    index: int,
    *,
    foreground: int | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
) -> dict[str, dict[str, dict]]:
    """Return a new overrides map with the given fields updated (None = keep)."""
    copy = _copy_overrides(overrides)
    styles = copy.setdefault(language, {})
    spec = dict(styles.get(str(index), {}))
    if foreground is not None:
        spec["foreground"] = int(foreground)
    if bold is not None:
        spec["bold"] = bool(bold)
    if italic is not None:
        spec["italic"] = bool(italic)
    if spec:
        styles[str(index)] = spec
    if not styles:
        copy.pop(language, None)
    return clean_style_overrides(copy)


def clear_style_override(
    overrides: dict[str, dict[str, dict]], language: str, index: int
) -> dict[str, dict[str, dict]]:
    """Return a new overrides map without the ``(language, index)`` spec."""
    copy = _copy_overrides(overrides)
    styles = copy.get(language)
    if styles is not None:
        styles.pop(str(index), None)
        if not styles:
            copy.pop(language, None)
    return clean_style_overrides(copy)
