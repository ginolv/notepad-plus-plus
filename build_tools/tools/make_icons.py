#!/usr/bin/env python3
"""Generate the application icon set from the SVG design (M9 packaging).

Writes ``build_tools/icon/npp-256.png`` (and 128/64) so the PyInstaller spec and
the ``.desktop`` entry have a raster icon without shipping an SVG at runtime.
Run from the project root with ``.venv/bin/python build_tools/tools/make_icons.py``.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "build_tools" / "icon"

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">
  <rect x="0" y="0" width="256" height="256" rx="56" fill="#1e1e1e"/>
  <rect x="52" y="34" width="152" height="196" rx="18" fill="#fdfdfd"/>
  <rect x="52" y="34" width="152" height="34" rx="18" fill="#e8e8e8"/>
  <rect x="52" y="52" width="152" height="16" fill="#e8e8e8"/>
  <circle cx="80" cy="51" r="7" fill="#2e8b57"/>
  <circle cx="104" cy="51" r="7" fill="#cc0000"/>
  <rect x="78" y="100" width="100" height="12" rx="6" fill="#4a4a4a"/>
  <rect x="78" y="130" width="82" height="12" rx="6" fill="#8a8a8a"/>
  <rect x="78" y="160" width="92" height="12" rx="6" fill="#8a8a8a"/>
  <path d="M118 200 l18 -18 l22 22 l-18 18 z" fill="#2e8b57"/>
  <path d="M136 182 l22 22 l10 -10 l-22 -22 z" fill="#37b06a"/>
</svg>
"""


def render_png(size: int, path: Path) -> None:
    """Rasterize the SVG at a given size using Qt's SVG module."""
    from PyQt6.QtCore import QByteArray, QRectF, Qt
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(SVG.encode("utf-8")))
    if not renderer.isValid():
        raise SystemExit("SVG failed to parse")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    if not image.save(str(path)):
        raise SystemExit(f"failed to save {path}")
    print(f"wrote {path} ({size}x{size})")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "npp.svg").write_text(SVG, encoding="utf-8")
    for size in (256, 128, 64):
        render_png(size, OUT / f"npp-{size}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
