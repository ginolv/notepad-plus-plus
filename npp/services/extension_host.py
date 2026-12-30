"""Extension host (services).

Python-plugin replacement for the C++ dynamic-library plugin system (D8):
an extension is a **directory** holding an ``extension.json`` manifest plus the
Python entry-point module named by the manifest. The host discovers installed
extensions, enables/disables them, checks the permissions an extension asks
for, and loads the entry point through ``importlib``.

The install layout is

    <extensions_dir>/<extension-id>/extension.json
    <extensions_dir>/<extension-id>/<entrypoint.py>
"""
from __future__ import annotations

import enum
import importlib.util
import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_NAME = "extension.json"
STATE_FILE = "extensions-state.json"
MARKETPLACE_FILE = "marketplace.json"


class ExtensionError(RuntimeError):
    """Raised when a manifest is invalid or an extension cannot be loaded."""


class ExtensionType(enum.Enum):
    LANGUAGE_PACK = "language-pack"
    COMMAND_PLUGIN = "command-plugin"
    TOOL_INTEGRATION = "tool-integration"


class PermissionGrantMode(enum.Enum):
    DENIED = "denied"
    ALLOW_ONCE = "once"
    ALLOW_SESSION = "session"
    ALLOW_ALWAYS = "always"


#: default execution budget for an extension entry point (milliseconds).
DEFAULT_BUDGET_MS = 2500


@dataclass(frozen=True)
class FormatterContribution:
    """A formatter the extension provides, per language."""

    languages: tuple[str, ...] = ()
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExtensionManifest:
    """Parsed ``extension.json``."""

    id: str
    name: str
    version: str = "0.0.0"
    type: str = ExtensionType.COMMAND_PLUGIN.value
    api_version: str = "1"
    description: str = ""
    author: str = ""
    homepage: str = ""
    entrypoint: str = ""
    permissions: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    formatters: tuple[FormatterContribution, ...] = ()
    schema_version: int = 1

    @classmethod
    def from_dict(cls, data: dict) -> "ExtensionManifest":
        """Build a manifest from a raw dict, raising ``ExtensionError`` when invalid."""
        for key in ("id", "name"):
            if not str(data.get(key) or "").strip():
                raise ExtensionError(f"manifest missing required field '{key}'")
        formatters = tuple(
            FormatterContribution(
                languages=tuple(str(x) for x in (f.get("languages") or [])),
                args=tuple(str(x) for x in (f.get("args") or [])),
            )
            for f in (data.get("formatters") or [])
        )
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            version=str(data.get("version") or "0.0.0"),
            type=str(data.get("type") or ExtensionType.COMMAND_PLUGIN.value),
            api_version=str(data.get("apiVersion") or data.get("api_version") or "1"),
            description=str(data.get("description") or ""),
            author=str(data.get("author") or ""),
            homepage=str(data.get("homepage") or ""),
            entrypoint=str(data.get("entrypoint") or ""),
            permissions=tuple(str(p) for p in (data.get("permissions") or [])),
            categories=tuple(str(c) for c in (data.get("categories") or [])),
            formatters=formatters,
            schema_version=int(data.get("schemaVersion") or data.get("schema_version") or 1),
        )


@dataclass
class InstalledExtension:
    """An extension discovered on disk plus its runtime state."""

    manifest: ExtensionManifest
    install_path: str
    enabled: bool = True


def load_manifest(directory: str | Path) -> ExtensionManifest:
    """Read ``extension.json`` from ``directory``."""
    path = Path(directory) / MANIFEST_NAME
    if not path.is_file():
        raise ExtensionError(f"no {MANIFEST_NAME} in {directory}")
    try:
        data = json.loads(path.read_text())
    except (ValueError, OSError) as exc:
        raise ExtensionError(f"invalid {MANIFEST_NAME}: {exc}") from exc
    if not isinstance(data, dict):
        raise ExtensionError("manifest must be a JSON object")
    return ExtensionManifest.from_dict(data)


def discover(extensions_dir: str | Path) -> list[InstalledExtension]:
    """Find installed extensions under ``extensions_dir`` (skips broken ones)."""
    root = Path(extensions_dir)
    found: list[InstalledExtension] = []
    if not root.is_dir():
        return found
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        try:
            manifest = load_manifest(child)
        except ExtensionError:
            continue  # skip unreadable extensions rather than failing discovery
        found.append(InstalledExtension(manifest=manifest, install_path=str(child)))
    return found


def load_marketplace_index(path: str | Path) -> list[dict]:
    """Read a marketplace index JSON file (list of manifest dicts)."""
    try:
        data = json.loads(Path(path).read_text())
    except (ValueError, OSError, FileNotFoundError):
        return []
    return data if isinstance(data, list) else []


def search_marketplace(entries: list[dict], query: str) -> list[dict]:
    """Case-insensitive substring search over id/name/description."""
    needle = (query or "").strip().lower()
    if not needle:
        return list(entries)
    out = []
    for entry in entries:
        hay = " ".join(
            str(entry.get(k, ""))
            for k in ("id", "name", "description", "author")
        ).lower()
        if needle in hay:
            out.append(entry)
    return out


class ExtensionHost:
    """Stateful host: discovery + enable/disable + permissions + entry loading."""

    def __init__(
        self,
        extensions_dir: str | Path,
        prompt=None,
        budget_ms: int = DEFAULT_BUDGET_MS,
        safe_mode: bool = False,
    ) -> None:
        self._dir = Path(extensions_dir)
        self._prompt = prompt  # callback(request: dict) -> PermissionGrantMode
        self._budget_ms = budget_ms
        self._safe_mode = safe_mode
        self._grants: dict[str, dict[str, str]] = {}  # extension_id -> {perm: mode}
        self._enabled: dict[str, bool] = {}
        self._disabled_permissions: set[str] = set()
        self._loaded: dict[str, object] = {}
        #: extension_id -> error message, for crash/safe-mode recovery (M7).
        self._failed: dict[str, str] = {}

    # -- discovery / state --------------------------------------------------
    def installed(self) -> list[InstalledExtension]:
        result: list[InstalledExtension] = []
        for item in discover(self._dir):
            item.enabled = (
                not self._safe_mode
                and self._enabled.get(item.manifest.id, True)
                and item.manifest.id not in self._failed
            )
            result.append(item)
        return result

    def install_from_directory(self, source: str | Path) -> str:
        """Copy ``source`` (a directory with ``extension.json``) into the host."""
        src = Path(source)
        if not (src / MANIFEST_NAME).is_file():
            raise ExtensionError(f"no {MANIFEST_NAME} in {source}")
        manifest = load_manifest(src)  # validate before copying
        dest = self._dir / manifest.id
        self._dir.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)
        return manifest.id

    def enable(self, extension_id: str) -> None:
        self._enabled[extension_id] = True

    def disable(self, extension_id: str) -> None:
        self._enabled[extension_id] = False
        self._loaded.pop(extension_id, None)

    def remove(self, extension_id: str) -> bool:
        """Delete an installed extension directory. Returns True when removed."""
        target = self._dir / extension_id
        if not target.is_dir():
            return False
        shutil.rmtree(target)
        self._enabled.pop(extension_id, None)
        self._grants.pop(extension_id, None)
        self._loaded.pop(extension_id, None)
        return True

    # -- M7 recovery --------------------------------------------------------
    def mark_failed(self, extension_id: str, error: str = "") -> None:
        """Record an activation failure and disable the offending extension.

        A broken extension must never block the editor: it is remembered in the
        recovery ledger and re-offered on the next launch.
        """
        self._failed[extension_id] = error or "activation failed"
        self.disable(extension_id)

    def failed_ids(self) -> list[str]:
        """Extensions currently held back by a recorded failure."""
        return list(self._failed)

    def recovery_report(self) -> dict[str, str]:
        """Copy of the failure ledger (extension id -> error message)."""
        return dict(self._failed)

    def clear_failure(self, extension_id: str) -> None:
        """Forget a failure and let the extension be enabled again."""
        self._failed.pop(extension_id, None)

    def recover_failed(self) -> list[str]:
        """Reset the failure ledger. Returns the ids that were recovered."""
        recovered = list(self._failed)
        self._failed.clear()
        return recovered

    # -- permissions --------------------------------------------------------
    def check_permission(self, extension_id: str, permission: str) -> bool:
        """Ask the prompt callback; ``DENIED``/missing prompt means no access."""
        if self._safe_mode:
            return False
        recorded = self._grants.get(extension_id, {}).get(permission)
        if recorded in (PermissionGrantMode.ALLOW_ALWAYS.value,
                        PermissionGrantMode.ALLOW_SESSION.value):
            return True
        if recorded == PermissionGrantMode.DENIED.value:
            return False
        if self._prompt is None:
            return False
        request = {
            "extensionId": extension_id,
            "permission": permission,
        }
        try:
            mode = self._prompt(request)
        except Exception:  # pragma: no cover - defensive
            return False
        if not isinstance(mode, PermissionGrantMode):
            try:
                mode = PermissionGrantMode(mode)
            except ValueError:
                return False
        if mode in (PermissionGrantMode.ALLOW_ALWAYS, PermissionGrantMode.ALLOW_SESSION):
            self._grants.setdefault(extension_id, {})[permission] = mode.value
        return mode != PermissionGrantMode.DENIED

    def reset_permissions(self, extension_id: str) -> None:
        self._grants.pop(extension_id, None)

    # -- entry point --------------------------------------------------------
    def entrypoint_path(self, extension: InstalledExtension) -> Path | None:
        """Resolve the Python entry-point file for ``extension``."""
        name = extension.manifest.entrypoint or "main.py"
        if not name.endswith(".py"):
            name += ".py"
        return Path(extension.install_path) / name

    def activate(self, extension: InstalledExtension, context: object | None = None) -> object:
        """Import the entry point and call its ``activate(context)`` hook.

        Raises ``ExtensionError`` when the module is missing or ``activate``
        is absent. Returns whatever ``activate`` returns (usually an object
        exposing extension points such as commands).
        """
        if extension.manifest.id in self._loaded:
            return self._loaded[extension.manifest.id]
        if not extension.enabled:
            raise ExtensionError(f"extension '{extension.manifest.id}' is disabled")
        path = self.entrypoint_path(extension)
        if path is None or not path.is_file():
            raise ExtensionError(f"entrypoint not found for {extension.manifest.id}")
        spec = importlib.util.spec_from_file_location(
            f"npp_extension_{extension.manifest.id}", path
        )
        if spec is None or spec.loader is None:  # pragma: no cover - defensive
            raise ExtensionError(f"cannot load module spec for {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        hook = getattr(module, "activate", None)
        if hook is None:
            raise ExtensionError(
                f"entrypoint {path.name} has no activate(context) hook"
            )
        result = hook(context)
        self._loaded[extension.manifest.id] = result
        return result

    # -- persistence --------------------------------------------------------
    def state(self) -> dict:
        return {
            "enabled": dict(self._enabled),
            "grants": dict(self._grants),
            "failed": dict(self._failed),
        }

    def save_state(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.state(), ensure_ascii=False, indent=2))

    def restore_state(self, path: str | Path) -> None:
        try:
            data = json.loads(Path(path).read_text())
        except (ValueError, OSError):
            return
        for extension_id, enabled in (data.get("enabled") or {}).items():
            self._enabled[extension_id] = bool(enabled)
        for extension_id, grants in (data.get("grants") or {}).items():
            self._grants[extension_id] = dict(grants)
        for extension_id, error in (data.get("failed") or {}).items():
            self._failed[str(extension_id)] = str(error or "activation failed")
