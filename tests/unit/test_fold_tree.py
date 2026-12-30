"""Fold-tree fold lines and theme-aware fold gutter (regression).

Problem 1: the folding margin used ``BoxedFoldStyle``, which draws the
expand/collapse boxes but **none** of the connecting fold lines, so the extent
of a fold was invisible.  The fix uses ``BoxedTreeFoldStyle`` (boxes + vertical
spine + horizontal connectors), applied both in ``folding.enable_folding`` and
in ``Editor._setup`` (the new-tab path).

Problem 2: the fold gutter did not follow the active theme.
  * The VSCode themes never set ``foldMargin`` / ``foldMarginHighlight`` /
    ``foldLine``, so they fell back to the light defaults even on dark skins
    (a grey gutter next to a themed line-number margin).
  * ``MainWindow._on_set_theme`` never re-applied the fold style, so switching
    skins left the fold gutter in the previous theme's colours.
  * The default fold-line colour was a hard-coded blue gradient rather than the
    theme's ``foldLine``.
"""
from __future__ import annotations

import pytest

from npp.core.settings import AppSettings
from npp.core.theme import builtin_themes, dark_theme, light_theme
from npp.core.vscode_themes import (
    _darken,
    _fold_colours,
    _is_dark,
    _lighten,
    vscode_themes,
)
from npp.qt import QsciScintilla
from npp.ui.editor import Editor
from npp.ui.folding import enable_folding
from npp.ui.main_window import MainWindow
from npp.ui.preferences_dialog import PreferencesDialog


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Keep every MainWindow's state out of the real home directory."""
    monkeypatch.setenv("NPP_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path


class _RecordingEditor(Editor):
    """Editor that records every ``setFolding`` call (write-side spy)."""

    def __init__(self, *args, **kwargs):
        self._fold_style_calls: list[tuple] = []
        super().__init__(*args, **kwargs)

    def setFolding(self, style, margin):
        self._fold_style_calls.append((style, margin))
        return super().setFolding(style, margin)


# ---------------------------------------------------------------------
# Problem 1 -- tree fold lines (BoxedTreeFoldStyle)
# ---------------------------------------------------------------------

def test_enable_folding_uses_boxed_tree_style(qtbot) -> None:
    editor = _RecordingEditor()
    qtbot.addWidget(editor)
    before = len(editor._fold_style_calls)
    enable_folding(editor)
    new_calls = editor._fold_style_calls[before:]
    assert new_calls, "enable_folding must call setFolding"
    styles = [style for style, _ in new_calls]
    assert QsciScintilla.FoldStyle.BoxedTreeFoldStyle in styles
    # the plain boxed style (no fold lines) must not be used
    assert QsciScintilla.FoldStyle.BoxedFoldStyle not in styles


def test_editor_setup_uses_boxed_tree_style(qtbot) -> None:
    editor = _RecordingEditor()
    qtbot.addWidget(editor)
    assert editor._fold_style_calls, "_setup must call setFolding"
    styles = [style for style, _ in editor._fold_style_calls]
    assert QsciScintilla.FoldStyle.BoxedTreeFoldStyle in styles
    assert QsciScintilla.FoldStyle.BoxedFoldStyle not in styles


# ---------------------------------------------------------------------
# Problem 2 -- theme-aware fold gutter
# ---------------------------------------------------------------------

def test_fold_colour_helpers() -> None:
    assert _lighten(0x000000) == 0x202020
    assert _lighten(0xFF0000, 0x10) == 0xFF1010
    assert _darken(0xFFFFFF, 0x30) == 0xCFCFCF
    assert _is_dark(0x000000) is True
    assert _is_dark(0xFFFFFF) is False
    assert _is_dark(0x808080) is False  # relative luminance ~0.50


def test_fold_colours_light_margin() -> None:
    highlight, line = _fold_colours(0xF3F3F3)
    assert highlight == 0xF3F3F3  # fold box blends into the light gutter
    assert line < 0xF3F3F3  # fold line darker on a light theme


def test_fold_colours_dark_margin() -> None:
    highlight, line = _fold_colours(0x1E1E1E)
    assert highlight > 0x1E1E1E  # highlight lighter than the margin
    assert line > 0x1E1E1E  # fold line lighter on a dark theme
    assert line > highlight  # ...and even lighter than the highlight


def test_vscode_fold_margin_matches_line_number_background() -> None:
    for theme in vscode_themes().values():
        assert theme.foldMargin == theme.lineNumberBackground


def test_vscode_fold_colours_derived_from_margin() -> None:
    for theme in vscode_themes().values():
        highlight, line = _fold_colours(theme.lineNumberBackground)
        assert theme.foldMarginHighlight == highlight
        assert theme.foldLine == line
        # the gutter colours must not collapse onto the margin itself
        if _is_dark(theme.foldMargin):
            # dark: the fold box must be clearly visible (bright)
            assert theme.foldMarginHighlight != theme.foldMargin
        else:
            # light: the fold box blends into the gutter (same colour), by
            # request -- only the fold tree lines stay distinct.
            assert theme.foldMarginHighlight == theme.foldMargin
        assert theme.foldLine != theme.foldMargin


def test_dark_fold_indicator_is_bright() -> None:
    """Regression: on a dark gutter the fold box/glyph and the fold tree
    lines must be bright, otherwise the fold indicator is invisible."""
    for theme in vscode_themes().values():
        if theme.foldMargin < 0x808080:  # dark gutter
            assert theme.foldMarginHighlight >= 0x707070, theme.id
            assert theme.foldLine >= 0x707070, theme.id
    dark = dark_theme()
    assert dark.foldMarginHighlight >= 0x707070
    assert dark.foldLine >= 0x707070
    assert dark.foldMarginHighlight > dark.foldMargin
    assert dark.foldLine > dark.foldMargin


def test_on_set_theme_applies_fold_style(qtbot, monkeypatch) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    editor = win._current_state().editor
    recorded: list[tuple] = []
    monkeypatch.setattr(
        editor,
        "set_fold_margin_colors",
        lambda colour, highlight: recorded.append(("margin", colour, highlight)),
    )
    monkeypatch.setattr(
        editor, "set_fold_line_colors", lambda table: recorded.append(("lines", table, None))
    )
    win._on_set_theme(dark_theme())
    theme = dark_theme()
    assert any(
        kind == "margin"
        and colour == theme.foldMargin
        and highlight == theme.foldMarginHighlight
        for kind, colour, highlight in recorded
    )
    assert any(kind == "lines" for kind, *_ in recorded)


def test_fold_line_colour_table_defaults_to_theme(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._on_set_theme(dark_theme())
    table = win._fold_line_colour_table()
    assert set(table) == set(range(1, 9))
    assert all(colour == dark_theme().foldLine for colour in table.values())


def test_fold_line_colour_table_respects_custom_levels(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.fold_line_colors["3"] = 0x123456
    table = win._fold_line_colour_table()
    assert table[3] == 0x123456
    # un-customised levels still follow the theme
    assert table[1] == win._theme.foldLine
    assert table[8] == win._theme.foldLine


def test_preferences_default_fold_colour_follows_light_theme(qtbot) -> None:
    themes = builtin_themes()
    dlg = PreferencesDialog(settings=AppSettings(), themes=themes)
    qtbot.addWidget(dlg)
    expected = themes["builtin.light"].foldLine
    assert dlg._default_fold_colour(1) == expected
    assert dlg._default_fold_colour(8) == expected


def test_preferences_default_fold_colour_uses_theme_setting(qtbot) -> None:
    themes = builtin_themes()
    dlg = PreferencesDialog(settings=AppSettings(theme_id="builtin.dark"), themes=themes)
    qtbot.addWidget(dlg)
    expected = themes["builtin.dark"].foldLine
    assert dlg._default_fold_colour(1) == expected
    assert dlg._default_fold_colour(5) == expected
