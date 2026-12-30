"""Apply a core Theme to a QScintilla editor / lexer (UI layer).

Colors live in :mod:`npp.core.theme`; the Qt-specific mapping of theme roles
onto Scintilla style indices happens here.

QScintilla 2.x does not expose the per-lexer ``Style_*`` enum constants, so
style indices are discovered dynamically from ``lexer.description(n)`` and
theme roles are matched against that human-readable description text.

T5: the role table was extended beyond ``comment/keyword/number/string`` so
that Markdown (and other lexers with the same style names) get distinct
colours -- previously every Markdown style collapsed onto the theme
foreground, which made Markdown look un-highlighted.  Font flags (bold /
italic) are applied too, so headings and emphasis read correctly even when a
theme uses close colours.
"""
from __future__ import annotations

from npp.qt import QColor, QsciLexer, QsciScintilla

from ..core.theme import Theme, ensure_theme_readable

#: hard cap on how many style indices we ever enumerate.
_MAX_STYLES = 128

#: ordered role table: (theme role, description keywords).  First match wins,
#: so the most specific (Markdown) roles come before the generic ones.
_ROLE_TABLE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("comment", ("comment",)),
    ("string", ("string", "character")),
    ("keyword", ("keyword", "operator")),
    ("number", ("number", "hex", "float", "decimal", "integer", "numeric")),
    ("header", ("header", "title")),
    ("emphasis", ("strong", "italic", "bold", "emphasis", "strike")),
    ("code", ("code", "inline", "pre-char", "prechar", "codeblock")),
    ("link", ("link", "url", "uri")),
    ("list", ("list item", "bullet", "unordered", "ordered", "listmark")),
    ("quote", ("quote", "citation", "block")),
)

#: roles that need no font-flag tweaking.
_PLAIN_ROLES = ("quote", "list")

#: lexer class name -> {exact style description: theme role}.  These are
#: scoped per lexer because the style description text alone is ambiguous
#: ("Tag" is a markup tag in HTML but an element selector in CSS) and the
#: generic substring matcher must not bleed into unrelated lexers (e.g. the
#: Batch/TeX/Matlab "Command", VHDL "Attribute", AVS "Clip property" styles).
_STRUCTURED_OVERRIDES: dict[str, dict[str, str]] = {
    "QsciLexerHTML": {
        "Tag": "tag", "Unknown tag": "tag", "Other text in a tag": "tag",
        "End of a tag": "tag", "Script tag": "tag",
        "Start of an XML fragment": "tag", "End of an XML fragment": "tag",
        "Start of a PHP fragment": "tag",
        "Start of an ASP fragment": "tag", "Start of an ASP fragment with @": "tag",
        "SGML command": "tag", "First parameter of an SGML command": "attribute",
        "Attribute": "attribute", "Unknown attribute": "attribute",
        "Entity": "constant", "SGML special entity": "constant",
        "CDATA": "constant",
        "Unquoted HTML value": "value",
    },
    "QsciLexerXML": {
        "Tag": "tag", "Unknown tag": "tag", "Other text in a tag": "tag",
        "End of a tag": "tag", "Script tag": "tag",
        "Start of an XML fragment": "tag", "End of an XML fragment": "tag",
        "Start of a PHP fragment": "tag",
        "Start of an ASP fragment": "tag", "Start of an ASP fragment with @": "tag",
        "SGML command": "tag", "First parameter of an SGML command": "attribute",
        "Attribute": "attribute", "Unknown attribute": "attribute",
        "Entity": "constant", "SGML special entity": "constant",
        "CDATA": "constant",
        "Unquoted HTML value": "value",
    },
    "QsciLexerCSS": {
        "Tag": "selector",
        "Class selector": "selector", "ID selector": "selector",
        "Pseudo-class": "selector", "Unknown pseudo-class": "selector",
        "Pseudo-element": "selector", "Extended pseudo-class": "selector",
        "Extended pseudo-element": "selector",
        "@-rule": "selector", "Media rule": "selector",
        "Attribute": "attribute",
        "CSS1 property": "property", "CSS2 property": "property",
        "CSS3 property": "property", "Unknown property": "property",
        "Extended CSS property": "property",
        "Value": "value",
        "Important": "constant", "Variable": "constant",
    },
    "QsciLexerJSON": {
        "Property": "property",
        "Escape sequence": "string",
        "IRI": "constant", "JSON-LD compact IRI": "constant",
        "JSON keyword": "constant", "JSON-LD keyword": "constant",
    },
    # Vue SFC lexer: template/script/style share one QsciLexerCustom, so its
    # descriptions carry the disambiguating CSS/JS prefixes the generic
    # substring matcher would otherwise misread ("Tag" could mean a CSS
    # element selector).
    "VueSfcLexer": {
        "Tag": "tag",
        "Attribute": "attribute",
        "String": "string",
        "Comment": "comment",
        "Keyword": "keyword",
        "Number": "number",
        "CSS selector": "selector",
        "CSS property": "property",
        "CSS value": "value",
        "Constant": "constant",
    },
    # Built-in (theme-aware) UDL languages: their styles follow the theme
    # instead of the definition's fixed colours.  "Field" is the ``key =``
    # identifier (TOML); "Section" the ``[table]`` header.
    "UdlLexer": {
        "Keyword": "keyword",
        "Comment": "comment",
        "String": "string",
        "Field": "property",
        "Section": "keyword",
    },
    # INI / properties files use the stock Properties lexer, whose styles are
    # Section / Key / Assignment / Default value.  Without an exact mapping
    # every one of them collapsed onto the theme foreground, so an INI file
    # looked un-highlighted even though the lexer assigned distinct styles.
    "QsciLexerProperties": {
        "Section": "keyword",
        "Key": "property",
        "Assignment": "operator",
        "Comment": "comment",
        "Default value": "value",
    },
}


def _desc_role(description: str) -> str | None:
    """Map a lexer style description to a theme role ('Level 1 header'...)."""
    desc = (description or "").lower()
    if not desc:
        return None
    for role, keywords in _ROLE_TABLE:
        for keyword in keywords:
            if keyword in desc:
                return role
    return None


def _style_count(lexer: QsciLexer) -> int:
    """Exclusive upper bound of the style indices a lexer exposes.

    Style descriptions are **not always contiguous**.  The HTML/XML lexers
    leave gaps before the styles of the languages they can embed (the
    embedded JavaScript of a ``<script>`` block sits at 40..52, PHP/ASP
    higher up).  Stopping at the first empty description would leave those
    styles unthemed, so an embedded ``<script>``/``<style>`` block kept
    Scintilla's default white paper inside a dark editor.

    Every index that carries a description is therefore counted, up to the
    lexer's own style range (``styleBitsNeeded``), so the returned bound
    reaches the highest exposed style.
    """
    bits = getattr(lexer, "styleBitsNeeded", None)
    if callable(bits):
        try:
            upper = min(_MAX_STYLES, 1 << int(bits()))
        except Exception:  # pragma: no cover - defensive
            upper = _MAX_STYLES
    else:
        upper = _MAX_STYLES
    highest = -1
    for index in range(upper):
        if lexer.description(index):
            highest = index
    return highest + 1


def _set_style_font_flags(editor: QsciScintilla | None, index: int, role: str | None, description: str) -> None:
    """Give headings / emphasis the right font weight (Markdown, C++, ...).

    QScintilla does not wrap ``QsciLexer::setBold``, so the style attributes
    are set through the editor's ``SCI_STYLESETBOLD`` / ``SCI_STYLESETITALIC``
    messages (which are exposed by the binding).
    """
    if editor is None or not hasattr(editor, "SendScintilla"):
        return
    desc = description.lower()
    bold = 0
    italic = 0
    if role == "header":
        bold = 1
    elif role == "emphasis":
        strong = "strong" in desc
        bold = 1 if strong else 0
        italic = 0 if strong else 1
    if hasattr(editor, "SCI_STYLESETBOLD"):
        editor.SendScintilla(editor.SCI_STYLESETBOLD, index, bold)
    if hasattr(editor, "SCI_STYLESETITALIC"):
        editor.SendScintilla(editor.SCI_STYLESETITALIC, index, italic)


def _lexer_editor(lexer: QsciLexer) -> QsciScintilla | None:
    """The editor backing a lexer (``lexer.editor()``), if any."""
    editor = getattr(lexer, "editor", None)
    if editor is None:
        return None
    return editor() if callable(editor) else editor


def apply_theme_to_lexer(lexer: QsciLexer, theme: Theme) -> int:
    """Paint ``theme`` onto every style the lexer exposes. Returns # styles set."""
    theme = ensure_theme_readable(theme)
    try:
        lexer.clearStyles()
    except Exception:  # pragma: no cover - defensive for null lexer
        pass
    lexer.setDefaultColor(QColor(theme.foreground))
    lexer.setDefaultPaper(QColor(theme.background))

    # Fixed-colour lexers (e.g. LogLexer) keep their semantic colours across a
    # theme switch; only the paper follows the theme background.  Their
    # ``apply_colors`` re-asserts the foregrounds (and nothing else), so red /
    # amber / green level colours stay legible on any skin.
    if getattr(lexer, "fixed_colors", False):
        count = _style_count(lexer)
        for index in range(count):
            lexer.setPaper(QColor(theme.background), index)
        reapply = getattr(lexer, "apply_colors", None)
        if callable(reapply):
            reapply()
        return count

    applied = 0
    count = _style_count(lexer)
    editor = _lexer_editor(lexer)
    overrides = _STRUCTURED_OVERRIDES.get(type(lexer).__name__, {})
    # 1. every style gets the theme base (dark themes need every paper set, not
    #    just the default -- Scintilla keeps per-style papers after clearStyles).
    for index in range(count):
        lexer.setColor(QColor(theme.foreground), index)
        lexer.setPaper(QColor(theme.background), index)
        applied += 1
    # 2. role overrides on top of the base (this is what makes Markdown visible).
    for index in range(count):
        description = lexer.description(index)
        role = overrides.get(description) or _desc_role(description)
        colour = getattr(theme, role, theme.foreground) if role else theme.foreground
        lexer.setColor(QColor(colour), index)
        lexer.setPaper(QColor(theme.background), index)
        _set_style_font_flags(editor, index, role, description)
        applied += 1
    return applied


def apply_theme_to_editor(editor: QsciScintilla, theme: Theme) -> None:
    """Paint the editor chrome (background, margins, selection, caret line)."""
    theme = ensure_theme_readable(theme)
    editor.setColor(QColor(theme.foreground))
    editor.setPaper(QColor(theme.background))
    editor.setCaretLineBackgroundColor(QColor(theme.caretLineBackground))
    editor.setMarginsBackgroundColor(QColor(theme.lineNumberBackground))
    editor.setMarginsForegroundColor(QColor(theme.lineNumberForeground))
    editor.setSelectionBackgroundColor(QColor(theme.selectionBackground))
    editor.setSelectionForegroundColor(QColor(theme.foreground))
