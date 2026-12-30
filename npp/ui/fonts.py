"""Editor font helpers (UI layer).

T1: turns the persisted :class:`~npp.core.fonts.EditorFont` into a real
``QFont`` and enumerates the monospace families available through the font
database (the ``QFontDatabase`` interaction is deliberately isolated here so
:mod:`npp.core.fonts` stays pure and testable).
"""
from __future__ import annotations

from npp.qt import QFont, QFontDatabase, QsciScintilla

from ..core.fonts import EditorFont, is_monospace, monospace_names, pick_monospace


def all_families() -> list[str]:
    """Every family the system font database knows about (sorted)."""
    try:
        families = QFontDatabase.families()
    except Exception:  # pragma: no cover - headless / no font database
        return []
    return monospace_names(families)


def monospace_families() -> list[str]:
    """Fixed-pitch families, sorted case-insensitively (for the font picker)."""
    try:
        families = QFontDatabase.families()
    except Exception:  # pragma: no cover
        return []
    fixed = [f for f in families if _is_fixed_pitch(f)]
    return monospace_names(fixed)


def _is_fixed_pitch(family: str) -> bool:
    try:
        return bool(QFontDatabase.isFixedPitch(family))
    except Exception:  # pragma: no cover
        return False


def resolve_family(requested: object) -> str:
    """The monospace family that will actually be used for ``requested``."""
    available = monospace_families()
    return pick_monospace(requested, available)


def to_qfont(font: EditorFont) -> QFont:
    """Build the concrete ``QFont`` for a (normalized) editor font."""
    font = font.normalized()
    qfont = QFont(resolve_family(font.family), font.size)
    qfont.setFixedPitch(font.fixed_pitch)
    return qfont


# Raw Scintilla messages for the font flags QScintilla's ``QsciLexer.setFont``
# would otherwise reset (see ``_apply_font_to_styles``).
_SCI_STYLEGETBOLD = 2483
_SCI_STYLEGETITALIC = 2484
_SCI_STYLESETBOLD = 2053
_SCI_STYLESETITALIC = 2054


def _lexer_style_count(lexer: object) -> int:
    """Upper bound (exclusive) of the style indices a lexer paints.

    QScintilla lexers use 8 style bits, so up to 256 styles exist; the real
    lexers shipped with the binding only ever paint styles ``0..63``, but
    iterating the full range is cheap (measured ~0.4 ms) and future-proof.
    """
    bits = getattr(lexer, "styleBitsNeeded", None)
    if callable(bits):
        try:
            return max(1, 1 << int(bits()))
        except Exception:  # pragma: no cover - defensive
            pass
    return 256


def _apply_font_to_styles(editor: QsciScintilla, lexer: object, qfont: QFont) -> None:
    """Force every style of ``lexer`` to ``qfont``.

    A lexer installs its own per-style fonts in its constructor, which override
    the editor's base font (``SCI_SETFONT``) at render time.  ``setDefaultFont``
    alone is not enough, because those explicit per-style fonts win.  So we set
    the font on **every** style index.

    ``QsciLexer.setFont`` resets the bold/italic flags of the style it touches,
    so we snapshot and restore them around the call — otherwise applying a font
    would wipe the bold/italic styling the theme had assigned (e.g. bold
    keywords, italic comments).
    """
    set_style_font = getattr(lexer, "setFont", None)
    if not callable(set_style_font):
        return
    for index in range(_lexer_style_count(lexer)):
        bold = bool(editor.SendScintilla(_SCI_STYLEGETBOLD, index))
        italic = bool(editor.SendScintilla(_SCI_STYLEGETITALIC, index))
        try:
            set_style_font(qfont, index)
        except Exception:  # pragma: no cover - a lexer may reject an index
            continue
        editor.SendScintilla(_SCI_STYLESETBOLD, index, bold)
        editor.SendScintilla(_SCI_STYLESETITALIC, index, italic)


def apply_font(editor: QsciScintilla, font: EditorFont) -> None:
    """Apply the typeface to an editor and its current lexer.

    The base font is set on the editor (``SCI_SETFONT``), which covers the
    no-lexer case.  When a lexer is attached its per-style fonts are the ones
    actually rendered, so they are all rewritten to the new typeface.
    """
    font = font.normalized()
    qfont = to_qfont(font)
    editor.setFont(qfont)
    lexer = getattr(editor, "lexer", None)
    lexer = lexer() if callable(lexer) else None
    if lexer is None:
        return
    default_font = getattr(lexer, "setDefaultFont", None)
    if callable(default_font):
        try:
            default_font(qfont)
        except Exception:  # pragma: no cover - defensive
            pass
    _apply_font_to_styles(editor, lexer, qfont)
