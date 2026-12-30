"""Tests for P0-10 File menu utilities (checklist F1-F10)."""
from __future__ import annotations

from npp.core.recent import add_recent, clean_recent, remove_recent
from npp.core.settings import AppSettings
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


# ------------------------------------------------------------- MRU core
def test_add_recent_order_and_dedupe() -> None:
    files = add_recent([], "/a")
    files = add_recent(files, "/b")
    files = add_recent(files, "/c")
    assert files == ["/c", "/b", "/a"]
    files = add_recent(files, "/a")
    assert files == ["/a", "/c", "/b"]


def test_add_recent_caps_length() -> None:
    files: list[str] = []
    for i in range(15):
        files = add_recent(files, f"/f{i}", limit=10)
    assert len(files) == 10
    assert files[0] == "/f14"


def test_remove_recent_and_clean_recent() -> None:
    assert remove_recent(["/a", "/b"], "/a") == ["/b"]
    assert clean_recent(["/a", 3, "", "/a", "/b"]) == ["/a", "/b"]
    assert clean_recent("not a list") == []


def test_settings_recent_round_trip() -> None:
    s = AppSettings.from_dict({"recent_files": ["/a", "/a", 5, "/b"]})
    assert s.recent_files == ["/a", "/b"]
    restored = AppSettings.from_dict(s.to_dict())
    assert restored.recent_files == ["/a", "/b"]


# ------------------------------------------------------------ file actions
def test_save_all_writes_dirty_tabs(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    s1 = win._current_state()
    p1 = tmp_path / "a.txt"
    s1.path = str(p1)
    s1.editor.setText("A")
    s1.dirty = True
    s2 = win._new_tab()
    p2 = tmp_path / "b.txt"
    s2.path = str(p2)
    s2.editor.setText("B")
    s2.dirty = True
    assert win._on_save_all() == 2                   # F1
    assert p1.read_text() == "A"
    assert p2.read_text() == "B"
    assert s1.dirty is False and s2.dirty is False


def test_reload_from_disk(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    p = tmp_path / "r.txt"
    p.write_text("old")
    assert win._open_path(str(p)) is True
    state = win._current_state()
    assert state.editor.text() == "old"
    p.write_text("new content")
    state.dirty = True
    assert win._on_reload_current() is True          # F2
    assert state.editor.text() == "new content"
    assert state.dirty is False


def test_save_copy_as(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    state = win._current_state()
    original = tmp_path / "orig.txt"
    original.write_text("x")
    state.path = str(original)
    state.editor.setText("copy body")
    copy = tmp_path / "copy.txt"
    assert win._save_copy_as_to(str(copy)) is True     # F3
    assert copy.read_text() == "copy body"
    assert state.path == str(original)


def test_rename_current(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    state = win._current_state()
    old = tmp_path / "old.txt"
    old.write_text("x")
    state.path = str(old)
    new = tmp_path / "new.txt"
    assert win._rename_current_to(str(new)) is True    # F4
    assert not old.exists()
    assert new.exists()
    assert state.path == str(new)


def test_delete_current(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    state = win._current_state()
    p = tmp_path / "gone.txt"
    p.write_text("x")
    state.path = str(p)
    assert win._delete_current_file() is True          # F5
    assert not p.exists()
    assert state.path is None


def test_unsaved_tab_protection(qtbot) -> None:
    win = _win(qtbot)
    assert win._on_reload_current() is False           # F9
    assert win._save_copy_as_to("") is False
    assert win._rename_current_to("/tmp/whatever") is False
    assert win._delete_current_file() is False


def test_recent_files_recorded_and_ordered(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    paths = []
    for name in ("one.txt", "two.txt", "three.txt"):
        p = tmp_path / name
        p.write_text(name)
        paths.append(str(p))
        win._open_path(str(p))
    assert win._settings.recent_files == [paths[2], paths[1], paths[0]]   # F6
    # re-open the oldest -> moves to the front
    win._open_path(paths[0])
    assert win._settings.recent_files[0] == paths[0]


def test_recent_files_persist(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    p = tmp_path / "persist.txt"
    p.write_text("x")
    win._open_path(str(p))
    loaded = AppSettings.load(win._settings_file())    # F7
    assert loaded.recent_files == [str(p)]


def test_recent_menu_is_dynamic(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    p = tmp_path / "menu.txt"
    p.write_text("x")
    win._open_path(str(p))
    labels = [a.text() for a in win._recent_menu.actions()]
    assert any(str(p) in t for t in labels)            # F8
    win._clear_recent_files()
    assert win._settings.recent_files == []
    labels = [a.text() for a in win._recent_menu.actions()]
    assert any("no recent files" in t.lower() for t in labels)


def _file_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "File":
            return act.menu()
    raise AssertionError("File menu not found")


def _all_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        out.append(act.text().replace("&", ""))
        if act.menu() is not None:
            out.extend(_all_texts(act.menu()))
    return out


def test_file_menu_items(qtbot) -> None:
    win = _win(qtbot)
    texts = _all_texts(_file_menu(win))                # F10
    for label in (
        "Save All", "Reload from Disk", "Save a Copy As", "Rename", "Delete",
        "Recent Files",
    ):
        assert any(label in t for t in texts), label
