"""Unit tests for language auto-detection (M3)."""
from __future__ import annotations

from npp.core.languagedetect import detect, detect_by_content, detect_by_extension


def test_detect_by_extension_python() -> None:
    result = detect_by_extension("/tmp/foo/bar.py")
    assert result is not None
    assert result.language == "python"
    assert result.confidence == 0.9
    assert "extension" in result.reason


def test_detect_by_extension_cpp_sharing_one_id() -> None:
    assert detect_by_extension("a.cpp").language == "cpp"
    assert detect_by_extension("a.h").language == "c"


def test_detect_by_extension_unknown_returns_none() -> None:
    assert detect_by_extension("README.txt") is None


def test_detect_by_extension_special_filenames() -> None:
    assert detect_by_extension("/x/Makefile").language == "makefile"
    assert detect_by_extension("/x/Dockerfile").language == "dockerfile"


def test_detect_by_content_shebang_env_python() -> None:
    result = detect_by_content("#!/usr/bin/env python3\nprint(1)\n")
    assert result is not None
    assert result.language == "python"
    assert result.confidence > 0.95
    assert "shebang" in result.reason


def test_detect_by_content_shebang_bash() -> None:
    result = detect_by_content("#!/bin/bash\necho hi\n")
    assert result is not None and result.language == "bash"


def test_detect_by_content_json_document() -> None:
    result = detect_by_content('{"a": 1, "b": [1, 2]}\n')
    assert result is not None and result.language == "json"


def test_detect_by_content_html_marker() -> None:
    result = detect_by_content("<!DOCTYPE html>\n<html><body>hi</body></html>")
    assert result is not None and result.language == "html"


def test_detect_by_content_markdown_heading() -> None:
    assert detect_by_content("# Title\n\nbody\n").language == "markdown"


def test_detect_by_content_yaml_marker() -> None:
    assert detect_by_content("---\nname: x\n").language == "yaml"


def test_detect_by_content_python_signals() -> None:
    assert detect_by_content("import os\ndef main():\n    pass\n").language == "python"


def test_detect_by_content_cpp_signal() -> None:
    text = '#include <stdio.h>\nint main() { return 0; }\n'
    assert detect_by_content(text).language == "cpp"


def test_detect_by_content_no_signal_returns_none() -> None:
    assert detect_by_content("just words here\nnothing else\n") is None


def test_detect_extension_wins_over_content() -> None:
    result = detect("x.py", "hello world, no signals at all")
    assert result.language == "python"
    assert "extension" in result.reason


def test_detect_falls_back_to_plain_text() -> None:
    result = detect(None, "just some words\nno signals here")
    assert result.language == "plain text"
    assert result.confidence < 0.5
    assert "no signal" in result.reason
