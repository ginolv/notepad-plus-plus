"""Unit tests for T16: multi-language snippet management.

Covers the pure store (:mod:`npp.core.snippets`), the persistence shape
(``AppSettings.user_snippets``) and the three dialogs in
:mod:`npp.ui.dialogs.snippet_dialogs`.  Dialog tests construct the widgets
directly and never call ``exec()`` (which blocks offscreen).
"""
from __future__ import annotations

import pytest

from npp.core.settings import AppSettings
from npp.core.snippet import build_snippet
from npp.core.snippets import (
    BUILTIN_SNIPPET_LANGUAGES,
    DEFAULT_LANGUAGE,
    SnippetEntry,
    SnippetStore,
    new_snippet_id,
)
from npp.ui.dialogs.snippet_dialogs import (
    SnippetEditDialog,
    SnippetInsertDialog,
    SnippetManagerDialog,
)


# ------------------------------------------------------------ SnippetEntry
def test_snippet_entry_round_trip() -> None:
    entry = SnippetEntry(id="abc123", name="loop", body="for x in $1:\n    $0")
    data = entry.to_dict()
    assert data == {"id": "abc123", "name": "loop", "body": "for x in $1:\n    $0"}
    back = SnippetEntry.from_dict(data)
    assert back.id == "abc123"
    assert back.name == "loop"
    assert back.body == "for x in $1:\n    $0"


def test_snippet_entry_from_dict_fills_defaults() -> None:
    entry = SnippetEntry.from_dict({"name": "x", "body": "y"})
    assert entry.id
    assert entry.name == "x"
    assert entry.body == "y"
    # blank name / body fall back to safe defaults rather than crashing.
    entry = SnippetEntry.from_dict({})
    assert entry.id
    assert entry.name == "snippet"
    assert entry.body == ""


def test_new_snippet_id_is_short_and_unique() -> None:
    a = new_snippet_id()
    b = new_snippet_id()
    assert len(a) == 8
    assert a != b


# ------------------------------------------------------------ SnippetStore
def test_builtin_entries_are_per_language() -> None:
    store = SnippetStore()
    py = store.builtin_entries("python")
    assert [e.name for e in py] == BUILTIN_SNIPPET_LANGUAGES["python"]
    assert store.builtin_entries("javascript")[0].name == "log"
    # unknown language has no built-ins (but must not raise).
    assert store.builtin_entries("cobol") == []
    assert store.builtin_entries(DEFAULT_LANGUAGE) == []


def test_language_snippets_are_builtins_then_user() -> None:
    store = SnippetStore()
    store.add("python", "mine", "print($1)")
    names = [e.name for e in store.language_snippets("python")]
    assert names == [*BUILTIN_SNIPPET_LANGUAGES["python"], "mine"]


def test_add_edit_remove_round_trip() -> None:
    store = SnippetStore()
    entry = store.add("python", "greet", "print(${1:who})")
    assert entry.id
    assert store.entry(entry.id).name == "greet"

    store.edit("python", entry.id, name="hello", body="print('hi')")
    updated = store.entry(entry.id)
    assert updated.name == "hello"
    assert updated.body == "print('hi')"

    assert store.remove("python", entry.id) is True
    assert store.entry(entry.id) is None
    assert store.remove("python", entry.id) is False


def test_edit_unknown_entry_returns_none() -> None:
    store = SnippetStore()
    assert store.edit("python", "nope", name="x") is None


def test_builtins_are_read_only() -> None:
    store = SnippetStore()
    # A built-in id ("if") cannot be edited/removed because the store only
    # ever mutates ``user_snippets``.
    assert store.edit("python", "if", name="changed") is None
    assert store.remove("python", "if") is False
    assert [e.name for e in store.language_snippets("python")] == BUILTIN_SNIPPET_LANGUAGES["python"]


def test_entry_lookup_checks_user_then_builtin() -> None:
    store = SnippetStore()
    builtin = store.entry("if")
    assert builtin is not None
    assert builtin.body  # from BUILTIN_SNIPPETS
    assert store.entry("does-not-exist") is None


def test_languages_lists_only_user_languages() -> None:
    store = SnippetStore()
    assert store.languages() == []
    store.add("python", "a", "1")
    store.add("markdown", "b", "2")
    assert store.languages() == ["markdown", "python"]


def test_from_settings_and_to_dict_round_trip() -> None:
    data = {
        "python": [{"id": "p1", "name": "loop", "body": "for x in $1:\n    $0"}],
        "markdown": [{"id": "m1", "name": "code", "body": "`$1`"}],
    }
    store = SnippetStore.from_settings(data)
    assert store.languages() == ["markdown", "python"]
    assert store.to_dict() == data


def test_from_settings_tolerates_junk() -> None:
    data = {
        "python": [{"id": "p1", "name": "ok", "body": "x"}, "not-a-dict", None],
        "markdown": "not-a-list",
        "json": [{"name": "  ", "body": "blank name dropped"}],
    }
    store = SnippetStore.from_settings(data)
    # non-list values / non-dict entries are dropped; blank names fall back to
    # "snippet" rather than being silently discarded (that is the settings
    # layer's job via AppSettings._clean_snippets).
    assert store.languages() == ["json", "python"]
    assert [e.name for e in store.language_snippets("python")] == [
        *BUILTIN_SNIPPET_LANGUAGES["python"],
        "ok",
    ]
    assert [e.name for e in store.language_snippets("json")] == ["snippet"]


# ------------------------------------------------- AppSettings persistence
def test_settings_user_snippets_normalized() -> None:
    settings = AppSettings.from_dict(
        {
            "user_snippets": {
                "python": [
                    {"id": "a", "name": "one", "body": "1"},
                    {"id": "b", "name": "   ", "body": "blank"},   # dropped
                    "junk",                                        # dropped
                ],
                "markdown": "not-a-list",                          # dropped
            }
        }
    )
    assert settings.user_snippets == {
        "python": [{"id": "a", "name": "one", "body": "1"}]
    }


def test_settings_user_snippets_default_empty() -> None:
    assert AppSettings().user_snippets == {}


# ----------------------------------------------------- SnippetInsertDialog
def _insert_dialog(qtbot, entries=None):
    from npp.core.snippet import default_variables

    dlg = SnippetInsertDialog(
        entries=entries or [SnippetEntry(id="a", name="if", body="if ${1:c}:\n    $0")],
        variables=default_variables(),
        language_display="Python",
    )
    qtbot.addWidget(dlg)
    return dlg


def test_insert_dialog_lists_entries_and_previews(qtbot) -> None:
    dlg = _insert_dialog(qtbot)
    assert dlg.list.count() == 1
    entry = dlg.selected_entry()
    assert entry.name == "if"
    # preview expands ${1:default} to its default placeholder.
    assert dlg.preview_text(entry) == "if c:\n    "
    assert dlg.preview.toPlainText() == "if c:\n    "


def test_insert_dialog_empty_entries(qtbot) -> None:
    dlg = SnippetInsertDialog(entries=[], language_display="Cobol")
    qtbot.addWidget(dlg)
    assert dlg.list.count() == 0
    assert dlg.selected_entry() is None
    assert dlg.preview.toPlainText() == ""


def test_insert_dialog_select_row_updates_preview(qtbot) -> None:
    dlg = SnippetInsertDialog(
        entries=[
            SnippetEntry(id="a", name="one", body="1 $0"),
            SnippetEntry(id="b", name="two", body="2 $0"),
        ],
        language_display="Python",
    )
    qtbot.addWidget(dlg)
    assert dlg.selected_entry().name == "one"
    dlg.list.setCurrentRow(1)
    assert dlg.selected_entry().name == "two"
    assert dlg.preview.toPlainText() == "2 "


# ------------------------------------------------------- SnippetEditDialog
def test_edit_dialog_result_data(qtbot) -> None:
    dlg = SnippetEditDialog()
    qtbot.addWidget(dlg)
    dlg.name_edit.setText("my snippet")
    dlg.body_edit.setPlainText("print($1)")
    assert dlg.result_data() == ("my snippet", "print($1)")


def test_edit_dialog_blank_name_rejected(qtbot) -> None:
    dlg = SnippetEditDialog()
    qtbot.addWidget(dlg)
    dlg.name_edit.setText("   ")
    dlg.body_edit.setPlainText("x")
    assert dlg.result_data() is None


def test_edit_dialog_prefills_entry(qtbot) -> None:
    dlg = SnippetEditDialog(entry=SnippetEntry(id="a", name="loop", body="for $1"))
    qtbot.addWidget(dlg)
    assert dlg.name_edit.text() == "loop"
    assert dlg.body_edit.toPlainText() == "for $1"


# --------------------------------------------------- SnippetManagerDialog
def _manager(qtbot, store=None):
    dlg = SnippetManagerDialog(
        store=store or SnippetStore(),
        languages=["plain text", "python", "markdown"],
        current_language="python",
    )
    qtbot.addWidget(dlg)
    return dlg


def test_manager_language_combo_and_builtin_readonly(qtbot) -> None:
    dlg = _manager(qtbot)
    assert dlg.language() == "python"
    # Built-ins are listed but flagged read-only.
    entries = dlg.entries()
    assert [e.name for e in entries] == BUILTIN_SNIPPET_LANGUAGES["python"]
    assert dlg.is_builtin(entries[0]) is True
    dlg.list.setCurrentRow(0)
    assert dlg.edit_btn.isEnabled() is False
    assert dlg.delete_btn.isEnabled() is False


def test_manager_add_edit_delete_flow(qtbot) -> None:
    store = SnippetStore()
    dlg = _manager(qtbot, store)
    entry = dlg.add_snippet("mine", "print($1)")
    assert entry.name == "mine"
    assert entry.name in [e.name for e in dlg.entries()]
    # user snippet is editable / deletable.
    dlg.list.setCurrentRow(len(dlg.entries()) - 1)
    assert dlg.edit_btn.isEnabled() is True
    assert dlg.delete_btn.isEnabled() is True

    dlg.edit_snippet(entry.id, name="renamed", body="print('hi')")
    assert store.entry(entry.id).name == "renamed"
    assert store.entry(entry.id).body == "print('hi')"

    assert dlg.delete_snippet(entry.id) is True
    assert store.entry(entry.id) is None


def test_manager_switch_language_rebuilds_list(qtbot) -> None:
    dlg = _manager(qtbot)
    dlg.add_snippet("mine", "x")
    assert [e.name for e in dlg.entries()][-1] == "mine"
    dlg.lang_combo.setCurrentText("markdown")
    assert dlg.language() == "markdown"
    # markdown has no built-ins and no user snippet yet -> empty list.
    assert [e.name for e in dlg.entries()] == []


def test_manager_includes_store_languages(qtbot) -> None:
    store = SnippetStore()
    store.add("json", "j1", "{}")
    dlg = SnippetManagerDialog(
        store=store, languages=["python"], current_language="python"
    )
    qtbot.addWidget(dlg)
    langs = [dlg.lang_combo.itemText(i) for i in range(dlg.lang_combo.count())]
    assert "json" in langs


# ---------------------------------------------------- main-window wiring
def test_main_window_loads_store_from_settings() -> None:
    from npp.ui.main_window import MainWindow
    from npp.core.snippets import SnippetStore

    win = MainWindow()
    assert isinstance(win._snippet_store, SnippetStore)


def test_insert_snippet_language_scoped(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("x = 1\n")
    state.editor.setCursorPosition(1, 0)
    # plain-text tab has no built-ins -> nothing inserted.
    win._on_insert_snippet()
    assert state.editor.text() == "x = 1\n"

    state.language_id = "python"
    win._on_insert_snippet()
    assert "if condition:" in state.editor.text()
    assert state.dirty is True


def test_insert_user_snippet_by_entry(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    state.editor.setText("")
    state.language_id = "python"
    entry = win._snippet_store.add("python", "greet", "print('hi')\n$0")
    win._insert_snippet(state, entry)
    assert "print('hi')" in state.editor.text()
    assert state.dirty is True


def test_manager_changes_survive_a_relaunch(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    dlg = win._on_snippet_manager()  # headless: built, no exec(), persisted
    assert isinstance(dlg, SnippetManagerDialog)
    dlg.lang_combo.setCurrentText("python")
    dlg.add_snippet("mine", "print($1)")
    win._persist_snippets()

    fresh = MainWindow()
    qtbot.addWidget(fresh)
    names = [e.name for e in fresh._snippet_store.language_snippets("python")]
    assert names == [*BUILTIN_SNIPPET_LANGUAGES["python"], "mine"]
    assert fresh._settings.user_snippets["python"][-1]["name"] == "mine"
