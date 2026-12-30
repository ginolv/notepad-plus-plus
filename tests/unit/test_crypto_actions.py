"""UI-path tests for the crypto Tools actions (KB261227 phase 2/3).

Drives ``_on_tool_aes_encrypt`` / ``_on_tool_xor_cipher`` / ``_on_tool_rot13``
on a real MainWindow with the passphrase dialog mocked.  Guards against the
``QInputDialog.EchoMode`` binding crash (the enum lives on ``QLineEdit`` in
PyQt6, not on ``QInputDialog``) and locks in selection round-trips.
"""
from __future__ import annotations

from unittest.mock import patch

from PyQt6.QtWidgets import QMessageBox, QInputDialog

from npp.ui.main_window import MainWindow


def _sel(state, n: int) -> None:
    state.editor.setSelection(0, 0, 0, n)


def test_aes_encrypt_selection_produces_salted_payload(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("target text")
    _sel(state, 11)
    with patch.object(QInputDialog, "getText", return_value=("p@ss123", True)):
        win._on_tool_aes_encrypt()
    assert state.editor.text().startswith("Salted__")
    assert state.dirty is True


def test_aes_decrypt_roundtrip(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("target text")
    _sel(state, 11)
    with patch.object(QInputDialog, "getText", return_value=("p@ss123", True)):
        win._on_tool_aes_encrypt()
    enc = state.editor.text()
    state.editor.selectAll()
    with patch.object(QInputDialog, "getText", return_value=("p@ss123", True)):
        win._on_tool_aes_decrypt()
    assert state.editor.text() == "target text"
    assert enc != "target text"


def test_aes_wrong_passphrase_does_not_crash(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("abc")
    _sel(state, 3)
    with patch.object(QInputDialog, "getText", return_value=("right", True)):
        win._on_tool_aes_encrypt()
    enc = state.editor.text()
    state.editor.selectAll()
    with (
        patch.object(QInputDialog, "getText", return_value=("wrong", True)),
        patch.object(QMessageBox, "warning", return_value=None),
    ):
        win._on_tool_aes_decrypt()   # must not raise
    assert isinstance(state.editor.text(), str)


def test_xor_cipher_selection_roundtrip(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("hello xor")
    _sel(state, 9)
    with patch.object(QInputDialog, "getText", return_value=("kw", True)):
        win._on_tool_xor_cipher()
    mid = state.editor.text()
    assert mid != "hello xor"
    state.editor.selectAll()
    with patch.object(QInputDialog, "getText", return_value=("kw", True)):
        win._on_tool_xor_cipher()
    assert state.editor.text() == "hello xor"


def test_cancelled_dialog_leaves_text_untouched(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("keep me")
    _sel(state, 7)
    with patch.object(QInputDialog, "getText", return_value=("", False)):
        win._on_tool_aes_encrypt()
    assert state.editor.text() == "keep me"


def test_rot13_applies_without_dialog(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("keep me")
    _sel(state, 7)
    win._on_tool_rot13()
    assert state.editor.text() == "xrrc zr"


def test_hex_encode_selection(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("hi")
    _sel(state, 2)
    win._on_tool_hex_encode()
    assert state.editor.text() == "6869"
