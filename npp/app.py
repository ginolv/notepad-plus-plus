"""Application entry point (M9: single, robust launcher).

Previously the logic lived in ``run.py`` and ``npp/__main__.py`` imported it
with ``from run import main`` -- which only worked because the project root
happened to be on ``sys.path``.  Freezing (PyInstaller) and installed console
scripts must not depend on the working directory, so the real logic now lives
here and both ``run.py`` and ``npp/__main__.py`` are thin wrappers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from npp.platform.interfaces import PathScope

APP_NAME = "notepad-plus-plus"
ORGANIZATION = "notepad-plus-plus"
DESCRIPTION = (
    "Cross-platform Notepad++ implementation in Python + Qt6 "
    "(PyQt6 + QScintilla)."
)


def version() -> str:
    """The application version, single-sourced from :mod:`npp`."""
    from npp import __version__

    return str(__version__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=APP_NAME, description=DESCRIPTION)
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the version and exit",
    )
    parser.add_argument(
        "--check-update",
        action="store_true",
        help="check for updates and exit (no GUI); prints a report",
    )
    parser.add_argument(
        "--channel",
        choices=("stable", "candidate"),
        default=None,
        help="release channel to check (default: stable)",
    )
    parser.add_argument(
        "--manifest",
        metavar="PATH",
        default=None,
        help="path to a local update manifest (default: config dir)",
    )
    parser.add_argument(
        "--update-url",
        metavar="URL",
        default=None,
        help="URL to fetch a manifest from (used only when --manifest is absent)",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="FILE",
        help="files to open",
    )
    return parser


def application_icon(search_roots: Sequence[Path] = ()) -> Path | None:
    """Locate the bundled application icon, if any.

    Frozen builds (PyInstaller) place data under ``sys._MEIPASS``; source
    checkouts keep it in ``build_tools/icon/``.  Returns the first existing
    candidate or ``None`` so the app still starts without an icon.
    """
    names = ("npp-256.png", "icon.png")
    roots = [Path(p) for p in search_roots]
    for root in roots:
        for name in names:
            candidate = root / name
            if candidate.is_file():
                return candidate
    return None


def _default_icon_roots() -> list[Path]:
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "npp_resources")
    roots.append(Path(__file__).resolve().parent.parent / "build_tools" / "icon")
    return roots


def _set_app_metadata(app) -> None:
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("Notepad++")
    app.setOrganizationName(ORGANIZATION)
    icon = application_icon(_default_icon_roots())
    if icon is not None:
        from npp.qt import QIcon

        app.setWindowIcon(QIcon(str(icon)))


def _run_update_check(argv: list[str], channel: str, manifest: str | None, url: str | None) -> int:
    from npp.core.updater import check_update_cli

    config_dir = Path.home() / ".config" / APP_NAME
    manifest_path = Path(manifest) if manifest else config_dir / "update-manifest.json"
    code, report = check_update_cli(version(), channel, manifest_path, url=url or "")
    print(report)
    return code


def _settings_path(services) -> Path:
    """The editor-settings.json path, resolved through the platform services."""
    return services.path.get_app_path(PathScope.CONFIG, APP_NAME) / "editor-settings.json"


def _route_open_with(
    paths: list[str], services, name: str | None = None
) -> tuple[int | None, object | None]:
    """Decide Open-With single/multi-instance routing.

    Returns ``(exit_code, server)``:

    * ``exit_code`` is ``0`` when the paths were forwarded to a running
      instance and this process should exit without showing a window.
    * ``server`` is the started :class:`~npp.ui.single_instance.SingleInstanceServer`
      when this process became the primary instance (or ``None`` when the
      process should just run normally).
    """
    from npp.core.settings import AppSettings
    from npp.core.single_instance import OPEN_WITH_MULTI, normalize_open_with_mode, socket_name
    from npp.ui.single_instance import SingleInstanceServer, send_paths_to_existing

    settings = AppSettings.load(_settings_path(services))
    if normalize_open_with_mode(settings.open_with_mode) == OPEN_WITH_MULTI:
        # Multiple instances: every launch is independent, no IPC at all.
        return None, None

    name = socket_name(APP_NAME) if name is None else name
    if send_paths_to_existing(name, paths):
        # A sibling is already running and accepted our files -- hand over
        # and exit so only one window exists.
        return 0, None
    server = SingleInstanceServer(name)
    if not server.is_active():
        # Could not bind (unlikely): degrade to a normal, non-forwarding start.
        return None, None
    return None, server


def main(argv: Sequence[str] | None = None) -> int:
    """Run the application.  Returns a process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {version()}")
        return 0
    if args.check_update:
        return _run_update_check(argv, args.channel or "stable", args.manifest, args.update_url)

    from npp.qt import QApplication

    from npp.platform import create_services
    from npp.ui.main_window import MainWindow

    app = QApplication(sys.argv[:1])
    _set_app_metadata(app)

    # Resolve the platform services once so both the Open-With router and the
    # main window share the same config directory.
    services = create_services(APP_NAME)

    exit_code, server = _route_open_with(args.paths, services)
    if exit_code is not None:
        return exit_code

    win = MainWindow(services=services)
    win.attach_single_instance(server)
    for path in args.paths:
        win._open_path(path)
    win.show()

    return app.exec()


if __name__ == "__main__":  # pragma: no cover - exercised via wrappers/tests
    raise SystemExit(main())
