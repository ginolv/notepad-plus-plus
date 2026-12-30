"""Token highlight rules (Style All Occurrences of Token).

Uses Scintilla indicators to paint every whole-word occurrence of a token with a
background color. Colors default to random values in a readable lightness band.

T2 adds explicit per-token colour management: a token can be given a specific
colour (create or update), re-coloured, or have its highlight removed.

T7 adds the transparency model: the highlight colour is composited over the
editor background at a configurable alpha, and each new token gets a random
colour kept distant from the colours already in use (so tokens stay separable).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from npp.qt import QColor, QsciScintilla

from ..core.highlight import (
    DEFAULT_HIGHLIGHT_ALPHA,
    normalize_alpha,
    normalize_color,
    random_distant_color,
    random_light_color,
    blend_on_background,
)
from ..core.search import SearchOptions, find_all

#: First indicator slot (kept for backwards compatibility with T2/T7 tests).
_INDICATOR = 1

#: Indicator slots available to token-highlight rules.  Reserved slots:
#: 2 = diagnostics (``Editor._DIAG_INDICATOR``), 3 = references
#: (``Editor._REF_INDICATOR``), 4 = minimap viewport, 5..11 = marker-pen text
#: highlights (``npp/ui/markerhighlights.py``).  Scintilla indicator colours are
#: addressed per slot, so every token rule needs its own slot: sharing one slot
#: (the old T2/T7 behaviour) meant highlighting a new token -- or recolouring an
#: existing one -- overwrote the colour of every previously highlighted token.
_INDICATOR_POOL: tuple[int, ...] = (1,) + tuple(range(12, 32))


@dataclass
class TokenHighlightRule:
    rule_id: int
    token: str
    color: int  # 0xRRGGBB
    alpha: int = DEFAULT_HIGHLIGHT_ALPHA  # 0..255 opacity
    indicator: int = 0  # dedicated Scintilla indicator slot for this rule


def random_highlight_color() -> int:
    """A random color with controlled lightness so text stays readable."""
    return random_light_color()


class TokenHighlightStore:
    """Holds the highlight rules for one editor."""

    def __init__(
        self,
        alpha: int = DEFAULT_HIGHLIGHT_ALPHA,
        random_colors: bool = True,
        default_color: int = 0xB4D7FF,
    ) -> None:
        self._rules: list[TokenHighlightRule] = []
        self._next_id = 1
        self._free_indicators: list[int] = list(_INDICATOR_POOL)
        self._dirty_indicators: set[int] = set()
        self.alpha = normalize_alpha(alpha)
        self.random_colors = bool(random_colors)
        self.default_color = normalize_color(default_color, 0xB4D7FF) or 0xB4D7FF

    def add(self, token: str, color: int | None = None, alpha: int | None = None) -> int:
        rule_id = self._next_id
        self._next_id += 1
        colour = normalize_color(color, self._next_color())
        colour = colour if colour is not None else self._next_color()
        alpha_value = normalize_alpha(alpha) if alpha is not None else self.alpha
        indicator = self._allocate_indicator()
        self._rules.append(
            TokenHighlightRule(rule_id, token, colour, alpha_value, indicator)
        )
        return rule_id

    def _allocate_indicator(self) -> int:
        """Give a new rule its own indicator slot (colour-safe per token)."""
        if self._free_indicators:
            return self._free_indicators.pop(0)
        # Pool exhausted (more simultaneous tokens than slots): wrap around.
        # Realistic sessions use far fewer distinct tokens; this is a last
        # resort so ``add`` never fails.
        return _INDICATOR_POOL[(self._next_id - 1) % len(_INDICATOR_POOL)]

    def _release_indicator(self, slot: int) -> None:
        """Mark an indicator slot as needing a clear and return it to the pool."""
        if slot <= 0:
            return
        self._dirty_indicators.add(slot)
        if slot in _INDICATOR_POOL and slot not in self._free_indicators:
            self._free_indicators.insert(0, slot)

    def indicators(self) -> list[int]:
        """Indicator slots in use (active rules + slots pending a clear)."""
        return sorted(
            {r.indicator for r in self._rules if r.indicator > 0}
            | self._dirty_indicators
        )

    def take_dirty(self) -> set[int]:
        """Slots released since the last paint (they must be cleared)."""
        dirty = set(self._dirty_indicators)
        self._dirty_indicators.clear()
        return dirty

    def _next_color(self) -> int:
        """The colour for a brand-new token (random & distant, or the default)."""
        if self.random_colors:
            return random_distant_color([rule.color for rule in self._rules])
        return self.default_color

    def update_style(
        self,
        *,
        alpha: int | None = None,
        random_colors: bool | None = None,
        default_color: int | None = None,
    ) -> None:
        """Adopt a new global highlight style (T7).

        Existing rules keep their colour, and their opacity is re-synced to the
        new ``alpha`` -- the alpha is a global rendering property, not a
        per-token one.  Future tokens pick up ``random_colors`` and
        ``default_color``.
        """
        if random_colors is not None:
            self.random_colors = bool(random_colors)
        if default_color is not None:
            colour = normalize_color(default_color)
            if colour is not None:
                self.default_color = colour
        if alpha is not None:
            self.set_alpha(alpha)

    def set_alpha(self, alpha: int) -> None:
        """Apply a new opacity to every existing rule (and the default)."""
        self.alpha = normalize_alpha(alpha)
        for rule in self._rules:
            rule.alpha = self.alpha

    def remove(self, rule_id: int) -> None:
        removed = [r for r in self._rules if r.rule_id == rule_id]
        self._rules = [r for r in self._rules if r.rule_id != rule_id]
        for rule in removed:
            self._release_indicator(rule.indicator)

    def set_color(self, rule_id: int, color: int) -> None:
        for rule in self._rules:
            if rule.rule_id == rule_id:
                colour = normalize_color(color)
                if colour is not None:
                    rule.color = colour

    def clear(self) -> None:
        for rule in self._rules:
            if rule.indicator > 0:
                self._dirty_indicators.add(rule.indicator)
        self._rules = []
        self._free_indicators = list(_INDICATOR_POOL)

    def rules(self) -> list[TokenHighlightRule]:
        return list(self._rules)

    # -- T2 per-token colour management -----------------------------------
    def find(self, token: str) -> TokenHighlightRule | None:
        """The rule for ``token`` (case-sensitive), or ``None``."""
        for rule in self._rules:
            if rule.token == token:
                return rule
        return None

    def has(self, token: str) -> bool:
        return self.find(token) is not None

    def tokens(self) -> list[str]:
        """Every highlighted token, in insertion order."""
        return [rule.token for rule in self._rules]

    def set_or_update(self, token: str, color: int) -> tuple[int, bool]:
        """Create or re-colour a rule. Returns ``(rule_id, created)``."""
        colour = normalize_color(color)
        if colour is None:
            return (0, False)
        existing = self.find(token)
        if existing is not None:
            existing.color = colour
            return (existing.rule_id, False)
        return (self.add(token, colour), True)

    def recolor(self, token: str, color: int) -> bool:
        """Change the colour of an existing rule. False when token absent."""
        colour = normalize_color(color)
        if colour is None:
            return False
        rule = self.find(token)
        if rule is None:
            return False
        rule.color = colour
        return True

    def remove_token(self, token: str) -> bool:
        """Drop the rule for ``token``. False when no such rule."""
        removed = [r for r in self._rules if r.token == token]
        if not removed:
            return False
        self._rules = [r for r in self._rules if r.token != token]
        for rule in removed:
            self._release_indicator(rule.indicator)
        return True


def _offset_to_line_col(text: str, offset: int) -> tuple[int, int]:
    before = text[:offset]
    return before.count("\n"), offset - (before.rfind("\n") + 1)


def editor_background_color(editor: QsciScintilla) -> int:
    """The actual background colour of ``editor`` (0xRRGGBB).

    With a lexer attached ``editor.paper()`` is not the rendered colour (see
    the port pitfalls), so prefer the lexer's default paper.  Shared by the
    token highlights (T2/T7) and the marker pen (T8) since both composite a
    colour over the true background.
    """
    lexer = editor.lexer()
    if lexer is not None:
        try:
            paper = lexer.defaultPaper(-1)
            if paper is not None and paper.isValid():
                return paper.rgb() & 0xFFFFFF
        except Exception:  # pragma: no cover - defensive
            pass
    return editor.paper().rgb() & 0xFFFFFF


# Backwards-compatible alias (T7 called this ``_editor_background``).
_editor_background = editor_background_color


def apply_highlights(editor: QsciScintilla, store: TokenHighlightStore) -> int:
    """Repaint all token highlights for ``editor`` from ``store``.  Returns the
    number of highlighted ranges painted.

    Every rule paints into its own indicator slot, so adding a new token or
    recolouring an existing one only changes that token's slot -- already
    highlighted tokens keep their own colours untouched.
    """
    last_line = max(0, editor.lines() - 1)
    last_col = editor.lineLength(last_line) + 1
    dirty = store.take_dirty()
    rules = store.rules()
    slots = sorted(
        {rule.indicator for rule in rules if rule.indicator > 0} | dirty
    )
    for slot in slots:
        editor.clearIndicatorRange(0, 0, last_line, last_col, slot)
        editor.indicatorDefine(QsciScintilla.IndicatorStyle.StraightBoxIndicator, slot)
        editor.setIndicatorDrawUnder(True, slot)

    background = editor_background_color(editor)
    text = editor.text()
    painted = 0
    for rule in rules:
        # T7: Scintilla indicators have no alpha, so transparency is achieved
        # by compositing the colour over the editor background first.
        visible = blend_on_background(rule.color, background, rule.alpha)
        editor.setIndicatorForegroundColor(QColor(visible), rule.indicator)
        for match in find_all(text, rule.token, SearchOptions(whole_word=True)):
            line, col = _offset_to_line_col(text, match.start)
            end_line, end_col = _offset_to_line_col(text, match.end)
            editor.fillIndicatorRange(line, col, end_line, end_col, rule.indicator)
            painted += 1
    return painted


def token_at_cursor(editor: QsciScintilla) -> str:
    """Return the whole word under the caret, or the selected text if any."""
    if editor.hasSelectedText():
        sel = editor.selectedText()
        return sel.strip()
    line, col = editor.getCursorPosition()
    text = editor.text(line)
    if col >= len(text):
        return ""
    start = col
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    end = col
    while end < len(text) and (text[end].isalnum() or text[end] == "_"):
        end += 1
    return text[start:end]
