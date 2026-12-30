"""Tests for P0-7 find/replace extras (checklist F1-F8)."""
from __future__ import annotations

import codecs

from npp.core.filesearch import replace_in_files
from npp.core.search import SearchOptions, find_all, match_from
from npp.ui.dialogs.find_in_files import FindInFilesDialog
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


# ------------------------------------------------------------------- core
def test_match_from_and_wrap() -> None:
    text = "foo bar foo"
    assert match_from(text, "foo", cursor=0).start == 0
    assert match_from(text, "foo", cursor=1).start == 8
    assert match_from(text, "foo", cursor=99).start == 0     # wrap
    assert match_from(text, "zzz", cursor=0) is None


def test_replace_in_files_basic(tmp_path) -> None:
    (tmp_path / "a.txt").write_text("old old")
    (tmp_path / "b.txt").write_text("old")
    (tmp_path / "c.txt").write_text("nothing")
    (tmp_path / "d.bin").write_text("old")
    changed, total = replace_in_files(str(tmp_path), "old", "new", include_patterns=["*.txt"])
    assert (changed, total) == (2, 3)                         # F3
    assert (tmp_path / "a.txt").read_text() == "new new"
    assert (tmp_path / "b.txt").read_text() == "new"
    assert (tmp_path / "c.txt").read_text() == "nothing"      # F5
    assert (tmp_path / "d.bin").read_text() == "old"          # not matched by glob


def test_replace_in_files_options(tmp_path) -> None:
    (tmp_path / "x.txt").write_text("Old old")
    opts = SearchOptions(match_case=True)
    changed, total = replace_in_files(str(tmp_path), "old", "new", opts, ["*.txt"])
    assert (changed, total) == (1, 1)                         # F4
    assert (tmp_path / "x.txt").read_text() == "Old new"


def test_replace_in_files_regex(tmp_path) -> None:
    (tmp_path / "r.txt").write_text("a1 a22")
    opts = SearchOptions(regex=True)
    changed, total = replace_in_files(str(tmp_path), r"a\d+", "X", opts, ["*.txt"])
    assert (changed, total) == (1, 2)
    assert (tmp_path / "r.txt").read_text() == "X X"


def test_replace_in_files_preserves_bom(tmp_path) -> None:
    p = tmp_path / "bom.txt"
    p.write_bytes(codecs.BOM_UTF8 + "old".encode("utf-8"))
    replace_in_files(str(tmp_path), "old", "new", include_patterns=["*.txt"])
    raw = p.read_bytes()
    assert raw.startswith(codecs.BOM_UTF8)
    assert raw[len(codecs.BOM_UTF8):].decode("utf-8") == "new"


# --------------------------------------------------------------------- UI
def test_find_previous_ui(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("foo bar foo")
    state.editor.setCursorPosition(0, 11)
    win._find_needle = "foo"
    win._find_opts = SearchOptions()
    assert win._find_previous() is True                        # F1
    assert state.editor.selectedText() == "foo"


def test_find_previous_menu_item(qtbot) -> None:
    win = _win(qtbot)
    search_menu = None
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Search":
            search_menu = act.menu()
            break
    texts = [a.text().replace("&", "") for a in search_menu.actions()]
    assert any("Find Previous" in t for t in texts)            # F7
    assert any("Incremental Search" in t for t in texts)


def test_incremental_search_step(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("foo bar foo baz")
    state.editor.setCursorPosition(0, 0)
    assert win._incremental_search_step("foo") is True         # F6
    assert state.editor.selectedText() == "foo"
    assert win._incremental_search_step("baz") is True
    assert state.editor.selectedText() == "baz"
    assert win._incremental_search_step("") is False


def test_find_in_files_dialog_replace_mode(qtbot) -> None:
    dlg = FindInFilesDialog()
    qtbot.addWidget(dlg)
    assert dlg.mode() == "find"                                # F8
    assert hasattr(dlg, "replace_edit")
    dlg.replace_edit.setText("new")
    assert dlg.replacement() == "new"
    dlg._accept_with("replace")
    assert dlg.mode() == "replace"


def test_main_window_replace_in_files_helper(qtbot, tmp_path) -> None:
    (tmp_path / "a.txt").write_text("old")
    win = _win(qtbot)
    changed, total = win._replace_in_files(
        str(tmp_path), "old", "new", SearchOptions(), ["*.txt"]
    )
    assert (changed, total) == (1, 1)
    assert (tmp_path / "a.txt").read_text() == "new"
