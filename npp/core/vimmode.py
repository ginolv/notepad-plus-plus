"""Vim mode (core, platform-agnostic).

T17: a pragmatic Vim emulator over a plain text buffer + caret offset.  The
engine is *pure* -- it never touches Qt or a widget.  It turns a sequence of
key presses into a list of :class:`VimEdit` (applied by the UI inside one undo
action), a new caret offset, a mode transition, and an optional window action
(save / quit / write-quit / search prompt) the UI must dispatch.

Supported subset (mirrors the C++ fork's Vim mode):

* NORMAL motions: ``h j k l``, ``w W b B e E``, ``0 ^ $``, ``gg G``,
  ``f t F T <char>``, ``{ }`` (paragraph), counts (``3w``, ``10j``).
* Operators: ``d`` ``y`` ``c`` ``x`` ``D`` ``C``, ``dd`` ``yy`` ``cc``, and
  operator + motion / text object (``dw``, ``d$``, ``ciw``, ``di"``...).
* Text objects: ``iw aw i" a" i' a' i( a( i[ a[ i{ a{``.
* INSERT entry: ``i a A I o O`` (``[count]o`` / ``[count]O`` open ``count``
  blank lines); ``Esc`` returns to NORMAL; ``r<char>`` replace.
* Editing: ``x`` ``X`` ``D`` ``C`` ``r`` ``p`` ``P`` ``u`` ``.``, ``J`` / ``gJ``
  join lines (with count, also in VISUAL and ``:[range]j[!]``).
* Undo ``u`` / redo ``Ctrl-r``, repeat ``.``, paste ``p`` / ``P`` (register).
* Search: ``/pattern`` / ``?pattern`` (all matches highlighted while typing),
  ``*`` / ``#``, ``n`` / ``N``, ``f t F T`` with ``;`` / ``,`` repeat,
  ``%`` matching bracket.
* Ex commands: ``:w`` ``:q`` ``:wq`` ``:undo`` ``:redo`` ``:noh``
  (window/undo/highlight actions), ``:[range]d`` / ``j[!]`` / ``y`` / ``m`` / ``t``,
  ``:%s/pat/repl/flags``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class VimMode(str, Enum):
    NORMAL = "normal"
    INSERT = "insert"
    VISUAL = "visual"       # charwise
    VISUAL_LINE = "vline"   # linewise
    REPLACE = "replace"     # single-char replace -> back to NORMAL


@dataclass(frozen=True)
class VimEdit:
    """Replace ``text[start:end]`` with ``text`` (start == end for insert)."""
    start: int
    end: int
    text: str


@dataclass
class VimResult:
    edits: list[VimEdit] = field(default_factory=list)
    new_pos: int = 0
    mode: VimMode = VimMode.NORMAL
    message: str = ""
    action: str | None = None   # "save"|"quit"|"wq"|"search"|None
    changed: bool = False
    register: str = ""
    register_linewise: bool = False


@dataclass
class VimState:
    mode: VimMode = VimMode.NORMAL
    count: int = 0
    pending_op: str | None = None       # "d" | "y" | "c"
    pending_motion: str | None = None   # text-object pending ("i"/"a")
    pending_f: str | None = None        # "f" | "t" | "F" | "T"
    pending_char: str | None = None     # target char for f/t/F/T
    pending_g: bool = False             # first half of ``gg``
    pending_r: bool = False             # ``r`` awaiting the replacement char
    pending_search: bool = False
    pending_ex: bool = False            # typing an ex command after ``:``
    ex_buffer: str = ""
    search: str = ""
    search_forward: bool = True
    visual_anchor: int = -1
    register: str = ""
    register_linewise: bool = False     # register was filled by dd/yy/cc
    last_edits: list[VimEdit] = field(default_factory=list)
    last_op: str = ""
    last_f: tuple[str, str] | None = None   # last f/t/F/T (kind, char) for ; / ,
    repeat_spec: tuple | None = None        # dot-repeat descriptor for relative commands


# ---------------------------------------------------------------------------
# Character classes / word helpers
# ---------------------------------------------------------------------------

def is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def is_blank(ch: str) -> bool:
    return ch in " \t"


def _wc(ch: str, big: bool) -> bool:
    """Word-char predicate: ``big`` (WORD) treats any non-blank as a char."""
    return (not is_blank(ch)) if big else is_word_char(ch)


def next_word_start(text: str, pos: int, big: bool = False) -> int:
    """Start of the next word strictly after ``pos`` (''-safe)."""
    n = len(text)
    i = pos
    while i < n and _wc(text[i], big):
        i += 1
    while i < n and not _wc(text[i], big):
        i += 1
    return min(i, n)


def prev_word_start(text: str, pos: int, big: bool = False) -> int:
    """Start of the word containing / before ``pos``."""
    n = len(text)
    i = pos
    if i > 0:
        i -= 1
    while i > 0 and not _wc(text[i], big):
        i -= 1
    while i > 0 and _wc(text[i - 1], big):
        i -= 1
    return i


def next_word_end(text: str, pos: int, big: bool = False) -> int:
    """End (last char offset) of the next word after ``pos``."""
    n = len(text)
    i = pos
    while i < n and not _wc(text[i], big):
        i += 1
    while i + 1 < n and _wc(text[i + 1], big):
        i += 1
    return min(i, n - 1) if n else 0


def prev_word_end(text: str, pos: int, big: bool = False) -> int:
    """End (last char) of the previous word before ``pos``."""
    n = len(text)
    i = pos
    if i > 0:
        i -= 1
    while i > 0 and not _wc(text[i], big):
        i -= 1
    while i > 0 and _wc(text[i - 1], big):
        i -= 1
    return i


def line_start(text: str, pos: int) -> int:
    idx = text.rfind("\n", 0, pos)
    return idx + 1 if idx >= 0 else 0


def line_end(text: str, pos: int) -> int:
    """Offset of the last character on the line (''-safe)."""
    idx = text.find("\n", pos)
    if idx == -1:
        return max(0, len(text) - 1)
    return idx - 1 if idx > 0 else 0


def line_end_exclusive(text: str, pos: int) -> int:
    """One past the last char on the line (cursor target for ``$``)."""
    idx = text.find("\n", pos)
    return idx if idx != -1 else len(text)


def line_count(text: str) -> int:
    return text.count("\n") + 1


def offset_for_line(text: str, line: int) -> int:
    """Offset of the first char of the 0-based ``line``."""
    if line <= 0:
        return 0
    i = 0
    for _ in range(line):
        j = text.find("\n", i)
        if j == -1:
            return len(text)
        i = j + 1
    return i


def offset_for_line_col(text: str, line: int, col: int) -> int:
    start = offset_for_line(text, line)
    nxt = text.find("\n", start)
    end = nxt if nxt != -1 else len(text)
    return min(start + col, end)


def line_col(text: str, pos: int) -> tuple[int, int]:
    """(line, col) for ``pos``."""
    line = text.count("\n", 0, pos)
    start = offset_for_line(text, line)
    return line, pos - start


def paragraph_start(text: str, pos: int) -> int:
    """Start of the blank-line-delimited paragraph containing ``pos``."""
    i = line_start(text, pos)
    while i > 0:
        prev_end = line_end(text, i - 1)
        prev_start = line_start(text, i - 1)
        if text[prev_start : prev_end + 1].strip() == "":
            break
        i = prev_start
    return i


def paragraph_end(text: str, pos: int) -> int:
    """End (last char) of the paragraph containing ``pos``."""
    n = len(text)
    i = line_end(text, pos)
    while i + 1 < n:
        nxt_start = i + 1
        nxt_end = line_end(text, nxt_start)
        if text[nxt_start : nxt_end + 1].strip() == "":
            break
        i = nxt_end
    return i


def find_char_forward(text: str, pos: int, char: str, count: int = 1) -> int:
    """Offset of the ``count``-th ``char`` strictly after ``pos`` (or -1)."""
    i = pos
    for _ in range(max(1, count)):
        i = text.find(char, i + 1)
        if i == -1:
            return -1
    return i


def find_char_backward(text: str, pos: int, char: str, count: int = 1) -> int:
    """Offset of the ``count``-th ``char`` strictly before ``pos`` (or -1)."""
    i = pos
    for _ in range(max(1, count)):
        i = text.rfind(char, 0, i)
        if i == -1:
            return -1
    return i


def find_next_search(text: str, pos: int, pattern: str, forward: bool) -> int:
    """Offset of the next ``pattern`` match (or -1), wrapping around.

    ``pos`` is the caret.  Forward matches start strictly after ``pos``;
    backward matches start strictly before ``pos``.  When no match exists
    in that direction the search wraps to the first / last match in ``text``.
    """
    if not pattern:
        return -1
    matches = [m.start() for m in re.finditer(re.escape(pattern), text)]
    if not matches:
        return -1
    if forward:
        for start in matches:
            if start > pos:
                return start
        return matches[0]
    before = [start for start in matches if start < pos]
    return before[-1] if before else matches[-1]


def find_all_search(text: str, pattern: str) -> list[tuple[int, int]]:
    """All non-overlapping literal occurrences of ``pattern`` as ``(start, end)``.

    Uses the same literal semantics as :func:`find_next_search` so the
    highlighted matches and the caret jump always agree.
    """
    if not pattern:
        return []
    return [
        (m.start(), m.end())
        for m in re.finditer(re.escape(pattern), text)
    ]


def word_at(text: str, pos: int) -> str:
    """Keyword under ``pos`` (or just before the buffer end) for ``*``/``#``."""
    n = len(text)
    if not text or n == 0:
        return ""
    pos = max(0, min(pos, n - 1))
    if not is_word_char(text[pos]):
        if pos == n - 1 and pos > 0 and is_word_char(text[pos - 1]):
            pos -= 1
        else:
            return ""
    start = pos
    while start > 0 and is_word_char(text[start - 1]):
        start -= 1
    end = pos
    while end < n and is_word_char(text[end]):
        end += 1
    return text[start:end]


_BRACKET_PAIRS = {"(": ")", "[": "]", "{": "}"}
_BRACKET_REVERSE = {close: open_ for open_, close in _BRACKET_PAIRS.items()}


def matching_bracket(text: str, pos: int) -> int:
    """Offset of the bracket matching the one at ``pos`` (or -1)."""
    n = len(text)
    if pos < 0 or pos >= n:
        return -1
    ch = text[pos]
    if ch in _BRACKET_PAIRS:
        opener, closer, step = ch, _BRACKET_PAIRS[ch], 1
    elif ch in _BRACKET_REVERSE:
        opener, closer, step = _BRACKET_REVERSE[ch], ch, -1
    else:
        return -1
    depth, i = 1, pos + step
    while 0 <= i < n:
        if text[i] == opener:
            depth += 1
        elif text[i] == closer:
            depth -= 1
            if depth == 0:
                return i
        i += step
    return -1


# ---------------------------------------------------------------------------
# Motion resolution: (start, end) range, ``end`` exclusive (like slicing).
# ---------------------------------------------------------------------------

def motion_range(text: str, pos: int, motion: str, count: int = 0) -> tuple[int, int]:
    """Return the range ``(start, end)`` an operator should touch for a motion.

    ``end`` is exclusive; the range is *directional*, so ``end`` may be
    smaller than ``start`` for backward motions (``0`` / ``^`` / ``b`` /
    ``gg`` / ``{``) -- :func:`_apply_op` normalises the direction.  ``count``
    is 0 when no explicit prefix was typed; for ``G`` / ``gg`` a positive
    ``count`` denotes the 1-based target line.
    """
    n = len(text)
    m = max(1, count)
    if motion == "h":
        return max(0, pos - m), pos
    if motion == "l":
        return pos, min(n, pos + m)
    if motion == "j":
        line, col = line_col(text, pos)
        return pos, offset_for_line_col(text, min(line + m, line_count(text) - 1), col)
    if motion == "k":
        line, col = line_col(text, pos)
        return pos, offset_for_line_col(text, max(0, line - m), col)
    if motion == "0":
        return line_start(text, pos), pos
    if motion == "^":
        start = line_start(text, pos)
        j = start
        while j < n and text[j] in " \t":
            j += 1
        return j, pos
    if motion == "$":
        return pos, line_end_exclusive(text, pos)
    if motion == "w":
        p = pos
        for _ in range(m):
            p = next_word_start(text, p)
        return pos, p
    if motion == "W":
        p = pos
        for _ in range(m):
            p = next_word_start(text, p, big=True)
        return pos, p
    if motion == "b":
        p = pos
        for _ in range(m):
            p = prev_word_start(text, p)
        return p, pos
    if motion == "B":
        p = pos
        for _ in range(m):
            p = prev_word_start(text, p, big=True)
        return p, pos
    if motion == "e":
        p = pos
        for _ in range(m):
            p = next_word_end(text, p)
        return pos, p + 1
    if motion == "E":
        p = pos
        for _ in range(m):
            p = next_word_end(text, p, big=True)
        return pos, p + 1
    if motion == "gg":
        return (offset_for_line(text, count - 1) if count > 0 else 0), pos
    if motion == "G":
        if count > 0:
            return pos, offset_for_line(text, count - 1)
        return pos, line_end_exclusive(text, len(text) - 1)
    if motion == "{":
        return paragraph_start(text, pos), pos
    if motion == "}":
        return pos, paragraph_end(text, pos) + 1
    # fallback: zero-width
    return pos, pos


def motion_target(text: str, pos: int, motion: str, count: int = 0) -> int:
    """Caret offset after a pure motion (no operator pending)."""
    n = len(text)
    m = max(1, count)
    if motion == "h":
        return max(0, pos - m)
    if motion == "l":
        return min(n, pos + m)
    if motion in ("j", "k"):
        _, end = motion_range(text, pos, motion, count)
        return end
    if motion == "^":
        start, _ = motion_range(text, pos, motion, count)
        return start
    if motion == "0":
        return line_start(text, pos)
    if motion == "$":
        return line_end_exclusive(text, pos)
    if motion in ("w", "W"):
        p = pos
        big = motion == "W"
        for _ in range(m):
            p = next_word_start(text, p, big=big)
        return p
    if motion in ("b", "B"):
        p = pos
        big = motion == "B"
        for _ in range(m):
            p = prev_word_start(text, p, big=big)
        return p
    if motion in ("e", "E"):
        p = pos
        big = motion == "E"
        for _ in range(m):
            p = next_word_end(text, p, big=big)
        return p
    if motion == "gg":
        return offset_for_line(text, count - 1) if count > 0 else 0
    if motion == "G":
        if count > 0:
            return offset_for_line(text, count - 1)
        return line_end_exclusive(text, len(text) - 1)
    if motion == "{":
        return paragraph_start(text, pos)
    if motion == "}":
        return paragraph_end(text, pos)
    return pos


# ---------------------------------------------------------------------------
# Text objects: (start, end) exclusive.
# ---------------------------------------------------------------------------

def text_object_range(text: str, pos: int, obj: str) -> tuple[int, int] | None:
    """Range covered by a text object given as ``"i\""``/``"a\""``/``"iw"`` etc.

    Returns ``(start, end)`` exclusive.  ``None`` when the surrounding pair
    is not balanced around ``pos``.
    """
    n = len(text)
    inner = obj.startswith("i")
    ch = obj[-1]
    if ch in ('"', "'"):
        start = text.rfind(ch, 0, pos)
        end = text.find(ch, pos)
        if start == -1 or end == -1:
            return None
        return (start + 1, end) if inner else (start, end + 1)
    if ch in ("(", "[", "{"):
        close_ch = {"(": ")", "[": "]", "{": "}"}[ch]
        start = text.rfind(ch, 0, pos)
        end = text.find(close_ch, pos)
        if start == -1 or end == -1:
            return None
        return (start + 1, end) if inner else (start, end + 1)
    if ch in (")", "]", "}"):
        open_ch = {")": "(", "]": "[", "}": "{"}[ch]
        start = text.rfind(open_ch, 0, pos)
        end = text.find(ch, pos)
        if start == -1 or end == -1:
            return None
        return (start + 1, end) if inner else (start, end + 1)
    if ch == "w":
        s = prev_word_start(text, pos)
        e = next_word_end(text, pos) + 1
        if not inner:
            while e < n and text[e] in " \t":
                e += 1
        return (s, e)
    return None


# ---------------------------------------------------------------------------
# Main entry: feed one key to the state machine.
# ---------------------------------------------------------------------------

def _reset_motion(state: VimState) -> None:
    state.pending_op = None
    state.pending_motion = None
    state.pending_f = None
    state.pending_char = None
    state.pending_g = False
    state.pending_r = False
    state.pending_search = False
    state.pending_ex = False
    state.ex_buffer = ""
    state.count = 0


def _line_span(text: str, pos: int, count: int) -> tuple[int, int]:
    """Exclusive range covering ``count`` whole lines from the caret's line.

    The end offset never exceeds ``len(text)``: on the final line (no
    trailing newline) the span simply stops at the buffer end.  ``count``
    is the effective count (>= 1).
    """
    n = len(text)
    start = line_start(text, pos)
    end = start
    for _ in range(max(1, count)):
        idx = text.find("\n", end)
        if idx == -1:
            return start, n
        end = idx + 1
    return start, end


def _lines_span(text: str, first_line: int, last_line: int) -> tuple[int, int]:
    """Exclusive ``[start, end)`` buffer slice covering inclusive 0-based lines."""
    total = line_count(text)
    first_line = max(0, min(first_line, total - 1))
    last_line = max(first_line, min(last_line, total - 1))
    return offset_for_line(text, first_line), offset_for_line(text, last_line + 1)


def join_line_range(
    text: str,
    first_line: int,
    last_line: int,
    *,
    insert_space: bool = True,
    strip_indent: bool = True,
) -> tuple[int, int, str, int]:
    """Join inclusive 0-based lines ``[first_line, last_line]``.

    Returns ``(start, end, replacement, caret)`` where ``[start, end)`` is the
    exact buffer slice to replace and ``caret`` lands on the last join point.
    Shared by ``J`` / ``gJ`` and ``:[range]j[!]``.
    """
    total = line_count(text)
    first_line = max(0, min(first_line, total - 1))
    last_line = max(first_line, min(last_line, total - 1))
    if first_line >= last_line:
        p = offset_for_line(text, first_line)
        return p, p, "", p
    span_start, span_end = _lines_span(text, first_line, last_line)
    segment = text[span_start:span_end]
    trailing_nl = segment.endswith("\n")
    lines = segment.split("\n")
    if trailing_nl:
        lines = lines[:-1]
    if len(lines) < 2:
        return span_start, span_start, "", span_start

    out = lines[0]
    join_points: list[int] = []
    for nxt in lines[1:]:
        if strip_indent:
            nxt = nxt.lstrip(" \t")
        join_points.append(len(out))
        if insert_space and out and nxt and not out.endswith((" ", "\t")):
            out += " " + nxt
        else:
            out += nxt
    if trailing_nl:
        out += "\n"
    return span_start, span_end, out, span_start + join_points[-1]


def join_lines(
    text: str, pos: int, count: int = 1, *, insert_space: bool = True, strip_indent: bool = True
) -> tuple[int, int, str, int]:
    """Compute the ``[count]J`` / ``gJ`` join of ``count + 1`` lines.

    Returns ``(start, end, replacement, caret)`` where ``[start, end)`` is the
    exact buffer slice to replace and ``caret`` lands on the last join point.
    Vim's ``J`` strips the next line's leading indent and inserts one space
    between non-blank lines (unless the left side already ends with a space);
    ``gJ`` keeps indentation and inserts no space at all.
    """
    line, _ = line_col(text, pos)
    return join_line_range(
        text, line, line + max(1, count),
        insert_space=insert_space, strip_indent=strip_indent,
    )


def _join_result(
    state: VimState,
    text: str,
    pos: int,
    count: int,
    *,
    insert_space: bool = True,
    strip_indent: bool = True,
) -> VimResult:
    """Turn a :func:`join_lines` computation into a :class:`VimResult`."""
    start, end, replacement, caret = join_lines(
        text, pos, count, insert_space=insert_space, strip_indent=strip_indent
    )
    _reset_motion(state)
    state.repeat_spec = ("join", count, insert_space, strip_indent)
    if start == end:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    state.last_edits = [VimEdit(start, end, replacement)]
    state.last_op = "J"
    return VimResult(
        edits=state.last_edits,
        new_pos=caret,
        mode=VimMode.NORMAL,
        changed=True,
        message="-- NORMAL --",
    )


def handle_key(state: VimState, text: str, pos: int, key: str) -> VimResult:
    """Advance the state machine with ``key``.

    ``pos`` is the caret offset *before* this key.  Returns the result; the
    caller applies ``result.edits`` (and the caret ``result.new_pos``).  The
    state's ``mode`` is kept in sync with the returned mode so the bridge and
    the caller always agree on the active Vim mode.
    """
    n = len(text)

    if state.mode == VimMode.INSERT:
        res = _insert_key(state, text, pos, key)
    elif state.mode in (VimMode.VISUAL, VimMode.VISUAL_LINE):
        res = _visual_key(state, text, pos, key)
    else:
        res = _normal_key(state, text, pos, key)
    state.mode = res.mode
    return res


# -- INSERT --------------------------------------------------------------
def _insert_key(state: VimState, text: str, pos: int, key: str) -> VimResult:
    if key == "\x1b":  # Esc -> NORMAL
        _reset_motion(state)
        state.mode = VimMode.NORMAL
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    if key == "\x08":  # Backspace
        if pos > 0:
            return VimResult(
                edits=[VimEdit(pos - 1, pos, "")],
                new_pos=pos - 1,
                mode=VimMode.INSERT,
                changed=True,
                message="-- INSERT --",
            )
        return VimResult(new_pos=pos, mode=VimMode.INSERT, message="-- INSERT --")
    if key in ("\r", "\n"):
        return VimResult(
            edits=[VimEdit(pos, pos, "\n")],
            new_pos=pos + 1,
            mode=VimMode.INSERT,
            changed=True,
            message="-- INSERT --",
        )
    if len(key) == 1 and key.isprintable():
        return VimResult(
            edits=[VimEdit(pos, pos, key)],
            new_pos=pos + 1,
            mode=VimMode.INSERT,
            changed=True,
            message="-- INSERT --",
        )
    return VimResult(new_pos=pos, mode=VimMode.INSERT, message="-- INSERT --")


# -- NORMAL --------------------------------------------------------------
def _normal_key(state: VimState, text: str, pos: int, key: str) -> VimResult:
    n = len(text)

    # ---- : ex command buffering (takes priority over everything) ----
    if state.pending_ex:
        if key == "\x1b":
            state.pending_ex = False
            state.ex_buffer = ""
            _reset_motion(state)
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
        if key in ("\r", "\n"):
            state.pending_ex = False
            cmd = state.ex_buffer
            state.ex_buffer = ""
            res = eval_ex(cmd, text, pos, state)
            return res
        if len(key) == 1 and key.isprintable():
            state.ex_buffer += key
            return VimResult(
                new_pos=pos, mode=VimMode.NORMAL, message=":" + state.ex_buffer
            )
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=":" + state.ex_buffer)

    # ---- count digits: 1-9 accumulate; a leading "0" is the ``0`` motion,
    #      but a "0" after an existing count extends it (e.g. "10"). ----
    if key.isdigit():
        if key == "0" and state.count == 0:
            pass  # "0" as a motion (or ``d0``) falls through to the motions.
        else:
            state.count = state.count * 10 + int(key)
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=str(state.count))

    count = max(1, state.count)

    # ---- r <char>: replace the character under the caret ----
    if state.pending_r:
        state.pending_r = False
        if key and pos < n:
            return VimResult(
                edits=[VimEdit(pos, pos + 1, key)],
                new_pos=pos + 1,
                mode=VimMode.NORMAL,
                changed=True,
                message="-- NORMAL --",
            )
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")

    # ---- operator prefix d / y / c ----
    if state.pending_op is None and key in ("d", "y", "c"):
        state.pending_op = key
        state.count = count
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=key)

    # ---- operator + operator = dd / yy / cc (the count applies to LINES) ----
    if state.pending_op and key == state.pending_op:
        first, last = _line_span(text, pos, count)
        start = line_start(text, pos)
        # "[start, last)" covers whole lines; past the final line the range
        # clamps to the buffer end so ``end`` never exceeds ``len(text)``.
        return _apply_op(state, text, pos, state.pending_op, start, last)

    # ---- text-object prefix: di" / dai" / ci( / yaw ... ----
    if key in ("i", "a") and state.pending_op:
        state.pending_motion = key
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=key)

    # ---- f/t/F/T pending char ----
    if state.pending_f:
        state.pending_char = key
        return _finish_f(text, pos, state, state.pending_f, key, count)

    # ---- pending text-object (i" / a" / i( ...) ----
    if state.pending_motion == "i" or state.pending_motion == "a":
        obj = key
        rng = text_object_range(text, pos, ("i" if state.pending_motion == "i" else "a") + obj)
        if rng is None:
            _reset_motion(state)
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E")
        return _apply_op(state, text, pos, state.pending_op or "y", *rng)

    # ---- g prefix: gg goes to line 1 (or [count]); gJ joins without space ----
    if key == "g":
        if state.pending_g:
            state.pending_g = False
            target = motion_target(text, pos, "gg", state.count)
            _reset_motion(state)
            return VimResult(new_pos=target, mode=VimMode.NORMAL, message="-- NORMAL --")
        state.pending_g = True
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="g")

    if key == "J":
        if state.pending_g:
            return _join_result(
                state, text, pos, count, insert_space=False, strip_indent=False
            )
        return _join_result(state, text, pos, count)

    # ---- motions ----
    motion_keys = ("h", "j", "k", "l", "w", "W", "b", "B", "e", "E", "0", "^", "$", "G", "{", "}")
    if key in motion_keys:
        # For G / gg an explicit count is the 1-based target line; with no
        # count G goes to the last line and gg to the first.
        eff_count = state.count if key == "G" else count
        start, end = motion_range(text, pos, key, eff_count)
        if state.pending_op:
            return _apply_op(state, text, pos, state.pending_op, start, end)
        # pure motion: move caret
        target = motion_target(text, pos, key, eff_count)
        _reset_motion(state)
        return VimResult(new_pos=target, mode=VimMode.NORMAL, message="-- NORMAL --")

    # ---- f t F T and ; / , repeat ----
    if key in ("f", "t", "F", "T"):
        state.pending_f = key
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=key)
    if key in (";", ",") and state.last_f:
        kind, char = state.last_f
        if key == ",":
            kind = {"f": "F", "F": "f", "t": "T", "T": "t"}[kind]
        return _finish_f(text, pos, state, kind, char, count)

    # ---- % matching bracket, * / # word search ----
    if key == "%":
        target = matching_bracket(text, pos)
        _reset_motion(state)
        if target >= 0:
            return VimResult(new_pos=target, mode=VimMode.NORMAL, message="-- NORMAL --")
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E: No matching pair")
    if key in ("*", "#"):
        word = word_at(text, pos)
        _reset_motion(state)
        if not word:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E348: No string under cursor")
        forward = key == "*"
        state.search = word
        state.search_forward = forward
        target = find_next_search(text, pos, word, forward)
        if target < 0:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E486: Pattern not found")
        return VimResult(
            new_pos=target,
            mode=VimMode.NORMAL,
            message=("/" if forward else "?") + word,
        )

    # ---- i a A I o O ----
    if key == "i":
        state.mode = VimMode.INSERT
        _reset_motion(state)
        return VimResult(new_pos=pos, mode=VimMode.INSERT, message="-- INSERT --")
    if key == "a":
        state.mode = VimMode.INSERT
        _reset_motion(state)
        return VimResult(new_pos=min(n, pos + 1), mode=VimMode.INSERT, message="-- INSERT --")
    if key == "A":
        state.mode = VimMode.INSERT
        _reset_motion(state)
        return VimResult(new_pos=line_end_exclusive(text, pos), mode=VimMode.INSERT, message="-- INSERT --")
    if key == "I":
        start = line_start(text, pos)
        j = start
        while j < n and text[j] in " \t":
            j += 1
        state.mode = VimMode.INSERT
        _reset_motion(state)
        return VimResult(new_pos=j, mode=VimMode.INSERT, message="-- INSERT --")
    if key == "o":
        # [count]o opens [count] new lines below the caret line; the caret
        # lands on the first newly opened line in INSERT mode.
        start = line_end_exclusive(text, pos)
        edit = VimEdit(start, start, "\n" * count)
        state.last_edits = [edit]
        state.last_op = "o"
        state.repeat_spec = ("open_below", count)
        _reset_motion(state)
        state.mode = VimMode.INSERT
        return VimResult(
            edits=[edit],
            new_pos=start + 1,
            mode=VimMode.INSERT,
            changed=True,
            message="-- INSERT --",
        )
    if key == "O":
        # [count]O opens [count] new lines above the caret line.
        start = line_start(text, pos)
        edit = VimEdit(start, start, "\n" * count)
        state.last_edits = [edit]
        state.last_op = "O"
        state.repeat_spec = ("open_above", count)
        _reset_motion(state)
        state.mode = VimMode.INSERT
        return VimResult(
            edits=[edit],
            new_pos=start,
            mode=VimMode.INSERT,
            changed=True,
            message="-- INSERT --",
        )

    # ---- x / X delete char ----
    if key == "x":
        start, end = pos, min(n, pos + count)
        return _apply_op(state, text, pos, "d", start, end)
    if key == "X":
        start, end = max(0, pos - count), pos
        return _apply_op(state, text, pos, "d", start, end)

    # ---- D / C to end of line ----
    if key == "D":
        start, end = pos, line_end_exclusive(text, pos)
        return _apply_op(state, text, pos, "d", start, end)
    if key == "C":
        start, end = pos, line_end_exclusive(text, pos)
        res = _apply_op(state, text, pos, "c", start, end)
        return res

    # ---- p / P paste ----
    if key in ("p", "P"):
        payload = state.register
        if payload:
            if state.register_linewise:
                # Linewise: paste whole lines.  ``p`` opens a line BELOW the
                # caret line, ``P`` a line ABOVE (the register already ends
                # with "\n").
                line, _ = line_col(text, pos)
                anchor = offset_for_line(text, line + 1 if key == "p" else line)
                return VimResult(
                    edits=[VimEdit(anchor, anchor, payload)],
                    new_pos=anchor,
                    mode=VimMode.NORMAL,
                    changed=True,
                    message="-- NORMAL --",
                )
            # Charwise: ``p`` inserts after the caret, ``P`` before.
            anchor = min(n, pos + 1) if key == "p" else pos
            return VimResult(
                edits=[VimEdit(anchor, anchor, payload)],
                new_pos=anchor + len(payload),
                mode=VimMode.NORMAL,
                changed=True,
                message="-- NORMAL --",
            )
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")

    # ---- r replace ----
    if key == "r":
        state.pending_r = True
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="r")

    # ---- u undo / Ctrl-r redo / . repeat ----
    if key == "u":
        _reset_motion(state)
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, action="undo", message="-- NORMAL --")
    if key == "\x12":   # Ctrl-r
        _reset_motion(state)
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, action="redo", message="-- NORMAL --")
    if key == ".":
        spec = state.repeat_spec
        if spec and spec[0] == "join":
            _, jcount, ins, strip = spec
            return _join_result(state, text, pos, jcount, insert_space=ins, strip_indent=strip)
        if spec and spec[0] in ("open_below", "open_above"):
            _, opened = spec
            start = line_end_exclusive(text, pos) if spec[0] == "open_below" else line_start(text, pos)
            edit = VimEdit(start, start, "\n" * opened)
            state.last_edits = [edit]
            _reset_motion(state)
            state.mode = VimMode.INSERT
            return VimResult(
                edits=[edit],
                new_pos=(start + 1 if spec[0] == "open_below" else start),
                mode=VimMode.INSERT,
                changed=True,
                message="-- INSERT --",
            )
        if spec and spec[0] == "substitute":
            _, pat, rep, flags, range_spec, delim = spec
            rng = _ex_range(range_spec, text, pos)
            if rng:
                return _substitute_result(
                    state, text, pos, *rng, pat, rep, flags, range_spec, delim
                )
        _reset_motion(state)
        return VimResult(
            edits=list(state.last_edits),
            new_pos=pos,
            mode=VimMode.NORMAL,
            changed=bool(state.last_edits),
            message="-- NORMAL --",
        )

    # ---- v V visual ----
    if key == "v":
        state.mode = VimMode.VISUAL
        state.visual_anchor = pos
        return VimResult(new_pos=pos, mode=VimMode.VISUAL, message="-- VISUAL --")
    if key == "V":
        state.mode = VimMode.VISUAL_LINE
        state.visual_anchor = line_start(text, pos)
        return VimResult(new_pos=pos, mode=VimMode.VISUAL_LINE, message="-- VISUAL LINE --")

    # ---- / and ? search ----
    if key in ("/", "?"):
        state.pending_search = True
        state.search_forward = key == "/"
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, action="search", message=key)
    if key in ("n", "N"):
        forward = state.search_forward if key == "n" else not state.search_forward
        target = pos
        for _ in range(count):
            nxt = find_next_search(text, target, state.search, forward)
            if nxt < 0:
                _reset_motion(state)
                return VimResult(new_pos=target, mode=VimMode.NORMAL, message="E486: Pattern not found")
            target = nxt
        _reset_motion(state)
        return VimResult(new_pos=target, mode=VimMode.NORMAL, message="-- NORMAL --")

    # ---- : ex command (typed as ``:wq<Enter>``) ----
    if key == ":":
        state.pending_ex = True
        state.ex_buffer = ""
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message=":", action="ex")

    # ---- Esc resets pending state ----
    if key == "\x1b":
        _reset_motion(state)
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")

    # ---- unknown ----
    return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")


def _finish_f(
    text: str, pos: int, state: VimState, kind: str, char: str, count: int = 1
) -> VimResult:
    state.last_f = (kind, char)
    target = -1
    step = max(1, count)
    if kind == "f":
        target = find_char_forward(text, pos, char, step)
    elif kind == "F":
        target = find_char_backward(text, pos, char, step)
    elif kind == "t":
        target = find_char_forward(text, pos, char, step)
        if target >= 0:
            target = max(pos, target - 1)
    elif kind == "T":
        target = find_char_backward(text, pos, char, step)
        if target >= 0:
            target = min(len(text) - 1, target + 1)
    _reset_motion(state)
    if target < 0:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E: char not found")
    return VimResult(new_pos=target, mode=VimMode.NORMAL, message="-- NORMAL --")


def _apply_op(
    state: VimState, text: str, pos: int, op: str, start: int, end: int
) -> VimResult:
    """Apply an operator over ``[start, end)``."""
    if end < start:
        start, end = end, start
    end = min(end, len(text))   # never address past the buffer end
    deleted = text[start:end]
    if op == "d":
        state.register = deleted
        state.register_linewise = deleted.endswith("\n")
        state.last_edits = [VimEdit(start, end, "")]
        state.last_op = "d"
        _reset_motion(state)
        return VimResult(
            edits=[VimEdit(start, end, "")],
            new_pos=start,
            mode=VimMode.NORMAL,
            changed=True,
            message="-- NORMAL --",
            register=deleted,
            register_linewise=state.register_linewise,
        )
    if op == "y":
        state.register = deleted
        state.register_linewise = deleted.endswith("\n")
        state.last_edits = []
        state.last_op = "y"
        _reset_motion(state)
        return VimResult(
            new_pos=pos,
            mode=VimMode.NORMAL,
            message="-- NORMAL --",
            register=deleted,
            register_linewise=state.register_linewise,
        )
    if op == "c":
        state.register = deleted
        state.register_linewise = False
        state.last_edits = [VimEdit(start, end, "")]
        state.last_op = "c"
        _reset_motion(state)
        state.mode = VimMode.INSERT
        return VimResult(
            edits=[VimEdit(start, end, "")],
            new_pos=start,
            mode=VimMode.INSERT,
            changed=True,
            message="-- INSERT --",
            register=deleted,
        )
    _reset_motion(state)
    return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")


# -- VISUAL ---------------------------------------------------------------
def _visual_key(state: VimState, text: str, pos: int, key: str) -> VimResult:
    n = len(text)
    if key.isdigit():
        if key == "0" and state.count == 0:
            pass
        else:
            state.count = state.count * 10 + int(key)
            return VimResult(new_pos=pos, mode=state.mode, message="-- VISUAL --")
    count = max(1, state.count)
    if key == "g":
        if state.pending_g:
            state.pending_g = False
            target = motion_target(text, pos, "gg", state.count)
            state.count = 0
            return VimResult(new_pos=target, mode=state.mode, message="-- VISUAL --")
        state.pending_g = True
        return VimResult(new_pos=pos, mode=state.mode, message="-- VISUAL --")
    motion_keys = ("h", "j", "k", "l", "w", "W", "b", "B", "e", "E", "0", "^", "$", "G", "{", "}")
    if key in motion_keys:
        eff_count = state.count if key == "G" else count
        target = motion_target(text, pos, key, eff_count)
        state.count = 0
        return VimResult(new_pos=target, mode=state.mode, message="-- VISUAL --")
    if key in ("o", "O"):
        anchor = state.visual_anchor
        state.visual_anchor = pos
        state.count = 0
        return VimResult(new_pos=anchor, mode=state.mode, message="-- VISUAL --")
    if key in ("d", "y", "c"):
        a = min(state.visual_anchor, pos)
        b = max(state.visual_anchor, pos)
        if state.mode == VimMode.VISUAL_LINE:
            a = line_start(text, a)
            b = line_end_exclusive(text, b)
        op = "d" if key == "d" else ("y" if key == "y" else "c")
        res = _apply_op(state, text, pos, op, a, b)
        return res
    if key == "J":
        # Visual J joins all lines touched by the selection.  Reuse the
        # normal-mode line join by anchoring at the top of the selection.
        a = line_start(text, min(state.visual_anchor, pos))
        b = line_start(text, max(state.visual_anchor, pos))
        line_a, _ = line_col(text, a)
        line_b, _ = line_col(text, b)
        res = _join_result(state, text, a, line_b - line_a, insert_space=True, strip_indent=True)
        state.visual_anchor = -1
        return res
    if key == "v":
        state.mode = VimMode.NORMAL
        state.visual_anchor = -1
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    if key == "\x1b":
        state.mode = VimMode.NORMAL
        state.visual_anchor = -1
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    return VimResult(new_pos=pos, mode=state.mode, message="-- VISUAL --")


# ---------------------------------------------------------------------------
# Ex command parsing / evaluation
# ---------------------------------------------------------------------------

_EX_ACTIONS = {
    "w": "save", "write": "save",
    "q": "quit", "quit": "quit",
    "wq": "wq", "x": "wq", "writequit": "wq",
    "u": "undo", "undo": "undo",
    "red": "redo", "redo": "redo",
    "noh": "clear_highlight", "nohlsearch": "clear_highlight",
}
_EX_RANGE_RE = re.compile(r"^(%|[0-9$.+\-]+(?:[,;][0-9$.+\-]+)?)\s*(.*)$")


def parse_ex(command: str) -> str | None:
    """Map a simple ex command string to a window / undo action (or None).

    Kept as a lightweight lookup for callers that only need the action;
    :func:`eval_ex` handles the full command set including edits.
    """
    return _EX_ACTIONS.get(command.strip().lstrip(":").strip())


def _ex_line_addr(spec: str, text: str, pos: int, base: int) -> int:
    """Resolve one ex address to a clamped 0-based line number (-1 on error)."""
    spec = spec.strip()
    last = line_count(text) - 1
    cur, _ = line_col(text, pos)
    if spec == ".":
        return cur
    if spec == "$":
        return last
    if re.fullmatch(r"[+-]\d+([+-]\d+)*", spec):
        val = base
        for part in re.findall(r"[+-]\d+", spec):
            val += int(part)
        return max(0, min(val, last))
    if re.fullmatch(r"\d+", spec):
        return max(0, min(int(spec) - 1, last))
    m = re.fullmatch(r"([.$]|\d+)([+-]\d+)+", spec)
    if m:
        anchor = cur if m.group(1) == "." else (last if m.group(1) == "$" else int(m.group(1)) - 1)
        for part in re.findall(r"[+-]\d+", spec[m.end(1):]):
            anchor += int(part)
        return max(0, min(anchor, last))
    return -1


def _ex_range(spec: str, text: str, pos: int) -> tuple[int, int] | None:
    """Resolve an ex range to inclusive 0-based ``(first_line, last_line)``."""
    spec = spec.strip()
    if spec == "%":
        return 0, line_count(text) - 1
    cur, _ = line_col(text, pos)
    if "," in spec or ";" in spec:
        sep = "," if "," in spec else ";"
        left, right = spec.split(sep, 1)
        a = _ex_line_addr(left, text, pos, cur)
        b = _ex_line_addr(right, text, pos, a if sep == ";" else cur)
        if a < 0 or b < 0:
            return None
        return min(a, b), max(a, b)
    a = _ex_line_addr(spec, text, pos, cur)
    return None if a < 0 else (a, a)


def _parse_substitute(cmd: str) -> tuple[str, str, str] | None:
    """Parse ``s/pattern/replacement/flags`` with any non-alnum delimiter."""
    m = re.match(r"^(?:s|substitute)\b\s*", cmd)
    if not m:
        return None
    rest = cmd[m.end():]
    if not rest:
        return None
    delim = rest[0]
    if delim.isalnum() or delim.isspace():
        delim = "/"
        i = 0
    else:
        i = 1
    parts: list[str] = []
    buf: list[str] = []
    escaped = False
    while i < len(rest):
        ch = rest[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\":
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if ch == delim:
            parts.append("".join(buf))
            buf = []
            i += 1
            if len(parts) == 2:
                break
            continue
        buf.append(ch)
        i += 1
    if len(parts) < 2:
        return None
    return parts[0], parts[1], (parts[2] if len(parts) > 2 else rest[i:]).lstrip()


def _substitute_result(
    state: VimState,
    text: str,
    pos: int,
    first: int,
    last: int,
    pattern: str,
    repl: str,
    flags: str,
    range_spec: str,
    delim: str = "/",
) -> VimResult:
    """Apply ``:[range]s/pat/repl/flags`` as a single undoable edit."""
    start, end = _lines_span(text, first, last)
    segment = text[start:end]
    re_flags = re.IGNORECASE if "i" in flags else 0
    try:
        rx = re.compile(pattern, re_flags)
    except re.error:
        rx = re.compile(re.escape(pattern), re_flags)
    global_flag = "g" in flags
    count = 0
    new_lines: list[str] = []
    for line in segment.split("\n"):
        def _sub(m: re.Match[str]) -> str:
            nonlocal count
            count += 1
            out = repl.replace(f"\\{delim}", delim).replace("&", m.group(0))
            out = re.sub(r"\\([0-9])", lambda g: m.group(int(g.group(1))) or "", out)
            return out.replace("\\r", "\n")

        new_lines.append(rx.sub(_sub, line, count=0 if global_flag else 1))
    state.repeat_spec = ("substitute", pattern, repl, flags, range_spec, delim)
    if count == 0:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E486: Pattern not found")
    replacement = "\n".join(new_lines)
    edit = VimEdit(start, end, replacement)
    state.last_edits = [edit]
    state.last_op = "s"
    return VimResult(
        edits=[edit],
        new_pos=min(pos, start + len(replacement)),
        mode=VimMode.NORMAL,
        changed=True,
        message=f"{count} substitution(s) on {count} line(s)",
    )


def _ex_move_copy(
    state: VimState,
    text: str,
    pos: int,
    first: int,
    last: int,
    dest_line: int,
    *,
    copy: bool,
) -> VimResult:
    """Implement ``:[range]m<addr>`` / ``:[range]t<addr>``."""
    had_trailing_nl = text.endswith("\n")
    lines = text.split("\n")
    if had_trailing_nl:
        lines = lines[:-1]
    first = max(0, min(first, len(lines) - 1))
    last = max(first, min(last, len(lines) - 1))
    block = lines[first : last + 1]
    if not copy:
        del lines[first : last + 1]
    insert_at = max(0, min(dest_line + 1, len(lines)))
    lines[insert_at:insert_at] = block
    new_text = "\n".join(lines) + ("\n" if had_trailing_nl else "")
    if new_text == text:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    edit = VimEdit(0, len(text), new_text)
    state.last_edits = [edit]
    state.last_op = "t" if copy else "m"
    return VimResult(
        edits=[edit],
        new_pos=offset_for_line(new_text, insert_at),
        mode=VimMode.NORMAL,
        changed=True,
        message="-- NORMAL --",
    )


def eval_ex(command: str, text: str, pos: int, state: VimState) -> VimResult:
    """Evaluate a full ex command, returning edits / actions / status."""
    cmd = command.strip().lstrip(":").strip()
    if not cmd:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="-- NORMAL --")
    action = _EX_ACTIONS.get(cmd)
    if action:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, action=action, message=cmd)

    m = _EX_RANGE_RE.match(cmd)
    range_spec, rest = (m.group(1), m.group(2)) if m else ("", cmd)
    rest = rest.strip()
    _reset_motion(state)

    if re.match(r"^(?:s|substitute)\b", rest):
        parsed = _parse_substitute(rest)
        if parsed is None:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E486: Invalid substitution")
        pat, rep, flags = parsed
        rng = _ex_range(range_spec or ".", text, pos)
        if rng is None:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E492: Invalid range")
        dm = re.match(r"^(?:s|substitute)\b\s*(.)", rest)
        delim = dm.group(1) if dm else "/"
        if delim.isalnum() or delim.isspace():
            delim = "/"
        return _substitute_result(
            state, text, pos, *rng, pat, rep, flags, range_spec or ".", delim
        )

    parts = rest.split(None, 1)
    verb = parts[0] if parts else ""
    arg = parts[1].strip() if len(parts) > 1 else ""
    # ":m2" / ":t$" / ":co3" glue the destination address to the verb.
    glued = re.match(r"^(m|move|t|co|copy)([0-9$.+\-].*)$", verb)
    if glued:
        verb, arg = glued.group(1), glued.group(2)
    bang = verb.endswith("!")
    base_verb = verb.rstrip("!")
    rng = _ex_range(range_spec or ".", text, pos)
    if rng is None:
        return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E492: Invalid range")
    first, last = rng
    start, end = _lines_span(text, first, last)

    if base_verb in ("d", "del", "delete"):
        deleted = text[start:end]
        edit = VimEdit(start, end, "")
        state.register = deleted
        state.register_linewise = deleted.endswith("\n")
        state.last_edits = [edit]
        state.last_op = "d"
        state.repeat_spec = ("ex_delete", range_spec or ".")
        return VimResult(
            edits=[edit],
            new_pos=min(start, max(0, len(text) - len(deleted))),
            mode=VimMode.NORMAL,
            changed=True,
            message="-- NORMAL --",
            register=deleted,
            register_linewise=state.register_linewise,
        )
    if base_verb in ("j", "join"):
        return _join_result(
            state, text, start, last - first, insert_space=not bang, strip_indent=not bang
        )
    if base_verb in ("y", "yank"):
        yanked = text[start:end]
        state.register = yanked
        state.register_linewise = yanked.endswith("\n")
        return VimResult(
            new_pos=pos,
            mode=VimMode.NORMAL,
            message="-- NORMAL --",
            register=yanked,
            register_linewise=state.register_linewise,
        )
    if base_verb in ("m", "move") or base_verb in ("t", "co", "copy"):
        if not arg:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E471: Argument required")
        dest = _ex_line_addr(arg, text, pos, last)
        if dest < 0:
            return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E492: Invalid address")
        return _ex_move_copy(state, text, pos, first, last, dest, copy=base_verb != "m")

    return VimResult(new_pos=pos, mode=VimMode.NORMAL, message="E: Unknown command")
