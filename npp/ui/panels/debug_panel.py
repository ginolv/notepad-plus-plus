"""Debug panel dialog (M8).

Python port of the C++ ``OnDebugOpenPanel`` (``ui/qt/MainWindow.cpp``): an
executable picker with Start/Stop/Refresh, the breakpoint list, watch-expression
management and a read-only variables / watch-values readout.

The panel never runs a modal event loop on its own -- the window decides whether
to ``exec()`` it.  It talks to the rest of the app through injected callbacks so
it can be driven headlessly in tests:

* ``start_cb(executable) -> (ok, message)`` -- start a debug session.
* ``stop_cb()`` -- interrupt / stop the current session.
* ``browse_cb() -> str`` -- pick an executable (defaults to a file dialog).
"""
from __future__ import annotations

from pathlib import Path

from npp.core.debug_model import BreakpointStore, add_unique, remove_value
from npp.qt import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)


def _basename(path: str) -> str:
    return Path(path).name or path


class DebugPanel(QDialog):
    """The debug panel (baseline) dialog."""

    def __init__(
        self,
        parent=None,
        *,
        session=None,
        breakpoints: BreakpointStore | None = None,
        watch: list[str] | None = None,
        executable: str = "",
        start_cb=None,
        stop_cb=None,
        browse_cb=None,
    ) -> None:
        super().__init__(parent)
        self._session = session
        self._breakpoints = breakpoints or BreakpointStore()
        self._watch = watch if watch is not None else []
        self._start_cb = start_cb
        self._stop_cb = stop_cb
        self._browse_cb = browse_cb or self._default_browse
        self._executable = executable

        self.setWindowTitle("Debug Panel")
        self.resize(880, 680)
        self._build()
        self.refresh_breakpoints()
        self.refresh_watch_list()
        self.refresh_values()

    # -- UI construction ------------------------------------------------------
    def _build(self) -> None:
        layout = QVBoxLayout(self)

        path_layout = QHBoxLayout()
        self._path_edit = QLineEdit(self)
        self._path_edit.setText(self._executable)
        browse_button = QPushButton("Browse...", self)
        self._start_button = QPushButton("Start", self)
        self._stop_button = QPushButton("Stop", self)
        refresh_button = QPushButton("Refresh", self)
        path_layout.addWidget(self._path_edit, 1)
        path_layout.addWidget(browse_button)
        path_layout.addWidget(self._start_button)
        path_layout.addWidget(self._stop_button)
        path_layout.addWidget(refresh_button)
        layout.addLayout(path_layout)

        layout.addWidget(QLabel("Breakpoints", self))
        self._breakpoint_list = QListWidget(self)
        layout.addWidget(self._breakpoint_list, 1)

        watch_layout = QHBoxLayout()
        self._watch_edit = QLineEdit(self)
        self._watch_edit.setPlaceholderText("Watch expression")
        add_button = QPushButton("Add Watch", self)
        remove_button = QPushButton("Remove Selected", self)
        watch_layout.addWidget(self._watch_edit, 1)
        watch_layout.addWidget(add_button)
        watch_layout.addWidget(remove_button)
        layout.addLayout(watch_layout)

        self._watch_list = QListWidget(self)
        self._watch_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self._watch_list, 1)

        layout.addWidget(QLabel("Variables", self))
        self._variables_text = QTextEdit(self)
        self._variables_text.setReadOnly(True)
        self._variables_text.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self._variables_text.setMinimumHeight(110)
        layout.addWidget(self._variables_text)

        layout.addWidget(QLabel("Watch Values", self))
        self._watch_values_text = QTextEdit(self)
        self._watch_values_text.setReadOnly(True)
        self._watch_values_text.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self._watch_values_text.setMinimumHeight(110)
        layout.addWidget(self._watch_values_text)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        browse_button.clicked.connect(self._on_browse)
        self._start_button.clicked.connect(self._on_start)
        self._stop_button.clicked.connect(self._on_stop)
        refresh_button.clicked.connect(self.refresh_values)
        add_button.clicked.connect(self._on_add_watch)
        remove_button.clicked.connect(self._on_remove_watch)

    # -- public refresh API ---------------------------------------------------
    def executable(self) -> str:
        return self._path_edit.text().strip()

    def set_executable(self, path: str) -> None:
        self._executable = path
        self._path_edit.setText(path)

    def refresh_breakpoints(self) -> None:
        self._breakpoint_list.clear()
        for path, line in self._breakpoints.all():
            display = _basename(path) if path else "<unsaved>"
            item = QListWidgetItem(f"{display}:{line}")
            if path:
                item.setToolTip(path)
            self._breakpoint_list.addItem(item)

    def refresh_watch_list(self) -> None:
        self._watch_list.clear()
        for expression in self._watch:
            self._watch_list.addItem(expression)

    def refresh_values(self) -> None:
        """Re-read frame variables and every watch expression."""
        variables = self._session.list_variables() if self._session is not None else []
        self._variables_text.setPlainText(
            "\n".join(f"{name} = {value}" for name, value in variables)
        )

        lines = []
        for expression in self._watch:
            if self._session is None:
                value = "<unavailable>"
            else:
                _, value = self._session.evaluate(expression)
            lines.append(f"{expression} = {value}")
        self._watch_values_text.setPlainText("\n".join(lines))

    # -- actions --------------------------------------------------------------
    def _on_browse(self) -> None:
        selected = self._browse_cb()
        if selected:
            self.set_executable(selected)

    def _on_start(self) -> None:
        path = self.executable()
        if not path:
            return
        if self._start_cb is None:
            return
        ok, _ = self._start_cb(path)
        if ok:
            self.refresh_breakpoints()
            self.refresh_values()

    def _on_stop(self) -> None:
        if self._stop_cb is not None:
            self._stop_cb()
        self.refresh_values()

    def _on_add_watch(self) -> None:
        expression = self._watch_edit.text().strip()
        if add_unique(self._watch, expression):
            self._watch_edit.clear()
            self.refresh_watch_list()
            self.refresh_values()

    def _on_remove_watch(self) -> None:
        item = self._watch_list.currentItem()
        if item is None:
            return
        if remove_value(self._watch, item.text()):
            self.refresh_watch_list()
            self.refresh_values()

    def _default_browse(self) -> str:
        initial = self.executable() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Select Executable to Debug", initial)
        return path
