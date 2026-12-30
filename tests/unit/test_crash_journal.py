"""Unit tests for the crash-recovery journal (M7 reliability)."""
from __future__ import annotations

import json
from pathlib import Path

from npp.core.crash_journal import (
    SCHEMA_VERSION,
    CrashJournal,
    CrashTab,
    clear_journal,
    load_journal,
    save_journal,
)


def _tab(**kwargs) -> CrashTab:
    defaults = dict(
        file_path="/tmp/a.py",
        content="x = 1\n",
        dirty=True,
        encoding=0,
        eol_mode=2,
        lexer_name="Python",
    )
    defaults.update(kwargs)
    return CrashTab(**defaults)


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "crash-recovery-journal.json"
    journal = CrashJournal(
        schema_version=SCHEMA_VERSION,
        captured_at_utc="2026-12-25T11:00:00.000Z",
        active_index=1,
        tabs=[_tab(), _tab(file_path="/tmp/b.txt", content="hello\n", dirty=False)],
    )
    save_journal(journal, path)
    assert path.exists()

    loaded = load_journal(path)
    assert loaded is not None
    assert loaded.schema_version == SCHEMA_VERSION
    assert loaded.active_index == 1
    assert len(loaded.tabs) == 2
    assert loaded.tabs[0].file_path == "/tmp/a.py"
    assert loaded.tabs[0].content == "x = 1\n"
    assert loaded.tabs[0].lexer_name == "Python"
    assert loaded.tabs[1].dirty is False


def test_journal_keys_match_cpp_layout(tmp_path: Path) -> None:
    path = tmp_path / "j.json"
    save_journal(CrashJournal(tabs=[_tab()]), path)
    raw = json.loads(path.read_text())
    # camelCase keys keep the journal readable by the C++ fork's layout.
    assert raw["schemaVersion"] == SCHEMA_VERSION
    tab = raw["tabs"][0]
    for key in ("filePath", "content", "dirty", "encoding", "eolMode", "lexerName"):
        assert key in tab


def test_clean_exit_clears_journal(tmp_path: Path) -> None:
    path = tmp_path / "j.json"
    save_journal(CrashJournal(tabs=[_tab()]), path)
    clear_journal(path)
    assert not path.exists()
    assert load_journal(path) is None


def test_clean_exit_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "j.json"
    clear_journal(path)
    clear_journal(path)


def test_load_missing_returns_none(tmp_path: Path) -> None:
    assert load_journal(tmp_path / "absent.json") is None


def test_load_corrupt_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{ not json")
    assert load_journal(path) is None


def test_load_empty_journal_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    save_journal(CrashJournal(tabs=[]), path)
    assert load_journal(path) is None


def test_load_all_clean_journal_returns_none(tmp_path: Path) -> None:
    """A journal with no dirty tabs is not worth offering recovery for."""
    path = tmp_path / "clean.json"
    save_journal(CrashJournal(tabs=[_tab(dirty=False)]), path)
    assert load_journal(path) is None


def test_save_creates_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "deep" / "j.json"
    save_journal(CrashJournal(tabs=[_tab()]), path)
    assert path.exists()


def test_content_is_bounded() -> None:
    """Oversized snapshots are trimmed so the journal cannot bloat."""
    tab = CrashTab.from_dict({"content": "a" * 5_000_000, "dirty": True})
    assert len(tab.content) == 2_000_000


def test_from_dict_tolerates_unknown_and_extra_keys() -> None:
    journal = CrashJournal.from_dict(
        {"schemaVersion": 1, "tabs": [{"filePath": "x", "content": "y"}], "bogus": 1}
    )
    assert journal.tabs[0].file_path == "x"
    assert journal.tabs[0].content == "y"
    assert journal.tabs[0].dirty is True


def test_from_dict_rejects_non_objects() -> None:
    assert CrashJournal.from_dict(None).tabs == []
    assert CrashJournal.from_dict([]).tabs == []
    assert CrashTab.from_dict("nope").file_path == ""


def test_is_valid_requires_dirty_tabs() -> None:
    assert CrashJournal(tabs=[_tab()]).is_valid()
    assert not CrashJournal(tabs=[]).is_valid()
    assert not CrashJournal(tabs=[_tab(dirty=False)]).is_valid()


def test_active_index_is_clamped_non_negative() -> None:
    journal = CrashJournal.from_dict({"activeIndex": -5, "tabs": [{"dirty": True}]})
    assert journal.active_index == 0