"""Unit tests for the M9 application entry point (npp.app)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import npp.app as app_mod
from npp.app import application_icon, build_parser, main, version

APP = "notepad-plus-plus"


def test_version_matches_package():
    import npp

    assert version() == npp.__version__
    assert version()  # non-empty


def test_parser_handles_version_flag():
    args = build_parser().parse_args(["--version"])
    assert args.version


def test_parser_handles_check_update_with_options(tmp_path):
    args = build_parser().parse_args(
        ["--check-update", "--channel", "candidate", "--manifest", str(tmp_path / "m.json")]
    )
    assert args.check_update
    assert args.channel == "candidate"
    assert args.manifest == str(tmp_path / "m.json")


def test_parser_handles_files():
    args = build_parser().parse_args(["a.py", "b.txt"])
    assert args.paths == ["a.py", "b.txt"]


def test_main_version_flag_exits_zero(capsys):
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert APP in out
    assert version() in out


def test_application_icon_resolves_first_existing(tmp_path):
    (tmp_path / "npp-256.png").write_bytes(b"x")
    assert application_icon([tmp_path]) == tmp_path / "npp-256.png"


def test_application_icon_falls_back_to_icon_name(tmp_path):
    (tmp_path / "icon.png").write_bytes(b"x")
    assert application_icon([tmp_path]) == tmp_path / "icon.png"


def test_application_icon_returns_none_when_missing(tmp_path):
    assert application_icon([tmp_path / "empty"]) is None


def test_main_check_update_with_local_manifest(tmp_path, capsys):
    manifest = tmp_path / "update-manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "app": APP,
                "channels": {"stable": {"version": "0.2.0"}},
            }
        ),
        encoding="utf-8",
    )
    code = main(["--check-update", "--manifest", str(manifest)])
    assert code == 1  # update available
    out = capsys.readouterr().out
    assert "Update available: 0.2.0" in out


def test_main_check_update_error_without_source(capsys):
    code = main(["--check-update"])
    assert code == 2
    assert "Update check failed" in capsys.readouterr().out


def test_pyproject_version_matches_package():
    """Distribution gate: the packaging metadata and the package must agree."""
    import re

    root = Path(app_mod.__file__).resolve().parent.parent
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'version\s*=\s*"([^"]+)"', text)
    assert match is not None, "no version field in pyproject.toml"
    assert match.group(1) == version(), "pyproject.toml and npp.__version__ diverged"
