"""User theme store (core, platform-agnostic).

Fine-grained theme customization persists to a local JSON store so a user can

* **overwrite a shipped theme** -- an *override* colour map applied on top of
  the builtin / VSCode theme whenever that theme id is resolved; or
* **save as a new theme** -- a user-created theme under a ``custom.*`` id that
  joins the theme menu alongside the shipped skins.

Both keep the **full** :class:`~npp.core.theme.Theme` colour dictionary
(``Theme.to_dict``) so every role -- including the T5 Markdown semantic roles
and the T6 folding chrome -- round-trips faithfully (unlike the narrower skin
v1 export, which predates those roles).

The store is deliberately defensive: a corrupt / malformed store file is
ignored (falls back to the shipped themes) and bad colour values are dropped
rather than crashing the UI.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .theme import Theme, builtin_theme_names, builtin_themes, light_theme

#: on-disk schema version.
STORE_VERSION = 1

#: every Theme colour role (everything except the ``id`` string).
_THEME_COLOR_ROLES: tuple[str, ...] = tuple(
    name for name in Theme.__dataclass_fields__ if name != "id"
)

#: prefix for user-created theme ids.
CUSTOM_PREFIX = "custom."


def _valid_color(value: object) -> int | None:
    """Return ``value`` if it is a legal 0xRRGGBB int, else ``None``."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if 0 <= value <= 0xFFFFFF:
        return value
    return None


def _clean_colors(data: object) -> dict[str, int]:
    """Keep only known role keys with valid colour values."""
    if not isinstance(data, dict):
        return {}
    cleaned: dict[str, int] = {}
    for key in _THEME_COLOR_ROLES:
        if key in data:
            value = _valid_color(data[key])
            if value is not None:
                cleaned[key] = value
    return cleaned


def _slug(name: str) -> str:
    """Turn a display name into an id-safe slug (``"My Dark!"`` -> ``my.dark``)."""
    text = re.sub(r"[^a-z0-9]+", ".", (name or "").strip().lower()).strip(".")
    return text or "theme"


def _merge_theme(base: Theme, overrides: dict[str, int], theme_id: str) -> Theme:
    """A copy of ``base`` with ``overrides`` applied and ``id`` forced."""
    merged = base.to_dict()
    merged.update(overrides)
    merged["id"] = theme_id
    return Theme.from_dict(merged)


def _copy_theme(theme: Theme) -> Theme:
    return Theme.from_dict(theme.to_dict())


class ThemeStore:
    """Local store for theme overrides and custom themes."""

    def __init__(self, path: Path | str | None = None) -> None:
        self._path: Path | None = Path(path) if path is not None else None
        self._custom: dict[str, Theme] = {}
        self._custom_names: dict[str, str] = {}
        self._overrides: dict[str, dict[str, int]] = {}
        if self._path is not None and self._path.exists():
            self.load()

    # -- registry ----------------------------------------------------------
    def themes(self) -> dict[str, Theme]:
        """Every usable theme: shipped themes (overrides applied) + custom.

        Each entry is a defensive copy so callers (e.g. the UI applying a theme,
        which applies the WCAG readability pass in place) never mutate the
        store's in-memory objects.
        """
        result: dict[str, Theme] = {}
        for theme_id, theme in builtin_themes().items():
            override = self._overrides.get(theme_id)
            resolved = (
                _merge_theme(theme, override, theme_id) if override else theme
            )
            result[theme_id] = _copy_theme(resolved)
        for theme_id, theme in self._custom.items():
            result[theme_id] = _copy_theme(theme)
        return result

    def names(self) -> dict[str, str]:
        """id -> display name for every theme (shipped + custom)."""
        names = dict(builtin_theme_names())
        names.update(self._custom_names)
        return names

    def display_name(self, theme_id: str) -> str:
        return self.names().get(theme_id, theme_id)

    def resolve(self, theme_id: str) -> Theme | None:
        """The concrete theme for ``theme_id`` (override applied), or ``None``."""
        return self.themes().get(theme_id)

    def is_custom(self, theme_id: str) -> bool:
        return theme_id in self._custom

    def is_overridden(self, theme_id: str) -> bool:
        return bool(self._overrides.get(theme_id))

    # -- mutations ---------------------------------------------------------
    def save_new(self, name: str, theme: Theme) -> Theme:
        """Persist ``theme`` as a brand-new custom theme; return it (with new id)."""
        display = (name or "").strip() or "Custom Theme"
        slug = _slug(display)
        if slug.startswith(CUSTOM_PREFIX):
            slug = slug[len(CUSTOM_PREFIX):] or "theme"
        base_id = CUSTOM_PREFIX + slug
        theme_id = base_id
        suffix = 2
        shipped = builtin_themes()
        while theme_id in self._custom or theme_id in shipped:
            theme_id = f"{base_id}.{suffix}"
            suffix += 1
        new_theme = _merge_theme(theme, {}, theme_id)
        self._custom[theme_id] = new_theme
        self._custom_names[theme_id] = display
        self.save()
        return new_theme

    def overwrite(self, theme_id: str, theme: Theme) -> Theme:
        """Save ``theme`` over ``theme_id`` (override a shipped theme, or replace
        a custom one) and return the resolved result."""
        updated = _merge_theme(theme, {}, theme_id)
        if theme_id in self._custom:
            self._custom[theme_id] = updated
            self._custom_names.setdefault(theme_id, theme_id)
        else:
            self._overrides[theme_id] = {
                key: value
                for key, value in updated.to_dict().items()
                if key != "id"
            }
        self.save()
        return self.resolve(theme_id) or updated

    def reset_override(self, theme_id: str) -> None:
        """Drop an override, restoring the shipped theme."""
        if self._overrides.pop(theme_id, None) is not None:
            self.save()

    def delete_custom(self, theme_id: str) -> None:
        """Remove a user-created theme."""
        removed = self._custom.pop(theme_id, None) is not None
        self._custom_names.pop(theme_id, None)
        if removed:
            self.save()

    def remove_theme(self, theme_id: str) -> None:
        """Delete either a custom theme or a shipped-theme override."""
        if self.is_custom(theme_id):
            self.delete_custom(theme_id)
        else:
            self.reset_override(theme_id)

    # -- persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "version": STORE_VERSION,
            "themes": {
                theme_id: {
                    "name": self._custom_names.get(theme_id, theme_id),
                    "colors": theme.to_dict(),
                }
                for theme_id, theme in self._custom.items()
            },
            "overrides": {
                theme_id: dict(colors)
                for theme_id, colors in self._overrides.items()
            },
        }

    def from_dict(self, data: object) -> None:
        self._custom.clear()
        self._custom_names.clear()
        self._overrides.clear()
        if not isinstance(data, dict):
            return
        themes = data.get("themes")
        if isinstance(themes, dict):
            for theme_id, entry in themes.items():
                if not isinstance(theme_id, str) or not isinstance(entry, dict):
                    continue
                colors = _clean_colors(entry.get("colors", entry))
                name = entry.get("name")
                if not isinstance(name, str) or not name.strip():
                    name = theme_id
                theme = _merge_theme(light_theme(), colors, theme_id)
                self._custom[theme_id] = theme
                self._custom_names[theme_id] = name
        overrides = data.get("overrides")
        if isinstance(overrides, dict):
            for theme_id, colors in overrides.items():
                if not isinstance(theme_id, str):
                    continue
                cleaned = _clean_colors(colors)
                if cleaned:
                    self._overrides[theme_id] = cleaned

    def save(self, path: Path | str | None = None) -> None:
        target = Path(path) if path is not None else self._path
        if target is None:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2))
        if self._path is None:
            self._path = target

    def load(self, path: Path | str | None = None) -> None:
        target = Path(path) if path is not None else self._path
        if target is None:
            return
        try:
            data = json.loads(target.read_text())
        except (OSError, ValueError):
            self.from_dict({})
            return
        self.from_dict(data)
