"""Unit tests for token highlighting (offscreen Qt, M3)."""
from __future__ import annotations

from npp.ui.editor import Editor
from npp.ui.tokenhighlights import (
    TokenHighlightStore,
    _offset_to_line_col,
    apply_highlights,
    random_highlight_color,
    token_at_cursor,
)


def test_random_highlight_color_in_range() -> None:
    for _ in range(20):
        color = random_highlight_color()
        assert 0 <= color <= 0xFFFFFF


def test_store_add_remove_recolor_clear() -> None:
    store = TokenHighlightStore()
    first = store.add("alpha")
    second = store.add("beta", 0xFF0000)
    assert [r.rule_id for r in store.rules()] == [first, second]
    assert store.rules()[1].color == 0xFF0000
    store.set_color(second, 0x00FF00)
    assert store.rules()[1].color == 0x00FF00
    store.remove(first)
    assert [r.rule_id for r in store.rules()] == [second]
    store.clear()
    assert store.rules() == []


def test_offset_to_line_col() -> None:
    assert _offset_to_line_col("a\nbc\ndef", 0) == (0, 0)
    assert _offset_to_line_col("a\nbc\ndef", 3) == (1, 1)
    assert _offset_to_line_col("a\nbc\ndef", 8) == (2, 3)


def test_apply_highlights_sets_draw_under(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("cat scatter cat dog cat")
    store = TokenHighlightStore()
    store.add("cat")
    apply_highlights(editor, store)
    assert editor.indicatorDrawUnder(1) is True


def test_apply_highlights_empty_store_is_a_noop(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("some text\nmore text")
    apply_highlights(editor, TokenHighlightStore())


def test_token_at_cursor_returns_word(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("def hello_world():\n    pass\n")
    editor.setCursorPosition(0, 6)
    assert token_at_cursor(editor) == "hello_world"


def test_token_at_cursor_prefers_selection(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("some words here")
    editor.setCursorPosition(0, 5)
    editor.setSelection(0, 5, 0, 5 + len("words"))
    assert token_at_cursor(editor) == "words"


def test_token_at_cursor_empty_at_line_end(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("word")
    editor.setCursorPosition(0, 4)
    assert token_at_cursor(editor) == ""


# ---------------------------------------------------------------------------
# T2: per-token colour set / update / clear
# ---------------------------------------------------------------------------

def test_store_set_or_update_creates_then_recolours() -> None:
    store = TokenHighlightStore()
    rule_id, created = store.set_or_update("alpha", 0xFF0000)
    assert created is True
    assert store.find("alpha").color == 0xFF0000
    rule_id2, created2 = store.set_or_update("alpha", 0x00FF00)
    assert created2 is False
    assert rule_id2 == rule_id
    assert store.find("alpha").color == 0x00FF00


def test_store_recolor_and_remove_token() -> None:
    store = TokenHighlightStore()
    store.add("alpha", 0xFF0000)
    assert store.recolor("alpha", 0x00FF00) is True
    assert store.find("alpha").color == 0x00FF00
    assert store.recolor("missing", 0x00FF00) is False
    assert store.remove_token("alpha") is True
    assert store.find("alpha") is None
    assert store.remove_token("alpha") is False


def test_store_find_tokens_has() -> None:
    store = TokenHighlightStore()
    store.add("alpha")
    store.add("beta")
    assert store.has("alpha") is True
    assert store.has("gamma") is False
    assert store.tokens() == ["alpha", "beta"]
    assert store.find("alpha").token == "alpha"


def test_apply_highlights_returns_painted_count(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("cat scatter cat dog cat")
    store = TokenHighlightStore()
    store.add("cat")
    painted = apply_highlights(editor, store)
    assert painted == 3  # three whole-word "cat" occurrences

