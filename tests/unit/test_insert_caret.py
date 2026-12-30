"""Caret placement after programmatic insertion (user report: 插入文本后
光标应自动移动到插入文本之后).

``SCI_INSERTTEXT`` leaves the caret untouched, so Edit-menu insertions
(date/time, random id) used to leave the caret *before* the new text.
"""
from __future__ import annotations

from npp.ui.editor import Editor


def test_insert_moves_caret_after_text() -> None:
    ed = Editor()
    ed.setText("hello world")
    ed.setCursorPosition(0, 5)
    ed.insert_text("XX")
    assert ed.text() == "helloXX world"
    assert ed.cursor_offset() == 7          # right after "XX"


def test_insert_at_eol_moves_caret_to_eol() -> None:
    ed = Editor()
    ed.setText("abc\n")
    ed.setCursorPosition(0, 3)
    ed.insert_text("-end")
    assert ed.text() == "abc-end\n"
    assert ed.cursor_offset() == 7


def test_insert_multibyte_caret_lands_on_char_boundary() -> None:
    ed = Editor()
    ed.setText("第一行")
    ed.setCursorPosition(0, 1)
    ed.insert_text("中文")
    assert ed.text() == "第中文一行"
    assert ed.cursor_offset() == 3          # char offset, not bytes


def test_selection_replace_moves_caret_after_replacement() -> None:
    ed = Editor()
    ed.setText("hello world")
    ed.setSelection(0, 0, 0, 5)
    ed.insert_text("GOOD")
    assert ed.text() == "GOOD world"
    assert ed.cursor_offset() == 4


def test_insert_undo_is_one_step() -> None:
    ed = Editor()
    ed.setText("abc")
    ed.setCursorPosition(0, 3)
    ed.insert_text("XYZ")
    ed.undo()
    assert ed.text() == "abc"
