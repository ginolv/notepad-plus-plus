"""Snippet dialogs (UI layer).

T16: two dialogs around :class:`~npp.core.snippets.SnippetStore`.

* :class:`SnippetInsertDialog` -- pick a snippet for the active tab's language,
  preview it, and insert it.  Built-ins are shown read-only (greyed).
* :class:`SnippetEditDialog` -- small name/body editor used for both "Add" and
  "Edit" in the manager.
* :class:`SnippetManagerDialog` -- add / edit / delete the user's own snippets
  per language (built-ins stay read-only).

All three are ordinary ``QDialog`` subclasses that tests construct directly
(never calling ``exec()``), mirroring the headless-friendly pattern used by
``token_color`` / ``symbols``.
"""
from __future__ import annotations

from npp.qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    Qt,
)

from ...core.snippet import build_snippet, default_variables
from ...core.snippets import SnippetEntry, SnippetStore


class SnippetInsertDialog(QDialog):
    """Pick a snippet (built-in or user) and preview its expanded body."""

    def __init__(
        self,
        parent=None,
        entries: list[SnippetEntry] | None = None,
        variables: dict[str, str] | None = None,
        language_display: str = "Normal text",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Insert Snippet - {language_display}")
        self._entries = list(entries or [])
        self._variables = variables or default_variables()

        layout = QVBoxLayout(self)
        self.list = QListWidget()
        for entry in self._entries:
            item = QListWidgetItem(entry.name)
            item.setData(Qt.ItemDataRole.UserRole, entry.id)
            self.list.addItem(item)
        layout.addWidget(self.list)

        layout.addWidget(QLabel("Preview:"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(120)
        layout.addWidget(self.preview)

        buttons = QDialogButtonBox()
        self.insert_btn = buttons.addButton(
            "Insert", QDialogButtonBox.ButtonRole.AcceptRole
        )
        buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)

        self.list.currentRowChanged.connect(self._refresh_preview)
        self.insert_btn.clicked.connect(self.accept)
        if self._entries:
            self.list.setCurrentRow(0)
            self._refresh_preview()

    # -- helpers ---------------------------------------------------------
    def preview_text(self, entry: SnippetEntry) -> str:
        """The tab-stop-expanded body (placeholders replaced, markers kept)."""
        return build_snippet(entry.body, self._variables).text

    def selected_entry(self) -> SnippetEntry | None:
        row = self.list.currentRow()
        if 0 <= row < len(self._entries):
            return self._entries[row]
        return None

    def _refresh_preview(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            self.preview.setPlainText("")
            return
        self.preview.setPlainText(self.preview_text(entry))


class SnippetEditDialog(QDialog):
    """Name + body editor for a user snippet (used by Add / Edit)."""

    def __init__(self, parent=None, entry: SnippetEntry | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Snippet" if entry else "New Snippet")
        self._entry = entry

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(entry.name if entry else "")
        self.name_edit.setPlaceholderText("snippet name (shown in the list)")
        form.addRow("Name:", self.name_edit)
        self.body_edit = QPlainTextEdit()
        self.body_edit.setPlaceholderText("Body (supports $1/${1:default}/$0 and ${VAR}).")
        if entry:
            self.body_edit.setPlainText(entry.body)
        self.body_edit.setMinimumHeight(140)
        form.addRow("Body:", self.body_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox()
        ok = buttons.addButton("Save", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)
        ok.clicked.connect(self.accept)

    # -- helpers ---------------------------------------------------------
    def result_data(self) -> tuple[str, str] | None:
        """(name, body) when valid, else ``None`` (blank name rejected)."""
        name = self.name_edit.text().strip()
        if not name:
            return None
        return name, self.body_edit.toPlainText()


class SnippetManagerDialog(QDialog):
    """Manage the user's own snippets, per language.

    Built-in snippets for the selected language are shown read-only (no
    Edit / Delete).  All mutations go straight to the supplied ``store``; the
    owner (main window) persists it via :meth:`store_to_settings`.
    """

    def __init__(
        self,
        parent=None,
        store: SnippetStore | None = None,
        languages: list[str] | None = None,
        current_language: str = "plain text",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Snippet Manager")
        self._store = store or SnippetStore()
        self._languages = list(languages or ["plain text"])
        if current_language not in self._languages:
            self._languages.insert(0, current_language)
        for lang in self._store.languages():
            if lang not in self._languages:
                self._languages.append(lang)

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Language:"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(self._languages)
        idx = self.lang_combo.findText(current_language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        top.addWidget(self.lang_combo, 1)
        layout.addLayout(top)

        self.list = QListWidget()
        layout.addWidget(self.list)

        row = QHBoxLayout()
        self.add_btn = QPushButton("Add...")
        self.edit_btn = QPushButton("Edit...")
        self.delete_btn = QPushButton("Delete")
        row.addWidget(self.add_btn)
        row.addWidget(self.edit_btn)
        row.addWidget(self.delete_btn)
        row.addStretch(1)
        layout.addLayout(row)

        buttons = QDialogButtonBox()
        buttons.addButton("Done", QDialogButtonBox.ButtonRole.AcceptRole)
        layout.addWidget(buttons)

        self.lang_combo.currentTextChanged.connect(self._on_language_changed)
        self.list.currentRowChanged.connect(self._on_selection_changed)
        self.add_btn.clicked.connect(self._on_add)
        self.edit_btn.clicked.connect(self._on_edit)
        self.delete_btn.clicked.connect(self._on_delete)

        self.refresh()

    # -- queries ---------------------------------------------------------
    def language(self) -> str:
        return self.lang_combo.currentText()

    def entries(self) -> list[SnippetEntry]:
        return self._store.language_snippets(self.language())

    def _builtin_ids(self) -> set[str]:
        return {e.id for e in self._store.builtin_entries(self.language())}

    def selected_entry(self) -> SnippetEntry | None:
        entries = self.entries()
        row = self.list.currentRow()
        if 0 <= row < len(entries):
            return entries[row]
        return None

    def is_builtin(self, entry: SnippetEntry | None) -> bool:
        return entry is not None and entry.id in self._builtin_ids()

    # -- population ------------------------------------------------------
    def refresh(self) -> None:
        self.list.clear()
        entries = self.entries()
        for entry in entries:
            builtin = entry.id in self._builtin_ids()
            label = f"{entry.name}" + ("   [built-in]" if builtin else "")
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry.id)
            if builtin:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.list.addItem(item)
        self._on_selection_changed(self.list.currentRow())

    def _on_language_changed(self, _text: str) -> None:
        self.refresh()

    def _on_selection_changed(self, _row: int) -> None:
        entry = self.selected_entry()
        builtin = self.is_builtin(entry)
        self.edit_btn.setEnabled(not builtin and entry is not None)
        self.delete_btn.setEnabled(not builtin and entry is not None)

    # -- mutations -------------------------------------------------------
    # The dialog-driven handlers delegate to these public helpers so tests can
    # exercise the manager's mutation flow without ever calling ``exec()``
    # (which blocks under the offscreen platform).
    def add_snippet(self, name: str, body: str) -> SnippetEntry:
        entry = self._store.add(self.language(), name, body)
        self.refresh()
        return entry

    def edit_snippet(
        self, entry_id: str, name: str, body: str
    ) -> SnippetEntry | None:
        entry = self._store.edit(self.language(), entry_id, name=name, body=body)
        self.refresh()
        return entry

    def delete_snippet(self, entry_id: str) -> bool:
        removed = self._store.remove(self.language(), entry_id)
        self.refresh()
        return removed

    def _on_add(self) -> None:
        dlg = SnippetEditDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.result_data()
        if data is None:
            return
        name, body = data
        self.add_snippet(name, body)

    def _on_edit(self) -> None:
        entry = self.selected_entry()
        if entry is None or self.is_builtin(entry):
            return
        dlg = SnippetEditDialog(self, entry=entry)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.result_data()
        if data is None:
            return
        name, body = data
        self.edit_snippet(entry.id, name, body)

    def _on_delete(self) -> None:
        entry = self.selected_entry()
        if entry is None or self.is_builtin(entry):
            return
        self.delete_snippet(entry.id)
