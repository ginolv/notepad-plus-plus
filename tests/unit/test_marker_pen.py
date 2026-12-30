"""Unit tests for the T8 marker pen (full-line background wash)."""
from __future__ import annotations

from npp.core.highlight import (
    DEFAULT_MARKER_PEN_ALPHA,
    DEFAULT_MARKER_PEN_COLOR,
    blend_on_background,
    is_color,
)
from npp.core.settings import AppSettings
from npp.qt import QsciLexerPython
from npp.ui.editor import Editor


# ---------------------------------------------------------------------------
# core: defaults
# ---------------------------------------------------------------------------

def test_marker_pen_defaults_are_valid() -> None:
    assert is_color(DEFAULT_MARKER_PEN_COLOR)
    assert 0 <= DEFAULT_MARKER_PEN_ALPHA <= 255


# ---------------------------------------------------------------------------
# editor: marker presence / toggling
# ---------------------------------------------------------------------------

def _make_editor(qtbot, text: str = "a\nb\nc\nd\n") -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText(text)
    editor.setup_breakpoints()
    editor.setup_marker_pen(DEFAULT_MARKER_PEN_COLOR, DEFAULT_MARKER_PEN_ALPHA)
    return editor


def test_setup_enables_pen_bit_in_margin_mask(qtbot) -> None:
    editor = _make_editor(qtbot)
    mask = editor.marginMarkerMask(0)
    assert mask & (1 << Editor._MARKER_PEN_MARKER)  # bit 3 set


def test_setup_breakpoints_and_pen_are_mask_compatible(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("a\nb\n")
    # order independence: breakpoints first, then pen (and vice-versa).
    editor.setup_breakpoints()
    editor.setup_marker_pen(DEFAULT_MARKER_PEN_COLOR, DEFAULT_MARKER_PEN_ALPHA)
    mask = editor.marginMarkerMask(0)
    assert mask & (1 << Editor._BREAKPOINT_MARKER)
    assert mask & (1 << Editor._EXEC_MARKER)
    assert mask & (1 << Editor._MARKER_PEN_MARKER)
    editor.setup_marker_pen(0xFF0000, 200)  # re-apply must not clear the bits
    mask2 = editor.marginMarkerMask(0)
    assert mask2 & (1 << Editor._BREAKPOINT_MARKER)
    assert mask2 & (1 << Editor._MARKER_PEN_MARKER)


def test_toggle_and_query_lines(qtbot) -> None:
    editor = _make_editor(qtbot)
    assert editor.toggle_marker_pen(0) is True
    assert editor.toggle_marker_pen(2) is True
    assert editor.has_marker_pen(0) is True
    assert editor.has_marker_pen(1) is False
    assert editor.has_marker_pen(2) is True
    assert editor.marked_lines() == [0, 2]
    # toggling an already-marked line erases it.
    assert editor.toggle_marker_pen(0) is False
    assert editor.marked_lines() == [2]


def test_set_marker_pen_explicit(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.set_marker_pen(1, True)
    assert editor.has_marker_pen(1) is True
    editor.set_marker_pen(1, False)
    assert editor.has_marker_pen(1) is False


def test_marker_pen_out_of_range_line_ignored(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.set_marker_pen(-1, True)
    editor.set_marker_pen(999, True)
    assert editor.has_marker_pen(-1) is False
    assert editor.has_marker_pen(999) is False
    assert editor.marked_lines() == []


def test_clear_marker_pens_removes_all(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor.set_marker_pen(0, True)
    editor.set_marker_pen(1, True)
    editor.set_marker_pen(3, True)
    assert editor.clear_marker_pens() == 3
    assert editor.marked_lines() == []


def test_margin_click_only_flips_margin_zero(qtbot) -> None:
    editor = _make_editor(qtbot)
    editor._on_margin_clicked(0, 1, 0)      # line-number margin
    assert editor.has_marker_pen(1) is True
    editor._on_margin_clicked(1, 1, 0)      # fold margin -> ignored
    assert editor.has_marker_pen(1) is True  # unchanged
    editor._on_margin_clicked(0, 1, 0)      # click again -> off
    assert editor.has_marker_pen(1) is False


# ---------------------------------------------------------------------------
# editor: pen colour compositing (write-side interception, no readback path)
# ---------------------------------------------------------------------------

def _capture_pen_color(editor):
    captured: list = []

    def fake(color, slot):
        captured.append((color.rgb() & 0xFFFFFF, slot))

    editor.setMarkerBackgroundColor = fake  # shadow the C++ method
    return captured


def test_setup_pen_blends_over_plain_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("a\nb\n")
    editor.setup_breakpoints()
    captured = _capture_pen_color(editor)
    editor.setup_marker_pen(0xFF0000, 128)
    background = editor.paper().rgb() & 0xFFFFFF
    expected = blend_on_background(0xFF0000, background, 128)
    assert captured == [(expected, Editor._MARKER_PEN_MARKER)]


def test_setup_pen_blends_over_lexer_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = QsciLexerPython()
    editor.set_lexer(lexer)
    editor.setText("def f():\n    pass\n")
    editor.setup_breakpoints()
    captured = _capture_pen_color(editor)
    editor.setup_marker_pen(0x0044FF, 96)
    background = lexer.defaultPaper(-1).rgb() & 0xFFFFFF
    expected = blend_on_background(0x0044FF, background, 96)
    assert captured == [(expected, Editor._MARKER_PEN_MARKER)]


def test_setup_pen_alpha_0_is_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("a\nb\n")
    editor.setup_breakpoints()
    captured = _capture_pen_color(editor)
    editor.setup_marker_pen(0xFFFF00, 0)
    background = editor.paper().rgb() & 0xFFFFFF
    assert captured[0][0] == background


def test_setup_pen_alpha_255_is_raw_color(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("a\nb\n")
    editor.setup_breakpoints()
    captured = _capture_pen_color(editor)
    editor.setup_marker_pen(0x00AA55, 255)
    assert captured[0][0] == 0x00AA55


def test_setup_pen_defaults_when_color_missing(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("a\nb\n")
    editor.setup_breakpoints()
    captured = _capture_pen_color(editor)
    editor.setup_marker_pen(None, None)
    background = editor.paper().rgb() & 0xFFFFFF
    expected = blend_on_background(
        DEFAULT_MARKER_PEN_COLOR, background, DEFAULT_MARKER_PEN_ALPHA
    )
    assert captured == [(expected, Editor._MARKER_PEN_MARKER)]


# ---------------------------------------------------------------------------
# settings: persistence
# ---------------------------------------------------------------------------

def test_settings_marker_pen_defaults() -> None:
    s = AppSettings()
    assert s.marker_pen_color == DEFAULT_MARKER_PEN_COLOR
    assert s.marker_pen_alpha == DEFAULT_MARKER_PEN_ALPHA


def test_settings_normalized_clamps_marker_pen() -> None:
    s = AppSettings(marker_pen_color=999999999, marker_pen_alpha=999)
    n = s.normalized()
    assert n.marker_pen_color == DEFAULT_MARKER_PEN_COLOR  # invalid -> default
    assert n.marker_pen_alpha == 255  # clamped
    s2 = AppSettings(marker_pen_alpha=-4)
    assert s2.normalized().marker_pen_alpha == 0


def test_settings_marker_pen_roundtrip() -> None:
    s = AppSettings(marker_pen_color=0xABCDEF, marker_pen_alpha=77)
    back = AppSettings.from_dict(s.to_dict())
    assert back.marker_pen_color == 0xABCDEF
    assert back.marker_pen_alpha == 77


# ---------------------------------------------------------------------------
# preferences dialog: colour button + opacity slider
# ---------------------------------------------------------------------------

def test_preferences_marker_pen_controls(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings(marker_pen_color=0x123456, marker_pen_alpha=200))
    qtbot.addWidget(dlg)
    assert dlg.marker_pen_color_button.color() == 0x123456
    assert dlg.marker_pen_alpha_slider.value() == 200
    assert dlg._marker_pen_alpha_label.text() == "78%"  # round(200*100/255)


def test_preferences_marker_pen_slider_updates_label(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.marker_pen_alpha_slider.setValue(128)
    assert dlg._marker_pen_alpha_label.text() == "50%"
    dlg.marker_pen_alpha_slider.setValue(0)
    assert dlg._marker_pen_alpha_label.text() == "0%"


def test_preferences_marker_pen_result_settings(qtbot) -> None:
    from npp.ui.preferences_dialog import PreferencesDialog

    dlg = PreferencesDialog(settings=AppSettings())
    qtbot.addWidget(dlg)
    dlg.marker_pen_color_button.apply_color(0x00AA55)
    dlg.marker_pen_alpha_slider.setValue(64)
    r = dlg.result_settings()
    assert r.marker_pen_color == 0x00AA55
    assert r.marker_pen_alpha == 64


# ---------------------------------------------------------------------------
# main window: wiring + menu actions
# ---------------------------------------------------------------------------

def test_main_window_applies_marker_pen_style(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._new_tab()
    win._new_tab()
    for s in win._states:
        assert s.editor.marginMarkerMask(0) & (1 << Editor._MARKER_PEN_MARKER)
    # change the pen colour / alpha and re-apply.
    win._settings.marker_pen_color = 0x00AA55
    win._settings.marker_pen_alpha = 200
    win._apply_marker_pen_style()
    # the editor background is the denominator; just assert no exception and
    # that the bit stays set.
    for s in win._states:
        assert s.editor.marginMarkerMask(0) & (1 << Editor._MARKER_PEN_MARKER)


def test_main_window_marker_pen_menu_actions(qtbot) -> None:
    from npp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    state = win._new_tab()
    state.editor.setText("a\nb\nc\n")
    state.editor.setCursorPosition(1, 0)  # caret on line 1 (0-based)
    win._on_marker_pen_toggle_current()
    assert state.editor.has_marker_pen(1) is True
    win._on_marker_pen_toggle_current()
    assert state.editor.has_marker_pen(1) is False
    # mark two lines then clear all.
    state.editor.set_marker_pen(0, True)
    state.editor.set_marker_pen(2, True)
    win._on_marker_pen_clear_all()
    assert state.editor.marked_lines() == []
