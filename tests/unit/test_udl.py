"""Tests for P1-2 User Defined Language (checklist UL1-UL10)."""
from __future__ import annotations

from npp.core.settings import AppSettings
from npp.core.udl import (
    STYLE_COMMENT,
    STYLE_DEFAULT,
    STYLE_KEYWORD,
    STYLE_STRING,
    UdlDefinition,
    clean_udl_defs,
    tokenize,
)
from npp.qt import QApplication, QsciScintilla
from npp.ui.editor import Editor
from npp.ui.main_window import MainWindow
from npp.ui.udl_lexer import UdlLexer


def _styles(text: str, definition: UdlDefinition) -> list[int]:
    out = [STYLE_DEFAULT] * len(text)
    for start, length, style in tokenize(text, definition):
        for k in range(start, start + length):
            out[k] = style
    assert sum(length for _s, length, _st in tokenize(text, definition)) == len(text)
    return out


def test_tokenize_keywords() -> None:
    defn = UdlDefinition(name="L", keywords=["def", "return"])
    styles = _styles("def x return", defn)                                  # UL1
    assert styles[0:3] == [STYLE_KEYWORD] * 3
    assert styles[6:12] == [STYLE_KEYWORD] * 6
    assert styles[4] == STYLE_DEFAULT


def test_tokenize_line_comment() -> None:
    defn = UdlDefinition(name="L", line_comment="#")
    styles = _styles("x # note\n# again", defn)                             # UL2
    assert styles[2:8] == [STYLE_COMMENT] * 6
    assert styles[9] == STYLE_COMMENT


def test_tokenize_strings() -> None:
    defn = UdlDefinition(name="L")
    styles = _styles("'abc' \"xy\"", defn)                                 # UL3
    assert styles[0:5] == [STYLE_STRING] * 5
    assert styles[6:10] == [STYLE_STRING] * 4


def test_tokenize_word_boundary() -> None:
    defn = UdlDefinition(name="L", keywords=["def"])
    styles = _styles("define", defn)                                       # UL4
    assert styles == [STYLE_DEFAULT] * 6


def test_tokenize_case_sensitivity() -> None:
    sensitive = UdlDefinition(name="L", keywords=["def"], case_sensitive=True)
    insensitive = UdlDefinition(name="L", keywords=["def"], case_sensitive=False)
    assert _styles("DEF", sensitive)[0] == STYLE_DEFAULT                   # UL5
    assert _styles("DEF", insensitive)[0] == STYLE_KEYWORD


def test_udl_clean_and_roundtrip() -> None:
    raw = [
        {"name": "MyLang", "extensions": ".myl, INC", "keywords": "alpha beta, alpha",
         "line_comment": "--"},
        "not a dict",
        {"extensions": "x"},                                            # no name -> dropped
        {"id": "udl.custom", "name": "Second", "keyword_color": "bad"},
    ]
    cleaned = clean_udl_defs(raw)                                          # UL6
    assert [c["name"] for c in cleaned] == ["MyLang", "Second"]
    first = UdlDefinition.from_dict(cleaned[0])
    assert first.extensions == ["myl", "inc"]
    assert first.keywords == ["alpha", "beta"]
    assert first.line_comment == "--"
    assert UdlDefinition.from_dict(first.to_dict()).to_dict() == first.to_dict()


def test_settings_udls_roundtrip() -> None:
    s = AppSettings.from_dict(
        {"udls": [{"name": "Tiny", "extensions": "t", "keywords": "foo"}]}  # UL7
    )
    assert s.udls[0]["id"] == "udl.tiny"
    restored = AppSettings.from_dict(s.to_dict())
    assert restored.udls == s.udls


def test_udl_lexer_styles_text(qtbot) -> None:
    defn = UdlDefinition(id="udl.x", name="X", keywords=["alpha"], line_comment="#")
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(UdlLexer(defn))                                       # UL8
    editor.setText("alpha gamma")
    editor.show()
    QApplication.processEvents()
    assert editor.SendScintilla(QsciScintilla.SCI_GETSTYLEAT, 0) == STYLE_KEYWORD
    assert editor.SendScintilla(QsciScintilla.SCI_GETSTYLEAT, 6) == STYLE_DEFAULT


def test_udl_extension_autodetect(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    d = win._save_udl("MyLang", "myl", "alpha beta", line_comment="--")
    assert win._language_actions.get(d.id) is not None                     # UL10
    resolved_id, lexer, name = win._resolve_language("/tmp/foo.myl", "")    # UL9
    assert resolved_id == d.id
    assert name == "MyLang"
    assert isinstance(lexer, UdlLexer)


def test_udl_apply_language_and_delete(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    d = win._save_udl("MyLang", "myl", "alpha beta")
    state = win._current_state()
    win._apply_language(state, d.id)
    assert state.language_id == d.id
    assert state.lexer_name == "MyLang"
    assert isinstance(state.editor.lexer(), UdlLexer)
    assert win._delete_udl(d.id) is True                                   # UL10
    assert win._udl_by_id(d.id) is None
    assert d.id not in win._language_actions
    assert state.language_id == "plain text"
