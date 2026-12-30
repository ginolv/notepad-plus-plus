"""Tests for P0-9 encoding conversion menu (checklist E1-E8)."""
from __future__ import annotations

import codecs

from npp.core.encoding import ENCODING_CHOICES, TextEncoding, encoding_bom, encoding_label
from npp.ui.main_window import MainWindow


def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def test_convert_encoding_sets_state(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("hello")
    win._on_convert_encoding(TextEncoding.UTF8)                 # E1
    assert state.encoding == TextEncoding.UTF8
    assert state.bom == b""
    win._on_convert_encoding(TextEncoding.UTF8_BOM)             # E2
    assert state.bom == codecs.BOM_UTF8
    win._on_convert_encoding(TextEncoding.UTF16_LE)             # E3
    assert state.bom == codecs.BOM_UTF16_LE
    win._on_convert_encoding(TextEncoding.UTF16_BE)             # E4
    assert state.bom == codecs.BOM_UTF16_BE
    win._on_convert_encoding(TextEncoding.LOCAL_8BIT)           # E5
    assert state.bom == b""


def test_encoding_bom_helper() -> None:
    assert encoding_bom(TextEncoding.UTF8) == b""
    assert encoding_bom(TextEncoding.UTF8_BOM) == codecs.BOM_UTF8
    assert encoding_bom(TextEncoding.UTF16_LE) == codecs.BOM_UTF16_LE
    assert encoding_bom(TextEncoding.UTF16_BE) == codecs.BOM_UTF16_BE
    assert encoding_bom(TextEncoding.LOCAL_8BIT) == b""


def _format_menu(win):
    for act in win.menuBar().actions():
        if act.text().replace("&", "") == "Format":
            return act.menu()
    raise AssertionError("Format menu not found")


def _all_texts(menu) -> list[str]:
    out: list[str] = []
    for act in menu.actions():
        if act.menu() is not None:
            out.extend(_all_texts(act.menu()))
        else:
            out.append(act.text().replace("&", ""))
    return out


def _submenu(menu, name):
    for act in menu.actions():
        if act.menu() is not None and act.text().replace("&", "") == name:
            return act.menu()
    raise AssertionError(f"submenu {name} not found")


def test_encoding_menu_items(qtbot) -> None:
    win = _win(qtbot)
    # KB261227 phase 2: Format also holds Line Endings ("Convert to LF"...),
    # so count conversions strictly inside the Encoding submenu.
    texts = _all_texts(_submenu(_format_menu(win), "Encoding"))  # E6
    conversion = [t for t in texts if t.startswith("Convert to ")]
    assert len(conversion) == len(ENCODING_CHOICES) == 5
    for _enc, label in ENCODING_CHOICES:
        assert f"Convert to {label}" in texts


def test_convert_then_save_writes_new_encoding(qtbot, tmp_path) -> None:
    win = _win(qtbot)
    state = win._current_state()
    path = tmp_path / "out.txt"
    state.path = str(path)
    state.editor.setText("héllo")
    state.encoding = TextEncoding.UTF8_BOM
    state.bom = encoding_bom(TextEncoding.UTF8_BOM)
    assert win._write_state(state) is True                      # E7
    assert path.read_bytes().startswith(codecs.BOM_UTF8)
    assert path.read_text(encoding="utf-8-sig") == "héllo"

    state.editor.setText("hello")
    win._on_convert_encoding(TextEncoding.UTF16_LE)
    assert win._write_state(state) is True
    raw = path.read_bytes()
    assert raw.startswith(codecs.BOM_UTF16_LE)
    assert raw[2:].decode("utf-16-le") == "hello"


def test_status_label_updates_on_convert(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("x")
    win._on_convert_encoding(TextEncoding.UTF8_BOM)             # E8
    assert win._status_labels["encoding"].text() == encoding_label(TextEncoding.UTF8_BOM)
    win._on_convert_encoding(TextEncoding.UTF16_BE)
    assert win._status_labels["encoding"].text() == encoding_label(TextEncoding.UTF16_BE)
