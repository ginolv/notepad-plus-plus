"""Regression tests: per-token indicator slots + editor context menu.

Bug 1a: highlighting a new token (or recolouring one) used to repaint every
previously highlighted token with the newest colour because all rules shared
one Scintilla indicator slot.  Each rule now owns its own indicator slot.
Bug 1b: token-highlight actions must be present in the editor right-click menu.
"""
from __future__ import annotations

from npp.core.highlight import blend_on_background
from npp.qt import Qt
from npp.ui.editor import Editor
from npp.ui.main_window import MainWindow
from npp.ui.tokenhighlights import (
    _INDICATOR_POOL,
    TokenHighlightStore,
    apply_highlights,
    editor_background_color,
)


def _editor(qtbot, text: str) -> Editor:
    editor = Editor()
    qtbot.addWidget(editor)
    editor.setText(text)
    return editor


def _record_indicators(editor: Editor):
    """Shadow the indicator write APIs (indicator colours cannot be read back)."""
    colors: dict[int, int] = {}
    fills: list[int] = []
    clears: list[int] = []
    defines: list[int] = []
    editor.setIndicatorForegroundColor = (
        lambda color, ind: colors.__setitem__(ind, color.rgb() & 0xFFFFFF)
    )
    editor.fillIndicatorRange = (
        lambda l1, c1, l2, c2, ind: fills.append(ind)
    )
    editor.clearIndicatorRange = (
        lambda l1, c1, l2, c2, ind: clears.append(ind)
    )
    editor.indicatorDefine = lambda style, ind: defines.append(ind)
    return colors, fills, clears, defines


# ---------------------------------------------------------------- slot allocation
def test_store_allocates_distinct_indicator_slots() -> None:
    store = TokenHighlightStore()
    store.add("alpha")
    store.add("beta")
    store.add("gamma")
    slots = [rule.indicator for rule in store.rules()]
    assert len(set(slots)) == 3
    assert all(slot in _INDICATOR_POOL for slot in slots)
    # slots 2 (diagnostics), 3 (references), 4 (minimap) and 5..11 (marker
    # text highlights) are reserved and must never be handed out.
    assert not ({2, 3, 4, 5, 6, 7, 8, 9, 10, 11} & set(slots))
    assert store.indicators() == sorted(slots)


def test_random_colors_differ_per_token_and_are_stable() -> None:
    store = TokenHighlightStore()  # random_colors=True by default
    store.add("a")
    store.add("b")
    store.add("c")
    colours = [rule.color for rule in store.rules()]
    assert len(set(colours)) == 3
    first = store.find("a").color
    store.add("d")
    assert store.find("a").color == first  # existing rule untouched


def test_highlighting_new_token_keeps_existing_colors(qtbot) -> None:
    editor = _editor(qtbot, "alpha beta alpha beta")
    store = TokenHighlightStore()
    store.add("alpha", 0xFF0000)
    apply_highlights(editor, store)          # alpha highlighted first
    store.add("beta", 0x00FF00)              # highlight a second token

    colors, fills, _clears, _defines = _record_indicators(editor)
    apply_highlights(editor, store)

    alpha = store.find("alpha")
    beta = store.find("beta")
    background = editor_background_color(editor)
    assert alpha.indicator != beta.indicator
    # each slot carries its own token's blended colour
    assert colors[alpha.indicator] == blend_on_background(0xFF0000, background, alpha.alpha)
    assert colors[beta.indicator] == blend_on_background(0x00FF00, background, beta.alpha)
    # the new token does not repaint into the existing token's slot
    assert fills.count(alpha.indicator) == 2
    assert fills.count(beta.indicator) == 2
    assert editor.indicatorDrawUnder(alpha.indicator) is True
    assert editor.indicatorDrawUnder(beta.indicator) is True


def test_recolor_only_changes_target_token(qtbot) -> None:
    editor = _editor(qtbot, "alpha beta alpha beta")
    store = TokenHighlightStore()
    store.add("alpha", 0xFF0000)
    store.add("beta", 0x00FF00)
    colors, _fills, _clears, _defines = _record_indicators(editor)
    apply_highlights(editor, store)
    alpha = store.find("alpha")
    beta = store.find("beta")
    before = dict(colors)

    store.recolor("alpha", 0x0000FF)
    colors.clear()
    apply_highlights(editor, store)
    background = editor_background_color(editor)
    assert colors[alpha.indicator] == blend_on_background(0x0000FF, background, alpha.alpha)
    assert colors[alpha.indicator] != before[alpha.indicator]
    # beta's slot keeps the exact same colour as before the recolor
    assert colors[beta.indicator] == before[beta.indicator]
    assert colors[beta.indicator] == blend_on_background(0x00FF00, background, beta.alpha)


def test_remove_releases_slot_and_reuses_it(qtbot) -> None:
    editor = _editor(qtbot, "alpha beta")
    store = TokenHighlightStore()
    store.add("alpha")
    store.add("beta")
    alpha_slot = store.find("alpha").indicator
    assert store.remove_token("alpha") is True
    assert alpha_slot in store.indicators()  # pending clear

    colors, fills, clears, _defines = _record_indicators(editor)
    apply_highlights(editor, store)
    assert alpha_slot in clears
    assert fills == [store.find("beta").indicator]
    assert alpha_slot not in store.indicators()  # dirty cleared

    store.add("gamma")
    assert store.find("gamma").indicator == alpha_slot  # freed slot reused


def test_remove_rule_by_id_and_clear_release_slots(qtbot) -> None:
    store = TokenHighlightStore()
    first = store.add("alpha")
    second = store.add("beta")
    alpha_slot = store.rules()[0].indicator
    beta_slot = store.rules()[1].indicator
    store.remove(first)
    assert [r.rule_id for r in store.rules()] == [second]
    assert alpha_slot in store.indicators()
    store.clear()
    assert store.rules() == []
    assert {alpha_slot, beta_slot} <= set(store.indicators())


# ---------------------------------------------------------------- context menu
def _win(qtbot) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)
    return win


def _labels(menu) -> list[str]:
    return [act.text().replace("&", "") for act in menu.actions()]


def test_editor_uses_custom_context_menu_policy(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    assert state.editor.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu


def test_editor_context_menu_has_token_highlight_actions(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    menu = win._editor_context_menu(state.editor)
    labels = _labels(menu)
    # standard QScintilla edit actions kept
    assert "Undo" in labels and "Copy" in labels and "Select All" in labels
    for label in (
        "Style All Occurrences of Token",
        "Style All Occurrences with Colour...",
        "Recolor Current Token Highlight...",
        "Highlight Current Word Under Cursor",
        "Clear Current Token Highlight",
        "Clear Token Highlights",
    ):
        assert label in labels, label
    assert "Marker Pen" in labels


def test_editor_context_menu_action_styles_token(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    state.editor.setText("foo bar foo")
    state.editor.setCursorPosition(0, 1)
    menu = win._editor_context_menu(state.editor)
    action = next(a for a in menu.actions() if a.text() == "Style All Occurrences of Token")
    action.trigger()
    assert state.highlight_store.has("foo")


def test_editor_context_menu_handler_headless_is_safe(qtbot) -> None:
    win = _win(qtbot)
    state = win._current_state()
    # offscreen => _headless() True: returns before menu.exec(), must not block.
    win._on_editor_context_menu(state.editor, None)
