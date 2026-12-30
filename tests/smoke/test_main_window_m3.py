"""GUI smoke tests for the M3 language-intelligence features (offscreen)."""
from __future__ import annotations

import os
import tempfile

from npp.core.theme import dark_theme, light_theme
from npp.ui.folding import FoldMode
from npp.ui.main_window import MainWindow


def _write_temp(path: str, content: bytes) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


def test_open_file_auto_detects_python_by_extension(qtbot) -> None:
    tmp = tempfile.mkdtemp()
    path = _write_temp(os.path.join(tmp, "hello.py"), b"def f():\r\n    return 1\r\n")
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._open_path(path)
    state = win._current_state()
    assert state.language_id == "python"
    assert state.lexer_name == "Python"
    assert state.editor.lexer() is not None
    assert win._language_actions["python"].isChecked()


def test_open_extensionless_file_detects_python_by_content(qtbot, tmp_path) -> None:
    path = str(tmp_path / "script")
    _write_temp(path, b"import os\ndef main():\n    return 1\n")
    win = MainWindow()
    qtbot.addWidget(win)
    assert win._open_path(path)
    assert win._current_state().language_id == "python"


def test_set_language_from_menu_updates_state(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._set_language("json")
    assert state.language_id == "json"
    assert state.lexer_name == "JSON"
    assert win._language_actions["json"].isChecked()
    assert win._status_labels["language"].text() == "JSON"


def test_auto_detect_language_updates_status_label(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("const x = 1;\n")
    win._on_auto_detect_language()
    assert state.language_id == "javascript"
    assert win._status_labels["language"].text() == "JavaScript"


def test_fold_mode_switch_and_fold_all(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("def f():\n    return 1\n")
    win._set_fold_mode(FoldMode.INDENT)
    assert win._fold_mode == FoldMode.INDENT
    win._on_fold_all()
    win._on_unfold_all()


def test_insert_snippet_at_cursor(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("x = 1\n")
    state.editor.setCursorPosition(1, 0)
    # T16: snippets are language-scoped, so the tab must be a Python one.
    state.language_id = "python"
    win._on_insert_snippet()
    assert "if condition:" in state.editor.text()
    assert state.dirty is True


def test_style_all_occurrences_adds_a_rule(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("cat cat scat")
    state.editor.setCursorPosition(0, 1)
    win._on_style_all_occurrences()
    assert [r.token for r in state.highlight_store.rules()] == ["cat"]
    win._on_clear_token_highlights()
    assert state.highlight_store.rules() == []


def test_theme_switch_paints_editor(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._on_set_theme(dark_theme())
    assert state.editor.paper().name().lower() == "#1e1e1e"
    win._on_set_theme(light_theme())
    assert state.editor.paper().name().lower() == "#ffffff"
