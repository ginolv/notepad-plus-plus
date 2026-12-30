"""Windows service bundle.

Path resolution uses %APPDATA% / %LOCALAPPDATA%. Other services reuse the
POSIX implementations (Python's stdlib handles both platforms uniformly).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from .interfaces import PathScope
from .posix import (
    PosixClipboardService,
    PosixDiagnosticsService,
    PosixExtensionService,
    PosixFileSystemService,
    PosixLspClientService,
    PosixProcessService,
    PosixScalingService,
    PosixThemeService,
    create_services as _create_posix_services,
)


class Win32PathService:
    """%APPDATA%-based path resolution for Windows."""

    def __init__(self, app_name: str = "notepad-plus-plus") -> None:
        self._app_name = app_name

    def get_path(self, scope: PathScope) -> Path:
        # Test / portable override: point CONFIG scope at an explicit directory
        # (mirrors the POSIX implementation so tests are isolated on Windows).
        override = os.environ.get("NPP_CONFIG_DIR")
        if scope == PathScope.CONFIG and override:
            return Path(override)
        appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
        local = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
        mapping = {
            PathScope.HOME: Path.home(),
            PathScope.CONFIG: Path(appdata),
            PathScope.DATA: Path(appdata),
            PathScope.CACHE: Path(local) / "Cache",
            PathScope.STATE: Path(appdata),
            PathScope.TEMP: Path(tempfile.gettempdir()),
        }
        return mapping[scope]

    def get_app_path(self, scope: PathScope, app_name: str) -> Path:
        return self.get_path(scope) / app_name

    def normalize(self, path: str | Path) -> Path:
        return Path(os.path.normpath(str(path)))

    def expand_user(self, path: str | Path) -> Path:
        return Path(os.path.expanduser(str(path)))


def create_services(app_name: str = "notepad-plus-plus"):
    path = Win32PathService(app_name)
    fs = PosixFileSystemService()
    return {
        "path": path,
        "filesystem": fs,
        "process": PosixProcessService(),
        "clipboard": PosixClipboardService(),
        "diagnostics": PosixDiagnosticsService(path),
        "scaling": PosixScalingService(),
        "theme": PosixThemeService(path, fs),
        "lsp": PosixLspClientService(),
        "extensions": PosixExtensionService(),
    }
