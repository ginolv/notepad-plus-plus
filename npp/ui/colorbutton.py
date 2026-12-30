"""A small swatch button that picks a 0xRRGGBB colour (UI layer).

T2/T6: the preferences dialog needs colour pickers that stay testable under
``offscreen`` (where ``QColorDialog.exec`` would block).  The click handler
opens the native dialog only when a display server is available; tests drive
:meth:`ColorButton.apply_color` directly instead.
"""
from __future__ import annotations

import os

from npp.qt import QApplication, QColor, QColorDialog, QPushButton, pyqtSignal

from ..core.highlight import color_to_hex, hex_to_color, normalize_color


def _headless() -> bool:
    return (
        QApplication.platformName() == "offscreen"
        or os.environ.get("NPP_HEADLESS") == "1"
    )


class ColorButton(QPushButton):
    """A button that shows a colour swatch and lets the user change it."""

    color_changed = pyqtSignal(int)

    def __init__(self, color: int = 0xFFFFFF, label: str = "", parent=None) -> None:
        super().__init__(parent)
        # accept both an int colour and a "#RRGGBB" string.
        parsed = hex_to_color(color) if isinstance(color, str) else normalize_color(color)
        self._color = parsed if parsed is not None else 0xFFFFFF
        self.setFixedWidth(96)
        self.clicked.connect(self._on_click)
        self.apply_color(self._color)

    def color(self) -> int:
        return self._color

    def set_color(self, color: int) -> None:
        self.apply_color(color)

    def apply_color(self, color: int) -> None:
        """Set the swatch and notify listeners (no native dialog)."""
        parsed = normalize_color(color)
        if parsed is None:
            return
        self._color = parsed
        hexed = color_to_hex(parsed)
        self.setText(hexed)
        self.setStyleSheet(
            f"background-color: {hexed}; border: 1px solid palette(mid);"
        )
        # no listeners during __init__ -- connections come after construction.
        self.color_changed.emit(self._color)

    def _on_click(self) -> None:
        if _headless():  # pragma: no cover - offscreen tests use apply_color
            return
        chosen = QColorDialog.getColor(QColor(self._color), self, "Choose colour")
        if chosen.isValid():
            self.apply_color(chosen.rgb() & 0xFFFFFF)
