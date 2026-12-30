"""Unit tests for the large-file guard (M7 reliability)."""
from __future__ import annotations

from npp.core.largefile import (
    HUGE,
    HUGE_FILE_THRESHOLD_BYTES,
    LARGE,
    LARGE_FILE_THRESHOLD_BYTES,
    NORMAL,
    classify,
    describe,
    file_size,
    is_large,
    should_warn,
    suspend_features,
)


def test_thresholds_are_50_and_200_mib() -> None:
    assert LARGE_FILE_THRESHOLD_BYTES == 50 * 1024 * 1024
    assert HUGE_FILE_THRESHOLD_BYTES == 200 * 1024 * 1024


def test_classify_small_file() -> None:
    assert classify(1024) == NORMAL
    assert classify(LARGE_FILE_THRESHOLD_BYTES - 1) == NORMAL


def test_classify_large_file() -> None:
    assert classify(LARGE_FILE_THRESHOLD_BYTES) == LARGE
    assert classify(HUGE_FILE_THRESHOLD_BYTES - 1) == LARGE


def test_classify_huge_file() -> None:
    assert classify(HUGE_FILE_THRESHOLD_BYTES) == HUGE
    assert classify(10 * HUGE_FILE_THRESHOLD_BYTES) == HUGE


def test_is_large_and_should_warn() -> None:
    assert not is_large(1024)
    assert is_large(LARGE_FILE_THRESHOLD_BYTES)
    assert not should_warn(1024)
    assert should_warn(LARGE_FILE_THRESHOLD_BYTES)


def test_suspend_features_for_large_files() -> None:
    assert not suspend_features(1024)
    assert suspend_features(LARGE_FILE_THRESHOLD_BYTES)
    assert suspend_features(HUGE_FILE_THRESHOLD_BYTES)


def test_describe_reports_size_and_mode() -> None:
    text = describe(LARGE_FILE_THRESHOLD_BYTES)
    assert "50.0 MiB" in text
    assert "suspended" in text.lower()
    huge_text = describe(HUGE_FILE_THRESHOLD_BYTES)
    assert "200.0 MiB" in huge_text


def test_file_size_missing_returns_zero(tmp_path) -> None:
    assert file_size(tmp_path / "absent.bin") == 0


def test_file_size_reads_real_size(tmp_path) -> None:
    f = tmp_path / "a.bin"
    f.write_bytes(b"x" * 12345)
    assert file_size(f) == 12345