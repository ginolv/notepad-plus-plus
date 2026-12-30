"""Theme model (core, platform-agnostic).

Port of the C++ `ThemeSettings` plus the deterministic accessibility pass that
keeps every skin WCAG-compliant (text contrast >= 4.5:1).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Theme:
    """Skin colors. All colors are 0xRRGGBB ints."""

    id: str = "builtin.light"
    background: int = 0xFFFFFF
    foreground: int = 0x1A1A1A
    lineNumberBackground: int = 0xF2F2F2
    lineNumberForeground: int = 0x616161
    caretLineBackground: int = 0xF7FAFF
    selectionBackground: int = 0xCFE8FF
    comment: int = 0x6A9955
    keyword: int = 0x005FB8
    number: int = 0x9A3E9D
    string: int = 0xB34100
    operator: int = 0x1A1A1A
    windowBackground: int = 0xF3F3F3
    windowForeground: int = 0x1A1A1A
    accent: int = 0x005FB8
    # -- T5 markdown-aware semantic roles ----------------------------------
    #: headers (Markdown "Level N header", HTML titles).
    header: int = 0x005FB8
    #: emphasis / strong / bold / italic.
    emphasis: int = 0x9A3E9D
    #: inline code / code blocks.
    code: int = 0xB34100
    #: links / urls / references.
    link: int = 0x005FB8
    #: list items (bullet / ordered markers).
    list: int = 0x6A9955
    #: block quotes / citations.
    quote: int = 0x6A9955
    # -- structured-markup roles (HTML/XML/CSS/JSON) -----------------------
    #: markup tags (HTML/XML/SGML tags, script tags, XML fragments).
    tag: int = 0x005FB8
    #: attribute names (HTML/XML attributes, CSS attribute selectors).
    attribute: int = 0x267F99
    #: object property / key names (JSON keys, CSS property names).
    property: int = 0x267F99
    #: CSS selectors (class / ID / pseudo-class / @-rule / media rule).
    selector: int = 0x795E26
    #: CSS / markup values (unquoted values, CSS values).
    value: int = 0xA31515
    #: constants / literals / entities (JSON null/true/false, entities, CDATA).
    constant: int = 0x005FB8
    # -- T6 folding chrome -------------------------------------------------
    #: background of the fold margin (non-text; not contrast-corrected).
    foldMargin: int = 0xF2F2F2
    #: colour of the fold box / "+/-" glyph.  On the binding this is passed as
    #: the SECOND argument of ``setFoldMarginColors`` (verified by pixel
    #: sampling; the argument order is the reverse of the intuitive naming),
    #: so it must be a bright colour on dark themes to stay visible.
    foldMarginHighlight: int = 0xE8F2FE
    #: colour of the fold tree lines drawn at every level (vertical spine +
    #: horizontal connectors); also bright on dark themes.
    foldLine: int = 0xBFBFBF

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Theme":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (data or {}).items() if k in known})


# ---------------------------------------------------------------------------
# WCAG contrast pass (mirrors the C++ skin accessibility regression test)
# ---------------------------------------------------------------------------

def _relative_luminance(rgb: int) -> float:
    channels = [(rgb >> 16 & 0xFF) / 255.0, (rgb >> 8 & 0xFF) / 255.0, (rgb & 0xFF) / 255.0]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(a: int, b: int) -> float:
    """WCAG contrast ratio between two 0xRRGGBB colors (1.0 .. 21.0)."""
    la, lb = _relative_luminance(a), _relative_luminance(b)
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def is_readable(foreground: int, background: int, minimum: float = 4.5) -> bool:
    return contrast_ratio(foreground, background) >= minimum


def ensure_readable(foreground: int, background: int, minimum: float = 4.5) -> int:
    """Nudge ``foreground`` toward pure black/white until it clears the ratio."""
    if is_readable(foreground, background, minimum):
        return foreground
    target = 0x000000 if _relative_luminance(background) > 0.5 else 0xFFFFFF
    step = 0x010101
    current = foreground
    direction = -1 if current > foreground - step else 1
    # Walk toward the extreme color; stop as soon as the contrast clears.
    if contrast_ratio(target, background) >= minimum:
        return target
    for _ in range(1000):
        current += direction * step
        current = max(0, min(0xFFFFFF, current))
        if is_readable(current, background, minimum):
            return current
    return target


def ensure_theme_readable(theme: Theme) -> Theme:
    """Deterministic pass: every text color is readable on the background."""
    theme.comment = ensure_readable(theme.comment, theme.background)
    theme.keyword = ensure_readable(theme.keyword, theme.background)
    theme.number = ensure_readable(theme.number, theme.background)
    theme.string = ensure_readable(theme.string, theme.background)
    theme.foreground = ensure_readable(theme.foreground, theme.background)
    theme.lineNumberForeground = ensure_readable(theme.lineNumberForeground, theme.lineNumberBackground)
    # structured-markup roles are real text colours too (they are painted as
    # style foregrounds on the editor background).
    theme.tag = ensure_readable(theme.tag, theme.background)
    theme.attribute = ensure_readable(theme.attribute, theme.background)
    theme.property = ensure_readable(theme.property, theme.background)
    theme.selector = ensure_readable(theme.selector, theme.background)
    theme.value = ensure_readable(theme.value, theme.background)
    theme.constant = ensure_readable(theme.constant, theme.background)
    # T5 semantic roles are decorative accents (not body text): they keep the
    # authored colour so Markdown headers / emphasis / code stay distinguishable.
    return theme


def light_theme() -> Theme:
    theme = Theme(id="builtin.light")
    # The fold box blends into the light gutter (same colour as the sidebar);
    # the fold tree lines (foldLine) still carry the fold structure, so the
    # box itself is intentionally subtle on light themes.
    theme.foldMarginHighlight = theme.foldMargin
    return theme


def dark_theme() -> Theme:
    return Theme(
        id="builtin.dark",
        background=0x1E1E1E,
        foreground=0xD4D4D4,
        lineNumberBackground=0x1E1E1E,
        lineNumberForeground=0x858585,
        caretLineBackground=0x282828,
        selectionBackground=0x264F78,
        comment=0x6A9955,
        keyword=0x569CD6,
        number=0xB5CEA8,
        string=0xCE9178,
        operator=0xD4D4D4,
        windowBackground=0x2D2D30,
        windowForeground=0xF1F1F1,
        accent=0x007ACC,
        header=0x569CD6,
        emphasis=0xC586C0,
        code=0xCE9178,
        link=0x569CD6,
        list=0x6A9955,
        quote=0x6A9955,
        tag=0x569CD6,
        attribute=0x9CDCFE,
        property=0x9CDCFE,
        selector=0xD7BA7D,
        value=0xCE9178,
        constant=0x569CD6,
        foldMargin=0x1E1E1E,
        # The fold indicator must stay visible on a dark gutter: the box glyph
        # (foldMarginHighlight is the fold box / +/- colour, not a background)
        # and the tree lines (foldLine) are bright greys on the dark margin.
        foldMarginHighlight=0x8E8E8E,
        foldLine=0x969696,
    )


#: registry of all built-in skins: 2 native (light/dark) + 11 VSCode (M6).
def builtin_themes() -> dict[str, Theme]:
    """All shipped themes: ``builtin.*`` plus the eleven VSCode skins.

    The VSCode table is imported lazily here so :mod:`npp.core.theme` stays
    the only module everyone depends on, and the skin registry remains a
    single source of truth for menus and settings import.
    """
    from .vscode_themes import vscode_themes  # deferred: avoids a cycle

    registry = {"builtin.light": light_theme(), "builtin.dark": dark_theme()}
    registry.update(vscode_themes())
    return registry


def builtin_theme_names() -> dict[str, str]:
    """Display names for every shipped theme id (builtin + VSCode)."""
    from .vscode_themes import vscode_theme_names  # deferred: avoids a cycle

    names = {"builtin.light": "Light", "builtin.dark": "Dark"}
    names.update(vscode_theme_names())
    return names
