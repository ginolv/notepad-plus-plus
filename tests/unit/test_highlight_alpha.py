"""Unit tests for the T7 token-highlight alpha (transparency) model."""
from __future__ import annotations

import random

from npp.core.highlight import (
    ALPHA_MAX,
    ALPHA_MIN,
    DEFAULT_HIGHLIGHT_ALPHA,
    MIN_TOKEN_COLOR_DISTANCE,
    alpha_percent,
    blend_on_background,
    distance,
    is_alpha,
    normalize_alpha,
    random_distant_color,
    random_light_color,
)
from npp.qt import QsciLexerPython
from npp.ui.editor import Editor
from npp.ui.tokenhighlights import TokenHighlightStore, apply_highlights


# ---------------------------------------------------------------------------
# core: alpha normalization
# ---------------------------------------------------------------------------

def test_is_alpha_bounds_and_types() -> None:
    assert is_alpha(0) is True
    assert is_alpha(255) is True
    assert is_alpha(160) is True
    assert is_alpha(-1) is False
    assert is_alpha(256) is False
    assert is_alpha(True) is False   # bool is not an alpha
    assert is_alpha(1.5) is False
    assert is_alpha("10") is False


def test_normalize_alpha_clamps_and_defaults() -> None:
    assert normalize_alpha(999) == ALPHA_MAX
    assert normalize_alpha(-5) == ALPHA_MIN
    assert normalize_alpha("junk") == DEFAULT_HIGHLIGHT_ALPHA
    assert normalize_alpha(None) == DEFAULT_HIGHLIGHT_ALPHA
    assert normalize_alpha(77) == 77
    assert normalize_alpha("junk", 42) == 42  # explicit default honoured
    assert normalize_alpha("junk", "bad") == DEFAULT_HIGHLIGHT_ALPHA  # both bad


def test_alpha_percent_rounds() -> None:
    assert alpha_percent(0) == 0
    assert alpha_percent(255) == 100
    assert alpha_percent(DEFAULT_HIGHLIGHT_ALPHA) == round(DEFAULT_HIGHLIGHT_ALPHA * 100 / 255)
    assert alpha_percent(128) == 50


# ---------------------------------------------------------------------------
# core: alpha compositing
# ---------------------------------------------------------------------------

def test_blend_on_background_endpoints() -> None:
    # alpha 0 -> background unchanged; alpha 255 -> foreground unchanged.
    assert blend_on_background(0xFF0000, 0xFFFFFF, 0) == 0xFFFFFF
    assert blend_on_background(0xFF0000, 0xFFFFFF, 255) == 0xFF0000


def test_blend_on_background_midpoints() -> None:
    # 1/3 red over white -> 0xFFAAAA; 2/3 white over red -> 0xFFAAAA.
    assert blend_on_background(0xFF0000, 0xFFFFFF, 85) == 0xFFAAAA
    assert blend_on_background(0xFFFFFF, 0xFF0000, 170) == 0xFFAAAA
    # 2/3 red over white -> 0xFF5555 (red now dominates).
    assert blend_on_background(0xFF0000, 0xFFFFFF, 170) == 0xFF5555
    # channel-wise: 1/3 of 0x336699 over 0xFFFFFF -> 0xBBCCDD
    assert blend_on_background(0x336699, 0xFFFFFF, 85) == 0xBBCCDD


def test_blend_on_background_invalid_falls_back() -> None:
    # invalid foreground -> preset; invalid background -> white.
    result = blend_on_background("nope", "nope", 255)
    assert 0 <= result <= 0xFFFFFF


# ---------------------------------------------------------------------------
# core: random (distant) colour picking
# ---------------------------------------------------------------------------

def test_random_light_color_deterministic_with_rng() -> None:
    assert random_light_color(random.Random(1)) == random_light_color(random.Random(1))
    assert random_light_color(random.Random(2)) != random_light_color(random.Random(3))
    color = random_light_color(random.Random(9))
    assert 0 <= color <= 0xFFFFFF


def test_random_distant_color_with_empty_used() -> None:
    color = random_distant_color([], rng=random.Random(5))
    assert 0 <= color <= 0xFFFFFF


def test_random_distant_color_keeps_distance_from_used() -> None:
    used = [0x114422, 0x2244AA, 0xAA2244]
    color = random_distant_color(used, rng=random.Random(11))
    for other in used:
        assert distance(color, other) >= MIN_TOKEN_COLOR_DISTANCE


def test_random_distant_color_deterministic() -> None:
    used = [0xFF0000]
    a = random_distant_color(used, rng=random.Random(7))
    b = random_distant_color(used, rng=random.Random(7))
    assert a == b


def test_random_distant_color_survives_many_used() -> None:
    used = [random_light_color(random.Random(i)) for i in range(40)]
    color = random_distant_color(used, rng=random.Random(3))
    assert 0 <= color <= 0xFFFFFF  # never raises, always a valid colour


# ---------------------------------------------------------------------------
# store: alpha + random behaviour
# ---------------------------------------------------------------------------

def test_store_default_alpha_and_random() -> None:
    store = TokenHighlightStore()
    assert store.alpha == DEFAULT_HIGHLIGHT_ALPHA
    assert store.random_colors is True
    assert store.default_color == 0xB4D7FF


def test_store_add_uses_distinct_random_colors() -> None:
    store = TokenHighlightStore()
    for token in ("alpha", "beta", "gamma", "delta"):
        store.add(token)
    colors = {rule.color for rule in store.rules()}
    assert len(colors) == 4  # all distinct
    assert all(0 <= c <= 0xFFFFFF for c in colors)


def test_store_add_honours_explicit_color_and_alpha() -> None:
    store = TokenHighlightStore()
    rule_id = store.add("alpha", 0x00FF00, alpha=200)
    rule = store.find("alpha")
    assert rule.rule_id == rule_id
    assert rule.color == 0x00FF00
    assert rule.alpha == 200


def test_store_update_style_syncs_alpha_and_defaults() -> None:
    store = TokenHighlightStore(alpha=200)
    store.add("alpha", 0xFF0000)
    store.update_style(alpha=90, random_colors=False, default_color=0x123456)
    assert store.alpha == 90
    assert store.random_colors is False
    assert store.default_color == 0x123456
    assert store.find("alpha").alpha == 90  # existing rule re-synced
    # a new token now uses the default colour (not random)
    store.add("beta")
    assert store.find("beta").color == 0x123456


def test_store_set_alpha_propagates_to_all_rules() -> None:
    store = TokenHighlightStore()
    store.add("a", 0xFF0000, alpha=255)
    store.add("b", 0x00FF00, alpha=10)
    store.set_alpha(160)
    assert all(rule.alpha == 160 for rule in store.rules())


def test_store_invalid_alpha_falls_back_to_default() -> None:
    store = TokenHighlightStore(alpha=9999)
    assert store.alpha == ALPHA_MAX
    store = TokenHighlightStore(alpha="junk")
    assert store.alpha == DEFAULT_HIGHLIGHT_ALPHA


# ---------------------------------------------------------------------------
# ui: apply_highlights uses the blended colour
# ---------------------------------------------------------------------------

def _capture_foreground(editor):
    captured: list = []

    def fake(color, slot):
        captured.append((color.rgb() & 0xFFFFFF, slot))

    editor.setIndicatorForegroundColor = fake  # shadow the C++ method
    return captured


def test_apply_highlights_blends_over_plain_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("cat scatter cat")
    store = TokenHighlightStore(alpha=160)
    store.add("cat", 0xFF0000)
    captured = _capture_foreground(editor)
    apply_highlights(editor, store)
    background = editor.paper().rgb() & 0xFFFFFF
    expected = blend_on_background(0xFF0000, background, 160)
    assert captured == [(expected, 1)]


def test_apply_highlights_blends_over_lexer_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    lexer = QsciLexerPython()
    editor.set_lexer(lexer)
    editor.setText("def foo():\n    pass\n")
    store = TokenHighlightStore(alpha=128)
    store.add("def", 0x0044FF)
    captured = _capture_foreground(editor)
    apply_highlights(editor, store)
    background = lexer.defaultPaper(-1).rgb() & 0xFFFFFF
    expected = blend_on_background(0x0044FF, background, 128)
    assert captured == [(expected, 1)]


def test_apply_highlights_alpha_0_is_background(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("cat cat")
    store = TokenHighlightStore(alpha=0)
    store.add("cat", 0xFF0000)
    captured = _capture_foreground(editor)
    apply_highlights(editor, store)
    background = editor.paper().rgb() & 0xFFFFFF
    assert captured[0][0] == background


def test_apply_highlights_alpha_255_is_raw_color(qtbot) -> None:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText("cat cat")
    store = TokenHighlightStore(alpha=255)
    store.add("cat", 0xFF0000)
    captured = _capture_foreground(editor)
    apply_highlights(editor, store)
    assert captured[0][0] == 0xFF0000
