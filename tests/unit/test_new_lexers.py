"""P2-5 first slice: register stock lexers + Dockerfile built-in (regression).

Previously a set of languages opened as plain text because either (a) a
QScintilla lexer existed but was never registered in ``LexerRegistry``
(MASM/NASM/AVS/C#/CoffeeScript/D/Fortran 77/IntelHex/TekHex/PostScript/
S-Record/SPICE/IDL/Octave/Gettext/POV-Ray), or (b) the language had no stock
lexer at all (Dockerfile) and fell through to "Normal text".

The central invariant asserted here is that **every language that
``languagedetect`` can detect has a lexer** -- a detected-but-unlexed language
(e.g. the old ``dockerfile``) is the bug this slice fixes.
"""
from __future__ import annotations

import pytest

from npp.core.languagedetect import _EXTENSION_MAP, detect, detect_by_extension
from npp.ui.editor import Editor, LexerRegistry

# language id -> (lexer class name substring, sample text, primary extension)
_NEW_LANGUAGES: dict[str, tuple[str, str, str]] = {
    "asm": ("QsciLexerMASM", "mov eax, 1\n; comment\n", ".asm"),
    "nasm": ("QsciLexerNASM", "mov eax, 1\n; comment\n", ".nasm"),
    "avs": ("QsciLexerAVS", 'import "x"\n# comment\n', ".avs"),
    "cs": ("QsciLexerCSharp", "using System;\n// c\npublic class A { }\n", ".cs"),
    "coffeescript": (
        "QsciLexerCoffeeScript", "x = 1\n# comment\n", ".coffee",
    ),
    "d": ("QsciLexerD", "int x = 1;\n// c\n", ".d"),
    "fortran77": ("QsciLexerFortran77", "c comment\n      integer i\n", ".f77"),
    "ihex": (
        "QsciLexerIntelHex", ":100000000000000000000000000000000000F0\n", ".hex",
    ),
    "tehex": (
        "QsciLexerTekHex", "%0101\nH01 0101 01 01 01\nD00 0000 0000000000\nQ00 0000\n",
        ".tek",
    ),
    "postscript": ("QsciLexerPostScript", "/F1 12 Tf\n% c\n", ".ps"),
    "srec": ("QsciLexerSRec", "S0030000FB\n", ".srec"),
    "spice": ("QsciLexerSpice", "V1 in 1 DC 1\nR1 1 0 1k\n", ".scp"),
    "idl": ("QsciLexerIDL", "interface A { void x(); } // c\n", ".idl"),
    "octave": ("QsciLexerOctave", "x = 1; % c\n", ".oct"),
    "gettext": ("QsciLexerPO", '# comment\nmsgid "hi"\nmsgstr "x"\n', ".po"),
    "pov": ("QsciLexerPOV", "#declare x 1\n// c\n", ".pov"),
    "dockerfile": ("UdlLexer", "FROM python:3.12\n# c\nRUN pip install x\n", ".dockerfile"),
    "go": (
        "UdlLexer",
        'package main\n\nimport "fmt"\n\n/* block */\nfunc main() {\n    var x int = 42\n    fmt.Println("hi", x)\n}\n',
        ".go",
    ),
    "rust": (
        "UdlLexer",
        "use std::collections::HashMap;\n\n// c\npub fn main() {\n    let map: HashMap<String, i32> = HashMap::new();\n    /* block */\n}\n",
        ".rs",
    ),
    "actionscript": (
        "UdlLexer",
        "function main():void {\n  // c\n  var x:Number = 1;\n  /* block */\n}\n",
        ".as",
    ),
    "asp": (
        "UdlLexer",
        "<% ' comment\nDim x As String = \"hi\"\n%>\n",
        ".asp",
    ),
    "erlang": (
        "UdlLexer",
        "-module(a).\n%% comment\nf(X) ->\n    try X of Y -> ok catch _ -> bad after 5 -> timeout end.\n",
        ".erl",
    ),
    "json5": (
        "UdlLexer",
        "{ /* block comment */ 'a': 1, \"b\": true, }\n",
        ".json5",
    ),
    "jsp": (
        "UdlLexer",
        "<% // c\nif (x == 1) { } %>\n",
        ".jsp",
    ),
    "lisp": (
        "UdlLexer",
        "(defun foo (x)\n  ;; comment\n  (car x))\n",
        ".lsp",
    ),
    "php": (
        "UdlLexer",
        "<?php\n// c\nfunction foo(): void { return \"x\"; }\n?>\n",
        ".php",
    ),
    "powershell": (
        "UdlLexer",
        "# comment\n<# block #>\nforeach ($x in $y) { Write-Output $x }\n",
        ".ps1",
    ),
    "registry": (
        "UdlLexer",
        "Windows Registry Editor Version 5.00\n\n;; comment\n[HKEY_LOCAL_MACHINE\\SOFTWARE]\n\"Name\"=\"Value\"\n",
        ".reg",
    ),
    "scheme": (
        "UdlLexer",
        "(define (f x)\n  ;; c\n  (car x))\n",
        ".scm",
    ),
    "toml": (
        "UdlLexer",
        "[section]\nkey = \"value\" # c\nflag = true\n",
        ".toml",
    ),
    "vb": (
        "UdlLexer",
        "' comment\nDim x As String = \"hi\"\nDim n As Integer = 1\n",
        ".vb",
    ),
}


def _nondefault_styles(editor: Editor, text: str) -> set[int]:
    """The distinct non-zero styles Scintilla assigns to ``text``."""
    editor.SendScintilla(editor.SCI_COLOURISE, 0, -1)
    return {
        int(editor.SendScintilla(editor.SCI_GETSTYLEAT, pos))
        for pos in range(min(len(text), 400))
        if int(editor.SendScintilla(editor.SCI_GETSTYLEAT, pos)) != 0
    }


@pytest.mark.parametrize("language_id", sorted(_NEW_LANGUAGES))
def test_new_language_has_a_lexer(language_id: str) -> None:
    assert LexerRegistry.lexer_for_name(language_id) is not None


@pytest.mark.parametrize("language_id", sorted(_NEW_LANGUAGES))
def test_new_language_actually_highlights(qtbot, language_id: str) -> None:
    lexer_class, sample, _ext = _NEW_LANGUAGES[language_id]
    lexer = LexerRegistry.lexer_for_name(language_id)
    assert lexer is not None
    # the lexer is the expected kind (stock class or the built-in UDL).
    assert lexer_class in type(lexer).__name__
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(lexer)
    editor.setText(sample)
    assert _nondefault_styles(editor, sample), (
        f"lexer for {language_id!r} produced no highlight"
    )


@pytest.mark.parametrize("language_id", sorted(_NEW_LANGUAGES))
def test_new_language_extension_detection(language_id: str) -> None:
    _lexer_class, _sample, ext = _NEW_LANGUAGES[language_id]
    if language_id == "octave":
        pytest.skip("octave has no unique extension (shares .m with matlab)")
    result = detect_by_extension(f"/x/file{ext}")
    assert result is not None
    assert result.language == language_id
    # the detected language must actually resolve to a lexer.
    assert LexerRegistry.lexer_for_name(result.language) is not None


def test_every_detectable_language_has_a_lexer() -> None:
    """The invariant: any language auto-detection can produce is lexable.

    This is the regression that a ``dockerfile`` detection used to fail: it
    was detected (confidence 0.95) but had no lexer, so it opened as plain
    text while the status bar claimed "Dockerfile".
    """
    for ext, language_id in _EXTENSION_MAP.items():
        assert LexerRegistry.lexer_for_name(language_id) is not None, (
            f"detectable language {language_id!r} ({ext}) has no lexer"
        )
    for name in ("Dockerfile", "Makefile"):
        result = detect_by_extension(f"/x/{name}")
        assert result is not None and LexerRegistry.lexer_for_name(result.language)


def test_dockerfile_detected_and_highlights(qtbot) -> None:
    result = detect("/x/Dockerfile", "FROM python:3.12\nRUN pip install x\n")
    assert result.language == "dockerfile"
    lexer = LexerRegistry.lexer_for_name("dockerfile")
    assert lexer is not None
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(lexer)
    editor.setText("FROM python:3.12\n# comment\nRUN pip install x\n")
    styles = _nondefault_styles(editor, editor.text())
    assert styles, "Dockerfile keywords must be highlighted"
    # instruction and comment are both coloured (keyword + comment styles).
    assert any(s in styles for s in (1, 2, 3))


def test_every_language_id_has_a_display_name() -> None:
    for language_id in LexerRegistry.ids():
        name = LexerRegistry.display_name(language_id)
        assert name and name.strip(), f"no display name for {language_id!r}"


def test_dockerfile_lexer_handles_lowercase_instructions(qtbot) -> None:
    # Dockerfile instructions are case-insensitive.
    lexer = LexerRegistry.lexer_for_name("dockerfile")
    assert lexer is not None
    editor = Editor()
    qtbot.addWidget(editor)
    editor.set_lexer(lexer)
    editor.setText("from python:3.12\n")
    assert _nondefault_styles(editor, editor.text())


def test_block_comments_tokenized_as_comment() -> None:
    from npp.core.udl import STYLE_COMMENT, UdlDefinition, tokenize

    defn = UdlDefinition(
        name="T", line_comment="//",
        block_comment_start="/*", block_comment_end="*/", keywords=["fn"],
    )
    spans = tokenize("a /* x */ b", defn)
    comment_spans = [(start, length) for start, length, style in spans if style == STYLE_COMMENT]
    assert comment_spans == [(2, 7)]  # the /* x */ run (2..9)


def test_builtin_udl_definitions_roundtrip() -> None:
    from npp.core.builtin_languages import BUILTIN_UDL
    from npp.core.udl import UdlDefinition

    for language_id, defn in BUILTIN_UDL.items():
        assert defn.name and defn.line_comment
        assert UdlDefinition.from_dict(defn.to_dict()).to_dict() == defn.to_dict()


def test_go_rust_define_block_comments() -> None:
    from npp.core.builtin_languages import BUILTIN_UDL

    for language_id in ("go", "rust"):
        defn = BUILTIN_UDL[language_id]
        assert defn.block_comment_start == "/*"
        assert defn.block_comment_end == "*/"


# ---------------------------------------------------------------------
# P2-5 second slice: the 12 no-stock-lexer languages ported from the
# Windows ``langs.model.xml``.  The source of truth for comment syntax is
# that model file, so the exact tuple is asserted per language.
# ---------------------------------------------------------------------

#: language id -> (line_comment, block_start, block_end) from langs.model.xml
_COMMENT_SYNTAX: dict[str, tuple[str, str, str]] = {
    "actionscript": ("//", "/*", "*/"),
    "asp": ("'", "", ""),
    "erlang": ("%", "", ""),
    "go": ("//", "/*", "*/"),
    "json5": ("//", "/*", "*/"),
    "jsp": ("//", "/*", "*/"),
    "lisp": (";", "", ""),
    "php": ("//", "/*", "*/"),
    "powershell": ("#", "<#", "#>"),
    "registry": (";;", "", ""),
    "rust": ("//", "/*", "*/"),
    "scheme": (";", "", ""),
    "toml": ("#", "", ""),
    "vb": ("'", "", ""),
}


@pytest.mark.parametrize("language_id", sorted(_COMMENT_SYNTAX))
def test_builtin_udl_comment_syntax_matches_langs_model(language_id: str) -> None:
    from npp.core.builtin_languages import BUILTIN_UDL

    defn = BUILTIN_UDL[language_id]
    actual = (
        defn.line_comment, defn.block_comment_start, defn.block_comment_end
    )
    assert actual == _COMMENT_SYNTAX[language_id]


#: languages whose identifiers are case-insensitive upstream.
_CASE_INSENSITIVE = frozenset(
    {"dockerfile", "asp", "powershell", "registry", "scheme", "vb", "lisp"}
)


@pytest.mark.parametrize("language_id", sorted(_COMMENT_SYNTAX))
def test_builtin_udl_case_sensitivity_matches_langs_model(language_id: str) -> None:
    from npp.core.builtin_languages import BUILTIN_UDL

    defn = BUILTIN_UDL[language_id]
    assert defn.case_sensitive == (language_id not in _CASE_INSENSITIVE)


def test_keyword_free_languages_have_no_keywords() -> None:
    """json5 / registry have no keyword group in langs.model.xml: upstream
    colours only strings and comments, so adding keywords would be a
    misalignment."""
    from npp.core.builtin_languages import BUILTIN_UDL

    for language_id in ("json5", "registry"):
        assert BUILTIN_UDL[language_id].keywords == [], language_id


def test_jsp_reuses_the_java_keyword_set() -> None:
    """Upstream JSP is Java embedded in HTML and shares Java's keywords."""
    from npp.core.builtin_languages import BUILTIN_UDL, JAVA_KEYWORDS

    assert set(BUILTIN_UDL["jsp"].keywords) == set(JAVA_KEYWORDS)
    assert "instanceof" in BUILTIN_UDL["jsp"].keywords


def test_builtin_udl_extensions_cover_langs_model_extensions() -> None:
    """Every language id in BUILTIN_UDL is registered, and every one of its
    extensions resolves back to that same language id (no orphan extension,
    no unregistered id)."""
    from npp.core.builtin_languages import BUILTIN_UDL
    from npp.core.languagedetect import _EXTENSION_MAP
    from npp.ui.editor import LexerRegistry

    assert set(BUILTIN_UDL) <= set(LexerRegistry.ids())
    for language_id, defn in BUILTIN_UDL.items():
        for ext in defn.extensions:
            extension = f".{ext}"
            assert extension in _EXTENSION_MAP, f"{language_id} ext {ext!r} not mapped"
            assert _EXTENSION_MAP[extension] == language_id, (
                f"{extension} maps to {_EXTENSION_MAP[extension]!r}, "
                f"expected {language_id!r}"
            )
