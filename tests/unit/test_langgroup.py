"""Unit tests for T12: syntax highlight languages grouped by first letter."""
from __future__ import annotations

from collections import OrderedDict

import pytest

from npp.core.langgroup import (
    OTHERS_GROUP,
    first_letter_group,
    group_by_first_letter,
    group_items_by_first_letter,
)
from npp.ui.editor import LexerRegistry
from npp.ui.main_window import MainWindow


# ---------------------------------------------------------------- pure logic
def test_group_letters_sorted_a_to_z() -> None:
    groups = group_by_first_letter(["zebra", "apple", "mango", "Apple"])
    assert list(groups) == ["A", "M", "Z"]


def test_group_keeps_input_order_within_a_letter() -> None:
    groups = group_by_first_letter(["zoo", "apple", "Zoo", "avocado"])
    assert groups["Z"] == ["zoo", "Zoo"]
    assert groups["A"] == ["apple", "avocado"]


def test_group_normalises_case() -> None:
    groups = group_by_first_letter(["python", "Python", "PYTHON"])
    assert groups == {"P": ["python", "Python", "PYTHON"]}


def test_group_digits_and_symbols_share_the_hash_bucket() -> None:
    groups = group_by_first_letter(["3d Print", "@media", "#hashtag", "_private", "C++"])
    assert groups[OTHERS_GROUP] == ["3d Print", "@media", "#hashtag", "_private"]
    assert groups["C"] == ["C++"]
    assert list(groups)[-1] == OTHERS_GROUP


def test_group_first_letter_wins_over_the_rest() -> None:
    groups = group_by_first_letter(["C++", "C#", "cpp"])
    assert groups == {"C": ["C++", "C#", "cpp"]}


def test_group_ignores_leading_whitespace() -> None:
    assert first_letter_group("   rust") == "R"
    assert first_letter_group("\t  \n") == OTHERS_GROUP


def test_group_non_latin_first_char_is_others() -> None:
    assert first_letter_group("日本語") == OTHERS_GROUP
    assert first_letter_group("élan") == OTHERS_GROUP


def test_group_empty_input_returns_empty_mapping() -> None:
    assert group_by_first_letter([]) == {}
    assert group_by_first_letter(None) == {}


def test_result_is_an_ordered_dict() -> None:
    assert isinstance(group_by_first_letter(["b", "a"]), OrderedDict)


def test_group_items_groups_by_a_rendered_name() -> None:
    names = {"py": "Python", "cpp": "C++", "3ds": "3D Studio"}
    groups = group_items_by_first_letter(
        ["cpp", "py", "3ds"], lambda i: names[i]
    )
    assert groups == {"C": ["cpp"], "P": ["py"], OTHERS_GROUP: ["3ds"]}


def test_group_items_default_render_uses_str() -> None:
    assert group_items_by_first_letter(["apple", "cherry"]) == {
        "A": ["apple"],
        "C": ["cherry"],
    }


def test_group_items_robust_to_none_text() -> None:
    groups = group_items_by_first_letter(["x", "y"], lambda _i: "")
    assert groups == {OTHERS_GROUP: ["x", "y"]}


@pytest.mark.parametrize(
    "value,expected",
    [
        ("python", "P"),
        ("Python", "P"),
        ("", OTHERS_GROUP),
        ("9lives", OTHERS_GROUP),
        ("c", "C"),
        ("-", OTHERS_GROUP),
    ],
)
def test_first_letter_group_matrix(value: str, expected: str) -> None:
    assert first_letter_group(value) == expected


# ------------------------------------------------------------------- UI wiring
def _language_menu(win) -> object:
    for action in win.menuBar().actions():
        if action.text().replace("&", "") == "Language":
            assert action.menu() is not None
            return action.menu()
    raise AssertionError("Language menu not found")


def test_language_menu_has_one_submenu_per_letter(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    menu = _language_menu(win)
    submenus = [a.menu() for a in menu.actions() if a.menu() is not None]
    # group count is derived from the registry, not a hard-coded literal.
    assert len(submenus) == len(win._language_groups) == len(group_items_by_first_letter(
        LexerRegistry.ids(), lambda i: LexerRegistry.display_name(i)
    ))
    assert len(submenus) >= 20
    titles = [s.title() for s in submenus]
    assert titles == sorted(titles)


def test_language_groups_match_the_pure_grouping(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    expected = group_items_by_first_letter(
        LexerRegistry.ids(), lambda i: LexerRegistry.display_name(i)
    )
    assert win._language_groups == {k: list(v) for k, v in expected.items()}


def test_every_language_id_lives_in_exactly_one_group(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    grouped = [i for ids in win._language_groups.values() for i in ids]
    assert sorted(grouped) == sorted(LexerRegistry.ids())
    assert len(grouped) == len(set(grouped))


def test_known_groups_are_grouped_sensibly(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    groups = win._language_groups
    # membership checks (kept robust as the language set grows).
    for language_id, letter in {
        "c": "C", "cmake": "C", "cpp": "C", "css": "C",
        "coffeescript": "C", "cs": "C",
        "makefile": "M", "markdown": "M", "matlab": "M", "asm": "M",
        "octave": "O",
        "bash": "S", "shell": "S", "sql": "S", "srec": "S", "spice": "S",
        "python": "P", "dockerfile": "D", "diff": "D",
        "nasm": "N", "tcl": "T", "xml": "X", "yaml": "Y",
        "go": "G", "gettext": "G", "ruby": "R", "rust": "R",
        "asp": "A", "actionscript": "A", "erlang": "E", "lisp": "L",
        "php": "P", "powershell": "P", "registry": "R", "scheme": "S",
        "toml": "T", "vb": "V",
    }.items():
        assert language_id in groups[letter], (
            f"{language_id!r} expected in group {letter!r}"
        )


def test_submenus_hold_their_group_actions(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    # the M submenu shows the display names of every M-group language.
    expected = {LexerRegistry.display_name(i) for i in win._language_groups["M"]}
    submenu = win._language_submenus["M"]
    texts = {a.text().replace("&", "") for a in submenu.actions()}
    assert texts == expected
    assert {"Makefile", "Markdown", "MATLAB", "MASM"} <= expected


def test_language_actions_still_registered_for_checking(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    assert len(win._language_actions) == len(LexerRegistry.ids())
    act = win._language_actions["python"]
    assert act in win._language_group.actions()
    assert not act.isChecked()
    win._check_language_action("python")
    assert act.isChecked()


def test_actions_are_reachable_from_the_menu(qtbot) -> None:
    win = MainWindow()
    qtbot.addWidget(win)
    found = set()

    def walk(menu) -> None:
        for action in menu.actions():
            if action.menu() is not None:
                walk(action.menu())
            else:
                found.add(action)

    walk(_language_menu(win))
    for action in win._language_actions.values():
        assert action in found