"""Main application window.

Port of the C++ `MainWindow` (ui/qt) core editor workflow for M0-M5:
tabs, open/save/new/save-as/close, dirty markers, encoding detection &
conversion, EOL modes, line numbers, status bar, session restore, search,
formatting, M3 language intelligence (auto language detection, folding
modes, snippet insertion, token highlighting, theme skins), M4 language
services (diagnostics panel, completion, hover, go-to-definition,
find-references, document symbols, rename, quick fixes) and M5 platform &
extensions (file browser, Git integration, Python extension host, command
palette, multi-cursor).
"""
from __future__ import annotations

import datetime
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from npp.platform import create_services
from npp.platform.interfaces import PathScope, PlatformServices
from npp.qt import (
    QAbstractButton,
    QAction,
    QActionGroup,
    QApplication,
    QBrush,
    QColor,
    QColorDialog,
    QDialog,
    QDockWidget,
    QEvent,
    QFileDialog,
    QHBoxLayout,
    QIcon,
    QInputDialog,
    QKeySequence,
    QLabel,
    QLineEdit,
    QMenuBar,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPoint,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QStyle,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTimer,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    Qt,
    QsciScintilla,
    pyqtSignal,
)

from ..core.encoding import (
    ENCODING_CHOICES,
    TextEncoding,
    EolMode,
    detect_and_decode,
    detect_dominant_eol,
    encode_for_write,
    encoding_bom,
    encoding_label,
    eol_str,
    normalize_eol,
)
from ..core.commandpalette import Command
from ..core.crash_journal import (
    CrashJournal,
    CrashTab,
    clear_journal as clear_crash_journal,
    load_journal as load_crash_journal,
    save_journal as save_crash_journal,
)
from ..core.debug_model import BreakpointStore
from ..core.debug_protocol import parse_breakpoint_hit, parse_stop_reason
from ..core.diag_bundle import BundleContext, export_bundle
from ..core.filesearch import FileMatch, find_in_files, replace_in_files
from ..core.fonts import DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE, EditorFont
from ..core.highlight import (
    DEFAULT_LINE_LABEL_COLOR,
    DEFAULT_MARKER_PEN_ALPHA,
    DEFAULT_MARKER_PEN_COLOR,
    MARKER_COLOR_PRESETS,
    color_to_hex,
    normalize_color,
)
from ..core.langgroup import group_items_by_first_letter
from ..core.languagedetect import detect as detect_language
from ..core.languagedetect import set_extension_overrides as _set_extension_overrides
from ..core.largefile import (
    describe as describe_file_size,
    file_size as file_size_bytes,
    suspend_features as suspend_features_for,
)
from ..core.lsp import apply_edits, identifier_at, path_to_uri
# KB261227 phase 3: resolve_project_root no longer used by the file
# browser -- the active document's own folder is the default root.
from ..core.search import SearchOptions, current_match_index, find_all, match_from
from ..core.texttools import (
    EOL_CR,
    EOL_CRLF,
    EOL_LF,
    base64_decode,
    base64_encode,
    eol_convert,
    file_digest,
    format_datetime,
    md5_hex,
    random_token,
    sha1_hex,
    sha256_hex,
    sha512_hex,
    space_to_tab,
    tab_to_space,
    trim_leading,
    trim_trailing,
    url_decode,
    url_encode,
)
from ..core import braces, coledit, lineops, textcase
from ..core.macro import MacroRecorder
from ..core.changehistory import ChangeHistory
from ..core.udl import UdlDefinition, clean_udl_defs, make_udl_id
from ..core.recent import add_recent, remove_recent
from ..core.cryptotools import (
    aes_available as crypto_aes_available,
    aes_decrypt as crypto_aes_decrypt,
    aes_encrypt as crypto_aes_encrypt,
    hex_decode as crypto_hex_decode,
    hex_encode as crypto_hex_encode,
    rot13 as crypto_rot13,
    xor_cipher as crypto_xor_cipher,
)
from ..core.settings import (
    CHANNEL_STABLE,
    SPLIT_HORIZONTAL,
    SPLIT_NONE,
    SPLIT_VERTICAL,
    TITLEBAR_PATH,
    UI_CLASSIC,
    UI_RIBBON,
    AppSettings,
    WORKSPACE_PRESETS,
    apply_workspace_preset,
    effective_indent_width,
    normalize_update_channel,
    normalize_ui_mode,
    split_mode_label,
    update_channel_label,
)
from ..core.folders import open_in_file_manager
from ..core.shortcuts import resolve as resolve_shortcut
from ..core.snippet import build_snippet, default_variables
from ..core.snippets import SnippetEntry, SnippetStore
from ..core.style_config import builtin_language_style_defaults
from ..core.theme import Theme, builtin_theme_names, light_theme
from ..core.theme_store import ThemeStore
from ..core.updater import (
    UpdateError,
    check_update,
    default_manifest_path,
    format_report,
    load_manifest,
)
from ..services.debugger import GdbMiSession
from ..services.extension_host import ExtensionHost
from ..services.formatter import LanguageAwareFormatter
from ..services.git_service import GitService
from ..services.lsp_client import LanguageServerManager
from .dialogs.command_palette import CommandPaletteDialog
from .dialogs.column_editor import ColumnEditorDialog
from .dialogs.find_in_files import FindInFilesDialog
from .dialogs.find_replace import FindReplaceDialog
from .dialogs.quickfix import QuickFixDialog
from .dialogs.symbols import SymbolsDialog
from .dialogs.snippet_dialogs import (
    SnippetInsertDialog,
    SnippetManagerDialog,
)
from .dialogs.style_config import StyleConfiguratorDialog
from .dialogs.udl import UdlDialog
from .dialogs.token_color import choose_highlight_color
from .editor import Editor, LexerRegistry
from ..core.vimmode import VimState
from .vimbridge import VimBridge, VimMode
from .file_browser import FileBrowserPanel
from .folding import (
    FoldMode,
    enable_folding,
    fold_all,
    recompute_indent_folds,
    set_fold_lines,
    unfold_all,
)
from .minimap import (
    clear_viewport as clear_minimap_viewport,
    create_minimap_editor,
    share_document as minimap_share_document,
    update_viewport as update_minimap_viewport,
)
from .onboarding import FirstRunDialog
from .panels.debug_panel import DebugPanel
from .panels.outline_panel import OutlinePanel
from .preferences_dialog import PreferencesDialog
from .theme_editor import ThemeEditorDialog
from .udl_lexer import UdlLexer
from .split_view import (
    create_split_editor,
    share_and_sync as split_share_and_sync,
    sync_cursor as split_sync_cursor,
)
from .tokenhighlights import (
    TokenHighlightStore,
    apply_highlights,
    random_highlight_color,
    token_at_cursor,
)
from .markerhighlights import (
    MarkerTextStore,
    apply_marker_text_highlights,
    paragraph_range,
    selection_range,
    word_range_at_cursor,
)
from ..core.llm_config import LLMStore, builtin_rule_names
from ..core.llm_client import LLMError
from ..core.llm_failover import run_with_failover
from .llm_worker import LLMWorker

APP_NAME = "notepad-plus-plus"


def _app_version() -> str:
    from .. import __version__

    return __version__


@dataclass
class EditorState:
    editor: Editor
    path: str | None = None
    dirty: bool = False
    encoding: TextEncoding = TextEncoding.UTF8
    bom: bytes = b""
    eol_mode: EolMode = EolMode.CRLF
    lexer_name: str = "Normal text"
    language_id: str = "plain text"
    highlight_store: TokenHighlightStore = field(default_factory=TokenHighlightStore)
    completion_items: list = field(default_factory=list)
    #: P1-4: bounded snapshot history for prev/next change navigation.
    change_history: ChangeHistory = field(default_factory=ChangeHistory)
    #: text-range marker highlights (word / selection / paragraph).
    marker_text: MarkerTextStore = field(default_factory=MarkerTextStore)


def _theme_display_name(theme_id: str) -> str:
    """Back-compat helper: human-friendly name for a shipped theme id."""
    return builtin_theme_names().get(theme_id, theme_id.title())


#: zoom bounds for the View > Zoom actions (Scintilla supports -10..+60).
EDITOR_ZOOM_MIN = -10
EDITOR_ZOOM_MAX = 40

#: On Linux Qt cannot repaint the OS-drawn native caption, so a dark skin
#: leaves a light title bar.  Windows/macOS repaint the native title bar from
#: the OS dark-mode setting, so the custom frameless bar is only used on Linux.
_USE_CUSTOM_TITLE_BAR = sys.platform.startswith("linux")


class _TitleBarButton(QAbstractButton):
    """Themed min/max/close glyph button for the custom title bar.

    Drawn by hand (instead of ``QStyle`` standard pixmaps) so the glyph colour
    tracks the active skin -- ``SP_TitleBar*`` icons are monochrome and do not
    adapt to a dark caption.
    """

    KIND_MIN, KIND_MAX, KIND_CLOSE = range(3)

    def __init__(self, kind: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self._close = kind == self.KIND_CLOSE
        self._glyph = QColor(0x1A, 0x1A, 0x1A)
        self._bg = QColor(0, 0, 0, 0)
        self._hover_bg = QColor(0, 0, 0, 0)
        self._pressed_bg = QColor(0, 0, 0, 0)
        self._hover = False
        self._down = False
        self._restore = False
        self.setFixedSize(46, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_restore(self, restore: bool) -> None:
        self._restore = restore
        self.update()

    def set_colors(
        self,
        glyph: QColor,
        hover_bg: QColor,
        pressed_bg: QColor,
        close_hover_bg: QColor | None = None,
    ) -> None:
        self._glyph = QColor(glyph)
        self._hover_bg = QColor(hover_bg)
        self._pressed_bg = QColor(pressed_bg)
        if self._close and close_hover_bg is not None:
            self._hover_bg = QColor(close_hover_bg)
        self.update()

    # ------------------------------------------------------------- events
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._down = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._down = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._down:
            self._down = False
            self.update()
            self.click()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        if self._down:
            painter.fillRect(self.rect(), self._pressed_bg)
        elif self._hover:
            painter.fillRect(self.rect(), self._hover_bg)
        pen = QPen(self._glyph, 1.6)
        painter.setPen(pen)
        w, h = self.width(), self.height()
        size = 10
        x0 = (w - size) // 2
        y0 = (h - size) // 2
        if self._kind == self.KIND_MIN:
            painter.drawLine(x0, y0 + size - 2, x0 + size, y0 + size - 2)
        elif self._kind == self.KIND_MAX:
            if self._restore:
                # two overlapping squares (restore glyph)
                painter.drawRect(x0, y0 + 3, size - 3, size - 3)
                painter.drawRect(x0 + 3, y0, size - 3, size - 3)
            else:
                painter.drawRect(x0, y0, size, size)
        else:  # close: an X
            painter.drawLine(x0, y0, x0 + size, y0 + size)
            painter.drawLine(x0 + size, y0, x0, y0 + size)
        painter.end()


class _TitleBar(QWidget):
    """Custom-drawn, theme-aware window title bar.

    Qt cannot repaint the OS-native caption, so a dark editor skin leaves a
    light title bar that looks out of place.  The only portable fix is to drop
    the native frame (``FramelessWindowHint``) and draw our own bar -- with
    min/max/close buttons, drag-to-move and a title label -- coloured from the
    active theme.  The owning window connects the three signals below.
    """

    HEIGHT = 30

    minimize_requested = pyqtSignal()
    maximize_requested = pyqtSignal()
    close_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self._title = ""
        self._bg = QColor(0xF3, 0xF3, 0xF3)
        self._fg = QColor(0x1A, 0x1A, 0x1A)
        self._accent = QColor(0x00, 0x5F, 0xB8)
        self._drag_offset: QPoint | None = None
        self._press_pos = QPoint()
        self._system_move_started = False
        self._build_buttons()

    def _build_buttons(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addStretch(1)
        self._min_btn = self._make_button(_TitleBarButton.KIND_MIN)
        self._max_btn = self._make_button(_TitleBarButton.KIND_MAX)
        self._close_btn = self._make_button(_TitleBarButton.KIND_CLOSE)
        self._min_btn.clicked.connect(self.minimize_requested.emit)
        self._max_btn.clicked.connect(self.maximize_requested.emit)
        self._close_btn.clicked.connect(self.close_requested.emit)
        layout.addWidget(self._min_btn)
        layout.addWidget(self._max_btn)
        layout.addWidget(self._close_btn)

    def _make_button(self, kind: int) -> _TitleBarButton:
        btn = _TitleBarButton(kind, self)
        self._theme_button(btn)
        return btn

    def _theme_button(self, btn: _TitleBarButton) -> None:
        def _mix(t: float) -> QColor:
            return QColor(
                int(self._bg.red() + (self._fg.red() - self._bg.red()) * t),
                int(self._bg.green() + (self._fg.green() - self._bg.green()) * t),
                int(self._bg.blue() + (self._fg.blue() - self._bg.blue()) * t),
            )

        btn.set_colors(
            glyph=self._fg,
            hover_bg=_mix(0.10),
            pressed_bg=_mix(0.20),
            close_hover_bg=QColor(0xE8, 0x11, 0x23),
        )

    # ------------------------------------------------------------- theme
    def set_theme(self, window_bg: int, window_fg: int, accent: int) -> None:
        self._bg = QColor(window_bg)
        self._fg = QColor(window_fg)
        self._accent = QColor(accent)
        for btn in (self._min_btn, self._max_btn, self._close_btn):
            self._theme_button(btn)
        self.update()

    def set_title(self, text: str) -> None:
        self._title = text
        self.setToolTip(text)
        self.update()

    def set_maximized(self, maximized: bool) -> None:
        self._max_btn.set_restore(maximized)

    # -------------------------------------------------------------- paint
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._bg)
        painter.setPen(self._fg)
        font = painter.font()
        font.setPointSizeF(9.5)
        painter.setFont(font)
        text_rect = self.rect().adjusted(12, 0, -120, 0)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self._title,
        )
        painter.end()

    # ------------------------------------------------------------- drag
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_offset = (
                event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            )
            self._system_move_started = False
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._system_move_started:
            # The WM owns the move loop; nothing for us to do here.
            return
        if self._drag_offset is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        # Only start dragging after a small threshold so a double-click (two
        # quick clicks with no movement) toggles maximize/restore instead of
        # being treated as a drag.
        if (event.globalPosition().toPoint() - self._press_pos).manhattanLength() < 4:
            return
        # Ask the WM to run an OS-native window move (the same gesture a native
        # title bar triggers).  This is the reliable way to drag a frameless
        # window: plain ``move()`` on every mouse-move is janky and is outright
        # ignored by some window managers.  ``startSystemMove`` also
        # un-maximizes first and handles multi-monitor DPI.
        handle = self.window().windowHandle()
        if handle is not None and hasattr(handle, "startSystemMove"):
            if handle.startSystemMove():
                self._system_move_started = True
                self._drag_offset = None
                event.accept()
                return
        # Fallback (offscreen / WM refuses the protocol): manual move.
        self.window().move(event.globalPosition().toPoint() - self._drag_offset)
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        # Native title bars toggle maximize/restore on double-click; mirror
        # that on the frameless custom bar (buttons are separate widgets so a
        # double-click on them never reaches here).
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self._system_move_started = False
            self.maximize_requested.emit()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        self._system_move_started = False


class MainWindow(QMainWindow):
    """Top-level window hosting the tabbed editor area."""

    def __init__(self, services: PlatformServices | None = None) -> None:
        super().__init__()
        # The menu bar is mounted either as QMainWindow's own bar (Windows /
        # macOS) or as an independent bar stacked under the custom title bar
        # (Linux, frameless).  ``menuBar()`` is overridden to always return
        # the mounted bar, so this baseline keeps the override safe.
        self._menubar = super().menuBar()
        self._title_bar: _TitleBar | None = None
        self.services = services or create_services(APP_NAME)
        self._tabs: QTabWidget = QTabWidget()
        self._states: list[EditorState] = []
        self._find_needle = ""
        # Drag & drop: dropping external files onto the window opens them.
        self.setAcceptDrops(True)
        self._find_opts = SearchOptions()
        self._status_labels: dict[str, QLabel] = {}
        self._formatter = LanguageAwareFormatter(self.services.process)
        self._results_list: QListWidget | None = None
        self._results_dock = None
        self._find_dialog: FindReplaceDialog | None = None

        # M3 language intelligence state.
        self._theme: Theme = light_theme()
        self._fold_mode = FoldMode.SYNTAX
        self._language_group: QActionGroup | None = None
        self._language_actions: dict[str, QAction] = {}
        # T12: first-letter grouping of the Language menu (letter -> language ids).
        self._language_groups: dict[str, list[str]] = {}
        self._language_submenus: dict[str, QMenu] = {}
        self._fold_group: QActionGroup | None = None
        self._theme_group: QActionGroup | None = None

        # M4 language services state.
        self._manager = LanguageServerManager()
        self._diagnostics_list: QListWidget | None = None
        self._diagnostics_dock = None
        self._symbols_dialog: SymbolsDialog | None = None
        self._quickfix_dialog: QuickFixDialog | None = None
        self._diag_timer = QTimer(self)
        self._diag_timer.setSingleShot(True)
        self._diag_timer.setInterval(400)
        self._diag_timer.timeout.connect(self._refresh_diagnostics)
        # T19: outline panel (debounced refresh on edit, like diagnostics).
        self._outline_panel: OutlinePanel | None = None
        self._outline_dock = None
        self._outline_action: QAction | None = None
        self._outline_timer = QTimer(self)
        self._outline_timer.setSingleShot(True)
        self._outline_timer.setInterval(400)
        self._outline_timer.timeout.connect(self._refresh_outline)

        # M5 platform & extensions state.
        self._file_browser: FileBrowserPanel | None = None
        self._file_browser_dock = None
        self._command_palette: CommandPaletteDialog | None = None
        self._git = GitService(run=self._git_run)
        self._extensions_dir = self.services.path.get_app_path(
            PathScope.CONFIG, APP_NAME
        ) / "extensions"
        self._extension_host = ExtensionHost(
            self._extensions_dir, prompt=self._extension_permission_prompt
        )
        self._extension_host.restore_state(
            self.services.path.get_app_path(PathScope.CONFIG, APP_NAME)
            / "extensions-state.json"
        )

        # M6 appearance & experience state.
        self._settings: AppSettings = AppSettings.load(self._settings_file())
        self._sync_extension_overrides()
        # T20: fine-grained theme customisation (overrides + custom themes).
        self._theme_store = ThemeStore(self._themes_file())
        self._theme_menu: QMenu | None = None
        # T16: per-language snippet store (built-ins are read-only; the user's
        # own snippets are persisted through ``AppSettings.user_snippets``).
        self._snippet_store = SnippetStore.from_settings(self._settings.user_snippets)
        # T9: LLM provider config + prompt rules live in their own file (the
        # API key must never enter the shared, exportable editor-settings.json).
        self._llm_store: LLMStore = LLMStore.load(self._llm_settings_file())
        # T17: Vim emulation bridge (keys are routed through eventFilter).
        self._vim = VimBridge(
            on_action=self._on_vim_action,
            on_status=self._on_vim_status,
        )
        self._editor_splitter: QSplitter | None = None
        self._split_editor: Editor | None = None
        self._minimap_editor: Editor | None = None
        self._shortcut_actions: dict[str, QAction] = {}
        self._split_group: QActionGroup | None = None
        self._split_actions: dict[str, QAction] = {}
        self._minimap_action: QAction | None = None
        self._view_actions: dict[str, QAction] = {}
        self._recent_menu = None
        self._language_menu = None
        self._macro_recorder = MacroRecorder()
        self._history_restoring = False
        self._history_pending: list = []
        self._history_capture_timer = QTimer(self)
        self._history_capture_timer.setSingleShot(True)
        self._history_capture_timer.setInterval(0)
        self._history_capture_timer.timeout.connect(self._flush_change_history)
        self._fullscreen = False
        self._distraction_free = False
        self._distraction_hidden_docks: list = []
        self._zoom_level = 0
        self._indent_guides = True

        # M7 reliability state.
        self._crash_recovery_timer: QTimer | None = None
        self._auto_save_timer: QTimer | None = None
        self._large_file_ids: set[str] = set()
        self._extension_recovery_report: dict[str, str] = {}

        # M8 debug state.
        self._breakpoints = BreakpointStore()
        self._debugger = GdbMiSession()
        self._debug_executable = ""
        self._debug_watch: list[str] = []
        self._debug_panel: DebugPanel | None = None
        self._debug_poll_timer: QTimer | None = None

        self.setWindowTitle("Notepad++")
        self.resize(1000, 700)
        self._build_ui()
        self._build_menus()
        self._build_ribbon()
        self._build_highlight_toolbar()
        self._build_status_bar()
        self._new_tab()
        self._restore_crash_recovery_journal()
        self._restore_session()
        self._load_settings()
        self._extension_recovery()
        self._start_crash_recovery_timer()
        self._start_auto_save_timer()
        self._maybe_show_onboarding()

    # ------------------------------------------------------------------ UI
    def menuBar(self) -> QMenuBar:  # type: ignore[override]
        """Return the standalone QMenuBar (not QMainWindow's lazy one).

        ``setMenuWidget`` swaps the whole menu-bar area for our container, but
        ``QMainWindow.menuBar()`` still lazily returns the *internal* bar that
        is no longer shown -- so callers (``_build_menus``, distraction-free
        mode, tests) would touch a bar that is not on screen.  Overriding it to
        return the bar we actually mounted keeps every consumer consistent.
        """
        return self._menubar

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.WindowStateChange:
            self._update_title_bar_button()
        super().changeEvent(event)

    def _update_title_bar_button(self) -> None:
        # The max button doubles as a restore button when maximized.
        if getattr(self, "_title_bar", None) is None:
            return
        self._title_bar.set_maximized(self.isMaximized())

    def _build_ui(self) -> None:
        # Frameless window + custom-drawn title bar: Qt cannot repaint the
        # OS-native caption, so a dark skin leaves a light title bar.  The only
        # portable fix is to drop the native frame and draw our own bar (see
        # ``_TitleBar``), themed from the active skin via ``_apply_themed_title_bar``.
        # On Windows/macOS the native title bar adapts to the OS dark mode, so
        # the custom bar is Linux-only (``_USE_CUSTOM_TITLE_BAR``).
        if _USE_CUSTOM_TITLE_BAR:
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            self._menubar = QMenuBar(self)
            self._title_bar = _TitleBar(self)
            self._title_bar.minimize_requested.connect(self.showMinimized)
            self._title_bar.maximize_requested.connect(self._toggle_maximize)
            self._title_bar.close_requested.connect(self.close)
            # The menu bar area is replaced by a container that stacks the
            # custom title bar above the (real, independent) QMenuBar.
            container = QWidget(self)
            col = QVBoxLayout(container)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(0)
            col.addWidget(self._title_bar)
            col.addWidget(self._menubar)
            self.setMenuWidget(container)

        self._tabs.setTabsClosable(True)
        self._tabs.setMovable(True)
        self._tabs.setDocumentMode(True)
        self._tabs.tabCloseRequested.connect(self._on_tab_close)
        self._tabs.currentChanged.connect(self._on_current_changed)
        # T3: blank-area double-click close + right-click context menu on tabs.
        self._install_tab_bar_filter()

        # M6: the editor area is an inner splitter (tabs | split pane) inside an
        # outer splitter (editor area | minimap), mirroring the C++ nesting.
        self._editor_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._editor_splitter.addWidget(self._tabs)
        self._split_editor = create_split_editor(self._editor_splitter)
        self._editor_splitter.addWidget(self._split_editor)

        self._root_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._root_splitter.addWidget(self._editor_splitter)
        self._minimap_editor = create_minimap_editor(self._root_splitter)
        self._root_splitter.addWidget(self._minimap_editor)
        self._root_splitter.setStretchFactor(0, 9)
        self._root_splitter.setStretchFactor(1, 0)

        self.setCentralWidget(self._root_splitter)

    def _build_status_bar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self._status_labels["cursor"] = QLabel("Ln 1, Col 1")
        self._status_labels["encoding"] = QLabel(encoding_label(TextEncoding.UTF8))
        self._status_labels["eol"] = QLabel(eol_str(EolMode.CRLF))
        self._status_labels["language"] = QLabel("Normal text")
        # T14: optional match-count summary (toggled via status_widgets).
        self._status_labels["match"] = QLabel("")
        for key in ("cursor", "encoding", "eol", "language", "match"):
            label = self._status_labels[key]
            label.setMinimumWidth(110 if key != "cursor" else 130)
            sb.addPermanentWidget(label)

    def _build_menus(self) -> None:
        menubar = self.menuBar()

        # --- File ---
        file_menu = menubar.addMenu("&File")
        self._add_action(file_menu, "&New", QKeySequence.StandardKey.New, self._new_tab, icon="SP_FileIcon")
        self._add_action(file_menu, "&Open...", QKeySequence.StandardKey.Open, self._open_file, icon="SP_DialogOpenButton")
        self._add_action(file_menu, "&Save", QKeySequence.StandardKey.Save, self._save_current, icon="SP_DialogSaveButton")
        self._add_action(
            file_menu, "Save &As...", QKeySequence.StandardKey.SaveAs, self._save_current_as,
            icon="SP_DialogSaveButton",
        )
        # P0-10: save all dirty tabs.
        self._add_action(file_menu, "Save A&ll", None, self._on_save_all)
        # T10: reveal the current file's folder in the OS file manager.
        self._add_action(
            file_menu,
            "Open &Containing Directory",
            "Ctrl+Shift+O",
            self._on_open_containing_directory,
            icon="SP_DirOpenIcon",
        )
        # P0-10: reload / copy / rename / delete / recent files.
        file_menu.addSeparator()
        self._add_action(file_menu, "&Reload from Disk", None, self._on_reload_current)
        # KB261227 phase 2 round 2: file-name/path copy is a file utility --
        # moved here from Tools > Text Tools next to Open Containing Directory.
        self._add_action(
            file_menu, "Copy File &Name", None, self._on_tool_copy_name, icon="SP_FileDialogContentsView"
        )
        self._add_action(file_menu, "Copy File &Path", None, self._on_tool_copy_path, icon="SP_DirOpenIcon")
        file_menu.addSeparator()
        self._add_action(file_menu, "Save a Copy &As...", None, self._on_save_copy_as)
        self._add_action(file_menu, "&Rename...", None, self._on_rename_current)
        self._add_action(file_menu, "&Delete", None, self._on_delete_current)
        self._recent_menu = file_menu.addMenu("Recent &Files")
        self._build_recent_menu()
        file_menu.addSeparator()
        self._add_action(file_menu, "&Close Tab", "Ctrl+W", self._close_current_tab, icon="SP_TitleBarCloseButton")
        # T3: batch close from the File menu.
        self._add_action(file_menu, "Close &Others", None, self._close_other_tabs)
        self._add_action(file_menu, "Close &to the Right", None, self._close_tabs_to_right)
        self._add_action(file_menu, "Close &All Tabs", None, self._close_all_tabs, icon="SP_TrashIcon")
        file_menu.addSeparator()
        self._add_action(file_menu, "E&xit", "Ctrl+Q", self.close, icon="SP_TitleBarCloseButton")

        # --- Edit ---
        edit_menu = menubar.addMenu("&Edit")
        self._add_action(edit_menu, "&Undo", QKeySequence.StandardKey.Undo, self._edit_undo)
        self._add_action(edit_menu, "&Redo", QKeySequence.StandardKey.Redo, self._edit_redo)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Cu&t", QKeySequence.StandardKey.Cut, self._edit_cut)
        self._add_action(edit_menu, "&Copy", QKeySequence.StandardKey.Copy, self._edit_copy)
        # P0-12: copy the selected text through the clipboard service.
        self._add_action(edit_menu, "Copy Selection to &Clipboard", None, self._on_copy_selection)
        self._add_action(edit_menu, "&Paste", QKeySequence.StandardKey.Paste, self._edit_paste)
        edit_menu.addSeparator()
        self._add_action(
            edit_menu, "Select &All", QKeySequence.StandardKey.SelectAll, self._edit_select_all
        )
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Insert &Snippet...", "Ctrl+Alt+S", self._on_insert_snippet)
        self._add_action(edit_menu, "Snippet &Manager...", None, self._on_snippet_manager)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Add Cursor &Below", "Ctrl+Alt+Down", self._on_add_cursor_below)
        self._add_action(edit_menu, "Add Cursor &Above", "Ctrl+Alt+Up", self._on_add_cursor_above)
        self._add_action(edit_menu, "Select All &Occurrences", "Alt+F3", self._on_select_all_occurrences)
        self._add_action(edit_menu, "Add &Next Occurrence", "Ctrl+D", self._on_add_next_occurrence)
        self._add_action(edit_menu, "&Duplicate Selection", "Ctrl+Shift+D", self._on_duplicate_selection)

        # P0-1/2/3: line movement / split / join / transpose (editing ops).
        edit_menu.addSeparator()
        self._add_action(edit_menu, "D&uplicate Line", None, self._on_edit_duplicate_line)
        self._add_action(edit_menu, "Move Line &Up", None, self._on_edit_move_line_up)
        self._add_action(edit_menu, "Move Line &Down", None, self._on_edit_move_line_down)
        self._add_action(edit_menu, "&Split Lines", None, self._on_edit_split_lines)
        self._add_action(edit_menu, "&Join Lines", None, self._on_edit_join_lines)
        self._add_action(edit_menu, "&Transpose Lines", None, self._on_edit_transpose_lines)

        # P0-12: insert date/time + column editor.
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Insert Date/Time (&short)", None, lambda _=False: self._on_insert_datetime("short"))
        self._add_action(edit_menu, "Insert Date/Time (&long)", None, lambda _=False: self._on_insert_datetime("long"))
        self._add_action(edit_menu, "&Column Editor...", None, self._on_column_editor)
        # KB261227 phase 2 round 2: random id generation is an *insertion*
        # action -- it belongs next to Insert Date/Time, not in Text Tools.
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Random ID (short)", None, self._on_tool_random_short)
        self._add_action(edit_menu, "Random ID (UUID4)", None, self._on_tool_random_uuid)

        # --- Search ---
        search_menu = menubar.addMenu("&Search")
        self._add_action(search_menu, "&Find...", QKeySequence.StandardKey.Find, self._on_find_replace, icon="SP_FileDialogContentsView")
        self._add_action(search_menu, "Find &Next", "F3", self._find_next, icon="SP_ArrowDown")
        self._add_action(search_menu, "Find &Previous", "Shift+F3", self._find_previous)
        self._add_action(search_menu, "&Replace...", "Ctrl+H", self._on_replace, icon="SP_DialogOpenButton")
        self._add_action(search_menu, "Find in &Files...", "Ctrl+Shift+F", self._on_find_in_files, icon="SP_DirOpenIcon")
        self._add_action(search_menu, "&Incremental Search...", None, self._on_incremental_search)
        search_menu.addSeparator()
        self._add_action(search_menu, "&Go to Line...", "Ctrl+G", self._on_go_to_line, icon="SP_ArrowUp")
        # P0-5: bookmarks.
        self._add_action(search_menu, "&Toggle Bookmark", "Ctrl+F2", self._on_bookmark_toggle)
        self._add_action(search_menu, "&Next Bookmark", "F2", self._on_bookmark_next)
        self._add_action(search_menu, "&Previous Bookmark", "Shift+F2", self._on_bookmark_prev)
        self._add_action(search_menu, "&Clear Bookmarks", None, self._on_bookmark_clear)
        # P0-6: bracket matching.
        self._add_action(search_menu, "Go to Matching &Brace", "Ctrl+B", self._on_go_to_matching_brace)
        self._add_action(search_menu, "Select Matching &Braces", "Ctrl+Shift+B", self._on_select_matching_braces)
        search_menu.addSeparator()
        self._add_action(
            search_menu,
            "Style &All Occurrences of Token",
            "Alt+Shift+M",
            self._on_style_all_occurrences,
        )
        # T2: explicit highlight colour control (set / update).
        self._add_action(
            search_menu,
            "Style All Occurrences &with Colour...",
            None,
            self._on_style_all_occurrences_with_color,
        )
        self._add_action(
            search_menu,
            "Recolor &Current Token Highlight...",
            None,
            self._on_recolor_current_token,
        )
        self._add_action(
            search_menu,
            "&Highlight Current Word Under Cursor",
            None,
            self._on_highlight_current_word,
        )
        self._add_action(
            search_menu,
            "Clear &Current Token Highlight",
            None,
            self._on_clear_current_token_highlight,
        )
        self._add_action(
            search_menu, "&Clear Token Highlights", None, self._on_clear_token_highlights
        )
        search_menu.addSeparator()
        # T8 / P1: marker pen (line wash + word/selection/paragraph marks + colours).
        marker_menu = search_menu.addMenu("&Marker pen")
        self._populate_marker_pen_menu(marker_menu, with_shortcuts=True)
        # P1-4: change history navigation.
        history_menu = search_menu.addMenu("C&hange History")
        self._add_action(history_menu, "&Previous Change", None, self._on_change_history_prev)
        self._add_action(history_menu, "&Next Change", None, self._on_change_history_next)
        self._add_action(history_menu, "&Clear Change History", None, self._on_change_history_clear)
        search_menu.addSeparator()
        self._add_action(search_menu, "Quick &Fixes", "Ctrl+.", self._on_quick_fixes)
        self._add_action(search_menu, "&Check Diagnostics", None, self._refresh_diagnostics)

        # --- View ---
        view_menu = menubar.addMenu("&View")
        line_numbers_action = self._add_action(view_menu, "&Line Numbers", None, self._toggle_line_numbers, checkable=True, checked=True, icon="SP_FileDialogDetailedView")
        wrap_action = self._add_action(view_menu, "&Word Wrap", None, self._toggle_wrap, checkable=True, checked=False, icon="SP_BrowserReload")
        view_menu.addSeparator()
        on_top_action = self._add_action(view_menu, "&Always on Top", None, self._toggle_always_on_top, checkable=True, checked=False, icon="SP_ArrowUp")
        self._view_actions = {
            "line_numbers": line_numbers_action,
            "wrap": wrap_action,
            "always_on_top": on_top_action,
        }
        # UI style: classic menu bar <-> ribbon command bar.
        view_menu.addSeparator()
        self._ribbon_action = self._add_action(
            view_menu, "&Ribbon UI", None, self._toggle_ui_mode,
            checkable=True, checked=self._settings.ui_mode == UI_RIBBON,
        )
        self._ribbon_minimize_action = self._add_action(
            view_menu, "Minimize &Ribbon", None, self._toggle_ribbon_minimized,
            checkable=True, checked=self._settings.ribbon_minimized,
        )
        self._ribbon_icon_only_action = self._add_action(
            view_menu, "Ribbon &Icons Only", None, self._toggle_ribbon_icon_only,
            checkable=True, checked=self._settings.ribbon_icon_only,
        )
        self._add_action(
            view_menu, "Diagnostics &Panel", None, self._toggle_diagnostics_panel,
            checkable=True, checked=False,
        )
        # T19: dockable outline (markdown headings / source definitions).
        self._outline_action = self._add_action(
            view_menu, "&Outline", None, self._toggle_outline,
            checkable=True, checked=self._settings.outline_visible,
        )
        self._add_action(
            view_menu, "&File Browser", None, self._toggle_file_browser,
            checkable=True, checked=False,
        )
        # T17: Vim emulation (keys routed through the editor event filter).
        self._vim_action = self._add_action(
            view_menu, "&Vim Mode", None, self._toggle_vim_mode,
            checkable=True, checked=self._settings.vim_mode_enabled,
        )
        # T18: show/hide whitespace + end-of-line glyphs.
        self._show_whitespace_action = self._add_action(
            view_menu, "Show White Space and &Tabs", None, self._toggle_show_whitespace,
            checkable=True, checked=self._settings.show_whitespace,
        )
        self._show_eol_action = self._add_action(
            view_menu, "Show End of &Line", None, self._toggle_show_eol,
            checkable=True, checked=self._settings.show_eol,
        )

        # P0-8: fullscreen / distraction-free / zoom / indent guides / hide lines.
        view_menu.addSeparator()
        self._fullscreen_action = self._add_action(
            view_menu, "&Full Screen", None, self._toggle_fullscreen,
            checkable=True, checked=False,
        )
        self._distraction_free_action = self._add_action(
            view_menu, "&Distraction-free Mode", None, self._toggle_distraction_free,
            checkable=True, checked=False,
        )
        view_menu.addSeparator()
        self._add_action(view_menu, "Zoom &In", "Ctrl+=", self._on_zoom_in)
        self._add_action(view_menu, "Zoom &Out", "Ctrl+-", self._on_zoom_out)
        self._add_action(view_menu, "Zoom &Restore", "Ctrl+0", self._on_zoom_restore)
        self._indent_guides_action = self._add_action(
            view_menu, "Indent &Guides", None, self._toggle_indent_guides,
            checkable=True, checked=True,
        )
        view_menu.addSeparator()
        self._add_action(view_menu, "&Hide Selected Lines", None, self._on_hide_selected_lines)
        self._add_action(view_menu, "Show &All Lines", None, self._on_show_all_lines)

        # T13: line labels (gutter marker + row highlight) at the line number.
        label_menu = view_menu.addMenu("&Line Labels")
        self._add_action(
            label_menu, "&Add Line Label", None, self._on_line_label_add, icon="SP_DialogOkButton"
        )
        self._add_action(
            label_menu, "&Clear Line Label", None, self._on_line_label_clear, icon="SP_DialogResetButton"
        )
        self._add_action(
            label_menu, "Clear &All Line Labels", None, self._on_line_label_clear_all,
            icon="SP_DialogDiscardButton",
        )

        # M6: split editor, minimap and workspace layout presets.
        split_menu = view_menu.addMenu("&Split Editor")
        self._split_group = QActionGroup(self)
        self._split_group.setExclusive(True)
        self._split_actions: dict[str, QAction] = {}
        for mode, label in (
            (SPLIT_NONE, "No &Split"),
            (SPLIT_VERTICAL, "&Vertical Split"),
            (SPLIT_HORIZONTAL, "&Horizontal Split"),
        ):
            act = self._add_action(
                split_menu,
                label,
                None,
                lambda _=False, m=mode: self._set_split_mode(m),
                checkable=True,
                checked=(mode == SPLIT_NONE),
            )
            self._split_group.addAction(act)
            self._split_actions[mode] = act
        split_menu.addSeparator()
        minimap_action = self._add_action(
            view_menu,
            "&Show Minimap",
            resolve_shortcut("notepad", "view.minimap.toggle"),
            self._toggle_minimap,
            checkable=True,
            checked=False,
        )
        self._minimap_action = minimap_action
        self._shortcut_actions["view.split.none"] = self._split_actions[SPLIT_NONE]
        self._shortcut_actions["view.split.vertical"] = self._split_actions[SPLIT_VERTICAL]
        self._shortcut_actions["view.split.horizontal"] = self._split_actions[SPLIT_HORIZONTAL]
        self._shortcut_actions["view.minimap.toggle"] = minimap_action

        preset_menu = view_menu.addMenu("&Workspace Layout")
        for preset_id, preset in WORKSPACE_PRESETS.items():
            self._add_action(
                preset_menu,
                "&" + preset.name,
                None,
                lambda _=False, p=preset_id: self._apply_workspace_preset(p),
            )

        # Folding submenu (M3 fold modes).
        fold_menu = view_menu.addMenu("&Folding")
        self._fold_group = QActionGroup(self)
        self._fold_group.setExclusive(True)
        for mode in FoldMode:
            act = self._add_action(
                fold_menu,
                "&" + mode.value.title() + " Folding",
                None,
                lambda _=False, m=mode: self._set_fold_mode(m),
                checkable=True,
                checked=(mode == self._fold_mode),
            )
            self._fold_group.addAction(act)
        fold_menu.addSeparator()
        self._add_action(fold_menu, "Fold &All", None, self._on_fold_all)
        self._add_action(fold_menu, "&Unfold All", None, self._on_unfold_all)
        fold_menu.addSeparator()
        # T6: fold lines at every level (incl. the outermost).
        self._fold_lines_action = self._add_action(
            fold_menu,
            "Show Fold &Lines",
            None,
            self._toggle_fold_lines,
            checkable=True,
            checked=True,
        )

        # --- Language ---
        language_menu = menubar.addMenu("&Language")
        self._language_group = QActionGroup(self)
        self._language_group.setExclusive(True)
        self._add_action(language_menu, "&Auto Detect", None, self._on_auto_detect_language)
        language_menu.addSeparator()
        self._build_language_menu(language_menu)

        # Language services (M4): navigation, refactoring, symbols, completion.
        language_menu.addSeparator()
        self._add_action(language_menu, "Go to &Definition", "F12", self._on_go_to_definition)
        self._add_action(language_menu, "Find &References", "Shift+F12", self._on_find_references)
        self._add_action(language_menu, "&Rename Symbol...", "Ctrl+Shift+R", self._on_rename_symbol)
        self._add_action(
            language_menu, "Show Document &Symbols", "Ctrl+Shift+O", self._on_show_symbols
        )
        self._add_action(language_menu, "Show &Hover Info", "Ctrl+Shift+I", self._on_show_hover)
        self._add_action(language_menu, "&Completion", "Ctrl+Space", self._on_show_completions)

        # --- Format ---
        # KB261227 phase 2: Format is the "document shaping" menu -- document
        # formatting, encoding, line endings, whitespace, case conversion and
        # line cleanup all live here (moved out of Edit / Tools to stop the
        # overlap).
        format_menu = menubar.addMenu("F&ormat")
        self._add_action(format_menu, "Format &Document", None, self._on_format_document)
        # Moved from Edit: block comment toggling is code shaping.
        self._add_action(format_menu, "Toggle &Block Comment", None, self._on_edit_toggle_comment)
        # Moved from Edit: case conversion is a text transformation.
        case_menu = format_menu.addMenu("Con&vert Case")
        for kind, label in (
            ("upper", "&UPPERCASE"),
            ("lower", "&lowercase"),
            ("proper_force", "&Proper Case (force)"),
            ("proper_blend", "Proper Case (bl&end)"),
            ("sentence_force", "&Sentence Case (force)"),
            ("sentence_blend", "Sentence Case (blend)"),
            ("invert", "&Invert Case"),
            ("random", "&Random Case"),
        ):
            self._add_action(
                case_menu, label, None,
                lambda _=False, k=kind: self._on_edit_case(k),
            )
        # P0-9: encoding conversion submenu.
        encoding_menu = format_menu.addMenu("En&coding")
        for enc, label in ENCODING_CHOICES:
            self._add_action(
                encoding_menu,
                f"Convert to {label}",
                None,
                lambda _=False, e=enc: self._on_convert_encoding(e),
            )
        # Moved from Tools > Text Tools: line endings / spaces-tabs / trim.
        format_menu.addSeparator()
        eol_menu = format_menu.addMenu("Line &Endings")
        self._add_action(eol_menu, "Convert to &LF", None, lambda _=False, e=EOL_LF: self._on_tool_eol(e))
        self._add_action(eol_menu, "Convert to &CRLF", None, lambda _=False, e=EOL_CRLF: self._on_tool_eol(e))
        self._add_action(eol_menu, "Convert to &CR", None, lambda _=False, e=EOL_CR: self._on_tool_eol(e))
        tab_menu = format_menu.addMenu("&Spaces / Tabs")
        self._add_action(
            tab_menu, "Spaces to Tabs (document)", None,
            lambda _=False: self._on_tool_space_tab("s2t", False),
        )
        self._add_action(
            tab_menu, "Spaces to Tabs (leading)", None,
            lambda _=False: self._on_tool_space_tab("s2t", True),
        )
        self._add_action(
            tab_menu, "Tabs to Spaces (document)", None,
            lambda _=False: self._on_tool_space_tab("t2s", False),
        )
        self._add_action(
            tab_menu, "Tabs to Spaces (leading)", None,
            lambda _=False: self._on_tool_space_tab("t2s", True),
        )
        format_menu.addSeparator()
        self._add_action(format_menu, "Trim Trailing Spaces", None, lambda _=False: self._on_tool_trim("trailing"))
        self._add_action(format_menu, "Trim Leading Spaces", None, lambda _=False: self._on_tool_trim("leading"))
        # Moved from Edit: line cleanup family (duplicates / empty lines).
        format_menu.addSeparator()
        self._add_action(format_menu, "Remove &Consecutive Duplicate Lines", None, self._on_edit_remove_consecutive_dups)
        self._add_action(format_menu, "Remove &Any Duplicate Lines", None, self._on_edit_remove_any_dups)
        self._add_action(format_menu, "Remove &Empty Lines", None, lambda _=False: self._on_edit_remove_empty_lines(False))
        self._add_action(format_menu, "Remove Empty Lines (including &blank)", None, lambda _=False: self._on_edit_remove_empty_lines(True))
        format_menu.addSeparator()
        sort_menu = format_menu.addMenu("S&ort Lines")
        for order, reverse, label in (
            ("lex", False, "&Lexicographic Ascending"),
            ("lex", True, "Lexicographic &Descending"),
            ("lex_ci", False, "&Case-insensitive Ascending"),
            ("lex_ci", True, "Case-insensitive Descending"),
            ("integer", False, "&Integer Ascending"),
            ("integer", True, "Integer Descending"),
            ("length", False, "By &Length Ascending"),
            ("length", True, "By Length Descending"),
            ("reverse", False, "&Reverse Order"),
            ("random", False, "&Randomly"),
        ):
            self._add_action(
                sort_menu, label, None,
                lambda _=False, o=order, r=reverse: self._on_edit_sort(o, r),
            )

        # --- Tools (M5) ---
        tools_menu = menubar.addMenu("&Tools")
        self._add_action(tools_menu, "&Command Palette...", "Ctrl+Shift+P", self._on_command_palette, icon="SP_FileDialogContentsView")
        # P1-3: macro recording / playback.
        macro_menu = tools_menu.addMenu("&Macro")
        self._add_action(macro_menu, "&Start Recording", None, self._on_macro_start)
        self._add_action(macro_menu, "&Stop Recording", None, self._on_macro_stop)
        self._add_action(macro_menu, "&Play Macro", None, self._on_macro_play)
        self._add_action(macro_menu, "&Clear Macro", None, self._on_macro_clear)
        tools_menu.addSeparator()
        # T9: LLM integration.
        ai_menu = tools_menu.addMenu("&AI")
        self._add_action(ai_menu, "&LLM Settings...", None, self._on_llm_settings)
        ai_menu.addSeparator()
        self._add_action(ai_menu, "&Polish Text", None, lambda _=False: self._on_run_llm_rule("Polish"))
        self._add_action(
            ai_menu,
            "&Convert to Markdown technical doc",
            None,
            lambda _=False: self._on_run_llm_rule("Convert to Markdown technical doc"),
        )
        ai_menu.addSeparator()
        self._add_action(ai_menu, "Run LLM &Rule...", None, self._on_run_llm_rule_dialog)
        tools_menu.addSeparator()
        git_menu = tools_menu.addMenu("&Git")
        self._add_action(git_menu, "Git &Status", None, self._on_git_status)
        self._add_action(git_menu, "Git &Diff (Working Tree)", None, self._on_git_diff)
        self._add_action(git_menu, "Git &Staged Diff", None, self._on_git_staged_diff)
        git_menu.addSeparator()
        self._add_action(git_menu, "&Stage File", None, self._on_git_stage)
        self._add_action(git_menu, "&Unstage File", None, self._on_git_unstage)
        self._add_action(git_menu, "&Blame File", None, self._on_git_blame)
        git_menu.addSeparator()
        self._add_action(git_menu, "Show Git &Log", None, self._on_git_log)

        # T15: text transformation tools.
        tools_menu.addSeparator()
        text_menu = tools_menu.addMenu("&Text Tools")
        text_menu.addSeparator()
        # KB261227 phase 2: encode/decode + crypto conversions.
        self._add_action(text_menu, "URL Encode (reserve /)", None, self._on_tool_url_encode)
        self._add_action(text_menu, "URL Encode (all)", None, self._on_tool_url_encode_all)
        self._add_action(text_menu, "URL Decode", None, self._on_tool_url_decode)
        self._add_action(text_menu, "Base64 Encode", None, self._on_tool_base64_encode)
        self._add_action(text_menu, "Base64 Decode", None, self._on_tool_base64_decode)
        self._add_action(text_menu, "Hex Encode", None, self._on_tool_hex_encode)
        self._add_action(text_menu, "Hex Decode", None, self._on_tool_hex_decode)
        text_menu.addSeparator()
        self._add_action(text_menu, "ROT13", None, self._on_tool_rot13)
        self._add_action(text_menu, "XOR Cipher (passphrase)...", None, self._on_tool_xor_cipher)
        if crypto_aes_available():
            self._add_action(text_menu, "AES Encrypt (passphrase)...", None, self._on_tool_aes_encrypt)
            self._add_action(text_menu, "AES Decrypt (passphrase)...", None, self._on_tool_aes_decrypt)
        # KB261227 phase 2: Line Endings / Spaces-Tabs / Trim moved to the
        # Format menu (document shaping); hash submenu lives under Tools;
        # Copy File Name/Path moved to the File menu (file utilities, not
        # text transforms); Random ID moved to Edit (insertion actions).

        # KB261227 phase 2: hash/checksum submenu lives under Tools directly
        # (it hashes whole files/selections, not an "edit" concern).
        tools_menu.addSeparator()
        hash_menu = tools_menu.addMenu("Hash / &Checksum")
        self._add_action(
            hash_menu, "MD5 of Document", None, self._on_tool_md5_document, icon="SP_FileDialogDetailedView"
        )
        self._add_action(hash_menu, "MD5 of Selection", None, self._on_tool_md5_selection)
        self._add_action(hash_menu, "MD5 From &File...", None, lambda _=False: self._on_tool_hash_file("md5"))
        for algo in ("sha1", "sha256", "sha512"):
            label = algo.upper()
            self._add_action(
                hash_menu, f"{label} of Document", None,
                lambda _=False, a=algo: self._on_tool_hash(a, "document"),
            )
            self._add_action(
                hash_menu, f"{label} of Selection", None,
                lambda _=False, a=algo: self._on_tool_hash(a, "selection"),
            )
            self._add_action(
                hash_menu, f"{label} From File...", None,
                lambda _=False, a=algo: self._on_tool_hash_file(a),
            )

        tools_menu.addSeparator()
        self._add_action(tools_menu, "&Extensions...", None, self._on_extensions)
        # P1-2: create a user-defined language.
        self._add_action(tools_menu, "User Defined &Language...", None, self._on_udl_manager)

        # --- Settings ---
        settings_menu = menubar.addMenu("S&ettings")
        self._theme_menu = settings_menu.addMenu("&Theme")
        self._build_theme_menu(self._theme_menu)
        settings_menu.addSeparator()
        self._add_action(settings_menu, "&Preferences...", None, self._on_preferences)
        self._add_action(settings_menu, "&Style Configurator...", None, self._on_style_configurator)

        # --- Debug (M8) ---
        # Shortcuts mirror the C++ key map: F9 breakpoint, F6 run, Shift+F5 stop,
        # F11 step into, F10 step over, Shift+F11 step out, Ctrl+Shift+D panel.
        debug_menu = menubar.addMenu("&Debug")
        self._debug_actions: dict[str, QAction] = {}

        def _debug_action(key: str, text: str, shortcut, slot) -> QAction:
            act = self._add_action(debug_menu, text, shortcut, slot)
            self._debug_actions[key] = act
            return act

        _debug_action("toggleBreakpoint", "&Toggle Breakpoint", "F9",
                      self._on_debug_toggle_breakpoint)
        _debug_action("panel", "&Debug Panel...", "Ctrl+Shift+D",
                      self._on_debug_open_panel)
        debug_menu.addSeparator()
        # T11: icons for the two most-used debug actions.
        self._set_menu_icon(_debug_action("run", "Run / &Continue", "F6", self._on_debug_run), "SP_MediaPlay")
        self._set_menu_icon(_debug_action("stop", "&Stop", "Shift+F5", self._on_debug_stop), "SP_MessageBoxWarning")
        debug_menu.addSeparator()
        _debug_action("stepInto", "Step &Into", "F11", self._on_debug_step_into)
        _debug_action("stepOver", "Step &Over", "F10", self._on_debug_step_over)
        _debug_action("stepOut", "Step &Out", "Shift+F11", self._on_debug_step_out)
        self._update_debug_action_state()

        # --- Help ---
        help_menu = menubar.addMenu("&Help")
        self._add_action(help_menu, "&Export Crash Report Bundle...", None,
                         self._on_export_crash_bundle, icon="SP_MessageBoxWarning")
        self._add_action(help_menu, "&Check for Updates...", None,
                         self._on_check_update, icon="SP_BrowserReload")
        self._add_action(help_menu, "&About", None, self._on_about, icon="SP_MessageBoxInformation")
        # Give *every* menu action (including sub-menu triggers) a coherent,
        # theme-aware icon.  The Ribbon mirrors these same QAction objects.
        self._apply_menu_icons()

    def _apply_menu_icons(self) -> None:
        """Re-render all menu icons from the active theme (see menu_icons)."""
        from .menu_icons import apply_menu_icons

        theme = getattr(self, "_theme", None) or light_theme()
        menubar = getattr(self, "_menubar", None)
        if menubar is None:
            return
        apply_menu_icons(menubar, QColor(theme.windowForeground), QColor(theme.accent))

    # --------------------------------------------------- highlight toolbar
    def _build_highlight_toolbar(self) -> None:
        """F: expose token highlight + marker tools as a dockable toolbar.

        Mirrors the Search-menu "Highlight" and "Marker pen" command groups so
        the common actions (highlight token, mark/unmark line / word /
        selection / paragraph, clear) are one click away, plus a marker pen
        colour picker.  The toolbar is movable/floatable and inherits the
        window palette (so it re-themes with the skin).  Icons are hand-drawn
        and theme-aware (see ``_apply_toolbar_icons``).
        """
        toolbar = QToolBar("Highlight Tools", self)
        toolbar.setObjectName("HighlightToolBar")
        toolbar.setMovable(True)
        toolbar.setFloatable(True)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

        def add(label: str, slot) -> QAction:
            act = QAction(label, self)
            act.triggered.connect(slot)
            act.setToolTip(label.replace("&", ""))
            toolbar.addAction(act)
            return act

        # --- token highlight group -----------------------------------------
        self._token_highlight_action = add(
            "Highlight &Token", self._on_style_all_occurrences
        )
        self._token_clear_action = add(
            "Clear Token &Highlights", self._on_clear_token_highlights
        )
        toolbar.addSeparator()

        # --- marker pen group (line + word / selection / paragraph) --------
        self._marker_line_action = add(
            "Mark/Unmark &Line", self._on_marker_pen_toggle_current
        )
        self._marker_word_action = add("Mark &Word", self._on_marker_mark_word)
        self._marker_selection_action = add(
            "Mark &Selection", self._on_marker_mark_selection
        )
        self._marker_paragraph_action = add(
            "Mark &Paragraph", self._on_marker_mark_paragraph
        )
        toolbar.addSeparator()

        # --- clear group ---------------------------------------------------
        self._marker_clear_action = add(
            "Clear All Marker &Pens", self._on_marker_pen_clear_all
        )
        self._marker_text_clear_action = add(
            "Clear Marker &Text", self._on_marker_text_clear
        )

        # --- marker pen colour picker --------------------------------------
        self._marker_color_button = self._build_marker_color_button(toolbar)

        self._highlight_toolbar = toolbar
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        self._apply_toolbar_icons()

    # ------------------------------------------------------------- ribbon
    def _build_ribbon(self) -> None:
        """Build the ribbon command bar by mirroring the menu bar (UI style).

        Every top-level menu becomes a ribbon tab; the ribbon reuses the same
        ``QAction`` objects so commands, shortcuts and checked states stay in
        sync with the (possibly hidden) menu bar.  The bar is mounted in a
        non-movable toolbar so it can replace the menu bar's vertical slot.
        """
        from .ribbon import RibbonBar

        ribbon = RibbonBar(self)
        for action in self._menubar.actions():
            menu = action.menu()
            if menu is not None:
                ribbon.add_menu_tab(action.text(), menu)

        toolbar = QToolBar("Ribbon", self)
        toolbar.setObjectName("RibbonBar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setAllowedAreas(Qt.ToolBarArea.TopToolBarArea)
        toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        toolbar.addWidget(ribbon)

        self._ribbon = ribbon
        self._ribbon_toolbar = toolbar
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        ribbon.minimize_toggled.connect(self._on_ribbon_minimize_toggled)
        self._apply_ui_mode()
        self._apply_ribbon_options()

    def _apply_ui_mode(self) -> None:
        """Show either the classic menu bar or the ribbon (UI style)."""
        ribbon = normalize_ui_mode(self._settings.ui_mode) == UI_RIBBON
        self._ribbon_toolbar.setVisible(ribbon)
        self._menubar.setVisible(not ribbon)
        action = getattr(self, "_ribbon_action", None)
        if action is not None:
            action.setChecked(ribbon)

    def _toggle_ui_mode(self) -> None:
        """View > Ribbon UI: switch between classic menu and ribbon."""
        self._settings.ui_mode = (
            UI_RIBBON if self._ribbon_action.isChecked() else UI_CLASSIC
        )
        self._save_settings()
        self._apply_ui_mode()

    def _apply_ribbon_options(self) -> None:
        """Push the persisted Ribbon view options onto the ribbon widget."""
        ribbon = getattr(self, "_ribbon", None)
        if ribbon is None:
            return
        minimized = bool(self._settings.ribbon_minimized)
        icon_only = bool(self._settings.ribbon_icon_only)
        ribbon.set_icon_only(icon_only)
        ribbon.set_minimized(minimized)
        # the host toolbar must follow the collapsed ribbon's height.
        toolbar = self._ribbon_toolbar
        toolbar.setMaximumHeight(
            max(ribbon.tabBar().sizeHint().height(), 24) + 8 if minimized else 16777215
        )
        action = getattr(self, "_ribbon_minimize_action", None)
        if action is not None:
            action.setChecked(minimized)
        action = getattr(self, "_ribbon_icon_only_action", None)
        if action is not None:
            action.setChecked(icon_only)
        toolbar.updateGeometry()

    def _toggle_ribbon_minimized(self) -> None:
        """View > Minimize Ribbon: collapse to the tab row and persist."""
        self._settings.ribbon_minimized = self._ribbon_minimize_action.isChecked()
        self._save_settings()
        self._apply_ribbon_options()

    def _toggle_ribbon_icon_only(self) -> None:
        """View > Ribbon Icons Only: hide command labels and persist."""
        self._settings.ribbon_icon_only = self._ribbon_icon_only_action.isChecked()
        self._save_settings()
        self._apply_ribbon_options()

    def _on_ribbon_minimize_toggled(self, minimized: bool) -> None:
        """The ribbon corner button changed the collapsed state."""
        self._settings.ribbon_minimized = bool(minimized)
        self._save_settings()
        self._apply_ribbon_options()

    def _build_marker_color_button(self, toolbar: QToolBar) -> QToolButton:
        """A colour-well button whose popup lists the marker pen colours."""
        menu = QMenu(self)
        for name, colour in MARKER_COLOR_PRESETS:
            act = menu.addAction(self._marker_swatch_icon(colour), name)
            act.triggered.connect(
                lambda _=False, c=colour: self._on_marker_color_selected(c)
            )
        menu.addSeparator()
        custom = menu.addAction("Custom Colour...")
        custom.triggered.connect(self._on_marker_color_custom)

        action = QAction("Marker Pen Colour", self)
        action.setToolTip("Marker pen colour")
        button = QToolButton(self)
        button.setObjectName("MarkerColorButton")
        button.setDefaultAction(action)
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setIconSize(QSize(16, 16))
        toolbar.addWidget(button)
        self._marker_color_menu = menu
        return button

    def _on_marker_color_custom(self) -> None:
        """Prompt for an arbitrary marker pen colour."""
        if self._headless():
            return
        initial = QColor(self._marker_text_color())
        colour = QColorDialog.getColor(initial, self, "Marker Pen Colour")
        if colour.isValid():
            self._on_marker_color_selected(colour.rgb() & 0xFFFFFF)

    def _apply_toolbar_icons(self) -> None:
        """(Re)render every toolbar + menu icon from the active theme."""
        # Menu icons share the theme's fg/accent; keep them in step on skin
        # changes (and on the initial toolbar build).
        self._apply_menu_icons()
        theme = getattr(self, "_theme", None) or light_theme()
        fg = QColor(theme.windowForeground)
        accent = QColor(theme.accent)
        pen = QColor(self._marker_text_color())
        for action, name in (
            (self._token_highlight_action, "highlight_token"),
            (self._token_clear_action, "clear_token"),
            (self._marker_line_action, "mark_line"),
            (self._marker_word_action, "mark_word"),
            (self._marker_selection_action, "mark_selection"),
            (self._marker_paragraph_action, "mark_paragraph"),
            (self._marker_clear_action, "clear_marker"),
            (self._marker_text_clear_action, "clear_text"),
        ):
            if action is not None:
                action.setIcon(self._toolbar_icon(name, fg, accent, pen))
        button = getattr(self, "_marker_color_button", None)
        if button is not None:
            button.defaultAction().setIcon(
                self._marker_swatch_icon(self._marker_text_color())
            )

    # -- hand-drawn, theme-aware toolbar icons ------------------------------
    def _toolbar_icon(self, name: str, fg: QColor, accent: QColor, pen: QColor) -> QIcon:
        """Render a 16x16 icon by name (fg/accent/pen are theme-aware colours)."""
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        getattr(self, "_icon_" + name)(p, fg, accent, pen)
        p.end()
        return QIcon(pm)

    @staticmethod
    def _with_alpha(color: QColor, alpha: int) -> QColor:
        c = QColor(color)
        c.setAlpha(alpha)
        return c

    def _icon_highlight_token(self, p, fg, accent, pen) -> None:
        # A highlighter pen dragging an accent swath across a line.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(accent, 150))
        p.drawPolygon(QPolygonF([
            QPointF(1.5, 11.5), QPointF(14.5, 9.5),
            QPointF(14.5, 12.5), QPointF(1.5, 14.5),
        ]))
        p.setPen(QPen(accent, 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(6.5, 9.5), QPointF(12.5, 3.5))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        p.drawEllipse(QPointF(6.2, 10.0), 1.6, 1.6)

    def _icon_clear_token(self, p, fg, accent, pen) -> None:
        # The accent swath with a bold "clear" cross.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(accent, 90))
        p.drawPolygon(QPolygonF([
            QPointF(1.5, 11.5), QPointF(14.5, 9.5),
            QPointF(14.5, 12.5), QPointF(1.5, 14.5),
        ]))
        p.setPen(QPen(fg, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(4.5, 4.0), QPointF(11.5, 11.0))
        p.drawLine(QPointF(11.5, 4.0), QPointF(4.5, 11.0))

    def _icon_mark_line(self, p, fg, accent, pen) -> None:
        # Three text lines with the middle row washed in the pen colour.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 200))
        p.drawRoundedRect(QRectF(2.0, 5.8, 12.0, 4.4), 2.0, 2.0)
        tl = self._with_alpha(fg, 150)
        p.setPen(QPen(tl, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(2.5, 3.2), QPointF(13.5, 3.2))
        p.drawLine(QPointF(2.5, 8.0), QPointF(13.5, 8.0))
        p.drawLine(QPointF(2.5, 12.8), QPointF(13.5, 12.8))

    def _icon_mark_word(self, p, fg, accent, pen) -> None:
        # A short word washed in the pen colour (narrower than mark_line).
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 200))
        p.drawRoundedRect(QRectF(2.5, 5.8, 8.0, 4.4), 2.0, 2.0)
        tl = self._with_alpha(fg, 150)
        p.setPen(QPen(tl, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.0, 3.2), QPointF(13.5, 3.2))
        p.drawLine(QPointF(3.5, 8.0), QPointF(11.0, 8.0))
        p.drawLine(QPointF(3.0, 12.8), QPointF(13.5, 12.8))

    def _icon_mark_selection(self, p, fg, accent, pen) -> None:
        # A washed selection band with a solid anchor bar on its left edge.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 190))
        p.drawRoundedRect(QRectF(2.0, 3.5, 12.0, 9.0), 1.5, 1.5)
        p.setPen(QPen(fg, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.2, 4.4), QPointF(3.2, 11.6))

    def _icon_mark_paragraph(self, p, fg, accent, pen) -> None:
        # A paragraph block (three washed rows) in the pen colour.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 180))
        p.drawRoundedRect(QRectF(2.0, 3.0, 12.0, 10.0), 2.0, 2.0)
        tl = self._with_alpha(fg, 150)
        p.setPen(QPen(tl, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.2, 5.0), QPointF(12.8, 5.0))
        p.drawLine(QPointF(3.2, 8.0), QPointF(12.8, 8.0))
        p.drawLine(QPointF(3.2, 11.0), QPointF(12.8, 11.0))

    def _icon_clear_marker(self, p, fg, accent, pen) -> None:
        # A 45-degree eraser wiping a pen-colour wash off the lower-left.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 160))
        p.drawPolygon(QPolygonF([
            QPointF(1.5, 14.0), QPointF(6.5, 14.0),
            QPointF(11.5, 9.0), QPointF(6.5, 9.0),
        ]))
        p.save()
        p.translate(8.5, 6.5)
        p.rotate(45)
        p.setPen(QPen(fg, 1.2))
        p.setBrush(self._with_alpha(fg, 140))
        p.drawRoundedRect(QRectF(-4.0, -3.0, 8.0, 6.0), 1.5, 1.5)
        p.restore()

    def _icon_clear_text(self, p, fg, accent, pen) -> None:
        # Text lines with a washed row, struck through by a bold erase slash.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._with_alpha(pen, 170))
        p.drawRoundedRect(QRectF(2.0, 6.2, 12.0, 3.6), 1.6, 1.6)
        tl = self._with_alpha(fg, 140)
        p.setPen(QPen(tl, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.0, 4.5), QPointF(13.0, 4.5))
        p.drawLine(QPointF(3.0, 8.0), QPointF(13.0, 8.0))
        p.drawLine(QPointF(3.0, 11.5), QPointF(13.0, 11.5))
        p.setPen(QPen(fg, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(3.5, 3.5), QPointF(12.5, 12.5))

    def _marker_swatch_icon(self, color: int) -> QIcon:
        """A rounded colour well for the marker pen (picker + swatch hints)."""
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor((color >> 16) & 0xFF, (color >> 8) & 0xFF, color & 0xFF)
        p.setPen(QPen(c.darker(160), 1.2))
        p.setBrush(QBrush(c))
        p.drawRoundedRect(QRectF(2.5, 2.5, 11.0, 11.0), 3.0, 3.0)
        p.end()
        return QIcon(pm)

    def _add_action(
        self,
        menu,
        text: str,
        shortcut,
        slot,
        checkable: bool = False,
        checked: bool = False,
        icon: str | None = None,
    ):
        action = QAction(text, self)
        if checkable:
            action.setCheckable(True)
            action.setChecked(checked)
        if shortcut is not None:
            if isinstance(shortcut, QKeySequence.StandardKey):
                action.setShortcuts(shortcut)
            else:
                action.setShortcut(shortcut)
        if icon:
            self._set_menu_icon(action, icon)
        action.triggered.connect(slot)
        menu.addAction(action)
        return action

    def _set_menu_icon(self, action: QAction, pixmap_name: str) -> None:
        """T11: give ``action`` a Qt standard icon (best-effort, never raises)."""
        sp = getattr(QStyle.StandardPixmap, pixmap_name, None)
        if sp is None:
            return
        icon = self.style().standardIcon(sp)
        if not icon.isNull():
            action.setIcon(icon)

    # -------------------------------------------------------------- tabs
    def _current_state(self) -> EditorState | None:
        idx = self._tabs.currentIndex()
        if 0 <= idx < len(self._states):
            return self._states[idx]
        return None

    def _new_tab(self) -> None:
        editor = Editor()
        state = EditorState(editor=editor)
        self._states.append(state)
        idx = self._tabs.addTab(editor, "new 1")
        editor.textChanged.connect(lambda *_: self._on_text_changed(editor))
        editor.cursorPositionChanged.connect(lambda *_: self._on_cursor_moved(editor))
        # Right-click menu: standard edit ops + token highlight + marker pen.
        editor.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        editor.customContextMenuRequested.connect(
            lambda pos, e=editor: self._on_editor_context_menu(e, pos)
        )
        editor.completion_activated.connect(
            lambda text, e=editor: self._on_completion_activated(e, text)
        )
        # M7: focus-out auto-save (eventFilter below).
        editor.installEventFilter(self)
        # M8: line-number margin can now show breakpoint / stop markers.
        editor.setup_breakpoints()
        # T8: line-number margin can also show the marker pen wash.
        editor.setup_marker_pen(
            self._settings.marker_pen_color or DEFAULT_MARKER_PEN_COLOR,
            self._settings.marker_pen_alpha,
        )
        # T13: line-number margin can also show line labels.
        editor.setup_line_labels(
            self._settings.line_label_color or DEFAULT_LINE_LABEL_COLOR
        )
        # P0-5: line-number margin can also show bookmarks (slot 6).
        editor.setup_bookmarks()
        # P0-8: inherit the current zoom level and indent-guide switch.
        if self._zoom_level > 0:
            editor.zoomIn(self._zoom_level)
        elif self._zoom_level < 0:
            editor.zoomOut(-self._zoom_level)
        editor.setIndentationGuides(self._indent_guides)
        # T1/T6: new editors inherit the persisted font and fold chrome.
        editor.apply_font(self._editor_font())
        self._apply_fold_style(state)
        # T18: new editors inherit the whitespace / EOL glyph switches.
        self._apply_symbol_style(state)
        # P1-1: apply the language's style overrides (plain text by default).
        self._apply_style_overrides_for(state)
        # indentation step: per-language default (YAML=2, else global 4).
        self._apply_indent_for(state)
        self._tabs.setCurrentIndex(idx)
        self._update_title()
        editor.setFocus()
        return state

    def _close_tab_at(
        self,
        index: int,
        *,
        force_save: bool | None = None,
        skip_confirm: bool = False,
    ) -> bool:
        if not (0 <= index < len(self._states)):
            return True
        state = self._states[index]
        if state.dirty:
            if skip_confirm:
                # Batch close: save (force_save=True) or discard (False) per the
                # single "Yes to All" / "No to All" decision already made.
                if force_save:
                    self._tabs.setCurrentIndex(index)
                    if not self._save_current():
                        return False
            else:
                ret = QMessageBox.question(
                    self,
                    "Unsaved changes",
                    f"Save changes to {os.path.basename(state.path) if state.path else 'untitled'}?",
                    QMessageBox.StandardButton.Save
                    | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel,
                )
                if ret == QMessageBox.StandardButton.Cancel:
                    return False
                if ret == QMessageBox.StandardButton.Save:
                    self._tabs.setCurrentIndex(index)
                    if not self._save_current():
                        return False
        self._drop_breakpoints_for_state(state)
        state.editor.clear_breakpoints()
        state.editor.clear_execution_line()
        self._tabs.removeTab(index)
        self._states.pop(index)
        if self._tabs.count() == 0:
            self._new_tab()
        self._update_title()
        return True

    def _close_current_tab(self) -> None:
        self._close_tab_at(self._tabs.currentIndex())

    def _on_tab_close(self, index: int) -> None:
        self._close_tab_at(index)

    def _on_current_changed(self, index: int) -> None:
        # Vim search highlights belong to one document; clear on tab switch.
        self._vim.clear_highlight()
        self._update_title()
        self._refresh_status_bar()
        self._refresh_diagnostics()
        # T19: the outline follows the active tab.
        self._refresh_outline()
        # KB261227 phase 3: the file browser follows the active document's
        # folder (untitled tabs keep the current root).
        state = self._states[index] if 0 <= index < len(self._states) else None
        if state is not None and state.path:
            self._open_in_browser(state.path)
        # M6: point the split/minimap panes at the newly active tab.
        self._sync_auxiliary_editors()
        self._update_minimap_viewport()

    # ---------------------------------------------------- T3 tab interactions
    def _install_tab_bar_filter(self) -> None:
        """Watch the tab bar for blank-area double-clicks and right-clicks."""
        bar = self._tabs.tabBar()
        if bar is not None:
            bar.installEventFilter(self)

    def eventFilter(self, watched: object, event: QEvent) -> bool:  # type: ignore[override]
        """T3: blank-area double-click opens a new tab, double-click on a tab
        closes it, middle-click on a tab closes it, right-click opens the tab
        menu.

        M7 focus-out auto-save is also routed through here (single filter).
        T17: when Vim mode is enabled, key presses on the editor are routed to
        the Vim engine instead of Scintilla.
        """
        if event is not None and event.type() == QEvent.Type.KeyPress:
            if isinstance(watched, Editor) and self._macro_recorder.recording:
                self._record_macro_key_event(event)
            if isinstance(watched, Editor) and self._vim_mode_active():
                return self._vim.handle_key_event(watched, event)
        if event is not None and event.type() == QEvent.Type.FocusOut:
            if isinstance(watched, Editor) and self._settings.auto_save_on_focus_lost:
                self._auto_save_editor_if_needed(watched)
        bar = self._tabs.tabBar()
        if bar is not None and watched is bar:
            if event is not None and event.type() == QEvent.Type.MouseButtonDblClick:
                position = event.position().toPoint()
                index = bar.tabAt(position)
                if index >= 0:
                    # Double-click on a tab closes that tab.
                    if event.button() == Qt.MouseButton.LeftButton:
                        self._close_tab_at(index)
                        return True
                elif self._settings.new_tab_on_empty_dblclick:
                    # Double-click on the blank area opens a new tab.
                    self._new_tab()
                    return True
            elif event is not None and event.type() == QEvent.Type.MouseButtonRelease:
                position = event.position().toPoint()
                index = bar.tabAt(position)
                if (
                    event.button() == Qt.MouseButton.MiddleButton
                    and index >= 0
                ):
                    # Middle-click on a tab closes that tab.
                    self._close_tab_at(index)
                    return True
                if (
                    event.button() == Qt.MouseButton.RightButton
                    and index >= 0
                ):
                    self._show_tab_context_menu(position)
                    return True
        return super().eventFilter(watched, event)

    def _tab_context_actions(self) -> list[tuple[str, object]]:
        """The (label, handler) pairs shown in the tab context menu (T3)."""
        return [
            ("Close", self._close_current_tab),
            ("Close Others", self._close_other_tabs),
            ("Close to the Right", self._close_tabs_to_right),
            ("Close All Tabs", self._close_all_tabs),
        ]

    def _build_tab_menu(self) -> QMenu:
        menu = QMenu(self)
        for label, handler in self._tab_context_actions():
            menu.addAction(label, handler)
        return menu

    def _show_tab_context_menu(self, position) -> None:
        menu = self._build_tab_menu()
        if self._headless():  # pragma: no cover - offscreen has no menu popup
            menu.deleteLater()
            return
        bar = self._tabs.tabBar()
        menu.exec(bar.mapToGlobal(position))

    def _confirm_batch_close(self, count: int) -> str:
        """One decision for a batch of dirty documents.

        Returns ``"yes_all"`` (save every document), ``"no_all"`` (discard
        every document) or ``"cancel"`` (abort the batch close).
        """
        box = QMessageBox(self)
        box.setWindowTitle("Unsaved changes")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f"{count} documents have unsaved changes.")
        box.setInformativeText("Do you want to save all of them before closing?")
        yes_all = box.addButton("Yes to All", QMessageBox.ButtonRole.YesRole)
        no_all = box.addButton("No to All", QMessageBox.ButtonRole.NoRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(yes_all)
        box.exec()
        clicked = box.clickedButton()
        if clicked is yes_all:
            return "yes_all"
        if clicked is no_all:
            return "no_all"
        return "cancel"

    def _close_tab_indices(self, indices: list[int]) -> None:
        """Close tabs from the highest index down (removals never shift lower ones).

        When the batch includes two or more dirty documents a single
        "Yes to All / No to All / Cancel" confirmation is shown instead of
        asking per document; a single dirty document keeps the per-file prompt.
        """
        valid = sorted(
            [i for i in indices if 0 <= i < len(self._states)],
            reverse=True,
        )
        dirty = [i for i in valid if self._states[i].dirty]
        if len(dirty) >= 2:
            decision = self._confirm_batch_close(len(dirty))
            if decision == "cancel":
                return
            save_all = decision == "yes_all"
            for index in valid:
                if not self._close_tab_at(index, force_save=save_all, skip_confirm=True):
                    break
            return
        for index in valid:
            if not self._close_tab_at(index):
                break

    def _close_other_tabs(self) -> None:
        """Close every tab except the active one."""
        current = self._tabs.currentIndex()
        if current < 0:
            return
        self._close_tab_indices([i for i in range(self._tabs.count()) if i != current])

    def _close_tabs_to_right(self) -> None:
        """Close every tab right of the active one."""
        current = self._tabs.currentIndex()
        if current < 0:
            return
        self._close_tab_indices(list(range(current + 1, self._tabs.count())))

    def _close_all_tabs(self) -> None:
        """Close every tab (a fresh one is created, mirroring the C++ tab bar)."""
        self._close_tab_indices(list(range(self._tabs.count())))

    # ---------------------------------------------------------- edit ops
    def _edit_undo(self) -> None:
        if (s := self._current_state()):
            s.editor.undo()

    def _edit_redo(self) -> None:
        if (s := self._current_state()):
            s.editor.redo()

    def _edit_cut(self) -> None:
        if (s := self._current_state()):
            s.editor.cut()

    def _edit_copy(self) -> None:
        if (s := self._current_state()):
            s.editor.copy()

    def _edit_paste(self) -> None:
        if (s := self._current_state()):
            s.editor.paste()

    def _edit_select_all(self) -> None:
        if (s := self._current_state()):
            s.editor.selectAll()

    # ------------------------------------------------------------- files
    def _open_file(self) -> None:
        """Open the file dialog (multi-select: every picked file opens)."""
        paths, _ = QFileDialog.getOpenFileNames(self, "Open File")
        if not paths:
            return
        for path in paths:
            self._open_path(path)

    def _open_path(self, path: str) -> bool:
        # Missing files must never propagate into the UI thread: clicking a
        # stale recent-files entry used to crash the whole app.  Drop the
        # dead entry from the MRU list and tell the user instead.
        if not os.path.exists(path):
            if self._headless():
                # Tests / CI: a modal dialog would block forever -- just
                # prune and report.
                if path in self._settings.recent_files:
                    self._settings.recent_files = remove_recent(
                        self._settings.recent_files, path
                    )
                    self._save_settings()
                    self._build_recent_menu()
                return False
            QMessageBox.warning(
                self,
                "File not found",
                f"The file no longer exists:\n{path}",
            )
            if path in self._settings.recent_files:
                self._settings.recent_files = remove_recent(
                    self._settings.recent_files, path
                )
                self._save_settings()
                self._build_recent_menu()
            return False
        # M7: large-file guard -- warn before reading, then suspend services.
        size = file_size_bytes(path)
        if suspend_features_for(size):
            if not self._confirm_open_large_file(size):
                return False
            self._large_file_ids.add(path)
        else:
            self._large_file_ids.discard(path)
        state = self._current_state()
        if state is None or state.path is not None or state.editor.text():
            state = self._new_tab()
        try:
            raw = self.services.filesystem.read_text_file(path)
        except Exception as exc:  # unreadable / permission / decode source
            if not self._headless():
                QMessageBox.warning(self, "Open failed", str(exc))
            return False
        text, encoding, bom = detect_and_decode(raw)
        eol_mode = detect_dominant_eol(text)
        language_id, lexer, lexer_name = self._resolve_language(path, text)
        state.editor.set_lexer(lexer)
        state.editor.setText(normalize_eol(text, eol_mode))
        state.editor.set_eol_mode(eol_mode)
        state.path = path
        state.encoding = encoding
        state.bom = bom
        state.eol_mode = eol_mode
        state.dirty = False
        state.language_id = language_id
        state.lexer_name = lexer_name
        state.editor.set_theme(self._theme)
        state.editor.apply_font(self._editor_font())
        self._apply_fold_style(state)
        self._apply_style_overrides_for(state)
        self._refresh_breakpoint_markers(state.editor)
        self._check_language_action(language_id)
        self._tabs.setTabText(self._tabs.currentIndex(), os.path.basename(path))
        self._update_title()
        self._refresh_status_bar()
        if path not in self._large_file_ids:
            self._refresh_diagnostics()
        self._open_in_browser(path)
        self._record_recent_file(path)
        return True

    # ---------------------------------------------------- single instance
    def attach_single_instance(self, server) -> None:
        """Wire a started single-instance server to this window.

        ``server`` is the object returned by the launch-time router in
        :func:`npp.app._route_open_with`; ``None`` is a safe no-op (multiple
        instances, or the server failed to bind).
        """
        if server is None:
            return
        server.files_received.connect(self._on_external_files)

    def _on_external_files(self, paths: list) -> None:
        """Open files handed over by a sibling Open-With launch.

        An empty list means "just raise the existing window": the OS launched
        the app again with no file argument.
        """
        for path in list(paths or []):
            if isinstance(path, str) and path:
                self._open_path(path)
        if not self.isVisible():
            self.show()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _save_current(self) -> bool:
        state = self._current_state()
        if state is None:
            return True
        if state.path is None:
            return self._save_current_as()
        return self._write_state(state)

    def _save_current_as(self) -> bool:
        state = self._current_state()
        if state is None:
            return True
        path, _ = QFileDialog.getSaveFileName(self, "Save As", state.path or "")
        if not path:
            return False
        state.path = path
        ok = self._write_state(state)
        if ok:
            language_id, lexer, lexer_name = self._resolve_language(
                path, state.editor.text()
            )
            state.editor.set_lexer(lexer)
            state.language_id = language_id
            state.lexer_name = lexer_name
            state.editor.set_theme(self._theme)
            state.editor.apply_font(self._editor_font())
            self._apply_fold_style(state)
            self._apply_style_overrides_for(state)
            self._check_language_action(language_id)
            self._tabs.setTabText(self._tabs.currentIndex(), os.path.basename(path))
            self._refresh_status_bar()
            self._refresh_diagnostics()
            self._record_recent_file(path)
        return ok

    def _write_state(self, state: EditorState) -> bool:
        text = state.editor.text()
        text = normalize_eol(text, state.eol_mode)
        data = encode_for_write(text, state.encoding, state.bom)
        try:
            self.services.filesystem.write_text_file(state.path, data)
        except Exception as exc:  # pragma: no cover
            QMessageBox.warning(self, "Save failed", str(exc))
            return False
        state.dirty = False
        self._update_title()
        self._refresh_diagnostics()
        return True

    # ------------------------------------------------ P0-10: file utilities
    def _build_recent_menu(self) -> None:
        menu = self._recent_menu
        if menu is None:
            return
        menu.clear()
        files = list(self._settings.recent_files)
        if not files:
            empty = QAction("(no recent files)", self)
            empty.setEnabled(False)
            menu.addAction(empty)
            return
        for path in files:
            act = menu.addAction(path)
            act.triggered.connect(lambda _=False, p=path: self._open_path(p))
        menu.addSeparator()
        menu.addAction("Clear Recent Files", self._clear_recent_files)

    def _record_recent_file(self, path: str | None) -> None:
        if not path:
            return
        self._settings.recent_files = add_recent(self._settings.recent_files, path)
        self._save_settings()
        self._build_recent_menu()

    def _clear_recent_files(self) -> None:
        self._settings.recent_files = []
        self._save_settings()
        self._build_recent_menu()

    def _on_save_all(self) -> int:
        saved = 0
        for state in self._states:
            if state.path is not None and state.dirty:
                if self._write_state(state):
                    saved += 1
        self._statusbar_message(f"Saved {saved} file(s).")
        return saved

    def _on_reload_current(self) -> bool:
        state = self._current_state()
        if state is None or state.path is None:
            self._statusbar_message("Reload requires a saved file.")
            return False
        try:
            raw = self.services.filesystem.read_text_file(state.path)
        except Exception as exc:  # pragma: no cover - defensive
            self._statusbar_message(f"Reload failed: {exc}")
            return False
        text, encoding, bom = detect_and_decode(raw)
        eol_mode = detect_dominant_eol(text)
        state.editor.setText(normalize_eol(text, eol_mode))
        state.editor.set_eol_mode(eol_mode)
        state.encoding = encoding
        state.bom = bom
        state.eol_mode = eol_mode
        state.dirty = False
        self._update_title()
        self._refresh_status_bar()
        self._refresh_diagnostics()
        self._statusbar_message("Reloaded from disk.")
        return True

    def _save_copy_as_to(self, path: str) -> bool:
        state = self._current_state()
        if state is None or not path:
            return False
        text = normalize_eol(state.editor.text(), state.eol_mode)
        data = encode_for_write(text, state.encoding, state.bom)
        try:
            self.services.filesystem.write_text_file(path, data)
        except Exception:  # pragma: no cover - defensive
            self._statusbar_message("Save a copy failed.")
            return False
        self._statusbar_message(f"Saved a copy to {os.path.basename(path)}.")
        return True

    def _on_save_copy_as(self) -> bool:
        state = self._current_state()
        if state is None or self._headless():
            return False
        path, _ = QFileDialog.getSaveFileName(self, "Save a Copy As", state.path or "")
        if not path:
            return False
        return self._save_copy_as_to(path)

    def _rename_current_to(self, new_path: str) -> bool:
        state = self._current_state()
        if state is None or state.path is None:
            self._statusbar_message("Rename requires a saved file.")
            return False
        old = state.path
        if not new_path or new_path == old:
            return True
        try:
            os.rename(old, new_path)
        except OSError as exc:
            self._statusbar_message(f"Rename failed: {exc}")
            return False
        state.path = new_path
        self._tabs.setTabText(self._tabs.currentIndex(), os.path.basename(new_path))
        self._update_title()
        self._statusbar_message(f"Renamed to {os.path.basename(new_path)}.")
        return True

    def _on_rename_current(self) -> bool:
        state = self._current_state()
        if state is None or state.path is None:
            self._statusbar_message("Rename requires a saved file.")
            return False
        if self._headless():
            return False
        new_path, _ = QFileDialog.getSaveFileName(self, "Rename", state.path)
        if not new_path:
            return False
        return self._rename_current_to(new_path)

    def _delete_current_file(self) -> bool:
        state = self._current_state()
        if state is None or state.path is None:
            self._statusbar_message("Delete requires a saved file.")
            return False
        path = state.path
        try:
            os.remove(path)
        except OSError as exc:
            self._statusbar_message(f"Delete failed: {exc}")
            return False
        state.path = None
        state.dirty = False
        self._tabs.setTabText(self._tabs.currentIndex(), "untitled")
        self._update_title()
        self._statusbar_message(f"Deleted {os.path.basename(path)}.")
        return True

    def _on_delete_current(self) -> bool:
        state = self._current_state()
        if state is None or state.path is None:
            self._statusbar_message("Delete requires a saved file.")
            return False
        if self._headless():
            return False
        answer = QMessageBox.question(self, "Delete File", f"Delete {state.path}?")
        if answer != QMessageBox.StandardButton.Yes:
            return False
        return self._delete_current_file()

    # ----------------------------------------------------------- search
    def _selection_for_find(self) -> str:
        """The active editor's selected text, or ``""`` when nothing is selected.

        Used to pre-fill the Find box: selecting a word then hitting
        Ctrl+F / Ctrl+H searches for exactly that selection.  Multi-line
        selections keep their line breaks (Scintilla uses ``\\u2029``).
        """
        state = self._current_state()
        if state is None:
            return ""
        text = state.editor.selectedText()
        if not text:
            return ""
        return text.replace("\u2029", "\n")

    def _on_find_replace(self) -> None:
        """Open the modeless find/replace dialog (stays open across actions)."""
        initial = self._selection_for_find() or self._find_needle
        dlg = FindReplaceDialog(self, initial_needle=initial)
        dlg.action_requested.connect(lambda action: self._do_search_action(action, dlg))
        # T14: recompute the match count whenever the query or options change.
        dlg.needle_changed.connect(lambda: self._refresh_find_status(dlg))
        self._find_dialog = dlg  # keep a reference so it is not garbage-collected
        dlg.show()
        self._refresh_find_status(dlg)

    def _refresh_find_status(self, dlg: FindReplaceDialog | None = None) -> tuple[int, int]:
        """T14: recount the dialog's query and update the count / current index.

        Returns ``(count, index)``.  The count comes from the pure
        ``find_all`` engine; the index is the 1-based match the caret sits on.
        """
        dlg = dlg or self._find_dialog
        if dlg is None:
            return (0, 0)
        state = self._current_state()
        if state is None:
            dlg.set_match_status(0, 0)
            self._set_match_status_label(0, 0)
            return (0, 0)
        matches = find_all(state.editor.text(), dlg.needle(), dlg.search_options())
        count = len(matches)
        start_line, start_index, _end_line, _end_index = state.editor.getSelection()
        cursor = state.editor.positionFromLineIndex(start_line, start_index)
        index = current_match_index([m.start for m in matches], cursor)
        dlg.set_match_status(count, index)
        self._set_match_status_label(count, index)
        return (count, index)

    def _on_replace(self) -> None:
        """Alias of find/replace -- the user picks Replace inside the dialog."""
        self._on_find_replace()

    def _do_search_action(self, action: str, dlg: FindReplaceDialog) -> None:
        state = self._current_state()
        if state is None:
            return
        needle = dlg.needle()
        if not needle:
            return
        opts = dlg.search_options()
        self._find_needle = needle
        self._find_opts = opts
        if action == FindReplaceDialog.ACTION_FIND_NEXT:
            self._find_forward(state, needle, opts, dlg.wrap())
        elif action == FindReplaceDialog.ACTION_FIND_PREV:
            self._find_backward(state, needle, opts, dlg.wrap())
        elif action == FindReplaceDialog.ACTION_REPLACE:
            self._replace_at_cursor(state, needle, dlg.replacement(), opts)
        elif action == FindReplaceDialog.ACTION_REPLACE_ALL:
            count = self._replace_all_in_editor(state, needle, dlg.replacement(), opts)
            self._statusbar_message(f"Replaced {count} occurrence(s).")
        # T14: the caret / document changed, so re-derive the match summary.
        self._refresh_find_status(dlg)

    def _find_forward(self, state: EditorState, needle: str, opts: SearchOptions, wrap: bool = True) -> bool:
        line, index = state.editor.getCursorPosition()
        return state.editor.findFirst(
            needle, opts.regex, opts.match_case, opts.whole_word, wrap, True, line, index, True
        )

    def _find_backward(self, state: EditorState, needle: str, opts: SearchOptions, wrap: bool = True) -> bool:
        line, index = state.editor.getCursorPosition()
        return state.editor.findFirst(
            needle, opts.regex, opts.match_case, opts.whole_word, wrap, False, line, index, True
        )

    def _replace_at_cursor(self, state: EditorState, needle: str, replacement: str, opts: SearchOptions) -> None:
        if self._find_forward(state, needle, opts, True):
            state.editor.replaceSelectedText(replacement)
            if not state.dirty:
                state.dirty = True
                self._update_title()
        else:
            QMessageBox.information(self, "Replace", f"'{needle}' not found.")

    def _replace_all_in_editor(self, state: EditorState, needle: str, replacement: str, opts: SearchOptions) -> int:
        editor = state.editor
        editor.beginUndoAction()
        count = 0
        max_iter = editor.lines() * 4 + 64  # guard against pathological self-matching
        while count < max_iter:
            if not self._find_forward(state, needle, opts, True):
                break
            editor.replaceSelectedText(replacement)
            count += 1
        editor.endUndoAction()
        if count:
            state.dirty = True
            self._update_title()
        return count

    def _find_next(self) -> bool:
        state = self._current_state()
        if state is None or not self._find_needle:
            return False
        found = self._find_forward(state, self._find_needle, self._find_opts, True)
        if not found:
            QMessageBox.information(self, "Find", f"'{self._find_needle}' not found.")
        return found

    def _find_previous(self) -> bool:
        """P0-7: find the previous occurrence from the caret (wrapping)."""
        state = self._current_state()
        if state is None or not self._find_needle:
            return False
        found = self._find_backward(state, self._find_needle, self._find_opts, True)
        if not found and not self._headless():
            QMessageBox.information(self, "Find", f"'{self._find_needle}' not found.")
        return found

    def _incremental_search_step(self, needle: str, opts: SearchOptions | None = None) -> bool:
        """P0-7: select the next match for ``needle`` from the caret."""
        state = self._current_state()
        if state is None or not needle:
            return False
        editor = state.editor
        line, col = editor.getCursorPosition()
        cursor = editor.positionFromLineIndex(line, col)
        match = match_from(editor.text(), needle, opts, cursor)
        if match is None:
            return False
        l1, c1 = editor.lineIndexFromPosition(match.start)
        l2, c2 = editor.lineIndexFromPosition(match.end)
        editor.setSelection(l1, c1, l2, c2)
        return True

    def _on_incremental_search(self) -> None:
        if self._headless():
            return
        initial = self._selection_for_find() or self._find_needle
        dlg = FindReplaceDialog(
            self, initial_needle=initial, show_replace=False
        )
        dlg.needle_changed.connect(
            lambda: self._incremental_search_step(dlg.needle(), dlg.search_options())
        )
        self._find_dialog = dlg
        dlg.show()

    # ------------------------------------------------------ find in files
    def _on_find_in_files(self) -> None:
        state = self._current_state()
        start_dir = str(Path(state.path).parent) if (state and state.path) else ""
        dlg = FindInFilesDialog(self, initial_needle=self._find_needle, initial_dir=start_dir)
        if not dlg.exec():
            return
        needle, root = dlg.needle(), dlg.directory()
        if not needle or not root:
            return
        if dlg.mode() == "replace":
            self._replace_in_files(
                root, needle, dlg.replacement(), dlg.search_options(), dlg.include_patterns()
            )
            return
        matches = find_in_files(root, needle, dlg.search_options(), dlg.include_patterns())
        self._show_search_results(matches, needle)

    def _replace_in_files(
        self,
        root: str,
        needle: str,
        replacement: str,
        opts: SearchOptions | None = None,
        includes: list[str] | None = None,
    ) -> tuple[int, int]:
        """P0-7: replace across files; returns ``(files_changed, total)``."""
        files_changed, total = replace_in_files(root, needle, replacement, opts, includes)
        self._statusbar_message(
            f"Replaced {total} occurrence(s) in {files_changed} file(s)."
        )
        return files_changed, total

    def _show_search_results(self, matches: list[FileMatch], needle: str) -> None:
        self._ensure_results_dock()
        assert self._results_list is not None
        self._results_list.clear()
        if not matches:
            self._results_list.addItem(f"No matches for '{needle}'.")
        else:
            for m in matches[:2000]:
                self._results_list.addItem(
                    f"{os.path.basename(m.path)}:{m.line_one_based}:{m.col_one_based}  {m.text}"
                )
        self._statusbar_message(f"{len(matches)} match(es) for '{needle}'.")

    def _ensure_results_dock(self) -> None:
        if self._results_list is not None:
            return
        self._results_list = QListWidget()
        self._results_list.itemDoubleClicked.connect(self._open_search_result)
        self._results_dock = QDockWidget("Find Results", self)
        self._results_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self._results_dock.setWidget(self._results_list)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self._results_dock)
        self._results_dock.show()

    def _show_in_results_dock(self, title: str, lines: list[str]) -> None:
        """Display ``lines`` in the bottom results dock (reused by Git panels)."""
        self._ensure_results_dock()
        if self._results_dock is not None:
            self._results_dock.setWindowTitle(title)
        assert self._results_list is not None
        self._results_list.clear()
        if not lines:
            lines = ["(empty)"]
        for line in lines[:2000]:
            self._results_list.addItem(line)

    def _open_search_result(self, item: QListWidgetItem) -> None:
        parts = item.text().split(":", 2)
        if len(parts) < 3:
            return
        name, line_str = parts[0], parts[1]
        for m_state in self._states:
            if m_state.path and os.path.basename(m_state.path) == name:
                m_state.editor.setCursorPosition(max(0, int(line_str) - 1), 0)
                m_state.editor.ensureCursorVisible()
                self._tabs.setCurrentWidget(m_state.editor)
                break

    def _statusbar_message(self, text: str) -> None:
        self.statusBar().showMessage(text)

    def _set_match_status_label(self, count: int, index: int) -> None:
        """T14: reflect the match count / current index in the status bar."""
        label = self._status_labels.get("match")
        if label is None:
            return
        if count <= 0:
            label.setText("No matches")
        elif 1 <= index <= count:
            label.setText(f"Match {index}/{count}")
        else:
            label.setText(f"{count} matches")

    def _sync_status_widget_visibility(self) -> None:
        """Show/hide the optional status widgets per ``status_widgets``."""
        for key, label in self._status_labels.items():
            if key == "cursor":
                continue  # the cursor position is always shown
            label.setVisible(bool(self._settings.status_widgets.get(key, True)))

    # ---------------------------------------------------------- formatting
    # ------------------------------------------------ P0-9: encoding convert
    def _on_convert_encoding(self, encoding: TextEncoding) -> None:
        """Re-encode the active document with ``encoding`` (writes new BOM)."""
        state = self._current_state()
        if state is None:
            return
        state.encoding = encoding
        state.bom = encoding_bom(encoding)
        state.dirty = True
        self._refresh_status_bar()
        self._update_title()
        self._statusbar_message(f"Encoding: {encoding_label(encoding)}")

    def _on_format_document(self) -> None:
        state = self._current_state()
        if state is None:
            return
        result = self._formatter.format_document(
            state.editor.text(), state.language_id, filename=state.path, show_user_messages=True
        )
        if result.ok and result.text != state.editor.text():
            state.editor.setText(result.text)
            state.dirty = True
            self._update_title()
        self._statusbar_message(result.message)
        if not result.ok:
            QMessageBox.information(self, "Format", result.message)

    # ------------------------------------------------ P0-5: bookmarks
    def _on_bookmark_toggle(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        line = editor.getCursorPosition()[0]
        on = editor.toggle_bookmark(line)
        self._statusbar_message("Bookmark set." if on else "Bookmark cleared.")

    def _on_bookmark_next(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        line = editor.getCursorPosition()[0]
        target = editor.next_bookmark(line)
        if target is None:
            self._statusbar_message("No bookmarks.")
            return
        editor.setCursorPosition(target, 0)
        editor.ensureCursorVisible()

    def _on_bookmark_prev(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        line = editor.getCursorPosition()[0]
        target = editor.prev_bookmark(line)
        if target is None:
            self._statusbar_message("No bookmarks.")
            return
        editor.setCursorPosition(target, 0)
        editor.ensureCursorVisible()

    def _on_bookmark_clear(self) -> None:
        state = self._current_state()
        if state is None:
            return
        count = state.editor.clear_bookmarks()
        self._statusbar_message(f"Cleared {count} bookmark(s).")

    # ------------------------------------------------ P0-6: matching brace
    def _matching_brace_offsets(self, editor):
        line, col = editor.getCursorPosition()
        caret = editor.positionFromLineIndex(line, col)
        return braces.matching_brace_for_caret(editor.text(), caret)

    def _on_go_to_matching_brace(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        found = self._matching_brace_offsets(editor)
        if found is None:
            self._statusbar_message("No matching brace.")
            return
        _bracket, target = found
        t_line, t_col = editor.lineIndexFromPosition(target)
        editor.setCursorPosition(t_line, t_col)
        editor.ensureCursorVisible()

    def _on_select_matching_braces(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        found = self._matching_brace_offsets(editor)
        if found is None:
            self._statusbar_message("No matching brace.")
            return
        bracket, target = found
        start, end = sorted((bracket, target))
        l1, c1 = editor.lineIndexFromPosition(start)
        l2, c2 = editor.lineIndexFromPosition(end + 1)
        editor.setSelection(l1, c1, l2, c2)

    def _on_go_to_line(self) -> None:
        state = self._current_state()
        if state is None:
            return
        text, ok = QInputDialog.getText(self, "Go to Line", "Line number:")
        if ok and text.isdigit():
            line = int(text) - 1
            state.editor.setCursorPosition(max(0, line), 0)
            state.editor.ensureCursorVisible()

    # ------------------------------------------------------------ view
    def _toggle_line_numbers(self, checked: bool) -> None:
        for s in self._states:
            if checked:
                s.editor.setMarginType(0, QsciScintilla.MarginType.NumberMargin)
                s.editor.refresh_line_number_width()
            else:
                # width 0 hides the margin regardless of type (there is no
                # BackgroundMargin MarginType in this binding).
                s.editor.setMarginWidth(0, 0)
        self._settings.show_line_numbers = checked
        self._save_settings()

    def _toggle_wrap(self, checked: bool) -> None:
        for s in self._states:
            mode = (
                QsciScintilla.WrapMode.WrapWord if checked else QsciScintilla.WrapMode.WrapNone
            )
            s.editor.setWrapMode(mode)
        self._settings.wrap_enabled = checked
        self._save_settings()

    def _toggle_always_on_top(self, checked: bool) -> None:
        self._apply_always_on_top(checked)
        # setWindowFlags() destroys the native widget; re-show it (it is
        # already visible when this comes from a user toggle).
        if self.isVisible():
            self.show()
        self._settings.always_on_top = checked
        self._save_settings()

    def _apply_always_on_top(self, checked: bool) -> None:
        """Apply the always-on-top window hint (T4).

        Uses ``setWindowFlag`` rather than ``setWindowFlags``: the latter
        recreates the native window from scratch and drops geometry, maximized
        state and any child widget reparenting.  After the flag flips, the
        window has to be re-shown and raised -- on X11 the StaysOnTop hint is
        only honoured once the window is mapped, which is why toggling the
        hint used to have no visible effect until the app was restarted.
        """
        hint = Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        try:
            self.setWindowFlag(hint, bool(checked))
        except AttributeError:  # pragma: no cover - older bindings
            flags = self.windowFlags()
            self.setWindowFlags(
                flags | hint if checked else flags & ~hint
            )
        if was_visible:
            self.show()
        self.raise_()
        self.activateWindow()

    # ---------------------------------------------------------- vim mode
    def _vim_mode_active(self) -> bool:
        """Whether Vim key handling is currently enabled."""
        return self._settings.vim_mode_enabled

    def _toggle_vim_mode(self, checked: bool) -> None:
        self._settings.vim_mode_enabled = checked
        # Leaving Vim mode (or entering afresh) clears any search highlight.
        self._vim.clear_highlight()
        # Restart the engine from NORMAL so a stale visual/insert state cannot
        # leak across a toggle.
        self._vim.state = VimState()
        self._save_settings()
        self._on_vim_status(
            self._vim.state.mode,
            "-- VIM MODE ON --" if checked else "-- NORMAL --",
        )

    def _on_vim_action(self, action: str) -> None:
        """Dispatch a window action requested by the Vim engine (T17)."""
        if action == "save":
            self._save_current()
        elif action == "quit":
            self._close_current_tab()
        elif action == "wq":
            self._save_current()
            self._close_current_tab()

    def _on_vim_status(self, mode: VimMode, message: str) -> None:
        """Surface the current Vim mode + engine message in the status bar."""
        self._vim_status_text = f"[{mode.value.upper()}] {message}"
        self._statusbar_message(self._vim_status_text)

    # -------------------------------------------------- show/hide symbols
    def _toggle_show_whitespace(self, checked: bool) -> None:
        self._settings.show_whitespace = checked
        for s in self._states:
            s.editor.set_show_whitespace(checked)
        self._save_settings()

    def _toggle_show_eol(self, checked: bool) -> None:
        self._settings.show_eol = checked
        for s in self._states:
            s.editor.set_show_eol(checked)
        self._save_settings()

    # ------------------------------------------------ P0-8: view switches
    def _toggle_fullscreen(self, checked: bool) -> None:
        self._fullscreen = checked
        if checked:
            self.showFullScreen()
        else:
            self.showNormal()

    def _toggle_distraction_free(self, checked: bool) -> None:
        self._distraction_free = checked
        self.menuBar().setVisible(not checked)
        self.statusBar().setVisible(not checked)
        if checked:
            self._distraction_hidden_docks = []
            for dock in (
                self._results_dock,
                self._diagnostics_dock,
                self._outline_dock,
                self._file_browser_dock,
            ):
                if dock is not None and not dock.isHidden():
                    self._distraction_hidden_docks.append(dock)
                    dock.hide()
        else:
            for dock in self._distraction_hidden_docks:
                dock.show()
            self._distraction_hidden_docks = []

    def _on_zoom_in(self) -> None:
        if self._zoom_level >= EDITOR_ZOOM_MAX:
            return
        self._zoom_level += 1
        for state in self._states:
            state.editor.zoomIn(1)
        self._statusbar_message(f"Zoom: {self._zoom_level:+d}")

    def _on_zoom_out(self) -> None:
        if self._zoom_level <= EDITOR_ZOOM_MIN:
            return
        self._zoom_level -= 1
        for state in self._states:
            state.editor.zoomOut(1)
        self._statusbar_message(f"Zoom: {self._zoom_level:+d}")

    def _on_zoom_restore(self) -> None:
        level = self._zoom_level
        for state in self._states:
            if level > 0:
                state.editor.zoomOut(level)
            elif level < 0:
                state.editor.zoomIn(-level)
        self._zoom_level = 0
        self._statusbar_message("Zoom restored.")

    def _toggle_indent_guides(self, checked: bool) -> None:
        self._indent_guides = checked
        for state in self._states:
            state.editor.setIndentationGuides(checked)

    def _on_hide_selected_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end, _has_sel = self._edit_selection_lines(editor)
        editor.hide_lines(start, end)
        self._statusbar_message("Lines hidden.")

    def _on_show_all_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        state.editor.show_all_lines()
        self._statusbar_message("All lines shown.")

    # ------------------------------------------------ P1-4: change history
    def _schedule_history_capture(self, editor) -> None:
        if editor not in self._history_pending:
            self._history_pending.append(editor)
        self._history_capture_timer.start()

    def _flush_change_history(self) -> None:
        """Capture the current text of editors with pending changes."""
        if self._history_capture_timer.isActive():
            self._history_capture_timer.stop()
        pending = list(self._history_pending)
        self._history_pending.clear()
        for editor in pending:
            state = self._state_for_editor(editor)
            if state is not None and not self._history_restoring:
                state.change_history.capture(editor.text(), editor.cursor_offset())

    def _restore_history_snapshot(self, state: EditorState, snapshot: tuple[str, int]) -> None:
        text, cursor = snapshot
        editor = state.editor
        self._history_restoring = True
        try:
            editor.setText(text)
            line, index = editor.lineIndexFromPosition(min(cursor, len(text)))
            editor.setCursorPosition(line, index)
        finally:
            self._history_restoring = False
        state.dirty = True
        self._update_title()

    def _on_change_history_prev(self) -> bool:
        state = self._current_state()
        if state is None:
            return False
        self._flush_change_history()
        snapshot = state.change_history.prev()
        if snapshot is None:
            self._statusbar_message("No earlier change.")
            return False
        self._restore_history_snapshot(state, snapshot)
        self._statusbar_message("Change history: previous.")
        return True

    def _on_change_history_next(self) -> bool:
        state = self._current_state()
        if state is None:
            return False
        self._flush_change_history()
        snapshot = state.change_history.next()
        if snapshot is None:
            self._statusbar_message("No later change.")
            return False
        self._restore_history_snapshot(state, snapshot)
        self._statusbar_message("Change history: next.")
        return True

    def _on_change_history_clear(self) -> None:
        state = self._current_state()
        if state is None:
            return
        state.change_history.clear()
        self._statusbar_message("Change history cleared.")

    # ------------------------------------------------ P1-3: macro recorder
    def _on_macro_start(self) -> None:
        self._macro_recorder.start()
        self._statusbar_message("Macro recording started.")

    def _on_macro_stop(self) -> None:
        self._macro_recorder.stop()
        self._statusbar_message(
            f"Macro recording stopped ({len(self._macro_recorder.steps)} step(s))."
        )

    def _on_macro_clear(self) -> None:
        self._macro_recorder.steps = []
        self._statusbar_message("Macro cleared.")

    def _on_macro_play(self) -> int:
        return self._play_macro()

    def _record_macro_key_event(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._macro_recorder.record_key("enter")
            return
        if key == Qt.Key.Key_Tab:
            self._macro_recorder.record_key("tab")
            return
        if key == Qt.Key.Key_Backspace:
            self._macro_recorder.record_key("backspace")
            return
        if key == Qt.Key.Key_Delete:
            self._macro_recorder.record_key("delete")
            return
        text = event.text()
        if text and text.isprintable():
            self._macro_recorder.record_text(text)

    def _play_macro(self) -> int:
        state = self._current_state()
        if state is None:
            return 0
        steps = list(self._macro_recorder.steps)
        if not steps:
            self._statusbar_message("No macro recorded.")
            return 0
        editor = state.editor
        editor.beginUndoAction()
        try:
            for step in steps:
                if step.kind == "text":
                    editor.insert_text(step.value)
                elif step.kind == "key":
                    self._play_macro_key(editor, step.value)
        finally:
            editor.endUndoAction()
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"Macro played ({len(steps)} step(s)).")
        return len(steps)

    @staticmethod
    def _play_macro_key(editor, name: str) -> None:
        if name == "enter":
            editor.insert_text("\n")
        elif name == "tab":
            editor.insert_text("\t")
        elif name == "backspace":
            if editor.selectedText():
                editor.replaceSelectedText("")
            else:
                pos = editor.cursor_offset()
                if pos > 0:
                    editor.apply_edit(pos - 1, pos, "")
        elif name == "delete":
            if editor.selectedText():
                editor.replaceSelectedText("")
            else:
                pos = editor.cursor_offset()
                if pos < len(editor.text()):
                    editor.apply_edit(pos, pos + 1, "")

    # ------------------------------------------------ P0-12: column/date/copy
    def _on_insert_datetime(self, mode: str, now=None) -> None:
        state = self._current_state()
        if state is None:
            return
        text = format_datetime(mode, now=now)
        editor = state.editor
        if editor.selectedText():
            editor.replaceSelectedText(text)
        else:
            editor.insert_text(text)
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"Inserted date/time: {text}")

    def _apply_column_editor(
        self,
        mode: str = "text",
        text: str = "",
        start: int = 1,
        step: int = 1,
        column: int = 0,
    ) -> bool:
        state = self._current_state()
        if state is None:
            return False
        editor = state.editor
        start_line, end_line, _has_sel = self._edit_selection_lines(editor)
        if mode == "numbers":
            new_text = coledit.column_fill_numbers(
                editor.text(), start_line, end_line, start=start, step=step, column=column
            )
        else:
            if not text:
                self._statusbar_message("Column editor: no text to insert.")
                return False
            new_text = coledit.column_insert(
                editor.text(), start_line, end_line, column=column, insert=text
            )
        if self._replace_document(state, new_text):
            self._statusbar_message("Column edit applied.")
            return True
        return False

    def _on_column_editor(self) -> None:
        state = self._current_state()
        if state is None:
            return
        if self._headless():
            return
        editor = state.editor
        _line, col = editor.getCursorPosition()
        dlg = ColumnEditorDialog(self, initial_column=col)
        if dlg.exec() != ColumnEditorDialog.DialogCode.Accepted:
            return
        self._apply_column_editor(**dlg.values())

    def _on_copy_selection(self) -> None:
        state = self._current_state()
        if state is None:
            return
        selected = state.editor.selectedText()
        if not selected:
            self._statusbar_message("No selection to copy.")
            return
        self.services.clipboard.set_text(selected)
        self._statusbar_message("Selection copied.")

    def _on_copy_marked_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        marked = editor.marked_lines()
        if not marked:
            self._statusbar_message("No marked lines.")
            return
        text = lineops.extract_lines(editor.text(), marked)
        self.services.clipboard.set_text(text)
        self._statusbar_message(f"Copied {len(marked)} marked line(s).")

    def _on_cut_marked_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        marked = editor.marked_lines()
        if not marked:
            self._statusbar_message("No marked lines.")
            return
        text = lineops.extract_lines(editor.text(), marked)
        self.services.clipboard.set_text(text)
        new_text = lineops.delete_lines(editor.text(), marked)
        if self._replace_document(state, new_text):
            editor.clear_marker_pens()
            self._statusbar_message(f"Cut {len(marked)} marked line(s).")

    # --------------------------------------------------------- language
    def _on_auto_detect_language(self) -> None:
        """Detect the language from path extension, then content heuristics."""
        state = self._current_state()
        if state is None:
            return
        result = detect_language(state.path, state.editor.text())
        self._apply_language(state, result.language, reason=result.reason)

    def _set_language(self, language_id: str) -> None:
        """Explicitly set a language by id (menu action)."""
        state = self._current_state()
        if state is None:
            return
        self._apply_language(state, language_id.lower())

    # ------------------------------------------------ P1-1: style configurator
    def _style_overrides_for(self, state: EditorState) -> dict:
        """Built-in defaults + the user's overrides for a state's language.

        Built-in defaults (e.g. YAML mapping keys are deep sea blue) come
        first so a user-set colour always wins.
        """
        language = state.language_id
        theme = getattr(self, "_theme", None)
        background = getattr(theme, "background", None)
        overrides = dict(builtin_language_style_defaults(language, background))
        overrides.update(self._settings.style_overrides.get(language, {}))
        return overrides

    def _apply_style_overrides_for(self, state: EditorState) -> None:
        state.editor.set_style_overrides(self._style_overrides_for(state))

    def _apply_style_overrides_all(self) -> None:
        for state in self._states:
            self._apply_style_overrides_for(state)

    def _apply_indent_for(self, state: EditorState) -> None:
        """Push the effective indentation step for a state's language."""
        state.editor.set_indent_width(
            effective_indent_width(self._settings, state.language_id)
        )

    def _apply_indent_all(self) -> None:
        for state in self._states:
            self._apply_indent_for(state)

    def _on_style_configurator(self) -> None:
        state = self._current_state()
        language = state.language_id if state is not None else "python"
        if self._headless():
            return
        dlg = StyleConfiguratorDialog(
            self, language_id=language, overrides=self._settings.style_overrides
        )
        if dlg.exec() != StyleConfiguratorDialog.DialogCode.Accepted:
            return
        self._settings.style_overrides = dlg.result_overrides()
        self._save_settings()
        self._apply_style_overrides_all()
        self._statusbar_message("Style overrides applied.")

    # ------------------------------------------------ P1-2: user defined languages
    def _udl_defs(self) -> list[UdlDefinition]:
        return [UdlDefinition.from_dict(item) for item in self._settings.udls]

    def _udl_by_id(self, udl_id: str) -> UdlDefinition | None:
        for defn in self._udl_defs():
            if defn.id == udl_id:
                return defn
        return None

    def _udl_for_path(self, path: str | None) -> UdlDefinition | None:
        if not path:
            return None
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        if not ext:
            return None
        for defn in self._udl_defs():
            if ext in defn.extensions:
                return defn
        return None

    def _lexer_for_language(self, language_id: str):
        if language_id.startswith("udl."):
            defn = self._udl_by_id(language_id)
            if defn is not None:
                return UdlLexer(defn)
        return LexerRegistry.lexer_for_name(language_id)

    def _language_display_name(self, language_id: str) -> str:
        if language_id.startswith("udl."):
            defn = self._udl_by_id(language_id)
            return defn.name if defn is not None else language_id
        return LexerRegistry.display_name(language_id)

    def _sync_extension_overrides(self) -> None:
        """Push the settings' extension->language list to the detectors.

        Both the core detector and the UI lexer registry honour the user's
        compatibility list; keeping them in sync (at startup and after the
        preferences dialog applies) means a freshly-added ``.hpp`` -> C++
        mapping takes effect on the next open without a restart.
        """
        mapping = dict(self._settings.extension_language_map or {})
        _set_extension_overrides(mapping)
        LexerRegistry.set_extension_overrides(mapping)

    def _resolve_language(self, path: str | None, text: str = ""):
        udl = self._udl_for_path(path)
        if udl is not None:
            return udl.id, self._lexer_for_language(udl.id), udl.name
        detected = detect_language(path, text)
        return (
            detected.language,
            LexerRegistry.lexer_for_name(detected.language),
            LexerRegistry.display_name(detected.language),
        )

    def _rebuild_language_menu(self) -> None:
        if self._language_menu is not None:
            self._language_menu.clear()
            self._build_language_menu(self._language_menu)

    def _save_udl(
        self,
        name: str,
        extensions,
        keywords,
        line_comment: str = "#",
        case_sensitive: bool = True,
        keyword_color: int | None = None,
        comment_color: int | None = None,
        string_color: int | None = None,
    ) -> UdlDefinition:
        base_id = make_udl_id(name)
        existing = {d.id for d in self._udl_defs()}
        uid = base_id
        suffix = 2
        while uid in existing:
            uid = f"{base_id}.{suffix}"
            suffix += 1
        payload: dict = {
            "id": uid,
            "name": name,
            "extensions": extensions,
            "keywords": keywords,
            "line_comment": line_comment,
            "case_sensitive": case_sensitive,
        }
        if keyword_color is not None:
            payload["keyword_color"] = keyword_color
        if comment_color is not None:
            payload["comment_color"] = comment_color
        if string_color is not None:
            payload["string_color"] = string_color
        defn = UdlDefinition.from_dict(payload)
        self._settings.udls = clean_udl_defs(self._settings.udls + [defn.to_dict()])
        self._save_settings()
        self._rebuild_language_menu()
        return self._udl_by_id(uid) or defn

    def _on_udl_manager(self) -> None:
        if self._headless():
            return
        dlg = UdlDialog(self)
        if dlg.exec() != UdlDialog.DialogCode.Accepted:
            return
        values = dlg.values()
        if not values["name"]:
            self._statusbar_message("UDL name is required.")
            return
        defn = self._save_udl(**values)
        self._statusbar_message(f"User defined language: {defn.name}")

    def _delete_udl(self, udl_id: str) -> bool:
        existing = self._udl_defs()
        remaining = [d.to_dict() for d in existing if d.id != udl_id]
        if len(remaining) == len(existing):
            return False
        self._settings.udls = clean_udl_defs(remaining)
        self._save_settings()
        self._rebuild_language_menu()
        for state in self._states:
            if state.language_id == udl_id:
                self._apply_language(state, "plain text")
        return True

    def _apply_language(self, state: EditorState, language_id: str, reason: str = "") -> None:
        lexer = self._lexer_for_language(language_id)
        state.editor.set_lexer(lexer)
        state.language_id = language_id
        state.lexer_name = self._language_display_name(language_id)
        if lexer is not None:
            state.editor.set_theme(self._theme)
        # T1/T6: a fresh lexer drops the font and fold chrome again.
        state.editor.apply_font(self._editor_font())
        self._apply_fold_style(state)
        self._apply_style_overrides_for(state)
        self._apply_indent_for(state)
        self._check_language_action(language_id)
        if self._fold_mode == FoldMode.INDENT:
            recompute_indent_folds(state.editor)
        self._refresh_status_bar()
        self._refresh_diagnostics()
        # T19: the outline depends on the language.
        self._refresh_outline()
        if reason:
            self._statusbar_message(f"Language: {state.lexer_name} ({reason})")

    def _check_language_action(self, language_id: str) -> None:
        action = self._language_actions.get(language_id)
        if action is not None:
            action.setChecked(True)

    # ------------------------------------------------- T12: grouped language menu
    def _build_language_menu(self, language_menu: QMenu) -> None:
        """T12: rebuild the Language menu as A-Z (+ '#') sub-menus.

        Language ids are grouped by the first letter of their display name. The
        flat ``_language_actions`` id -> QAction map is kept so
        :meth:`_check_language_action` and the exclusive action group still work.
        """
        self._language_menu = language_menu
        self._language_group = QActionGroup(self)
        self._language_group.setExclusive(True)
        self._language_actions = {}
        self._language_submenus = {}
        groups = group_items_by_first_letter(
            LexerRegistry.ids(), lambda lang_id: LexerRegistry.display_name(lang_id)
        )
        self._language_groups = {key: list(value) for key, value in groups.items()}
        for letter, lang_ids in groups.items():
            submenu = language_menu.addMenu(letter)
            self._language_submenus[letter] = submenu
            for lang_id in lang_ids:
                act = self._add_action(
                    submenu,
                    LexerRegistry.display_name(lang_id),
                    None,
                    lambda _=False, i=lang_id: self._set_language(i),
                    checkable=True,
                )
                self._language_actions[lang_id] = act
                self._language_group.addAction(act)
        # P1-2: user-defined languages submenu.
        udls = self._udl_defs()
        if udls:
            udl_menu = language_menu.addMenu("User &Defined Languages")
            self._language_submenus["uda"] = udl_menu
            for defn in udls:
                act = self._add_action(
                    udl_menu,
                    defn.name,
                    None,
                    lambda _=False, i=defn.id: self._set_language(i),
                    checkable=True,
                )
                self._language_actions[defn.id] = act
                self._language_group.addAction(act)

    # ----------------------------------------------------------- folding
    def _set_fold_mode(self, mode: FoldMode) -> None:
        self._fold_mode = mode
        for s in self._states:
            enable_folding(s.editor, mode, fold_lines=self._settings.fold_lines_enabled)
            self._apply_fold_style(s)

    def _on_fold_all(self) -> None:
        for s in self._states:
            fold_all(s.editor)

    def _on_unfold_all(self) -> None:
        for s in self._states:
            unfold_all(s.editor)

    # ---------------------------------------------------- token highlights
    def _on_style_all_occurrences(self) -> None:
        state = self._current_state()
        if state is None:
            return
        token = token_at_cursor(state.editor)
        if not token:
            self._statusbar_message("No token under cursor to highlight.")
            return
        state.highlight_store.add(token)
        apply_highlights(state.editor, state.highlight_store)
        self._statusbar_message(f"Styled all occurrences of '{token}'.")

    def _style_token_with_color(self, token: str, color: int) -> str:
        """Create or update the highlight rule for ``token``. Returns the verb."""
        state = self._current_state()
        if state is None:
            return ""
        rule_id, created = state.highlight_store.set_or_update(token, color)
        apply_highlights(state.editor, state.highlight_store)
        return "Styled" if created else "Recoloured"

    def _on_style_all_occurrences_with_color(self) -> None:
        """T2: style a token with an explicitly chosen highlight colour."""
        state = self._current_state()
        if state is None:
            return
        token = token_at_cursor(state.editor)
        if not token:
            self._statusbar_message("No token under cursor to highlight.")
            return
        existing = state.highlight_store.find(token)
        initial = existing.color if existing else self._settings.highlight_color
        colour = choose_highlight_color(self, initial)
        if colour is None:
            return
        verb = self._style_token_with_color(token, colour)
        self._statusbar_message(
            f"{verb} all occurrences of '{token}' ({color_to_hex(colour)})."
        )

    def _on_recolor_current_token(self) -> None:
        """T2: update the colour of an already highlighted token."""
        state = self._current_state()
        if state is None:
            return
        token = token_at_cursor(state.editor)
        rule = state.highlight_store.find(token) if token else None
        if rule is None:
            self._statusbar_message("The token under the cursor is not highlighted.")
            return
        initial = rule.color
        colour = choose_highlight_color(self, initial)
        if colour is None:
            return
        if state.highlight_store.recolor(token, colour):
            apply_highlights(state.editor, state.highlight_store)
            self._statusbar_message(f"Updated '{token}' highlight to {color_to_hex(colour)}.")

    def _on_clear_current_token_highlight(self) -> None:
        """T2: remove the highlight of the token under the cursor only."""
        state = self._current_state()
        if state is None:
            return
        token = token_at_cursor(state.editor)
        if not token:
            self._statusbar_message("No token under cursor to clear.")
            return
        if state.highlight_store.remove_token(token):
            apply_highlights(state.editor, state.highlight_store)
            self._statusbar_message(f"Cleared the highlight of '{token}'.")
        else:
            self._statusbar_message("The token under the cursor is not highlighted.")

    def _on_highlight_current_word(self) -> None:
        # Alias that keeps a single persistent highlight under the caret.
        self._on_style_all_occurrences()

    def _on_clear_token_highlights(self) -> None:
        state = self._current_state()
        if state is None:
            return
        state.highlight_store.clear()
        apply_highlights(state.editor, state.highlight_store)
        self._statusbar_message("Token highlights cleared.")

    # ------------------------------------------------ editor context menu
    def _editor_context_menu(self, editor) -> QMenu:
        """Build the text-area right-click menu (edit + token highlight + marker)."""
        menu = editor.createStandardContextMenu()
        menu.addSeparator()
        for label, slot in (
            ("Style All Occurrences of Token", self._on_style_all_occurrences),
            ("Style All Occurrences with Colour...", self._on_style_all_occurrences_with_color),
            ("Recolor Current Token Highlight...", self._on_recolor_current_token),
            ("Highlight Current Word Under Cursor", self._on_highlight_current_word),
            ("Clear Current Token Highlight", self._on_clear_current_token_highlight),
            ("Clear Token Highlights", self._on_clear_token_highlights),
        ):
            act = menu.addAction(label)
            act.triggered.connect(lambda _=False, fn=slot: fn())
        menu.addSeparator()
        marker_menu = menu.addMenu("Marker Pen")
        self._populate_marker_pen_menu(marker_menu, with_shortcuts=False)
        return menu

    def _on_editor_context_menu(self, editor, pos) -> None:
        """Show the editor context menu (activates the clicked tab first)."""
        for index, state in enumerate(self._states):
            if state.editor is editor:
                if self._tabs.currentIndex() != index:
                    self._tabs.setCurrentIndex(index)
                break
        if self._headless():
            return
        menu = self._editor_context_menu(editor)
        menu.exec(editor.mapToGlobal(pos))
        menu.deleteLater()

    # --------------------------------------------- T8: marker pen
    def _populate_marker_pen_menu(self, menu: QMenu, with_shortcuts: bool = False) -> None:
        """Fill a Marker Pen menu (used by Search menu and the editor context menu)."""

        def add(label: str, shortcut, slot) -> None:
            if with_shortcuts:
                self._add_action(menu, label, shortcut, slot)
            else:
                act = menu.addAction(label.replace("&", ""))
                act.triggered.connect(lambda _=False, fn=slot: fn())

        add("Mark/Unmark &Current Line", "Ctrl+K", self._on_marker_pen_toggle_current)
        add("Mark/Unmark &Word Under Cursor", None, self._on_marker_mark_word)
        add("Mark/Unmark &Selection", None, self._on_marker_mark_selection)
        add("Mark/Unmark &Paragraph", None, self._on_marker_mark_paragraph)
        menu.addSeparator()
        colours_menu = menu.addMenu("Marker &Colours")
        for name, colour in MARKER_COLOR_PRESETS:
            act = colours_menu.addAction(name)
            act.triggered.connect(
                lambda _=False, c=colour: self._on_marker_color_selected(c)
            )
        menu.addSeparator()
        add("Clear &All Marker Pens", None, self._on_marker_pen_clear_all)
        add("Clear Marker &Text Highlights", None, self._on_marker_text_clear)
        add("Copy &Marked Lines", None, self._on_copy_marked_lines)
        add("C&ut Marked Lines", None, self._on_cut_marked_lines)

    def _on_marker_pen_toggle_current(self) -> None:
        """Mark/unmark the line the caret is on with the marker pen."""
        state = self._current_state()
        if state is None:
            return
        line = state.editor.current_line_0based()
        on = state.editor.toggle_marker_pen(line)
        self._statusbar_message(
            f"Marker pen {'on' if on else 'off'} for line {line + 1}."
        )

    def _on_marker_pen_clear_all(self) -> None:
        """Erase every marker pen mark (lines + text ranges) in the current tab."""
        state = self._current_state()
        if state is None:
            return
        removed = state.editor.clear_marker_pens()
        text_removed = len(state.marker_text)
        state.marker_text.clear()
        self._apply_marker_text_highlights(state)
        self._statusbar_message(
            f"Cleared {removed} marker pen line(s), {text_removed} text mark(s)."
        )

    # -- text-range marker highlights (word / selection / paragraph) -------
    def _marker_text_color(self) -> int:
        return self._settings.marker_pen_color or DEFAULT_MARKER_PEN_COLOR

    def _apply_marker_text_highlights(self, state: EditorState) -> int:
        return apply_marker_text_highlights(
            state.editor, state.marker_text, self._settings.marker_pen_alpha
        )

    def _toggle_marker_text_range(self, start: int, end: int) -> bool | None:
        state = self._current_state()
        if state is None:
            return None
        if end <= start:
            self._statusbar_message("Nothing to mark.")
            return None
        on = state.marker_text.toggle(start, end, self._marker_text_color())
        self._apply_marker_text_highlights(state)
        self._statusbar_message("Text marked." if on else "Text mark removed.")
        return on

    def _on_marker_mark_word(self) -> None:
        state = self._current_state()
        if state is None:
            return
        rng = word_range_at_cursor(state.editor)
        if rng is None:
            self._statusbar_message("No word under cursor to mark.")
            return
        self._toggle_marker_text_range(*rng)

    def _on_marker_mark_selection(self) -> None:
        state = self._current_state()
        if state is None:
            return
        rng = selection_range(state.editor)
        if rng is None:
            self._statusbar_message("Select text to mark.")
            return
        self._toggle_marker_text_range(*rng)

    def _on_marker_mark_paragraph(self) -> None:
        state = self._current_state()
        if state is None:
            return
        rng = paragraph_range(state.editor)
        if rng is None:
            self._statusbar_message("Nothing to mark in this paragraph.")
            return
        self._toggle_marker_text_range(*rng)

    def _on_marker_text_clear(self) -> None:
        state = self._current_state()
        if state is None:
            return
        count = len(state.marker_text)
        state.marker_text.clear()
        self._apply_marker_text_highlights(state)
        self._statusbar_message(f"Cleared {count} marker text highlight(s).")

    def _on_marker_color_selected(self, color: int) -> None:
        colour = normalize_color(color, DEFAULT_MARKER_PEN_COLOR) or DEFAULT_MARKER_PEN_COLOR
        self._settings.marker_pen_color = colour
        self._save_settings()
        self._apply_marker_pen_style()
        # F: keep the marker toolbar icons + colour well in sync with the pen.
        if getattr(self, "_highlight_toolbar", None) is not None:
            self._apply_toolbar_icons()
        self._statusbar_message(f"Marker pen colour: {color_to_hex(colour)}.")

    def _apply_marker_pen_style(self, state: EditorState | None = None) -> None:
        """T8: push the pen colour / opacity onto the editor(s)."""
        states = [state] if state is not None else list(self._states)
        for s in states:
            s.editor.setup_marker_pen(
                self._settings.marker_pen_color or DEFAULT_MARKER_PEN_COLOR,
                self._settings.marker_pen_alpha,
            )
            apply_marker_text_highlights(
                s.editor, s.marker_text, self._settings.marker_pen_alpha
            )

    # ------------------------------------------------ T13: line labels
    def _on_line_label_add(self) -> None:
        """Add a line label on the line the caret is on."""
        state = self._current_state()
        if state is None:
            return
        line = state.editor.current_line_0based()
        state.editor.set_line_label(line, self._settings.line_label_color)
        self._statusbar_message(f"Line label added at line {line + 1}.")

    def _on_line_label_clear(self) -> None:
        """Clear the line label on the line the caret is on."""
        state = self._current_state()
        if state is None:
            return
        line = state.editor.current_line_0based()
        if state.editor.clear_line_label(line):
            self._statusbar_message(f"Line label cleared at line {line + 1}.")
        else:
            self._statusbar_message(f"No line label at line {line + 1}.")

    def _on_line_label_clear_all(self) -> None:
        """Erase every line label in the current tab."""
        state = self._current_state()
        if state is None:
            return
        removed = state.editor.clear_all_line_labels()
        self._statusbar_message(f"Cleared {removed} line label(s).")

    def _apply_line_label_style(self, state: EditorState | None = None) -> None:
        """T13: push the line-label colour onto the editor(s)."""
        states = [state] if state is not None else list(self._states)
        for s in states:
            s.editor.setup_line_labels(
                self._settings.line_label_color or DEFAULT_LINE_LABEL_COLOR
            )

    def _apply_symbol_style(self, state: EditorState | None = None) -> None:
        """T18: push the whitespace / end-of-line glyph switches onto the editor(s)."""
        states = [state] if state is not None else list(self._states)
        for s in states:
            s.editor.set_show_whitespace(self._settings.show_whitespace)
            s.editor.set_show_eol(self._settings.show_eol)
            s.editor.set_whitespace_size(self._settings.whitespace_size)

    # --------------------------------------------- T9: LLM integration
    def _llm_settings_file(self) -> Path:
        return (
            self.services.path.get_app_path(PathScope.CONFIG, APP_NAME)
            / "llm-settings.json"
        )

    def _save_llm_store(self) -> None:
        try:
            self._llm_store.save(self._llm_settings_file())
        except OSError:  # pragma: no cover - config dir not writable
            pass

    def _on_llm_settings(self) -> None:
        """Open the LLM provider configuration dialog (modal on desktop)."""
        from .llm_dialog import LLMSettingsDialog

        dialog = LLMSettingsDialog(self._llm_store.config, self)
        if self._headless():
            # Tests drive result_config() directly; a modal exec() would block.
            self._statusbar_message("LLM settings dialog opened (headless).")
            return
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._llm_store.config = dialog.result_config()
            self._save_llm_store()
            cfg = self._llm_store.config
            first = cfg.model_names()[0] if cfg.model_names() else "?"
            self._statusbar_message(
                f"LLM configured: {cfg.protocol} / {first}"
                + (f" (+{len(cfg.model_names()) - 1} fallback)" if len(cfg.model_names()) > 1 else "")
            )

    def _on_run_llm_rule_dialog(self) -> None:
        """Pick a rule by name and run it (headless-friendly)."""
        names = self._llm_store.all_rules_names()
        if self._headless():
            # QInputDialog would block offscreen; tests call _run_llm_rule directly.
            if names:
                self._on_run_llm_rule(names[0])
            return
        chosen, ok = QInputDialog.getItem(self, "Run LLM Rule", "Rule:", names, 0, False)
        if ok and chosen:
            self._on_run_llm_rule(chosen)

    def _on_run_llm_rule(self, rule_name: str) -> None:
        """Run a prompt rule on the current tab off the GUI thread.

        KB261227 phase 4: on the desktop the run dialog opens first (edit
        the prompt / add context / pick the output target); headless keeps
        the direct synchronous path for tests.
        """
        if not self._llm_store.config.configured:
            self._statusbar_message(
                "No API key configured. Open Tools > AI > LLM Settings..."
            )
            return
        rule = self._llm_store.rule(rule_name)
        if rule is None:
            self._statusbar_message(f"Unknown LLM rule: {rule_name}")
            return
        overrides: dict = {}
        if self._headless():
            # Tests call the synchronous path directly; the worker's
            # async signal delivery would race the assertions.
            try:
                result = self._run_llm_rule(rule_name)
            except LLMError as exc:
                self._statusbar_message(str(exc))
                return
            self._statusbar_message(result)
            return
        from .llm_run_dialog import LLMRunDialog

        state = self._current_state()
        source = self._llm_source_text(state) if state else ""
        dialog = LLMRunDialog(
            rule,
            self._llm_store.all_rules(),
            source_preview=source,
            output_target=self._llm_store.output_target,
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        outcome = dialog.result_run()
        overrides = {
            "system_prompt": outcome["system_prompt"],
            "extra_context": outcome["extra_context"],
            "output": outcome["output"],
        }
        if outcome["remember"]:
            self._llm_store.output_target = outcome["output"]
            self._save_llm_store()
        worker = LLMWorker(
            lambda: self._run_llm_rule(rule_name, **overrides), self
        )
        worker.succeeded.connect(lambda text: self._statusbar_message(f"LLM: {text}"))
        worker.failed.connect(lambda msg: self._statusbar_message(f"LLM failed: {msg}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()
        self._statusbar_message("LLM request in progress...")
        self._llm_worker = worker  # keep a reference until finished

    def _run_llm_rule(
        self,
        rule_name: str,
        chat_fn=None,
        system_prompt: str | None = None,
        extra_context: str = "",
        output: str | None = None,
    ) -> str:
        """Apply a rule synchronously (the testable seam). Returns a status msg.

        ``chat_fn`` may be injected for tests; defaults to the failover
        orchestrator.  ``system_prompt`` / ``extra_context`` / ``output``
        override the stored rule (the run-dialog's edits).
        """
        state = self._current_state()
        if state is None:
            return "No active document."
        rule = self._llm_store.rule(rule_name)
        if rule is None:
            return f"Unknown LLM rule: {rule_name}"
        if system_prompt is not None:
            from dataclasses import replace

            rule = replace(rule, system_prompt=system_prompt)
        if output is not None:
            from dataclasses import replace

            rule = replace(rule, output=output)
        source = self._llm_source_text(state)
        if not source.strip():
            return "Nothing to process (empty selection / document)."

        messages = []
        if rule.system_prompt:
            messages.append({"role": "system", "content": rule.system_prompt})
        user_content = source
        if extra_context:
            user_content = f"{source}\n\n{extra_context}"
        messages.append({"role": "user", "content": user_content})

        if chat_fn is not None:
            result = chat_fn(self._llm_store.config, messages)
        else:
            result = run_with_failover(self._llm_store.config, messages)
        self._apply_llm_output(state, rule, result)
        return f"Applied LLM rule '{rule.name}'."

    def _llm_source_text(self, state: EditorState) -> str:
        """The selection if any, else the whole document (normalised to \\n)."""
        editor = state.editor
        if editor.hasSelectedText():
            return editor.selectedText()
        return editor.text()

    def _apply_llm_output(self, state: EditorState, rule, result: str) -> None:
        """Place the LLM output back into the document per the rule's mode.

        KB261227 phase 4 modes:
        * ``insert``      -- insert at the caret / after the selection.
        * ``replace``     -- replace the selection, else the whole document.
        * ``markdown``    -- convert the document (restyle as Markdown).
        * ``new_doc``     -- open the result in a fresh untitled tab.
        * ``smart``       -- selection: replace it; whole doc: open new tab.
        """
        from ..core.llm_config import (
            OUTPUT_INSERT,
            OUTPUT_MARKDOWN,
            OUTPUT_NEW_DOC,
            OUTPUT_REPLACE,
            OUTPUT_SMART,
        )

        editor = state.editor
        output = rule.output
        if output == OUTPUT_SMART:
            output = OUTPUT_REPLACE if editor.hasSelectedText() else OUTPUT_NEW_DOC
        if output == OUTPUT_NEW_DOC:
            new_state = self._new_tab()
            new_state.editor.setText(result)
            new_state.dirty = True
            if rule.output == OUTPUT_MARKDOWN or "markdown" in rule.name.lower():
                self._apply_language(new_state, "markdown")
            self._update_title()
            return
        if output == OUTPUT_INSERT:
            editor.beginUndoAction()
            editor.insert(result)
            editor.endUndoAction()
            return
        # replace (whole document or the selection), or markdown (whole doc).
        editor.beginUndoAction()
        if editor.hasSelectedText() and output != OUTPUT_MARKDOWN:
            editor.replaceSelectedText(result)
        else:
            editor.setText(result)
        editor.endUndoAction()
        if output == OUTPUT_MARKDOWN:
            # restyle the (replaced) document as Markdown.
            self._apply_language(state, "markdown")

    # --------------------------------------------- diagnostics (M4)
    def _refresh_diagnostics(self) -> None:
        """Recompute diagnostics for the current tab and repaint squiggles."""
        state = self._current_state()
        if state is None:
            return
        # M7: live diagnostics are suspended for large files to stay responsive.
        if state.path and state.path in self._large_file_ids:
            return
        items = self._manager.diagnostics(state.language_id, state.editor.text())
        state.editor.show_diagnostics(items)
        self._update_diagnostics_panel(items)

    def _ensure_diagnostics_dock(self) -> None:
        if self._diagnostics_list is not None:
            return
        self._diagnostics_list = QListWidget()
        self._diagnostics_list.itemDoubleClicked.connect(self._open_diagnostic)
        self._diagnostics_dock = QDockWidget("Diagnostics", self)
        self._diagnostics_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
        )
        self._diagnostics_dock.setWidget(self._diagnostics_list)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self._diagnostics_dock)
        self._diagnostics_dock.show()

    def _update_diagnostics_panel(self, items) -> None:
        if self._diagnostics_list is None:
            return
        self._diagnostics_list.clear()
        for item in items:
            line = item.range.start.line + 1
            col = item.range.start.character + 1
            list_item = QListWidgetItem(
                f"[{item.severity.upper()}] line {line}, col {col}: {item.message}"
            )
            list_item.setData(Qt.ItemDataRole.UserRole, item)
            self._diagnostics_list.addItem(list_item)
        if not items:
            self._diagnostics_list.addItem("No diagnostics.")

    def _open_diagnostic(self, item: QListWidgetItem) -> None:
        diag = item.data(Qt.ItemDataRole.UserRole)
        if diag is not None:
            self._jump_to_position(
                self._current_state(), diag.range.start.line, diag.range.start.character
            )

    def _toggle_diagnostics_panel(self, checked: bool) -> None:
        if checked:
            self._ensure_diagnostics_dock()
            self._refresh_diagnostics()
        elif self._diagnostics_dock is not None:
            self._diagnostics_dock.hide()

    # ------------------------------------------------ T19: outline panel
    def _ensure_outline_dock(self) -> None:
        if self._outline_panel is not None:
            return
        self._outline_panel = OutlinePanel()
        self._outline_panel.navigate.connect(self._on_outline_navigate)
        self._outline_dock = QDockWidget("Outline", self)
        self._outline_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
        )
        self._outline_dock.setWidget(self._outline_panel)
        # KB261227 phase 3: both panels dock on the SAME side and tabify,
        # so the user switches File Browser / Outline with tabs.
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._outline_dock)
        if self._file_browser_dock is not None:
            self.tabifyDockWidget(self._outline_dock, self._file_browser_dock)
            self._file_browser_dock.show()
        self._outline_dock.show()

    def _toggle_outline(self, checked: bool) -> None:
        self._settings.outline_visible = checked
        self._apply_outline_state(checked)
        self._save_settings()

    def _apply_outline_state(self, enabled: bool) -> None:
        if enabled:
            self._ensure_outline_dock()
            self._refresh_outline()
        elif self._outline_dock is not None:
            self._outline_dock.hide()
        if self._outline_action is not None:
            self._outline_action.setChecked(enabled)

    def _refresh_outline(self) -> None:
        if self._outline_panel is None or not self._settings.outline_visible:
            return
        state = self._current_state()
        if state is None:
            return
        # M7: large files suspend analysis to stay responsive.
        if state.path and state.path in self._large_file_ids:
            return
        self._outline_panel.refresh(state.editor.text(), state.language_id)

    def _on_outline_navigate(self, line: int) -> None:
        self._jump_to_position(self._current_state(), line, 0)

    # --------------------------------------- language services (M4)
    def _uri_for(self, state: EditorState) -> str:
        return path_to_uri(state.path) if state.path else ""

    def _jump_to_position(self, state: EditorState | None, line: int, col: int) -> None:
        if state is None:
            return
        state.editor.setCursorPosition(max(0, line), max(0, col))
        state.editor.ensureCursorVisible()
        self._tabs.setCurrentWidget(state.editor)

    def _on_go_to_definition(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        loc = self._manager.definition(
            state.language_id, state.editor.text(), line, col, uri=self._uri_for(state)
        )
        if loc is None:
            self._statusbar_message("No definition found.")
            return
        self._jump_to_position(state, loc.range.start.line, loc.range.start.character)
        self._statusbar_message("Jumped to definition.")

    def _on_find_references(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        ranges = self._manager.references(
            state.language_id, state.editor.text(), line, col
        )
        if not ranges:
            self._statusbar_message("No references found.")
            return
        count = state.editor.show_references(ranges)
        target = next(
            (r for r in ranges if (r.start.line, r.start.character) > (line, col)),
            ranges[0],
        )
        self._jump_to_position(state, target.start.line, target.start.character)
        self._statusbar_message(f"{count} reference(s).")

    def _on_rename_symbol(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        name = identifier_at(state.editor.text(), line, col)
        if not name:
            self._statusbar_message("No symbol under cursor to rename.")
            return
        new_name, ok = QInputDialog.getText(
            self, "Rename Symbol", f"Rename '{name}' to:", text=name
        )
        if ok and new_name.strip():
            self._apply_rename(state, line, col, new_name.strip())

    def _apply_rename(self, state: EditorState, line: int, col: int, new_name: str) -> None:
        uri = self._uri_for(state)
        edit = self._manager.rename(
            state.language_id, state.editor.text(), line, col, new_name, uri=uri
        )
        edits = edit.changes.get(uri, [])
        if not edits:
            self._statusbar_message("Nothing to rename.")
            return
        self._apply_edits_to_editor(state.editor, edits)
        if not state.dirty:
            state.dirty = True
            self._update_title()
        self._refresh_diagnostics()
        self._statusbar_message(f"Renamed symbol to '{new_name}'.")

    def _apply_edits_to_editor(self, editor: Editor, edits: list) -> None:
        """Apply offset edits from last to first so positions stay valid."""
        ordered = sorted(
            edits,
            key=lambda e: (e.range.start.line, e.range.start.character),
            reverse=True,
        )
        editor.beginUndoAction()
        for edit in ordered:
            s, e = edit.range.start, edit.range.end
            if (s.line, s.character) == (e.line, e.character):
                editor.setCursorPosition(s.line, s.character)
                editor.insert(edit.new_text)
            else:
                editor.setSelection(s.line, s.character, e.line, e.character)
                editor.replaceSelectedText(edit.new_text)
        editor.endUndoAction()
        editor.refresh_line_number_width()

    def _on_show_symbols(self) -> None:
        state = self._current_state()
        if state is None:
            return
        symbols = self._manager.symbols(state.language_id, state.editor.text())
        if not symbols:
            self._statusbar_message("No symbols in document.")
            return
        self._symbols_dialog = SymbolsDialog(self, symbols)
        self._symbols_dialog.symbol_selected.connect(self._on_symbol_selected)
        self._symbols_dialog.show()

    def _on_symbol_selected(self, symbol) -> None:
        state = self._current_state()
        if state is None:
            return
        self._jump_to_position(state, symbol.range.start.line, symbol.range.start.character)

    def _on_show_hover(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        info = self._manager.hover(
            state.language_id, state.editor.text(), line, col, uri=self._uri_for(state)
        )
        if info is None:
            self._statusbar_message("No hover info.")
            return
        state.editor.show_hover(info.contents)

    def _on_show_completions(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        items = self._manager.completions(
            state.language_id, state.editor.text(), line, col
        )
        if not items:
            self._statusbar_message("No completions.")
            return
        state.completion_items = items
        if not state.editor.show_completions([it.label for it in items]):
            self._statusbar_message("No completions.")

    def _on_completion_activated(self, editor: Editor, text: str) -> None:
        state = self._state_for_editor(editor)
        if state is None:
            return
        item = next((it for it in state.completion_items if it.label == text), None)
        if item is None:
            editor.insert(text)
            return
        if item.kind == "snippet" and item.snippet:
            entry = self._snippet_store.entry(text)
            if entry is None:
                editor.insert(text)
                return
            self._insert_snippet(state, entry)
            return
        line, col = editor.getCursorPosition()
        line_text = editor.text(line)
        start = col
        while start > 0 and (line_text[start - 1].isalnum() or line_text[start - 1] in "_$"):
            start -= 1
        if start != col:
            editor.setSelection(line, start, line, col)
        editor.replaceSelectedText(item.insertion())
        if not state.dirty:
            state.dirty = True
            self._update_title()
        self._refresh_diagnostics()

    def _on_quick_fixes(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        diags = self._manager.diagnostics(state.language_id, state.editor.text())
        actions = self._manager.code_actions(
            state.language_id, state.editor.text(), line, col, diags,
            uri=self._uri_for(state),
        )
        if not actions:
            self._statusbar_message("No quick fixes available.")
            return
        self._quickfix_dialog = QuickFixDialog(self, actions)
        self._quickfix_dialog.actions_requested.connect(self._apply_quick_fixes)
        self._quickfix_dialog.show()

    def _apply_quick_fixes(self, actions: list) -> None:
        state = self._current_state()
        if state is None:
            return
        text = state.editor.text()
        merged: dict[tuple, object] = {}
        for action in actions:
            for edit in action.edits:
                key = (
                    edit.range.start.line,
                    edit.range.start.character,
                    edit.range.end.line,
                    edit.range.end.character,
                )
                merged[key] = edit
        edits = list(merged.values())
        if not edits:
            return
        new_text = apply_edits(text, edits)
        if new_text == text:
            return
        state.editor.setText(new_text)
        state.dirty = True
        self._update_title()
        self._refresh_diagnostics()
        self._statusbar_message(f"Applied {len(edits)} edit(s).")

    # ----------------------------------------------------------- snippets
    def _snippet_variables(self, state: EditorState) -> dict[str, str]:
        return default_variables(filename=state.path)

    def _on_insert_snippet(self) -> None:
        state = self._current_state()
        if state is None:
            return
        entries = self._snippet_store.language_snippets(state.language_id)
        if not entries:
            self._statusbar_message(
                f"No snippets for {state.lexer_name or state.language_id}."
            )
            return
        if self._headless():  # pragma: no cover - offscreen has no modal popup
            entry = entries[0]
        else:
            dlg = SnippetInsertDialog(
                self,
                entries=entries,
                variables=self._snippet_variables(state),
                language_display=state.lexer_name or state.language_id,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            entry = dlg.selected_entry()
            if entry is None:
                return
        self._insert_snippet(state, entry)

    def _on_snippet_manager(self) -> SnippetManagerDialog:
        state = self._current_state()
        languages = sorted(set(["plain text", *LexerRegistry.ids()]))
        current = state.language_id if state else "plain text"
        dlg = SnippetManagerDialog(
            self,
            store=self._snippet_store,
            languages=languages,
            current_language=current,
        )
        if not self._headless():  # pragma: no cover - offscreen has no modal popup
            dlg.exec()
        # Persist whatever the manager changed (user snippets live in settings).
        self._persist_snippets()
        return dlg

    def _persist_snippets(self) -> None:
        """Write the current snippet store back into settings and to disk."""
        self._settings.user_snippets = self._snippet_store.to_dict()
        self._save_settings()

    def _insert_snippet(self, state: EditorState, entry: SnippetEntry) -> None:
        raw = entry.body
        variables = self._snippet_variables(state)
        snippet = build_snippet(raw, variables)
        editor = state.editor
        line, col = editor.getCursorPosition()
        start_offset = editor.positionFromLineIndex(line, col)
        editor.beginUndoAction()
        editor.insert(snippet.text)
        target = snippet.final_cursor if snippet.final_cursor >= 0 else (snippet.tab_stops[0].start if snippet.tab_stops else -1)
        if target >= 0:
            t_line, t_col = editor.lineIndexFromPosition(start_offset + target)
            editor.setCursorPosition(t_line, t_col)
            editor.ensureCursorVisible()
        editor.endUndoAction()
        if not state.dirty:
            state.dirty = True
            self._update_title()
        self._statusbar_message(f"Inserted snippet '{entry.name}'.")

    # ------------------------------------------------------------- theme
    def _on_set_theme(self, theme: Theme) -> None:
        self._theme = theme
        for s in self._states:
            s.editor.set_theme(theme)
        # T8: the editor background is the compositing denominator of the pen
        # wash, so re-composite it after the theme changes.
        self._apply_marker_pen_style()
        self._apply_line_label_style()
        self._apply_fold_style()
        self._apply_themed_title_bar(theme)
        self._check_theme_action(theme.id)
        self._settings.theme_id = theme.id
        self._save_settings()
        self._statusbar_message(f"Theme: {theme.id}")

    def _apply_themed_title_bar(self, theme: Theme) -> None:
        """Theme the window chrome (title bar, text, highlights, buttons).

        The window uses a custom-drawn title bar (see ``_TitleBar``) because Qt
        cannot repaint the OS-drawn native caption -- so the chrome is themed
        here in two steps: the palette covers every client-area surface, and
        the custom title bar is recoloured from the same skin.  This is the M6
        "themed title bar" feature.
        """
        palette = self.palette()
        window = QColor(theme.windowBackground)
        window_fg = QColor(theme.windowForeground)
        palette.setColor(QPalette.ColorRole.Window, window)
        palette.setColor(QPalette.ColorRole.WindowText, window_fg)
        # the window/title roles are grouped (active vs inactive), not a single
        # ColorRole -- this is what paints the themed title bar chrome.
        palette.setColor(QPalette.ColorRole.Base, QColor(theme.background))
        palette.setColor(QPalette.ColorRole.Text, QColor(theme.foreground))
        palette.setColor(QPalette.ColorRole.Button, window)
        palette.setColor(QPalette.ColorRole.ButtonText, window_fg)
        palette.setColor(QPalette.ColorRole.Highlight, QColor(theme.accent))
        palette.setColor(QPalette.ColorRole.HighlightedText, window_fg)
        palette.setColor(QPalette.ColorRole.Accent, QColor(theme.accent))
        palette.setColor(QPalette.ColorRole.ToolTipBase, window)
        palette.setColor(QPalette.ColorRole.ToolTipText, window_fg)
        self.setPalette(palette)
        if getattr(self, "_title_bar", None) is not None:
            self._title_bar.set_theme(
                theme.windowBackground, theme.windowForeground, theme.accent
            )
        # F: hand-drawn toolbar icons follow the skin (fg / accent / pen).
        if getattr(self, "_highlight_toolbar", None) is not None:
            self._apply_toolbar_icons()
        self._update_title_bar_button()

    # ------------------------------------------- M5: file browser
    def _toggle_file_browser(self, checked: bool) -> None:
        if checked:
            self._ensure_file_browser()
        elif self._file_browser_dock is not None:
            self._file_browser_dock.hide()

    def _ensure_file_browser(self) -> None:
        if self._file_browser is not None:
            self._file_browser_dock.show()
            return
        self._file_browser = FileBrowserPanel(self)
        self._file_browser.file_activated.connect(self._on_file_browser_activated)
        self._file_browser_dock = QDockWidget("File Browser", self)
        self._file_browser_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
        )
        self._file_browser_dock.setWidget(self._file_browser)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._file_browser_dock)
        # KB261227 phase 3: File Browser and Outline share ONE side dock and
        # switch via tabs -- when both exist, tabify them onto each other.
        if self._outline_dock is not None:
            self.tabifyDockWidget(self._outline_dock, self._file_browser_dock)
            self._file_browser_dock.show()
            self._outline_dock.show()
        self._file_browser_dock.show()

    def _open_in_browser(self, path: str | None) -> None:
        """Point the browser at ``path``'s folder (the file's own folder).

        KB261227 phase 3: the default root is the *active document's*
        directory.  ``resolve_project_root`` used to jump to the repo root,
        which is surprising when editing a file deep inside a project;
        the document's own folder is what a user expects to see.
        Unsaved / untitled documents never re-root the browser.
        """
        if self._file_browser is None:
            return
        if not path:
            return                      # untitled tab: keep the current root
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        self._file_browser.set_root(folder or os.getcwd())

    def _on_file_browser_activated(self, path: str) -> None:
        self._open_path(path)

    # --------------------------------------- M5: command palette
    def _on_command_palette(self) -> None:
        commands = self._build_commands()
        if not commands:
            return
        if self._command_palette is None:
            self._command_palette = CommandPaletteDialog(self)
            self._command_palette.command_selected.connect(self._on_command_selected)
        self._command_palette._commands = commands
        self._command_palette._refresh("")
        self._command_palette.show()
        self._command_palette.raise_()
        self._command_palette.input.setFocus()

    def _build_commands(self) -> list[Command]:
        """Collect every menu action into a flat command list."""
        commands: list[Command] = []
        self._command_actions: dict[str, object] = {}

        def walk(menu, category: str) -> None:
            for action in menu.actions():
                if action.isSeparator() or not action.text():
                    continue
                if action.menu():
                    walk(action.menu(), action.text().replace("&", ""))
                    continue
                title = action.text().replace("&", "")
                commands.append(
                    Command(
                        id=title,
                        title=title,
                        category=category,
                        shortcut=action.shortcut().toString()
                        if action.shortcut()
                        else "",
                    )
                )
                self._command_actions[title] = action

        for top in self.menuBar().actions():
            if top.menu():
                walk(top.menu(), top.text().replace("&", ""))
        return commands

    def _on_command_selected(self, command: Command) -> None:
        action = self._command_actions.get(command.title)
        if action is not None:
            action.trigger()

    # ------------------------------------------------ M5: git
    def _git_run(self, command: str, args: list[str], cwd: str | None):
        """Adapter from the platform process service to ``(code, out, err)``."""
        result = self.services.process.run(command, list(args), cwd=cwd, timeout_ms=30000)
        return (result.exit_code, result.stdout, result.stderr)

    def _git_root(self) -> str | None:
        state = self._current_state()
        if state and state.path:
            return self._git.root(state.path)
        return None

    def _require_git_root(self) -> str | None:
        root = self._git_root()
        if root is None:
            self._statusbar_message("Not inside a Git repository.")
        return root

    def _on_git_status(self) -> None:
        root = self._require_git_root()
        if root is None:
            return
        try:
            entries = self._git.status(root)
        except Exception as exc:
            self._statusbar_message(f"git status: {exc}")
            return
        lines = [e.display for e in entries] or ["Working tree clean."]
        self._show_in_results_dock("Git Status", lines)
        self._statusbar_message(f"git status: {len(entries)} change(s).")

    def _on_git_diff(self) -> None:
        root = self._require_git_root()
        state = self._current_state()
        if root is None:
            return
        try:
            diff = self._git.diff(root, state.path if state and state.path else None)
        except Exception as exc:
            self._statusbar_message(f"git diff: {exc}")
            return
        self._show_in_results_dock("Git Diff", diff.splitlines())

    def _on_git_staged_diff(self) -> None:
        root = self._require_git_root()
        state = self._current_state()
        if root is None:
            return
        try:
            diff = self._git.staged_diff(root, state.path if state and state.path else None)
        except Exception as exc:
            self._statusbar_message(f"git diff --cached: {exc}")
            return
        self._show_in_results_dock("Git Staged Diff", diff.splitlines())

    def _on_git_stage(self) -> None:
        root = self._require_git_root()
        state = self._current_state()
        if root is None or state is None or not state.path:
            return
        try:
            self._git.stage(root, [state.path])
        except Exception as exc:
            self._statusbar_message(f"git add: {exc}")
            return
        self._statusbar_message(f"Staged {os.path.basename(state.path)}.")
        self._on_git_status()

    def _on_git_unstage(self) -> None:
        root = self._require_git_root()
        state = self._current_state()
        if root is None or state is None or not state.path:
            return
        try:
            self._git.unstage(root, [state.path])
        except Exception as exc:
            self._statusbar_message(f"git unstage: {exc}")
            return
        self._statusbar_message(f"Unstaged {os.path.basename(state.path)}.")
        self._on_git_status()

    def _on_git_blame(self) -> None:
        root = self._require_git_root()
        state = self._current_state()
        if root is None or state is None or not state.path:
            return
        try:
            lines = self._git.blame(root, state.path)
        except Exception as exc:
            self._statusbar_message(f"git blame: {exc}")
            return
        rendered = [
            f"{l.line:>4}  {l.commit[:8]}  {l.author:<16} {l.content}"
            for l in lines
        ]
        self._show_in_results_dock("Git Blame", rendered)

    def _on_git_log(self) -> None:
        root = self._require_git_root()
        if root is None:
            return
        try:
            commits = self._git.log(root, 30)
        except Exception as exc:
            self._statusbar_message(f"git log: {exc}")
            return
        self._show_in_results_dock(
            "Git Log", [f"{c['sha']}  {c['author']}  {c['subject']}" for c in commits]
        )

    # ---------------------------------------------- T15: text tools
    def _replace_document(self, state: EditorState, new_text: str) -> bool:
        """Replace the whole document through the undo stack. True when changed."""
        editor = state.editor
        if new_text == editor.text():
            return False
        editor.beginUndoAction()
        editor.selectAll()
        editor.replaceSelectedText(new_text)
        editor.endUndoAction()
        state.dirty = True
        self._update_title()
        return True

    def _on_tool_md5_document(self) -> None:
        state = self._current_state()
        if state is None:
            return
        digest = md5_hex(state.editor.text())
        self.services.clipboard.set_text(digest)
        self._statusbar_message(f"MD5 (document): {digest} (copied)")

    def _on_tool_md5_selection(self) -> None:
        state = self._current_state()
        if state is None:
            return
        selected = state.editor.selectedText()
        if not selected:
            self._statusbar_message("No selection to hash.")
            return
        digest = md5_hex(selected)
        self.services.clipboard.set_text(digest)
        self._statusbar_message(f"MD5 (selection): {digest} (copied)")

    def _hash_function(self, algo: str):
        return {
            "md5": md5_hex,
            "sha1": sha1_hex,
            "sha256": sha256_hex,
            "sha512": sha512_hex,
        }[algo]

    def _on_tool_hash(self, algo: str, scope: str) -> None:
        """P0-11: hash the document or the selection and copy the digest."""
        state = self._current_state()
        if state is None:
            return
        label = algo.upper()
        if scope == "document":
            digest = self._hash_function(algo)(state.editor.text())
            self.services.clipboard.set_text(digest)
            self._statusbar_message(f"{label} (document): {digest} (copied)")
        elif scope == "selection":
            selected = state.editor.selectedText()
            if not selected:
                self._statusbar_message("No selection to hash.")
                return
            digest = self._hash_function(algo)(selected)
            self.services.clipboard.set_text(digest)
            self._statusbar_message(f"{label} (selection): {digest} (copied)")

    def _on_tool_hash_file(self, algo: str, path: str | None = None) -> None:
        """P0-11: hash a file on disk and copy the digest."""
        state = self._current_state()
        if state is None:
            return
        label = algo.upper()
        if path is None:
            if self._headless():
                return
            path, _ = QFileDialog.getOpenFileName(self, f"{label} from File")
            if not path:
                return
        try:
            digest = file_digest(path, algo)
        except (OSError, ValueError) as exc:
            self._statusbar_message(f"{label} failed: {exc}")
            return
        self.services.clipboard.set_text(digest)
        self._statusbar_message(f"{label} ({os.path.basename(path)}): {digest} (copied)")

    def _on_tool_random_short(self) -> None:
        self._insert_random_token(short=True)

    def _on_tool_random_uuid(self) -> None:
        self._insert_random_token(short=False)

    def _insert_random_token(self, short: bool) -> None:
        state = self._current_state()
        if state is None:
            return
        token = random_token(short=short)
        state.editor.insert_text(token)
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"Inserted random id: {token}")

    def _transform_selection(self, kind: str, **kwargs) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        selected = editor.selectedText()
        if not selected:
            self._statusbar_message("Select some text first.")
            return
        try:
            if kind == "url_encode":
                result = url_encode(selected, safe=kwargs.get("safe", "/"))
            elif kind == "url_decode":
                result = url_decode(selected)
            elif kind == "base64_encode":
                result = base64_encode(selected)
            else:
                result = base64_decode(selected)
        except ValueError as exc:
            self._statusbar_message(f"Cannot decode: {exc}")
            return
        editor.replaceSelectedText(result)
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"{kind.replace('_', ' ').title()}: applied.")

    def _on_tool_url_encode(self) -> None:
        self._transform_selection("url_encode", safe="/")

    def _on_tool_url_encode_all(self) -> None:
        self._transform_selection("url_encode", safe="")

    def _on_tool_url_decode(self) -> None:
        self._transform_selection("url_decode")

    def _on_tool_base64_encode(self) -> None:
        self._transform_selection("base64_encode")

    def _on_tool_base64_decode(self) -> None:
        self._transform_selection("base64_decode")

    # -- KB261227 phase 2: hex / ROT13 / XOR / AES conversions ------------

    def _on_tool_hex_encode(self) -> None:
        self._apply_conversion(crypto_hex_encode, "Hex Encode")

    def _on_tool_hex_decode(self) -> None:
        self._apply_conversion(crypto_hex_decode, "Hex Decode")

    def _on_tool_rot13(self) -> None:
        self._apply_conversion(crypto_rot13, "ROT13")

    def _on_tool_xor_cipher(self) -> None:
        self._apply_passphrase_conversion(crypto_xor_cipher, "XOR Cipher")

    def _on_tool_aes_encrypt(self) -> None:
        self._apply_passphrase_conversion(crypto_aes_encrypt, "AES Encrypt")

    def _on_tool_aes_decrypt(self) -> None:
        self._apply_passphrase_conversion(crypto_aes_decrypt, "AES Decrypt")

    def _apply_conversion(self, func, label: str) -> None:
        """Apply ``func`` to the selection (or prompt for text when none)."""
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        selected = editor.selectedText()
        if selected:
            try:
                result = func(selected)
            except ValueError as exc:
                self._statusbar_message(f"{label} failed: {exc}")
                return
            editor.replaceSelectedText(result)
            state.dirty = True
            self._update_title()
            self._statusbar_message(f"{label}: applied to selection.")
            return
        # No selection: ask for the input text, put the result in a new tab.
        if self._headless():
            self._statusbar_message(f"{label}: select some text first.")
            return
        text, ok = QInputDialog.getMultiLineText(
            self, label, f"Text to {label.lower()}:"
        )
        if not ok or not text:
            return
        try:
            result = func(text)
        except ValueError as exc:
            QMessageBox.warning(self, label, str(exc))
            return
        self._open_result_tab(label, result)

    def _apply_passphrase_conversion(self, func, label: str) -> None:
        """Ask for a passphrase, then apply ``func`` (selection or dialog)."""
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        selected = editor.selectedText()
        if selected:
            # A selection exists: only the passphrase needs asking for, and
            # headless tests can mock getText -- so no early guard here.
            passphrase, ok = QInputDialog.getText(
                self, label, "Passphrase:", QLineEdit.EchoMode.Password
            )
            if not ok or not passphrase:
                return
            try:
                result = func(selected, passphrase)
            except ValueError as exc:
                QMessageBox.warning(self, label, str(exc))
                return
            editor.replaceSelectedText(result)
            state.dirty = True
            self._update_title()
            self._statusbar_message(f"{label}: applied to selection.")
            return
        dialog = QInputDialog(self)
        dialog.setWindowTitle(label)
        dialog.setLabelText(f"Text to {label.lower()}:")
        dialog.setMultiLineTextValue("")
        if not dialog.exec():
            return
        text = dialog.textValue()
        if not text:
            return
        passphrase, ok = QInputDialog.getText(
            self, label, "Passphrase:", QLineEdit.EchoMode.Password
        )
        if not ok or not passphrase:
            return
        try:
            result = func(text, passphrase)
        except ValueError as exc:
            QMessageBox.warning(self, label, str(exc))
            return
        self._open_result_tab(label, result)

    def _open_result_tab(self, label: str, result: str) -> None:
        """Open ``result`` in a fresh untitled tab (KB261227 phase 2)."""
        state = self._new_tab()
        state.editor.setText(result)
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"{label}: result opened in a new tab.")

    def _on_tool_eol(self, eol: str) -> None:
        state = self._current_state()
        if state is None:
            return
        new_text = eol_convert(state.editor.text(), eol)
        if self._replace_document(state, new_text):
            self._statusbar_message("Line endings converted.")

    def _on_tool_space_tab(self, direction: str, leading_only: bool) -> None:
        state = self._current_state()
        if state is None:
            return
        width = self._settings.tab_width
        text = state.editor.text()
        if direction == "s2t":
            new_text = space_to_tab(text, width, leading_only)
        else:
            new_text = tab_to_space(text, width, leading_only)
        if self._replace_document(state, new_text):
            self._statusbar_message("Spaces / tabs converted.")

    def _on_tool_trim(self, which: str) -> None:
        state = self._current_state()
        if state is None:
            return
        text = state.editor.text()
        new_text = trim_trailing(text) if which == "trailing" else trim_leading(text)
        if self._replace_document(state, new_text):
            self._statusbar_message("Whitespace trimmed.")

    def _on_tool_copy_name(self) -> None:
        state = self._current_state()
        if state is None:
            return
        if not state.path:
            self._statusbar_message("The active tab is unsaved.")
            return
        name = os.path.basename(state.path)
        self.services.clipboard.set_text(name)
        self._statusbar_message(f"Copied file name: {name}")

    def _on_tool_copy_path(self) -> None:
        state = self._current_state()
        if state is None:
            return
        if not state.path:
            self._statusbar_message("The active tab is unsaved.")
            return
        self.services.clipboard.set_text(state.path)
        self._statusbar_message(f"Copied file path: {state.path}")

    # ---------------------------------------------- M5: extensions
    def _extension_permission_prompt(self, request: dict):
        """Default: deny unless the user opts in (safety-first)."""
        from ..services.extension_host import PermissionGrantMode

        return PermissionGrantMode.DENIED

    def _on_extensions(self) -> None:
        installed = self._extension_host.installed()
        if not installed:
            QMessageBox.information(
                self, "Extensions", "No extensions installed."
            )
            return
        lines = []
        for ext in installed:
            m = ext.manifest
            state = "enabled" if ext.enabled else "disabled"
            lines.append(f"{m.id}  v{m.version}  [{state}]  {m.description}")
        QMessageBox.information(self, "Extensions", "\n".join(lines))

    # --------------------------------------------- M5: multi-cursor
    def _on_add_cursor_below(self) -> None:
        state = self._current_state()
        if state:
            state.editor.add_cursor_below()

    def _on_add_cursor_above(self) -> None:
        state = self._current_state()
        if state:
            state.editor.add_cursor_above()

    def _on_select_all_occurrences(self) -> None:
        state = self._current_state()
        if not state:
            return
        count = state.editor.select_all_occurrences()
        self._statusbar_message(f"{count} selection(s).")

    def _on_add_next_occurrence(self) -> None:
        state = self._current_state()
        if not state:
            return
        count = state.editor.add_next_occurrence()
        self._statusbar_message(f"{count} selection(s).")

    def _on_duplicate_selection(self) -> None:
        state = self._current_state()
        if state:
            state.editor.duplicate_selection()

    # ---------------------------------------- P0: line edits & case tools
    def _edit_selection_lines(self, editor) -> tuple[int, int, bool]:
        """Return ``(start_line, end_line, has_selection)`` for the editor."""
        line1, idx1, line2, idx2 = editor.getSelection()
        if line1 == line2 and idx1 == idx2:
            line = editor.getCursorPosition()[0]
            return line, line, False
        if line2 > line1 and idx2 == 0:
            line2 -= 1
        return line1, line2, True

    def _edit_whole_or_selection_lines(self, editor) -> tuple[int, int]:
        start, end, has_sel = self._edit_selection_lines(editor)
        if has_sel:
            return start, end
        return 0, max(0, editor.lines() - 1)

    def _apply_line_transform(self, transform) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end, _has_sel = self._edit_selection_lines(editor)
        new_text = transform(editor.text(), start, end)
        if self._replace_document(state, new_text):
            self._statusbar_message("Edit applied.")

    def _on_edit_duplicate_line(self) -> None:
        self._apply_line_transform(lineops.duplicate_lines)

    def _on_edit_split_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end, _has_sel = self._edit_selection_lines(editor)
        column = editor.getCursorPosition()[1]
        new_text = lineops.split_lines_at_column(editor.text(), start, end, column)
        if self._replace_document(state, new_text):
            self._statusbar_message("Lines split.")

    def _on_edit_join_lines(self) -> None:
        self._apply_line_transform(lineops.join_lines)

    def _on_edit_transpose_lines(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        line = editor.getCursorPosition()[0]
        new_text = lineops.transpose_lines(editor.text(), line)
        if self._replace_document(state, new_text):
            self._statusbar_message("Lines transposed.")

    def _on_edit_move_line_up(self) -> None:
        self._move_lines(direction=-1)

    def _on_edit_move_line_down(self) -> None:
        self._move_lines(direction=1)

    def _move_lines(self, direction: int) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end, _ = self._edit_selection_lines(editor)
        if direction < 0:
            new_text, new_start, _new_end = lineops.move_lines_up(editor.text(), start, end)
        else:
            new_text, new_start, _new_end = lineops.move_lines_down(editor.text(), start, end)
        if self._replace_document(state, new_text):
            editor.setCursorPosition(new_start, 0)
            self._statusbar_message("Line moved.")

    def _on_edit_case(self, kind: str) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        selected = editor.selectedText()
        if not selected:
            self._statusbar_message("Select some text first.")
            return
        if kind == "upper":
            result = textcase.to_upper(selected)
        elif kind == "lower":
            result = textcase.to_lower(selected)
        elif kind == "proper_force":
            result = textcase.to_proper(selected, blend=False)
        elif kind == "proper_blend":
            result = textcase.to_proper(selected, blend=True)
        elif kind == "sentence_force":
            result = textcase.to_sentence(selected, blend=False)
        elif kind == "sentence_blend":
            result = textcase.to_sentence(selected, blend=True)
        elif kind == "invert":
            result = textcase.to_invert(selected)
        elif kind == "random":
            result = textcase.to_random_case(selected)
        else:
            return
        if result == selected:
            return
        editor.replaceSelectedText(result)
        state.dirty = True
        self._update_title()
        self._statusbar_message(f"Case: {kind}")

    def _on_edit_sort(self, order: str, reverse: bool) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end = self._edit_whole_or_selection_lines(editor)
        new_text = lineops.sort_lines(editor.text(), start, end, order=order, reverse=reverse)
        if self._replace_document(state, new_text):
            self._statusbar_message(f"Lines sorted ({order}).")

    def _on_edit_remove_consecutive_dups(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end = self._edit_whole_or_selection_lines(editor)
        new_text = lineops.remove_consecutive_duplicates(editor.text(), start, end)
        if self._replace_document(state, new_text):
            self._statusbar_message("Consecutive duplicate lines removed.")

    def _on_edit_remove_any_dups(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end = self._edit_whole_or_selection_lines(editor)
        new_text = lineops.remove_any_duplicates(editor.text(), start, end)
        if self._replace_document(state, new_text):
            self._statusbar_message("Duplicate lines removed.")

    def _on_edit_remove_empty_lines(self, include_blank: bool) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end = self._edit_whole_or_selection_lines(editor)
        new_text = lineops.remove_empty_lines(editor.text(), start, end, remove_blank=include_blank)
        if self._replace_document(state, new_text):
            self._statusbar_message("Empty lines removed.")

    def _on_edit_insert_blank_line(self, above: bool) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        line = editor.getCursorPosition()[0]
        new_text = lineops.insert_blank_line(editor.text(), line, above=above)
        if self._replace_document(state, new_text):
            editor.setCursorPosition(line if above else line + 1, 0)
            self._statusbar_message("Blank line inserted.")

    def _on_edit_toggle_comment(self) -> None:
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        start, end, _ = self._edit_selection_lines(editor)
        token = lineops.comment_token(state.language_id)
        new_text = lineops.toggle_line_comment(editor.text(), start, end, token)
        if self._replace_document(state, new_text):
            self._statusbar_message("Comment toggled.")

    # -------------------------------------------- M6: split / minimap
    def _set_split_mode(self, mode: str) -> None:
        self._settings.split_view_mode = mode
        self._apply_split_view_mode()
        self._save_settings()
        self._statusbar_message(f"Split view: {split_mode_label(mode)}")

    def _apply_split_view_mode(self) -> None:
        if self._editor_splitter is None or self._split_editor is None:
            return
        mode = self._settings.split_view_mode
        enabled = mode != SPLIT_NONE
        if mode == SPLIT_HORIZONTAL:
            self._editor_splitter.setOrientation(Qt.Orientation.Vertical)
        else:
            self._editor_splitter.setOrientation(Qt.Orientation.Horizontal)
        if enabled:
            self._split_editor.show()
            self._editor_splitter.setSizes([1, 1])
        else:
            self._split_editor.hide()
        for m, action in self._split_actions.items():
            action.setChecked(m == mode)
        self._sync_auxiliary_editors()

    def _toggle_minimap(self, checked: bool) -> None:
        self._settings.minimap_enabled = checked
        self._apply_minimap_state(checked)
        self._save_settings()
        self._statusbar_message("Minimap enabled" if checked else "Minimap disabled")

    def _apply_minimap_state(self, enabled: bool) -> None:
        if self._root_splitter is None or self._minimap_editor is None:
            return
        if enabled:
            self._minimap_editor.show()
            self._root_splitter.setSizes([9, 2])
            self._sync_auxiliary_editors()
            self._update_minimap_viewport()
        else:
            self._minimap_editor.hide()
            self._root_splitter.setSizes([1, 0])
            clear_minimap_viewport(self._minimap_editor)
        if self._minimap_action is not None:
            self._minimap_action.setChecked(enabled)

    def _sync_auxiliary_editors(self) -> None:
        """Point split/minimap panes at the current tab's document + theme."""
        state = self._current_state()
        if state is None:
            return
        editor = state.editor
        font = self._editor_font()
        if self._split_editor is not None and self._settings.split_view_mode != SPLIT_NONE:
            split_share_and_sync(editor, self._split_editor)
            self._split_editor.set_theme(self._theme)
            self._split_editor.apply_font(font)  # T1
        if self._minimap_editor is not None and self._settings.minimap_enabled:
            minimap_share_document(self._minimap_editor, editor)
            self._minimap_editor.set_theme(self._theme)
            self._minimap_editor.apply_font(font)  # T1

    def _update_minimap_viewport(self) -> None:
        if self._minimap_editor is None or not self._settings.minimap_enabled:
            return
        state = self._current_state()
        if state is None:
            return
        update_minimap_viewport(
            self._minimap_editor, state.editor, self._theme.accent
        )

    # --------------------------------------------- M6: workspace presets
    def _apply_workspace_preset(self, preset_id: str) -> None:
        applied = apply_workspace_preset(self._settings, preset_id)
        if applied is None:
            return
        self._settings = applied
        self._apply_settings_to_ui()
        self._save_settings()
        preset = WORKSPACE_PRESETS.get(preset_id)
        self._statusbar_message(
            f"Applied {preset.name if preset else preset_id} layout preset"
        )

    # --------------------------------------------- M6: shortcut presets
    def _apply_shortcut_preset(self) -> None:
        for action_id, action in self._shortcut_actions.items():
            action.setShortcut(resolve_shortcut(self._settings.shortcut_preset, action_id))

    # ------------------------------------------------ M6: settings I/O
    def _settings_file(self) -> Path:
        return self.services.path.get_app_path(PathScope.CONFIG, APP_NAME) / "editor-settings.json"

    def _themes_file(self) -> Path:
        return self.services.path.get_app_path(PathScope.CONFIG, APP_NAME) / "themes.json"

    def _load_settings(self) -> None:
        self._settings = AppSettings.load(self._settings_file())
        theme = self._theme_store.resolve(self._settings.theme_id) or light_theme()
        self._theme = theme
        for s in self._states:
            s.editor.set_theme(theme)
        # T1/T6: restore the editor font and the fold-line chrome.
        self._apply_font_settings()
        self._apply_fold_style()
        self._apply_style_overrides_all()
        self._apply_themed_title_bar(theme)
        self._apply_settings_to_ui()
        self._check_theme_action(theme.id)

    # ------------------------------------------------ T1/T6 style application
    def _editor_font(self) -> EditorFont:
        """The persisted editor font (T1)."""
        return EditorFont(
            family=self._settings.font_family or DEFAULT_FONT_FAMILY,
            size=self._settings.font_size or DEFAULT_FONT_SIZE,
        )

    def _apply_font_settings(self, state: EditorState | None = None) -> None:
        """Push the persisted font onto one editor (or all of them)."""
        font = self._editor_font()
        editors = [state.editor] if state is not None else [
            s.editor for s in self._states
        ]
        for editor in editors:
            editor.apply_font(font)

    def _fold_line_colour_table(self) -> dict[int, int]:
        """Per-level fold-line colours from settings, falling back to theme.

        The default for every level is the theme's ``foldLine`` so the fold
        gutter follows the active skin (the old hard-coded blue gradient was
        not theme-aware).  Per-level customisation from the Preferences dialog
        still wins when the user has set a colour for a level.
        """
        table: dict[int, int] = {}
        for level in range(1, 9):
            key = str(level)
            colour = self._settings.fold_line_colors.get(key)
            if colour is None:
                colour = self._theme.foldLine
            table[level] = colour
        return table

    def _apply_fold_style(self, state: EditorState | None = None) -> None:
        """Push the fold-line flags + per-level colours onto the editor(s)."""
        editors = [state.editor] if state is not None else [
            s.editor for s in self._states
        ]
        table = self._fold_line_colour_table()
        for editor in editors:
            set_fold_lines(editor, self._settings.fold_lines_enabled)
            editor.set_fold_line_colors(table)
            editor.set_fold_margin_colors(self._theme.foldMargin, self._theme.foldMarginHighlight)
        if self._fold_lines_action is not None:
            self._fold_lines_action.setChecked(bool(self._settings.fold_lines_enabled))

    def _toggle_fold_lines(self, checked: bool) -> None:
        """T6 menu toggle: fold lines at every level."""
        self._settings.fold_lines_enabled = bool(checked)
        self._apply_fold_style()
        self._save_settings()

    def _apply_highlight_style(self, state: EditorState | None = None) -> None:
        """T7: push the highlight opacity / colour mode onto the store(s)."""
        states = [state] if state is not None else list(self._states)
        for s in states:
            store = s.highlight_store
            store.update_style(
                alpha=self._settings.highlight_alpha,
                random_colors=self._settings.highlight_random_colors,
                default_color=self._settings.highlight_color,
            )
            if store.rules():
                apply_highlights(s.editor, store)

    def _save_settings(self) -> None:
        try:
            self._settings.save(self._settings_file())
        except OSError:
            pass

    def _check_theme_action(self, theme_id: str) -> None:
        for act in self._theme_group.actions():
            if act.data() == theme_id:
                act.setChecked(True)
                break

    # ------------------------------------------------ T20: theme customisation
    def _build_theme_menu(self, theme_menu) -> None:
        """Populate the Theme submenu from the theme store (rebuildable)."""
        theme_menu.clear()
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        for theme_id, theme in self._theme_store.themes().items():
            act = self._add_action(
                theme_menu,
                self._theme_store.display_name(theme_id),
                None,
                lambda _=False, t=theme: self._on_set_theme(t),
                checkable=True,
                checked=(theme_id == self._theme.id),
            )
            act.setData(theme_id)
            self._theme_group.addAction(act)
        theme_menu.addSeparator()
        self._add_action(
            theme_menu,
            "&Customize Theme...",
            None,
            self._on_customize_theme,
            icon="SP_FileDialogDetailedView",
        )

    def _rebuild_theme_menu(self) -> None:
        """Refresh the Theme submenu after a theme was saved / overridden."""
        if self._theme_menu is not None:
            self._build_theme_menu(self._theme_menu)

    def _on_customize_theme(self) -> None:
        """Open the fine-grained theme editor (preview + save overwrite/new)."""
        if self._headless():
            return
        dlg = ThemeEditorDialog(
            parent=self, store=self._theme_store, theme_id=self._theme.id
        )
        if dlg.exec() == ThemeEditorDialog.DialogCode.Accepted:
            self._apply_saved_theme(dlg)

    def _apply_saved_theme(self, dlg) -> None:
        """Apply the theme saved by a ThemeEditorDialog and rebuild the menu."""
        saved = getattr(dlg, "saved_theme", None)
        self._rebuild_theme_menu()
        if saved is not None:
            theme = self._theme_store.resolve(saved.id) or saved
            self._on_set_theme(theme)

    # ------------------------------------------------ M6: first-run
    def _maybe_show_onboarding(self) -> None:
        if self._settings.onboarding_completed:
            return
        if self._headless():
            # Headless (offscreen / CI) must not block on a modal dialog;
            # mirror the C++ `IsHeadlessPlatform()` guard and just mark done.
            self._settings.onboarding_completed = True
            self._save_settings()
            return
        dlg = FirstRunDialog(
            self,
            auto_detect=self._settings.auto_detect_language,
            format_on_save=self._settings.format_on_save,
            channels=("stable", "candidate"),
        )
        if dlg.exec() == FirstRunDialog.DialogCode.Accepted:
            self._settings.auto_detect_language = dlg.auto_detect()
            self._settings.format_on_save = dlg.format_on_save()
            self._settings.update_channel = dlg.channel()
        self._settings.onboarding_completed = True
        self._save_settings()

    @staticmethod
    def _headless() -> bool:
        return (
            QApplication.platformName() == "offscreen"
            or os.environ.get("NPP_HEADLESS") == "1"
        )

    # ---------------------------------------------- M7: crash recovery
    def _crash_journal_file(self) -> Path:
        return self.services.path.get_app_path(PathScope.CONFIG, APP_NAME) / "crash-recovery-journal.json"

    def _start_crash_recovery_timer(self) -> None:
        if self._crash_recovery_timer is not None:
            self._crash_recovery_timer.stop()
        self._crash_recovery_timer = QTimer(self)
        seconds = max(5, min(600, int(self._settings.crash_recovery_autosave_seconds)))
        self._crash_recovery_timer.setInterval(seconds * 1000)
        self._crash_recovery_timer.timeout.connect(self._save_crash_recovery_journal)
        self._crash_recovery_timer.start()

    def _journal_tab_for(self, state: EditorState) -> CrashTab | None:
        if not state.dirty:
            return None
        return CrashTab(
            file_path=state.path or "",
            content=state.editor.text(),
            dirty=True,
            encoding=int(state.encoding),
            eol_mode=int(state.eol_mode or 0),
            lexer_name=state.lexer_name,
        )

    def _save_crash_recovery_journal(self) -> None:
        """Snapshot every dirty tab into the journal (called on the timer)."""
        tabs = []
        for state in self._states:
            tab = self._journal_tab_for(state)
            if tab is not None:
                tabs.append(tab)
        if not tabs:
            self._clear_crash_recovery_journal()
            return

        journal = CrashJournal(
            captured_at_utc=datetime.datetime.now(datetime.timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%f"
            )[:-3]
            + "Z",
            active_index=max(0, self._tabs.currentIndex()),
            tabs=tabs,
        )
        try:
            save_crash_journal(journal, self._crash_journal_file())
        except OSError:  # pragma: no cover - journal write is best-effort
            pass

    def _clear_crash_recovery_journal(self) -> None:
        clear_crash_journal(self._crash_journal_file())

    def _restore_crash_recovery_journal(self) -> bool:
        """Offer to restore a crash journal, if one exists. Headless-safe."""
        journal = load_crash_journal(self._crash_journal_file())
        if journal is None:
            return False
        if not self._headless():
            ret = QMessageBox.question(
                self,
                "Recover Unsaved Changes",
                "Unsaved content journal found%s with %d tab(s).\nRecover now?"
                % (
                    f" ({journal.captured_at_utc})" if journal.captured_at_utc else "",
                    len(journal.tabs),
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if ret != QMessageBox.StandardButton.Yes:
                self._clear_crash_recovery_journal()
                return False
        restored = self._apply_journal_tabs(journal)
        if restored > 0:
            self._statusbar_message(f"Recovered {restored} tab(s) from crash journal")
            self._clear_crash_recovery_journal()
            return True
        self._clear_crash_recovery_journal()
        return False

    def _apply_journal_tabs(self, journal: CrashJournal) -> int:
        """Materialize journal tabs. Returns how many were restored."""
        restored = 0
        first = True
        for tab in journal.tabs:
            state = self._current_state()
            if first and state is not None and state.path is None and not state.editor.text():
                state = self._current_state()  # reuse the initial blank tab
            else:
                state = self._new_tab()
            first = False
            state.editor.setText(tab.content)
            if tab.file_path:
                state.path = tab.file_path
            state.dirty = bool(tab.dirty)

            try:
                state.encoding = TextEncoding(tab.encoding)
            except ValueError:
                state.encoding = TextEncoding.UTF8
            state.eol_mode = tab.eol_mode
            if tab.lexer_name:
                state.language_id = tab.lexer_name
                state.lexer_name = tab.lexer_name
                state.editor.set_lexer(LexerRegistry.lexer_for_name(tab.lexer_name))
            else:
                detected = detect_language(tab.file_path or "", tab.content)
                state.language_id = detected.language
                state.lexer_name = LexerRegistry.display_name(detected.language)
                state.editor.set_lexer(LexerRegistry.lexer_for_name(detected.language))
            state.editor.set_theme(self._theme)
            state.editor.apply_font(self._editor_font())
            self._apply_fold_style(state)
            state.editor.setModified(False)
            self._tabs.setTabText(
                self._tabs.currentIndex(), os.path.basename(tab.file_path) if tab.file_path else "recovered"
            )
            restored += 1
        if restored > 0 and 0 <= journal.active_index < self._tabs.count():
            self._tabs.setCurrentIndex(journal.active_index)
        self._update_title()
        return restored

    # ------------------------------------------------- M7: auto-save
    def _start_auto_save_timer(self) -> None:
        if self._auto_save_timer is not None:
            self._auto_save_timer.stop()
        if not self._settings.auto_save_on_interval:
            return
        self._auto_save_timer = QTimer(self)
        seconds = max(5, min(600, int(self._settings.auto_save_interval_seconds)))
        self._auto_save_timer.setInterval(seconds * 1000)
        self._auto_save_timer.timeout.connect(self._on_auto_save_tick)
        self._auto_save_timer.start()

    def _on_auto_save_tick(self) -> None:
        saved = self._auto_save_dirty_editors()
        if saved > 0:
            self._statusbar_message(f"Auto-saved {saved} file(s).")

    def _auto_save_editor_if_needed(self, editor: Editor) -> bool:
        state = self._state_for_editor(editor)
        if state is None or not state.dirty or not state.path:
            return False
        return self._write_state(state)

    def _auto_save_dirty_editors(self) -> int:
        saved = 0
        for state in list(self._states):
            if state.dirty and state.path:
                if self._write_state(state):
                    saved += 1
        return saved

    def _auto_save_before_run(self) -> int:
        """Auto-save hook used before starting a run/debug session (M8)."""
        if not self._settings.auto_save_before_run:
            return 0
        return self._auto_save_dirty_editors()

    # ---------------------------------------------- M7: large-file guard
    def _confirm_open_large_file(self, size: int) -> bool:
        """Warn before opening a large file. Returns True to proceed."""
        if self._headless():
            return True
        ret = QMessageBox.question(
            self,
            "Large file",
            describe_file_size(size),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return ret == QMessageBox.StandardButton.Yes

    # ------------------------------------------------ M7: export bundle
    def _on_export_crash_bundle(self) -> None:
        """Write the diagnostics bundle into the config dir and report it."""
        config = self.services.path.get_app_path(PathScope.CONFIG, APP_NAME)
        context = BundleContext(
            app_name=APP_NAME,
            app_version=_app_version(),
            open_tab_count=len(self._states),
            safe_mode=False,
            paths={"config": str(config)},
            files=[
                ("settings", self._settings_file()),
                ("session", self._session_file()),
                ("crashRecoveryJournal", self._crash_journal_file()),
            ],
        )
        try:
            target = export_bundle(config, context)
        except OSError as exc:  # pragma: no cover
            QMessageBox.warning(self, "Crash Report Bundle", f"Export failed: {exc}")
            return
        self._statusbar_message(f"Crash report bundle exported to {target}")
        if not self._headless():
            QMessageBox.information(
                self, "Crash Report Bundle", f"Crash report bundle exported:\n{target}"
            )

    # ------------------------------------------------ M7: extension recovery
    def _extension_recovery(self) -> None:
        """Surface extensions held back by a recorded activation failure."""
        report = self._extension_host.recovery_report()
        self._extension_recovery_report = report
        if report and not self._headless():
            names = ", ".join(report)
            QMessageBox.warning(
                self,
                "Extension Recovery",
                "The following extensions were disabled after a failed load:\n"
                f"{names}\n\nThey stay disabled until re-enabled in Tools > Extensions.",
            )

    # -------------------------------------------------------- M8: debugging
    def _drop_breakpoints_for_state(self, state) -> None:
        """Forget a closing tab's breakpoints once no other tab holds the file."""
        if not state.path:
            return
        for other in self._states:
            if other is not state and other.path == state.path:
                return
        self._breakpoints.remove_path(state.path)

    def _state_for_path(self, path: str):
        """The first open state showing ``path`` (or ``None``)."""
        for state in self._states:
            if state.path == path:
                return state
        return None

    def _refresh_breakpoint_markers(self, editor) -> None:
        """Repaint the breakpoint markers for the document shown in ``editor``."""
        editor.clear_breakpoints()
        state = self._state_for_editor(editor)
        if state is None:
            return
        # Unsaved files (path == "") still show markers -- only the debugger
        # application skips them (mirrors the C++ editor-keyed breakpoints).
        for line in self._breakpoints.lines_for(state.path or ""):
            editor.set_breakpoint(line - 1)

    def _clear_execution_lines(self) -> None:
        for state in self._states:
            state.editor.clear_execution_line()

    def _sync_breakpoint_panel(self) -> None:
        if self._debug_panel is not None:
            self._debug_panel.refresh_breakpoints()

    def _update_debug_action_state(self) -> None:
        """Enable Stop/Step only while a session is live (mirrors C++ gating)."""
        running = self._debugger.is_running()
        self._debug_actions["run"].setEnabled(not running)
        self._debug_actions["stop"].setEnabled(running)
        for key in ("stepInto", "stepOver", "stepOut"):
            self._debug_actions[key].setEnabled(running)

    def _debug_warning(self, message: str) -> None:
        if not self._headless():
            QMessageBox.warning(self, "Debug", message)
        else:
            self._statusbar_message(message)

    def _pick_debug_executable(self) -> str:
        """Ask for an executable, headless-safely."""
        if self._headless():
            return ""
        state = self._current_state()
        initial = os.path.dirname(state.path) if state and state.path else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "Select Executable to Debug", initial)
        return path

    def _ensure_debug_started(self, executable: str = "") -> tuple[bool, str]:
        """Start the debugger for ``executable`` and push current breakpoints."""
        if executable:
            self._debug_executable = executable
        if not self._debug_executable:
            return False, "No executable selected."
        return self._debugger.start(
            self._debug_executable,
            apply_breakpoints=self._breakpoints.applied_locations(),
        )

    def _apply_debugger_breakpoints(self) -> int:
        return self._debugger.apply_breakpoints(self._breakpoints.applied_locations())

    def _start_debug_poll(self) -> None:
        if self._debug_poll_timer is None:
            self._debug_poll_timer = QTimer(self)
            self._debug_poll_timer.setInterval(400)
            self._debug_poll_timer.timeout.connect(self._on_debug_poll)
        self._debug_poll_timer.start()

    def _stop_debug_poll(self) -> None:
        if self._debug_poll_timer is not None:
            self._debug_poll_timer.stop()

    def _on_debug_poll(self) -> None:
        """Notice async ``*stopped`` records and highlight the stop line."""
        if not self._debugger.is_running():
            self._clear_execution_lines()
            return
        reason = self._debugger.poll_stop()
        location = self._debugger.stop_location()
        if location is not None:
            self._clear_execution_lines()
            state = self._state_for_path(location[0])
            if state is not None:
                state.editor.set_execution_line(location[1] - 1)
        if reason is not None:
            self._statusbar_message(f"Debugger stopped: {reason}")

    # -- debug actions (mirror OnDebug*) ------------------------------------
    def _on_debug_toggle_breakpoint(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line = state.editor.current_line_0based() + 1
        added = self._breakpoints.toggle(state.path or "", line)
        self._refresh_breakpoint_markers(state.editor)
        self._sync_breakpoint_panel()
        self._statusbar_message(
            f"Breakpoint added at line {line}"
            if added
            else f"Breakpoint removed from line {line}"
        )
        if self._debugger.is_running():
            self._apply_debugger_breakpoints()

    def _on_debug_run(self) -> None:
        # C++ OnDebugRun: pick an executable, auto-save before run, start the
        # debugger, apply breakpoints, then continue (falling back to run).
        executable = self._debug_executable
        if not executable:
            executable = self._pick_debug_executable()
            if not executable:
                return
        self._auto_save_before_run()
        ok, message = self._ensure_debug_started(executable)
        if not ok:
            self._debug_warning(message)
            return
        self._apply_debugger_breakpoints()
        ok, response = self._debugger.run()
        if not ok:
            self._debug_warning(f"Unable to run program in debugger.\n{response}")
            return
        self._start_debug_poll()
        self._update_debug_action_state()
        self._statusbar_message("Debugger running")

    def _on_debug_stop(self) -> None:
        """Interrupt the running program (menu Stop).

        Mirrors C++ ``OnDebugStop``: the debugger *session stays alive* so the
        user can continue; use :meth:`_debug_stop_process` to terminate it.
        """
        if not self._debugger.is_running():
            self._statusbar_message("Debugger is not running")
            return
        self._debugger.stop()
        self._update_debug_action_state()
        self._statusbar_message("Debugger stopped")

    def _debug_stop_process(self) -> None:
        """Terminate the debugger session outright (Debug Panel Stop)."""
        self._stop_debug_poll()
        self._debugger.shutdown()
        self._update_debug_action_state()
        self._clear_execution_lines()
        self._statusbar_message("Debugger stopped")

    def _on_debug_step_into(self) -> None:
        self._debug_step("Step into", self._debugger.step_into)

    def _on_debug_step_over(self) -> None:
        self._debug_step("Step over", self._debugger.step_over)

    def _on_debug_step_out(self) -> None:
        self._debug_step("Step out", self._debugger.step_out)

    def _debug_step(self, label: str, fn) -> None:
        if not self._debugger.is_running():
            self._statusbar_message("Start the debugger first.")
            return
        ok, response = fn()
        if not ok:
            self._debug_warning(f"{label} failed.\n{response}")
            return
        self._statusbar_message(f"{label} complete")
        self._on_debug_poll()

    def _on_debug_open_panel(self) -> None:
        if self._debug_panel is None:
            self._debug_panel = DebugPanel(
                self,
                session=self._debugger,
                breakpoints=self._breakpoints,
                watch=self._debug_watch,
                executable=self._debug_executable,
                start_cb=self._debug_panel_start,
                stop_cb=self._debug_stop_process,
            )
        else:
            self._debug_panel.set_executable(self._debug_executable)
            self._debug_panel.refresh_breakpoints()
        if self._headless():
            self._debug_panel.refresh_values()
            return
        self._debug_panel.exec()

    def _debug_panel_start(self, path: str) -> tuple[bool, str]:
        self._debug_executable = path
        ok, message = self._ensure_debug_started(path)
        if ok:
            self._start_debug_poll()
            self._update_debug_action_state()
            self._statusbar_message("Debugger started")
        return ok, message

    # ------------------------------------------------------- preferences
    def _on_preferences(self) -> None:
        dlg = PreferencesDialog(
            self,
            settings=self._settings,
            themes=self._theme_store.themes(),
            theme_names=self._theme_store.names(),
        )
        if dlg.exec() != PreferencesDialog.DialogCode.Accepted:
            return
        applied = dlg.result_settings()
        imported = dlg.imported_theme()
        if imported is not None:
            self._on_set_theme(imported)
        else:
            # re-apply the theme if the selection changed
            theme = self._theme_store.resolve(applied.theme_id)
            if theme is not None and theme.id != self._theme.id:
                self._on_set_theme(theme)
        self._settings = applied
        self._sync_extension_overrides()
        self._settings.theme_id = self._theme.id
        self._rebuild_theme_menu()
        self._apply_settings_to_ui()
        self._save_settings()
        self._statusbar_message("Preferences applied.")

    def _apply_settings_to_ui(self) -> None:
        """Push the current AppSettings onto the widgets (non-theme switches)."""
        self._apply_always_on_top(self._settings.always_on_top)
        self._toggle_wrap(self._settings.wrap_enabled)
        self._toggle_line_numbers(self._settings.show_line_numbers)
        self._set_split_mode(self._settings.split_view_mode)
        self._apply_minimap_state(self._settings.minimap_enabled)
        self._apply_shortcut_preset()
        self._apply_font_settings()
        self._apply_fold_style()
        self._apply_style_overrides_all()
        self._apply_indent_all()
        self._apply_highlight_style()
        self._apply_marker_pen_style()
        self._apply_line_label_style()
        self._apply_symbol_style()
        self._apply_outline_state(self._settings.outline_visible)
        self._sync_auxiliary_editors()
        self._sync_status_widget_visibility()
        self._update_minimap_viewport()
        # keep the menu checkmarks in step with the applied settings
        self._view_actions["always_on_top"].setChecked(self._settings.always_on_top)
        self._view_actions["wrap"].setChecked(self._settings.wrap_enabled)
        self._view_actions["line_numbers"].setChecked(self._settings.show_line_numbers)
        if self._fold_lines_action is not None:
            self._fold_lines_action.setChecked(self._settings.fold_lines_enabled)
        # T18: keep the show/hide symbol checkmarks in step.
        self._show_whitespace_action.setChecked(self._settings.show_whitespace)
        self._show_eol_action.setChecked(self._settings.show_eol)
        self._check_theme_action(self._theme.id)
        # UI style: show the classic menu bar or the ribbon command bar.
        self._apply_ui_mode()
        self._apply_ribbon_options()
        # T10: the title-bar path mode may have changed.
        self._update_title()

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            "About Notepad++",
            "Notepad++ cross-platform implementation in Python + Qt6 (PyQt6 + QScintilla).\n"
            "Cross-platform, GPLv3.\n"
            f"Update channel: {update_channel_label(self._settings.update_channel)}",
        )

    # ------------------------------------------------ M9: update check
    def _on_check_update(self) -> str:
        """Check the local channel manifest and report via status bar.

        Returns the human-readable report so tests (headless) can assert on it
        without intercepting a dialog.
        """
        config = self.services.path.get_app_path(PathScope.CONFIG, APP_NAME)
        manifest = default_manifest_path(config)
        channel = normalize_update_channel(self._settings.update_channel)
        try:
            data = load_manifest(manifest)
            info = check_update(_app_version(), data, channel)
        except UpdateError as exc:
            report = f"Update check failed: {exc}"
            self._statusbar_message(report)
            if not self._headless():
                QMessageBox.information(self, "Check for Updates", report)
            return report
        report = format_report(info)
        summary = f"Update available: {info.latest_version}" if info.has_update else "Up to date."
        self._statusbar_message(summary)
        if not self._headless():
            QMessageBox.information(self, "Check for Updates", report)
        return report

    # -------------------------------------------------------- text events
    def _on_text_changed(self, editor: Editor) -> None:
        state = self._state_for_editor(editor)
        # P1-4: schedule a change snapshot (coalesced: one operation like
        # setText/replace emits several textChanged signals -- the 0ms timer
        # records only the final text; skip while restoring history).
        if state is not None and not self._history_restoring:
            self._schedule_history_capture(editor)
        if state and not state.dirty:
            state.dirty = True
            self._update_title()
        editor.refresh_line_number_width()
        if state and state.highlight_store.rules():
            apply_highlights(editor, state.highlight_store)
        # Debounced diagnostics refresh (400 ms) -- the timer is single-shot.
        self._diag_timer.start()
        # T19: debounced outline refresh (same cadence).
        self._outline_timer.start()
        # M6: split/minimap share the document, so only the viewport moves.
        self._update_minimap_viewport()

    def _on_cursor_moved(self, editor: Editor) -> None:
        line, col = editor.getCursorPosition()
        self._status_labels["cursor"].setText(f"Ln {line + 1}, Col {col + 1}")
        self._status_labels["encoding"].setText(self._encoding_label_for(editor))
        self._status_labels["eol"].setText(eol_str(editor.current_eol_mode()))
        # M6: keep the split pane caret and the minimap viewport in step.
        if (
            self._split_editor is not None
            and self._settings.split_view_mode != SPLIT_NONE
            and self._state_for_editor(editor) is not None
        ):
            split_sync_cursor(self._split_editor, editor)
        self._update_minimap_viewport()

    def _state_for_editor(self, editor: Editor) -> EditorState | None:
        for s in self._states:
            if s.editor is editor:
                return s
        return None

    def _encoding_label_for(self, editor: Editor) -> str:
        s = self._state_for_editor(editor)
        return encoding_label(s.encoding) if s else encoding_label(TextEncoding.UTF8)

    # --------------------------------------------------------- title/status
    def _on_open_containing_directory(self) -> None:
        """T10: open the folder containing the current file in the file manager."""
        state = self._current_state()
        if state is None or not state.path:
            self._statusbar_message("Nothing to reveal: the active tab is unsaved.")
            return
        directory = os.path.dirname(state.path) or state.path
        if open_in_file_manager(directory):
            self._statusbar_message(f"Opened folder: {directory}")
        else:
            self._statusbar_message(f"Could not open folder: {directory}")

    def _update_title(self) -> None:
        state = self._current_state()
        if state is None:
            self.setWindowTitle("Notepad++")
            if getattr(self, "_title_bar", None) is not None:
                self._title_bar.set_title("Notepad++")
            return
        tab_name = os.path.basename(state.path) if state.path else "new 1"
        self._tabs.setTabText(
            self._tabs.currentIndex(), ("*" if state.dirty else "") + tab_name
        )
        # T10: the title bar shows the file name or the absolute path; an
        # unsaved (temporary) tab always shows just the file name.
        if state.path and self._settings.titlebar_path_mode == TITLEBAR_PATH:
            shown = state.path
        else:
            shown = tab_name
        full = f"{shown}{'*' if state.dirty else ''} - Notepad++"
        self.setWindowTitle(full)
        if getattr(self, "_title_bar", None) is not None:
            self._title_bar.set_title(f"{shown}{'*' if state.dirty else ''}")

    def _refresh_status_bar(self) -> None:
        state = self._current_state()
        if state is None:
            return
        line, col = state.editor.getCursorPosition()
        self._status_labels["cursor"].setText(f"Ln {line + 1}, Col {col + 1}")
        self._status_labels["encoding"].setText(encoding_label(state.encoding))
        self._status_labels["eol"].setText(eol_str(state.eol_mode))
        self._status_labels["language"].setText(state.lexer_name)

    # ------------------------------------------------------------ session
    def _session_file(self) -> Path:
        return self.services.path.get_app_path(PathScope.CONFIG, APP_NAME) / "session.json"

    def _restore_session(self) -> None:
        sp = self._session_file()
        if not sp.exists():
            return
        try:
            data = json.loads(sp.read_text())
            for path in data.get("open_files", [])[:20]:
                if os.path.exists(path):
                    self._open_path(path)
        except (ValueError, OSError):
            pass

    def _save_session(self) -> None:
        paths = [s.path for s in self._states if s.path]
        try:
            self._session_file().parent.mkdir(parents=True, exist_ok=True)
            self._session_file().write_text(
                json.dumps({"open_files": paths}, ensure_ascii=False, indent=2)
            )
        except OSError:
            pass

    # ------------------------------------------------------ drag & drop
    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """Accept file drags so external files can be dropped to open."""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """Open every dropped local file (multi-file drag is supported)."""
        urls = event.mimeData().urls()
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        for path in paths:
            if os.path.exists(path):
                self._open_path(path)

    # ------------------------------------------------------------ close
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._stop_debug_poll()
        self._debugger.shutdown()
        self._save_session()
        self._save_settings()
        # M7: a clean exit clears the crash-recovery journal so it is not
        # mistaken for an unclean shutdown on the next launch (C++ closeEvent ->
        # ClearCrashRecoveryJournal()).
        self._clear_crash_recovery_journal()
        event.accept()
