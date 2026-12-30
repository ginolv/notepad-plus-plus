"""TOML / INI syntax highlighting (fields, keywords, comments).

Two fixes:
* TOML (no stock lexer, built-in UDL) now highlights ``key =`` identifiers as
  FIELD and ``[table]`` / ``[[array]]`` headers as SECTION, on top of the
  existing keyword / comment / string styles.
* INI (stock ``QsciLexerProperties``) was being flattened onto the theme
  foreground because Section / Key / Assignment / Default value had no theme
  role mapping -- they now do, so an INI file actually reads as highlighted.

Built-in UDL languages are also made theme-aware (their colours follow the
active skin rather than fixed light-theme values), which is what makes TOML
visible on a dark theme.
"""
from __future__ import annotations

from npp.core.builtin_languages import TOML_UDL, builtin_udl_definition
from npp.core.theme import dark_theme
from npp.core.udl import (
    STYLE_COMMENT,
    STYLE_DEFAULT,
    STYLE_FIELD,
    STYLE_KEYWORD,
    STYLE_SECTION,
    STYLE_STRING,
    UdlDefinition,
    tokenize,
)
from npp.qt import QApplication, QsciScintilla
from npp.ui.editor import Editor
from npp.ui.theme import _STRUCTURED_OVERRIDES
from npp.ui.udl_lexer import UdlLexer

TOML = (
    '# comment\n'
    'title = "TOML Example"\n'
    'enabled = true\n'
    'count = 42\n'
    '[owner]\n'
    'name = "Tom"\n'
    '[[servers]]\n'
    'host = "a"\n'
)


def _styles(text: str, defn: UdlDefinition) -> list[int]:
    out = [STYLE_DEFAULT] * len(text)
    for start, length, style in tokenize(text, defn):
        for k in range(start, start + length):
            out[k] = style
    return out


# ------------------------------------------------------------------ TOML
def test_toml_fields_sections_keywords_comments() -> None:
    styles = _styles(TOML, TOML_UDL)
    assert styles[TOML.index("title")] == STYLE_FIELD
    assert styles[TOML.index("enabled")] == STYLE_FIELD
    assert styles[TOML.index("count")] == STYLE_FIELD
    assert styles[TOML.index("name")] == STYLE_FIELD
    assert styles[TOML.index("host")] == STYLE_FIELD
    assert styles[TOML.index("[owner]")] == STYLE_SECTION
    assert styles[TOML.index("[[servers]]")] == STYLE_SECTION
    assert styles[TOML.index("true")] == STYLE_KEYWORD
    assert styles[TOML.index("# comment")] == STYLE_COMMENT
    assert styles[TOML.index('"TOML Example"')] == STYLE_STRING


def test_toml_array_literal_is_not_a_section() -> None:
    text = "ports = [1, 2, 3]\n"
    styles = _styles(text, TOML_UDL)
    assert styles[text.index("ports")] == STYLE_FIELD
    assert styles[text.index("[")] == STYLE_DEFAULT  # array, not a table header


def test_toml_dotted_and_quoted_keys() -> None:
    text = 'a.b = 1\n"q key" = 2\n'
    styles = _styles(text, TOML_UDL)
    # the last dotted segment is the field; the quoted key reads as a string.
    assert styles[text.index("b")] == STYLE_FIELD
    assert styles[text.index('"q key"')] == STYLE_STRING


def test_toml_renders_via_scintilla(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(UdlLexer(builtin_udl_definition("toml")))
    editor.setText(TOML)
    editor.show()
    QApplication.processEvents()

    def style_at(pos: int) -> int:
        return editor.SendScintilla(QsciScintilla.SCI_GETSTYLEAT, pos)

    assert style_at(TOML.index("title")) == STYLE_FIELD
    assert style_at(TOML.index("[owner]")) == STYLE_SECTION
    assert style_at(TOML.index("true")) == STYLE_KEYWORD
    assert style_at(TOML.index("# comment")) == STYLE_COMMENT


# ------------------------------------------------------------------ INI
def test_ini_properties_styles_have_theme_roles() -> None:
    """The stock Properties lexer assigns distinct styles; the exact theme
    mapping must exist so they are not flattened onto the foreground."""
    overrides = _STRUCTURED_OVERRIDES.get("QsciLexerProperties", {})
    assert overrides.get("Section") == "keyword"
    assert overrides.get("Key") == "property"
    assert overrides.get("Assignment") == "operator"
    assert overrides.get("Comment") == "comment"
    assert overrides.get("Default value") == "value"


def test_ini_renders_distinct_styles(qtbot) -> None:
    from PyQt6.Qsci import QsciLexerProperties

    ini = "[section]\nkey = value\n; note\n"
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = QsciLexerProperties()
    lexer.setParent(editor)
    editor.set_lexer(lexer)
    editor.setText(ini)
    editor.show()
    QApplication.processEvents()

    def style_at(pos: int) -> int:
        return editor.SendScintilla(QsciScintilla.SCI_GETSTYLEAT, pos)

    section = style_at(ini.index("[section]"))
    key = style_at(ini.index("key"))
    comment = style_at(ini.index("; note"))
    assert len({section, key, comment}) == 3  # three distinct styles


# ------------------------------------------------------------- theme-aware
def test_builtin_udl_is_theme_aware() -> None:
    assert TOML_UDL.theme_aware is True
    # every built-in UDL follows the theme (dark-theme readability).
    from npp.core.builtin_languages import BUILTIN_UDL
    assert all(defn.theme_aware for defn in BUILTIN_UDL.values())


def test_user_udl_keeps_definition_colors(qtbot) -> None:
    defn = UdlDefinition(name="Custom", keywords=["alpha"])
    assert defn.theme_aware is False
    lexer = UdlLexer(defn)
    qtbot.addWidget(Editor())
    lexer.apply_colors()  # must re-assert definition colours (no-op only if aware)
    assert lexer.color(STYLE_KEYWORD).name() == "#005fb8"
    assert lexer.color(STYLE_FIELD).name() == "#267f99"


def test_udl_roundtrip_preserves_new_fields() -> None:
    for defn in (TOML_UDL,):
        assert UdlDefinition.from_dict(defn.to_dict()).to_dict() == defn.to_dict()
