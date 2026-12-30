"""Application settings model (core, platform-agnostic).

M6 home for the user-facing switches that were individual booleans scattered
over the main window in the C++ original (``_editorSettings``).  Everything
here is pure data plus deterministic normalization, so it can be unit-tested
without a display server.

Persistence layout (matches the C++ fork, which stores the skin id in
``editor-settings.json``)::

    ~/.config/notepad-plus-plus/editor-settings.json
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from .fonts import DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE, normalize_font
from .languagedetect import system_extension_map
from .single_instance import OPEN_WITH_SINGLE, normalize_open_with_mode
from .recent import clean_recent
from .style_config import clean_style_overrides
from .udl import clean_udl_defs
from .highlight import (
    DEFAULT_HIGHLIGHT_ALPHA,
    DEFAULT_LINE_LABEL_COLOR,
    DEFAULT_MARKER_PEN_ALPHA,
    DEFAULT_MARKER_PEN_COLOR,
    is_color,
    normalize_alpha,
    normalize_color,
)


# ---------------------------------------------------------------------------
# Split view mode
# ---------------------------------------------------------------------------

#: no split at all -- the editor area is a single QTabWidget
SPLIT_NONE = "none"
#: the current file is shown twice, side by side (two panes, one document)
SPLIT_VERTICAL = "vertical"
#: the current file is shown twice, stacked (two panes, one document)
SPLIT_HORIZONTAL = "horizontal"

_SPLITS = (SPLIT_NONE, SPLIT_VERTICAL, SPLIT_HORIZONTAL)


# ---------------------------------------------------------------------------
# Title bar path mode (T10)
# ---------------------------------------------------------------------------

#: the window title shows only the active tab's file name.
TITLEBAR_NAME = "name"
#: the window title shows the active tab's absolute path.
TITLEBAR_PATH = "path"

_TITLEBAR_MODES = (TITLEBAR_NAME, TITLEBAR_PATH)


# ---------------------------------------------------------------------------
# UI style (classic menu bar <-> ribbon)
# ---------------------------------------------------------------------------

#: the traditional top-level ``QMenuBar`` (File / Edit / Search / ...).
UI_CLASSIC = "classic"
#: the ribbon-style command bar that mirrors the menu bar.
UI_RIBBON = "ribbon"

_UI_MODES = (UI_CLASSIC, UI_RIBBON)


def normalize_ui_mode(value: object) -> str:
    """Clamp any input to a valid UI style (default: classic menu)."""
    if isinstance(value, str):
        low = value.strip().lower()
        return low if low in _UI_MODES else UI_CLASSIC
    return UI_CLASSIC


def ui_mode_label(value: object) -> str:
    """Human-readable label for the UI style (preferences combo box)."""
    return "Ribbon" if normalize_ui_mode(value) == UI_RIBBON else "Classic menu"


# ---------------------------------------------------------------------------
# Tab width (T15)
# ---------------------------------------------------------------------------

#: default tab width in columns, used by the spaces <-> tabs text tools.
DEFAULT_TAB_WIDTH = 4
MIN_TAB_WIDTH = 1
MAX_TAB_WIDTH = 16


def normalize_tab_width(value: object) -> int:
    """Clamp any input to a valid tab width (default :data:`DEFAULT_TAB_WIDTH`)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_TAB_WIDTH
    return min(MAX_TAB_WIDTH, max(MIN_TAB_WIDTH, value))


# ---------------------------------------------------------------------------
# Editor indentation width
# ---------------------------------------------------------------------------

#: default editor indentation step in columns (auto-indent step and tab
#: display width).  YAML and a few other languages override this per-language.
DEFAULT_INDENT_WIDTH = 4
MIN_INDENT_WIDTH = 1
MAX_INDENT_WIDTH = 16

#: per-language indentation defaults.  YAML indents by 2 spaces by convention;
#: Python and everything else fall back to :data:`DEFAULT_INDENT_WIDTH`.
DEFAULT_INDENT_BY_LANG: dict[str, int] = {"yaml": 2}


def normalize_indent_width(value: object) -> int:
    """Clamp any input to a valid indentation width (1..16)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_INDENT_WIDTH
    return min(MAX_INDENT_WIDTH, max(MIN_INDENT_WIDTH, value))


# ---------------------------------------------------------------------------
# Whitespace dot size (T18)
# ---------------------------------------------------------------------------

DEFAULT_WHITESPACE_SIZE = 1
MIN_WHITESPACE_SIZE = 1
MAX_WHITESPACE_SIZE = 3


def normalize_whitespace_size(value: object) -> int:
    """Clamp any input to a valid whitespace dot size (T18)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_WHITESPACE_SIZE
    return min(MAX_WHITESPACE_SIZE, max(MIN_WHITESPACE_SIZE, value))


def normalize_titlebar_mode(value: object) -> str:
    """Clamp any input to a valid title-bar mode (default: name only)."""
    if isinstance(value, str):
        low = value.strip().lower()
        return low if low in _TITLEBAR_MODES else TITLEBAR_NAME
    return TITLEBAR_NAME


def normalize_split_mode(value: object) -> str:
    """Clamp any input to one of the three split modes (default: none)."""
    if isinstance(value, str):
        return value.strip().lower() if value.strip().lower() in _SPLITS else SPLIT_NONE
    return SPLIT_NONE


def split_mode_label(mode: str) -> str:
    return {SPLIT_NONE: "No Split", SPLIT_VERTICAL: "Vertical Split",
            SPLIT_HORIZONTAL: "Horizontal Split"}.get(normalize_split_mode(mode), "No Split")


# ---------------------------------------------------------------------------
# Update channel
# ---------------------------------------------------------------------------

CHANNEL_STABLE = "stable"
CHANNEL_CANDIDATE = "candidate"
_UPDATE_CHANNELS = (CHANNEL_STABLE, CHANNEL_CANDIDATE)


def normalize_update_channel(value: object) -> str:
    """Mirror of the C++ ``NormalizeUpdateChannel``: anything but 'candidate'
    collapses to the stable channel."""
    if isinstance(value, str) and value.strip().lower() in _UPDATE_CHANNELS:
        return value.strip().lower()
    return CHANNEL_STABLE


def update_channel_label(value: object) -> str:
    return "Candidate" if normalize_update_channel(value) == CHANNEL_CANDIDATE else "Stable"


# ---------------------------------------------------------------------------
# Shortcut presets
# ---------------------------------------------------------------------------

SHORTCUT_NOTEPAD = "notepad"
SHORTCUT_VSCODE = "vscode"
_SHORTCUT_PRESETS = (SHORTCUT_NOTEPAD, SHORTCUT_VSCODE)


def normalize_shortcut_preset(value: object) -> str:
    if isinstance(value, str) and value.strip().lower() in _SHORTCUT_PRESETS:
        return value.strip().lower()
    return SHORTCUT_NOTEPAD


def normalize_interval(value: object, minimum: int, maximum: int) -> int:
    """Clamp a timer interval in seconds to ``[minimum, maximum]``.

    Non-integer or out-of-range input falls back to the lower bound, which is
    always a safe, small delay -- mirroring the C++ ``std::clamp`` guards.
    """
    try:
        seconds = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return minimum
    return max(minimum, min(maximum, seconds))


def _clean_level_colors(value: object) -> dict[str, int]:
    """Sanitize a fold-line colour table: {"1": 0xRRGGBB, ...} -> valid dict."""
    result: dict[str, int] = {}
    if not isinstance(value, dict):
        return result
    for key, color in value.items():
        if isinstance(color, int) and not isinstance(color, bool):
            level = str(key).strip()
            if level.isdigit() and 1 <= int(level) <= 8 and is_color(color):
                result[level] = int(color)
    return result


def _clean_snippets(value: object) -> dict[str, list[dict]]:
    """Sanitize the persisted user snippets (T16): language -> list of dicts.

    Every entry is coerced to the ``{"id", "name", "body"}`` shape; unknown
    keys are dropped and empty languages are omitted so the file stays lean.
    """
    result: dict[str, list[dict]] = {}
    if not isinstance(value, dict):
        return result
    for language, entries in value.items():
        if not isinstance(entries, list):
            continue
        cleaned: list[dict] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            cleaned.append(
                {
                    "id": str(entry.get("id") or ""),
                    "name": name,
                    "body": str(entry.get("body") or ""),
                }
            )
        if cleaned:
            result[str(language)] = cleaned
    return result


def _clean_extension_map(value: object) -> dict[str, str]:
    """Sanitize the extension->language compatibility list.

    Keys are stored without a leading dot and lowercased (``"hpp" -> "cpp"``);
    blank entries are dropped.  An empty result falls back to the built-in
    map so a fresh install ships the system pre-fill (``.yaml``/``.yml`` ->
    ``yaml``, ``.log`` -> ``logfile``, ...).
    """
    if not isinstance(value, dict):
        return system_extension_map()
    result: dict[str, str] = {}
    for key, lang in value.items():
        if not isinstance(key, str) or not isinstance(lang, str):
            continue
        ext = key.strip().lower().lstrip(".").strip(".")
        name = lang.strip().lower()
        if ext and name:
            result[ext] = name
    return result or system_extension_map()


# ---------------------------------------------------------------------------
# The settings bag
# ---------------------------------------------------------------------------

@dataclass
class AppSettings:
    """User-facing switches, all of which survive a restart."""

    theme_id: str = "builtin.light"
    always_on_top: bool = False
    split_view_mode: str = SPLIT_NONE
    minimap_enabled: bool = False
    update_channel: str = CHANNEL_STABLE
    onboarding_completed: bool = False
    auto_detect_language: bool = True
    format_on_save: bool = False
    wrap_enabled: bool = False
    show_line_numbers: bool = True
    shortcut_preset: str = SHORTCUT_NOTEPAD
    #: status-bar widget visibility, keyed by widget id
    status_widgets: dict[str, bool] = field(
        default_factory=lambda: {
            "encoding": True,
            "eol": True,
            "language": True,
            "diagnostics": True,
            "formatter": True,
        }
    )
    # -- M7 reliability -----------------------------------------------------
    auto_save_on_focus_lost: bool = False
    auto_save_on_interval: bool = False
    auto_save_before_run: bool = False
    #: auto-save cadence (seconds), clamped to [5, 600] like the C++ fork.
    auto_save_interval_seconds: int = 30
    #: crash-recovery journal cadence (seconds), clamped to a sane minimum.
    crash_recovery_autosave_seconds: int = 15

    # -- optimization (T1/T2/T3/T6) ---------------------------------------
    #: editor font family (defaults to the generic monospace alias).
    font_family: str = DEFAULT_FONT_FAMILY
    #: editor font point size, clamped to [MIN_FONT_SIZE, MAX_FONT_SIZE].
    font_size: int = DEFAULT_FONT_SIZE
    #: width (in columns) of a tab used by the text tools (T15): spaces <-> tab
    #: conversions.  Clamped to [1, 16].
    tab_width: int = DEFAULT_TAB_WIDTH
    #: editor indentation step in columns (auto-indent + tab display width).
    #: Clamped to [1, 16].
    indent_width: int = DEFAULT_INDENT_WIDTH
    #: per-language indentation steps: ``{"yaml": 2, ...}``.  A language not in
    #: this map falls back to :attr:`indent_width`.
    indent_width_by_lang: dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_INDENT_BY_LANG)
    )
    #: default colour (0xRRGGBB) for newly styled token highlights (T2).
    highlight_color: int = 0xB4D7FF
    #: opacity (0..255) applied to token highlights (T7).  The colour is
    #: composited over the editor background at this alpha.
    highlight_alpha: int = DEFAULT_HIGHLIGHT_ALPHA
    #: give each new token a random (non-clashing) highlight colour (T7);
    #: when disabled every token uses :attr:`highlight_color`.
    highlight_random_colors: bool = True
    #: colour (0xRRGGBB) of the marker pen: the wash painted across marked
    #: lines (T8).
    marker_pen_color: int = DEFAULT_MARKER_PEN_COLOR
    #: opacity (0..255) of the marker pen wash (T8); composited over the editor
    #: background because Scintilla markers have no alpha channel.
    marker_pen_alpha: int = DEFAULT_MARKER_PEN_ALPHA
    #: colour (0xRRGGBB) of line labels (T13): the gutter symbol and the
    #: composited row background wash.
    line_label_color: int = DEFAULT_LINE_LABEL_COLOR
    #: whether code folding draws fold lines at every level (T6).
    fold_lines_enabled: bool = True
    #: per-fold-level fold-line colours: {"1": 0xRRGGBB, ...} (T6).  Empty
    #: means "derive from the active theme".
    fold_line_colors: dict[str, int] = field(default_factory=dict)
    #: legacy (T3): double-clicking the empty tab-bar area closed the active
    #: tab.  Deprecated in favour of :attr:`new_tab_on_empty_dblclick`; kept
    #: so old settings files still load (the field is now unused).
    close_tab_on_empty_click: bool = True
    #: double-clicking the empty tab-bar area opens a new tab (Notepad++).
    new_tab_on_empty_dblclick: bool = True
    #: what the window title shows for the active tab (T10): "name" (file name
    #: only) or "path" (absolute path).  Unsaved / temporary tabs always show
    #: just the file name.
    titlebar_path_mode: str = TITLEBAR_NAME
    #: user snippets, keyed by language id (T16): each value is a list of
    #: ``{"id", "name", "body"}`` dicts.  Built-in snippets are read-only and
    #: are *not* stored here.
    user_snippets: dict[str, list[dict]] = field(default_factory=dict)
    #: Vim emulation (T17): when on, the editor intercepts keys in NORMAL /
    #: VISUAL modes and translates them into motions / operators.
    vim_mode_enabled: bool = False
    #: show spaces / tabs as visible glyphs (T18).
    show_whitespace: bool = False
    #: show end-of-line markers (T18).
    show_eol: bool = False
    #: whitespace dot size in pixels (T18), clamped to [1, 3].
    whitespace_size: int = 1
    #: dockable Outline panel visibility (T19).
    outline_visible: bool = False
    #: most-recently-opened files, newest first, de-duplicated (P0-10).
    recent_files: list[str] = field(default_factory=list)
    #: per-language style overrides for Style Configurator (P1-1).
    style_overrides: dict[str, dict[str, dict]] = field(default_factory=dict)
    #: user-defined language definitions (P1-2).
    udls: list[dict] = field(default_factory=list)
    #: extension -> language compatibility list (no dot, lower).  Defaults to
    #: the built-in map; the user may add/remove/override entries.
    extension_language_map: dict[str, str] = field(default_factory=dict)
    #: Open-With behaviour: "single" forwards files to a running
    #: instance; "multi" always starts a fresh, independent instance.
    open_with_mode: str = OPEN_WITH_SINGLE
    #: UI style: "classic" (top-level menu bar) or "ribbon" (command bar).
    ui_mode: str = UI_CLASSIC
    #: Ribbon collapsed to its tab row (click a tab to pop the commands out).
    ribbon_minimized: bool = False
    #: Ribbon command buttons show only their icon (no text label).
    ribbon_icon_only: bool = False

    # -- normalization -----------------------------------------------------
    def normalized(self) -> "AppSettings":
        """Return a copy with every string field clamped to a valid value."""
        font = normalize_font(
            {"family": self.font_family, "size": self.font_size}
        )
        return replace(
            self,
            split_view_mode=normalize_split_mode(self.split_view_mode),
            update_channel=normalize_update_channel(self.update_channel),
            shortcut_preset=normalize_shortcut_preset(self.shortcut_preset),
            auto_save_interval_seconds=normalize_interval(
                self.auto_save_interval_seconds, 5, 600
            ),
            crash_recovery_autosave_seconds=normalize_interval(
                self.crash_recovery_autosave_seconds, 5, 600
            ),
            status_widgets=dict(self.status_widgets),
            font_family=font.family,
            font_size=font.size,
            tab_width=normalize_tab_width(self.tab_width),
            indent_width=normalize_indent_width(self.indent_width),
            indent_width_by_lang={
                str(key): normalize_indent_width(value)
                for key, value in (self.indent_width_by_lang or {}).items()
            },
            highlight_color=normalize_color(self.highlight_color, 0xB4D7FF) or 0xB4D7FF,
            highlight_alpha=normalize_alpha(self.highlight_alpha, DEFAULT_HIGHLIGHT_ALPHA),
            highlight_random_colors=bool(self.highlight_random_colors),
            marker_pen_color=normalize_color(
                self.marker_pen_color, DEFAULT_MARKER_PEN_COLOR
            )
            or DEFAULT_MARKER_PEN_COLOR,
            marker_pen_alpha=normalize_alpha(
                self.marker_pen_alpha, DEFAULT_MARKER_PEN_ALPHA
            ),
            line_label_color=normalize_color(
                self.line_label_color, DEFAULT_LINE_LABEL_COLOR
            )
            or DEFAULT_LINE_LABEL_COLOR,
            titlebar_path_mode=normalize_titlebar_mode(self.titlebar_path_mode),
            fold_line_colors=_clean_level_colors(self.fold_line_colors),
            user_snippets=_clean_snippets(self.user_snippets),
            vim_mode_enabled=bool(self.vim_mode_enabled),
            show_whitespace=bool(self.show_whitespace),
            show_eol=bool(self.show_eol),
            whitespace_size=normalize_whitespace_size(self.whitespace_size),
            outline_visible=bool(self.outline_visible),
            recent_files=clean_recent(self.recent_files),
            style_overrides=clean_style_overrides(self.style_overrides),
            udls=clean_udl_defs(self.udls),
            extension_language_map=_clean_extension_map(self.extension_language_map),
            open_with_mode=normalize_open_with_mode(self.open_with_mode),
            ui_mode=normalize_ui_mode(self.ui_mode),
            ribbon_minimized=bool(self.ribbon_minimized),
            ribbon_icon_only=bool(self.ribbon_icon_only),
        )

    # -- (de)serialization -------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "AppSettings":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in (data or {}).items() if k in known}
        settings = cls(**kwargs)
        if isinstance(kwargs.get("status_widgets"), dict):
            settings.status_widgets = {
                str(k): bool(v) for k, v in kwargs["status_widgets"].items()
            }
        settings.fold_line_colors = _clean_level_colors(kwargs.get("fold_line_colors"))
        settings.user_snippets = _clean_snippets(kwargs.get("user_snippets"))
        settings.recent_files = clean_recent(kwargs.get("recent_files"))
        settings.style_overrides = clean_style_overrides(kwargs.get("style_overrides"))
        settings.udls = clean_udl_defs(kwargs.get("udls"))
        settings.extension_language_map = _clean_extension_map(
            kwargs.get("extension_language_map")
        )
        return settings.normalized()

    # -- file I/O ----------------------------------------------------------
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2))

    @classmethod
    def load(cls, path: Path) -> "AppSettings":
        if not path.exists():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text()))
        except (ValueError, OSError):
            return cls()


# ---------------------------------------------------------------------------
# Workspace presets (layout presets: Coding / Writing / Debugging)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WorkspacePreset:
    """A one-click layout: wrap + line numbers + split + minimap + status."""

    id: str
    name: str
    wrap_enabled: bool
    show_line_numbers: bool
    split_view_mode: str
    minimap_enabled: bool
    status_widgets: dict[str, bool] = field(default_factory=dict)


def _status(*hidden: str) -> dict[str, bool]:
    """All widgets on except the listed ids (mirrors the C++ preset table)."""
    ids = ("encoding", "eol", "language", "diagnostics", "formatter", "match")
    return {key: key not in hidden for key in ids}


WORKSPACE_PRESETS: dict[str, WorkspacePreset] = {
    preset.id: preset
    for preset in (
        WorkspacePreset(
            id="coding", name="Coding", wrap_enabled=False, show_line_numbers=True,
            split_view_mode=SPLIT_VERTICAL, minimap_enabled=True,
            status_widgets=_status(),
        ),
        WorkspacePreset(
            id="writing", name="Writing", wrap_enabled=True, show_line_numbers=False,
            split_view_mode=SPLIT_NONE, minimap_enabled=False,
            status_widgets=_status("encoding", "eol", "diagnostics", "formatter"),
        ),
        WorkspacePreset(
            id="debugging", name="Debugging", wrap_enabled=False, show_line_numbers=True,
            split_view_mode=SPLIT_HORIZONTAL, minimap_enabled=False,
            status_widgets=_status(),
        ),
    )
}


def apply_workspace_preset(settings: AppSettings, preset_id: object) -> AppSettings | None:
    """Apply a workspace preset, or return ``None`` for an unknown id."""
    if not isinstance(preset_id, str):
        return None
    preset = WORKSPACE_PRESETS.get(preset_id.strip().lower())
    if preset is None:
        return None
    widgets = _status() if not preset.status_widgets else dict(preset.status_widgets)
    return AppSettings(
        **{
            **{k: v for k, v in settings.to_dict().items() if k != "status_widgets"},
            "wrap_enabled": preset.wrap_enabled,
            "show_line_numbers": preset.show_line_numbers,
            "split_view_mode": preset.split_view_mode,
            "minimap_enabled": preset.minimap_enabled,
            "status_widgets": widgets,
        }
    )

def effective_indent_width(settings: "AppSettings", language_id: str | None) -> int:
    """Indentation step for ``language_id``.

    A per-language override (``indent_width_by_lang``) wins; otherwise the
    global :attr:`AppSettings.indent_width` applies.  ``DEFAULT_INDENT_BY_LANG``
    seeds the per-language map so YAML defaults to 2 and Python/others to 4.
    """
    indent = getattr(settings, "indent_width", DEFAULT_INDENT_WIDTH)
    by_lang = getattr(settings, "indent_width_by_lang", None) or {}
    if language_id:
        width = by_lang.get(language_id)
        if width is not None:
            return normalize_indent_width(width)
    return normalize_indent_width(indent)
