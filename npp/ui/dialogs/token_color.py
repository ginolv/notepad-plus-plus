"""Token highlight colour chooser (UI layer, non-modal friendly).

T2: "Style All Occurrences..." lets the user pick the exact highlight colour.
In a real session this opens the native ``QColorDialog``; under ``offscreen``
(where ``exec`` would block) it cycles deterministically through the preset
swatches so tests can exercise the set/update/clear flow without a display.
"""
from __future__ import annotations

import os

from npp.qt import QApplication, QColor, QColorDialog

from ...core.highlight import (
    PRESET_HIGHLIGHT_COLORS,
    hex_to_color,
    next_preset_color,
)


def _headless() -> bool:
    return (
        QApplication.platformName() == "offscreen"
        or os.environ.get("NPP_HEADLESS") == "1"
    )


def choose_highlight_color(parent=None, initial: int = 0xB4D7FF) -> int | None:
    """Return a chosen colour, or ``None`` when the user cancels."""
    current = hex_to_color(initial)
    if current is None:
        current = PRESET_HIGHLIGHT_COLORS[0]
    if _headless():  # pragma: no cover - offscreen tests get a deterministic pick
        index = PRESET_HIGHLIGHT_COLORS.index(current) if current in PRESET_HIGHLIGHT_COLORS else -1
        return next_preset_color(index + 1)
    chosen = QColorDialog.getColor(QColor(current), parent, "Choose highlight colour")
    if not chosen.isValid():
        return None
    return chosen.rgb() & 0xFFFFFF
