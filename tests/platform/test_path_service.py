"""Unit tests for the platform path service."""
from __future__ import annotations

from pathlib import Path

from npp.platform.interfaces import PathScope
from npp.platform.posix import PosixPathService


def test_scopes_resolve_to_paths() -> None:
    svc = PosixPathService("notepad-plus-plus")
    for scope in PathScope:
        p = svc.get_path(scope)
        assert isinstance(p, Path)
        assert str(p).strip() != ""


def test_app_path_appends_app_name() -> None:
    svc = PosixPathService()
    base = svc.get_path(PathScope.CONFIG)
    assert svc.get_app_path(PathScope.CONFIG, "myapp") == base / "myapp"


def test_expand_user() -> None:
    svc = PosixPathService()
    p = svc.expand_user("~/foo")
    assert str(p).startswith("/" if svc.get_path(PathScope.HOME) != Path("~") else "")
    assert "~" not in str(p)


def test_normalize_collapses_dotdot() -> None:
    svc = PosixPathService()
    p = svc.normalize("/tmp/a/../b")
    assert p == Path("/tmp/b")
