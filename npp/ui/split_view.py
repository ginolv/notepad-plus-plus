"""Split editor pane (UI layer).

Both panes of a split display the *same* Scintilla document, so edits in one
pane appear in the other instantly -- the same behaviour as the C++
``_splitEditor``.  The view (caret and scroll) is kept in sync explicitly:

* on tab switch or pane creation (:func:`share_and_sync`);
* on caret movement (:func:`sync_cursor`).
"""
from __future__ import annotations

from .editor import Editor
from .minimap import share_document


def create_split_editor(parent: "object | None" = None) -> Editor:
    """Build the companion pane (themed later, hidden until split mode is on)."""
    split = Editor(parent)
    split.hide()
    return split


def share_and_sync(main: Editor, split: Editor) -> bool:
    """Point ``split`` at the main editor's document and mirror its viewport."""
    if not share_document(split, main):
        return False
    sync_cursor(split, main)
    return True


def sync_cursor(split: Editor, main: Editor) -> None:
    """Copy the caret position and top visible line from ``main`` to ``split``."""
    from npp.qt import QsciScintilla

    split.SendScintilla(QsciScintilla.SCI_GOTOPOS, main.SendScintilla(
        QsciScintilla.SCI_GETCURRENTPOS
    ))
    split.SendScintilla(
        QsciScintilla.SCI_SETFIRSTVISIBLELINE,
        main.SendScintilla(QsciScintilla.SCI_GETFIRSTVISIBLELINE),
    )


def scroll_line(split: Editor, line: int) -> None:
    """Scroll ``split`` so that ``line`` is the top visible line."""
    from npp.qt import QsciScintilla

    split.SendScintilla(QsciScintilla.SCI_SETFIRSTVISIBLELINE, line)