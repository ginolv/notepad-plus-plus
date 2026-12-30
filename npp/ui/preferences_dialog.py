"""Preferences dialog (UI layer).

M6 replaces the placeholder ``Preferences...`` message box with a real dialog
that edits every :class:`~npp.core.settings.AppSettings` field.  It also hosts
the M6 **Import Settings** entry point: a skin v1 JSON (``docs/skin-format-v1.md``)
or an ``editor-settings.json`` snapshot is loaded and applied live.

The dialog is intentionally free of file dialogs in its core paths so tests can
drive :meth:`import_skin_from_path` directly.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from npp.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    Qt,
)

from ..core.fonts import DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE, MAX_FONT_SIZE, MIN_FONT_SIZE
from ..core.highlight import (
    ALPHA_MAX,
    ALPHA_MIN,
    DEFAULT_HIGHLIGHT_ALPHA,
    DEFAULT_LINE_LABEL_COLOR,
    DEFAULT_MARKER_PEN_COLOR,
    PRESET_HIGHLIGHT_COLORS,
    alpha_percent,
)
from ..core.settings import (
    CHANNEL_CANDIDATE,
    CHANNEL_STABLE,
    DEFAULT_INDENT_WIDTH,
    MAX_INDENT_WIDTH,
    MIN_INDENT_WIDTH,
    SHORTCUT_NOTEPAD,
    SHORTCUT_VSCODE,
    SPLIT_HORIZONTAL,
    SPLIT_NONE,
    SPLIT_VERTICAL,
    TITLEBAR_NAME,
    TITLEBAR_PATH,
    UI_CLASSIC,
    UI_RIBBON,
    AppSettings,
    ui_mode_label,
    update_channel_label,
)
from ..core.single_instance import OPEN_WITH_MULTI, OPEN_WITH_SINGLE, open_with_mode_label
from ..core.theme import Theme, builtin_themes, light_theme
from .colorbutton import ColorButton


def _theme_name(theme_id: str) -> str:
    native = {"builtin.light": "Light", "builtin.dark": "Dark"}
    if theme_id in native:
        return native[theme_id]
    if theme_id.startswith("vscode."):
        from ..core.vscode_themes import vscode_theme_names

        return vscode_theme_names().get(theme_id, theme_id)
    return theme_id


class PreferencesDialog(QDialog):
    """Edit :class:`AppSettings` and optionally import a skin / settings file."""

    def __init__(
        self,
        parent=None,
        settings: AppSettings | None = None,
        themes: dict[str, Theme] | None = None,
        theme_names: dict[str, str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        # A single tall column used to overflow small screens; the settings
        # are now split into category tabs so the dialog stays compact.
        self.resize(680, 500)
        self.setMinimumHeight(420)

        self._settings = (settings or AppSettings()).normalized()
        self._imported_theme: Theme | None = None

        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("PreferencesTabs")
        root.addWidget(self.tabs)

        def _tab(title: str) -> QVBoxLayout:
            # Each category is a scrollable page.  Without the scroll area a
            # tall page (General holds three group boxes) is compressed down to
            # the QTabWidget viewport, which shrinks QComboBox rows to ~12 px
            # and clips their text.  widgetResizable keeps the natural heights
            # and adds a scrollbar only when the page really is taller.
            scroll = QScrollArea(self.tabs)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            page = QWidget(scroll)
            layout = QVBoxLayout(page)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(8)
            scroll.setWidget(page)
            self.tabs.addTab(scroll, title)
            return layout

        general_layout = _tab("General")
        appearance_layout = _tab("Appearance")
        editor_layout = _tab("Editor")
        highlighting_layout = _tab("Highlighting")
        languages_layout = _tab("Languages")

        # Ribbon-specific view options live on the General page.
        ribbon_group = QGroupBox("Ribbon")
        ribbon_form = QFormLayout(ribbon_group)
        ribbon_form.setVerticalSpacing(8)
        self.ribbon_minimized_check = QCheckBox("Minimize the Ribbon (tabs only)")
        self.ribbon_minimized_check.setChecked(self._settings.ribbon_minimized)
        ribbon_form.addRow("Minimized", self.ribbon_minimized_check)
        self.ribbon_icon_only_check = QCheckBox("Show command icons only (hide labels)")
        self.ribbon_icon_only_check.setChecked(self._settings.ribbon_icon_only)
        ribbon_form.addRow("Command style", self.ribbon_icon_only_check)
        general_layout.addWidget(ribbon_group)

        # Editing behaviour (indentation / formatting / language detection).
        editor_group = QGroupBox("Editing")
        editor_form = QFormLayout(editor_group)
        editor_layout.addWidget(editor_group)

        # -- appearance ----------------------------------------------------
        appearance = QGroupBox("Appearance")
        form = QFormLayout(appearance)
        self.theme_combo = QComboBox()
        self._theme_registry = dict(themes) if themes is not None else builtin_themes()
        names = theme_names or {}
        for theme_id in self._theme_registry:
            self.theme_combo.addItem(names.get(theme_id, _theme_name(theme_id)), theme_id)
        self._select_combo(self.theme_combo, self._settings.theme_id)
        form.addRow("Theme", self.theme_combo)

        # T1: font selection (monospace families, defaults to the generic alias).
        self.font_combo = QComboBox()
        self._font_families = self._monospace_families()
        for family in self._font_families:
            self.font_combo.addItem(family, family)
        self._select_combo(self.font_combo, self._settings.font_family)
        if self.font_combo.currentIndex() < 0:
            self._select_combo(self.font_combo, DEFAULT_FONT_FAMILY)
        form.addRow("Font", self.font_combo)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
        self.font_size_spin.setValue(self._settings.font_size)
        form.addRow("Font size", self.font_size_spin)

        self.minimap_check = QCheckBox("Show minimap")
        self.minimap_check.setChecked(self._settings.minimap_enabled)
        form.addRow("Minimap", self.minimap_check)

        self.wrap_check = QCheckBox("Wrap long lines")
        self.wrap_check.setChecked(self._settings.wrap_enabled)
        form.addRow("Wrap", self.wrap_check)

        self.line_numbers_check = QCheckBox("Show line numbers")
        self.line_numbers_check.setChecked(self._settings.show_line_numbers)
        form.addRow("Line numbers", self.line_numbers_check)
        appearance_layout.addWidget(appearance)

        # -- T2/T6 colour controls ------------------------------------------
        colour_group = QGroupBox("Highlighting & folding")
        colour_form = QFormLayout(colour_group)

        self.highlight_color_button = ColorButton(
            self._settings.highlight_color or PRESET_HIGHLIGHT_COLORS[0]
        )
        colour_form.addRow("Highlight colour", self.highlight_color_button)

        # T7: opacity slider (0..255) + random-colour toggle.
        opacity_row = QHBoxLayout()
        self.highlight_alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self.highlight_alpha_slider.setRange(ALPHA_MIN, ALPHA_MAX)
        self.highlight_alpha_slider.setValue(self._settings.highlight_alpha)
        self.highlight_alpha_slider.setFixedWidth(180)
        self._highlight_alpha_label = QLabel(f"{alpha_percent(self._settings.highlight_alpha)}%")
        self.highlight_alpha_slider.valueChanged.connect(self._on_highlight_alpha_changed)
        opacity_row.addWidget(self.highlight_alpha_slider)
        opacity_row.addWidget(self._highlight_alpha_label)
        opacity_row.addStretch(1)
        colour_form.addRow("Highlight opacity", opacity_row)

        self.highlight_random_check = QCheckBox("Random colour per token")
        self.highlight_random_check.setChecked(self._settings.highlight_random_colors)
        colour_form.addRow("Colour mode", self.highlight_random_check)

        self.fold_lines_check = QCheckBox("Show fold lines")
        self.fold_lines_check.setChecked(self._settings.fold_lines_enabled)
        colour_form.addRow("Fold lines", self.fold_lines_check)

        # per-level fold-line colours (T6): level -> swatch.  Four columns
        # keep the grid inside a compact tab page (eight in one row forced a
        # horizontal scrollbar on the whole page).
        fold_grid = QGridLayout()
        fold_grid.setHorizontalSpacing(8)
        self.fold_color_buttons: dict[int, ColorButton] = {}
        for level in range(1, 9):
            key = str(level)
            colour = self._settings.fold_line_colors.get(key)
            if colour is None:
                colour = self._default_fold_colour(level)
            button = ColorButton(colour)
            self.fold_color_buttons[level] = button
            index = level - 1
            row, col = divmod(index, 4)
            fold_grid.addWidget(QLabel(f"L{level}"), row * 2, col)
            fold_grid.addWidget(button, row * 2 + 1, col)
        colour_form.addRow("Fold level colours", fold_grid)

        # T8: marker pen (full-line background wash) colour + opacity.
        self.marker_pen_color_button = ColorButton(
            self._settings.marker_pen_color or DEFAULT_MARKER_PEN_COLOR
        )
        colour_form.addRow("Marker pen colour", self.marker_pen_color_button)
        pen_opacity_row = QHBoxLayout()
        self.marker_pen_alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self.marker_pen_alpha_slider.setRange(ALPHA_MIN, ALPHA_MAX)
        self.marker_pen_alpha_slider.setValue(self._settings.marker_pen_alpha)
        self.marker_pen_alpha_slider.setFixedWidth(180)
        self._marker_pen_alpha_label = QLabel(
            f"{alpha_percent(self._settings.marker_pen_alpha)}%"
        )
        self.marker_pen_alpha_slider.valueChanged.connect(self._on_marker_pen_alpha_changed)
        pen_opacity_row.addWidget(self.marker_pen_alpha_slider)
        pen_opacity_row.addWidget(self._marker_pen_alpha_label)
        pen_opacity_row.addStretch(1)
        colour_form.addRow("Marker pen opacity", pen_opacity_row)
        highlighting_layout.addWidget(colour_group)

        # T13: line label colour (gutter symbol + row background wash).
        self.line_label_color_button = ColorButton(
            self._settings.line_label_color or DEFAULT_LINE_LABEL_COLOR
        )
        colour_form.addRow("Line label colour", self.line_label_color_button)

        # -- layout --------------------------------------------------------
        layout_group = QGroupBox("Window")
        layout_form = QFormLayout(layout_group)
        layout_form.setVerticalSpacing(8)
        layout_form.setHorizontalSpacing(10)
        self.split_combo = QComboBox()
        self.split_combo.addItem("No Split", SPLIT_NONE)
        self.split_combo.addItem("Vertical Split", SPLIT_VERTICAL)
        self.split_combo.addItem("Horizontal Split", SPLIT_HORIZONTAL)
        self._select_combo(self.split_combo, self._settings.split_view_mode)
        layout_form.addRow("Split editor", self.split_combo)

        # T10: what the window title shows for the active tab.
        self.titlebar_combo = QComboBox()
        self.titlebar_combo.addItem("File name", TITLEBAR_NAME)
        self.titlebar_combo.addItem("Full path", TITLEBAR_PATH)
        self._select_combo(self.titlebar_combo, self._settings.titlebar_path_mode)
        layout_form.addRow("Title bar shows", self.titlebar_combo)

        self.always_on_top_check = QCheckBox("Keep window always on top")
        self.always_on_top_check.setChecked(self._settings.always_on_top)
        layout_form.addRow("Always on top", self.always_on_top_check)

        self.auto_detect_check = QCheckBox("Automatic language detection")
        self.auto_detect_check.setChecked(self._settings.auto_detect_language)
        editor_form.addRow("Language", self.auto_detect_check)

        # Indentation: the global step plus the YAML override (YAML indents by
        # 2 spaces by convention; Python and the other languages use the
        # global value).
        self.indent_width_spin = QSpinBox()
        self.indent_width_spin.setRange(MIN_INDENT_WIDTH, MAX_INDENT_WIDTH)
        self.indent_width_spin.setValue(self._settings.indent_width)
        editor_form.addRow("Indentation", self.indent_width_spin)

        self.indent_yaml_spin = QSpinBox()
        self.indent_yaml_spin.setRange(MIN_INDENT_WIDTH, MAX_INDENT_WIDTH)
        self.indent_yaml_spin.setValue(
            self._settings.indent_width_by_lang.get("yaml", DEFAULT_INDENT_WIDTH)
        )
        editor_form.addRow("Indentation (YAML)", self.indent_yaml_spin)

        self.format_on_save_check = QCheckBox("Format document on save")
        self.format_on_save_check.setChecked(self._settings.format_on_save)
        editor_form.addRow("Format on save", self.format_on_save_check)

        self.channel_combo = QComboBox()
        self.channel_combo.addItem(update_channel_label(CHANNEL_STABLE), CHANNEL_STABLE)
        self.channel_combo.addItem(update_channel_label(CHANNEL_CANDIDATE), CHANNEL_CANDIDATE)
        self._select_combo(self.channel_combo, self._settings.update_channel)
        layout_form.addRow("Update channel", self.channel_combo)

        self.shortcut_combo = QComboBox()
        self.shortcut_combo.addItem("Notepad++", SHORTCUT_NOTEPAD)
        self.shortcut_combo.addItem("VSCode", SHORTCUT_VSCODE)
        self._select_combo(self.shortcut_combo, self._settings.shortcut_preset)
        layout_form.addRow("Shortcuts", self.shortcut_combo)

        # UI style: classic top-level menu bar <-> ribbon command bar.
        self.uistyle_combo = QComboBox()
        self.uistyle_combo.addItem(ui_mode_label(UI_CLASSIC), UI_CLASSIC)
        self.uistyle_combo.addItem(ui_mode_label(UI_RIBBON), UI_RIBBON)
        self._select_combo(self.uistyle_combo, self._settings.ui_mode)
        layout_form.addRow("UI style", self.uistyle_combo)

        # Open-With -- forward files to a running instance or start a
        # fresh one every time.
        self.openwith_combo = QComboBox()
        self.openwith_combo.addItem(open_with_mode_label(OPEN_WITH_SINGLE), OPEN_WITH_SINGLE)
        self.openwith_combo.addItem(open_with_mode_label(OPEN_WITH_MULTI), OPEN_WITH_MULTI)
        self._select_combo(self.openwith_combo, self._settings.open_with_mode)
        layout_form.addRow("Open With", self.openwith_combo)
        general_layout.addWidget(layout_group)

        # -- status bar widgets --------------------------------------------
        status_group = QGroupBox("Status bar")
        status_form = QFormLayout(status_group)
        self.status_checks: dict[str, QCheckBox] = {}
        widget_rows = QHBoxLayout()
        for key, label in (
            ("encoding", "Encoding"),
            ("eol", "EOL"),
            ("language", "Language"),
            ("diagnostics", "Diagnostics"),
            ("formatter", "Formatter"),
        ):
            check = QCheckBox(label)
            check.setChecked(self._settings.status_widgets.get(key, True))
            self.status_checks[key] = check
            widget_rows.addWidget(check)
        status_form.addRow("Widgets", widget_rows)
        general_layout.addWidget(status_group)
        general_layout.addStretch(1)
        appearance_layout.addStretch(1)
        editor_layout.addStretch(1)
        highlighting_layout.addStretch(1)

        # -- syntax extension compatibility list ----------------------------
        ext_group = QGroupBox("Syntax extensions")
        ext_layout = QVBoxLayout(ext_group)
        self.extension_table = QTableWidget(0, 2)
        self.extension_table.setHorizontalHeaderLabels(["Extension", "Language"])
        self.extension_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.extension_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.extension_table.verticalHeader().setVisible(False)
        ext_layout.addWidget(self.extension_table)
        ext_buttons = QHBoxLayout()
        self.add_ext_button = QPushButton("Add")
        self.add_ext_button.clicked.connect(self._add_extension_row)
        self.remove_ext_button = QPushButton("Remove")
        self.remove_ext_button.clicked.connect(self._remove_extension_row)
        ext_buttons.addWidget(self.add_ext_button)
        ext_buttons.addWidget(self.remove_ext_button)
        ext_buttons.addStretch(1)
        ext_layout.addLayout(ext_buttons)
        languages_layout.addWidget(ext_group)
        # Pre-fill with the persisted list (defaults to the built-in map).
        for ext, lang in sorted(self._settings.extension_language_map.items()):
            self._add_extension_row(ext, lang)

        # -- import --------------------------------------------------------
        import_row = QHBoxLayout()
        self.import_button = QPushButton("Import Settings...")
        self.import_button.clicked.connect(self._on_import)
        import_row.addWidget(self.import_button)
        import_row.addWidget(QLabel("Load a skin v1 JSON or editor-settings.json"))
        import_row.addStretch(1)
        root.addLayout(import_row)

        self._import_status = QLabel("")
        self._import_status.setWordWrap(True)
        root.addWidget(self._import_status)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        # A QComboBox' minimum size hint is tiny; give every one enough room
        # to render its text so no row can ever clip vertically again.
        for combo in self.findChildren(QComboBox):
            combo.setMinimumHeight(max(combo.minimumHeight(), 24))

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def _monospace_families() -> list[str]:
        from .fonts import monospace_families

        return monospace_families() or [DEFAULT_FONT_FAMILY]

    def _add_extension_row(self, ext: str = "", lang: str = "") -> None:
        """Append a row: an extension edit + a language combo (built-in list)."""
        from .editor import LexerRegistry

        row = self.extension_table.rowCount()
        self.extension_table.insertRow(row)
        ext_edit = QLineEdit(str(ext).strip().lstrip(".").lower())
        ext_edit.setPlaceholderText(".ext")
        self.extension_table.setCellWidget(row, 0, ext_edit)
        combo = QComboBox()
        combo.addItem("Normal text", "plain text")
        for lang_id in LexerRegistry.ids():
            combo.addItem(LexerRegistry.display_name(lang_id), lang_id)
        if lang:
            index = combo.findData(str(lang))
            if index >= 0:
                combo.setCurrentIndex(index)
        self.extension_table.setCellWidget(row, 1, combo)

    def _remove_extension_row(self) -> None:
        row = self.extension_table.currentRow()
        if row >= 0:
            self.extension_table.removeRow(row)

    def _extension_map(self) -> dict[str, str]:
        """The extension -> language mapping implied by the table rows."""
        result: dict[str, str] = {}
        for row in range(self.extension_table.rowCount()):
            ext_widget = self.extension_table.cellWidget(row, 0)
            combo = self.extension_table.cellWidget(row, 1)
            if not isinstance(ext_widget, QLineEdit) or not isinstance(combo, QComboBox):
                continue
            ext = ext_widget.text().strip().lstrip(".").lower()
            lang = combo.currentData() or ""
            if ext and lang:
                result[ext] = str(lang)
        return result

    def _default_fold_colour(self, level: int) -> int:
        """Default fold-line colour for a level: the active theme's ``foldLine``.

        The previous hard-coded blue gradient ignored the active skin, so the
        fold gutter never followed the theme.  Every level now defaults to the
        theme's fold line; per-level colours saved in ``fold_line_colors``
        still take precedence.
        """
        theme = self._theme_registry.get(self._settings.theme_id)
        if theme is None:
            theme = light_theme()
        return theme.foldLine

    @staticmethod
    def _select_combo(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index < 0:
            index = 0
        combo.setCurrentIndex(index)

    def _combo_value(self, combo: QComboBox) -> str:
        data = combo.currentData()
        return str(data) if data is not None else ""

    def _on_highlight_alpha_changed(self, value: int) -> None:
        """Keep the opacity percentage label in step with the slider."""
        self._highlight_alpha_label.setText(f"{alpha_percent(value)}%")

    def _on_marker_pen_alpha_changed(self, value: int) -> None:
        """Keep the marker pen opacity percentage label in step with the slider."""
        self._marker_pen_alpha_label.setText(f"{alpha_percent(value)}%")

    # -- public results ----------------------------------------------------
    def result_settings(self) -> AppSettings:
        """The settings implied by the widgets (normalized).

        Fields without a widget (:attr:`AppSettings.tab_width`, UDLs, recent
        files, ...) are carried over from ``self._settings`` -- building a
        fresh ``AppSettings`` here would silently reset them.
        """
        s = self._settings
        return replace(
            s,
            theme_id=self._combo_value(self.theme_combo),
            always_on_top=self.always_on_top_check.isChecked(),
            split_view_mode=self._combo_value(self.split_combo),
            titlebar_path_mode=self._combo_value(self.titlebar_combo) or TITLEBAR_NAME,
            minimap_enabled=self.minimap_check.isChecked(),
            update_channel=self._combo_value(self.channel_combo),
            onboarding_completed=s.onboarding_completed,
            auto_detect_language=self.auto_detect_check.isChecked(),
            format_on_save=self.format_on_save_check.isChecked(),
            wrap_enabled=self.wrap_check.isChecked(),
            show_line_numbers=self.line_numbers_check.isChecked(),
            shortcut_preset=self._combo_value(self.shortcut_combo),
            status_widgets={
                key: check.isChecked() for key, check in self.status_checks.items()
            },
            # T1/T2/T6/T7 additions.
            font_family=self._combo_value(self.font_combo),
            font_size=self.font_size_spin.value(),
            highlight_color=self.highlight_color_button.color(),
            highlight_alpha=self.highlight_alpha_slider.value(),
            highlight_random_colors=self.highlight_random_check.isChecked(),
            marker_pen_color=self.marker_pen_color_button.color(),
            marker_pen_alpha=self.marker_pen_alpha_slider.value(),
            line_label_color=self.line_label_color_button.color(),
            fold_lines_enabled=self.fold_lines_check.isChecked(),
            fold_line_colors={
                str(level): button.color()
                for level, button in self.fold_color_buttons.items()
            },
            # indentation: the global step + the YAML override.
            indent_width=self.indent_width_spin.value(),
            indent_width_by_lang={
                **s.indent_width_by_lang,
                "yaml": self.indent_yaml_spin.value(),
            },
            # syntax extension compatibility list (no dot, lower).
            extension_language_map=self._extension_map(),
            # Open-With: single-instance forwarding or a fresh instance.
            open_with_mode=self._combo_value(self.openwith_combo),
            # UI style: classic menu bar or ribbon command bar.
            ui_mode=self._combo_value(self.uistyle_combo),
            # Ribbon view options: collapsed tab row / icon-only commands.
            ribbon_minimized=self.ribbon_minimized_check.isChecked(),
            ribbon_icon_only=self.ribbon_icon_only_check.isChecked(),
        ).normalized()

    def imported_theme(self) -> Theme | None:
        """A skin loaded via :meth:`import_skin_from_path`, if any."""
        return self._imported_theme

    # -- import ------------------------------------------------------------
    def import_skin_from_path(self, path: Path | str) -> Theme | None:
        """Load a skin v1 / legacy JSON and stage it as the active theme.

        Returns the theme, or ``None`` (and reports the error in the status
        label) when the file cannot be parsed.
        """
        from ..core.skin_import import load_skin

        try:
            theme = load_skin(path)
        except (ValueError, OSError) as exc:
            self._import_status.setText(f"Import failed: {exc}")
            return None
        self._imported_theme = theme
        self._add_theme_if_missing(theme)
        index = self.theme_combo.findData(theme.id)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        self._import_status.setText(f"Imported skin '{theme.id}' ({Path(str(path)).name}).")
        return theme

    def _add_theme_if_missing(self, theme: Theme) -> None:
        if self.theme_combo.findData(theme.id) < 0:
            self.theme_combo.addItem(_theme_name(theme.id), theme.id)
            self._theme_registry[theme.id] = theme

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Settings",
            "",
            "Settings files (*.json);;All files (*)",
        )
        if path:
            self.import_skin_from_path(path)
            if self._imported_theme is None:
                QMessageBox.warning(
                    self, "Import Settings", "The selected file could not be parsed."
                )