"""Unit tests for the Git service (services.git_service)."""
from __future__ import annotations

import pytest

from npp.services.git_service import (
    BlameLine,
    GitError,
    GitService,
    parse_blame,
    parse_porcelain,
)


class FakeRunner:
    """Scriptable runner returning canned (code, stdout, stderr) per command."""

    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def __call__(self, cmd, args, cwd):
        self.calls.append((cmd, tuple(args), cwd))
        return self.responses.get((cmd, tuple(args)), (0, "", ""))


def test_parse_porcelain_basic():
    out = " M  a.py\nM  b.py\n?? c.py\nA  d.py\n"
    entries = parse_porcelain(out)
    assert len(entries) == 4
    assert entries[0].worktree_status == "M" and not entries[0].staged
    assert entries[1].index_status == "M" and entries[1].staged
    assert entries[2].untracked and entries[2].is_untracked
    assert entries[3].index_status == "A"


def test_parse_porcelain_renamed():
    entries = parse_porcelain("R  old.py -> new.py\n")
    assert entries[0].renamed_from == "old.py"
    assert entries[0].path == "new.py"
    assert entries[0].index_status == "R"


def test_parse_blame_returns_lines():
    out = (
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 1 1\n"
        "author Alice\n"
        "author-time 1700000000\n"
        "summary Initial\n"
        "\tdef foo():\n"
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb 2 2\n"
        "author Bob\n"
        "author-time 1700000001\n"
        "summary second\n"
        "\t    pass\n"
    )
    lines = parse_blame(out)
    assert len(lines) == 2
    assert lines[0].line == 1 and lines[0].author == "Alice"
    assert lines[0].content == "def foo():"
    assert lines[1].commit == "bbbbbbbb"


def test_git_root():
    runner = FakeRunner({("git", ("rev-parse", "--show-toplevel")): (0, "/repo\n", "")})
    svc = GitService(run=runner)
    assert svc.root("/repo/src") == "/repo"
    assert svc.is_repo("/repo/src")


def test_git_root_missing_repo():
    runner = FakeRunner({("git", ("rev-parse", "--show-toplevel")): (128, "", "fatal")})
    svc = GitService(run=runner)
    assert svc.root("/nowhere") is None
    assert not svc.is_repo("/nowhere")


def test_status_and_diff():
    runner = FakeRunner(
        {
            ("git", ("status", "--porcelain")): (0, " M  a.py\n?? b.py\n", ""),
            ("git", ("diff",)): (0, "--- a.py\n+++ b.py\n", ""),
            ("git", ("diff", "--cached")): (0, "--- a.py\n+++ b.py\n", ""),
        }
    )
    svc = GitService(run=runner)
    status = svc.status("/repo")
    assert len(status) == 2
    assert svc.diff("/repo").startswith("---")
    assert svc.staged_diff("/repo").startswith("---")


def test_status_raises_on_error():
    runner = FakeRunner({("git", ("status", "--porcelain")): (128, "", "boom")})
    svc = GitService(run=runner)
    with pytest.raises(GitError):
        svc.status("/repo")


def test_stage_and_unstage():
    runner = FakeRunner()
    svc = GitService(run=runner)
    svc.stage("/repo", ["a.py", "b.py"])
    svc.unstage("/repo", ["a.py"])
    assert runner.calls[0][0] == "git"
    assert runner.calls[0][1] == ("add", "--", "a.py", "b.py")
    assert runner.calls[0][2] == "/repo"
    assert runner.calls[1][1] == ("restore", "--staged", "--", "a.py")


def test_blame():
    runner = FakeRunner(
        {("git", ("blame", "--line-porcelain", "--", "a.py")): (
            0,
            "c0c0c0c0 1 1\nauthor Ann\nauthor-time 1\nsummary s\n\tx\n",
            "",
        )}
    )
    svc = GitService(run=runner)
    lines = svc.blame("/repo", "a.py")
    assert lines[0].author == "Ann"


def test_log():
    runner = FakeRunner(
        {("git", ("log", "-5", "--pretty=format:%h%x1f%an%x1f%s")): (
            0, "abc1234\x1fAlice\x1ffirst commit\n", "",
        )}
    )
    svc = GitService(run=runner)
    commits = svc.log("/repo", 5)
    assert commits[0] == {"sha": "abc1234", "author": "Alice", "subject": "first commit"}
