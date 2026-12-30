"""Unit tests for the diagnostics/telemetry export bundle (M7 reliability)."""
from __future__ import annotations

import json
from pathlib import Path

from npp.core.diag_bundle import (
    MAX_BUNDLE_CONTENT_BYTES,
    MAX_LOGS,
    SCHEMA_VERSION,
    BundleContext,
    build_bundle,
    build_bundle_json,
    export_bundle,
    snapshot_file,
)


def test_bundle_metadata() -> None:
    ctx = BundleContext(
        app_name="notepad-plus-plus",
        app_version="0.7.0",
        open_tab_count=3,
        safe_mode=True,
        paths={"config": "/tmp/cfg", "state": "/tmp/state"},
    )
    bundle = build_bundle(ctx)
    assert bundle["schemaVersion"] == SCHEMA_VERSION
    assert bundle["appName"] == "notepad-plus-plus"
    assert bundle["appVersion"] == "0.7.0"
    assert bundle["openTabCount"] == 3
    assert bundle["safeModeNoExtensions"] is True
    assert bundle["paths"]["config"] == "/tmp/cfg"
    assert "generatedAtUtc" in bundle
    assert bundle["generatedAtUtc"].endswith("Z")
    assert "pythonVersion" in bundle and bundle["pythonVersion"]


def test_snapshot_file_content(tmp_path: Path) -> None:
    f = tmp_path / "settings.json"
    f.write_text('{"theme": "dark"}')
    entry = snapshot_file(f)
    assert entry["exists"] is True
    assert entry["bytes"] == len('{"theme": "dark"}')
    assert entry["content"] == '{"theme": "dark"}'


def test_snapshot_missing_file(tmp_path: Path) -> None:
    entry = snapshot_file(tmp_path / "nope.json")
    assert entry["exists"] is False


def test_snapshot_truncates_oversized(tmp_path: Path) -> None:
    f = tmp_path / "big.log"
    f.write_bytes(b"x" * (MAX_BUNDLE_CONTENT_BYTES + 10_000))
    entry = snapshot_file(f)
    assert entry["truncated"] is True
    assert entry["bytes"] == MAX_BUNDLE_CONTENT_BYTES + 10_000
    assert len(entry["content"]) == MAX_BUNDLE_CONTENT_BYTES


def test_bundle_includes_file_snapshots(tmp_path: Path) -> None:
    settings = tmp_path / "editor-settings.json"
    settings.write_text('{"theme_id": "vscode.monokai"}')
    ctx = BundleContext(files=[("settings", settings)])
    bundle = build_bundle(ctx)
    assert "settings" in bundle["files"]
    assert bundle["files"]["settings"]["content"] == '{"theme_id": "vscode.monokai"}'


def test_bundle_logs_capped_at_five(tmp_path: Path) -> None:
    logs = []
    for i in range(8):
        p = tmp_path / f"npp-{i}.log"
        p.write_text(f"log {i}\n")
        logs.append(p)
    ctx = BundleContext(log_files=logs)
    bundle = build_bundle(ctx)
    assert len(bundle["logs"]) == MAX_LOGS


def test_bundle_json_is_serializable() -> None:
    text = build_bundle_json(BundleContext())
    data = json.loads(text)
    assert data["appName"] == "notepad-plus-plus"


def test_export_bundle_writes_file(tmp_path: Path) -> None:
    out = tmp_path / "export"
    target = export_bundle(out, BundleContext(app_version="1.0"))
    assert target.exists()
    assert target.name.startswith("crash-report-bundle-")
    data = json.loads(target.read_text())
    assert data["appVersion"] == "1.0"