"""Unit tests for the M9 PyInstaller shared-lib launcher (build_tools.tools)."""
from __future__ import annotations

import sys
from pathlib import Path

import build_tools.tools.run_pyinstaller as lp


def test_venv_site_packages_shape():
    sp = lp._venv_site_packages()
    assert sp.is_absolute()
    assert sp.name == "site-packages"
    assert sp.parent.name.startswith("python")
    assert Path(sys.prefix) in sp.parents


def test_has_shared_lib_current_python_is_bool():
    assert isinstance(lp._has_shared_lib(sys.executable), bool)


def test_candidates_are_absolute_and_unique():
    cands = lp._shared_python_candidates()
    assert cands == list(dict.fromkeys(cands))
    assert all(Path(c).is_absolute() for c in cands)
    # /usr/bin/python3 is present on Debian-like systems
    if Path("/usr/bin/python3").exists():
        assert "/usr/bin/python3" in cands


def test_main_errors_when_no_shared_python(monkeypatch):
    monkeypatch.setattr(lp, "_has_shared_lib", lambda _py: False)
    monkeypatch.setattr(lp, "_shared_python_candidates", lambda: [])
    assert lp.main(["--version"]) == 3


def test_main_uses_current_python_when_shared(monkeypatch, capsys):
    """When the running interpreter already has a shared lib, use it directly."""
    calls = {}

    def fake_run(cmd, cwd, env):
        calls["cmd"] = cmd
        calls["cwd"] = cwd
        calls["env"] = env
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(lp, "_has_shared_lib", lambda _py: True)
    monkeypatch.setattr(lp.subprocess, "run", fake_run)
    assert lp.main(["--clean", "build_tools/x.spec"]) == 0
    assert calls["cmd"][0] == sys.executable
    assert calls["cmd"][1:3] == ["-m", "PyInstaller"]
    assert calls["cmd"][-1] == "build_tools/x.spec"
    assert calls["cwd"] == lp.ROOT
