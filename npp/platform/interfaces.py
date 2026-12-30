"""Platform service interfaces (ports).

Python port of the nine C++ service interfaces under
`notepad-plus-plus-linux/platform/include/`:

    IPathService, IFileSystemService, IProcessService, IClipboardService,
    IDiagnosticsService, IScalingService, IThemeService,
    ILspClientService, IExtensionService

Design note: the C++ side returns `StatusOr<T>`. In Python we use the
idiomatic equivalent -- return values directly and raise :class:`NppError`
on failure. Callers either let it propagate or catch it locally.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable


class NppError(Exception):
    """Base error for platform service failures."""


class PathScope(enum.Enum):
    """Where to place application files (mirrors npp::platform::PathScope)."""

    HOME = 0
    CONFIG = 1
    DATA = 2
    CACHE = 3
    STATE = 4
    TEMP = 5


@dataclass(frozen=True)
class WriteFileOptions:
    atomic: bool = True
    create_parent_dirs: bool = True


@dataclass(frozen=True)
class ListDirectoryOptions:
    recursive: bool = False
    include_directories: bool = False


@dataclass
class ProcessResult:
    exit_code: int
    stdout: str
    stderr: str


@dataclass
class Diagnostic:
    line: int
    col: int
    length: int
    message: str
    severity: str = "warning"  # error | warning | info | hint


@runtime_checkable
class IPathService(Protocol):
    """Resolves application directories per platform convention."""

    def get_path(self, scope: PathScope) -> Path: ...

    def get_app_path(self, scope: PathScope, app_name: str) -> Path: ...

    def normalize(self, path: str | Path) -> Path: ...

    def expand_user(self, path: str | Path) -> Path: ...


@runtime_checkable
class IFileSystemService(Protocol):
    """File I/O with atomic-write support."""

    def exists(self, path: str | Path) -> bool: ...

    def is_directory(self, path: str | Path) -> bool: ...

    def read_text_file(self, path: str | Path) -> bytes: ...

    def write_text_file(
        self, path: str | Path, content: bytes, options: WriteFileOptions | None = None
    ) -> None: ...

    def create_directories(self, path: str | Path) -> None: ...

    def remove_file(self, path: str | Path) -> None: ...

    def rename_replace(self, src: str | Path, dst: str | Path) -> None: ...

    def list_directory(
        self, path: str | Path, options: ListDirectoryOptions | None = None
    ) -> list[Path]: ...


@runtime_checkable
class IProcessService(Protocol):
    """Runs external processes (formatters, LSP, git, debuggers)."""

    def run(
        self,
        command: str,
        args: Sequence[str] = (),
        cwd: str | Path | None = None,
        stdin: str | bytes | None = None,
        timeout_ms: int = 15000,
    ) -> ProcessResult: ...

    def which(self, command: str) -> Path | None: ...

    def is_available(self, command: str) -> bool: ...


@runtime_checkable
class IClipboardService(Protocol):
    """Cross-platform clipboard access."""

    def set_text(self, text: str) -> None: ...

    def get_text(self) -> str: ...

    def has_text(self) -> bool: ...


@runtime_checkable
class IDiagnosticsService(Protocol):
    """Collects and reports runtime diagnostics."""

    def app_root(self) -> Path: ...

    def log_file(self) -> Path: ...

    def config_dir(self) -> Path: ...

    def is_headless(self) -> bool: ...


@runtime_checkable
class IScalingService(Protocol):
    """DPI / logical-dpi scaling information."""

    def device_pixel_ratio(self) -> float: ...

    def font_dpi(self) -> float: ...


@runtime_checkable
class IThemeService(Protocol):
    """Skin resolution: loads and merges theme JSON files."""

    def theme_path(self) -> Path: ...

    def load_theme(self) -> dict: ...

    def save_theme(self, theme: dict) -> None: ...


@runtime_checkable
class ILspClientService(Protocol):
    """LSP client: spawn servers, send requests over stdio JSON-RPC."""

    def start(self, name: str, command: str, args: Sequence[str] = ()) -> int: ...

    def stop(self, session_id: int) -> None: ...

    def request(self, session_id: int, method: str, params: dict, timeout_ms: int = 5000) -> dict: ...


@runtime_checkable
class IExtensionService(Protocol):
    """Extension host: discover, load, and sandbox-load Python plugins."""

    def discover(self) -> list[dict]: ...

    def load(self, manifest_path: str | Path) -> dict: ...


@dataclass
class PlatformServices:
    """Aggregate handle for the active platform's services."""

    path: IPathService
    filesystem: IFileSystemService
    process: IProcessService
    clipboard: IClipboardService
    diagnostics: IDiagnosticsService
    scaling: IScalingService
    theme: IThemeService
    lsp: ILspClientService
    extensions: IExtensionService
