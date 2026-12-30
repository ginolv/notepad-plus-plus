"""YAML mapping keys are highlighted deep sea blue by default (KB261228).

The bundled QScintilla YAML lexer labels the left-hand side of a ``key: value``
pair as style 2 ("Identifier"); this module asserts that style is painted with
the default deep sea blue (brightened on dark backgrounds) unless the user has
set their own colour via the Style Configurator.
"""
from __future__ import annotations

from PyQt6.Qsci import QsciLexerYAML

from npp.core.style_config import (
    YAML_KEY_COLOR_DARK_BG,
    YAML_KEY_COLOR_LIGHT_BG,
    YAML_KEY_STYLE,
    builtin_language_style_defaults,
    yaml_key_color,
)
from npp.ui.main_window import MainWindow


def test_yaml_key_style_is_identifier() -> None:
    assert YAML_KEY_STYLE == 2
    assert YAML_KEY_COLOR_LIGHT_BG == 0x00567E  # deep sea blue


def test_yaml_key_color_follows_background_luminance() -> None:
    assert yaml_key_color(None) == YAML_KEY_COLOR_LIGHT_BG
    assert yaml_key_color(0xFFFFFF) == YAML_KEY_COLOR_LIGHT_BG
    assert yaml_key_color(0x1E1E1E) == YAML_KEY_COLOR_DARK_BG
    assert yaml_key_color(0x000000) == YAML_KEY_COLOR_DARK_BG


def test_builtin_defaults_only_for_yaml() -> None:
    assert builtin_language_style_defaults("yaml") == {
        "2": {"foreground": YAML_KEY_COLOR_LIGHT_BG}
    }
    assert builtin_language_style_defaults("yaml", 0x1E1E1E) == {
        "2": {"foreground": YAML_KEY_COLOR_DARK_BG}
    }
    assert builtin_language_style_defaults("python") == {}
    assert builtin_language_style_defaults(None) == {}


def test_yaml_lexer_is_used(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "yaml")
    assert isinstance(state.editor.lexer(), QsciLexerYAML)


def test_yaml_keys_are_deep_sea_blue_on_light_theme(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "yaml")
    assert state.editor.lexer().color(YAML_KEY_STYLE).name().lower() == "#00567e"


def test_user_override_wins_over_builtin_default(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    win._settings.style_overrides = {"yaml": {"2": {"foreground": 0x112233}}}
    state = win._current_state()
    win._apply_language(state, "yaml")
    assert state.editor.lexer().color(YAML_KEY_STYLE).name().lower() == "#112233"


def test_python_has_no_builtin_key_default(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "python")
    assert win._style_overrides_for(state) == {}


def test_yaml_lexer_labels_keys_with_style_two(qtbot) -> None:
    """Keys (not values) must carry style 2, which is the deep sea blue slot."""
    win = MainWindow()
    qtbot.addWidget(win)
    state = win._current_state()
    win._apply_language(state, "yaml")
    ed = state.editor
    ed.setText("foo: bar\n  nested: 42\n")
    ed.SendScintilla(ed.SCI_COLOURISE, 0, -1)
    line0 = ed.SendScintilla(ed.SCI_POSITIONFROMLINE, 0)
    # 'foo' -> style 2, the ':' operator -> style 9, the value -> style 0.
    assert ed.SendScintilla(ed.SCI_GETSTYLEAT, line0 + 1) == YAML_KEY_STYLE
    assert ed.SendScintilla(ed.SCI_GETSTYLEAT, line0 + 3) == 9  # ':'
    assert ed.SendScintilla(ed.SCI_GETSTYLEAT, line0 + 6) == 0  # 'b'
