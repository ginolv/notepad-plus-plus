"""Unit tests for the M9 offline-first update checker (npp.core.updater)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from npp.core.updater import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_UPDATE_AVAILABLE,
    UpdateError,
    check_update,
    check_update_cli,
    compare_versions,
    default_manifest_path,
    fetch_manifest,
    format_report,
    load_manifest,
    parse_version,
    validate_manifest,
)

APP = "notepad-plus-plus"


def _manifest(version="0.2.0", **overrides):
    data = {
        "schemaVersion": 1,
        "app": APP,
        "channels": {
            "stable": {
                "version": version,
                "downloadUrl": "https://example.com/npp.tar.gz",
                "releaseNotes": "lots of fixes",
                "publishedAt": "2026-12-25",
                "sourceUrl": "https://example.com/releases",
            }
        },
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------- versions

@pytest.mark.parametrize(
    "text,expected",
    [
        ("0.1.0", (0, 1, 0)),
        ("v0.2.0", (0, 2, 0)),
        ("V1.2.3", (1, 2, 3)),
        ("1.0", (1, 0)),
        ("0.2.0-beta.1", (0, 2, 0)),
        (" 0.3.1 ", (0, 3, 1)),
    ],
)
def test_parse_version_accepts_loose_forms(text, expected):
    assert parse_version(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "abc", "version-1", "1.2.x"])
def test_parse_version_rejects_garbage(text):
    with pytest.raises(UpdateError):
        parse_version(text)


def test_compare_versions_ordering_and_padding():
    assert compare_versions("0.1.0", "0.2.0") == -1
    assert compare_versions("0.2.0", "0.1.0") == 1
    assert compare_versions("0.2.0", "0.2.0") == 0
    # padding: 1.0 == 1.0.0, and 0.10.0 > 0.9.0
    assert compare_versions("1.0", "1.0.0") == 0
    assert compare_versions("0.10.0", "0.9.0") == 1
    assert compare_versions("1.0.1", "1.0") == 1


# ---------------------------------------------------------------- manifest

def test_validate_manifest_accepts_valid():
    data = _manifest()
    assert validate_manifest(data)["app"] == APP


def test_validate_manifest_rejects_wrong_app():
    with pytest.raises(UpdateError, match="not for"):
        validate_manifest(_manifest(app="other-app"))


def test_validate_manifest_rejects_bad_schema():
    with pytest.raises(UpdateError, match="schemaVersion"):
        validate_manifest(_manifest(schemaVersion=99))


def test_validate_manifest_rejects_missing_channels():
    data = _manifest()
    del data["channels"]
    with pytest.raises(UpdateError, match="no channels"):
        validate_manifest(data)


def test_validate_manifest_rejects_channel_without_version():
    data = _manifest()
    data["channels"]["stable"] = {"downloadUrl": "https://example.com/x"}
    with pytest.raises(UpdateError, match="no version"):
        validate_manifest(data)


def test_validate_manifest_rejects_non_object_root():
    with pytest.raises(UpdateError, match="JSON object"):
        validate_manifest([1, 2, 3])


def test_load_manifest_roundtrip(tmp_path):
    p = tmp_path / "update-manifest.json"
    p.write_text(json.dumps(_manifest()), encoding="utf-8")
    data = load_manifest(p)
    assert data["channels"]["stable"]["version"] == "0.2.0"


def test_load_manifest_missing_raises(tmp_path):
    with pytest.raises(UpdateError, match="not found"):
        load_manifest(tmp_path / "nope.json")


def test_load_manifest_invalid_json_raises(tmp_path):
    p = tmp_path / "update-manifest.json"
    p.write_text("{ not json", encoding="utf-8")
    with pytest.raises(UpdateError, match="invalid JSON"):
        load_manifest(p)


def test_default_manifest_path():
    assert default_manifest_path(Path("/cfg")) == Path("/cfg") / "update-manifest.json"


# ---------------------------------------------------------------- decision

def test_check_update_reports_available():
    info = check_update("0.1.0", _manifest("0.2.0"))
    assert info.has_update
    assert not info.up_to_date
    assert info.channel == "stable"
    assert info.latest_version == "0.2.0"
    assert info.current_version == "0.1.0"
    assert info.download_url.startswith("https://")


def test_check_update_reports_up_to_date():
    info = check_update("0.2.0", _manifest("0.2.0"))
    assert not info.has_update
    assert info.up_to_date


def test_check_update_current_newer():
    info = check_update("0.3.0", _manifest("0.2.0"))
    assert not info.has_update
    assert not info.up_to_date


def test_check_update_candidate_falls_back_to_stable():
    info = check_update("0.1.0", _manifest("0.2.0"), channel="candidate")
    # no candidate channel published -> stable is used
    assert info.channel == "stable"
    assert info.has_update


def test_check_update_explicit_candidate():
    data = _manifest("0.2.0")
    data["channels"]["candidate"] = {"version": "0.3.0-beta"}
    info = check_update("0.2.0", data, channel="candidate")
    assert info.channel == "candidate"
    assert info.latest_version == "0.3.0-beta"
    assert info.has_update


def test_check_update_raises_when_nothing_published():
    data = _manifest()
    data["channels"] = {"beta": {"version": "0.2.0"}}  # neither stable nor candidate
    with pytest.raises(UpdateError, match="no release published"):
        check_update("0.1.0", data, channel="candidate")


# ---------------------------------------------------------------- reporting

def test_format_report_available():
    info = check_update("0.1.0", _manifest("0.2.0"))
    report = format_report(info)
    assert "Update available: 0.2.0" in report
    assert "Download: https://" in report
    assert "Notes: lots of fixes" in report


def test_format_report_up_to_date():
    info = check_update("0.2.0", _manifest("0.2.0"))
    assert "Up to date." in format_report(info)


# ---------------------------------------------------------------- fetch

def test_fetch_manifest_via_file_url(tmp_path):
    p = tmp_path / "update-manifest.json"
    p.write_text(json.dumps(_manifest()), encoding="utf-8")
    data = fetch_manifest(p.as_uri())
    assert data["channels"]["stable"]["version"] == "0.2.0"


def test_fetch_manifest_missing_url_raises(tmp_path):
    with pytest.raises(UpdateError, match="cannot fetch"):
        fetch_manifest((tmp_path / "nope.json").as_uri())


# ---------------------------------------------------------------- CLI

def test_check_update_cli_exit_codes(tmp_path):
    p = tmp_path / "update-manifest.json"
    p.write_text(json.dumps(_manifest("0.2.0")), encoding="utf-8")
    code, report = check_update_cli("0.1.0", "stable", p)
    assert code == EXIT_UPDATE_AVAILABLE
    assert "Update available: 0.2.0" in report

    code, report = check_update_cli("0.2.0", "stable", p)
    assert code == EXIT_OK
    assert "Up to date." in report

    code, report = check_update_cli("0.1.0", "stable", tmp_path / "missing.json")
    assert code == EXIT_ERROR
    assert "Update check failed" in report


def test_check_update_cli_requires_a_source(tmp_path):
    code, report = check_update_cli("0.1.0", "stable")
    assert code == EXIT_ERROR
    assert "no manifest path or update URL" in report
