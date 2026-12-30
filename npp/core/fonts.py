"""Editor font model (core, platform-agnostic).

T1 optimization: font selection for the editor, defaulting to a monospace
family.  Everything here is pure data plus deterministic normalization so the
choice can be persisted in :class:`~npp.core.settings.AppSettings` and unit
tested without a font database.

The actual ``QFont`` construction happens in :mod:`npp.ui.fonts` (UI layer),
which owns the ``QFontDatabase`` interaction.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping, Sequence

#: default family -- the generic CSS/Scilab name every platform resolves.
DEFAULT_FONT_FAMILY = "Monospace"
#: default point size (matches the original hard-coded ``QFont("Monospace", 11)``).
DEFAULT_FONT_SIZE = 11
MIN_FONT_SIZE = 6
MAX_FONT_SIZE = 72

#: Preferred monospace families, in order of preference.  ``pick_monospace``
#: chooses the first one actually present in the font database.
FALLBACK_MONOSPACE_FAMILIES: tuple[str, ...] = (
    "Monospace",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Consolas",
    "Courier New",
    "Menlo",
    "Andale Mono",
    "FreeMono",
    "Lucida Console",
    "Courier",
)


def _coerce_size(value: object) -> int:
    """Return a sane int size (defaults to ``DEFAULT_FONT_SIZE``)."""
    if isinstance(value, bool):
        return DEFAULT_FONT_SIZE
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except (TypeError, ValueError):
            return DEFAULT_FONT_SIZE
    return DEFAULT_FONT_SIZE


@dataclass(frozen=True)
class EditorFont:
    """The editor typeface: family + point size + fixed-pitch preference."""

    family: str = DEFAULT_FONT_FAMILY
    size: int = DEFAULT_FONT_SIZE
    fixed_pitch: bool = True

    def normalized(self) -> "EditorFont":
        """Clamp every field into a valid range (never raises)."""
        family = (self.family or "").strip() or DEFAULT_FONT_FAMILY
        size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, _coerce_size(self.size)))
        return EditorFont(family=family, size=size, fixed_pitch=bool(self.fixed_pitch))

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_font(data: object) -> EditorFont:
    """Coerce ``None`` / :class:`EditorFont` / dict into a valid font."""
    if isinstance(data, EditorFont):
        return data.normalized()
    if isinstance(data, Mapping):
        return EditorFont(
            family=str(data.get("family") or ""),
            size=_coerce_size(data.get("size")),
            fixed_pitch=bool(data.get("fixed_pitch", True)),
        ).normalized()
    return EditorFont()


def is_monospace(family: str, monospace_families: Sequence[str]) -> bool:
    """Case-insensitive membership test against a fixed-pitch family list."""
    target = (family or "").strip().lower()
    if not target:
        return False
    return any(target == (candidate or "").strip().lower() for candidate in monospace_families)


def monospace_names(available: Sequence[str]) -> list[str]:
    """Deduplicate (case-insensitively) and sort a family list."""
    seen: set[str] = set()
    result: list[str] = []
    for family in available:
        key = (family or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append((family or "").strip())
    return sorted(result, key=str.lower)


def pick_monospace(requested: object, available: Sequence[str]) -> str:
    """Choose a usable monospace family.

    Resolution order:
    1. ``requested`` if it is present (case-insensitive) in ``available``;
    2. the first entry of :data:`FALLBACK_MONOSPACE_FAMILIES` found in
       ``available``;
    3. the first available family;
    4. :data:`DEFAULT_FONT_FAMILY` as the last resort.
    """
    if isinstance(requested, str):
        wanted = requested.strip()
        if wanted and is_monospace(wanted, available):
            # return the actual family name from the database.
            for family in available:
                if (family or "").strip().lower() == wanted.lower():
                    return (family or "").strip()
            return wanted
    normalized = [f.strip() for f in (available or []) if (f or "").strip()]
    for fallback in FALLBACK_MONOSPACE_FAMILIES:
        if is_monospace(fallback, normalized):
            for family in normalized:
                if family.lower() == fallback.lower():
                    return family
    if normalized:
        return normalized[0]
    return DEFAULT_FONT_FAMILY
