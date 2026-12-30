"""Unit tests for T13: line labels (gutter symbol + row background highlight)."""
from __future__ import annotations

from npp.core.highlight import (
    DEFAULT_LINE_LABEL_COLOR,
    LINE_LABEL_FILL_ALPHA,
    blend_on_background,
)
from npp.core.settings import AppSettings
from npp.qt import QsciScintilla
from npp.ui.editor import Editor


def _make_editor(qtbot, text: str = "a\nb\nc\nd\n") -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText(text)
    editor.setup_breakpoints()
    return editor


# ------------------------------------------------------------------ Editor API
def test_setup_line_labels_enables_both_bits_in_the_margin_mask(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    mask = editor.marginMarkerMask(0)
    assert mask & (1 << Editor._LINE_LABEL_MARKER)
    assert mask & (1 << Editor._LINE_LABEL_GUTTER_MARKER)


def test_line_label_is_mask_compatible_with_breakpoints_and_pen(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_marker_pen()
    editor.setup_line_labels()
    mask = editor.marginMarkerMask(0)
    for bit in (
        Editor._BREAKPOINT_MARKER,
        Editor._EXEC_MARKER,
        Editor._MARKER_PEN_MARKER,
        Editor._LINE_LABEL_MARKER,
        Editor._LINE_LABEL_GUTTER_MARKER,
    ):
        assert mask & (1 << bit), f"bit {bit} lost"


def test_set_line_label_marks_and_queries_the_line(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    assert not editor.line_label(1)
    editor.set_line_label(1)
    assert editor.line_label(1) is True
    assert editor.labeled_lines() == [1]
    editor.set_line_label(0)
    assert editor.labeled_lines() == [0, 1]  # ascending


def test_line_label_adds_both_markers(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    editor.set_line_label(2)
    for slot in (
        Editor._LINE_LABEL_MARKER,
        Editor._LINE_LABEL_GUTTER_MARKER,
    ):
        assert (
            editor.SendScintilla(QsciScintilla.SCI_MARKERGET, 2, slot) & (1 << slot)
        )


def test_set_line_label_out_of_range_is_a_noop(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    editor.set_line_label(-1)
    editor.set_line_label(editor.lines())
    assert editor.labeled_lines() == []
    assert not editor.line_label(-1)
    assert not editor.line_label(editor.lines())


def test_set_line_label_is_idempotent_and_clearable(qtbot) -> None:
    """Stacked markers (repeated adds) must clear with a single clear call."""
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    editor.set_line_label(1)
    editor.set_line_label(1)
    editor.set_line_label(1)
    assert editor.labeled_lines() == [1]  # still one logical label
    assert editor.clear_line_label(1) is True
    assert editor.labeled_lines() == []


def test_clear_line_label_reports_whether_one_was_present(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    editor.set_line_label(1)
    assert editor.clear_line_label(1) is True
    assert not editor.line_label(1)
    assert editor.clear_line_label(1) is False


def test_clear_all_line_labels_counts_the_removed_ones(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels()
    editor.set_line_label(0)
    editor.set_line_label(2)
    assert editor.clear_all_line_labels() == 2
    assert editor.labeled_lines() == []
    assert editor.clear_all_line_labels() == 0


# --------------------------------------------------------- colour compositing
def _capture_label_colors(editor):
    captured: list = []

    def fake(color, slot):
        captured.append((color.rgb() & 0xFFFFFF, slot))

    editor.setMarkerBackgroundColor = fake  # shadow the C++ method
    return captured


def test_setup_line_labels_paints_the_raw_symbol_and_a_composited_fill(qtbot) -> None:
    editor = _make_editor(qtbot)
    captured = _capture_label_colors(editor)
    editor.setup_line_labels(0x00AA55)
    background = editor.paper().rgb() & 0xFFFFFF
    expected_fill = blend_on_background(0x00AA55, background, LINE_LABEL_FILL_ALPHA)
    assert captured[0] == (0x00AA55, Editor._LINE_LABEL_GUTTER_MARKER)
    assert captured[1] == (expected_fill, Editor._LINE_LABEL_MARKER)


def test_setup_line_labels_uses_the_lexer_background_when_attached(qtbot) -> None:
    from npp.qt import QsciLexerPython

    editor = _make_editor(qtbot, "def f():\n    pass\n")
    lexer = QsciLexerPython()
    editor.set_lexer(lexer)
    captured = _capture_label_colors(editor)
    editor.setup_line_labels(0xFF0000)
    background = lexer.defaultPaper(-1).rgb() & 0xFFFFFF
    assert captured[1][0] == blend_on_background(
        0xFF0000, background, LINE_LABEL_FILL_ALPHA
    )


def test_set_line_label_redefines_when_the_colour_changes(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels(0xFF0000)
    captured = _capture_label_colors(editor)
    editor.set_line_label(0, 0x0000FF)
    assert editor._line_label_color == 0x0000FF
    assert any(slot == Editor._LINE_LABEL_GUTTER_MARKER for _, slot in captured)
    assert captured[0][0] == 0x0000FF


def test_set_line_label_uses_the_stored_colour(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.setup_line_labels(0x123456)
    captured = _capture_label_colors(editor)
    editor.set_line_label(0)  # no colour argument -> keeps the stored one
    assert not captured


# --------------------------------------------------------------------- settings
def test_settings_line_label_defaults() -> None:
    assert AppSettings().line_label_color == DEFAULT_LINE_LABEL_COLOR


def test_settings_normalized_clamps_an_invalid_line_label_color() -> None:
    assert (
        AppSettings(line_label_color=999999999).normalized().line_label_color
        == DEFAULT_LINE_LABEL_COLOR
    )
    assert (
        AppSettings(line_label_color="nope").normalized().line_label_color
        == DEFAULT_LINE_LABEL_COLOR
    )


def test_settings_line_label_roundtrip() -> None:
    s = AppSettings(line_label_color=0xABCDEF)
    assert AppSettings.from_dict(s.to_dict()).line_label_color == 0xABCDEF


# ------------------------------------------------------------------- preferences
def test_preferences_line_label_control(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings(line_label_color=0x123456))
    qtbot.addWidget(dlg)
    assert dlg.line_label_color_button.color() == 0x123456


def test_preferences_line_label_result_settings(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.line_label_color_button.apply_color(0x00AA55)
    assert dlg.result_settings().line_label_color == 0x00AA55


# ---------------------------------------------------------------- main window
def test_main_window_new_tabs_carry_the_line_label_style(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()
    win._new_tab()
    for state in win._states:
        editor = state.editor
        assert editor.marginMarkerMask(0) & (1 << Editor._LINE_LABEL_MARKER)
        assert editor._line_label_color == win._settings.line_label_color


def test_main_window_apply_line_label_style_reaches_every_editor(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()
    win._new_tab()
    win._settings.line_label_color = 0x00AA55
    win._apply_line_label_style()
    for state in win._states:
        assert state.editor._line_label_color == 0x00AA55


def test_main_window_line_label_handlers(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText("a\nb\nc\n")
    state.editor.setCursorPosition(1, 0)  # caret on line 1 (0-based)
    win._on_line_label_add()
    assert state.editor.line_label(1) is True
    assert state.editor.labeled_lines() == [1]
    win._on_line_label_add()  # idempotent while the caret stays put
    assert state.editor.labeled_lines() == [1]
    win._on_line_label_clear()
    assert state.editor.labeled_lines() == []
    # clear-all leaves nothing to remove and reports zero.
    state.editor.set_line_label(0)
    state.editor.set_line_label(2)
    win._on_line_label_clear_all()
    assert state.editor.labeled_lines() == []


def test_main_window_line_label_menu_actions_have_icons(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    found: dict[str, object] = {}

    def walk(menu) -> None:
        for action in menu.actions():
            if action.menu() is not None:
                walk(action.menu())
            else:
                found[action.text().replace("&", "")] = action

    walk(win.menuBar())
    for text in ("Add Line Label", "Clear Line Label", "Clear All Line Labels"):
        assert text in found
        assert not found[text].icon().isNull()  # type: ignore[union-attr]