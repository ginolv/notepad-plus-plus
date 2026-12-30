"""Packaging manifest consistency tests (M9 / cross-platform CI).

A lightweight gate that keeps the distribution surface coherent without a
third-party YAML dependency: it asserts that every artifact the CI workflows
and Makefile reference actually exists, and that key fields stay in sync
(app name, icon, Exec, desktop entry, spec data location).
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BT = ROOT / "build_tools"
GH = ROOT / ".github" / "workflows"
APP = "notepad-plus-plus"
EXE = "npp"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _contains(path: Path, needles: list[str]) -> None:
    text = _read(path)
    for needle in needles:
        assert needle in text, f"{path}: missing {needle!r}"


# ------------------------------------------------------------- file layout

@pytest.mark.parametrize(
    "rel",
    [
        f"{EXE}.spec",
        f"{EXE}.desktop",
        "icon/npp.svg",
        "icon/npp-256.png",
        "icon/npp-128.png",
        "icon/npp-64.png",
        "common/common.sh",
        "linux/build-deb.sh",
        "linux/build-rpm.sh",
        "linux/build-appimage.sh",
        "linux/install-desktop.sh",
        "linux/uninstall-desktop.sh",
        "darwin/build-dmg.sh",
        "windows/build-msi.ps1",
        "tools/make_icons.py",
        "tools/run_pyinstaller.py",
    ],
)
def test_build_tools_artifacts_exist(rel):
    assert (BT / rel).is_file(), f"missing build_tools/{rel}"


@pytest.mark.parametrize(
    "rel",
    [
        "ci.yml",
        "release.yml",
    ],
)
def test_ci_workflows_exist(rel):
    assert (GH / rel).is_file(), f"missing .github/workflows/{rel}"


# ------------------------------------------------------------- consistency

def test_desktop_entry_fields():
    desktop = _read(BT / f"{EXE}.desktop")
    assert f"Exec={EXE} %F" in desktop
    assert "Icon=npp" in desktop
    assert "Notepad++" in desktop


def test_spec_bundles_resources_and_qsci():
    spec = _read(BT / f"{EXE}.spec")
    assert "npp_resources" in spec
    assert "PyQt6.Qsci" in spec
    assert "npp-256.png" in spec


def test_makefile_targets():
    makefile = _read(ROOT / "Makefile")
    for target in [
        "release",
        "release-deb",
        "release-rpm",
        "release-appimage",
        "release-dmg",
        "release-msi",
        "desktop-install",
        "desktop-uninstall",
        "check-update",
        "icons",
        "clean",
    ]:
        assert f"\n{target}:" in makefile or f"{target}:" in makefile, f"Makefile lacks target {target}"


def test_common_sh_helpers():
    common = _read(BT / "common" / "common.sh")
    for helper in ["npp_python", "npp_version", "npp_require_dist", "npp_require_cmd"]:
        assert helper in common


def test_ci_workflow_key_markers():
    ci = _read(GH / "ci.yml")
    assert "actions/setup-python@v5" in ci
    assert "QT_QPA_PLATFORM" in ci
    assert "pytest tests/" in ci
    assert "ubuntu-latest" in ci and "windows-latest" in ci and "macos-latest" in ci
    assert "3.14" in ci  # baseline python


def test_release_workflow_key_markers():
    rel = _read(GH / "release.yml")
    assert "actions/upload-artifact@v4" in rel
    for marker in [
        "release-deb",
        "release-rpm",
        "release-appimage",
        "release-dmg",
        "build-msi.ps1",
        "tar -C dist",
        "Compress-Archive",
        "gh release create",
    ]:
        assert marker in rel, f"release.yml: missing {marker!r}"


def test_release_workflow_covers_three_platforms():
    rel = _read(GH / "release.yml")
    for os in ["ubuntu-latest", "macos-latest", "windows-latest"]:
        assert os in rel


def test_packaging_scripts_are_lf():
    """Packaging shell scripts must not carry CRLF (they are POSIX shells)."""
    for script in [
        "common/common.sh",
        "linux/build-deb.sh",
        "linux/build-rpm.sh",
        "linux/build-appimage.sh",
        "linux/install-desktop.sh",
        "linux/uninstall-desktop.sh",
        "darwin/build-dmg.sh",
    ]:
        text = _read(BT / script)
        assert "\r" not in text, f"{script} contains CRLF"


# ------------------------------------------------------------- YAML gates

try:
    import yaml  # type: ignore
except ImportError:  # PyYAML is not a hard dependency of the dev extra
    yaml = None  # type: ignore[assignment]


@pytest.mark.skipif(yaml is None, reason="PyYAML not installed")
def test_ci_workflow_yaml_parses():
    data = yaml.safe_load(_read(GH / "ci.yml"))
    jobs = data["jobs"]
    assert "test" in jobs
    matrix = jobs["test"]["strategy"]["matrix"]["include"]
    assert len(matrix) >= 6
    assert {item["os"] for item in matrix} >= {"ubuntu-latest", "windows-latest", "macos-latest"}


@pytest.mark.skipif(yaml is None, reason="PyYAML not installed")
def test_release_workflow_yaml_parses():
    data = yaml.safe_load(_read(GH / "release.yml"))
    jobs = data["jobs"]
    assert set(jobs) == {"package", "release"}
    assert jobs["release"]["needs"] == "package"
    matrix = jobs["package"]["strategy"]["matrix"]["include"]
    assert {item["os"] for item in matrix} == {
        "ubuntu-latest",
        "macos-latest",
        "windows-latest",
    }
    # A bare & at the start of a run: value is a YAML anchor, which would
    # silently swallow the PowerShell call operator (& 'script.ps1').  Assert
    # the bare anchor form is gone and the quoted invocation is present.
    text = _read(GH / "release.yml")
    assert 'run: & "' not in text
    assert "run: '& \"$env:GITHUB_WORKSPACE\\build_tools\\windows\\build-msi.ps1\"'" in text
