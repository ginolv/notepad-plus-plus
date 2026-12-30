"""Unit tests for the theme model and WCAG readability pass (M3)."""
from __future__ import annotations

from npp.core.theme import (
    Theme,
    builtin_themes,
    contrast_ratio,
    dark_theme,
    ensure_readable,
    ensure_theme_readable,
    is_readable,
    light_theme,
)


def test_contrast_ratio_black_on_white() -> None:
    assert contrast_ratio(0x000000, 0xFFFFFF) > 20.0


def test_contrast_ratio_identical_is_one() -> None:
    assert contrast_ratio(0x808080, 0x808080) == 1.0


def test_is_readable_flags_low_contrast() -> None:
    assert is_readable(0x000000, 0xFFFFFF)
    assert not is_readable(0xFFFFFF, 0xFFFFFF)


def test_ensure_readable_nudges_unreadable_to_extreme() -> None:
    fixed = ensure_readable(0xFFFFFF, 0xFFFFFF)
    assert is_readable(fixed, 0xFFFFFF)
    assert fixed != 0xFFFFFF


def test_ensure_readable_keeps_good_color() -> None:
    assert ensure_readable(0x000000, 0xFFFFFF) == 0x000000


def test_builtin_themes_registered() -> None:
    themes = builtin_themes()
    # 2 native + 11 VSCode skins (M6).
    assert set(themes) >= {"builtin.light", "builtin.dark"}
    assert len(themes) == 13
    assert themes["builtin.light"].background == 0xFFFFFF
    assert themes["builtin.dark"].background == 0x1E1E1E


def test_dark_theme_is_readable() -> None:
    theme = ensure_theme_readable(dark_theme())
    assert is_readable(theme.comment, theme.background)
    assert is_readable(theme.keyword, theme.background)
    assert is_readable(theme.string, theme.background)


def test_light_theme_is_readable() -> None:
    theme = ensure_theme_readable(light_theme())
    assert is_readable(theme.foreground, theme.background)


def test_theme_roundtrip_dict() -> None:
    theme = Theme(id="x.y", keyword=0x123456)
    restored = Theme.from_dict(theme.to_dict())
    assert restored.id == "x.y"
    assert restored.keyword == 0x123456
