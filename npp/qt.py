"""Qt binding compatibility layer.

ALL Qt imports in this project MUST go through this module. This isolates the
binding choice (PyQt6 <-> PySide6) to a single file.

Currently locked to **PyQt6** because QScintilla ships prebuilt wheels only for
PyQt6 (PySide6 has no QScintilla wheel on PyPI -- verified 2026-12-25).

To switch to PySide6 later, replace the imports below with the PySide6
equivalents and reconcile scoped-enum / signal differences here.
"""

# Namespace re-exports (so `qt.QtCore.Qt.AlignmentFlag.AlignLeft` works).
from PyQt6 import QtCore, QtGui, QtWidgets, QtNetwork  # noqa: F401
from PyQt6 import Qsci  # noqa: F401

# Flat re-exports so `from npp.qt import QMainWindow, Qt, ...` works.
from PyQt6.QtCore import *  # noqa: F401,F403
from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot, QObject, QTimer  # noqa: F401
from PyQt6.QtGui import *  # noqa: F401,F403
from PyQt6.QtGui import QAction, QKeySequence, QFont, QColor, QIcon  # noqa: F401
from PyQt6.QtWidgets import *  # noqa: F401,F403
from PyQt6.QtWidgets import (  # noqa: F401
    QApplication,
    QMainWindow,
    QWidget,
    QTabWidget,
    QSplitter,
    QMenu,
    QStatusBar,
    QLabel,
    QDockWidget,
    QFileDialog,
    QMessageBox,
)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket  # noqa: F401
from PyQt6.Qsci import *  # noqa: F401,F403
