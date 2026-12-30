"""Update checker (core, platform-agnostic, offline-first).

Implements the M9 *automatic update* piece of the design spec (Stream C):
given a channel manifest (JSON) the app decides whether a newer version is
available.  It is deliberately **offline-first**: every decision is a pure
function of ``(current_version, manifest, channel)`` and nothing here touches
the network unless you call :func:`fetch_manifest`.

Manifest format (``update-manifest.json``)::

    {
      "schemaVersion": 1,
      "app": "notepad-plus-plus",
      "channels": {
        "stable": {
          "version": "0.2.0",
          "downloadUrl": "https://example.com/npp-0.2.0.tar.gz",
          "releaseNotes": "…",
          "publishedAt": "2026-12-25",
          "sourceUrl": "https://example.com/releases"
        }
      }
    }

``stable`` is required; ``candidate`` is optional and used when the user opts
into the beta channel.  A manifest whose ``app`` does not match is refused so a
mis-aimed file can never masquerade as an update for this application.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.request import urlopen

SCHEMA_VERSION = 1
DEFAULT_APP = "notepad-plus-plus"
DEFAULT_CHANNEL: Literal["stable", "candidate"] = "stable"
CHANNELS = ("stable", "candidate")

#: file name, relative to the config dir, where a local manifest is expected.
DEFAULT_MANIFEST_NAME = "update-manifest.json"

#: exit codes for :func:`check_update_cli`.
EXIT_OK = 0
EXIT_UPDATE_AVAILABLE = 1
EXIT_ERROR = 2

_SAFE_VERSION_RE = re.compile(r"^[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?")


class UpdateError(Exception):
    """Raised when the manifest is missing, malformed, or mismatched."""


@dataclass(frozen=True)
class UpdateInfo:
    """The outcome of a single update check."""

    channel: str
    current_version: str
    latest_version: str
    download_url: str = ""
    release_notes: str = ""
    published_at: str = ""
    source_url: str = ""
    schema_version: int = SCHEMA_VERSION
    source_path: str = ""

    @property
    def has_update(self) -> bool:
        """True when a strictly-newer version is published on this channel."""
        return compare_versions(self.latest_version, self.current_version) > 0

    @property
    def up_to_date(self) -> bool:
        return compare_versions(self.latest_version, self.current_version) == 0


def parse_version(text: str) -> tuple[int, ...]:
    """Parse a loose version string into a comparable tuple.

    Tolerates a leading ``v``/``V`` and trailing qualifiers
    (``0.2.0-beta.1`` -> ``(0, 2, 0)``), and pads short versions with zeros
    (``1.0`` -> ``(1, 0, 0)``).  Raises :class:`UpdateError` when no numeric
    prefix exists.
    """
    if not text or not text.strip():
        raise UpdateError("empty version string")
    match = _SAFE_VERSION_RE.match(text.strip())
    if not match:
        raise UpdateError(f"unparseable version {text!r}")
    tail = text.strip()[match.end() :]
    if tail.startswith("."):
        # a dangling numeric segment such as "1.2.x" is not a valid version
        raise UpdateError(f"unparseable version {text!r}")
    parts = tuple(int(g) for g in match.groups() if g is not None)
    return parts


def compare_versions(a: str, b: str) -> int:
    """Return -1/0/1 for a<b / a==b / a>b (numeric, per-component)."""
    pa, pb = parse_version(a), parse_version(b)
    length = max(len(pa), len(pb))
    pa = pa + (0,) * (length - len(pa))
    pb = pb + (0,) * (length - len(pb))
    for x, y in zip(pa, pb):
        if x < y:
            return -1
        if x > y:
            return 1
    return 0


def default_manifest_path(config_dir: Path) -> Path:
    """The conventional location of a local manifest inside the config dir."""
    return Path(config_dir) / DEFAULT_MANIFEST_NAME


def load_manifest(path: Path | str) -> dict[str, Any]:
    """Read and validate a manifest file.

    Raises :class:`UpdateError` for missing/unreadable files, invalid JSON, an
    unsupported ``schemaVersion``, or an ``app`` that does not match
    :data:`DEFAULT_APP`.
    """
    p = Path(path)
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise UpdateError(f"manifest not found: {p}") from exc
    except OSError as exc:
        raise UpdateError(f"cannot read manifest {p}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpdateError(f"invalid JSON in {p}: {exc}") from exc
    return validate_manifest(data, source_path=str(p))


def validate_manifest(data: Any, source_path: str = "") -> dict[str, Any]:
    """Validate an already-parsed manifest mapping (see :func:`load_manifest`)."""
    if not isinstance(data, dict):
        raise UpdateError("manifest root must be a JSON object")
    schema = data.get("schemaVersion", SCHEMA_VERSION)
    if int(schema) != SCHEMA_VERSION:
        raise UpdateError(f"unsupported schemaVersion {schema!r} (expected {SCHEMA_VERSION})")
    app = data.get("app")
    if app != DEFAULT_APP:
        raise UpdateError(f"manifest is for {app!r}, not for {DEFAULT_APP!r}")
    channels = data.get("channels")
    if not isinstance(channels, dict) or not channels:
        raise UpdateError("manifest has no channels object")
    for name in CHANNELS:
        entry = channels.get(name)
        if entry is not None and not isinstance(entry, dict):
            raise UpdateError(f"channel {name!r} must be an object")
        if entry is not None and "version" not in entry:
            raise UpdateError(f"channel {name!r} has no version")
    return data


def check_update(
    current_version: str,
    manifest: dict[str, Any],
    channel: Literal["stable", "candidate"] = DEFAULT_CHANNEL,
) -> UpdateInfo:
    """Decide, from a validated manifest, whether an update exists.

    Falls back to ``stable`` when the requested ``candidate`` channel is not
    published, mirroring the C++ build's channel fallback.  Raises
    :class:`UpdateError` if the channel resolves to nothing.
    """
    data = validate_manifest(manifest)
    channels = data["channels"]
    entry = channels.get(channel) or channels.get(DEFAULT_CHANNEL)
    if entry is None:
        raise UpdateError(f"no release published for channel {channel!r}")
    resolved_channel = channel if channel in channels else DEFAULT_CHANNEL
    return UpdateInfo(
        channel=resolved_channel,
        current_version=current_version,
        latest_version=str(entry["version"]),
        download_url=str(entry.get("downloadUrl", "")),
        release_notes=str(entry.get("releaseNotes", "")),
        published_at=str(entry.get("publishedAt", "")),
        source_url=str(entry.get("sourceUrl", "")),
        schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        source_path=str(data.get("_source_path", "")),
    )


def format_report(info: UpdateInfo) -> str:
    """Human-readable summary of an update check (for CLI / status bar)."""
    lines = [f"{DEFAULT_APP} {info.current_version} on channel {info.channel!r}"]
    if info.has_update:
        lines.append(f"Update available: {info.latest_version}")
        if info.download_url:
            lines.append(f"Download: {info.download_url}")
        if info.release_notes:
            lines.append(f"Notes: {info.release_notes}")
    elif info.up_to_date:
        lines.append("Up to date.")
    else:
        lines.append(f"Current version {info.current_version} is newer than {info.latest_version}.")
    if info.source_url:
        lines.append(f"Source: {info.source_url}")
    return "\n".join(lines)


def fetch_manifest(url: str, timeout_s: float = 8.0) -> dict[str, Any]:
    """Fetch and validate a manifest over HTTP(S) or ``file://``.

    Offline-friendly: never called implicitly; the caller opts in (e.g. via an
    ``NPP_UPDATE_URL`` environment variable).  ``file://`` works too, which lets
    tests exercise the fetch path without any network.
    """
    try:
        with urlopen(url, timeout=timeout_s) as response:  # noqa: S310 - URL is trusted
            raw = response.read().decode("utf-8")
    except OSError as exc:
        raise UpdateError(f"cannot fetch manifest {url}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpdateError(f"invalid JSON fetched from {url}: {exc}") from exc
    return validate_manifest(data, source_path=url)


def check_update_cli(
    current_version: str,
    channel: Literal["stable", "candidate"] = DEFAULT_CHANNEL,
    manifest_path: Path | str | None = None,
    *,
    url: str = "",
    timeout_s: float = 8.0,
) -> tuple[int, str]:
    """Run a check and return ``(exit_code, report)``.

    Exit codes: 0 up-to-date / 1 update available / 2 error.  Prefers a local
    ``manifest_path``; falls back to fetching ``url`` only when a path is not
    given and ``url`` is non-empty.
    """
    try:
        if manifest_path is not None:
            manifest = load_manifest(manifest_path)
        elif url:
            manifest = fetch_manifest(url, timeout_s=timeout_s)
        else:
            raise UpdateError("no manifest path or update URL configured")
        info = check_update(current_version, manifest, channel)
    except UpdateError as exc:
        return EXIT_ERROR, f"Update check failed: {exc}"
    report = format_report(info)
    return (EXIT_UPDATE_AVAILABLE if info.has_update else EXIT_OK), report
