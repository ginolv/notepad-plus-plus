"""Unit tests for T19: dockable outline (markdown headings / source defs).

The tree-building is pure and tested in isolation; the panel and the main
window wiring are exercised with the offscreen Qt fixture.
"""
from __future__ import annotations

from npp.core.outline import build_outline
from npp.core.settings import AppSettings
from npp.ui.main_window import MainWindow
from npp.ui.panels.outline_panel import OutlinePanel


# ---------------------------------------------------------------- markdown
def test_markdown_flat_heads() -> None:
    nodes = build_outline("# One\n# Two\n# Three\n", "markdown")
    assert [n.name for n in nodes] == ["One", "Two", "Three"]
    assert all(n.kind == "heading" and n.level == 1 for n in nodes)
    assert [n.line for n in nodes] == [0, 1, 2]


def test_markdown_nested_levels() -> None:
    nodes = build_outline("# T\n## A\n### A1\n## B\n", "markdown")
    assert [n.name for n in nodes] == ["T"]
    (title,) = nodes
    assert title.level == 1
    assert [c.name for c in title.children] == ["A", "B"]
    (sub,) = title.children[:1]
    assert [c.name for c in sub.children] == ["A1"]


def test_markdown_skips_levels() -> None:
    # a jump from level 1 straight to level 3 nests the deep heading under it.
    nodes = build_outline("# T\n### Deep\n", "markdown")
    (title,) = nodes
    assert [c.name for c in title.children] == ["Deep"]


def test_markdown_strips_closing_hashes() -> None:
    nodes = build_outline("# Title #####\n", "markdown")
    assert nodes[0].name == "Title"


def test_markdown_ignores_plain_lines() -> None:
    nodes = build_outline("hello\nworld\n", "markdown")
    assert nodes == []


def test_markdown_ignores_htag_in_text() -> None:
    # "a # b" is not an ATX heading (no leading #).
    nodes = build_outline("a # b\n", "markdown")
    assert nodes == []


def test_markdown_heading_with_inline() -> None:
    nodes = build_outline("## `code` and *em*\n", "markdown")
    assert nodes[0].name == "`code` and *em*"
    assert nodes[0].level == 2


# ------------------------------------------------------------------ source
def test_python_class_nests_methods() -> None:
    src = "class Foo:\n    def bar(self):\n        pass\n    def baz(self):\n        pass\ndef top():\n    pass\n"
    nodes = build_outline(src, "python")
    assert [n.name for n in nodes] == ["Foo", "top"]
    (foo,) = nodes[:1]
    assert [c.name for c in foo.children] == ["bar", "baz"]
    assert [c.kind for c in foo.children] == ["function", "function"]
    # the second method is at a deeper level than the class.
    assert foo.children[0].level > foo.level


def test_python_variables_excluded() -> None:
    src = "x = 5\ndef f():\n    pass\n"
    nodes = build_outline(src, "python")
    assert [n.name for n in nodes] == ["f"]


def test_python_top_level_functions_are_siblings() -> None:
    src = "def a():\n    pass\ndef b():\n    pass\n"
    nodes = build_outline(src, "python")
    assert [n.name for n in nodes] == ["a", "b"]
    assert all(not n.children for n in nodes)


def test_brace_language_nests_by_braces() -> None:
    src = "function a() {\n  function b() {}\n}\nfunction c() {}\n"
    nodes = build_outline(src, "javascript")
    assert [n.name for n in nodes] == ["a", "c"]
    (a,) = nodes[:1]
    assert [c.name for c in a.children] == ["b"]


def test_brace_language_top_level_siblings() -> None:
    src = "void a() {}\nvoid b() {}\n"
    nodes = build_outline(src, "cpp")
    assert [n.name for n in nodes] == ["a", "b"]


def test_indent_language_nests() -> None:
    src = "class Foo\n  def bar\n  end\nend\ndef top\nend\n"
    nodes = build_outline(src, "ruby")
    assert [n.name for n in nodes] == ["Foo", "top"]
    assert [c.name for c in nodes[0].children] == ["bar"]


def test_plain_text_returns_empty() -> None:
    assert build_outline("just some text\n", "plain text") == []
    assert build_outline("", "python") == []


def test_unknown_language_falls_back_generic() -> None:
    # "zig" is not in the symbol index -> generic function/class regex.
    nodes = build_outline("def main():\n    pass\n", "zig")
    assert [n.name for n in nodes] == ["main"]


# ------------------------------------------------------------------- panel
def test_panel_refresh_builds_tree(qtbot) -> None:
    panel = OutlinePanel()
    qtbot.addWidget(panel)
    panel.refresh("# One\n## Two\n", "markdown")
    assert panel.tree.topLevelItemCount() == 1
    root = panel.tree.topLevelItem(0)
    assert root.text(0) == "One"
    assert root.childCount() == 1
    assert root.child(0).text(0) == "Two"


def test_panel_selected_line(qtbot) -> None:
    panel = OutlinePanel()
    qtbot.addWidget(panel)
    panel.refresh("a\nb\n# H\n", "markdown")
    root = panel.tree.topLevelItem(0)
    panel.tree.setCurrentItem(root)
    assert panel.selected_line() == 2


def test_panel_empty_message(qtbot) -> None:
    panel = OutlinePanel()
    qtbot.addWidget(panel)
    panel.refresh("no headings\n", "markdown")
    assert panel.tree.topLevelItemCount() == 1
    assert panel.tree.topLevelItem(0).text(0) == "No symbols."


def test_panel_click_emits_navigate(qtbot) -> None:
    panel = OutlinePanel()
    qtbot.addWidget(panel)
    panel.refresh("# A\n## B\n", "markdown")
    seen: list[int] = []
    panel.navigate.connect(seen.append)
    panel._on_clicked(panel.tree.topLevelItem(0))
    assert seen == [0]
    panel._on_clicked(panel.tree.topLevelItem(0).child(0))
    assert seen == [0, 1]


# -------------------------------------------------------------- main window
def test_outline_setting_default_off() -> None:
    assert AppSettings().outline_visible is False


def test_outline_setting_round_trip() -> None:
    s = AppSettings.from_dict({"outline_visible": True})
    assert s.outline_visible is True


def test_toggle_outline_persists(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    assert w._settings.outline_visible is False
    w._toggle_outline(True)
    assert w._settings.outline_visible is True
    assert w._outline_panel is not None
    assert w._outline_action.isChecked() is True
    w._toggle_outline(False)
    assert w._settings.outline_visible is False
    assert w._outline_action.isChecked() is False


def test_outline_refresh_fills_current_tab(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_outline(True)
    state = w._current_state()
    state.language_id = "markdown"
    state.editor.setText("# Title\n## Sub\n")
    w._refresh_outline()
    panel = w._outline_panel
    assert panel is not None
    assert panel.tree.topLevelItemCount() == 1
    assert panel.tree.topLevelItem(0).text(0) == "Title"
    assert panel.tree.topLevelItem(0).child(0).text(0) == "Sub"


def test_outline_navigate_moves_cursor(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_outline(True)
    state = w._current_state()
    state.language_id = "markdown"
    state.editor.setText("# A\n## B\n# C\n")
    w._refresh_outline()
    panel = w._outline_panel
    assert panel is not None
    # click the "C" entry -> should jump to line 2.
    panel._on_clicked(panel.tree.topLevelItem(1))
    line, _col = state.editor.getCursorPosition()
    assert line == 2


def test_outline_follows_tab_switch(qtbot) -> None:
    w = MainWindow()
    qtbot.addWidget(w)
    w._toggle_outline(True)
    first = w._current_state()
    first.language_id = "markdown"
    first.editor.setText("# One\n")
    w._new_tab()
    second = w._current_state()
    second.language_id = "markdown"
    second.editor.setText("# Two\n")
    # switch back to the first tab and confirm the outline follows.
    w._tabs.setCurrentIndex(0)
    w._on_current_changed(0)
    panel = w._outline_panel
    assert panel is not None
    assert panel.tree.topLevelItem(0).text(0) == "One"
