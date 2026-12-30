"""Structured-markup theme roles: HTML/XML/CSS/JSON structural colouring (P2-5).

Regression: ``apply_theme_to_lexer`` used to leave *every* structural style on
the plain theme foreground, because the descriptions involved ("Tag",
"Attribute", "CSS1 property", "Value", JSON "Property" / key names) matched no
generic comment/keyword/number/string role.  Extending the generic substring
matcher was unsafe (the word "Tag" means a markup tag in HTML but an element
selector in CSS; "Attribute"/"Command" exist in VHDL/Batch/TeX/Matlab), so the
fix scopes **exact-description overrides per lexer class** and adds dedicated
theme roles (tag/attribute/property/selector/value/constant).

Also covered: ``.vue`` files must stop opening as plain text -- they detect to
a ``vue`` id that resolves to the SFC lexer (``VueSfcLexer``), which classifies
the ``<template>`` (HTML), ``<script>`` (JavaScript) and ``<style>`` (CSS)
blocks of a single-file component in one lexer.
"""
from __future__ import annotations

from npp.core.languagedetect import detect_by_extension
from npp.core.theme import dark_theme, light_theme
from npp.ui.editor import Editor, LexerRegistry
from npp.ui.theme import _STRUCTURED_OVERRIDES, apply_theme_to_lexer

#: structural style index (per lexer) -> expected theme role.  Indices are the
#: QScintilla style numbers; verified via ``lexer.description(i)``.
_HTML = {"Tag": 1, "Attribute": 3, "Entity": 10, "Unquoted HTML value": 19}
_XML = {"Tag": 1, "Attribute": 3, "Entity": 10, "Unquoted HTML value": 19}
_CSS = {
    "Tag": 1, "Class selector": 2, "ID selector": 10,
    "CSS1 property": 6, "Value": 8,
}
_JSON = {"Property": 4, "JSON keyword": 11}

#: the expected theme role for the markup descriptions (HTML/XML share them).
_HTML_ROLE = {
    "Tag": "tag", "Attribute": "attribute",
    "Entity": "constant", "Unquoted HTML value": "value",
}

#: a minimal Vue single-file component (template + script + style).
VUE_SAMPLE = (
    '<template>\n<div class="card">hi</div>\n</template>\n'
    '<script>\nexport default {\n  data() { return { title: \'hi\' }; }\n};\n</script>\n'
    '<style>\n.card { color: red; }\n</style>\n'
)


def _theme_color(lexer, index: int) -> int:
    return lexer.color(index).rgb() & 0xFFFFFF


def test_structural_role_fields_exist_on_both_builtins() -> None:
    roles = ("tag", "attribute", "property", "selector", "value", "constant")
    for theme in (light_theme(), dark_theme()):
        for role in roles:
            assert getattr(theme, role, None) is not None, f"missing {role}"


def test_structured_overrides_are_scoped_to_seven_lexers() -> None:
    assert set(_STRUCTURED_OVERRIDES) == {
        "QsciLexerHTML", "QsciLexerXML", "QsciLexerCSS", "QsciLexerJSON",
        "VueSfcLexer",
        # TOML / INI field+section+comment highlighting (theme-aware UDL and
        # the stock Properties lexer).
        "UdlLexer", "QsciLexerProperties",
    }


def test_html_structural_styles_get_theme_colours(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("html")
    editor.set_lexer(lexer)
    theme = light_theme()
    apply_theme_to_lexer(lexer, theme)
    for desc, idx in _HTML.items():
        assert _theme_color(lexer, idx) == getattr(theme, _HTML_ROLE[desc]), desc
    # and they are NOT the plain foreground (the original bug).
    for idx in _HTML.values():
        assert _theme_color(lexer, idx) != theme.foreground


def test_xml_structural_styles_get_theme_colours(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("xml")
    editor.set_lexer(lexer)
    theme = dark_theme()
    apply_theme_to_lexer(lexer, theme)
    for desc, idx in _XML.items():
        assert _theme_color(lexer, idx) == getattr(theme, _HTML_ROLE[desc]), desc
    assert _theme_color(lexer, _XML["Tag"]) != theme.foreground


def test_css_structural_styles_get_theme_colours(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("css")
    editor.set_lexer(lexer)
    theme = light_theme()
    apply_theme_to_lexer(lexer, theme)
    assert _theme_color(lexer, _CSS["Tag"]) == theme.selector
    assert _theme_color(lexer, _CSS["Class selector"]) == theme.selector
    assert _theme_color(lexer, _CSS["ID selector"]) == theme.selector
    assert _theme_color(lexer, _CSS["CSS1 property"]) == theme.property
    assert _theme_color(lexer, _CSS["Value"]) == theme.value


def test_json_property_and_keyword_get_theme_colours(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_name("json")
    editor.set_lexer(lexer)
    theme = dark_theme()
    apply_theme_to_lexer(lexer, theme)
    assert _theme_color(lexer, _JSON["Property"]) == theme.property
    assert _theme_color(lexer, _JSON["JSON keyword"]) == theme.constant
    assert _theme_color(lexer, _JSON["Property"]) != theme.foreground


def test_structural_styles_are_visible_in_both_themes(qtbot) -> None:
    """Structural colours are distinct from each other and from foreground."""
    for lang, styles in (("html", _HTML), ("css", _CSS), ("json", _JSON)):
        editor = Editor()
        qtbot.addWidget(editor)
        lexer = LexerRegistry.lexer_for_name(lang)
        editor.set_lexer(lexer)
        # HTML/CSS expose 4+ structural styles across several roles; JSON only
        # two (key names + true/false/null) which must still be two colours.
        expected_distinct = 3 if len(styles) >= 4 else 2
        for theme in (light_theme(), dark_theme()):
            apply_theme_to_lexer(lexer, theme)
            colours = {_theme_color(lexer, idx) for idx in styles.values()}
            assert colours - {theme.foreground}, f"{lang}: all structural on foreground"
            assert len(colours) >= expected_distinct, (
                f"{lang}: structural colours collapsed ({len(colours)})"
            )


def test_unrelated_lexers_keep_foreground_on_ambiguous_styles(qtbot) -> None:
    """'Attribute'/'Command' in non-markup lexers must NOT be repainted.

    These descriptions resemble the markup roles but belong to lexers that
    are not in the structured-override table, so they stay on the plain
    theme foreground (the exact reason the overrides are lexer-scoped).
    """
    for lang, index in {
        "batch": 5,   # "External command"
        "vhdl": 10,   # "Attribute"
        "matlab": 2,  # "Command"
        "tex": 4,     # "Command"
    }.items():
        editor = Editor()
        qtbot.addWidget(editor)
        lexer = LexerRegistry.lexer_for_name(lang)
        editor.set_lexer(lexer)
        theme = light_theme()
        apply_theme_to_lexer(lexer, theme)
        assert _theme_color(lexer, index) == theme.foreground, (
            f"{lang} style {index} was repainted by a structured override"
        )


def test_vue_detects_as_vue_and_resolves_to_a_lexer() -> None:
    result = detect_by_extension("/x/App.vue")
    assert result is not None
    assert result.language == "vue"
    assert "extension" in result.reason
    # the detected id must resolve (invariant: detectable => lexable).
    assert LexerRegistry.lexer_for_name("vue") is not None
    assert LexerRegistry.lexer_for_path("/x/App.vue") is not None
    assert LexerRegistry.language_name_for_path("/x/App.vue") == "Vue"


def test_vue_resolves_to_sfc_lexer(qtbot) -> None:
    """A Vue SFC gets the SFC lexer: template + <script> + <style> all themed.

    The HTML lexer embeds JavaScript but has no CSS styles, so a ``<style>``
    block under it renders monochrome.  ``VueSfcLexer`` (a QsciLexerCustom)
    classifies all three blocks, so template tags, script keywords, CSS
    selectors/properties/values and constants all get their own colours.
    """
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LexerRegistry.lexer_for_path("/x/App.vue")
    assert "VueSfcLexer" in type(lexer).__name__
    editor.set_lexer(lexer)
    theme = dark_theme()
    apply_theme_to_lexer(lexer, theme)
    # style ids are the SFC classifier's constants (see npp.core.vue_sfc).
    assert _theme_color(lexer, 1) == theme.tag        # STYLE_TAG
    assert _theme_color(lexer, 5) == theme.keyword    # STYLE_KEYWORD
    assert _theme_color(lexer, 7) == theme.selector   # STYLE_SELECTOR
    assert _theme_color(lexer, 8) == theme.property   # STYLE_PROPERTY
    assert _theme_color(lexer, 9) == theme.value      # STYLE_VALUE
    assert _theme_color(lexer, 10) == theme.constant  # STYLE_CONSTANT
    editor.setText(VUE_SAMPLE)
    editor.SendScintilla(editor.SCI_COLOURISE, 0, -1)
    text = editor.text()
    template_styles = _styles_in(editor, text.index("<template>"), 30)
    script_styles = _styles_in(editor, text.index("export"), 30)
    style_styles = _styles_in(editor, text.index(".card"), 30)
    assert len(template_styles) > 1, "Vue template tags not highlighted"
    assert len(script_styles) > 1, "Vue <script> keywords not highlighted"
    # the <style> block must no longer be monochrome (the regression).
    assert len(style_styles) > 1, "Vue <style> CSS not highlighted"


def _styles_in(editor: Editor, start: int, length: int) -> set[int]:
    """The distinct styles assigned to ``length`` chars from ``start``."""
    return {
        int(editor.SendScintilla(editor.SCI_GETSTYLEAT, pos))
        for pos in range(start, start + length)
    }
