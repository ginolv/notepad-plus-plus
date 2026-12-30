"""Token-highlight color helpers (core, platform-agnostic).

T2 optimization: pure helpers around the 24-bit highlight colors the editor
stores per token.  Kept out of :mod:`npp.ui.tokenhighlights` so the color
arithmetic can be tested without any Qt widget.

T7 extends it with the *alpha* (transparency) model: a highlight colour is
composited over the editor background at a configurable alpha, and newly
highlighted tokens get a random colour that stays distant from the colours
already in use.
"""
from __future__ import annotations

import colorsys
import random

#: every color fits in 0xRRGGBB.
COLOR_MIN = 0x000000
COLOR_MAX = 0xFFFFFF

#: alpha (opacity) bounds for token highlights, in the 0..255 Scintilla sense.
ALPHA_MIN = 0
ALPHA_MAX = 255
#: default opacity of a token highlight (0 = fully transparent, 255 = opaque).
DEFAULT_HIGHLIGHT_ALPHA = 160

#: default colour (0xRRGGBB) of the marker pen (T8).  A soft highlighter yellow
#: that keeps dark text readable.
DEFAULT_MARKER_PEN_COLOR = 0xFFF59D
#: default opacity of the marker pen.  Scintilla markers have no alpha, so the
#: pen colour is composited over the editor background (same trick as T7).
DEFAULT_MARKER_PEN_ALPHA = 128

#: common highlighter colours offered by the Marker Pen menu (yellow is the
#: default pen colour; green / blue / pink / orange / purple are the usual
#: highlighter set).
MARKER_COLOR_PRESETS: tuple[tuple[str, int], ...] = (
    ("Yellow", 0xFFF59D),
    ("Green", 0xC5E1A5),
    ("Blue", 0xB3E5FC),
    ("Pink", 0xF8BBD0),
    ("Orange", 0xFFCC80),
    ("Purple", 0xE1BEE7),
)

#: default colour (0xRRGGBB) of a line label (T13).  Amber is used both for the
#: gutter marker symbol and (pre-composited) for the row background wash.
DEFAULT_LINE_LABEL_COLOR = 0xFFC107
#: opacity of the line-label row background wash (markers carry no alpha, so the
#: colour is composited over the editor background first).
LINE_LABEL_FILL_ALPHA = 80

#: minimum Euclidean RGB distance a freshly picked random colour must keep from
#: every colour already in use, so multiple tokens stay visually separable.
MIN_TOKEN_COLOR_DISTANCE = 100.0

#: Swatches offered by the "choose a highlight color" picker.  Ordered so the
#: default choice (index 0) is a soft blue that keeps dark text readable.
PRESET_HIGHLIGHT_COLORS: tuple[int, ...] = (
    0xB4D7FF,  # soft blue
    0xFFE1A8,  # amber
    0xC5E8B7,  # green
    0xE6C9F5,  # violet
    0xFFC4BC,  # salmon
    0xD3F1F3,  # teal
    0xE8E0C0,  # sand
    0xE0C4E8,  # orchid
)

#: levels of fold that can be given their own fold-line colour (see T6).
FOLD_LEVEL_MIN = 1
FOLD_LEVEL_MAX = 8


def is_color(value: object) -> bool:
    """True when ``value`` is an int inside 0xRRGGBB (bools are not colors)."""
    return isinstance(value, int) and not isinstance(value, bool) and COLOR_MIN <= value <= COLOR_MAX


def normalize_color(value: object, default: int | None = None) -> int | None:
    """Clamp ``value`` into the color range, or return ``default``."""
    if is_color(value):
        return int(value)  # type: ignore[arg-type]
    return default if is_color(default) else None


def color_to_hex(color: object) -> str:
    """``"#RRGGBB"`` for a color ("" when the value is not a color)."""
    if not is_color(color):
        return ""
    return f"#{int(color):06X}"  # type: ignore[arg-type]


def hex_to_color(text: object) -> int | None:
    """Parse ``#RRGGBB`` / ``RRGGBB`` / ``0xRRGGBB``; ``None`` when invalid."""
    if not isinstance(text, str):
        return None
    value = text.strip()
    if value.startswith("#"):
        value = value[1:]
    elif value.lower().startswith("0x"):
        value = value[2:]
    if len(value) not in (6, 3):
        return None
    try:
        parsed = int(value, 16)
    except ValueError:
        return None
    if len(value) == 3:
        # expand "#abc" to "#aabbcc"
        parsed = 0
        for i, ch in enumerate(value):
            byte = int(ch, 16) << 4 | int(ch, 16)
            parsed |= byte << ((2 - i) * 8)
    return parsed if is_color(parsed) else None


def next_preset_color(index: int) -> int:
    """Cycle through the preset swatches (never raises for a negative index)."""
    if not PRESET_HIGHLIGHT_COLORS:
        return 0xB4D7FF
    return PRESET_HIGHLIGHT_COLORS[index % len(PRESET_HIGHLIGHT_COLORS)]


def distance(a: object, b: object) -> float:
    """Euclidean distance between two colors (0.0 .. ~441.7)."""
    if not (is_color(a) and is_color(b)):
        return 0.0
    a, b = int(a), int(b)  # type: ignore[arg-type]
    return (
        ((a >> 16 & 0xFF) - (b >> 16 & 0xFF)) ** 2
        + ((a >> 8 & 0xFF) - (b >> 8 & 0xFF)) ** 2
        + ((a & 0xFF) - (b & 0xFF)) ** 2
    ) ** 0.5


def most_distant_color(candidates: list[int], exclude: list[int]) -> int:
    """The candidate furthest from every color in ``exclude`` (readability pick).

    Used when a random highlight would clash with colors already in use.
    """
    pool = [c for c in candidates if is_color(c)]
    if not pool:
        return next_preset_color(0)
    def score(color: int) -> float:
        return min(distance(color, other) for other in exclude) if exclude else float(COLOR_MAX)
    return max(pool, key=score)


# ---------------------------------------------------------------------------
# T7: alpha (transparency) model for token highlights
# ---------------------------------------------------------------------------

def is_alpha(value: object) -> bool:
    """True when ``value`` is an int in 0..255 (bools are not alphas)."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and ALPHA_MIN <= value <= ALPHA_MAX
    )


def normalize_alpha(value: object, default: int = DEFAULT_HIGHLIGHT_ALPHA) -> int:
    """Clamp a numeric ``value`` to 0..255; non-numeric input → ``default``.

    Out-of-range numbers are clamped (not discarded) so a hand-edited setting
    like ``999`` collapses to fully opaque rather than resetting to the default.
    """
    if isinstance(value, bool):
        base = default
    elif isinstance(value, int):
        base = value
    elif isinstance(value, float):
        base = int(value)
    else:
        base = default
    if not isinstance(base, int):
        return DEFAULT_HIGHLIGHT_ALPHA
    return max(ALPHA_MIN, min(ALPHA_MAX, base))


def alpha_percent(alpha: object) -> int:
    """The alpha as a 0..100 percentage (for a slider label)."""
    return round(normalize_alpha(alpha) * 100 / ALPHA_MAX)


def _channel(color: int, shift: int) -> int:
    return color >> shift & 0xFF


def blend_on_background(fore: object, background: object, alpha: object) -> int:
    """Composite ``fore`` over ``background`` at ``alpha`` (standard source-over).

    Scintilla indicators have no alpha channel, so "transparency" is achieved
    by pre-blending the highlight with the editor background.  ``alpha=0``
    yields the background unchanged, ``alpha=255`` yields ``fore`` untouched.
    """
    f = int(fore) if is_color(fore) else next_preset_color(0)
    b = int(background) if is_color(background) else 0xFFFFFF
    a = normalize_alpha(alpha) / 255.0
    mix = lambda cf, cb: int(round(cf * a + cb * (1.0 - a)))
    return (
        (mix(_channel(f, 16), _channel(b, 16)) << 16)
        | (mix(_channel(f, 8), _channel(b, 8)) << 8)
        | mix(_channel(f, 0), _channel(b, 0))
    )


def random_light_color(rng: object | None = None, lightness: float = 0.82) -> int:
    """A random colour in a light band so dark text stays readable.

    ``rng`` may be a :class:`random.Random` for deterministic tests; otherwise
    the module-level generator is used.
    """
    rand = rng if isinstance(rng, random.Random) else random
    hue = rand.random()
    r, g, b = colorsys.hls_to_rgb(hue, lightness, 0.55)
    return (int(r * 255) << 16) | (int(g * 255) << 8) | int(b * 255)


def random_distant_color(
    used: list[int],
    *,
    rng: object | None = None,
    min_distance: float = MIN_TOKEN_COLOR_DISTANCE,
) -> int:
    """A random light colour at least ``min_distance`` from every used colour.

    Samples are rejected until one clears the distance or the retry budget is
    exhausted, then falls back to the most-distant candidate of a small pool --
    so it never raises and always returns a readable, usable colour.
    """
    used_colors = [int(c) for c in used if is_color(c)]
    rand = rng if isinstance(rng, random.Random) else random
    for _ in range(48):
        candidate = random_light_color(rand)
        if all(distance(candidate, other) >= min_distance for other in used_colors):
            return candidate
    pool = [random_light_color(rand) for _ in range(12)]
    return most_distant_color(pool, used_colors)
