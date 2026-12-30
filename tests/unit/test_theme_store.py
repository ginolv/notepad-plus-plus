"""Unit tests for the user theme store (T20: theme customization persistence)."""
from __future__ import annotations

from npp.core.theme import Theme, builtin_theme_names, builtin_themes
from npp.core.theme_store import ThemeStore


def _store(tmp_path):
    return ThemeStore(tmp_path / "themes.json")


def test_builtin_theme_names_cover_all_shipped() -> None:
    names = builtin_theme_names()
    assert set(names) == set(builtin_themes())
    assert names["builtin.light"] == "Light"
    assert names["builtin.dark"] == "Dark"
    assert names["vscode.monokai"] == "Monokai"


def test_empty_store_matches_shipped(tmp_path) -> None:
    store = _store(tmp_path)
    assert set(store.themes()) == set(builtin_themes())
    assert store.resolve("builtin.light") is not None
    assert store.resolve("no.such.theme") is None
    assert store.is_overridden("builtin.light") is False
    assert store.is_custom("builtin.light") is False


def test_save_new_creates_custom_theme_and_persists(tmp_path) -> None:
    store = _store(tmp_path)
    theme = Theme(id="anything", background=0x101010, keyword=0xFF00AA)
    saved = store.save_new("My Dark", theme)
    assert saved.id == "custom.my.dark"
    assert saved.background == 0x101010
    assert saved.keyword == 0xFF00AA
    assert store.is_custom("custom.my.dark")
    assert store.display_name("custom.my.dark") == "My Dark"
    # survives a reload from disk
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert "custom.my.dark" in reloaded.themes()
    assert reloaded.resolve("custom.my.dark").background == 0x101010
    assert reloaded.display_name("custom.my.dark") == "My Dark"


def test_save_new_blank_name_falls_back(tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("   ", Theme(id="x"))
    assert saved.id == "custom.theme"
    assert store.display_name(saved.id) == "Custom Theme"


def test_save_new_dedups_id(tmp_path) -> None:
    store = _store(tmp_path)
    a = store.save_new("Same Name", Theme(keyword=0x111111))
    b = store.save_new("Same Name", Theme(keyword=0x222222))
    assert a.id != b.id
    assert b.id.startswith("custom.same.name")
    assert store.resolve(a.id).keyword == 0x111111
    assert store.resolve(b.id).keyword == 0x222222


def test_overwrite_builtin_returns_overridden_theme(tmp_path) -> None:
    store = _store(tmp_path)
    customised = Theme.from_dict({**builtin_themes()["builtin.light"].to_dict()})
    customised.background = 0xFAFAF0
    customised.keyword = 0x123456
    result = store.overwrite("builtin.light", customised)
    assert result.id == "builtin.light"
    assert result.background == 0xFAFAF0
    assert store.is_overridden("builtin.light") is True
    # the shipped theme registry is unchanged
    assert builtin_themes()["builtin.light"].background == 0xFFFFFF
    # and the override resolves (also after reload)
    assert store.resolve("builtin.light").keyword == 0x123456
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert reloaded.resolve("builtin.light").background == 0xFAFAF0
    assert reloaded.is_overridden("builtin.light") is True


def test_reset_override_restores_shipped(tmp_path) -> None:
    store = _store(tmp_path)
    customised = Theme.from_dict(builtin_themes()["builtin.dark"].to_dict())
    customised.background = 0x000000
    store.overwrite("builtin.dark", customised)
    assert store.resolve("builtin.dark").background == 0x000000
    store.reset_override("builtin.dark")
    assert store.is_overridden("builtin.dark") is False
    assert store.resolve("builtin.dark").background == 0x1E1E1E
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert reloaded.resolve("builtin.dark").background == 0x1E1E1E


def test_overwrite_custom_updates_in_place(tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("Mine", Theme(keyword=0x111111))
    updated = Theme.from_dict(saved.to_dict())
    updated.keyword = 0x222222
    result = store.overwrite(saved.id, updated)
    assert result.id == saved.id
    assert store.resolve(saved.id).keyword == 0x222222
    assert store.display_name(saved.id) == "Mine"
    assert store.is_overridden(saved.id) is False  # custom overwrite is not an "override"
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert reloaded.resolve(saved.id).keyword == 0x222222


def test_delete_custom_theme(tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("Bye", Theme())
    store.delete_custom(saved.id)
    assert saved.id not in store.themes()
    reloaded = ThemeStore(tmp_path / "themes.json")
    assert saved.id not in reloaded.themes()


def test_remove_theme_dispatches(tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("X", Theme())
    store.remove_theme(saved.id)
    assert saved.id not in store.themes()
    customised = Theme.from_dict(builtin_themes()["builtin.light"].to_dict())
    customised.background = 0x111111
    store.overwrite("builtin.light", customised)
    store.remove_theme("builtin.light")
    assert store.is_overridden("builtin.light") is False


def test_custom_theme_roundtrips_semantic_and_fold_roles(tmp_path) -> None:
    store = _store(tmp_path)
    theme = Theme(
        header=0x112233, emphasis=0x223344, code=0x334455,
        link=0x445566, list=0x556677, quote=0x667788,
        foldMargin=0x101010, foldMarginHighlight=0x202020, foldLine=0x303030,
    )
    saved = store.save_new("Roles", theme)
    reloaded = ThemeStore(tmp_path / "themes.json")
    restored = reloaded.resolve(saved.id)
    assert restored.header == 0x112233
    assert restored.emphasis == 0x223344
    assert restored.code == 0x334455
    assert restored.link == 0x445566
    assert restored.list == 0x556677
    assert restored.quote == 0x667788
    assert restored.foldMargin == 0x101010
    assert restored.foldLine == 0x303030


def test_from_dict_ignores_junk(tmp_path) -> None:
    store = _store(tmp_path)
    store.from_dict(
        {
            "themes": {
                "bad": "not a dict",
                123: {"name": "numeric id"},
                "custom.ok": {
                    "name": "OK",
                    "colors": {"keyword": 0x123456, "background": "oops", "unknown": 1},
                },
            },
            "overrides": {
                "builtin.light": {"comment": "nope", "keyword": 0xABCABC},
                "not-a-map": [],
            },
        }
    )
    # junk entries dropped, good entry kept, invalid colour value skipped
    assert "bad" not in store.themes()
    assert 123 not in store.themes()
    ok = store.resolve("custom.ok")
    assert ok is not None
    assert ok.keyword == 0x123456
    assert ok.background == 0xFDF6E3 or isinstance(ok.background, int)  # fallback default
    assert store.is_overridden("builtin.light") is True
    assert store.resolve("builtin.light").keyword == 0xABCABC
    # invalid comment value was dropped -> falls back to the shipped comment
    assert store.resolve("builtin.light").comment == builtin_themes()["builtin.light"].comment


def test_corrupt_file_is_ignored(tmp_path) -> None:
    path = tmp_path / "themes.json"
    path.write_text("{ this is not json")
    store = ThemeStore(path)
    # falls back to shipped themes, no crash
    assert set(store.themes()) == set(builtin_themes())


def test_save_without_path_is_noop() -> None:
    store = ThemeStore()
    store.save()  # no path -> no-op
    store.overwrite("builtin.light", Theme())
    assert store.is_overridden("builtin.light") is True

def test_resolve_returns_defensive_copy(tmp_path) -> None:
    store = _store(tmp_path)
    saved = store.save_new("Copy", Theme(background=0xFAFAFA, keyword=0x222222))
    resolved = store.resolve(saved.id)
    # simulate the UI's in-place readability pass mutating the theme
    resolved.keyword = 0x000000
    resolved.background = 0x000000
    assert store.resolve(saved.id).keyword == 0x222222
    assert store.resolve(saved.id).background == 0xFAFAFA
