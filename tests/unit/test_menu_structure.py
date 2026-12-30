"""Menu-structure regression tests for the KB261227 phase-2 regrouping.

Locks in the new Edit / Format / Tools organisation so later changes do not
silently reintroduce the overlap:

* Format owns document shaping: format, encoding, line endings,
  spaces/tabs, trim, line cleanup (duplicates / empty lines), sort.
* Edit owns insertion and line movement (no sort / no cleanup families).
* Tools > Text Tools owns encode/decode + crypto; hash/checksum lives
  directly under Tools.
"""
from __future__ import annotations

from npp.qt import QAction
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def _top_menu(win: MainWindow, name: str):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == name:
            return act.menu()
    raise AssertionError(f"menu {name} not found")


def _labels(win: MainWindow, name: str) -> list[str]:
    found: list[str] = []

    def walk(menu) -> None:
        for act in menu.actions():
            if act.menu() is not None:
                found.append("+ " + act.text().replace("&", ""))
                walk(act.menu())
            else:
                found.append(act.text().replace("&", ""))

    walk(_top_menu(win, name))
    return found


def _has(labels: list[str], needle: str) -> bool:
    return any(needle in item for item in labels)


# ------------------------------------------------------------------ Format
def test_format_owns_document_shaping(qtbot) -> None:
    labels = _labels(qtbot and _win(qtbot), "Format")
    assert _has(labels, "Format Document")
    assert _has(labels, "En coding") or _has(labels, "Encoding")
    assert _has(labels, "Line Endings")
    assert _has(labels, "Convert to LF")
    assert _has(labels, "Spaces / Tabs")
    assert _has(labels, "Trim Trailing Spaces")
    assert _has(labels, "Remove Empty Lines")
    assert _has(labels, "Sort Lines")
    assert _has(labels, "Lexicographic Ascending")
    assert _has(labels, "Convert Case")
    assert _has(labels, "Toggle Block Comment")


# -------------------------------------------------------------------- Edit
def test_edit_has_no_sort_and_no_cleanup(qtbot) -> None:
    labels = _labels(_win(qtbot), "Edit")
    assert not _has(labels, "Sort Lines")
    assert not _has(labels, "Lexicographic")
    assert not _has(labels, "Remove Empty Lines")
    assert not _has(labels, "Trim Trailing")
    assert not _has(labels, "Convert Case")
    assert not _has(labels, "Toggle Block Comment")
    # Random ID stays in Edit (round 2: insertion action next to date/time).
    assert _has(labels, "Random ID (short)")
    # core edit actions stay
    assert _has(labels, "Undo") and _has(labels, "Redo")
    assert _has(labels, "Duplicate Line")
    assert _has(labels, "Move Line Up")
    assert _has(labels, "Join Lines")
    assert _has(labels, "Insert Date/Time")


def test_case_and_comment_live_in_format(qtbot) -> None:
    """KB261227 phase-2 round 2: case conversion + comment = document shaping."""
    fmt = _labels(_win(qtbot), "Format")
    assert _has(fmt, "Convert Case")
    assert _has(fmt, "UPPERCASE")
    assert _has(fmt, "Toggle Block Comment")
    edit = _labels(_win(qtbot), "Edit")
    assert not _has(edit, "UPPERCASE")
    assert not _has(edit, "Toggle Block Comment")


def test_random_id_and_file_copy_placement(qtbot) -> None:
    """Random ID = insertion (Edit); Copy File Name/Path = file utils (File)."""
    edit = _labels(_win(qtbot), "Edit")
    assert _has(edit, "Random ID (short)")
    file_labels = _labels(_win(qtbot), "File")
    assert _has(file_labels, "Copy File Name")
    assert _has(file_labels, "Copy File Path")
    tools = _labels(_win(qtbot), "Tools")
    assert not _has(tools, "Copy File Name")


# ------------------------------------------------------------------- Tools
def test_tools_crypto_and_hash_layout(qtbot) -> None:
    labels = _labels(_win(qtbot), "Tools")
    # crypto conversions inside Text Tools
    assert _has(labels, "ROT13")
    assert _has(labels, "XOR Cipher (passphrase)...")
    assert _has(labels, "Hex Encode") and _has(labels, "Hex Decode")
    assert _has(labels, "Base64 Encode")
    # hash submenu directly under Tools
    assert _has(labels, "+ Hash / Checksum")
    assert _has(labels, "MD5 of Document")
    assert _has(labels, "SHA256 of Selection")
    # migrated-away items must not linger in Text Tools
    assert not any(item == "Convert to LF" for item in labels)
    assert not any(item == "Trim Trailing Spaces" for item in labels)


def test_no_cross_menu_duplicate_actions(qtbot) -> None:
    """Editable actions (non-separator) must appear exactly once menubar-wide."""
    win = _win(qtbot)
    seen: dict[str, int] = {}

    def walk(menu) -> None:
        for act in menu.actions():
            if act.menu() is not None:
                walk(act.menu())
            else:
                text = act.text().replace("&", "")
                if text and act not in (None,):
                    seen[text] = seen.get(text, 0) + 1

    walk(win.menuBar())
    dupes = {k: v for k, v in seen.items() if v > 1}
    # The Language menu legitimately repeats display names for aliased lexer
    # ids (latex/tex, bash/shell) -- that is a pre-existing registry quirk,
    # not a menu-structure bug.  Everything else must be unique.
    allowed = {"LaTeX", "MATLAB", "Shell"}
    unexpected = {k: v for k, v in dupes.items() if k not in allowed}
    assert not unexpected, unexpected


def test_duplicate_line_cleanup_removed_from_edit(qtbot) -> None:
    labels = _labels(_win(qtbot), "Edit")
    assert not _has(labels, "Remove Consecutive Duplicate Lines")
    assert not _has(labels, "Remove Any Duplicate Lines")
    fmt = _labels(_win(qtbot), "Format")
    assert _has(fmt, "Remove Consecutive Duplicate Lines")
    assert _has(fmt, "Remove Any Duplicate Lines")
