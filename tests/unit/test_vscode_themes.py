"""Unit tests for the eleven VSCode themes (M6)."""
from __future__ import annotations

from npp.core.theme import builtin_themes, contrast_ratio, is_readable
from npp.core.vscode_themes import (
    VSCODE_THEME_COUNT,
    vscode_theme_names,
    vscode_themes,
)

#: the eleven theme ids promised by the design spec (Stream C / D15).
EXPECTED_IDS = frozenset({
    "vscode.dark+",
    "vscode.light+",
    "vscode.dark",
    "vscode.light",
    "vscode.solarized.dark",
    "vscode.solarized.light",
    "vscode.monokai",
    "vscode.cobalt",
    "vscode.chalk",
    "vscode.quiet-light",
    "vscode.red",
})


def test_eleven_vscode_themes_shipped() -> None:
    assert VSCODE_THEME_COUNT == 11
    assert set(vscode_themes()) == EXPECTED_IDS


def test_display_names_present() -> None:
    names = vscode_theme_names()
    assert set(names) == EXPECTED_IDS
    assert all(name.strip() for name in names.values())
    assert names["vscode.monokai"] == "Monokai"
    assert names["vscode.dark+"] == "Dark Modern"


def test_well_known_backgrounds_survive_the_readability_pass() -> None:
    themes = vscode_themes()
    # backgrounds are never rewritten by ensure_theme_readable
    assert themes["vscode.dark+"].background == 0x1E1E1E
    assert themes["vscode.monokai"].background == 0x272822
    assert themes["vscode.cobalt"].background == 0x002240
    assert themes["vscode.quiet-light"].background == 0xF2F2F2


def test_every_theme_is_wcag_readable() -> None:
    for ident, theme in vscode_themes().items():
        assert is_readable(theme.foreground, theme.background), ident
        assert is_readable(theme.comment, theme.background), ident
        assert is_readable(theme.keyword, theme.background), ident
        assert is_readable(theme.number, theme.background), ident
        assert is_readable(theme.string, theme.background), ident
        assert is_readable(
            theme.lineNumberForeground, theme.lineNumberBackground
        ), ident


def test_every_theme_meets_the_4_5_ratio_numerically() -> None:
    for theme in vscode_themes().values():
        assert contrast_ratio(theme.foreground, theme.background) >= 4.5
        assert contrast_ratio(
            theme.lineNumberForeground, theme.lineNumberBackground
        ) >= 4.5


def test_vscode_themes_are_part_of_the_builtin_registry() -> None:
    themes = builtin_themes()
    assert len(themes) == 13
    assert themes["vscode.monokai"].id == "vscode.monokai"
    assert themes["builtin.light"].id == "builtin.light"


def test_themes_are_rebuilt_fresh_each_call() -> None:
    # ensure_theme_readable mutates, so callers must never share instances.
    first = vscode_themes()
    second = vscode_themes()
    assert first is not second
    assert first["vscode.dark"].keyword == second["vscode.dark"].keyword