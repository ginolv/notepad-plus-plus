"""Tests for P0-11 hash tools (checklist H1-H8)."""
from __future__ import annotations

from npp.core import texttools as tt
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


def _win(qtbot, clipboard: FakeClipboard | None = None) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    win.services.clipboard = clipboard or FakeClipboard()
    return win


def test_sha1_hex_known() -> None:
    assert tt.sha1_hex("abc") == "a9993e364706816aba3e25717850c26c9cd0d89d"   # H1


def test_sha256_hex_known() -> None:
    assert tt.sha256_hex("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"   # H2
    )


def test_sha512_hex_known() -> None:
    assert tt.sha512_hex("abc") == (
        "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
        "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f"   # H3
    )


def test_file_digest_matches_text_hash(tmp_path) -> None:
    p = tmp_path / "data.txt"
    p.write_text("hello", encoding="utf-8")
    assert tt.file_digest(str(p), "md5") == tt.md5_hex("hello")        # H4
    assert tt.file_digest(str(p), "sha1") == tt.sha1_hex("hello")      # H5
    assert tt.file_digest(str(p), "sha256") == tt.sha256_hex("hello")
    assert tt.file_digest(str(p), "sha512") == tt.sha512_hex("hello")


def test_file_digest_bad_algorithm(tmp_path) -> None:
    p = tmp_path / "x.txt"
    p.write_text("x")
    try:
        tt.file_digest(str(p), "nope")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_hash_document_copies_to_clipboard(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("abc")
    win._on_tool_hash("sha256", "document")                            # H6
    assert cb.text == tt.sha256_hex("abc")


def test_hash_selection_copies_to_clipboard(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("xxabcxx")
    state.editor.setSelection(0, 2, 0, 5)
    win._on_tool_hash("sha1", "selection")
    assert cb.text == tt.sha1_hex("abc")


def test_hash_selection_without_selection_is_noop(qtbot) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    state = win._current_state()
    state.editor.setText("abc")
    state.editor.setCursorPosition(0, 0)
    win._on_tool_hash("sha512", "selection")                           # H8
    assert cb.text == ""


def test_hash_file_programmatic(qtbot, tmp_path) -> None:
    cb = FakeClipboard()
    win = _win(qtbot, cb)
    p = tmp_path / "f.bin"
    p.write_text("hello")
    win._on_tool_hash_file("sha1", str(p))
    assert cb.text == tt.sha1_hex("hello")


def _tools_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Tools":
            return act.menu()
    raise AssertionError("Tools menu not found")


def _all_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        out.append(act.text().replace("&", ""))
        if act.menu() is not None:
            out.extend(_all_texts(act.menu()))
    return out


def test_hash_menu_items(qtbot) -> None:
    win = _win(qtbot)
    texts = _all_texts(_tools_menu(win))                               # H7
    for algo in ("SHA1", "SHA256", "SHA512"):
        for suffix in ("of Document", "of Selection", "From File"):
            assert any(f"{algo} {suffix}" in t for t in texts), (algo, suffix)
    assert any("MD5 From File" in t for t in texts)
