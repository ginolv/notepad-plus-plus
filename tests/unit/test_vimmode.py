"""Unit tests for T17: Vim mode core state machine.

The engine is pure (no Qt); these tests feed key sequences into
:func:`handle_key` and assert on the resulting edits / caret / mode.
"""
from __future__ import annotations

from npp.core.vimmode import (
    VimEdit,
    VimMode,
    VimState,
    find_char_backward,
    find_char_forward,
    find_next_search,
    handle_key,
    line_col,
    line_end,
    line_end_exclusive,
    line_start,
    motion_target,
    next_word_end,
    next_word_start,
    offset_for_line,
    parse_ex,
    prev_word_start,
    text_object_range,
    _line_span,
)

TEXT = "hello world\nfoo bar baz\n"


# --------------------------------------------------------------- word helpers
def test_next_word_start() -> None:
    assert next_word_start(TEXT, 0) == 6          # 'world'
    assert next_word_start(TEXT, 6) == 12         # 'foo'
    assert next_word_start(TEXT, 0, big=True) == 6
    assert next_word_start(TEXT, 16) == 20        # 'baz'


def test_prev_word_start() -> None:
    assert prev_word_start(TEXT, 6) == 0
    assert prev_word_start(TEXT, 12) == 6
    assert prev_word_start(TEXT, 20) == 16


def test_next_word_end() -> None:
    assert next_word_end(TEXT, 0) == 4            # 'hello' last char
    assert next_word_end(TEXT, 6) == 10           # 'world' last char


# --------------------------------------------------------------- line helpers
def test_line_helpers() -> None:
    assert line_start(TEXT, 12) == 12
    assert line_start(TEXT, 0) == 0
    assert line_start(TEXT, 6) == 0
    assert line_end(TEXT, 0) == 10                # 'world' last char
    assert line_end_exclusive(TEXT, 0) == 11      # the '\n'
    assert line_col(TEXT, 12) == (1, 0)
    assert line_col(TEXT, 16) == (1, 4)
    assert offset_for_line(TEXT, 1) == 12
    assert offset_for_line(TEXT, 2) == 24         # one past the final '\n'
    # _line_span: never returns an end offset past the buffer end.
    assert _line_span(TEXT, 0, 1) == (0, 12)
    assert _line_span(TEXT, 0, 99) == (0, 24)
    assert _line_span("abc\ndef", 4, 1) == (4, 7)   # last line, no newline
    assert _line_span("abc\ndef", 4, 5) == (4, 7)


# --------------------------------------------------------------- motion targets
def test_basic_motions() -> None:
    assert motion_target(TEXT, 0, "l") == 1
    assert motion_target(TEXT, 3, "h") == 2
    assert motion_target(TEXT, 0, "w") == 6
    assert motion_target(TEXT, 0, "W") == 6
    assert motion_target(TEXT, 6, "b") == 0
    assert motion_target(TEXT, 6, "B") == 0
    assert motion_target(TEXT, 0, "e") == 4
    assert motion_target(TEXT, 0, "E") == 4
    assert motion_target(TEXT, 12, "j") == 24      # last line, same col 0
    assert motion_target(TEXT, 24, "k") == 12
    assert motion_target(TEXT, 10, "0") == 0
    assert motion_target(TEXT, 10, "^") == 0
    assert motion_target(TEXT, 0, "$") == 11
    assert motion_target(TEXT, 22, "gg") == 0
    assert motion_target(TEXT, 0, "G") == 23


def test_count_motions() -> None:
    assert motion_target(TEXT, 0, "w", 2) == 12
    assert motion_target(TEXT, 0, "w", 3) == 16
    assert motion_target(TEXT, 0, "h", 3) == 0     # clamped at 0
    assert motion_target(TEXT, 12, "j", 2) == 24   # clamped at last line


# --------------------------------------------------------------- text objects
def test_text_objects() -> None:
    assert text_object_range('a "hi" b', 4, 'i"') == (3, 5)
    assert text_object_range('a "hi" b', 4, 'a"') == (2, 6)
    assert text_object_range("(x)", 2, "i(") == (1, 2)
    assert text_object_range("(x)", 2, "a(") == (0, 3)
    assert text_object_range("foo bar", 2, "iw") == (0, 3)
    assert text_object_range("foo bar", 2, "aw") == (0, 4)
    assert text_object_range("a 'hi' b", 4, "i'") == (3, 5)
    assert text_object_range("a 'hi' b", 4, "a'") == (2, 6)


def test_text_object_unbalanced_returns_none() -> None:
    assert text_object_range('"unclosed', 3, 'i"') is None
    assert text_object_range("no pair here", 5, "i(") is None


# --------------------------------------------------------------- character find
def test_find_char() -> None:
    assert find_char_forward("aXbXc", 0, "X") == 1
    assert find_char_forward("aXbXc", 1, "X") == 3
    assert find_char_forward("abc", 0, "Z") == -1
    assert find_char_backward("aXbXc", 5, "X") == 3
    assert find_char_backward("aXbXc", 1, "X") == -1


def test_search_forward_and_wrap() -> None:
    assert find_next_search("xx foo yy foo", 0, "foo", True) == 3
    assert find_next_search("xx foo yy foo", 3, "foo", True) == 10
    # wraps to the first match when nothing after the caret.
    assert find_next_search("xx foo yy foo", 11, "foo", True) == 3
    assert find_next_search("xx foo yy foo", 11, "foo", False) == 10
    assert find_next_search("no match", 0, "zzz", True) == -1


# --------------------------------------------------------------- operators
def test_dw_deletes_word_and_trailing_space() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "d")
    r = handle_key(st, TEXT, 0, "w")
    assert r.edits == [VimEdit(0, 6, "")]
    assert r.new_pos == 0
    assert r.register == "hello "
    assert r.mode == VimMode.NORMAL


def test_de_deletes_word_only() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "d")
    r = handle_key(st, TEXT, 0, "e")
    assert r.edits == [VimEdit(0, 5, "")]
    assert r.register == "hello"


def test_dd_deletes_line() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "d")
    r = handle_key(st, TEXT, 0, "d")
    assert r.edits == [VimEdit(0, 12, "")]   # "hello world\n"
    assert r.register == "hello world\n"
    assert r.register_linewise is True


def test_dd_on_last_line_stays_in_bounds() -> None:
    # Regression: on the final line (no trailing newline) the old engine
    # produced end == len(text) + 1, which crashed Scintilla on apply.
    st = VimState()
    r = handle_key(st, "abc\ndef", 4, "d")
    r = handle_key(st, "abc\ndef", 4, "d")
    assert r.edits == [VimEdit(4, 7, "")]
    assert r.register == "def"
    assert r.register_linewise is False  # no trailing newline -> charwise


def test_3dd_deletes_three_lines() -> None:
    text = "l1\nl2\nl3\nl4\n"
    st = VimState()
    handle_key(st, text, 3, "3")
    handle_key(st, text, 3, "d")
    r = handle_key(st, text, 3, "d")
    assert r.edits == [VimEdit(3, 12, "")]   # "l2\nl3\nl4\n"
    assert r.register == "l2\nl3\nl4\n"
    assert r.register_linewise is True


def test_9yy_yanks_nine_lines_from_current_line() -> None:
    # Regression: the count was ignored, so 9yy behaved like yy.
    text = "l1\nl2\nl3\nl4\n"
    st = VimState()
    handle_key(st, text, 3, "9")
    handle_key(st, text, 3, "y")
    r = handle_key(st, text, 3, "y")
    # only 3 lines exist from line 1; the span clamps at the buffer end.
    assert r.register == "l2\nl3\nl4\n"
    assert r.edits == []
    assert r.register_linewise is True


def test_yw_fills_register() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "y")
    r = handle_key(st, TEXT, 0, "w")
    assert r.register == "hello "
    assert r.changed is False
    assert r.edits == []


def test_ciw_enters_insert() -> None:
    st = VimState()
    handle_key(st, "foo bar", 1, "c")
    handle_key(st, "foo bar", 1, "i")
    r = handle_key(st, "foo bar", 1, "w")
    assert r.edits == [VimEdit(0, 3, "")]
    assert r.mode == VimMode.INSERT


def test_di_quotes() -> None:
    st = VimState()
    handle_key(st, 'print("hi")', 8, "d")
    handle_key(st, 'print("hi")', 8, "i")
    r = handle_key(st, 'print("hi")', 8, '"')
    assert r.edits == [VimEdit(7, 9, "")]
    assert r.register == "hi"


def test_x_and_X() -> None:
    st = VimState()
    r = handle_key(st, "abc", 0, "x")
    assert r.edits == [VimEdit(0, 1, "")]
    st = VimState()
    r = handle_key(st, "abc", 2, "X")
    assert r.edits == [VimEdit(1, 2, "")]


def test_D_deletes_to_eol() -> None:
    st = VimState()
    r = handle_key(st, "abc\ndef", 1, "D")
    assert r.edits == [VimEdit(1, 3, "")]
    assert r.register == "bc"


# --------------------------------------------------------------- insert entry
def test_insert_entry_keys() -> None:
    st = VimState()
    r = handle_key(st, "ab", 0, "i")
    assert r.mode == VimMode.INSERT and r.new_pos == 0
    st = VimState()
    r = handle_key(st, "ab", 0, "a")
    assert r.mode == VimMode.INSERT and r.new_pos == 1
    st = VimState()
    r = handle_key(st, "ab", 0, "A")
    assert r.mode == VimMode.INSERT and r.new_pos == 2
    st = VimState()
    r = handle_key(st, "ab", 0, "I")
    assert r.mode == VimMode.INSERT and r.new_pos == 0
    st = VimState()
    r = handle_key(st, "ab", 0, "o")
    assert r.edits == [VimEdit(2, 2, "\n")] and r.mode == VimMode.INSERT
    st = VimState()
    r = handle_key(st, "ab", 0, "O")
    assert r.edits == [VimEdit(0, 0, "\n")] and r.mode == VimMode.INSERT


def test_insert_typing_and_esc() -> None:
    st = VimState()
    r = handle_key(st, "", 0, "i")
    assert r.mode == VimMode.INSERT
    r = handle_key(st, "x", 1, "y")
    assert r.edits == [VimEdit(1, 1, "y")] and r.new_pos == 2
    r = handle_key(st, "xy", 2, "\x1b")
    assert r.mode == VimMode.NORMAL


def test_insert_backspace() -> None:
    st = VimState()
    handle_key(st, "ab", 0, "i")                 # enter INSERT
    r = handle_key(st, "ab", 2, "\x08")
    assert r.edits == [VimEdit(1, 2, "")] and r.new_pos == 1


# --------------------------------------------------------------- replace / paste
def test_r_replaces_char() -> None:
    st = VimState()
    handle_key(st, "abc", 0, "r")
    r = handle_key(st, "abc", 0, "X")
    assert r.edits == [VimEdit(0, 1, "X")]


def test_paste() -> None:
    st = VimState()
    st.register = "hi"
    r = handle_key(st, "ab", 0, "p")
    assert r.edits == [VimEdit(1, 1, "hi")] and r.new_pos == 3
    st = VimState()
    st.register = "hi"
    r = handle_key(st, "ab", 0, "P")
    assert r.edits == [VimEdit(0, 0, "hi")] and r.new_pos == 2


def test_paste_linewise_below_and_above() -> None:
    # Regression: p used to insert at the caret; linewise registers must
    # open a line below (p) / above (P) instead.
    st = VimState()
    st.register = "new\n"
    st.register_linewise = True
    r = handle_key(st, "l1\nl2\n", 2, "p")     # caret on line 0
    assert r.edits == [VimEdit(3, 3, "new\n")]
    assert r.new_pos == 3
    st = VimState()
    st.register = "new\n"
    st.register_linewise = True
    r = handle_key(st, "l1\nl2\n", 2, "P")
    assert r.edits == [VimEdit(0, 0, "new\n")]
    assert r.new_pos == 0


def test_yy_then_p_pastes_line_below() -> None:
    text = "one\ntwo\n"
    st = VimState()
    handle_key(st, text, 1, "y")
    handle_key(st, text, 1, "y")     # yy -> register "one\n" linewise
    assert st.register == "one\n" and st.register_linewise is True
    r = handle_key(st, text, 1, "p")
    assert r.edits == [VimEdit(4, 4, "one\n")]
    assert r.new_pos == 4


# --------------------------------------------------------------- visual mode
def test_visual_delete() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "v")
    assert st.mode == VimMode.VISUAL and st.visual_anchor == 0
    handle_key(st, TEXT, 5, "l")
    r = handle_key(st, TEXT, 5, "d")
    assert r.edits == [VimEdit(0, 5, "")] and r.mode == VimMode.NORMAL


def test_visual_line_delete() -> None:
    st = VimState()
    handle_key(st, TEXT, 5, "V")
    assert st.mode == VimMode.VISUAL_LINE
    handle_key(st, TEXT, 12, "j")
    r = handle_key(st, TEXT, 12, "d")
    assert r.edits == [VimEdit(0, 23, "")]
    assert r.register == "hello world\nfoo bar baz"
    assert st.register_linewise is False   # no trailing newline -> charwise


def test_visual_esc_returns_normal() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "v")
    r = handle_key(st, TEXT, 0, "\x1b")
    assert r.mode == VimMode.NORMAL


# --------------------------------------------------------------- counts
def test_count_prefix_applies_to_motion() -> None:
    st = VimState()
    handle_key(st, TEXT, 0, "3")
    assert st.count == 3
    r = handle_key(st, TEXT, 0, "w")
    assert r.new_pos == 16


def test_zero_is_motion_not_count() -> None:
    st = VimState()
    r = handle_key(st, TEXT, 10, "0")
    assert r.new_pos == 0 and st.count == 0


# --------------------------------------------------------------- gg
def test_gg_via_two_g_presses() -> None:
    st = VimState()
    r = handle_key(st, TEXT, 20, "g")
    assert st.pending_g is True
    r = handle_key(st, TEXT, 20, "g")
    assert r.new_pos == 0


# --------------------------------------------------------------- search
def test_n_and_N() -> None:
    st = VimState()
    st.search = "foo"
    st.search_forward = True
    r = handle_key(st, "xx foo yy foo", 0, "n")
    assert r.new_pos == 3
    r = handle_key(st, "xx foo yy foo", 11, "N")
    assert r.new_pos == 10


# --------------------------------------------------------------- ex commands
def test_parse_ex() -> None:
    assert parse_ex(":w") == "save"
    assert parse_ex(":write") == "save"
    assert parse_ex(":q") == "quit"
    assert parse_ex(":quit") == "quit"
    assert parse_ex(":wq") == "wq"
    assert parse_ex(":x") == "wq"
    assert parse_ex(":zz") is None
    assert parse_ex("") is None


def test_ex_command_buffering_and_dispatch() -> None:
    st = VimState()
    r = handle_key(st, "abc", 0, ":")
    assert st.pending_ex is True and r.action == "ex"
    for k in ("w", "q"):
        handle_key(st, "abc", 0, k)
    assert st.ex_buffer == "wq"
    r = handle_key(st, "abc", 0, "\r")
    assert r.action == "wq"
    assert st.pending_ex is False


def test_ex_unknown_command_message() -> None:
    st = VimState()
    handle_key(st, "abc", 0, ":")
    handle_key(st, "abc", 0, "z")
    handle_key(st, "abc", 0, "z")
    r = handle_key(st, "abc", 0, "\r")
    assert r.action is None
    assert r.message == "E: Unknown command"


def test_ex_esc_cancels() -> None:
    st = VimState()
    handle_key(st, "abc", 0, ":")
    handle_key(st, "abc", 0, "w")
    r = handle_key(st, "abc", 0, "\x1b")
    assert r.action is None
    assert st.pending_ex is False


# --------------------------------------------------------------- join lines
def test_J_joins_two_lines() -> None:
    st = VimState()
    r = handle_key(st, "hello\nworld\n", 2, "J")
    assert r.edits == [VimEdit(0, 12, "hello world\n")]
    assert r.new_pos == 5           # caret on the inserted space
    assert r.changed is True
    assert r.mode == VimMode.NORMAL


def test_J_strips_next_line_indent_and_keeps_trailing_space() -> None:
    st = VimState()
    r = handle_key(st, "  hello \n    world\n", 3, "J")
    assert r.edits == [VimEdit(0, 19, "  hello world\n")]


def test_3J_joins_four_lines() -> None:
    st = VimState()
    text = "l1\nl2\nl3\nl4\nl5\n"
    handle_key(st, text, 0, "3")
    r = handle_key(st, text, 0, "J")
    assert r.edits == [VimEdit(0, 12, "l1 l2 l3 l4\n")]
    assert r.new_pos == 8           # last join point


def test_gJ_joins_without_space_or_indent_strip() -> None:
    st = VimState()
    handle_key(st, "  hello\n    world\n", 3, "g")
    r = handle_key(st, "  hello\n    world\n", 3, "J")
    assert r.edits == [VimEdit(0, 18, "  hello    world\n")]
    assert r.new_pos == 7


def test_J_on_last_line_is_noop() -> None:
    st = VimState()
    r = handle_key(st, "only line", 2, "J")
    assert r.edits == []
    assert r.changed is False


def test_visual_J_joins_selection() -> None:
    st = VimState()
    text = "a\nb\nc\nd\n"
    handle_key(st, text, 0, "V")
    handle_key(st, text, 2, "j")   # select lines 0..1
    r = handle_key(st, text, 2, "J")
    assert r.edits == [VimEdit(0, 4, "a b\n")]
    assert st.mode == VimMode.NORMAL


# --------------------------------------------------- count o / O blank lines
def test_5o_opens_five_blank_lines_below() -> None:
    st = VimState()
    text = "first\nsecond\n"
    handle_key(st, text, 1, "5")
    r = handle_key(st, text, 1, "o")
    assert r.edits == [VimEdit(5, 5, "\n" * 5)]
    assert r.new_pos == 6
    assert r.mode == VimMode.INSERT
    assert st.count == 0


def test_5O_opens_five_blank_lines_above() -> None:
    st = VimState()
    text = "first\nsecond\n"
    handle_key(st, text, 7, "5")
    r = handle_key(st, text, 7, "O")
    assert r.edits == [VimEdit(6, 6, "\n" * 5)]
    assert r.new_pos == 6
    assert r.mode == VimMode.INSERT


def test_o_O_on_single_line_without_newline() -> None:
    st = VimState()
    r = handle_key(st, "ab", 0, "3")
    r = handle_key(st, "ab", 0, "o")
    assert r.edits == [VimEdit(2, 2, "\n" * 3)]
    assert r.new_pos == 3
    st = VimState()
    r = handle_key(st, "ab", 0, "2")
    r = handle_key(st, "ab", 0, "O")
    assert r.edits == [VimEdit(0, 0, "\n" * 2)]
    assert r.new_pos == 0


# --------------------------------------------------------- dot repeat (J/o/O)
def test_dot_repeats_J_at_new_caret() -> None:
    text = "a\nb\nc\nd\ne\n"
    st = VimState()
    r = handle_key(st, text, 0, "J")
    assert r.edits == [VimEdit(0, 4, "a b\n")]
    assert r.new_pos == 1
    after = "a b\nc\nd\ne\n"
    r = handle_key(st, after, 4, ".")
    assert r.edits == [VimEdit(4, 8, "c d\n")]
    assert r.new_pos == 5


def test_dot_repeats_gJ_without_space() -> None:
    st = VimState()
    text = "a\nb\nc\n"
    handle_key(st, text, 0, "g")
    r = handle_key(st, text, 0, "J")
    assert r.edits == [VimEdit(0, 4, "ab\n")]
    r = handle_key(st, "ab\nc\n", 0, ".")
    assert r.edits == [VimEdit(0, 5, "abc\n")]
    assert r.new_pos == 2


def test_dot_repeats_5o_at_new_caret() -> None:
    from npp.core.vimmode import join_line_range  # noqa: F401 (sanity import)
    text = "first\nsecond\n"
    st = VimState()
    handle_key(st, text, 1, "5")
    r = handle_key(st, text, 1, "o")
    assert r.edits == [VimEdit(5, 5, "\n" * 5)]
    assert r.mode == VimMode.INSERT
    after = "first\n\n\n\n\n\nsecond\n"
    handle_key(st, after, 6, "\x1b")
    r = handle_key(st, after, 11, ".")
    assert r.edits == [VimEdit(17, 17, "\n" * 5)]
    assert r.mode == VimMode.INSERT


def test_join_line_range_helper() -> None:
    from npp.core.vimmode import join_line_range
    assert join_line_range("a\nb\nc\n", 0, 2) == (0, 6, "a b c\n", 3)
    assert join_line_range("a\nb\nc\n", 0, 2, insert_space=False) == (0, 6, "abc\n", 2)
    assert join_line_range("only", 0, 5) == (0, 0, "", 0)


# --------------------------------------------------------------- undo / redo
def test_ctrl_r_redo_action() -> None:
    st = VimState()
    r = handle_key(st, "abc", 0, "\x12")
    assert r.action == "redo"
    assert r.edits == []
    assert r.mode == VimMode.NORMAL


# -------------------------------------------------------------- ex extensions
def test_parse_ex_undo_redo() -> None:
    assert parse_ex(":undo") == "undo"
    assert parse_ex(":u") == "undo"
    assert parse_ex(":redo") == "redo"
    assert parse_ex(":red") == "redo"


def test_eval_ex_range_delete() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    text = "l1\nl2\nl3\nl4\n"
    r = eval_ex(":2,3d", text, 0, st)
    assert r.edits == [VimEdit(3, 9, "")]
    assert r.register == "l2\nl3\n"
    assert r.register_linewise is True
    assert r.new_pos == 3


def test_eval_ex_range_join_and_bang() -> None:
    from npp.core.vimmode import eval_ex
    text = "a\nb\nc\nd\n"
    st = VimState()
    r = eval_ex(":1,3j", text, 0, st)
    assert r.edits == [VimEdit(0, 6, "a b c\n")]
    assert r.new_pos == 3
    st = VimState()
    r = eval_ex(":1,3j!", text, 0, st)
    assert r.edits == [VimEdit(0, 6, "abc\n")]
    st = VimState()
    r = eval_ex(":%j", text, 0, st)
    assert r.edits == [VimEdit(0, 8, "a b c d\n")]


def test_eval_ex_range_yank() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    r = eval_ex(":2,3y", "l1\nl2\nl3\n", 0, st)
    assert r.edits == []
    assert r.register == "l2\nl3\n"
    assert r.register_linewise is True


def test_eval_ex_substitute_global_and_replacement_refs() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    r = eval_ex(":%s/foo/qux/g", "foo bar\nfoo baz\n", 0, st)
    assert r.edits == [VimEdit(0, 16, "qux bar\nqux baz\n")]
    assert r.changed is True
    st = VimState()
    r = eval_ex(":%s/(\\w+) (\\w+)/\\2 \\1/g", "a b\nc d\n", 0, st)
    assert r.edits == [VimEdit(0, 8, "b a\nd c\n")]
    st = VimState()
    r = eval_ex(":%s/foo/[&]/g", "foo\n", 0, st)
    assert r.edits == [VimEdit(0, 4, "[foo]\n")]


def test_eval_ex_substitute_flags_and_delimiter() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    r = eval_ex(":s/a/X/", "a1 a2\nb1 b2\n", 0, st)
    assert r.edits == [VimEdit(0, 6, "X1 a2\n")]
    st = VimState()
    r = eval_ex(":%s/a/X/", "a1 a2\na1 b2\n", 0, st)
    assert r.edits == [VimEdit(0, 12, "X1 a2\nX1 b2\n")]
    st = VimState()
    r = eval_ex(":%s/HELLO/hi/gi", "hello HELLO\n", 0, st)
    assert r.edits == [VimEdit(0, 12, "hi hi\n")]
    st = VimState()
    r = eval_ex(":%s#a/b#Z#g", "a/b a/b\n", 0, st)
    assert r.edits == [VimEdit(0, 8, "Z Z\n")]


def test_eval_ex_substitute_no_match_and_dot_repeat() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    r = eval_ex(":%s/zzz/Q/g", "foo\n", 0, st)
    assert r.edits == []
    assert r.message == "E486: Pattern not found"
    r = eval_ex(":%s/foo/bar/g", "foo\n", 0, st)
    assert r.edits == [VimEdit(0, 4, "bar\n")]
    r = handle_key(st, "foo\n", 0, ".")
    assert r.edits == [VimEdit(0, 4, "bar\n")]


def test_eval_ex_move_and_copy() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    r = eval_ex(":1m2", "a\nb\nc\n", 0, st)
    assert r.edits == [VimEdit(0, 6, "b\nc\na\n")]
    st = VimState()
    r = eval_ex(":1,2t$", "a\nb\nc\n", 0, st)
    assert r.edits == [VimEdit(0, 6, "a\nb\nc\na\nb\n")]
    st = VimState()
    r = eval_ex(":2,3d", "a\nb\nc\n", 0, st)
    assert r.edits == [VimEdit(2, 6, "")]


def test_eval_ex_undo_redo_actions() -> None:
    from npp.core.vimmode import eval_ex
    st = VimState()
    assert eval_ex(":undo", "abc", 0, st).action == "undo"
    assert eval_ex(":redo", "abc", 0, st).action == "redo"
    assert eval_ex(":q", "abc", 0, st).action == "quit"
    assert eval_ex(":notacommand", "abc", 0, st).message == "E: Unknown command"


def test_ex_buffering_substitution_via_keys() -> None:
    st = VimState()
    text = "cat\ncat\n"
    for k in ":%s/cat/dog/g\r":
        r = handle_key(st, text, 0, k)
    assert r.edits == [VimEdit(0, 8, "dog\ndog\n")]
    assert st.pending_ex is False


# ------------------------------------------------------- search / motion extras
def test_find_char_with_count() -> None:
    assert find_char_forward("aXbXcXd", 0, "X", 2) == 3
    assert find_char_backward("aXbXcXd", 6, "X", 2) == 3


def test_find_next_search_backward_wraps() -> None:
    assert find_next_search("foo x foo", 3, "foo", False) == 0
    assert find_next_search("foo x foo", 0, "foo", False) == 6


def test_word_at_and_star_hash() -> None:
    from npp.core.vimmode import matching_bracket, word_at
    assert word_at("foo bar", 1) == "foo"
    assert word_at("foo bar", 3) == ""
    assert word_at("foo bar", 4) == "bar"
    assert matching_bracket("(a(b)c)", 0) == 6
    assert matching_bracket("(a(b)c)", 2) == 4
    assert matching_bracket("(a(b)c)", 3) == -1
    st = VimState()
    r = handle_key(st, "foo bar foo", 1, "*")
    assert r.new_pos == 8
    assert st.search == "foo" and st.search_forward is True
    r = handle_key(st, "foo bar foo", 8, "#")
    assert r.new_pos == 0
    assert st.search_forward is False
    st = VimState()
    r = handle_key(st, "(a(b)c)", 0, "%")
    assert r.new_pos == 6
    st = VimState()
    r = handle_key(st, "   ", 0, "*")
    assert r.message == "E348: No string under cursor"


def test_f_count_semicolon_and_comma() -> None:
    st = VimState()
    text = "aXbXcXd"
    handle_key(st, text, 0, "2")
    handle_key(st, text, 0, "f")
    r = handle_key(st, text, 0, "X")
    assert r.new_pos == 3
    r = handle_key(st, text, 3, ";")
    assert r.new_pos == 5
    r = handle_key(st, text, 5, ",")
    assert r.new_pos == 3


def test_count_G_and_gg_goto_line() -> None:
    text = "l1\nl2\nl3\nl4\n"
    st = VimState()
    handle_key(st, text, 0, "3")
    r = handle_key(st, text, 0, "G")
    assert r.new_pos == 6
    st = VimState()
    for k in "3gg":
        r = handle_key(st, text, 0, k)
    assert r.new_pos == 6
    st = VimState()
    handle_key(st, text, 6, "1")
    r = handle_key(st, text, 6, "G")
    assert r.new_pos == 0


def test_n_N_with_count_and_question_mark() -> None:
    st = VimState()
    st.search = "foo"
    st.search_forward = True
    handle_key(st, "foo x foo y foo", 0, "2")
    r = handle_key(st, "foo x foo y foo", 0, "n")
    assert r.new_pos == 12
    st = VimState()
    r = handle_key(st, "abc", 0, "?")
    assert r.action == "search"
    assert st.pending_search is True and st.search_forward is False


def test_visual_count_motion_gg_and_o() -> None:
    text = "a\nb\nc\nd\n"
    st = VimState()
    handle_key(st, text, 0, "v")
    handle_key(st, text, 0, "2")
    r = handle_key(st, text, 0, "j")
    assert r.new_pos == 4 and r.mode == VimMode.VISUAL
    handle_key(st, text, 4, "g")
    r = handle_key(st, text, 4, "g")
    assert r.new_pos == 0 and r.mode == VimMode.VISUAL
    r = handle_key(st, text, 0, "o")
    assert r.new_pos == 0 and st.visual_anchor == 0
    st = VimState()
    handle_key(st, text, 0, "v")
    r = handle_key(st, text, 2, "o")
    assert r.new_pos == 0 and st.visual_anchor == 2


# ------------------------------------------------------ all-match search spans
def test_find_all_search() -> None:
    from npp.core.vimmode import find_all_search
    assert find_all_search("foo bar foo", "foo") == [(0, 3), (8, 11)]
    assert find_all_search("aaaa", "aa") == [(0, 2), (2, 4)]
    assert find_all_search("abc", "a.b") == []      # literal, not regex
    assert find_all_search("abc", "") == []
