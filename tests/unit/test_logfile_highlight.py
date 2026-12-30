"""Log-file syntax highlighting (fixed semantic level colours).

A ``LogLexer`` colours log levels with *fixed* semantic colours (red error,
amber warn, green pass, blue info, grey debug/trace) plus a timestamp style,
and keeps those colours when the theme changes (``fixed_colors``) -- only the
paper follows the theme background.
"""
from __future__ import annotations

from npp.core.logfile import (
    STYLE_DEFAULT,
    STYLE_DEBUG,
    STYLE_ERROR,
    STYLE_INFO,
    STYLE_PASS,
    STYLE_TIMESTAMP,
    STYLE_TRACE,
    STYLE_WARN,
    tokenize_log,
)
from npp.core.languagedetect import detect_by_extension
from npp.core.theme import dark_theme
from npp.qt import QApplication, QColor, QsciScintilla
from npp.ui.editor import Editor, LexerRegistry
from npp.ui.logfile_lexer import LogLexer
from npp.ui.theme import apply_theme_to_lexer

SAMPLE = (
    '2026-12-29 17:16:56 ERROR server crashed\n'
    '2026-12-29 17:16:57 WARN disk almost full\n'
    '2026-12-29 17:16:58 SUCCESS job finished\n'
    '2026-12-29 17:16:59 INFO connection opened\n'
    '2026-12-29 17:17:00 DEBUG cache miss\n'
    '2026-12-29 17:17:01 TRACE retry 3\n'
)


def _styles(text: str) -> list[int]:
    out = [STYLE_DEFAULT] * len(text)
    for start, length, style in tokenize_log(text):
        for k in range(start, start + length):
            out[k] = style
    return out


# ----------------------------------------------------------------- levels
def test_error_level_is_red() -> None:
    styles = _styles("ERROR FAIL FAILED FAILURE EXCEPTION FATAL CRITICAL\n")
    for word in ("ERROR", "FAIL", "FAILED", "FAILURE", "EXCEPTION", "FATAL", "CRITICAL"):
        assert styles["ERROR FAIL FAILED FAILURE EXCEPTION FATAL CRITICAL".index(word)] == STYLE_ERROR


def test_warn_level_is_amber() -> None:
    styles = _styles("WARN WARNING\n")
    assert styles[0] == STYLE_WARN
    assert styles[5] == STYLE_WARN


def test_pass_level_is_green() -> None:
    styles = _styles("SUCCEED SUCCEEDED SUCCESS PASS PASSED\n")
    for word in ("SUCCEED", "SUCCEEDED", "SUCCESS", "PASS", "PASSED"):
        assert styles["SUCCEED SUCCEEDED SUCCESS PASS PASSED".index(word)] == STYLE_PASS


def test_info_debug_trace_levels() -> None:
    text = "INFO NOTICE DEBUG DBG TRACE VERBOSE\n"
    styles = _styles(text)
    assert styles[text.index("INFO")] == STYLE_INFO
    assert styles[text.index("NOTICE")] == STYLE_INFO
    assert styles[text.index("DEBUG")] == STYLE_DEBUG
    assert styles[text.index("DBG")] == STYLE_DEBUG
    assert styles[text.index("TRACE")] == STYLE_TRACE
    assert styles[text.index("VERBOSE")] == STYLE_TRACE


def test_case_insensitive_match() -> None:
    styles = _styles("error Error ERROR\n")
    assert styles[0] == STYLE_ERROR
    assert styles[6] == STYLE_ERROR
    assert styles[12] == STYLE_ERROR


def test_whole_word_boundary() -> None:
    styles = _styles("ERRORS ERRORED\n")
    # "ERRORS"/"ERRORED" are not the keyword "ERROR" (whole-word match).
    assert styles[0] == STYLE_DEFAULT
    assert styles[6] == STYLE_DEFAULT


# ------------------------------------------------------------- timestamps
def test_timestamp_styles() -> None:
    text = '2026-12-29 17:16:56 ERROR\n[2026-12-29 17:16:56] WARN\n17:16:56 INFO\n'
    styles = _styles(text)
    assert styles[text.index("2026-12-29 17:16:56")] == STYLE_TIMESTAMP
    assert styles[text.index("[2026-12-29 17:16:56]")] == STYLE_TIMESTAMP
    assert styles[text.index("17:16:56")] == STYLE_TIMESTAMP


def test_timestamp_not_matched_inside_identifier() -> None:
    text = "foo2026-12-29\n"
    styles = _styles(text)
    # a date glued to a word is not a timestamp (boundary guard).
    assert styles[3] == STYLE_DEFAULT


# ------------------------------------------------------------- Scintilla
def test_log_renders_via_scintilla(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LogLexer()
    lexer.setParent(editor)
    editor.set_lexer(lexer)
    editor.setText(SAMPLE)
    editor.show()
    QApplication.processEvents()

    def style_at(pos: int) -> int:
        return editor.SendScintilla(QsciScintilla.SCI_GETSTYLEAT, pos)

    assert style_at(SAMPLE.index("ERROR")) == STYLE_ERROR
    assert style_at(SAMPLE.index("WARN")) == STYLE_WARN
    assert style_at(SAMPLE.index("SUCCESS")) == STYLE_PASS
    assert style_at(SAMPLE.index("INFO")) == STYLE_INFO
    assert style_at(SAMPLE.index("2026-12-29")) == STYLE_TIMESTAMP


# -------------------------------------------------------- fixed colours
def test_log_lexer_description_and_fixed_flag() -> None:
    lexer = LogLexer()
    assert lexer.fixed_colors is True
    assert lexer.description(STYLE_ERROR) == "Error level"
    assert lexer.description(STYLE_TIMESTAMP) == "Timestamp"
    assert lexer.language() == "Log file"


def test_log_lexer_keeps_semantic_colors_after_theme(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = LogLexer()
    lexer.setParent(editor)
    editor.set_lexer(lexer)
    editor.setText("ERROR\n")
    editor.show()
    QApplication.processEvents()

    dark = dark_theme()
    apply_theme_to_lexer(lexer, dark)
    # semantic foregrounds survive the theme switch...
    assert lexer.color(STYLE_ERROR).name() == "#ff5555"
    assert lexer.color(STYLE_WARN).name() == "#ffb86c"
    assert lexer.color(STYLE_PASS).name() == "#50fa7b"
    # ...while the paper follows the theme background.
    assert lexer.paper(STYLE_ERROR).name() == QColor(dark.background).name()


# ------------------------------------------------------------- registry
def test_logfile_registered_in_registry() -> None:
    assert "logfile" in LexerRegistry.ids()
    assert LexerRegistry.display_name("logfile") == "Log file"
    lexer = LexerRegistry.lexer_for_path("/tmp/app.log")
    assert isinstance(lexer, LogLexer)
    assert isinstance(LexerRegistry.lexer_for_path("/tmp/app.logfile"), LogLexer)


def test_logfile_detected_by_extension() -> None:
    assert detect_by_extension("/tmp/app.log").language == "logfile"
    assert detect_by_extension("/tmp/app.LOG").language == "logfile"
    assert detect_by_extension("/tmp/app.logfile").language == "logfile"
