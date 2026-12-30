"""Semantic, theme-aware icons for *every* menu action (UI layer).

The editor used to give only ~27 hand-picked actions a Qt ``SP_*`` standard
pixmap; the rest of the menu tree (and therefore the Ribbon, which mirrors the
menus) had no icon at all.  This module supplies a coherent, hand-drawn icon
set instead:

* :func:`render_icon` paints a glyph into a 32x32 pixmap (drawing coordinates
  are a 16x16 grid, scaled x2) using the active theme's foreground/accent.
* :func:`glyph_for` maps a menu label to a glyph name -- an explicit table for
  the common commands plus ordered keyword rules and a never-empty fallback,
  so **no action can be left without an icon**.
* :func:`apply_menu_icons` walks a whole ``QMenuBar`` recursively (including
  sub-menu trigger actions) and assigns the icons, so menus and Ribbon share
  the exact same ``QAction`` objects and thus the same artwork.

The glyphs are deliberately simple line art: they stay legible at 16px in the
classic menu and at 22px in the Ribbon, and they follow light/dark skins
because they are re-rendered from the theme colours on every theme change.
"""
from __future__ import annotations

from npp.qt import (
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QPointF,
    QRectF,
    Qt,
)

# Drawing happens on a 16x16 grid; the real pixmap is 32x32 for crisp
# down-scaling to the 16px (menu) and 22px (Ribbon) icon sizes.
_GRID = 16.0
_SCALE = 2.0


# ---------------------------------------------------------------------------
# painter primitives
# ---------------------------------------------------------------------------
def _pen(p: QPainter, color, width: float = 1.5):
    p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    return p


def _line(p: QPainter, c, x1: float, y1: float, x2: float, y2: float,
          w: float = 1.5) -> None:
    _pen(p, c, w)
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _rect(p: QPainter, c, x: float, y: float, w: float, h: float,
          r: float = 0.0, width: float = 1.5) -> None:
    _pen(p, c, width)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _fill(p: QPainter, c, x: float, y: float, w: float, h: float,
          r: float = 0.0) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _dot(p: QPainter, c, x: float, y: float, r: float = 1.2) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawEllipse(QPointF(x, y), r, r)


def _arrow(p: QPainter, c, x1: float, y1: float, x2: float, y2: float,
           w: float = 1.5, head: float = 3.0) -> None:
    """Line with an arrow head at (x2, y2)."""
    import math
    _line(p, c, x1, y1, x2, y2, w)
    ang = math.atan2(y2 - y1, x2 - x1)
    _line(p, c, x2, y2,
          x2 - head * math.cos(ang - 0.55), y2 - head * math.sin(ang - 0.55), w)
    _line(p, c, x2, y2,
          x2 - head * math.cos(ang + 0.55), y2 - head * math.sin(ang + 0.55), w)


def _page(p: QPainter, c, x: float = 3.0, y: float = 1.8, w: float = 10.0,
          h: float = 12.4, fold: float = 3.0) -> None:
    """A document outline with a folded top-right corner."""
    _pen(p, c)
    p.drawPolygon(QPointF(x, y), QPointF(x + w - fold, y),
                  QPointF(x + w, y + fold), QPointF(x + w, y + h),
                  QPointF(x, y + h), QPointF(x, y))
    _line(p, c, x + w - fold, y, x + w - fold, y + fold)
    _line(p, c, x + w - fold, y + fold, x + w, y + fold)


def _text_lines(p: QPainter, c, ys=(5.0, 8.0, 11.0), x: float = 5.0,
                end: float = 11.0) -> None:
    for y in ys:
        _line(p, c, x, y, end, y, 1.2)


def _magnifier(p: QPainter, c, cx: float = 6.8, cy: float = 6.8,
               r: float = 4.0) -> None:
    _pen(p, c, 1.6)
    p.drawEllipse(QPointF(cx, cy), r, r)
    _line(p, c, cx + r * 0.72, cy + r * 0.72, 13.6, 13.6, 1.8)


def _glyph_text(p: QPainter, c, s: str, size: int = 9, y: float = 11.5) -> None:
    """Draw a short glyph label (letter / 'Aa' / '#' / '1 2 3')."""
    from npp.qt import QFont

    f = QFont()
    f.setPointSize(size)
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    p.drawText(QRectF(0.5, 1.0, 15.0, 14.0), Qt.AlignmentFlag.AlignCenter, s)


# ---------------------------------------------------------------------------
# glyph library -- each draws in the 16x16 grid
# ---------------------------------------------------------------------------
def _g_new(p, fg, accent, letter):
    _page(p, fg, 2.5, 2.0, 9.5, 12.0)
    _dot(p, accent, 11.5, 11.5, 3.2)
    _line(p, Qt.GlobalColor.white, 11.5, 9.6, 11.5, 13.4, 1.4)
    _line(p, Qt.GlobalColor.white, 9.6, 11.5, 13.4, 11.5, 1.4)


def _g_open(p, fg, accent, letter):
    _pen(p, fg)
    p.drawPolygon(QPointF(1.5, 12.5), QPointF(1.5, 4.0), QPointF(5.5, 4.0),
                  QPointF(7.0, 5.5), QPointF(13.5, 5.5), QPointF(13.5, 12.5),
                  QPointF(1.5, 12.5))
    _fill(p, accent, 3.0, 6.5, 11.0, 4.5, 1.0)


def _g_save(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 12.0, 12.0, 1.0)
    _fill(p, accent, 4.5, 2.6, 7.0, 3.4, 0.6)
    _rect(p, fg, 4.5, 8.5, 7.0, 5.0, 0.6)
    _line(p, fg, 9.0, 2.8, 9.0, 5.6, 1.2)


def _g_save_as(p, fg, accent, letter):
    _g_save(p, fg, accent, letter)
    _dot(p, accent, 12.4, 12.4, 3.3)
    _line(p, Qt.GlobalColor.white, 11.0, 13.8, 13.8, 11.0, 1.2)
    _line(p, Qt.GlobalColor.white, 11.0, 13.8, 11.0, 12.6, 1.2)
    _line(p, Qt.GlobalColor.white, 11.0, 13.8, 12.2, 13.8, 1.2)


def _g_save_all(p, fg, accent, letter):
    _rect(p, fg, 1.5, 4.5, 9.0, 9.5, 0.8)
    _rect(p, fg, 5.0, 1.5, 9.5, 10.5, 0.8)
    _fill(p, accent, 7.0, 2.2, 5.5, 3.0, 0.5)


def _g_folder(p, fg, accent, letter):
    _pen(p, fg)
    p.drawPolygon(QPointF(1.5, 13.0), QPointF(1.5, 4.0), QPointF(6.0, 4.0),
                  QPointF(7.5, 5.5), QPointF(14.5, 5.5), QPointF(14.5, 13.0),
                  QPointF(1.5, 13.0))
    _line(p, accent, 4.0, 9.2, 12.0, 9.2, 1.4)


def _g_reload(p, fg, accent, letter):
    _pen(p, accent, 1.7)
    p.drawArc(QRectF(2.5, 2.5, 11.0, 11.0), 60 * 16, 260 * 16)
    _arrow(p, accent, 3.0, 5.0, 3.2, 2.4, 1.7, 3.0)


def _g_link(p, fg, accent, letter):
    _pen(p, fg, 1.8)
    p.drawArc(QRectF(1.5, 4.0, 7.0, 8.0), 90 * 16, 180 * 16)
    p.drawArc(QRectF(7.5, 4.0, 7.0, 8.0), -90 * 16, 180 * 16)
    _line(p, accent, 6.0, 8.0, 10.0, 8.0, 1.8)


def _g_rename(p, fg, accent, letter):
    _page(p, fg, 2.0, 2.0, 9.5, 12.0)
    _fill(p, accent, 9.0, 9.0, 5.5, 5.5, 0.8)
    _line(p, Qt.GlobalColor.white, 10.2, 13.0, 13.4, 10.0, 1.3)


def _g_delete(p, fg, accent, letter):
    _line(p, fg, 3.0, 4.0, 13.0, 4.0)
    _line(p, fg, 5.0, 4.0, 5.0, 2.4)
    _line(p, fg, 11.0, 4.0, 11.0, 2.4)
    _pen(p, fg)
    p.drawPolygon(QPointF(4.0, 4.5), QPointF(12.0, 4.5), QPointF(11.2, 14.0),
                  QPointF(4.8, 14.0), QPointF(4.0, 4.5))
    _line(p, accent, 6.4, 7.0, 6.8, 12.0, 1.1)
    _line(p, accent, 9.6, 7.0, 9.2, 12.0, 1.1)


def _g_close(p, fg, accent, letter):
    _line(p, accent, 4.0, 4.0, 12.0, 12.0, 2.0)
    _line(p, accent, 12.0, 4.0, 4.0, 12.0, 2.0)


def _g_close_all(p, fg, accent, letter):
    _rect(p, fg, 1.5, 3.0, 9.0, 9.0, 0.8)
    _g_close(p, fg, accent, letter)
    _line(p, accent, 9.2, 9.2, 14.0, 14.0, 1.8)
    _line(p, accent, 14.0, 9.2, 9.2, 14.0, 1.8)


def _g_exit(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 8.0, 12.0, 0.8)
    _arrow(p, accent, 6.5, 8.0, 14.0, 8.0, 1.8, 3.0)
    _line(p, fg, 4.0, 6.0, 4.0, 10.0, 1.2)


def _g_clock(p, fg, accent, letter):
    _pen(p, fg, 1.5)
    p.drawEllipse(QPointF(8.0, 8.0), 5.8, 5.8)
    _line(p, accent, 8.0, 8.0, 8.0, 4.4, 1.5)
    _line(p, accent, 8.0, 8.0, 10.8, 9.4, 1.5)


def _g_history(p, fg, accent, letter):
    _pen(p, fg, 1.5)
    p.drawArc(QRectF(2.0, 2.0, 12.0, 12.0), 45 * 16, 300 * 16)
    _line(p, fg, 8.0, 4.5, 8.0, 8.2, 1.4)
    _line(p, accent, 8.0, 8.2, 11.0, 9.8, 1.4)
    _arrow(p, accent, 2.0, 5.0, 3.5, 2.6, 1.4, 2.4)


def _g_undo(p, fg, accent, letter):
    _pen(p, accent, 1.7)
    p.drawArc(QRectF(2.0, 5.0, 10.0, 9.0), 0, 180 * 16)
    _arrow(p, accent, 3.0, 9.2, 2.6, 4.2, 1.7, 3.2)


def _g_redo(p, fg, accent, letter):
    _pen(p, accent, 1.7)
    p.drawArc(QRectF(4.0, 5.0, 10.0, 9.0), 0, 180 * 16)
    _arrow(p, accent, 13.0, 9.2, 13.4, 4.2, 1.7, 3.2)


def _g_scissors(p, fg, accent, letter):
    _pen(p, fg, 1.4)
    p.drawEllipse(QPointF(4.6, 12.4), 1.9, 1.9)
    p.drawEllipse(QPointF(11.4, 12.4), 1.9, 1.9)
    _line(p, accent, 5.6, 11.0, 12.4, 2.6, 1.4)
    _line(p, accent, 10.4, 11.0, 3.6, 2.6, 1.4)


def _g_copy(p, fg, accent, letter):
    _rect(p, fg, 5.0, 4.5, 9.0, 10.0, 0.8)
    _pen(p, fg)
    p.drawPolygon(QPointF(2.0, 11.5), QPointF(2.0, 2.0), QPointF(10.0, 2.0),
                  QPointF(10.0, 4.5), QPointF(5.0, 4.5), QPointF(5.0, 11.5),
                  QPointF(2.0, 11.5))
    _line(p, accent, 7.0, 8.0, 12.0, 8.0, 1.2)


def _g_paste(p, fg, accent, letter):
    _rect(p, fg, 3.0, 3.5, 10.0, 11.0, 0.8)
    _rect(p, accent, 5.5, 1.5, 5.0, 3.0, 0.5, 1.4)
    _line(p, fg, 5.5, 7.5, 10.5, 7.5, 1.2)
    _line(p, fg, 5.5, 10.5, 9.0, 10.5, 1.2)


def _g_select_all(p, fg, accent, letter):
    _rect(p, accent, 2.0, 2.5, 12.0, 11.0, 0.6, 1.8)
    _line(p, fg, 4.5, 6.0, 11.5, 6.0, 1.2)
    _line(p, fg, 4.5, 9.0, 11.5, 9.0, 1.2)


def _g_code(p, fg, accent, letter):
    _arrow(p, accent, 6.0, 4.0, 2.6, 8.0, 1.6, 2.4)
    _arrow(p, accent, 6.0, 12.0, 2.6, 8.0, 1.6, 2.0)
    _arrow(p, fg, 10.0, 4.0, 13.4, 8.0, 1.6, 2.4)
    _arrow(p, fg, 10.0, 12.0, 13.4, 8.0, 1.6, 2.0)


def _g_snippet(p, fg, accent, letter):
    _g_code(p, fg, accent, letter)
    _dot(p, accent, 8.0, 13.4, 1.8)


def _g_cursor(p, fg, accent, letter):
    _line(p, accent, 8.0, 2.0, 8.0, 14.0, 2.0)
    _line(p, fg, 5.5, 3.4, 8.0, 2.0, 1.4)
    _line(p, fg, 10.5, 3.4, 8.0, 2.0, 1.4)
    _line(p, fg, 5.5, 12.6, 8.0, 14.0, 1.4)
    _line(p, fg, 10.5, 12.6, 8.0, 14.0, 1.4)


def _g_duplicate(p, fg, accent, letter):
    _rect(p, fg, 2.0, 5.5, 9.0, 8.5, 0.8)
    _rect(p, accent, 5.0, 2.0, 9.0, 8.5, 0.8, 1.7)


def _g_move_up(p, fg, accent, letter):
    _text_lines(p, fg, (6.0, 9.0, 12.0))
    _arrow(p, accent, 3.0, 12.0, 3.0, 3.0, 1.8, 2.6)


def _g_move_down(p, fg, accent, letter):
    _text_lines(p, fg, (4.0, 7.0, 10.0))
    _arrow(p, accent, 13.0, 4.0, 13.0, 13.0, 1.8, 2.6)


def _g_split_lines(p, fg, accent, letter):
    _line(p, fg, 2.0, 5.0, 13.5, 5.0, 1.6)
    _line(p, fg, 2.0, 11.0, 13.5, 11.0, 1.6)
    _arrow(p, accent, 8.0, 2.0, 8.0, 14.0, 1.6, 2.4)


def _g_join_lines(p, fg, accent, letter):
    _line(p, fg, 2.0, 5.0, 6.0, 5.0, 1.5)
    _line(p, fg, 2.0, 11.0, 6.0, 11.0, 1.5)
    _arrow(p, accent, 6.0, 5.0, 12.5, 8.0, 1.5, 2.6)
    _arrow(p, accent, 6.0, 11.0, 12.5, 8.0, 1.5, 2.6)


def _g_transpose(p, fg, accent, letter):
    _arrow(p, fg, 2.5, 4.5, 13.0, 11.5, 1.6, 3.0)
    _arrow(p, accent, 2.5, 11.5, 13.0, 4.5, 1.6, 3.0)


def _g_calendar(p, fg, accent, letter):
    _rect(p, fg, 2.0, 3.5, 12.0, 10.5, 1.0)
    _line(p, fg, 2.0, 6.5, 14.0, 6.5, 1.3)
    _line(p, fg, 5.0, 1.8, 5.0, 4.5, 1.5)
    _line(p, fg, 11.0, 1.8, 11.0, 4.5, 1.5)
    _fill(p, accent, 6.0, 9.0, 4.0, 3.0, 0.6)


def _g_column(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.5, 12.0, 11.0, 0.6)
    _line(p, accent, 6.0, 2.5, 6.0, 13.5, 1.4)
    _line(p, fg, 10.0, 2.5, 10.0, 13.5, 1.2)
    _line(p, fg, 2.0, 6.2, 14.0, 6.2, 1.2)
    _line(p, fg, 2.0, 9.8, 14.0, 9.8, 1.2)


def _g_random(p, fg, accent, letter):
    _rect(p, fg, 2.5, 2.5, 11.0, 11.0, 2.0)
    _dot(p, accent, 5.4, 5.4, 1.2)
    _dot(p, accent, 10.6, 5.4, 1.2)
    _dot(p, accent, 8.0, 8.0, 1.2)
    _dot(p, accent, 5.4, 10.6, 1.2)
    _dot(p, accent, 10.6, 10.6, 1.2)


def _g_find(p, fg, accent, letter):
    _magnifier(p, fg)
    _dot(p, accent, 6.8, 6.8, 1.2)


def _g_find_next(p, fg, accent, letter):
    _magnifier(p, fg, 6.2, 6.0, 3.6)
    _arrow(p, accent, 12.0, 9.5, 12.0, 14.0, 1.6, 2.4)


def _g_find_prev(p, fg, accent, letter):
    _magnifier(p, fg, 6.2, 6.0, 3.6)
    _arrow(p, accent, 12.0, 14.0, 12.0, 9.5, 1.6, 2.4)


def _g_replace(p, fg, accent, letter):
    _line(p, fg, 2.0, 5.0, 11.0, 5.0, 1.4)
    _arrow(p, accent, 11.0, 5.0, 13.5, 5.0, 1.4, 2.2)
    _line(p, fg, 13.5, 11.0, 4.5, 11.0, 1.4)
    _arrow(p, accent, 4.5, 11.0, 2.0, 11.0, 1.4, 2.2)


def _g_find_files(p, fg, accent, letter):
    _magnifier(p, fg, 6.0, 6.0, 3.4)
    p.save()
    p.translate(2.5, 6.0)
    p.scale(0.6, 0.6)
    try:
        _g_folder(p, accent, accent, None)
    finally:
        p.restore()


def _g_goto(p, fg, accent, letter):
    _text_lines(p, fg, (4.0, 8.0, 12.0), 2.0, 10.0)
    _arrow(p, accent, 10.5, 8.0, 14.2, 8.0, 1.7, 2.6)


def _g_bookmark(p, fg, accent, letter):
    _pen(p, accent, 1.5)
    p.drawPolygon(QPointF(4.0, 2.0), QPointF(12.0, 2.0), QPointF(12.0, 14.0),
                  QPointF(8.0, 11.0), QPointF(4.0, 14.0), QPointF(4.0, 2.0))


def _g_bookmark_next(p, fg, accent, letter):
    _g_bookmark(p, fg, accent, letter)
    _arrow(p, fg, 8.0, 12.0, 14.0, 12.0, 1.4, 2.2)


def _g_bookmark_clear(p, fg, accent, letter):
    _g_bookmark(p, fg, fg, letter)
    _line(p, accent, 5.0, 4.0, 11.0, 10.0, 1.6)
    _line(p, accent, 11.0, 4.0, 5.0, 10.0, 1.6)


def _g_brace(p, fg, accent, letter):
    _pen(p, fg, 1.7)
    p.drawArc(QRectF(2.0, 2.5, 5.0, 11.0), 90 * 16, 180 * 16)
    p.drawArc(QRectF(9.0, 2.5, 5.0, 11.0), -90 * 16, 180 * 16)
    _dot(p, accent, 8.0, 8.0, 1.4)


def _g_highlight(p, fg, accent, letter):
    _fill(p, accent, 1.5, 10.0, 13.0, 3.5, 1.0)
    _line(p, fg, 4.0, 9.0, 10.0, 2.5, 2.2)
    _dot(p, fg, 4.0, 9.6, 1.4)


def _g_clear(p, fg, accent, letter):
    _rect(p, fg, 2.0, 4.0, 10.0, 9.0, 1.0)
    _line(p, accent, 9.0, 9.0, 14.0, 14.0, 1.7)
    _line(p, accent, 14.0, 9.0, 9.0, 14.0, 1.7)


def _g_marker(p, fg, accent, letter):
    _fill(p, accent, 2.0, 10.0, 11.0, 3.5, 1.2)
    _pen(p, fg, 1.5)
    p.drawPolygon(QPointF(8.0, 2.0), QPointF(13.5, 8.0), QPointF(9.5, 10.0),
                  QPointF(6.5, 8.0), QPointF(8.0, 2.0))


def _g_color(p, fg, accent, letter):
    for i, (c, x, y) in enumerate(((accent, 5.0, 5.0), (fg, 10.0, 5.0),
                                   (accent, 5.0, 10.5), (fg, 10.0, 10.5))):
        _fill(p, c, x - 2.0, y - 2.0, 4.0, 4.0, 1.6)
    _pen(p, fg, 1.2)
    p.drawEllipse(QPointF(8.0, 8.0), 6.4, 6.4)


def _g_fix(p, fg, accent, letter):
    _line(p, fg, 3.0, 13.0, 11.0, 5.0, 2.2)
    _pen(p, accent, 1.6)
    p.drawArc(QRectF(8.0, 1.5, 6.5, 6.5), 200 * 16, 280 * 16)
    _dot(p, accent, 3.0, 13.0, 1.6)


def _g_diagnostics(p, fg, accent, letter):
    _rect(p, fg, 2.5, 2.0, 11.0, 12.0, 1.0)
    _line(p, accent, 4.8, 6.0, 6.2, 7.4, 1.4)
    _line(p, accent, 6.2, 7.4, 9.5, 4.8, 1.4)
    _line(p, fg, 4.8, 10.0, 11.2, 10.0, 1.2)
    _line(p, fg, 4.8, 12.2, 9.0, 12.2, 1.2)


def _g_line_numbers(p, fg, accent, letter):
    _line(p, accent, 3.0, 3.0, 3.0, 13.0, 1.6)
    _text_lines(p, fg, (4.2, 8.0, 11.8), 6.0, 13.0)


def _g_wrap(p, fg, accent, letter):
    _line(p, fg, 2.0, 4.0, 11.5, 4.0, 1.5)
    _arrow(p, accent, 11.5, 4.0, 12.5, 7.5, 1.5, 2.4)
    _line(p, accent, 12.5, 7.5, 3.0, 7.5, 1.5)
    _line(p, fg, 3.0, 11.0, 12.5, 11.0, 1.5)


def _g_pin(p, fg, accent, letter):
    _pen(p, accent, 1.6)
    p.drawPolygon(QPointF(5.0, 2.0), QPointF(11.0, 2.0), QPointF(11.0, 7.0),
                  QPointF(8.0, 10.0), QPointF(5.0, 7.0), QPointF(5.0, 2.0))
    _line(p, fg, 8.0, 10.0, 8.0, 14.0, 1.5)


def _g_ribbon(p, fg, accent, letter):
    _rect(p, fg, 1.5, 2.0, 13.0, 12.0, 0.8)
    _line(p, fg, 1.5, 5.5, 14.5, 5.5, 1.3)
    _fill(p, accent, 2.2, 2.6, 3.6, 2.4, 0.4)
    for x in (4.0, 7.0, 10.0, 13.0):
        _rect(p, fg, x - 0.9, 7.0, 1.8, 5.4, 0.4, 1.0)


def _g_panel(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.5, 12.0, 11.0, 0.8)
    _line(p, accent, 6.5, 2.5, 6.5, 13.5, 1.6)
    _line(p, fg, 9.0, 5.5, 12.0, 5.5, 1.1)
    _line(p, fg, 9.0, 8.0, 12.0, 8.0, 1.1)
    _line(p, fg, 9.0, 10.5, 11.0, 10.5, 1.1)


def _g_outline(p, fg, accent, letter):
    _line(p, fg, 3.0, 3.0, 3.0, 13.0, 1.3)
    for y in (4.0, 8.0, 12.0):
        _line(p, fg, 3.0, y, 6.0, y, 1.3)
        _rect(p, accent, 6.0, y - 1.2, 6.5, 2.4, 0.6, 1.1)


def _g_vim(p, fg, accent, letter):
    _rect(p, accent, 2.0, 3.0, 12.0, 10.0, 1.6, 1.6)
    _glyph_text(p, Qt.GlobalColor.white, "V", 8)


def _g_whitespace(p, fg, accent, letter):
    for x, y in ((3.0, 5.0), (7.0, 5.0), (11.0, 5.0), (5.0, 10.0), (9.0, 10.0)):
        _dot(p, accent, x, y, 1.1)
    _line(p, fg, 2.0, 13.0, 14.0, 13.0, 1.2)


def _g_eol(p, fg, accent, letter):
    _line(p, fg, 2.0, 4.0, 10.0, 4.0, 1.4)
    _line(p, accent, 10.0, 4.0, 10.0, 12.0, 1.7)
    _arrow(p, accent, 10.0, 12.0, 5.0, 12.0, 1.6, 2.6)
    _line(p, fg, 2.0, 8.0, 7.0, 8.0, 1.4)


def _g_fullscreen(p, fg, accent, letter):
    for x1, y1, x2, y2, x3, y3 in (
        (2.0, 6.0, 2.0, 2.0, 6.0, 2.0),
        (10.0, 2.0, 14.0, 2.0, 14.0, 6.0),
        (14.0, 10.0, 14.0, 14.0, 10.0, 14.0),
        (6.0, 14.0, 2.0, 14.0, 2.0, 10.0),
    ):
        _line(p, accent, x1, y1, x2, y2, 1.6)
        _line(p, accent, x2, y2, x3, y3, 1.6)


def _g_zen(p, fg, accent, letter):
    _pen(p, accent, 1.6)
    p.drawArc(QRectF(2.5, 2.0, 11.0, 12.0), 60 * 16, 240 * 16)
    _pen(p, fg, 1.4)
    p.drawArc(QRectF(5.0, 2.0, 11.0, 12.0), -120 * 16, 240 * 16)


def _g_zoom(p, fg, accent, letter, sign: str = "+"):
    _magnifier(p, fg, 6.5, 6.5, 4.2)
    _line(p, accent, 4.4, 6.5, 8.6, 6.5, 1.4)
    if sign == "+":
        _line(p, accent, 6.5, 4.4, 6.5, 8.6, 1.4)
    elif sign == "=":
        _line(p, accent, 4.4, 8.0, 8.6, 8.0, 1.2)


def _g_zoom_in(p, fg, accent, letter):
    _g_zoom(p, fg, accent, letter, "+")


def _g_zoom_out(p, fg, accent, letter):
    _g_zoom(p, fg, accent, letter, "-")


def _g_zoom_reset(p, fg, accent, letter):
    _g_zoom(p, fg, accent, letter, "=")


def _g_indent_guide(p, fg, accent, letter):
    for x in (3.5, 7.0, 10.5):
        _line(p, accent, x, 2.0, x, 14.0, 1.2)
    for y in (4.0, 8.0, 12.0):
        _line(p, fg, 4.0, y, 13.0, y, 1.2)


def _g_hide_lines(p, fg, accent, letter):
    _line(p, fg, 2.0, 4.0, 13.0, 4.0, 1.3)
    _line(p, fg, 2.0, 12.0, 13.0, 12.0, 1.3)
    _line(p, accent, 2.0, 8.0, 6.0, 8.0, 1.6)
    _line(p, accent, 10.0, 8.0, 14.0, 8.0, 1.6)
    _dot(p, accent, 8.0, 8.0, 1.2)


def _g_label(p, fg, accent, letter):
    _pen(p, accent, 1.5)
    p.drawPolygon(QPointF(2.0, 3.0), QPointF(9.0, 3.0), QPointF(14.0, 8.0),
                  QPointF(9.0, 13.0), QPointF(2.0, 13.0), QPointF(2.0, 3.0))
    _dot(p, fg, 5.5, 8.0, 1.3)


def _g_split_view(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.5, 12.0, 11.0, 0.8)
    _line(p, accent, 8.0, 2.5, 8.0, 13.5, 2.0)


def _g_minimap(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 9.0, 12.0, 0.6)
    _rect(p, accent, 9.0, 4.0, 5.0, 8.0, 0.6, 1.4)
    for y in (5.5, 7.5, 9.5):
        _line(p, fg, 10.2, y, 12.8, y, 0.9)


def _g_workspace(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 12.0, 12.0, 0.8)
    _fill(p, accent, 2.6, 2.6, 3.4, 10.8, 0.4)
    _line(p, fg, 6.6, 8.0, 13.4, 8.0, 1.2)


def _g_fold(p, fg, accent, letter):
    _line(p, fg, 3.0, 3.0, 3.0, 13.0, 1.3)
    for y in (4.0, 8.0, 12.0):
        _line(p, fg, 3.0, y, 6.0, y, 1.3)
    _rect(p, accent, 6.0, 6.4, 7.0, 3.2, 0.6, 1.3)


def _g_fold_all(p, fg, accent, letter):
    _arrow(p, accent, 3.0, 3.0, 3.0, 7.0, 1.6, 2.4)
    _arrow(p, accent, 13.0, 13.0, 13.0, 9.0, 1.6, 2.4)
    _line(p, fg, 3.0, 8.0, 13.0, 8.0, 1.4)


def _g_unfold_all(p, fg, accent, letter):
    _arrow(p, accent, 3.0, 7.0, 3.0, 3.0, 1.6, 2.4)
    _arrow(p, accent, 13.0, 9.0, 13.0, 13.0, 1.6, 2.4)
    _line(p, fg, 3.0, 8.0, 13.0, 8.0, 1.4)


def _g_language(p, fg, accent, letter):
    _pen(p, fg, 1.4)
    p.drawEllipse(QPointF(8.0, 8.0), 6.0, 6.0)
    p.drawEllipse(QPointF(8.0, 8.0), 2.6, 6.0)
    _line(p, accent, 2.2, 8.0, 13.8, 8.0, 1.3)


def _g_letter(p, fg, accent, letter):
    _fill(p, accent, 2.0, 2.0, 12.0, 12.0, 2.4)
    _glyph_text(p, Qt.GlobalColor.white, letter or "A", 9)


def _g_definition(p, fg, accent, letter):
    _dot(p, accent, 3.0, 8.0, 1.8)
    _arrow(p, fg, 4.6, 8.0, 12.5, 8.0, 1.6, 2.8)
    _rect(p, fg, 11.0, 4.5, 3.5, 7.0, 0.6, 1.2)


def _g_references(p, fg, accent, letter):
    for y in (3.5, 8.0, 12.5):
        _dot(p, accent, 3.5, y, 1.2)
        _line(p, fg, 6.0, y, 13.0, y, 1.3)


def _g_symbols(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 12.0, 12.0, 0.8)
    for y in (5.0, 8.0, 11.0):
        _dot(p, accent, 4.5, y, 1.0)
        _line(p, fg, 6.5, y, 12.0, y, 1.1)


def _g_hover(p, fg, accent, letter):
    _cursor_arrow(p, accent)
    _rect(p, fg, 6.0, 7.0, 8.5, 6.0, 1.2, 1.2)
    _line(p, fg, 8.0, 10.0, 12.5, 10.0, 1.0)
    _line(p, fg, 8.0, 12.0, 11.0, 12.0, 1.0)


def _cursor_arrow(p, c) -> None:
    _pen(p, c, 1.2)
    p.drawPolygon(QPointF(2.0, 2.0), QPointF(2.0, 11.0), QPointF(4.6, 8.6),
                  QPointF(6.4, 13.0), QPointF(8.0, 12.2), QPointF(6.2, 8.0),
                  QPointF(9.6, 8.0), QPointF(2.0, 2.0))


def _g_completion(p, fg, accent, letter):
    _rect(p, accent, 2.0, 2.5, 12.0, 11.0, 1.0, 1.5)
    for y in (5.5, 8.5, 11.5):
        _line(p, fg, 4.0, y, 12.0, y, 1.2)


def _g_format(p, fg, accent, letter):
    for y, end in ((4.0, 13.0), (7.0, 9.0), (10.0, 13.0), (13.0, 8.0)):
        _line(p, accent if y == 7.0 else fg, 3.0, y, end, y, 1.4)


def _g_comment(p, fg, accent, letter):
    _line(p, accent, 4.0, 3.0, 2.6, 13.0, 1.5)
    _line(p, accent, 10.5, 3.0, 9.1, 13.0, 1.5)
    _line(p, fg, 2.0, 6.0, 13.0, 6.0, 1.2)
    _line(p, fg, 2.0, 10.0, 13.0, 10.0, 1.2)


def _g_case(p, fg, accent, letter):
    _glyph_text(p, accent, "Aa", 10)


def _g_encoding(p, fg, accent, letter):
    _glyph_text(p, fg, "01", 9)
    _line(p, accent, 2.0, 13.0, 14.0, 13.0, 1.4)


def _g_eol_convert(p, fg, accent, letter):
    _glyph_text(p, fg, "¶", 11)
    _dot(p, accent, 12.5, 12.0, 1.8)


def _g_spaces_tabs(p, fg, accent, letter):
    _line(p, fg, 2.0, 5.0, 13.0, 5.0, 1.3)
    _arrow(p, accent, 3.0, 11.0, 13.0, 11.0, 1.6, 2.6)
    _dot(p, fg, 6.5, 5.0, 1.0)
    _dot(p, fg, 9.5, 5.0, 1.0)


def _g_trim(p, fg, accent, letter):
    _line(p, fg, 2.0, 6.0, 9.0, 6.0, 1.4)
    _line(p, fg, 2.0, 10.0, 9.0, 10.0, 1.4)
    _line(p, accent, 11.0, 3.0, 11.0, 13.0, 1.7)
    _arrow(p, accent, 13.5, 8.0, 11.0, 8.0, 1.4, 2.0)


def _g_sort(p, fg, accent, letter):
    _glyph_text(p, fg, "A", 9)
    _arrow(p, accent, 9.0, 4.0, 14.0, 4.0, 1.5, 2.4)
    _line(p, fg, 3.0, 11.5, 13.0, 11.5, 1.2)
    _line(p, fg, 3.0, 13.5, 9.0, 13.5, 1.2)


def _g_macro(p, fg, accent, letter):
    _dot(p, accent, 5.0, 8.0, 4.2)
    _pen(p, fg, 1.4)
    p.drawEllipse(QPointF(5.0, 8.0), 5.6, 5.6)
    _line(p, fg, 11.0, 8.0, 14.0, 8.0, 1.3)


def _g_ai(p, fg, accent, letter):
    _pen(p, accent, 1.4)
    p.drawPolygon(QPointF(8.0, 1.5), QPointF(9.6, 6.4), QPointF(14.5, 8.0),
                  QPointF(9.6, 9.6), QPointF(8.0, 14.5), QPointF(6.4, 9.6),
                  QPointF(1.5, 8.0), QPointF(6.4, 6.4), QPointF(8.0, 1.5))


def _g_git(p, fg, accent, letter):
    _dot(p, fg, 4.0, 3.5, 1.9)
    _dot(p, accent, 4.0, 12.5, 1.9)
    _dot(p, fg, 12.0, 6.0, 1.9)
    _line(p, fg, 4.0, 5.4, 4.0, 10.6, 1.4)
    _pen(p, fg, 1.4)
    p.drawArc(QRectF(4.0, 2.0, 9.0, 9.0), 0, 90 * 16)


def _g_lock(p, fg, accent, letter):
    _rect(p, fg, 3.0, 7.0, 10.0, 7.0, 1.2)
    _pen(p, accent, 1.5)
    p.drawArc(QRectF(5.0, 2.0, 6.0, 7.0), 0, 180 * 16)
    _dot(p, accent, 8.0, 10.5, 1.3)


def _g_hash(p, fg, accent, letter):
    _glyph_text(p, accent, "#", 11)


def _g_extension(p, fg, accent, letter):
    _pen(p, accent, 1.5)
    p.drawPolygon(QPointF(2.0, 3.0), QPointF(6.5, 3.0), QPointF(6.5, 5.0),
                  QPointF(9.5, 5.0), QPointF(9.5, 3.0), QPointF(14.0, 3.0),
                  QPointF(14.0, 8.0), QPointF(9.5, 8.0), QPointF(9.5, 10.0),
                  QPointF(6.5, 10.0), QPointF(6.5, 13.0), QPointF(2.0, 13.0),
                  QPointF(2.0, 3.0))


def _g_udl(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.0, 12.0, 12.0, 1.0)
    _line(p, accent, 4.5, 5.0, 11.5, 5.0, 1.6)
    _line(p, fg, 4.5, 8.0, 9.0, 8.0, 1.3)
    _line(p, accent, 4.5, 11.0, 11.5, 11.0, 1.3)


def _g_theme(p, fg, accent, letter):
    _dot(p, accent, 6.0, 8.0, 4.4)
    _fill(p, fg, 7.0, 3.6, 7.0, 8.8, 4.0)


def _g_preferences(p, fg, accent, letter):
    for y in (4.0, 8.0, 12.0):
        _line(p, fg, 2.0, y, 14.0, y, 1.3)
    _dot(p, accent, 5.0, 4.0, 1.9)
    _dot(p, accent, 11.0, 8.0, 1.9)
    _dot(p, accent, 6.5, 12.0, 1.9)


def _g_command(p, fg, accent, letter):
    _rect(p, fg, 2.0, 2.5, 12.0, 11.0, 1.0)
    _line(p, accent, 4.0, 6.0, 6.5, 8.0, 1.4)
    _line(p, accent, 6.5, 8.0, 4.0, 10.0, 1.4)
    _line(p, fg, 8.0, 10.5, 12.0, 10.5, 1.3)


def _g_breakpoint(p, fg, accent, letter):
    _dot(p, accent, 8.0, 8.0, 5.2)
    _pen(p, Qt.GlobalColor.white, 1.3)
    p.drawEllipse(QPointF(8.0, 8.0), 2.6, 2.6)


def _g_run(p, fg, accent, letter):
    _pen(p, accent, 1.4)
    p.drawPolygon(QPointF(4.0, 2.5), QPointF(13.5, 8.0), QPointF(4.0, 13.5),
                  QPointF(4.0, 2.5))
    p.setBrush(accent)


def _g_stop(p, fg, accent, letter):
    _fill(p, accent, 3.5, 3.5, 9.0, 9.0, 1.0)


def _g_step(p, fg, accent, letter, direction: str = "into"):
    _dot(p, accent, 8.0, 11.5, 2.0)
    if direction == "into":
        _arrow(p, fg, 8.0, 2.0, 8.0, 8.5, 1.6, 2.6)
    elif direction == "over":
        _pen(p, fg, 1.5)
        p.drawArc(QRectF(3.0, 2.0, 10.0, 9.0), 180 * 16, 180 * 16)
        _arrow(p, fg, 13.0, 6.5, 13.0, 9.0, 1.5, 2.2)
    else:
        _arrow(p, fg, 8.0, 9.0, 8.0, 2.0, 1.6, 2.6)


def _g_step_into(p, fg, accent, letter):
    _g_step(p, fg, accent, letter, "into")


def _g_step_over(p, fg, accent, letter):
    _g_step(p, fg, accent, letter, "over")


def _g_step_out(p, fg, accent, letter):
    _g_step(p, fg, accent, letter, "out")


def _g_update(p, fg, accent, letter):
    _line(p, fg, 2.0, 3.0, 14.0, 3.0, 1.5)
    _arrow(p, accent, 8.0, 5.0, 8.0, 12.0, 1.8, 3.0)
    _line(p, accent, 4.0, 13.0, 12.0, 13.0, 1.5)


def _g_about(p, fg, accent, letter):
    _pen(p, accent, 1.5)
    p.drawEllipse(QPointF(8.0, 8.0), 6.2, 6.2)
    _dot(p, accent, 8.0, 4.6, 1.1)
    _line(p, accent, 8.0, 7.0, 8.0, 11.0, 1.5)


def _g_report(p, fg, accent, letter):
    _page(p, fg, 3.0, 1.8, 10.0, 12.4)
    _line(p, accent, 8.0, 5.0, 8.0, 9.0, 1.7)
    _dot(p, accent, 8.0, 11.5, 1.2)


def _g_default(p, fg, accent, letter):
    _pen(p, accent, 1.6)
    p.drawPolygon(QPointF(8.0, 3.0), QPointF(13.0, 8.0), QPointF(8.0, 13.0),
                  QPointF(3.0, 8.0), QPointF(8.0, 3.0))


GLYPHS: dict[str, object] = {
    name[3:]: fn for name, fn in list(globals().items())
    if name.startswith("_g_") and callable(fn)
}


# ---------------------------------------------------------------------------
# label -> glyph mapping
# ---------------------------------------------------------------------------
def _norm(text: str) -> str:
    """Normalize a menu label for lookup (drop ``&``/``...``/case/space)."""
    return text.replace("&", "").strip().rstrip(".").strip().lower()


#: explicit overrides for labels whose best glyph is not obvious from keywords.
_EXACT: dict[str, str] = {
    "new": "new", "open": "open", "save": "save", "save as": "save_as",
    "save all": "save_all", "save a copy as": "save_as",
    "open containing directory": "folder", "reload from disk": "reload",
    "copy file name": "link", "copy file path": "link",
    "rename": "rename", "delete": "delete", "recent files": "clock",
    "close tab": "close", "close others": "close_all",
    "close to the right": "close_all", "close all tabs": "close_all",
    "exit": "exit", "undo": "undo", "redo": "redo", "cut": "cut",
    "copy": "copy", "copy selection to clipboard": "copy", "paste": "paste",
    "select all": "select_all", "insert snippet": "snippet",
    "snippet manager": "snippet", "add cursor below": "cursor",
    "add cursor above": "cursor", "select all occurrences": "select_all",
    "add next occurrence": "cursor", "duplicate selection": "duplicate",
    "duplicate line": "duplicate", "move line up": "move_up",
    "move line down": "move_down", "split lines": "split_lines",
    "join lines": "join_lines", "transpose lines": "transpose",
    "insert date/time (short)": "calendar", "insert date/time (long)": "calendar",
    "column editor": "column", "random id (short)": "random",
    "random id (uuid4)": "random",
    "find": "find", "find next": "find_next", "find previous": "find_prev",
    "replace": "replace", "find in files": "find_files",
    "incremental search": "find", "go to line": "goto",
    "toggle bookmark": "bookmark", "next bookmark": "bookmark_next",
    "previous bookmark": "bookmark_next", "clear bookmarks": "bookmark_clear",
    "go to matching brace": "brace", "select matching braces": "brace",
    "style all occurrences of token": "highlight",
    "style all occurrences with colour": "color",
    "recolor current token highlight": "color",
    "highlight current word under cursor": "highlight",
    "clear current token highlight": "clear", "clear token highlights": "clear",
    "marker pen": "marker", "marker colours": "color",
    "mark/unmark current line": "marker", "mark/unmark word under cursor": "marker",
    "mark/unmark selection": "marker", "mark/unmark paragraph": "marker",
    "clear all marker pens": "clear", "clear marker text highlights": "clear",
    "copy marked lines": "copy", "cut marked lines": "scissors",
    "change history": "history", "previous change": "undo",
    "next change": "redo", "clear change history": "history",
    "quick fixes": "fix", "check diagnostics": "diagnostics",
    "line numbers": "line_numbers", "word wrap": "wrap",
    "always on top": "pin", "ribbon ui": "ribbon",
    "minimize ribbon": "ribbon", "ribbon icons only": "ribbon",
    "diagnostics panel": "diagnostics", "outline": "outline",
    "file browser": "folder", "vim mode": "vim",
    "show white space and tabs": "whitespace", "show end of line": "eol",
    "full screen": "fullscreen", "distraction-free mode": "zen",
    "zoom in": "zoom_in", "zoom out": "zoom_out", "zoom restore": "zoom_reset",
    "indent guides": "indent_guide", "hide selected lines": "hide_lines",
    "show all lines": "line_numbers", "line labels": "label",
    "add line label": "label", "clear line label": "clear",
    "clear all line labels": "clear", "split editor": "split_view",
    "no split": "split_view", "vertical split": "split_view",
    "horizontal split": "split_view", "show minimap": "minimap",
    "workspace layout": "workspace", "coding": "workspace",
    "writing": "workspace", "debugging": "workspace",
    "folding": "fold", "syntax folding": "fold", "indent folding": "fold",
    "manual folding": "fold", "fold all": "fold_all", "unfold all": "unfold_all",
    "show fold lines": "fold", "auto detect": "language",
    "go to definition": "definition", "find references": "references",
    "rename symbol": "rename", "show document symbols": "symbols",
    "show hover info": "hover", "completion": "completion",
    "format document": "format", "toggle block comment": "comment",
    "convert case": "case", "encoding": "encoding", "line endings": "eol_convert",
    "spaces / tabs": "spaces_tabs", "trim trailing spaces": "trim",
    "trim leading spaces": "trim", "remove consecutive duplicate lines": "trim",
    "remove any duplicate lines": "trim", "remove empty lines": "trim",
    "remove empty lines (including blank)": "trim", "sort lines": "sort",
    "command palette": "command", "macro": "macro",
    "start recording": "macro", "stop recording": "stop",
    "play macro": "run", "clear macro": "clear", "ai": "ai",
    "llm settings": "ai", "polish text": "ai",
    "convert to markdown technical doc": "ai", "run llm rule": "ai",
    "git": "git", "git status": "git", "git diff (working tree)": "git",
    "git staged diff": "git", "stage file": "git", "unstage file": "git",
    "blame file": "git", "show git log": "history",
    "text tools": "code", "hash / checksum": "hash",
    "extensions": "extension", "user defined language": "udl",
    "theme": "theme", "preferences": "preferences",
    "style configurator": "preferences", "debug": "debug",
    "toggle breakpoint": "breakpoint", "debug panel": "panel",
    "run / continue": "run", "stop": "stop", "step into": "step_into",
    "step over": "step_over", "step out": "step_out",
    "export crash report bundle": "report", "check for updates": "update",
    "about": "about",
}

#: ordered keyword rules -> glyph (applied after the exact table).
_RULES: tuple[tuple[str, str], ...] = (
    ("url encode", "lock"), ("url decode", "lock"),
    ("base64", "lock"), ("hex encode", "lock"), ("hex decode", "lock"),
    ("rot13", "lock"), ("xor cipher", "lock"), ("aes encrypt", "lock"),
    ("aes decrypt", "lock"), ("md5", "hash"), ("sha1", "hash"),
    ("sha256", "hash"), ("sha512", "hash"),
    ("convert to utf", "encoding"), ("convert to ansi", "encoding"),
    ("convert to lf", "eol_convert"), ("convert to crlf", "eol_convert"),
    ("convert to cr", "eol_convert"),
    ("spaces to tabs", "spaces_tabs"), ("tabs to spaces", "spaces_tabs"),
    ("uppercase", "case"), ("lowercase", "case"), ("proper case", "case"),
    ("sentence case", "case"), ("invert case", "case"), ("random case", "case"),
    ("lexicographic", "sort"), ("case-insensitive", "sort"),
    ("integer ascending", "sort"), ("integer descending", "sort"),
    ("by length", "sort"), ("reverse order", "sort"), ("randomly", "random"),
    ("yellow", "color"), ("green", "color"), ("blue", "color"),
    ("pink", "color"), ("orange", "color"), ("purple", "color"),
    ("light", "theme"), ("dark", "theme"), ("solarized", "theme"),
    ("monokai", "theme"), ("cobalt", "theme"), ("chalk", "theme"),
    ("quiet light", "theme"), ("red", "theme"), ("customize theme", "theme"),
    ("(no recent files)", "clock"),
    ("clear", "clear"), ("fold", "fold"), ("split", "split_view"),
    ("zoom", "zoom_in"), ("encode", "lock"), ("decode", "lock"),
    ("code", "code"),
)


def glyph_for(text: str) -> tuple[str, str | None]:
    """Return ``(glyph_name, letter)`` for a menu label (never empty)."""
    label = _norm(text)
    if label in _EXACT:
        return _EXACT[label], None
    # single-letter language sub-menu titles: "A", "[A]", ...
    if len(label) == 1 and label.isalpha():
        return "letter", label.upper()
    if len(label) == 3 and label[0] == "[" and label[2] == "]" and label[1].isalpha():
        return "letter", label[1].upper()
    for needle, glyph in _RULES:
        if needle in label:
            return glyph, None
    # Language names (Python, C++, YAML, ...) get a badge tile with their
    # initial, so the Language menu reads as a consistent set.
    if label and label[0].isalpha() and len(label) <= 24:
        return "letter", label[0].upper()
    return "default", None


def render_icon(glyph: str, foreground, accent, letter: str | None = None) -> QIcon:
    """Paint ``glyph`` into a 32x32 pixmap with the theme colours."""
    fn = GLYPHS.get(glyph) or GLYPHS["default"]
    pm = QPixmap(int(_GRID * _SCALE), int(_GRID * _SCALE))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(_SCALE, _SCALE)
    try:
        fn(p, foreground, accent, letter)
    finally:
        p.end()
    return QIcon(pm)


def icon_for(text: str, foreground, accent) -> QIcon:
    """Convenience: the icon for a single menu label."""
    glyph, letter = glyph_for(text)
    return render_icon(glyph, foreground, accent, letter)


def apply_menu_icons(menubar, foreground, accent) -> int:
    """Give every action in ``menubar`` (recursively) a themed icon.

    Sub-menu trigger actions are included, so no menu item is left blank.
    Returns the number of actions decorated.
    """
    count = 0

    def walk(actions) -> None:
        nonlocal count
        for action in actions:
            if action.isSeparator():
                continue
            glyph, letter = glyph_for(action.text())
            action.setIcon(render_icon(glyph, foreground, accent, letter))
            count += 1
            if action.menu() is not None:
                walk(action.menu().actions())

    walk(menubar.actions())
    return count
