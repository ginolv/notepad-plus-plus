"""Git integration service (services).

Port of the C++ Git integration: shell out to the Git CLI (D13) for
status/diff/stage/unstage/blame/discard-hunk. The process runner is injectable
so tests can drive the service against a fake runner without Git installed.

``run(command, args, cwd)`` must return a ``(exit_code, stdout, stderr)`` tuple.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


class GitError(RuntimeError):
    """Raised when a git command fails or git is unavailable."""


#: status codes reported by ``git status --porcelain`` (column 1 = index,
#: column 2 = worktree; ``?`` = untracked).
_INDEX_CODES = {"M", "A", "D", "R", "C", "T", "U"}
_WORKTREE_CODES = {"M", "D", "T", "U"}


@dataclass(frozen=True)
class GitStatusEntry:
    """A parsed ``git status --porcelain`` line."""

    path: str
    index_status: str = ""  # '' | M | A | D | R | C | T | U
    worktree_status: str = ""  # '' | M | D | T | U
    untracked: bool = False
    renamed_from: str = ""

    @property
    def is_untracked(self) -> bool:
        return self.untracked

    @property
    def staged(self) -> bool:
        return self.index_status in _INDEX_CODES and not self.untracked

    @property
    def modified(self) -> bool:
        return self.worktree_status in _WORKTREE_CODES or self.untracked

    @property
    def display(self) -> str:
        xy = (self.index_status or ".") + (self.worktree_status or ".")
        return f"{xy}  {self.path}"


@dataclass(frozen=True)
class BlameLine:
    """One annotated line of ``git blame --line-porcelain``."""

    line: int  # 1-based
    commit: str
    author: str
    author_time: int = 0
    summary: str = ""
    content: str = ""


def _default_run(command: str, args: list[str], cwd: str | None):
    import subprocess

    try:
        proc = subprocess.run(
            [command, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return (-1, "", "timed out")
    except FileNotFoundError:
        return (-1, "", f"not found: {command}")
    return (proc.returncode, proc.stdout, proc.stderr)


def parse_porcelain(output: str) -> list[GitStatusEntry]:
    """Parse ``git status --porcelain`` text into entries."""
    entries: list[GitStatusEntry] = []
    for line in output.splitlines():
        if len(line) < 4:
            continue
        xy, path = line[:2], line[3:]
        index, worktree = xy[0], xy[1]
        if index == "?":
            entries.append(GitStatusEntry(path=path, untracked=True))
            continue
        renamed = ""
        if index in ("R", "C") and " -> " in path:
            renamed, path = path.split(" -> ", 1)
        entries.append(
            GitStatusEntry(
                path=path,
                index_status=index if index != " " else "",
                worktree_status=worktree if worktree != " " else "",
                renamed_from=renamed,
            )
        )
    return entries


_HEX = set("0123456789abcdef")


def _is_commit_token(token: str) -> bool:
    """True when ``token`` looks like a git sha-1 (hex, at least 7 chars)."""
    return len(token) >= 7 and set(token.lower()) <= _HEX


def parse_blame(output: str, content: str = "") -> list[BlameLine]:
    """Parse ``git blame --line-porcelain`` output into annotated lines.

    Each group is a sha-1 header line, metadata lines (``author``,
    ``author-time``, ``summary``, ...), and one body line starting with a tab.
    """
    lines: list[BlameLine] = []
    current: dict = {}
    for raw in output.splitlines():
        if raw.startswith("\t"):
            # body line: the actual source line content.
            if "commit" in current:
                lines.append(
                    BlameLine(
                        line=int(current.get("line", len(lines) + 1)),
                        commit=current["commit"],
                        author=current.get("author", ""),
                        author_time=int(current.get("author-time", 0) or 0),
                        summary=current.get("summary", ""),
                        content=raw[1:],
                    )
                )
            current = {}
            continue
        parts = raw.split()
        if not parts:
            continue
        if _is_commit_token(parts[0]):
            # header line: "<sha> <orig-line> <final-line> [<num-lines>]"
            current = {
                "commit": parts[0][:8],
                "line": int(parts[2]) if len(parts) > 2 else len(lines) + 1,
            }
        else:
            # metadata line: "author Alice", "author-time 1700...", "summary x".
            head, _, value = raw.partition(" ")
            if head:
                current[head] = value
    return lines


class GitService:
    """Thin wrapper over the Git CLI, scoped to a repository root."""

    def __init__(self, run=None, binary: str = "git") -> None:
        self._run = run or _default_run
        self._binary = binary

    # -- discovery ----------------------------------------------------------
    def available(self) -> bool:
        code, _, _ = self._run(self._binary, ["--version"], None)
        return code == 0

    def is_repo(self, path: str) -> bool:
        return self.root(path) is not None

    def root(self, path: str) -> str | None:
        """Repository top-level directory for ``path`` (None if not a repo)."""
        cwd = path if os.path.isdir(path) else os.path.dirname(path)
        code, out, _ = self._run(self._binary, ["rev-parse", "--show-toplevel"], cwd)
        if code != 0:
            return None
        return out.strip() or None

    # -- status / diff ------------------------------------------------------
    def status(self, repo_root: str, paths: list[str] | None = None) -> list[GitStatusEntry]:
        args = ["status", "--porcelain"]
        if paths:
            args += ["--", *paths]
        code, out, err = self._run(self._binary, args, repo_root)
        if code != 0:
            raise GitError(err or "git status failed")
        return parse_porcelain(out)

    def diff(self, repo_root: str, path: str | None = None) -> str:
        args = ["diff"]
        if path:
            args += ["--", path]
        code, out, err = self._run(self._binary, args, repo_root)
        if code != 0:
            raise GitError(err or "git diff failed")
        return out

    def staged_diff(self, repo_root: str, path: str | None = None) -> str:
        args = ["diff", "--cached"]
        if path:
            args += ["--", path]
        code, out, err = self._run(self._binary, args, repo_root)
        if code != 0:
            raise GitError(err or "git diff --cached failed")
        return out

    # -- staging ------------------------------------------------------------
    def stage(self, repo_root: str, paths: list[str]) -> None:
        code, _, err = self._run(self._binary, ["add", "--", *paths], repo_root)
        if code != 0:
            raise GitError(err or "git add failed")

    def unstage(self, repo_root: str, paths: list[str]) -> None:
        code, _, err = self._run(self._binary, ["restore", "--staged", "--", *paths], repo_root)
        if code != 0:
            # fall back to `git reset HEAD --` (older git without restore).
            code, _, err = self._run(self._binary, ["reset", "HEAD", "--", *paths], repo_root)
            if code != 0:
                raise GitError(err or "git restore --staged failed")

    # -- blame / discard ----------------------------------------------------
    def blame(self, repo_root: str, path: str) -> list[BlameLine]:
        code, out, err = self._run(
            self._binary, ["blame", "--line-porcelain", "--", path], repo_root
        )
        if code != 0:
            raise GitError(err or "git blame failed")
        return parse_blame(out)

    def discard_hunk(self, repo_root: str, path: str, patch: str) -> None:
        """Discard the worktree changes described by ``patch`` (a git diff).

        The patch is applied in reverse via ``git apply -R`` on a temp file
        (the runner has no stdin pipe), so ``patch`` is a ``git diff`` hunk
        fragment for ``path``.
        """
        import tempfile

        with tempfile.NamedTemporaryFile("w", delete=False) as fh:
            fh.write(patch)
            tmp = fh.name
        try:
            code, _, err = self._run(self._binary, ["apply", "-R", "--", tmp], repo_root)
        finally:
            os.unlink(tmp)
        if code != 0:
            raise GitError(err or "git apply -R failed")

    def log(self, repo_root: str, limit: int = 20) -> list[dict]:
        """Recent commits as ``{sha, author, subject}`` dicts."""
        code, out, err = self._run(
            self._binary,
            ["log", f"-{limit}", "--pretty=format:%h%x1f%an%x1f%s"],
            repo_root,
        )
        if code != 0:
            raise GitError(err or "git log failed")
        commits = []
        for line in out.splitlines():
            parts = line.split("\x1f", 2)
            if len(parts) == 3:
                commits.append({"sha": parts[0], "author": parts[1], "subject": parts[2]})
        return commits
