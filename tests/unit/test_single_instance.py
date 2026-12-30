"""Open-With single / multiple instance support (P1-5).

* The pure policy module normalises the mode, derives a per-user socket name
  and encodes/decodes the wire payload.
* A :class:`SingleInstanceServer` receives paths forwarded by a sibling
  process; an empty hand-off just raises the window.
* ``_route_open_with`` decides, based on the persisted mode, whether to
  forward-and-exit (single), become the primary (single), or do nothing at all
  (multiple instances).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from npp.app import _route_open_with
from npp.core.single_instance import (
    OPEN_WITH_MULTI,
    OPEN_WITH_SINGLE,
    decode_paths,
    encode_paths,
    normalize_open_with_mode,
    open_with_mode_label,
    socket_name,
)
from npp.platform import create_services
from npp.ui.main_window import MainWindow
from npp.ui.single_instance import SingleInstanceServer, send_paths_to_existing


def _unique_name() -> str:
    import uuid

    return f"npp-test-{uuid.uuid4().hex[:12]}"


def _open_names(win: MainWindow) -> set[str]:
    return {Path(s.path).name for s in win._states if s.path}


def _write_settings(mode: str) -> None:
    cfg = Path(os.environ["NPP_CONFIG_DIR"]) / "notepad-plus-plus"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "editor-settings.json").write_text(
        json.dumps({"open_with_mode": mode}), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# pure policy module
# ---------------------------------------------------------------------------


def test_normalize_open_with_mode() -> None:
    assert normalize_open_with_mode(OPEN_WITH_SINGLE) == OPEN_WITH_SINGLE
    assert normalize_open_with_mode("SINGLE") == OPEN_WITH_SINGLE
    assert normalize_open_with_mode("  Multi  ") == OPEN_WITH_MULTI
    # anything unknown collapses to the safe default.
    assert normalize_open_with_mode("clustered") == OPEN_WITH_SINGLE
    assert normalize_open_with_mode(None) == OPEN_WITH_SINGLE
    assert normalize_open_with_mode(3) == OPEN_WITH_SINGLE


def test_open_with_mode_label() -> None:
    assert open_with_mode_label(OPEN_WITH_SINGLE) == "Single instance"
    assert open_with_mode_label(OPEN_WITH_MULTI) == "Multiple instances"
    assert open_with_mode_label("junk") == "Single instance"


def test_socket_name_per_user_and_sanitised() -> None:
    a = socket_name("app", user="gino")
    b = socket_name("app", user="gino")
    assert a == b == "app-gino"
    # characters unsafe in a file name / pipe name are replaced with '_'.
    assert socket_name("app", user="john doe") == "app-john_doe"
    # two different users never share a socket.
    assert socket_name("app", user="alice") != socket_name("app", user="bob")


def test_wire_codec_roundtrip() -> None:
    paths = ["/tmp/a.txt", "/tmp/b.txt", "/home/me/c.py"]
    assert decode_paths(encode_paths(paths)) == paths


def test_wire_codec_drops_empty_entries() -> None:
    payload = encode_paths(["/a.txt", "", "   ", "/b.txt"])
    assert decode_paths(payload) == ["/a.txt", "/b.txt"]
    assert decode_paths(b"") == []


# ---------------------------------------------------------------------------
# Qt IPC (server <-> client)
# ---------------------------------------------------------------------------


def test_send_paths_no_server_returns_false(qtbot) -> None:
    # No one is listening under this name -> the caller becomes the primary.
    assert send_paths_to_existing(_unique_name(), ["/tmp/x.txt"]) is False


def test_server_client_roundtrip(qtbot) -> None:
    name = _unique_name()
    server = SingleInstanceServer(name)
    assert server.is_active()
    received: list[list[str]] = []
    server.files_received.connect(received.append)
    try:
        assert send_paths_to_existing(name, ["/tmp/a.txt", "/tmp/b.txt"]) is True
        qtbot.waitUntil(lambda: bool(received), timeout=2000)
        assert received == [["/tmp/a.txt", "/tmp/b.txt"]]
    finally:
        server.close()


def test_empty_send_focuses_window(qtbot) -> None:
    name = _unique_name()
    server = SingleInstanceServer(name)
    received: list[list[str]] = []
    server.files_received.connect(received.append)
    try:
        assert send_paths_to_existing(name, []) is True
        qtbot.waitUntil(lambda: bool(received), timeout=2000)
        # an empty hand-off still notifies the primary (just raise the window).
        assert received == [[]]
    finally:
        server.close()


def test_second_sender_forwards_to_first(qtbot) -> None:
    name = _unique_name()
    server = SingleInstanceServer(name)
    received: list[list[str]] = []
    server.files_received.connect(received.append)
    try:
        assert send_paths_to_existing(name, ["/tmp/one.txt"]) is True
        assert send_paths_to_existing(name, ["/tmp/two.txt"]) is True
        qtbot.waitUntil(lambda: len(received) >= 2, timeout=2000)
        assert received[0] == ["/tmp/one.txt"]
        assert received[1] == ["/tmp/two.txt"]
    finally:
        server.close()


# ---------------------------------------------------------------------------
# launch-time routing
# ---------------------------------------------------------------------------


def test_route_multi_instance_no_server(qtbot) -> None:
    _write_settings(OPEN_WITH_MULTI)
    services = create_services("notepad-plus-plus")
    code, server = _route_open_with(["/tmp/x.txt"], services, name=_unique_name())
    assert code is None and server is None


def test_route_single_becomes_primary(qtbot) -> None:
    _write_settings(OPEN_WITH_SINGLE)
    services = create_services("notepad-plus-plus")
    name = _unique_name()
    code, server = _route_open_with([], services, name=name)
    try:
        assert code is None
        assert server is not None and server.is_active()
    finally:
        if server is not None:
            server.close()


def test_route_single_forwards_to_existing(qtbot) -> None:
    _write_settings(OPEN_WITH_SINGLE)
    services = create_services("notepad-plus-plus")
    name = _unique_name()
    primary = SingleInstanceServer(name)
    try:
        code, server = _route_open_with(["/tmp/x.txt"], services, name=name)
        assert code == 0 and server is None
    finally:
        primary.close()


# ---------------------------------------------------------------------------
# preferences UI roundtrip
# ---------------------------------------------------------------------------


def test_preferences_open_with_roundtrip(qtbot) -> None:
    from npp.core.settings import AppSettings
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    # default is single instance.
    assert dlg.openwith_combo.currentData() == OPEN_WITH_SINGLE
    dlg.openwith_combo.setCurrentIndex(dlg.openwith_combo.findData(OPEN_WITH_MULTI))
    result = dlg.result_settings()
    assert result.open_with_mode == OPEN_WITH_MULTI


# ---------------------------------------------------------------------------
# window integration
# ---------------------------------------------------------------------------


def test_attach_single_instance_receives_files(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    name = _unique_name()
    server = SingleInstanceServer(name)
    win.attach_single_instance(server)
    try:
        a = tmp_path / "si.txt"
        a.write_text("x\n", encoding="utf-8")
        assert send_paths_to_existing(name, [str(a)]) is True
        qtbot.waitUntil(lambda: "si.txt" in _open_names(win), timeout=2000)
    finally:
        server.close()


def test_attach_none_is_noop(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    # None must be a safe no-op (multiple-instance mode).
    win.attach_single_instance(None)


def test_external_files_open_in_window(qtbot, tmp_path) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    a = tmp_path / "ext_a.txt"
    b = tmp_path / "ext_b.txt"
    a.write_text("a\n", encoding="utf-8")
    b.write_text("b\n", encoding="utf-8")
    win._on_external_files([str(a), str(b)])
    assert _open_names(win) >= {"ext_a.txt", "ext_b.txt"}


def test_external_files_empty_only_focuses(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    before = win._tabs.count()
    win._on_external_files([])
    assert win._tabs.count() == before
