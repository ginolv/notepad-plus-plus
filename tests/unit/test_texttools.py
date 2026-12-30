"""Unit tests for T15: text toolset (pure functions + UI wiring)."""
from __future__ import annotations

import pytest

from npp.core import texttools as tt
from npp.core.settings import DEFAULT_TAB_WIDTH, AppSettings
from npp.ui.main_window import MainWindow


class FakeClipboard:
    def __init__(self) -> None:
        self.text = ""

    def set_text(self, text: str) -> None:
        self.text = text

    def get_text(self) -> str:
        return self.text

    def has_text(self) -> bool:
        return bool(self.text)


# ------------------------------------------------------------- pure functions
def test_md5_hex_known_value() -> None:
    assert tt.md5_hex("hello") == "5d41402abc4b2a76b9719d911017c592"
    assert tt.md5_hex("") == "d41d8cd98f00b204e9800998ecf8427e"


def test_random_token_short_is_eight_hex_chars() -> None:
    token = tt.random_token(short=True)
    assert len(token) == 8
    assert all(c in "0123456789abcdef" for c in token)
    assert token != tt.random_token(short=True)  # collisions are vanishingly rare


def test_random_token_uuid_format() -> None:
    token = tt.random_token(short=False)
    assert len(token) == 36
    assert token.count("-") == 4


def test_url_encode_reserves_slash_by_default() -> None:
    assert tt.url_encode("a/b c") == "a/b%20c"


def test_url_encode_all_encodes_slash() -> None:
    assert tt.url_encode("a/b c", safe="") == "a%2Fb%20c"


def test_url_decode_roundtrip() -> None:
    encoded = tt.url_encode("a b/c", safe="")
    assert tt.url_decode(encoded) == "a b/c"


def test_url_decode_leaves_stray_percent_alone() -> None:
    assert tt.url_decode("%zz") == "%zz"  # does not raise


def test_base64_roundtrip() -> None:
    encoded = tt.base64_encode("hello world")
    assert encoded == "aGVsbG8gd29ybGQ="
    assert tt.base64_decode(encoded) == "hello world"


def test_base64_decode_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        tt.base64_decode("!!!not-base64!!!")


@pytest.mark.parametrize(
    "eol,expected",
    [
        (tt.EOL_LF, "a\nb\nc\n"),
        (tt.EOL_CRLF, "a\r\nb\r\nc\r\n"),
        (tt.EOL_CR, "a\rb\rc\r"),
    ],
)
def test_eol_convert_uniform(eol: str, expected: str) -> None:
    assert tt.eol_convert("a\r\nb\rc\n", eol) == expected


def test_eol_convert_preserves_trailing_newline() -> None:
    assert tt.eol_convert("x\r\ny\r\n", tt.EOL_LF) == "x\ny\n"


def test_eol_convert_rejects_bad_eol() -> None:
    with pytest.raises(ValueError):
        tt.eol_convert("a\n", "|")


def test_space_to_tab_whole_document() -> None:
    assert tt.space_to_tab("    a\n    b\n") == "\ta\n\tb\n"
    assert tt.space_to_tab("a    b") == "a\tb"


def test_space_to_tab_leading_only() -> None:
    # a 6-space indent becomes 1 tab + 2 spaces (tab-aligned from column 0).
    assert tt.space_to_tab("      x\n  y\n", leading_only=True) == "\t  x\n  y\n"


def test_space_to_tab_custom_width() -> None:
    assert tt.space_to_tab("    a\n", tab_width=8) == "    a\n"


def test_tab_to_space_whole_document() -> None:
    assert tt.tab_to_space("\ta\n\tb\n") == "    a\n    b\n"
    assert tt.tab_to_space("a\tb") == "a    b"


def test_tab_to_space_leading_only() -> None:
    assert tt.tab_to_space("\t\tx\n  y\n", leading_only=True) == "        x\n  y\n"


def test_tab_to_space_custom_width() -> None:
    assert tt.tab_to_space("\tx\n", tab_width=2) == "  x\n"


def test_trim_leading_per_line() -> None:
    assert tt.trim_leading("  a\n\tb\n   \n") == "a\nb\n\n"


def test_trim_trailing_per_line() -> None:
    assert tt.trim_trailing("a  \nb\t\n\n") == "a\nb\n\n"


def test_space_tab_roundtrip() -> None:
    text = "    alpha\n        beta\n"
    assert tt.tab_to_space(tt.space_to_tab(text)) == text


# --------------------------------------------------------------------- settings
def test_settings_tab_width_default() -> None:
    assert AppSettings().tab_width == DEFAULT_TAB_WIDTH


def test_settings_tab_width_roundtrip_and_clamp() -> None:
    assert AppSettings.from_dict(AppSettings(tab_width=6).to_dict()).tab_width == 6
    assert AppSettings(tab_width=999).normalized().tab_width == 16
    assert AppSettings(tab_width=0).normalized().tab_width == 1
    assert AppSettings(tab_width="x").normalized().tab_width == DEFAULT_TAB_WIDTH


# ----------------------------------------------------------------- main window
def _win(qtbot, clipboard: FakeClipboard | None = None) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    win.services.clipboard = clipboard or FakeClipboard()
    return win


def _state(win: MainWindow, text: str = "alpha beta alpha"):
    state = win._new_tab()
    state.editor.setText(text)
    return state


def test_md5_document_copies_to_clipboard(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    _state(win, "hello")
    win._on_tool_md5_document()
    assert cb.text == "5d41402abc4b2a76b9719d911017c592"


def test_md5_selection_copies_to_clipboard(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = _state(win, "hello world")
    state.editor.setSelection(0, 0, 0, 5)
    win._on_tool_md5_selection()
    assert cb.text == "5d41402abc4b2a76b9719d911017c592"


def test_md5_selection_empty_does_not_copy(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    _state(win)
    win._on_tool_md5_selection()
    assert cb.text == ""


def test_random_short_id_inserts_at_cursor(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "ab")
    state.editor.setCursorPosition(0, 1)
    win._on_tool_random_short()
    text = state.editor.text()
    assert text.startswith("a") and text.endswith("b")
    inserted = text[1:-1]
    assert len(inserted) == 8
    assert state.dirty


def test_url_encode_selection(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a/b c")
    state.editor.setSelection(0, 0, 0, len("a/b c"))
    win._on_tool_url_encode()
    # the selection is collapsed by the replace, so read the document text.
    assert state.editor.text() == "a/b%20c"


def test_url_encode_all_selection(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a/b c")
    state.editor.setSelection(0, 0, 0, len("a/b c"))
    win._on_tool_url_encode_all()
    assert state.editor.text() == "a%2Fb%20c"


def test_base64_decode_failure_shows_message(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "!!!nope!!!")
    state.editor.setSelection(0, 0, 0, len("!!!nope!!!"))
    win._on_tool_base64_decode()  # must not raise
    assert state.editor.text() == "!!!nope!!!"  # unchanged


def test_base64_decode_selection_roundtrip(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "aGVsbG8=")
    state.editor.setSelection(0, 0, 0, len("aGVsbG8="))
    win._on_tool_base64_decode()
    assert state.editor.text() == "hello"


def test_eol_convert_action_whole_document(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a\nb\nc\n")
    win._on_tool_eol(tt.EOL_CRLF)
    assert state.editor.text() == "a\r\nb\r\nc\r\n"
    assert state.dirty


def test_eol_convert_noop_when_already_normalised(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a\nb\n")
    # the action itself leaves the text untouched (no undo step is pushed).
    win._on_tool_eol(tt.EOL_LF)
    assert state.editor.text() == "a\nb\n"
    assert win._replace_document(state, "a\nb\n") is False


def test_space_tab_action_uses_settings_width(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "    a\n")
    win._settings.tab_width = 4
    win._on_tool_space_tab("s2t", False)
    assert state.editor.text() == "\ta\n"
    win._on_tool_space_tab("t2s", False)
    assert state.editor.text() == "    a\n"


def test_trim_trailing_action(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a  \nb\t\n")
    win._on_tool_trim("trailing")
    assert state.editor.text() == "a\nb\n"


def test_trim_leading_action(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "  a\n\tb\n")
    win._on_tool_trim("leading")
    assert state.editor.text() == "a\nb\n"


def test_copy_file_name_and_path(qtbot, tmp_path) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._new_tab()
    state.path = str(tmp_path / "hello.py")
    win._on_tool_copy_name()
    assert cb.text == "hello.py"
    win._on_tool_copy_path()
    assert cb.text == str(tmp_path / "hello.py")


def test_copy_path_unsaved_tab_shows_message(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    _state(win)
    win._on_tool_copy_path()
    assert cb.text == ""


def test_replace_document_is_undoable(qtbot) -> None:
    win = _win(qtbot)
    state = _state(win, "a\nb\n")
    assert win._replace_document(state, "x\ny\n") is True
    assert state.editor.text() == "x\ny\n"
    state.editor.undo()
    assert state.editor.text() == "a\nb\n"


def test_text_tools_menu_has_items(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    found = []

    def walk(menu) -> None:
        for action in menu.actions():
            if action.menu() is not None:
                walk(action.menu())
            else:
                found.append(action.text().replace("&", ""))

    walk(win.menuBar())
    for text in (
        "MD5 of Document",
        "URL Encode (reserve /)",
        "Base64 Decode",
        "Trim Trailing Spaces",
        "Copy File Path",
    ):
        assert text in found