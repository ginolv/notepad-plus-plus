"""Apply per-language style overrides to an editor's lexer (P1-1, UI layer)."""
from __future__ import annotations

from npp.qt import QColor, QsciScintilla


def apply_style_overrides(editor, overrides: dict[str, dict] | None) -> int:
    """Paint a language's style overrides (styleIndex -> spec) onto ``editor``.

    Returns the number of styles touched.  A no-op when the editor has no
    lexer or ``overrides`` is empty.
    """
    lexer = editor.lexer()
    if lexer is None or not overrides:
        return 0
    applied = 0
    for raw_index, spec in overrides.items():
        if not isinstance(spec, dict):
            continue
        try:
            index = int(raw_index)
        except (TypeError, ValueError):
            continue
        if "foreground" in spec:
            lexer.setColor(QColor(spec["foreground"]), index)
        if "bold" in spec and hasattr(editor, "SCI_STYLESETBOLD"):
            editor.SendScintilla(
                editor.SCI_STYLESETBOLD, index, 1 if spec["bold"] else 0
            )
        if "italic" in spec and hasattr(editor, "SCI_STYLESETITALIC"):
            editor.SendScintilla(
                editor.SCI_STYLESETITALIC, index, 1 if spec["italic"] else 0
            )
        applied += 1
    return applied
