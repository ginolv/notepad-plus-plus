"""POSIX platform service implementations (Linux / macOS).

Mirrors `notepad-plus-plus-linux/platform/linux/`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .interfaces import (
    Diagnostic,
    IDiagnosticsService,
    IExtensionService,
    ILspClientService,
    IScalingService,
    IThemeService,
    ListDirectoryOptions,
    NppError,
    PathScope,
    PlatformServices,
    ProcessResult,
    WriteFileOptions,
)


def _home() -> Path:
    return Path(os.path.expanduser("~"))


class PosixPathService:
    """XDG-style path resolution (Linux) / Library-style (macOS)."""

    def __init__(self, app_name: str = "notepad-plus-plus") -> None:
        self._app_name = app_name

    def get_path(self, scope: PathScope) -> Path:
        # Test / portable override: point CONFIG scope at an explicit directory.
        override = os.environ.get("NPP_CONFIG_DIR")
        if scope == PathScope.CONFIG and override:
            return Path(override)
        if sys.platform == "darwin":
            base = _home() / "Library" / "Application Support"
            mapping = {
                PathScope.HOME: _home(),
                PathScope.CONFIG: base / "Preferences",
                PathScope.DATA: base,
                PathScope.CACHE: _home() / "Library" / "Caches",
                PathScope.STATE: base,
                PathScope.TEMP: Path(tempfile.gettempdir()),
            }
        else:
            xdg_config = os.environ.get("XDG_CONFIG_HOME", str(_home() / ".config"))
            xdg_data = os.environ.get("XDG_DATA_HOME", str(_home() / ".local" / "share"))
            xdg_cache = os.environ.get("XDG_CACHE_HOME", str(_home() / ".cache"))
            mapping = {
                PathScope.HOME: _home(),
                PathScope.CONFIG: Path(xdg_config),
                PathScope.DATA: Path(xdg_data),
                PathScope.CACHE: Path(xdg_cache),
                PathScope.STATE: Path(xdg_data),
                PathScope.TEMP: Path(tempfile.gettempdir()),
            }
        return mapping[scope]

    def get_app_path(self, scope: PathScope, app_name: str) -> Path:
        return self.get_path(scope) / app_name

    def normalize(self, path: str | Path) -> Path:
        return Path(os.path.normpath(str(path)))

    def expand_user(self, path: str | Path) -> Path:
        return Path(os.path.expanduser(str(path)))


class PosixFileSystemService:
    """Byte-level file I/O with atomic writes."""

    def exists(self, path: str | Path) -> bool:
        return os.path.exists(str(path))

    def is_directory(self, path: str | Path) -> bool:
        return os.path.isdir(str(path))

    def read_text_file(self, path: str | Path) -> bytes:
        try:
            return Path(path).read_bytes()
        except OSError as exc:  # pragma: no cover
            raise NppError(f"read failed: {path}: {exc}") from exc

    def write_text_file(
        self, path: str | Path, content: bytes, options: WriteFileOptions | None = None
    ) -> None:
        options = options or WriteFileOptions()
        target = Path(path)
        if options.create_parent_dirs:
            target.parent.mkdir(parents=True, exist_ok=True)
        if not options.atomic:
            target.write_bytes(content)
            return
        tmp = target.with_name(f".{target.name}.tmp{os.getpid()}")
        try:
            tmp.write_bytes(content)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def create_directories(self, path: str | Path) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)

    def remove_file(self, path: str | Path) -> None:
        Path(path).unlink(missing_ok=True)

    def rename_replace(self, src: str | Path, dst: str | Path) -> None:
        os.replace(str(src), str(dst))

    def list_directory(
        self, path: str | Path, options: ListDirectoryOptions | None = None
    ) -> list[Path]:
        options = options or ListDirectoryOptions()
        root = Path(path)
        if options.recursive:
            results = [p for p in root.rglob("*") if options.include_directories or p.is_file()]
        else:
            results = list(root.iterdir())
        return sorted(results)


class PosixProcessService:
    """subprocess runner with optional stdin and timeout."""

    def run(
        self,
        command: str,
        args: list[str] | tuple[str, ...] = (),
        cwd: str | Path | None = None,
        stdin: str | bytes | None = None,
        timeout_ms: int = 15000,
    ) -> ProcessResult:
        argv = [command, *[str(a) for a in args]]
        try:
            proc = subprocess.run(
                argv,
                input=stdin.encode() if isinstance(stdin, str) else stdin,
                capture_output=True,
                text=True,
                cwd=str(cwd) if cwd else None,
                timeout=timeout_ms / 1000.0,
            )
        except subprocess.TimeoutExpired:
            return ProcessResult(exit_code=-1, stdout="", stderr="timed out")
        except FileNotFoundError:
            return ProcessResult(exit_code=-1, stdout="", stderr=f"not found: {command}")
        return ProcessResult(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)

    def which(self, command: str) -> Path | None:
        found = shutil.which(command)
        return Path(found) if found else None

    def is_available(self, command: str) -> bool:
        return shutil.which(command) is not None


class PosixClipboardService:
    """Clipboard via QApplication (imported lazily to stay headless-safe)."""

    def _clipboard(self):
        from npp.qt import QApplication

        app = QApplication.instance()
        if app is None:  # pragma: no cover
            raise NppError("QApplication is not running")
        return app.clipboard()

    def set_text(self, text: str) -> None:
        self._clipboard().setText(text)

    def get_text(self) -> str:
        return self._clipboard().text()

    def has_text(self) -> bool:
        return bool(self.get_text())


class PosixDiagnosticsService:
    """Log file + headless detection."""

    def __init__(self, path_service: PosixPathService) -> None:
        self._path = path_service

    def app_root(self) -> Path:
        return self._path.get_app_path(PathScope.DATA, "notepad-plus-plus")

    def log_file(self) -> Path:
        return self.app_root() / "logs" / "npp.log"

    def config_dir(self) -> Path:
        return self._path.get_app_path(PathScope.CONFIG, "notepad-plus-plus")

    def is_headless(self) -> bool:
        return bool(os.environ.get("NPP_HEADLESS"))


class PosixScalingService:
    """Reports device pixel ratio from the running QApplication."""

    def device_pixel_ratio(self) -> float:
        from npp.qt import QApplication

        app = QApplication.instance()
        return app.devicePixelRatio() if app else 1.0

    def font_dpi(self) -> float:
        from npp.qt import QGuiApplication

        return QGuiApplication.primaryScreen().logicalDotsPerInch() if QGuiApplication.primaryScreen() else 96.0


class PosixThemeService:
    """Loads/saves theme JSON at the conventional path."""

    def __init__(self, path_service: PosixPathService, fs: PosixFileSystemService) -> None:
        self._path = path_service
        self._fs = fs

    def theme_path(self) -> Path:
        return self._path.get_app_path(PathScope.CONFIG, "notepad-plus-plus") / "theme.json"

    def load_theme(self) -> dict:
        import json

        p = self.theme_path()
        if not p.exists():
            return {}
        try:
            return json.loads(self._fs.read_text_file(p).decode("utf-8"))
        except (ValueError, OSError):
            return {}

    def save_theme(self, theme: dict) -> None:
        import json

        payload = json.dumps(theme, ensure_ascii=False, indent=2).encode("utf-8")
        self._fs.write_text_file(self.theme_path(), payload)


class PosixLspClientService:
    """Placeholder LSP host (implemented in M4)."""

    def start(self, name: str, command: str, args: list[str] | tuple[str, ...] = ()) -> int:
        return 0

    def stop(self, session_id: int) -> None:
        return None

    def request(self, session_id: int, method: str, params: dict, timeout_ms: int = 5000) -> dict:
        return {}


class PosixExtensionService:
    """Placeholder extension host (implemented in M5)."""

    def discover(self) -> list[dict]:
        return []

    def load(self, manifest_path: str | Path) -> dict:
        return {}


def create_services(app_name: str = "notepad-plus-plus") -> PlatformServices:
    """Build the concrete POSIX service bundle."""
    path = PosixPathService(app_name)
    fs = PosixFileSystemService()
    process = PosixProcessService()
    return PlatformServices(
        path=path,
        filesystem=fs,
        process=process,
        clipboard=PosixClipboardService(),
        diagnostics=PosixDiagnosticsService(path),
        scaling=PosixScalingService(),
        theme=PosixThemeService(path, fs),
        lsp=PosixLspClientService(),
        extensions=PosixExtensionService(),
    )
