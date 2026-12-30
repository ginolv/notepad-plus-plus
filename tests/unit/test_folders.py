"""Unit tests for T10: open-containing-directory + configurable title bar."""
from __future__ import annotations

from npp.core.folders import (
    file_manager_command,
    open_in_file_manager,
    platform_name,
)
from npp.core.settings import (
    TITLEBAR_NAME,
    TITLEBAR_PATH,
    AppSettings,
    normalize_titlebar_mode,
)


# ---------------------------------------------------------------------------
# core: file manager command selection (pure)
# ---------------------------------------------------------------------------

def test_platform_name_is_known() -> None:
    assert platform_name() in ("linux", "windows", "macos")


def test_file_manager_command_per_platform() -> None:
    assert file_manager_command("linux", "/d") == ("xdg-open", ["/d"])
    assert file_manager_command("windows", "C:\\d") == ("explorer", ["C:\\d"])
    assert file_manager_command("macos", "/d") == ("open", ["/d"])


def test_open_in_file_manager_injects_launcher() -> None:
    called: list = []
    ok = open_in_file_manager("/tmp/x", launcher=lambda cmd, args: called.append((cmd, args)))
    assert ok is True
    assert called == [("xdg-open", ["/tmp/x"])]


def test_open_in_file_manager_empty_dir_is_false() -> None:
    assert open_in_file_manager("", launcher=lambda cmd, args: None) is False


def test_open_in_file_manager_propagates_oserror() -> None:
    def boom(cmd, args):
        raise OSError("no such handler")

    assert open_in_file_manager("/tmp/x", launcher=boom) is False


# ---------------------------------------------------------------------------
# settings: titlebar mode
# ---------------------------------------------------------------------------

def test_normalize_titlebar_mode() -> None:
    assert normalize_titlebar_mode("path") == TITLEBAR_PATH
    assert normalize_titlebar_mode("PATH") == TITLEBAR_PATH
    assert normalize_titlebar_mode("name") == TITLEBAR_NAME
    assert normalize_titlebar_mode("junk") == TITLEBAR_NAME
    assert normalize_titlebar_mode(None) == TITLEBAR_NAME


def test_settings_titlebar_defaults_and_roundtrip() -> None:
    s = AppSettings()
    assert s.titlebar_path_mode == TITLEBAR_NAME
    assert s.normalized().titlebar_path_mode == TITLEBAR_NAME
    custom = AppSettings(titlebar_path_mode=TITLEBAR_PATH)
    assert custom.normalized().titlebar_path_mode == TITLEBAR_PATH
    back = AppSettings.from_dict(custom.to_dict())
    assert back.titlebar_path_mode == TITLEBAR_PATH
    # an invalid persisted value collapses to the default.
    assert AppSettings.from_dict({"titlebar_path_mode": "bogus"}).titlebar_path_mode == TITLEBAR_NAME


# ---------------------------------------------------------------------------
# preferences dialog: titlebar combo
# ---------------------------------------------------------------------------

def test_preferences_titlebar_combo(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings(titlebar_path_mode=TITLEBAR_PATH))
    qtbot.addWidget(dlg)
    assert dlg.titlebar_combo.currentData() == TITLEBAR_PATH
    dlg.titlebar_combo.setCurrentIndex(dlg.titlebar_combo.findData(TITLEBAR_NAME))
    assert dlg.result_settings().titlebar_path_mode == TITLEBAR_NAME


# ---------------------------------------------------------------------------
# main window: title bar rendering + open containing directory
# ---------------------------------------------------------------------------

def test_title_uses_name_mode(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.path = "/tmp/sample.py"
    win._settings.titlebar_path_mode = TITLEBAR_NAME
    win._update_title()
    assert win.windowTitle() == "sample.py - Notepad++"


def test_title_uses_path_mode(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.path = "/tmp/sample.py"
    win._settings.titlebar_path_mode = TITLEBAR_PATH
    win._update_title()
    assert win.windowTitle() == "/tmp/sample.py - Notepad++"


def test_title_unsaved_tab_shows_name_only(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()  # no path
    win._settings.titlebar_path_mode = TITLEBAR_PATH
    win._update_title()
    assert win.windowTitle() == "new 1 - Notepad++"


def test_title_includes_dirty_marker(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.path = "/tmp/sample.py"
    state.dirty = True
    win._settings.titlebar_path_mode = TITLEBAR_NAME
    win._update_title()
    assert win.windowTitle() == "sample.py* - Notepad++"


def test_open_containing_directory_with_file(qtbot, monkeypatch) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.path = "/tmp/sub/dir/sample.py"
    called: list = []
    import npp.ui.main_window as mw

    monkeypatch.setattr(mw, "open_in_file_manager", lambda directory: (called.append(directory), True)[1])
    seen: list = []
    win._statusbar_message = seen.append  # type: ignore[method-assign]
    win._on_open_containing_directory()
    assert called == ["/tmp/sub/dir"]
    assert "Opened folder" in seen[0]


def test_open_containing_directory_unsaved(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()  # no path
    seen: list = []
    win._statusbar_message = seen.append  # type: ignore[method-assign]
    win._on_open_containing_directory()
    assert "unsaved" in seen[0]
