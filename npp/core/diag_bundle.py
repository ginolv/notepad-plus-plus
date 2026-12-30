"""Diagnostics / telemetry export bundle (core, platform-agnostic).

Builds the "crash report bundle" the user can hand to a developer: an app
snapshot, the paths in play, snapshots of the config/session files (truncated
so the bundle stays small) and the most recent log files.  This mirrors the
C++ ``BuildCrashReportBundleJson`` / ``OnExportCrashReportBundle`` pair.
"""
from __future__ import annotations

import datetime
import json
import platform as _platform
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1

#: per-file content cap inside a bundle (bytes) -- the C++ uses 128 KiB.
MAX_BUNDLE_CONTENT_BYTES = 128 * 1024
#: how many log files are bundled, newest first.
MAX_LOGS = 5


@dataclass
class BundleContext:
    """Everything the bundle needs to know about the running application."""

    app_name: str = "notepad-plus-plus"
    app_version: str = ""
    open_tab_count: int = 0
    safe_mode: bool = False
    #: label -> directory path (config / state / cache ...)
    paths: dict[str, str] = field(default_factory=dict)
    #: label -> file to snapshot (settings, theme, session, journal ...)
    files: list[tuple[str, Path]] = field(default_factory=list)
    log_files: list[Path] = field(default_factory=list)


def snapshot_file(path: Path) -> dict:
    """Read one config file, truncating oversized content."""
    path = Path(path)
    try:
        if not path.exists():
            return {"path": str(path), "exists": False}
    except OSError:
        return {"path": str(path), "error": "stat failed"}

    try:
        raw = path.read_bytes()
    except OSError as exc:
        return {"path": str(path), "exists": True, "error": str(exc)}

    entry: dict = {
        "path": str(path),
        "exists": True,
        "bytes": len(raw),
    }
    if len(raw) > MAX_BUNDLE_CONTENT_BYTES:
        entry["truncated"] = True
        raw = raw[:MAX_BUNDLE_CONTENT_BYTES]
    entry["content"] = raw.decode("utf-8", errors="replace")
    return entry


def build_bundle(context: BundleContext) -> dict:
    """Assemble the bundle document (pure data, no I/O)."""
    logs: list[dict] = []
    ordered = sorted(
        (p for p in context.log_files if Path(p).exists()),
        reverse=True,
    )[:MAX_LOGS]
    for path in ordered:
        try:
            logs.append(
                {
                    "path": str(path),
                    "bytes": path.stat().st_size,
                    "content": path.read_text(errors="replace")[:MAX_BUNDLE_CONTENT_BYTES],
                }
            )
        except OSError as exc:
            logs.append({"path": str(path), "error": str(exc)})

    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAtUtc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%f"
        )[:-3] + "Z",
        "appName": context.app_name,
        "appVersion": context.app_version,
        "pythonVersion": _platform.python_version(),
        "platform": _platform.platform(),
        "kernelType": _platform.system(),
        "kernelVersion": _platform.release(),
        "safeModeNoExtensions": context.safe_mode,
        "openTabCount": context.open_tab_count,
        "paths": dict(context.paths),
        "files": {key: snapshot_file(path) for key, path in context.files},
        "logs": logs,
    }


def build_bundle_json(context: BundleContext) -> str:
    return json.dumps(build_bundle(context), ensure_ascii=False, indent=2)


def export_bundle(output_dir: Path | str, context: BundleContext) -> Path:
    """Write the bundle and return its path."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = out / f"crash-report-bundle-{stamp}.json"
    target.write_text(build_bundle_json(context))
    return target