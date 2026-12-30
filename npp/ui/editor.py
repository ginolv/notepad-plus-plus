"""QScintilla editor wrapper.

A thin subclass of :class:`QsciScintilla` that wires up the common Notepad++
editor behaviors: line-number margin, code-folding margin, current-line
highlight, brace matching, UTF-8 mode, and a lexer registry keyed by file
extension / language name.
"""
from __future__ import annotations

import re

from npp.qt import QColor, QFont, QPoint, QToolTip, QsciScintilla, pyqtSignal
from npp.qt import (  # noqa: F401
    QsciLexer,
    QsciLexerAVS,
    QsciLexerBash,
    QsciLexerBatch,
    QsciLexerCMake,
    QsciLexerCPP,
    QsciLexerCSS,
    QsciLexerCSharp,
    QsciLexerCoffeeScript,
    QsciLexerD,
    QsciLexerDiff,
    QsciLexerFortran,
    QsciLexerFortran77,
    QsciLexerHTML,
    QsciLexerIDL,
    QsciLexerIntelHex,
    QsciLexerJava,
    QsciLexerJavaScript,
    QsciLexerJSON,
    QsciLexerLua,
    QsciLexerMASM,
    QsciLexerMakefile,
    QsciLexerMarkdown,
    QsciLexerMatlab,
    QsciLexerNASM,
    QsciLexerOctave,
    QsciLexerPascal,
    QsciLexerPerl,
    QsciLexerPO,
    QsciLexerPOV,
    QsciLexerPostScript,
    QsciLexerProperties,
    QsciLexerPython,
    QsciLexerRuby,
    QsciLexerSQL,
    QsciLexerSRec,
    QsciLexerSpice,
    QsciLexerTCL,
    QsciLexerTeX,
    QsciLexerTekHex,
    QsciLexerVHDL,
    QsciLexerVerilog,
    QsciLexerXML,
    QsciLexerYAML,
)

from ..core.encoding import EolMode
from ..core.highlight import (
    DEFAULT_LINE_LABEL_COLOR,
    DEFAULT_MARKER_PEN_ALPHA,
    DEFAULT_MARKER_PEN_COLOR,
    LINE_LABEL_FILL_ALPHA,
    blend_on_background,
    normalize_alpha,
    normalize_color,
)
from ..core.settings import DEFAULT_INDENT_WIDTH

# -- lexer factory aliases -------------------------------------------------
_py = QsciLexerPython
_cpp = QsciLexerCPP
_js = QsciLexerJavaScript
_json = QsciLexerJSON
_html = QsciLexerHTML
_xml = QsciLexerXML
_css = QsciLexerCSS
_bash = QsciLexerBash
_sql = QsciLexerSQL
_java = QsciLexerJava
_markdown = QsciLexerMarkdown
_yaml = QsciLexerYAML
_cmake = QsciLexerCMake
_lua = QsciLexerLua
_ruby = QsciLexerRuby
_perl = QsciLexerPerl
_tex = QsciLexerTeX
_diff = QsciLexerDiff
_properties = QsciLexerProperties
_vhdl = QsciLexerVHDL
_verilog = QsciLexerVerilog
_pascal = QsciLexerPascal
_fortran = QsciLexerFortran
_matlab = QsciLexerMatlab
_batch = QsciLexerBatch
_tcl = QsciLexerTCL
_makefile = QsciLexerMakefile
# P2-5: stock lexers that were available but unregistered (previously plain
# text).  Asm / Hex are abstract base classes, so MASM+NASM / IntelHex+TekHex
# are used instead.
_asm = QsciLexerMASM
_nasm = QsciLexerNASM
_avs = QsciLexerAVS
_cs = QsciLexerCSharp
_coffee = QsciLexerCoffeeScript
_d = QsciLexerD
_fortran77 = QsciLexerFortran77
_ihex = QsciLexerIntelHex
_tehex = QsciLexerTekHex
_ps = QsciLexerPostScript
_srec = QsciLexerSRec
_spice = QsciLexerSpice
_idl = QsciLexerIDL
_octave = QsciLexerOctave
_gettext = QsciLexerPO
_pov = QsciLexerPOV


def _udl_lexer_factory(language_id: str):
    """Build a zero-arg lexer factory for a built-in UDL language."""

    def factory() -> "QsciLexer":
        from ..core.builtin_languages import builtin_udl_definition
        from .udl_lexer import UdlLexer

        definition = builtin_udl_definition(language_id)
        return UdlLexer(definition)

    return factory


# Languages QScintilla has no stock lexer for -> built-in UDL machinery.
_dockerfile_lexer = _udl_lexer_factory("dockerfile")
_go_lexer = _udl_lexer_factory("go")
_rust_lexer = _udl_lexer_factory("rust")
_actionscript_lexer = _udl_lexer_factory("actionscript")
_asp_lexer = _udl_lexer_factory("asp")
_erlang_lexer = _udl_lexer_factory("erlang")
_json5_lexer = _udl_lexer_factory("json5")
_jsp_lexer = _udl_lexer_factory("jsp")
_lisp_lexer = _udl_lexer_factory("lisp")
_php_lexer = _udl_lexer_factory("php")
_powershell_lexer = _udl_lexer_factory("powershell")
_registry_lexer = _udl_lexer_factory("registry")
_scheme_lexer = _udl_lexer_factory("scheme")
_toml_lexer = _udl_lexer_factory("toml")
_vb_lexer = _udl_lexer_factory("vb")


def _vue_sfc_lexer() -> "QsciLexer":
    """Build a Vue SFC lexer (template/script/style, one file)."""
    from .vue_sfc_lexer import VueSfcLexer

    return VueSfcLexer()


def _logfile_lexer() -> "QsciLexer":
    """Build the fixed-colour log-file lexer (semantic level colours)."""
    from .logfile_lexer import LogLexer

    return LogLexer()


def _find_all(text: str, needle: str, whole_word: bool = True) -> list[int]:
    """Start offsets of every non-overlapping occurrence of ``needle``.

    Whole-word matching uses ``\\b`` boundaries so ``foo`` does not match inside
    ``foobar``. The search is case-sensitive (mirrors the multi-cursor default).
    """
    if not needle:
        return []
    pattern = re.escape(needle)
    if whole_word:
        pattern = rf"\b{pattern}\b"
    return [m.start() for m in re.finditer(pattern, text)]


class Editor(QsciScintilla):
    """Scintilla-backed editor widget."""

    #: emitted when the user picks an item from the completion user-list.
    completion_activated = pyqtSignal(str)

    #: indicator slot reserved for squiggly diagnostics.
    _DIAG_INDICATOR = 2
    #: indicator slot reserved for "find references" highlights.
    _REF_INDICATOR = 3
    #: indicator slot reserved for Vim search matches (the minimap uses slot 4
    #: on its own separate widget; marker-pen text uses 5..11, tokens 1/12..31).
    _VIM_SEARCH_INDICATOR = 4
    _COMPLETION_LIST_ID = 1
    #: marker slot for breakpoints (shown in the line-number margin).
    _BREAKPOINT_MARKER = 1
    #: marker slot for the current debugger stop line.
    _EXEC_MARKER = 2

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._setup()
        self._setup_m4()

    # -- setup -------------------------------------------------------------
    def _setup(self) -> None:
        self.setUtf8(True)
        # P1-1: per-language style overrides (applied on top of the theme).
        self._style_overrides: dict = {}

        # Line number margin.
        self.setMarginType(0, QsciScintilla.MarginType.NumberMargin)
        self.setMarginWidth(0, "0000")
        self.setMarginsBackgroundColor(QColor("#F2F2F2"))
        self.setMarginsForegroundColor(QColor("#616161"))

        # Code folding margin (boxed *tree* style: boxes + connecting fold
        # lines so the extent of a fold is visible, like Notepad++).
        self.setMarginType(1, QsciScintilla.MarginType.SymbolMargin)
        self.setMarginSensitivity(1, True)
        self.setFolding(QsciScintilla.FoldStyle.BoxedTreeFoldStyle, 1)

        # Caret / current line.
        self.setCaretLineVisible(True)
        self.setCaretLineBackgroundColor(QColor("#F7FAFF"))

        # Brace matching.
        self.setBraceMatching(QsciScintilla.BraceMatch.SloppyBraceMatch)

        # Default font.
        font = QFont("Monospace", 11)
        font.setFixedPitch(True)
        self.setFont(font)

        # Indentation.
        self.setIndentationsUseTabs(False)
        self.setTabWidth(DEFAULT_INDENT_WIDTH)
        self.setIndentationWidth(DEFAULT_INDENT_WIDTH)
        self.setAutoIndent(True)
        self.setBackspaceUnindents(True)
        self.setIndentationGuides(True)

        # Wrap toggle (off by default).
        self.setWrapMode(QsciScintilla.WrapMode.WrapNone)

    def _setup_m4(self) -> None:
        """Autocompletion + diagnostics plumbing (M4 language services)."""
        self.setAutoCompletionSource(QsciScintilla.AutoCompletionSource.AcsAll)
        self.setAutoCompletionThreshold(2)
        self.setAutoCompletionCaseSensitivity(False)
        self.userListActivated.connect(self._on_user_list_activated)

    # -- public API --------------------------------------------------------
    def set_eol_mode(self, eol_mode: EolMode) -> None:
        eol_map = {
            EolMode.CRLF: QsciScintilla.EolMode.EolWindows,
            EolMode.LF: QsciScintilla.EolMode.EolUnix,
            EolMode.CR: QsciScintilla.EolMode.EolMac,
        }
        self.setEolMode(eol_map[eol_mode])

    def current_eol_mode(self) -> EolMode:
        eol = self.eolMode()
        if eol == QsciScintilla.EolMode.EolWindows:
            return EolMode.CRLF
        if eol == QsciScintilla.EolMode.EolMac:
            return EolMode.CR
        return EolMode.LF

    def set_lexer(self, lexer: QsciLexer | None) -> None:
        # Reparent the lexer to the editor so it survives past the caller's
        # reference -- otherwise PyQt destroys it (and the highlighting) as soon
        # as the local variable goes out of scope.
        if lexer is not None and lexer.parent() is None:
            lexer.setParent(self)
        self.setLexer(lexer)

    def refresh_line_number_width(self) -> None:
        digits = max(3, len(str(max(1, self.lines()))))
        self.setMarginWidth(0, "0" * digits)

    def set_indent_width(self, width: int) -> None:
        """Set the indentation step and tab display width (columns, >= 1).

        Both are driven together so the auto-indent step matches how tabs and
        leading whitespace render.
        """
        width = max(1, int(width))
        self.setIndentationWidth(width)
        self.setTabWidth(width)

    def set_theme(self, theme: "object") -> None:
        """Paint a core Theme onto this editor and its current lexer."""
        from .theme import apply_theme_to_editor, apply_theme_to_lexer

        apply_theme_to_editor(self, theme)
        lexer = self.lexer()
        if lexer is not None:
            apply_theme_to_lexer(lexer, theme)
            # P1-2: UDL lexers keep their definition's own colours.
            if hasattr(lexer, "apply_colors"):
                lexer.apply_colors()
            # P1-1: re-apply per-language overrides on top of the theme.
            self._apply_style_overrides()

    # -- P1-1 style overrides ----------------------------------------------
    def set_style_overrides(self, overrides: dict | None) -> None:
        """Store and apply per-language style overrides on the current lexer."""
        self._style_overrides = dict(overrides or {})
        self._apply_style_overrides()

    def _apply_style_overrides(self) -> None:
        from .style_config import apply_style_overrides

        apply_style_overrides(self, getattr(self, "_style_overrides", {}))

    # -- T1 font selection --------------------------------------------------
    def apply_font(self, font: "object") -> None:
        """Apply an :class:`~npp.core.fonts.EditorFont` to this editor."""
        from .fonts import apply_font

        apply_font(self, font)

    # -- T6 fold-line controls ---------------------------------------------
    def enable_fold_lines(self, on: bool = True) -> int:
        """Show/hide the fold lines at every level. Returns the flags set."""
        from .folding import set_fold_lines

        return set_fold_lines(self, on)

    def set_fold_line_colors(self, colors) -> int:
        """Assign fold-line colours per level. Returns the number applied."""
        from .folding import apply_fold_line_colours

        return apply_fold_line_colours(self, colors)

    def set_fold_margin_colors(self, color: int, highlight: int) -> None:
        """Colour the fold margin background and its highlighted fold."""
        from .folding import set_fold_margin_colours

        set_fold_margin_colours(self, color, highlight)

    # -- M4 language services ----------------------------------------------
    def show_completions(self, labels: list[str]) -> bool:
        """Show a custom completion list. Returns ``False`` when it is empty."""
        if not labels:
            return False
        self.showUserList(Editor._COMPLETION_LIST_ID, labels)
        return True

    def _on_user_list_activated(self, _list_id: int, text: str) -> None:
        self.completion_activated.emit(text)

    def show_hover(self, contents: str) -> None:
        """Show hover info as a tooltip anchored at the caret.

        NOTE: QScintilla's ``callTip(x, y, text)`` is exposed in this binding as
        a no-argument method (and ``callTipCancel`` is missing), so the reliable
        cross-version way to surface hover information is a tooltip. There is no
        ``cursorRect()`` either, so the caret pixel position is read through the
        Scintilla ``SCI_POINT*FROMPOSITION`` messages.
        """
        pos = self.SendScintilla(QsciScintilla.SCI_GETCURRENTPOS)
        x = self.SendScintilla(QsciScintilla.SCI_POINTXFROMPOSITION, 0, pos)
        y = self.SendScintilla(QsciScintilla.SCI_POINTYFROMPOSITION, 0, pos)
        anchor = self.mapToGlobal(self.rect().topLeft())
        QToolTip.showText(anchor + QPoint(x, y), contents, self)

    def clear_hover(self) -> None:
        QToolTip.hideText()

    def clear_diagnostics(self) -> None:
        """Clear every squiggle indicator (indicator slot 2)."""
        last_line = max(0, self.lines() - 1)
        self.clearIndicatorRange(0, 0, last_line, self.lineLength(last_line) + 1, Editor._DIAG_INDICATOR)

    def show_diagnostics(self, items) -> int:
        """Paint a squiggle under each diagnostic range. Returns the count."""
        self.indicatorDefine(QsciScintilla.IndicatorStyle.SquiggleIndicator, Editor._DIAG_INDICATOR)
        self.setIndicatorDrawUnder(True, Editor._DIAG_INDICATOR)
        self.setIndicatorForegroundColor(QColor("#CC0000"), Editor._DIAG_INDICATOR)
        self.clear_diagnostics()
        count = 0
        for item in items:
            start, end = item.range.start, item.range.end
            if end.line < start.line or start.line >= self.lines():
                continue
            self.fillIndicatorRange(start.line, start.character, end.line, end.character, Editor._DIAG_INDICATOR)
            count += 1
        return count

    def show_references(self, ranges) -> int:
        """Paint a box highlight over each reference range. Returns the count."""
        self.indicatorDefine(QsciScintilla.IndicatorStyle.RoundBoxIndicator, Editor._REF_INDICATOR)
        self.setIndicatorDrawUnder(True, Editor._REF_INDICATOR)
        self.setIndicatorForegroundColor(QColor("#0000CC"), Editor._REF_INDICATOR)
        self.clear_references()
        count = 0
        for r in ranges:
            start, end = r.start, r.end
            if end.line < start.line or start.line >= self.lines():
                continue
            self.fillIndicatorRange(start.line, start.character, end.line, end.character, Editor._REF_INDICATOR)
            count += 1
        return count

    def clear_references(self) -> None:
        """Clear the reference highlight indicator."""
        last_line = max(0, self.lines() - 1)
        self.clearIndicatorRange(0, 0, last_line, self.lineLength(last_line) + 1, Editor._REF_INDICATOR)

    # -- T17 Vim search match highlighting ----------------------------------
    def highlight_search(self, pattern: str) -> int:
        """Highlight every literal occurrence of ``pattern`` (Vim ``/``/``?``).

        Returns the number of matches painted.  Scintilla indicators have no
        alpha channel, so the amber tint is pre-composited over the editor's
        true background (see ``editor_background_color``) to stay legible in
        both light and dark themes.
        """
        self.clear_search_highlight()
        if not pattern:
            return 0
        from ..core.highlight import blend_on_background
        from ..core.vimmode import find_all_search
        from .tokenhighlights import _offset_to_line_col, editor_background_color

        slot = Editor._VIM_SEARCH_INDICATOR
        visible = blend_on_background(0xFFC400, editor_background_color(self), 0x50)
        self.indicatorDefine(QsciScintilla.IndicatorStyle.StraightBoxIndicator, slot)
        self.setIndicatorDrawUnder(True, slot)
        self.setIndicatorForegroundColor(QColor(visible), slot)
        text = self.text()
        count = 0
        for start, end in find_all_search(text, pattern):
            s_line, s_col = _offset_to_line_col(text, start)
            e_line, e_col = _offset_to_line_col(text, end)
            self.fillIndicatorRange(s_line, s_col, e_line, e_col, slot)
            count += 1
        return count

    def clear_search_highlight(self) -> None:
        """Clear every Vim search-match indicator range."""
        last_line = max(0, self.lines() - 1)
        self.clearIndicatorRange(
            0, 0, last_line, self.lineLength(last_line) + 1,
            Editor._VIM_SEARCH_INDICATOR,
        )

    # -- M8 breakpoints / execution line ------------------------------------
    # Marker numbers live in Scintilla's 0..31 marker space; bit ``n`` of a
    # margin's marker mask decides whether that margin displays marker ``n``.

    def setup_breakpoints(self) -> None:
        """Make the line-number margin able to show breakpoint and stop marks."""
        self.markerDefine(QsciScintilla.MarkerSymbol.Circle, Editor._BREAKPOINT_MARKER)
        self.setMarkerBackgroundColor(QColor("#CC0000"), Editor._BREAKPOINT_MARKER)
        self.setMarkerForegroundColor(QColor("#FFFFFF"), Editor._BREAKPOINT_MARKER)
        self.markerDefine(QsciScintilla.MarkerSymbol.DownTriangle, Editor._EXEC_MARKER)
        self.setMarkerBackgroundColor(QColor("#2E8B57"), Editor._EXEC_MARKER)
        self.setMarkerForegroundColor(QColor("#FFFFFF"), Editor._EXEC_MARKER)
        # OR into the existing mask so later margin-mask writers (e.g. the T8
        # marker pen) do not clobber the breakpoint / stop bits.
        mask = self.marginMarkerMask(0) | (1 << Editor._BREAKPOINT_MARKER) | (1 << Editor._EXEC_MARKER)
        self.setMarginMarkerMask(0, mask)

    def set_breakpoint(self, line: int, on: bool = True) -> None:
        """Toggle the breakpoint marker on ``line`` (0-based)."""
        if line < 0 or line >= self.lines():
            return
        if on:
            self.markerAdd(line, Editor._BREAKPOINT_MARKER)
        else:
            self.markerDelete(line, Editor._BREAKPOINT_MARKER)

    def has_breakpoint(self, line: int) -> bool:
        """True when ``line`` (0-based) carries a breakpoint marker."""
        if line < 0 or line >= self.lines():
            return False
        return bool(int(self.SendScintilla(QsciScintilla.SCI_MARKERGET, line, Editor._BREAKPOINT_MARKER)))

    def clear_breakpoints(self) -> None:
        """Remove every breakpoint marker."""
        self.SendScintilla(QsciScintilla.SCI_MARKERDELETEALL, Editor._BREAKPOINT_MARKER)

    def set_execution_line(self, line: int | None) -> None:
        """Mark the current stop line (0-based), or clear the mark if ``None``."""
        self.clear_execution_line()
        if line is None or line < 0 or line >= self.lines():
            return
        self.markerAdd(line, Editor._EXEC_MARKER)

    def clear_execution_line(self) -> None:
        self.SendScintilla(QsciScintilla.SCI_MARKERDELETEALL, Editor._EXEC_MARKER)

    # -- T8 marker pen (full-line background colour) ------------------------
    #: marker slot for the marker pen.  Slot 3 is free: 1 = breakpoint, 2 =
    #: debugger stop line, 22..28 = folding markers (see setup_breakpoints and
    #: the folding module).  Uses ``MarkerSymbol.Background`` so the mark covers
    #: the whole line rather than just the margin.
    _MARKER_PEN_MARKER = 3

    #: marker slot for the line-label row background wash (T13).
    _LINE_LABEL_MARKER = 4
    #: marker slot for the line-label gutter symbol (T13).
    _LINE_LABEL_GUTTER_MARKER = 5
    #: marker slot for user bookmarks (P0-5).  Slot 6 is free: 1 = breakpoint,
    #: 2 = debugger stop, 3 = marker pen, 4/5 = line labels, 22+ = folding.
    _BOOKMARK_MARKER = 6

    def setup_marker_pen(self, color: int | None = None, alpha: int | None = None) -> None:
        """Define the marker pen and apply ``color`` / ``alpha`` to it.

        ``color`` is the pen colour (0xRRGGBB, default :data:`DEFAULT_MARKER_PEN_COLOR`);
        ``alpha`` (0..255, default :data:`DEFAULT_MARKER_PEN_ALPHA`) is composited
        over the editor's true background, since Scintilla markers carry no alpha
        channel (the same pre-composite trick the T7 token highlights use).

        Idempotent and order-independent: safe to call again after the colour,
        the alpha or the theme background changes.
        """
        from .tokenhighlights import editor_background_color

        self.markerDefine(
            QsciScintilla.MarkerSymbol.Background, Editor._MARKER_PEN_MARKER
        )
        pen = normalize_color(color) if color is not None else None
        pen = pen if pen is not None else DEFAULT_MARKER_PEN_COLOR
        alpha_value = normalize_alpha(
            alpha if alpha is not None else DEFAULT_MARKER_PEN_ALPHA
        )
        visible = blend_on_background(pen, editor_background_color(self), alpha_value)
        self.setMarkerBackgroundColor(QColor(visible), Editor._MARKER_PEN_MARKER)
        # A marker only renders when its bit is enabled in some margin's mask.
        self.setMarginMarkerMask(
            0, self.marginMarkerMask(0) | (1 << Editor._MARKER_PEN_MARKER)
        )
        # Clicking the line-number margin flips the pen on that line.
        if not getattr(self, "_marker_pen_wired", False):
            self._marker_pen_wired = True
            self.setMarginSensitivity(0, True)
            self.marginClicked.connect(self._on_margin_clicked)

    def set_marker_pen(self, line: int, on: bool = True) -> None:
        """Paint ``line`` with the marker pen (or erase the pen from it)."""
        if line < 0 or line >= self.lines():
            return
        if on:
            self.SendScintilla(QsciScintilla.SCI_MARKERADD, line, Editor._MARKER_PEN_MARKER)
        else:
            self.SendScintilla(QsciScintilla.SCI_MARKERDELETE, line, Editor._MARKER_PEN_MARKER)

    def toggle_marker_pen(self, line: int) -> bool:
        """Flip the marker pen on ``line``; returns the new on-state."""
        on = not self.has_marker_pen(line)
        self.set_marker_pen(line, on)
        return on

    def has_marker_pen(self, line: int) -> bool:
        """True when ``line`` carries a marker pen mark."""
        if line < 0 or line >= self.lines():
            return False
        return bool(
            int(self.SendScintilla(QsciScintilla.SCI_MARKERGET, line, Editor._MARKER_PEN_MARKER))
            & (1 << Editor._MARKER_PEN_MARKER)
        )

    def clear_marker_pens(self) -> int:
        """Erase every marker pen mark; returns how many were removed."""
        count = len(self.marked_lines())
        self.SendScintilla(QsciScintilla.SCI_MARKERDELETEALL, Editor._MARKER_PEN_MARKER)
        return count

    def marked_lines(self) -> list[int]:
        """Every marker-pen-marked line, ascending (0-based)."""
        return [line for line in range(self.lines()) if self.has_marker_pen(line)]

    def _on_margin_clicked(self, margin: int, line: int, _state: object) -> None:
        """A click on the line-number margin flips the marker pen."""
        if margin != 0:
            return
        if 0 <= line < self.lines():
            self.toggle_marker_pen(line)

    def current_line_0based(self) -> int:
        """The line the caret is on (0-based), for breakpoint toggling."""
        position = self.SendScintilla(QsciScintilla.SCI_GETCURRENTPOS)
        return int(self.SendScintilla(QsciScintilla.SCI_LINEFROMPOSITION, position) or 0)

    # -- T13: line labels ---------------------------------------------------
    def setup_line_labels(self, color: int | None = None) -> None:
        """Define the line-label markers and paint them with ``color``.

        A line label is two markers on the same line: a gutter symbol (the
        ``Bookmark`` glyph in the line-number margin) and a full-line background
        wash. The wash has no alpha in Scintilla, so it is pre-composited over
        the editor's true background at :data:`LINE_LABEL_FILL_ALPHA`.

        Idempotent and order-independent (safe to re-apply after the colour or
        the theme background changes).
        """
        from .tokenhighlights import editor_background_color

        label = normalize_color(color) if color is not None else None
        label = label if label is not None else DEFAULT_LINE_LABEL_COLOR
        self._line_label_color = label
        # Gutter symbol (visible at the line number).
        self.markerDefine(
            QsciScintilla.MarkerSymbol.Bookmark, Editor._LINE_LABEL_GUTTER_MARKER
        )
        self.setMarkerBackgroundColor(QColor(label), Editor._LINE_LABEL_GUTTER_MARKER)
        # Row background wash (pre-composited over the true background).
        fill = blend_on_background(
            label, editor_background_color(self), LINE_LABEL_FILL_ALPHA
        )
        self.markerDefine(
            QsciScintilla.MarkerSymbol.Background, Editor._LINE_LABEL_MARKER
        )
        self.setMarkerBackgroundColor(QColor(fill), Editor._LINE_LABEL_MARKER)
        self.setMarginMarkerMask(
            0,
            self.marginMarkerMask(0)
            | (1 << Editor._LINE_LABEL_MARKER)
            | (1 << Editor._LINE_LABEL_GUTTER_MARKER),
        )

    def set_line_label(self, line: int, color: int | None = None) -> None:
        """Add a line label at ``line`` (0-based). No-op when out of range.

        Idempotent: calling it twice on the same line never stacks markers
        (Scintilla reference-counts them, so a stacked marker needs several
        deletes to clear).
        """
        if line < 0 or line >= self.lines():
            return
        if color is not None and color != getattr(self, "_line_label_color", None):
            self.setup_line_labels(color)
        if self.line_label(line):
            return
        self.SendScintilla(QsciScintilla.SCI_MARKERADD, line, Editor._LINE_LABEL_MARKER)
        self.SendScintilla(
            QsciScintilla.SCI_MARKERADD, line, Editor._LINE_LABEL_GUTTER_MARKER
        )

    def clear_line_label(self, line: int) -> bool:
        """Remove the line label at ``line``; True when one was present."""
        had = self.line_label(line)
        for slot in (
            Editor._LINE_LABEL_MARKER,
            Editor._LINE_LABEL_GUTTER_MARKER,
        ):
            self._drain_markers(line, slot)
        return had

    def _drain_markers(self, line: int, slot: int) -> None:
        """Delete every marker of ``slot`` on ``line``.

        Scintilla reference-counts markers: ``SCI_MARKERADD`` pushes a handle
        and ``SCI_MARKERDELETE`` pops one, so a stacked marker needs several
        deletes.  We loop until the bit clears (bounded to stay safe).
        """
        for _ in range(8):
            present = int(
                self.SendScintilla(QsciScintilla.SCI_MARKERGET, line, slot)
            ) & (1 << slot)
            if not present:
                break
            self.SendScintilla(QsciScintilla.SCI_MARKERDELETE, line, slot)

    def line_label(self, line: int) -> bool:
        """True when ``line`` carries a line label."""
        if line < 0 or line >= self.lines():
            return False
        return bool(
            int(self.SendScintilla(QsciScintilla.SCI_MARKERGET, line, Editor._LINE_LABEL_MARKER))
            & (1 << Editor._LINE_LABEL_MARKER)
        )

    def clear_all_line_labels(self) -> int:
        """Erase every line label; returns how many were removed."""
        count = len(self.labeled_lines())
        self.SendScintilla(QsciScintilla.SCI_MARKERDELETEALL, Editor._LINE_LABEL_MARKER)
        self.SendScintilla(
            QsciScintilla.SCI_MARKERDELETEALL, Editor._LINE_LABEL_GUTTER_MARKER
        )
        return count

    def labeled_lines(self) -> list[int]:
        """Every labelled line, ascending (0-based)."""
        return [line for line in range(self.lines()) if self.line_label(line)]

    # -- P0-5: bookmarks -----------------------------------------------------
    def setup_bookmarks(self) -> None:
        """Define the bookmark marker in the line-number margin (idempotent)."""
        self.markerDefine(QsciScintilla.MarkerSymbol.Bookmark, Editor._BOOKMARK_MARKER)
        self.setMarkerBackgroundColor(QColor("#1E88E5"), Editor._BOOKMARK_MARKER)
        self.setMarkerForegroundColor(QColor("#FFFFFF"), Editor._BOOKMARK_MARKER)
        self.setMarginMarkerMask(
            0, self.marginMarkerMask(0) | (1 << Editor._BOOKMARK_MARKER)
        )

    def set_bookmark(self, line: int, on: bool = True) -> None:
        """Add or remove the bookmark on ``line`` (0-based)."""
        if line < 0 or line >= self.lines():
            return
        if on:
            if not self.has_bookmark(line):
                self.markerAdd(line, Editor._BOOKMARK_MARKER)
        else:
            self._drain_markers(line, Editor._BOOKMARK_MARKER)

    def toggle_bookmark(self, line: int) -> bool:
        """Flip the bookmark on ``line``; returns the new on-state."""
        on = not self.has_bookmark(line)
        self.set_bookmark(line, on)
        return on

    def has_bookmark(self, line: int) -> bool:
        """True when ``line`` (0-based) carries a bookmark."""
        if line < 0 or line >= self.lines():
            return False
        return bool(
            int(self.SendScintilla(QsciScintilla.SCI_MARKERGET, line, Editor._BOOKMARK_MARKER))
            & (1 << Editor._BOOKMARK_MARKER)
        )

    def clear_bookmarks(self) -> int:
        """Erase every bookmark; returns how many were removed."""
        count = len(self.bookmarked_lines())
        self.SendScintilla(QsciScintilla.SCI_MARKERDELETEALL, Editor._BOOKMARK_MARKER)
        return count

    def bookmarked_lines(self) -> list[int]:
        """Every bookmarked line, ascending (0-based).

        Traversal uses the ``SCI_MARKERGET`` bitmask (``SCI_MARKERNEXT`` is
        unreliable in this binding -- see the pitfalls doc).
        """
        return [line for line in range(self.lines()) if self.has_bookmark(line)]

    def next_bookmark(self, line: int) -> int | None:
        """Next bookmarked line after ``line`` (wraps), or ``None`` if none."""
        marks = self.bookmarked_lines()
        if not marks:
            return None
        for mark in marks:
            if mark > line:
                return mark
        return marks[0]

    def prev_bookmark(self, line: int) -> int | None:
        """Previous bookmarked line before ``line`` (wraps), or ``None``."""
        marks = self.bookmarked_lines()
        if not marks:
            return None
        for mark in reversed(marks):
            if mark < line:
                return mark
        return marks[-1]

    # -- M5 multi-cursor ----------------------------------------------------
    # Scintilla drives multi-selection through raw SCI messages; QScintilla
    # exposes no convenience wrappers, so everything goes through SendScintilla.

    def enable_multiple_selection(self, on: bool = True) -> None:
        """Turn multiple selection / multiple caret on or off."""
        self.SendScintilla(QsciScintilla.SCI_SETMULTIPLESELECTION, 1 if on else 0)
        self.SendScintilla(QsciScintilla.SCI_SETADDITIONALSELECTIONTYPING, 1 if on else 0)

    def selection_count(self) -> int:
        """Number of current selections (>= 1 while editing)."""
        return int(self.SendScintilla(QsciScintilla.SCI_GETSELECTIONS) or 0)

    def add_cursor(self, line: int, col: int) -> None:
        """Add a caret at ``(line, col)`` to the selection set."""
        self.enable_multiple_selection(True)
        pos = self.positionFromLineIndex(line, col)
        self.SendScintilla(QsciScintilla.SCI_ADDSELECTION, pos, pos)

    def add_cursor_below(self) -> None:
        """Add a caret one line below the current main caret."""
        line, col = self.getCursorPosition()
        self.add_cursor(min(self.lines() - 1, line + 1), col)

    def add_cursor_above(self) -> None:
        """Add a caret one line above the current main caret."""
        line, col = self.getCursorPosition()
        self.add_cursor(max(0, line - 1), col)

    def cursor_positions(self) -> list[tuple[int, int]]:
        """Every selection caret as ``(line, col)`` (first is the main caret)."""
        positions: list[tuple[int, int]] = []
        for i in range(max(1, self.selection_count())):
            pos = int(self.SendScintilla(QsciScintilla.SCI_GETSELECTIONNCARET, i) or 0)
            line, col = self.lineIndexFromPosition(pos)
            positions.append((line, col))
        return positions

    def selection_ranges(self) -> list[tuple[int, int]]:
        """Every selection as ``(start_offset, end_offset)``."""
        ranges: list[tuple[int, int]] = []
        for i in range(max(1, self.selection_count())):
            start = int(self.SendScintilla(QsciScintilla.SCI_GETSELECTIONNSTART, i) or 0)
            end = int(self.SendScintilla(QsciScintilla.SCI_GETSELECTIONNEND, i) or 0)
            ranges.append((start, end))
        return ranges

    def set_main_selection(self, index: int) -> None:
        self.SendScintilla(QsciScintilla.SCI_SETMAINSELECTION, index)

    def clear_all_selections(self) -> None:
        """Collapse back to a single caret (removes the additional carets)."""
        self.SendScintilla(QsciScintilla.SCI_CLEARSELECTIONS)

    def select_all_occurrences(self) -> int:
        """Add a selection for every occurrence of the current selection."""
        needle = self._selection_text()
        if not needle:
            return self.selection_count()
        offsets = _find_all(self.text(), needle)
        if not offsets:
            return self.selection_count()
        ranges = self.selection_ranges()
        main = ranges[0] if ranges else (0, 0)
        self.enable_multiple_selection(True)
        self.SendScintilla(QsciScintilla.SCI_CLEARSELECTIONS)
        for offset in offsets:
            if (offset, offset + len(needle)) == main:
                continue  # already covered by the main selection
            self.SendScintilla(
                QsciScintilla.SCI_ADDSELECTION, offset, offset + len(needle)
            )
        return self.selection_count()

    def add_next_occurrence(self) -> int:
        """Add the next occurrence of the current selection to the selection set."""
        needle = self._selection_text()
        if not needle:
            return self.selection_count()
        caret = self.SendScintilla(QsciScintilla.SCI_GETCURRENTPOS)
        offsets = _find_all(self.text(), needle)
        following = [offset for offset in offsets if offset >= caret]
        if not following:
            following = offsets[1:] if len(offsets) > 1 else []
        self.enable_multiple_selection(True)
        for offset in following:
            self.SendScintilla(
                QsciScintilla.SCI_ADDSELECTION, offset, offset + len(needle)
            )
        return self.selection_count()

    def _selection_text(self) -> str:
        """Text of the first (main) selection, if any."""
        ranges = self.selection_ranges()
        if not ranges:
            return ""
        start, end = ranges[0]
        if end <= start:
            return ""
        return self.text()[start:end]

    def duplicate_selection(self) -> None:
        """Duplicate the current line/selection below (Ctrl+Shift+D)."""
        self.enable_multiple_selection(True)
        self.SendScintilla(QsciScintilla.SCI_SELECTIONDUPLICATE)

    def insert_text(self, text: str) -> None:
        """Insert ``text`` at every caret (programmatic broadcast).

        Scintilla broadcasts typed keys to all selections, but a programmatic
        ``insert`` only affects the main caret -- so apply the text to each
        selection explicitly, last-to-first, keeping one undo step.  The
        caret (and any other selections) are then advanced to the end of
        the inserted text, matching typed-key behaviour.
        """
        ranges = self.selection_ranges()
        if not ranges:
            self.insert(text)
            # ``insert`` leaves the caret where it was; walk it forward.
            pos = int(self.SendScintilla(QsciScintilla.SCI_GETCURRENTPOS) or 0)
            self.SendScintilla(
                QsciScintilla.SCI_GOTOPOS, pos + len(text.encode("utf-8"))
            )
            return
        payload = text.encode("utf-8")
        self.beginUndoAction()
        advanced = 0
        for start, end in sorted(ranges, key=lambda r: r[0], reverse=True):
            if end <= start:
                self.SendScintilla(QsciScintilla.SCI_INSERTTEXT, start, payload)
            else:
                # SCI_REPLACETARGET is the only range-replace present in the
                # PyQt6-QScintilla binding (SCI_REPLACETEXT does not exist).
                self.SendScintilla(QsciScintilla.SCI_SETTARGETSTART, start)
                self.SendScintilla(QsciScintilla.SCI_SETTARGETEND, end)
                self.SendScintilla(
                    QsciScintilla.SCI_REPLACETARGET, len(payload), payload
                )
            advanced = start + len(payload)
        self.endUndoAction()
        # place the caret after the last (lowest-offset) insertion point.
        self.SendScintilla(QsciScintilla.SCI_GOTOPOS, advanced)

    # -- T17 Vim-mode helpers ---------------------------------------------
    def cursor_offset(self) -> int:
        """Absolute caret offset (Scintilla SCI_GETCURRENTPOS).

        Scintilla addresses its buffer in UTF-8 bytes while the Vim engine
        speaks Python characters; convert so the engine always sees char
        offsets (``text()`` and this method then agree on coordinates).
        """
        byte_pos = int(self.SendScintilla(QsciScintilla.SCI_GETCURRENTPOS) or 0)
        doc = self.text()
        if byte_pos <= 0:
            return 0
        if byte_pos >= len(doc.encode("utf-8")):
            return len(doc)
        # Walk the UTF-8 encoding to find the char index for a byte offset.
        data = doc.encode("utf-8")
        return len(data[:byte_pos].decode("utf-8", errors="ignore"))

    def set_cursor_offset(self, pos: int) -> None:
        """Place the caret at an absolute offset and scroll it into view.

        ``pos`` is a **Python character offset** (the Vim engine's
        coordinate system); it is converted to Scintilla's UTF-8 byte
        addressing here and snapped to a character boundary so the caret
        can never land inside a multibyte sequence.
        """
        doc = self.text()
        pos = max(0, min(int(pos), len(doc)))
        byte_pos = len(doc[:pos].encode("utf-8"))
        length = int(self.SendScintilla(QsciScintilla.SCI_GETLENGTH))
        byte_pos = min(byte_pos, length)
        byte_pos = int(self.SendScintilla(QsciScintilla.SCI_POSITIONBEFORE, byte_pos + 1))
        line, col = self.lineIndexFromPosition(byte_pos)
        self.setCursorPosition(line, col)
        self.ensureCursorVisible()

    def apply_edit(self, start: int, end: int, text: str) -> None:
        """Replace ``[start, end)`` with ``text`` in one undo step.

        Unlike :meth:`insert_text` this targets an explicit range, which the
        Vim-mode engine (T17) needs for operator motions (``dw``, ``dd``...).

        The engine speaks **Python character offsets** while Scintilla
        messages address the buffer in **UTF-8 bytes**; this method is the
        single boundary between the two coordinate systems, so it converts
        char -> byte offsets here.  It uses the Scintilla *target* API
        (``SCI_SETTARGETSTART`` / ``SCI_SETTARGETEND`` /
        ``SCI_REPLACETARGET``): the ``SCI_REPLACETEXT`` constant does not
        exist in the PyQt6-QScintilla binding, and the target API is the
        documented way to replace an arbitrary range.
        """
        doc = self.text()
        length = int(self.SendScintilla(QsciScintilla.SCI_GETLENGTH))
        start = max(0, min(int(start), len(doc)))
        end = max(start, min(int(end), len(doc)))
        # char offset -> UTF-8 byte offset (Scintilla's addressing).
        byte_start = len(doc[:start].encode("utf-8"))
        byte_end = byte_start + len(doc[start:end].encode("utf-8"))
        payload = text.encode("utf-8")
        self.beginUndoAction()
        self.SendScintilla(QsciScintilla.SCI_SETTARGETSTART, byte_start)
        self.SendScintilla(QsciScintilla.SCI_SETTARGETEND, byte_end)
        self.SendScintilla(QsciScintilla.SCI_REPLACETARGET, len(payload), payload)
        self.endUndoAction()

    # -- T18 show/hide symbols -------------------------------------------
    def set_show_whitespace(self, on: bool) -> None:
        """Show spaces / tabs as visible glyphs (``WsVisible``)."""
        self.setWhitespaceVisibility(
            QsciScintilla.WhitespaceVisibility.WsVisible if on
            else QsciScintilla.WhitespaceVisibility.WsInvisible
        )

    def set_show_eol(self, on: bool) -> None:
        """Show end-of-line markers."""
        self.setEolVisibility(bool(on))

    def set_whitespace_size(self, size: int) -> None:
        """Whitespace glyph size in pixels (T18)."""
        self.setWhitespaceSize(int(size))

    # -- P0-8: hide/show lines ----------------------------------------------
    def hide_lines(self, start_line: int, end_line: int) -> None:
        """Hide the 0-based inclusive line range (Scintilla SCI_HIDELINES)."""
        self.SendScintilla(QsciScintilla.SCI_HIDELINES, start_line, end_line)

    def show_lines(self, start_line: int, end_line: int) -> None:
        """Show the 0-based inclusive line range again."""
        self.SendScintilla(QsciScintilla.SCI_SHOWLINES, start_line, end_line)

    def show_all_lines(self) -> None:
        """Show every hidden line."""
        self.SendScintilla(QsciScintilla.SCI_SHOWLINES, 0, max(0, self.lines() - 1))

    def line_visible(self, line: int) -> bool:
        """True when ``line`` (0-based) is not hidden."""
        return bool(self.SendScintilla(QsciScintilla.SCI_GETLINEVISIBLE, line))


class LexerRegistry:
    """Maps language ids / file extensions to QScintilla lexers.

    Mirrors the language coverage that `LexerStyleConfig` / `LanguageDetection`
    provide in the C++ port. Unknown languages fall back to the null lexer
    (plain text) rather than crashing.
    """

    #: extension -> lexer factory (dot included).
    _EXTENSION_MAP: dict[str, type[QsciLexer]] = {
        ".py": _py,
        ".pyw": _py,
        ".c": _cpp,
        ".h": _cpp,
        ".cpp": _cpp,
        ".hpp": _cpp,
        ".cc": _cpp,
        ".cxx": _cpp,
        ".js": _js,
        ".mjs": _js,
        ".ts": _js,
        ".vue": _vue_sfc_lexer,
        ".json": _json,
        ".html": _html,
        ".htm": _html,
        ".xml": _xml,
        ".css": _css,
        ".sh": _bash,
        ".bash": _bash,
        ".sql": _sql,
        ".java": _java,
        ".md": _markdown,
        ".markdown": _markdown,
        ".yaml": _yaml,
        ".yml": _yaml,
        ".cmake": _cmake,
        ".lua": _lua,
        ".rb": _ruby,
        ".pl": _perl,
        ".pm": _perl,
        ".tex": _tex,
        ".diff": _diff,
        ".patch": _diff,
        ".ini": _properties,
        ".conf": _properties,
        ".vhd": _vhdl,
        ".v": _verilog,
        ".pas": _pascal,
        ".f": _fortran,
        ".f90": _fortran,
        ".m": _matlab,
        ".bat": _batch,
        ".cmd": _batch,
        ".tcl": _tcl,
        ".t": _tcl,
        # P2-5: previously-plain-text extensions now get real highlighting.
        ".asm": _asm,
        ".nasm": _nasm,
        ".avs": _avs,
        ".avsi": _avs,
        ".cs": _cs,
        ".coffee": _coffee,
        ".litcoffee": _coffee,
        ".d": _d,
        ".f77": _fortran77,
        ".hex": _ihex,
        ".tek": _tehex,
        ".ps": _ps,
        ".srec": _srec,
        ".mot": _srec,
        ".scp": _spice,
        ".idl": _idl,
        ".po": _gettext,
        ".pot": _gettext,
        ".pov": _pov,
        ".dockerfile": _dockerfile_lexer,
        ".go": _go_lexer,
        ".rs": _rust_lexer,
        ".as": _actionscript_lexer,
        ".mx": _actionscript_lexer,
        ".asp": _asp_lexer,
        ".aspx": _asp_lexer,
        ".erl": _erlang_lexer,
        ".hrl": _erlang_lexer,
        ".json5": _json5_lexer,
        ".jsonc": _json5_lexer,
        ".jsp": _jsp_lexer,
        ".lsp": _lisp_lexer,
        ".lisp": _lisp_lexer,
        ".php": _php_lexer,
        ".php3": _php_lexer,
        ".php4": _php_lexer,
        ".php5": _php_lexer,
        ".phps": _php_lexer,
        ".phpt": _php_lexer,
        ".phtml": _php_lexer,
        ".ps1": _powershell_lexer,
        ".psm1": _powershell_lexer,
        ".psd1": _powershell_lexer,
        ".reg": _registry_lexer,
        ".scm": _scheme_lexer,
        ".smd": _scheme_lexer,
        ".ss": _scheme_lexer,
        ".toml": _toml_lexer,
        ".vb": _vb_lexer,
        ".vba": _vb_lexer,
        ".vbs": _vb_lexer,
        ".log": _logfile_lexer,
        ".logfile": _logfile_lexer,
    }

    #: language name (lowercase) -> lexer factory.
    _NAME_MAP: dict[str, type[QsciLexer]] = {
        "python": _py,
        "cpp": _cpp,
        "c": _cpp,
        "makefile": _makefile,
        "javascript": _js,
        "typescript": _js,
        "vue": _vue_sfc_lexer,
        "json": _json,
        "html": _html,
        "xml": _xml,
        "css": _css,
        "bash": _bash,
        "shell": _bash,
        "sql": _sql,
        "java": _java,
        "markdown": _markdown,
        "yaml": _yaml,
        "cmake": _cmake,
        "lua": _lua,
        "ruby": _ruby,
        "perl": _perl,
        "tex": _tex,
        "latex": _tex,
        "diff": _diff,
        "properties": _properties,
        "ini": _properties,
        "vhdl": _vhdl,
        "verilog": _verilog,
        "pascal": _pascal,
        "fortran": _fortran,
        "matlab": _matlab,
        "octave": _octave,
        "batch": _batch,
        "tcl": _tcl,
        # P2-5: stock lexers that were available but unregistered.
        "asm": _asm,
        "nasm": _nasm,
        "avs": _avs,
        "cs": _cs,
        "coffeescript": _coffee,
        "d": _d,
        "fortran77": _fortran77,
        "ihex": _ihex,
        "tehex": _tehex,
        "postscript": _ps,
        "srec": _srec,
        "spice": _spice,
        "idl": _idl,
        "gettext": _gettext,
        "pov": _pov,
        # no stock lexer -> built-in UDL machinery.
        "dockerfile": _dockerfile_lexer,
        "go": _go_lexer,
        "rust": _rust_lexer,
        "actionscript": _actionscript_lexer,
        "asp": _asp_lexer,
        "erlang": _erlang_lexer,
        "json5": _json5_lexer,
        "jsp": _jsp_lexer,
        "lisp": _lisp_lexer,
        "php": _php_lexer,
        "powershell": _powershell_lexer,
        "registry": _registry_lexer,
        "scheme": _scheme_lexer,
        "toml": _toml_lexer,
        "vb": _vb_lexer,
        "logfile": _logfile_lexer,
        "log": _logfile_lexer,
    }

    _EXT_TO_NAME: dict[str, str] = {
        ".py": "Python",
        ".c": "C",
        ".h": "C",
        ".cpp": "C++",
        ".hpp": "C++",
        ".js": "JavaScript",
        ".ts": "TypeScript",
        ".vue": "Vue",
        ".json": "JSON",
        ".html": "HTML",
        ".xml": "XML",
        ".css": "CSS",
        ".sh": "Shell",
        ".sql": "SQL",
        ".java": "Java",
        ".md": "Markdown",
        ".yaml": "YAML",
        ".cmake": "CMake",
        ".lua": "Lua",
        ".rb": "Ruby",
        ".pl": "Perl",
        ".tex": "LaTeX",
        ".diff": "Diff",
        ".ini": "INI",
        ".vhd": "VHDL",
        ".v": "Verilog",
        ".pas": "Pascal",
        ".f90": "Fortran",
        ".m": "MATLAB",
        ".bat": "Batch",
        ".tcl": "TCL",
        ".mk": "Makefile",
        # P2-5: previously-plain-text extensions.
        ".asm": "MASM",
        ".nasm": "NASM",
        ".avs": "AVS",
        ".cs": "C#",
        ".coffee": "CoffeeScript",
        ".litcoffee": "CoffeeScript",
        ".d": "D",
        ".f77": "Fortran 77",
        ".hex": "Intel Hex",
        ".tek": "TekHex",
        ".ps": "PostScript",
        ".srec": "S-Record",
        ".mot": "S-Record",
        ".scp": "SPICE",
        ".idl": "IDL",
        ".po": "Gettext",
        ".pot": "Gettext",
        ".pov": "POV-Ray",
        ".dockerfile": "Dockerfile",
        ".go": "Go",
        ".rs": "Rust",
        ".as": "ActionScript",
        ".mx": "ActionScript",
        ".asp": "ASP",
        ".aspx": "ASP",
        ".erl": "Erlang",
        ".hrl": "Erlang",
        ".json5": "JSON5",
        ".jsonc": "JSON5",
        ".jsp": "JSP",
        ".lsp": "Lisp",
        ".lisp": "Lisp",
        ".php": "PHP",
        ".php3": "PHP",
        ".php4": "PHP",
        ".php5": "PHP",
        ".phps": "PHP",
        ".phpt": "PHP",
        ".phtml": "PHP",
        ".ps1": "PowerShell",
        ".psm1": "PowerShell",
        ".psd1": "PowerShell",
        ".reg": "Registry",
        ".scm": "Scheme",
        ".smd": "Scheme",
        ".ss": "Scheme",
        ".toml": "TOML",
        ".vb": "VB",
        ".vba": "VB",
        ".vbs": "VB",
        ".log": "Log file",
        ".logfile": "Log file",
        # extension synonyms not explicitly listed above (they are detected by
        # _EXTENSION_MAP but previously had no display-name entry, so
        # language_name_for_path fell back to "Normal text").
        ".avsi": "AVS",
        ".bash": "Shell",
        ".cc": "C++",
        ".cmd": "Batch",
        ".conf": "INI",
        ".cxx": "C++",
        ".f": "Fortran",
        ".htm": "HTML",
        ".markdown": "Markdown",
        ".mjs": "JavaScript",
        ".patch": "Diff",
        ".pm": "Perl",
        ".pyw": "Python",
        ".t": "TCL",
        ".yml": "YAML",
    }

    #: language id (lowercase) -> human-readable display name.
    _DISPLAY: dict[str, str] = {
        "plain text": "Normal text",
        "python": "Python",
        "cpp": "C++",
        "c": "C",
        "makefile": "Makefile",
        "javascript": "JavaScript",
        "typescript": "TypeScript",
        "vue": "Vue",
        "json": "JSON",
        "html": "HTML",
        "xml": "XML",
        "css": "CSS",
        "bash": "Shell",
        "shell": "Shell",
        "sql": "SQL",
        "java": "Java",
        "markdown": "Markdown",
        "yaml": "YAML",
        "cmake": "CMake",
        "lua": "Lua",
        "ruby": "Ruby",
        "perl": "Perl",
        "tex": "LaTeX",
        "latex": "LaTeX",
        "diff": "Diff",
        "properties": "Properties",
        "ini": "INI",
        "vhdl": "VHDL",
        "verilog": "Verilog",
        "pascal": "Pascal",
        "fortran": "Fortran",
        "matlab": "MATLAB",
        "octave": "Octave",
        "batch": "Batch",
        "tcl": "TCL",
        # P2-5: previously-plain-text languages.
        "asm": "MASM",
        "nasm": "NASM",
        "avs": "AVS",
        "cs": "C#",
        "coffeescript": "CoffeeScript",
        "d": "D",
        "fortran77": "Fortran 77",
        "ihex": "Intel Hex",
        "tehex": "TekHex",
        "postscript": "PostScript",
        "srec": "S-Record",
        "spice": "SPICE",
        "idl": "IDL",
        "gettext": "Gettext",
        "pov": "POV-Ray",
        "dockerfile": "Dockerfile",
        "go": "Go",
        "rust": "Rust",
        "actionscript": "ActionScript",
        "asp": "ASP",
        "erlang": "Erlang",
        "json5": "JSON5",
        "jsp": "JSP",
        "lisp": "Lisp",
        "php": "PHP",
        "powershell": "PowerShell",
        "registry": "Registry",
        "scheme": "Scheme",
        "toml": "TOML",
        "vb": "VB",
        "logfile": "Log file",
    }

    #: user-configured extension -> language overrides (no dot, lower).  Kept
    #: in sync with the settings' compatibility list; when non-empty it is
    #: authoritative (user list replaces the built-in extension map).
    _USER_EXTENSIONS: dict[str, str] = {}

    @classmethod
    def set_extension_overrides(cls, mapping: dict[str, str] | None) -> None:
        """Replace the user extension->language overrides (from settings)."""
        cls._USER_EXTENSIONS.clear()
        for ext, lang in (mapping or {}).items():
            if not isinstance(ext, str) or not isinstance(lang, str):
                continue
            clean = ext.strip().lower().lstrip(".").strip(".")
            name = lang.strip().lower()
            if clean and name:
                cls._USER_EXTENSIONS[clean] = name

    @classmethod
    def ids(cls) -> list[str]:
        """All supported language ids (sorted), for menu construction."""
        return sorted(cls._NAME_MAP)

    @classmethod
    def display_name(cls, language_id: str) -> str:
        """Human-readable name for a language id (''/unknown -> 'Normal text')."""
        key = language_id.lower()
        return cls._DISPLAY.get(key, key.title())

    @classmethod
    def lexer_for_path(cls, path: str) -> QsciLexer | None:
        import os

        ext = os.path.splitext(path)[1].lower()
        if cls._USER_EXTENSIONS:
            # The user's compatibility list is authoritative once configured.
            lang = cls._USER_EXTENSIONS.get(ext.lstrip("."))
            if lang:
                factory = cls._NAME_MAP.get(lang)
                return factory() if factory else None
            return None
        factory = cls._EXTENSION_MAP.get(ext)
        return factory() if factory else None

    @classmethod
    def lexer_for_name(cls, name: str) -> QsciLexer | None:
        factory = cls._NAME_MAP.get(name.lower())
        return factory() if factory else None

    @classmethod
    def language_name_for_path(cls, path: str) -> str:
        import os

        ext = os.path.splitext(path)[1].lower()
        if cls._USER_EXTENSIONS:
            lang = cls._USER_EXTENSIONS.get(ext.lstrip("."))
            if lang:
                return cls._DISPLAY.get(lang, lang.title())
            return "Normal text"
        return cls._EXT_TO_NAME.get(ext, "Normal text")
