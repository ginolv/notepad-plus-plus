"""Recursive file searching (Find in Files).

Testable core logic: walks a directory, filters files by glob include patterns,
decodes them with the shared encoding detector, and returns every match with
absolute 0-based line/column.
"""
from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass

from .encoding import detect_and_decode, encode_for_write
from .search import SearchMatch, SearchOptions, find_all, replace_all

DEFAULT_INCLUDES = ["*.*"]
MAX_FILES = 20000
MAX_FILE_BYTES = 20 * 1024 * 1024  # skip files bigger than 20 MiB


@dataclass(frozen=True)
class FileMatch:
    path: str
    line: int  # 0-based
    col: int  # 0-based
    text: str

    @property
    def line_one_based(self) -> int:
        return self.line + 1

    @property
    def col_one_based(self) -> int:
        return self.col + 1


def _offset_to_line_col(text: str, offset: int) -> tuple[int, int]:
    before = text[:offset]
    line = before.count("\n")
    last_nl = before.rfind("\n")
    col = offset - (last_nl + 1)
    return line, col


def matches_include(name: str, patterns: list[str]) -> bool:
    """Case-insensitive glob match against the file name (fnmatch semantics)."""
    return any(fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)


def search_file_with_positions(
    path: str, needle: str, opts: SearchOptions | None = None
) -> list[tuple[int, int, SearchMatch]]:
    """Search one file, returning ``(line, col, match)`` triples (0-based)."""
    opts = opts or SearchOptions()
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return []
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return []
    text, _, _ = detect_and_decode(raw)
    return [(_offset_to_line_col(text, m.start)[0], _offset_to_line_col(text, m.start)[1], m)
            for m in find_all(text, needle, opts)]


def find_in_files(
    root: str,
    needle: str,
    opts: SearchOptions | None = None,
    include_patterns: list[str] | None = None,
    max_files: int = MAX_FILES,
) -> list[FileMatch]:
    """Search all files under ``root`` matching the include patterns."""
    opts = opts or SearchOptions()
    patterns = include_patterns or DEFAULT_INCLUDES
    results: list[FileMatch] = []
    visited = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if visited >= max_files:
                return results
            visited += 1
            if not os.path.isfile(os.path.join(dirpath, name)):
                continue
            if not matches_include(name, patterns):
                continue
            path = os.path.join(dirpath, name)
            for line, col, m in search_file_with_positions(path, needle, opts):
                results.append(FileMatch(path, line, col, m.text))
    return results


def replace_in_files(
    root: str,
    needle: str,
    replacement: str,
    opts: SearchOptions | None = None,
    include_patterns: list[str] | None = None,
    max_files: int = MAX_FILES,
) -> tuple[int, int]:
    """Replace ``needle`` with ``replacement`` across files under ``root``.

    Returns ``(files_changed, total_replacements)``.  Only files that actually
    contain a match are rewritten (and their original encoding / BOM is
    preserved).  Unmatched files are left untouched.
    """
    opts = opts or SearchOptions()
    patterns = include_patterns or DEFAULT_INCLUDES
    files_changed = 0
    total = 0
    visited = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if visited >= max_files:
                return files_changed, total
            visited += 1
            path = os.path.join(dirpath, name)
            if not os.path.isfile(path) or not matches_include(name, patterns):
                continue
            try:
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    continue
                with open(path, "rb") as fh:
                    raw = fh.read()
            except OSError:
                continue
            text, encoding, bom = detect_and_decode(raw)
            new_text, count = replace_all(text, needle, replacement, opts)
            if count == 0:
                continue
            try:
                with open(path, "wb") as fh:
                    fh.write(encode_for_write(new_text, encoding, bom))
            except OSError:
                continue
            files_changed += 1
            total += count
    return files_changed, total
