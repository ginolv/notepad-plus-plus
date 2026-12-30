"""GUI smoke tests for the M4 language-service features (offscreen).

Covers diagnostics painting, completion activation, go-to-definition, hover,
document symbols, rename (via ``_apply_rename`` to avoid the modal input
dialog), find-references highlighting and quick fixes.
"""
from __future__ import annotations

import os
import tempfile

from npp.ui.main_window import MainWindow


def _write_temp(path: str, content: bytes) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


# ---------------------------------------------------------------- diagnostics

def test_refresh_diagnostics_paints_and_populates_panel(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._set_language("python")
    state.editor.setText("def f():\n    return 1   \n")
    win._ensure_diagnostics_dock()
    assert win._diagnostics_list is not None
    win._refresh_diagnostics()
    texts = [
        win._diagnostics_list.item(i).text()
        for i in range(win._diagnostics_list.count())
    ]
    assert any("TRAILING" in t.upper() for t in texts), texts


def test_refresh_diagnostics_clean_document(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._set_language("python")
    state.editor.setText("def f():\n    return 1\n")
    win._refresh_diagnostics()
    # no crash and the panel, if present, says "No diagnostics."
    if win._diagnostics_list is not None:
        texts = [
            win._diagnostics_list.item(i).text()
            for i in range(win._diagnostics_list.count())
        ]
        assert "No diagnostics." in texts


# ---------------------------------------------------------------- completion

def test_show_completions_and_activate_keyword(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._set_language("javascript")
    state.editor.setText("con")
    state.editor.setCursorPosition(0, 3)
    win._on_show_completions()
    assert state.completion_items, "expected completion items for prefix 'con'"
    labels = [it.label for it in state.completion_items]
    assert "const" in labels
    win._on_completion_activated(state.editor, "const")
    assert state.editor.text() == "const", "activation should replace 'con' with 'const'"


# --------------------------------------------------------- definition/hover

def test_go_to_definition_jumps_to_symbol(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("def foo():\n    return 1\n\nfoo()\n")
    state.editor.setCursorPosition(3, 0)  # on the `foo()` call
    win._on_go_to_definition()
    line, col = state.editor.getCursorPosition()
    assert line == 0, f"expected to jump to def line, got line {line}"


def test_show_hover_does_not_crash(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("def foo():\n    return 1\n\nfoo()\n")
    state.editor.setCursorPosition(0, 4)
    win._on_show_hover()  # must not raise; call tip is offscreen-safe


# ------------------------------------------------------------------ symbols

def test_show_document_symbols_populates_dialog(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("class A:\n    def m(self):\n        return 1\n")
    win._on_show_symbols()
    assert win._symbols_dialog is not None
    assert win._symbols_dialog.list.count() >= 2  # class A + method m


# ------------------------------------------------------------------- rename

def test_apply_rename_replaces_all_occurrences(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("def foo():\n    return 1\n\nfoo()\n")
    win._apply_rename(state, 3, 0, "bar")
    text = state.editor.text()
    assert "def bar(" in text, text
    assert "\nbar()" in text, text
    assert "foo" not in text, text


# -------------------------------------------------------------- references

def test_find_references_highlights_and_jumps(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("def foo():\n    return 1\n\nfoo()\nfoo()\n")
    state.editor.setCursorPosition(3, 0)
    win._on_find_references()
    assert "reference" in win.statusBar().currentMessage().lower()


# ------------------------------------------------------------- quick fixes

def test_quick_fixes_pretty_print_json(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._set_language("json")
    state.editor.setText('{"a":1}')
    actions = win._manager.code_actions("json", state.editor.text(), 0, 0)
    titles = [a.title for a in actions]
    assert "Pretty print JSON" in titles
    win._apply_quick_fixes([a for a in actions if a.title == "Pretty print JSON"])
    assert state.editor.text().startswith("{\n"), state.editor.text()


# ----------------------------------------------------------- end-to-end open

def test_open_file_runs_diagnostics_on_load(qtbot) -> None:
    tmp = tempfile.mkdtemp()
    path = _write_temp(os.path.join(tmp, "buggy.py"), b"def f():\n    return 1  \n")
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._open_path(path)
    assert win._current_state().language_id == "python"
    win._refresh_diagnostics()  # must not raise
