"""VSCode editor themes (core, platform-agnostic).

M6 ships the eleven VSCode editor themes named in the design spec (Stream C).
Colors are taken from the public VSCode theme definitions and expressed as
0xRRGGBB integers so they plug straight into :class:`~npp.core.theme.Theme`.

Every theme is passed through the WCAG contrast pass by
:func:`~npp.core.theme.ensure_theme_readable` when it is applied, so a theme
that undershoots 4.5:1 is nudged to a readable color deterministically.
"""
from __future__ import annotations

from .theme import Theme, ensure_theme_readable

# key: (id, display name, background, foreground, line-number bg/fg, caret-line,
#       selection, comment, keyword, number, string, operator, window bg/fg, accent)
_VSCODE_THEMES: tuple[tuple[str, str] + tuple[int, ...], ...] = (
    (
        "vscode.dark+", "Dark Modern",
        0x1E1E1E, 0xD4D4D4, 0x1E1E1E, 0x858585, 0x282828, 0x264F78,
        0x6A9955, 0x569CD6, 0xB5CEA8, 0xCE9178, 0xD4D4D4, 0x2D2D30, 0xF1F1F1,
        0x007ACC,
    ),
    (
        "vscode.light+", "Light Modern",
        0xFFFFFF, 0x000000, 0xF3F3F3, 0x24292E, 0xF5F5F5, 0xADD6FF,
        0x008000, 0x0000FF, 0x098658, 0xA31515, 0x000000, 0xF3F3F3, 0x1A1A1A,
        0x0066B8,
    ),
    (
        "vscode.dark", "Dark (Visual Studio)",
        0x1E1E1E, 0xD4D4D4, 0x252526, 0x858585, 0x2A2D2E, 0x264F78,
        0x57A64A, 0x569CD6, 0xB8D7A3, 0xD16969, 0xD4D4D4, 0x252526, 0xCCCCCC,
        0x007ACC,
    ),
    (
        "vscode.light", "Light (Visual Studio)",
        0xFFFFFF, 0x000000, 0xF7F7F7, 0x2670B0, 0xFAFAFA, 0xE0E0E0,
        0x008000, 0xAF00DB, 0x098658, 0xA31515, 0x000000, 0xF5F5F5, 0x1E1E1E,
        0x007ACC,
    ),
    (
        "vscode.solarized.dark", "Solarized Dark",
        0x002B36, 0x839496, 0x00212B, 0x586E75, 0x073642, 0x003548,
        0x586E75, 0x73C9D1, 0xD3A65C, 0xCB4B16, 0x93A1A1, 0x073642, 0x93A1A1,
        0x268BD2,
    ),
    (
        "vscode.solarized.light", "Solarized Light",
        0xFDF6E3, 0x586E75, 0xEEE8D5, 0x93A1A1, 0xF5EEB9, 0xEEE8D5,
        0x93A1A1, 0x268BD2, 0xB58900, 0xCB4B16, 0x657B83, 0xEEE8D5, 0x586E75,
        0x268BD2,
    ),
    (
        "vscode.monokai", "Monokai",
        0x272822, 0xF8F8F2, 0x272822, 0x90908A, 0x3E3D32, 0x49483E,
        0x75715E, 0xF92672, 0xAE81FF, 0xE6DB74, 0xF8F8F2, 0x1E1F1C, 0xF8F8F2,
        0xA6E22E,
    ),
    (
        "vscode.cobalt", "Cobalt",
        0x002240, 0xFFFFFF, 0x001830, 0x80A0C0, 0x003860, 0x464D8F,
        0x0088FF, 0xFF9D00, 0x56ADF2, 0xA5C25C, 0xFFFFFF, 0x001830, 0xFFFFFF,
        0xFF9D00,
    ),
    (
        "vscode.chalk", "Chalk",
        0xF5F5F5, 0xBBBBBB, 0xEEEEEE, 0x888888, 0xE8E8E8, 0xD6D6D6,
        0x777777, 0x990000, 0xBB0000, 0x445588, 0xBBBBBB, 0xE8E8E8, 0x444444,
        0x770077,
    ),
    (
        "vscode.quiet-light", "Quiet Light",
        0xF2F2F2, 0x333333, 0xE8E8E8, 0x7A7A7A, 0xEAEAEA, 0xD7D7D7,
        0xAAAAAA, 0xAA00AA, 0x108EE9, 0x646464, 0x333333, 0xE8E8E8, 0x333333,
        0xAA00AA,
    ),
    (
        "vscode.red", "Red",
        0x1A1A1A, 0xE0E0E0, 0x1A1A1A, 0x808080, 0x2A2A2A, 0x3A1A1A,
        0x5A5A5A, 0xCC0000, 0xCC0066, 0x00CC00, 0xE0E0E0, 0x252525, 0xE0E0E0,
        0xCC0000,
    ),
)


def _channel(value: int, delta: int) -> int:
    """Clamp one RGB channel after applying a signed delta."""
    return max(0, min(255, value + delta))


def _lighten(color: int, amount: int = 0x20) -> int:
    """Lighten a 0xRRGGBB colour by ``amount`` per channel (clamped)."""
    return (
        (_channel((color >> 16) & 0xFF, amount) << 16)
        | (_channel((color >> 8) & 0xFF, amount) << 8)
        | _channel(color & 0xFF, amount)
    )


def _darken(color: int, amount: int = 0x30) -> int:
    """Darken a 0xRRGGBB colour by ``amount`` per channel (clamped)."""
    return _lighten(color, -amount)


def _is_dark(color: int) -> bool:
    """Perceptual (relative-luminance) darkness test for a 0xRRGGBB colour."""
    r, g, b = (color >> 16) & 0xFF, (color >> 8) & 0xFF, color & 0xFF
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 128.0


def _fold_colours(margin: int) -> tuple[int, int]:
    """Derive (highlight, line) colours that sit well on a fold margin.

    The highlight is the fold box / "+/-" glyph colour and the line is the
    fold-tree line colour.  On dark themes BOTH are bright greys so the fold
    indicator -- box and vertical/horizontal tree lines -- stays clearly
    visible on the dark gutter.  On light themes the box is the SAME colour as
    the margin (it blends into the gutter; the tree lines stay visible), which
    matches the request "fold box colour same as the sidebar".
    """
    if _is_dark(margin):
        return _lighten(margin, 0x70), _lighten(margin, 0x78)
    return margin, _darken(margin, 0x33)


def _build(*, ident: str, colors: tuple[int, ...]) -> Theme:
    """Materialize one VSCode theme, guaranteeing readable text colors."""
    (background, foreground, line_bg, line_fg, caret_line, selection,
     comment, keyword, number, string, operator, win_bg, win_fg, accent) = colors
    # The fold margin shares the line-number margin background so the gutter
    # reads as one surface (user request: "same colour as the line-number
    # sidebar"); the highlight and fold-line hues are derived from it.
    highlight, line = _fold_colours(line_bg)
    # structured-markup roles derived from the skin's own palette so they stay
    # coherent with the theme: tags/constants mirror the keyword colour,
    # attributes/property names are a lighter keyword tint, CSS selectors
    # mirror the number colour and CSS values mirror the string colour.
    attribute = _lighten(keyword, 0x48)
    return ensure_theme_readable(Theme(
        id=ident,
        background=background,
        foreground=foreground,
        lineNumberBackground=line_bg,
        lineNumberForeground=line_fg,
        caretLineBackground=caret_line,
        selectionBackground=selection,
        comment=comment,
        keyword=keyword,
        number=number,
        string=string,
        operator=operator,
        windowBackground=win_bg,
        windowForeground=win_fg,
        accent=accent,
        tag=keyword,
        attribute=attribute,
        property=attribute,
        selector=number,
        value=string,
        constant=keyword,
        foldMargin=line_bg,
        foldMarginHighlight=highlight,
        foldLine=line,
    ))


def vscode_themes() -> dict[str, Theme]:
    """The VSCode theme registry: id -> Theme (contrast-corrected)."""
    registry: dict[str, Theme] = {}
    for ident, _name, *colors in _VSCODE_THEMES:
        registry[ident] = _build(ident=ident, colors=tuple(colors))
    return registry


def vscode_theme_names() -> dict[str, str]:
    """id -> display name, for menus and settings import."""
    return {ident: name for ident, name, *_ in _VSCODE_THEMES}


#: number of themes shipped with M6 (asserted by the test suite).
VSCODE_THEME_COUNT = len(_VSCODE_THEMES)
