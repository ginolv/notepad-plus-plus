"""Vim-mode <-> editor bridge (UI layer).

T17: adapts the pure :mod:`npp.core.vimmode` engine to a QScintilla editor.
The bridge is deliberately thin and duck-typed so tests can drive it with a
fake editor object (``text`` / ``cursor_offset`` / ``apply_edit`` /
``set_cursor_offset`` / ``undo``) instead of a live widget.

Two responsibilities:

* :func:`vim_key_from_event` -- turn a :class:`QKeyEvent` into a vim key string
  (printable chars, plus the control keys Vim understands).
* :class:`VimBridge` -- owns a :class:`VimState`, feeds keys to the engine,
  applies the resulting edits to the editor, and reports window actions
  (save / quit / wq / undo / clear_highlight) and status (mode + message)
  through callbacks.

Search highlighting: while ``/`` or ``?`` is being typed and after it is
committed, every literal match of the pattern is highlighted on the editor
via its ``highlight_search`` / ``clear_search_highlight`` methods.  The
highlight is cleared on Esc, ``:noh``, leaving Vim mode or switching tabs.
"""
from __future__ import annotations

from npp.qt import QEvent, QKeyEvent, Qt

from ..core.vimmode import (
    VimEdit,
    VimMode,
    VimResult,
    VimState,
    find_all_search,
    find_next_search,
    handle_key,
)


def vim_key_from_event(event: QKeyEvent) -> str | None:
    """Map a QKeyEvent to a vim key string, or ``None`` to ignore the key."""
    if event.type() not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        return None
    key = event.key()
    # Control keys Vim understands.
    if key == Qt.Key.Key_Escape:
        return "\x1b"
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        return "\r"
    if key == Qt.Key.Key_Backspace:
        return "\x08"
    if key == Qt.Key.Key_Tab:
        return "\t"
    # Ctrl-r is Vim's redo; other Ctrl/Alt combos are left to the editor.
    if (event.modifiers() & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_R:
        return "\x12"
    if event.modifiers() & (
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
    ):
        return None
    # Arrows map onto the canonical motions.
    arrow = {
        Qt.Key.Key_Left: "h",
        Qt.Key.Key_Right: "l",
        Qt.Key.Key_Up: "k",
        Qt.Key.Key_Down: "j",
    }.get(key)
    if arrow:
        return arrow
    text = event.text()
    if text and len(text) == 1:
        return text
    return None


class VimBridge:
    """Feed key events to the Vim engine and apply the result to an editor."""

    def __init__(
        self,
        *,
        on_action=None,
        on_status=None,
        on_search=None,
    ) -> None:
        #: callbacks: on_action(str), on_status(VimMode, str), on_search()
        self._on_action = on_action or (lambda _a: None)
        self._on_status = on_status or (lambda _m, _s: None)
        self._on_search = on_search or (lambda: None)
        self.state = VimState()
        self._search_prompt = ""
        self._highlight_editor: object | None = None
        self._highlight_pattern = ""
        self._search_matches: list[tuple[int, int]] = []

    # -- public -----------------------------------------------------------
    @property
    def search_matches(self) -> list[tuple[int, int]]:
        """Spans of the currently highlighted search matches."""
        return list(self._search_matches)

    @property
    def highlight_pattern(self) -> str:
        """Pattern currently highlighted (empty when no highlight is active)."""
        return self._highlight_pattern

    def clear_highlight(self, editor=None) -> None:
        """Remove the active search highlight (on ``editor`` or its owner)."""
        target = editor if editor is not None else self._highlight_editor
        if target is not None and hasattr(target, "clear_search_highlight"):
            target.clear_search_highlight()
        self._highlight_editor = None
        self._highlight_pattern = ""
        self._search_matches = []

    def handle_key_event(self, editor, event: QKeyEvent) -> bool:
        """Consume the event when Vim mode handled it (returns True)."""
        key = vim_key_from_event(event)
        if key is None:
            return False
        return self.handle_key(editor, key)

    def handle_key(self, editor, key: str) -> bool:
        """Feed ``key`` to the engine.  Returns True when consumed."""
        if self.state.mode == VimMode.INSERT:
            # In INSERT mode the engine only needs Esc; everything else is
            # ordinary typing that Scintilla performs natively.
            if key == "\x1b":
                self._run(editor, "", 0, key)
                return True
            return False
        if self.state.mode in (VimMode.VISUAL, VimMode.VISUAL_LINE):
            self._run(editor, editor.text(), editor.cursor_offset(), key)
            return True
        if self.state.pending_search:
            self._handle_search_key(editor, key)
            return True
        if key in ("/", "?"):
            # Starting a new search replaces any previous highlight.
            self.clear_highlight()
        self._run(editor, editor.text(), editor.cursor_offset(), key)
        return True

    def _run(self, editor, text: str, pos: int, key: str) -> None:
        res = handle_key(self.state, text, pos, key)
        self._apply(editor, res)

    # -- search highlight -------------------------------------------------
    def _search_prefix(self) -> str:
        return "?" if not self.state.search_forward else "/"

    def _update_highlight(self, editor, pattern: str) -> None:
        """Highlight every match of ``pattern`` on ``editor``."""
        self._search_matches = find_all_search(editor.text(), pattern)
        self._highlight_editor = editor
        self._highlight_pattern = pattern
        if hasattr(editor, "highlight_search"):
            editor.highlight_search(pattern)

    # -- search prompt ----------------------------------------------------
    def _handle_search_key(self, editor, key: str) -> None:
        if key == "\x1b":
            self.state.pending_search = False
            self._search_prompt = ""
            self.clear_highlight()
            self._report(VimResult(mode=VimMode.NORMAL, message="-- NORMAL --"))
            return
        if key in ("\r", "\n"):
            self.state.search = self._search_prompt
            self.state.pending_search = False
            prompt = self._search_prompt
            prefix = self._search_prefix()
            self._search_prompt = ""
            self._update_highlight(editor, prompt)
            pos = editor.cursor_offset()
            target = find_next_search(
                editor.text(), pos, prompt, self.state.search_forward
            )
            if target >= 0:
                editor.set_cursor_offset(target)
                self._report(
                    VimResult(
                        new_pos=target,
                        mode=VimMode.NORMAL,
                        message=prefix + prompt,
                    )
                )
            else:
                self._report(
                    VimResult(
                        new_pos=pos,
                        mode=VimMode.NORMAL,
                        message="E486: Pattern not found",
                    )
                )
            return
        if len(key) == 1 and key.isprintable():
            self._search_prompt += key
            self._update_highlight(editor, self._search_prompt)
            self._report(
                VimResult(
                    mode=VimMode.NORMAL, message=self._search_prefix() + self._search_prompt
                )
            )
            return
        # swallow everything else while typing a pattern.

    # -- apply a result ---------------------------------------------------
    def _apply(self, editor, res: VimResult) -> None:
        if res.action == "undo":
            editor.undo()
        elif res.action == "redo":
            editor.redo()
        elif res.action == "clear_highlight":
            self.clear_highlight(editor)
        elif res.action == "save":
            self._on_action("save")
        elif res.action == "quit":
            self._on_action("quit")
        elif res.action == "wq":
            self._on_action("wq")
        for edit in sorted(res.edits, key=lambda e: e.start, reverse=True):
            editor.apply_edit(edit.start, edit.end, edit.text)
        editor.set_cursor_offset(res.new_pos)
        if self._highlight_pattern and self._highlight_editor is editor:
            # Text changed under an active search: keep the match spans in sync.
            self._update_highlight(editor, self._highlight_pattern)
        self._report(res)

    def _report(self, res: VimResult) -> None:
        self._on_status(res.mode, res.message)
