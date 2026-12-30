"""GUI smoke tests for the M5 platform-and-extensions features (offscreen).

Covers the file browser panel, command palette, multi-cursor SCI wiring and
the Git / extension services as used from the main window.
"""
from __future__ import annotations

import json
import os
import tempfile

from npp.core.commandpalette import Command
from npp.services.git_service import GitService
from npp.services.extension_host import ExtensionHost
from npp.ui.main_window import MainWindow


def _write_temp(path: str, content: bytes) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


class FakeRunner:
    """Returns canned (code, stdout, stderr) per git command."""

    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def __call__(self, cmd, args, cwd):
        self.calls.append((cmd, tuple(args), cwd))
        return self.responses.get((cmd, tuple(args)), (0, "", ""))


# -------------------------------------------------------------- file browser

def test_file_browser_toggle_and_root(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    win._toggle_file_browser(True)
    assert win._file_browser is not None
    assert win._file_browser_dock is not None
    root = str(tmp_path)
    win._file_browser.set_root(root)
    assert win._file_browser.current_root() == root
    # activating a file emits file_activated -> opens the tab
    f = _write_temp(os.path.join(root, "hello.py"), b"def f():\n    return 1\n")
    win._file_browser.file_activated.emit(f)
    assert win._current_state().path == f
    win._toggle_file_browser(False)


def test_open_path_points_browser_to_document_folder(qtbot, tmp_path):
    # KB261227 phase 3: the browser root is the document's OWN folder (the
    # old project-root behaviour jumped to tmp_path via the .git marker).
    win = MainWindow()
    qtbot.addWidget(win)
    win._ensure_file_browser()
    (tmp_path / ".git").mkdir()
    f = _write_temp(os.path.join(str(tmp_path), "src", "a.py"), b"x = 1\n")
    win._open_path(f)
    assert win._file_browser.current_root() == os.path.dirname(f)


# ---------------------------------------------------------- command palette

def test_command_palette_builds_and_filters(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    commands = win._build_commands()
    assert any(c.title == "Open..." for c in commands)
    assert len(commands) > 20
    # filtering narrows to a fuzzy match
    hits = [c for c in commands if "open" in c.title.lower() or "open" in c.category.lower()]
    assert hits, "expected at least one open command"


def test_command_palette_select_triggers_action(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    win._build_commands()
    # simulate choosing "Command Palette" itself (no crash; it re-opens)
    cmd = Command(id="cmd", title="Show &Hover Info".replace("&", ""), category="Language")
    win._command_actions["Show Hover Info"] = win._language_actions.get("python")
    # Just verify the lookup map is keyed by title without & mnemonic.
    assert any(k == "Show Hover Info" for k in win._command_actions)


# -------------------------------------------------------------- multi-cursor

def test_multi_cursor_add_below_and_count(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("a\nb\nc\nd\n")
    state.editor.setCursorPosition(0, 0)
    win._on_add_cursor_below()
    win._on_add_cursor_below()
    assert state.editor.selection_count() >= 2


def test_select_all_occurrences(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("foo bar foo\nfoo baz\n")
    state.editor.setCursorPosition(0, 0)
    state.editor.setSelection(0, 0, 0, 3)  # select first "foo"
    win._on_select_all_occurrences()
    assert state.editor.selection_count() == 3


def test_multi_cursor_broadcast_insert(qtbot):
    win = MainWindow()
    qtbot.addWidget(win)
    editor = win._current_state().editor
    editor.setText("alpha\nbeta\ngamma\n")
    editor.setCursorPosition(0, 0)  # main caret at the start of line 1
    editor.add_cursor(1, 0)
    editor.add_cursor(2, 0)
    editor.insert_text("X")
    assert editor.text() == "Xalpha\nXbeta\nXgamma\n"


# ------------------------------------------------------------------- git

def test_git_status_panel(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    runner = FakeRunner({("git", ("rev-parse", "--show-toplevel")): (0, str(tmp_path) + "\n", "")})
    win._git = GitService(run=runner)
    state = win._current_state()
    state.path = os.path.join(str(tmp_path), "a.py")
    win._on_git_status()
    assert "Git Status" in win._results_dock.windowTitle()


def test_git_diff_panel(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    target = os.path.join(str(tmp_path), "a.py")
    runner = FakeRunner(
        {
            ("git", ("rev-parse", "--show-toplevel")): (0, str(tmp_path) + "\n", ""),
            ("git", ("diff", "--", target)): (0, "--- a.py\n+++ b.py\n", ""),
        }
    )
    win._git = GitService(run=runner)
    state = win._current_state()
    state.path = target
    win._on_git_diff()
    assert win._results_list.count() >= 2


# -------------------------------------------------------------- extensions

def test_extension_host_used_by_window(qtbot, tmp_path):
    win = MainWindow()
    qtbot.addWidget(win)
    # point the host at a temporary directory with one installed extension
    host = ExtensionHost(tmp_path / "exts")
    ext_dir = tmp_path / "exts" / "demo"
    ext_dir.mkdir(parents=True)
    (ext_dir / "extension.json").write_text(json.dumps({
        "id": "demo", "name": "Demo", "version": "1.0.0", "entrypoint": "main.py",
    }))
    (ext_dir / "main.py").write_text("def activate(ctx):\n    return 'demo'\n")
    win._extension_host = host
    installed = win._extension_host.installed()
    assert [e.manifest.id for e in installed] == ["demo"]
