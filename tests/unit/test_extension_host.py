"""Unit tests for the extension host (services.extension_host)."""
from __future__ import annotations

import json

import pytest

from npp.services.extension_host import (
    ExtensionError,
    ExtensionHost,
    ExtensionManifest,
    PermissionGrantMode,
    discover,
    load_manifest,
    load_marketplace_index,
    search_marketplace,
)


def _write_extension(root, ext_id, entry="main.py", extra=None):
    d = root / ext_id
    d.mkdir(parents=True)
    manifest = {
        "id": ext_id,
        "name": ext_id.replace("_", " ").title(),
        "version": "1.0.0",
        "entrypoint": entry,
        "permissions": ["fs.read"],
    }
    manifest.update(extra or {})
    (d / "extension.json").write_text(json.dumps(manifest))
    if entry:
        (d / entry).write_text("def activate(ctx):\n    return {'id': %r}\n" % ext_id)
    return d


def test_manifest_requires_id_and_name():
    with pytest.raises(ExtensionError):
        ExtensionManifest.from_dict({"name": "x"})
    with pytest.raises(ExtensionError):
        ExtensionManifest.from_dict({"id": "x"})


def test_manifest_defaults():
    m = ExtensionManifest.from_dict({"id": "a", "name": "A"})
    assert m.version == "0.0.0"
    assert m.permissions == ()


def test_load_and_discover(tmp_path):
    _write_extension(tmp_path, "one")
    _write_extension(tmp_path, "two")
    found = discover(tmp_path)
    assert {e.manifest.id for e in found} == {"one", "two"}


def test_discover_skips_broken(tmp_path):
    _write_extension(tmp_path, "ok")
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "extension.json").write_text("{not json")
    found = discover(tmp_path)
    assert [e.manifest.id for e in found] == ["ok"]


def test_marketplace_index_and_search(tmp_path):
    idx = tmp_path / "marketplace.json"
    idx.write_text(json.dumps([
        {"id": "dark-theme", "name": "Dark Theme", "description": "a dark skin"},
        {"id": "git-tools", "name": "Git Tools", "description": "git helpers"},
    ]))
    entries = load_marketplace_index(idx)
    assert len(entries) == 2
    assert search_marketplace(entries, "git")[0]["id"] == "git-tools"
    assert search_marketplace(entries, "") == entries
    assert load_marketplace_index(tmp_path / "missing.json") == []


def test_install_enable_disable_remove(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "extension.json").write_text(json.dumps({
        "id": "myext", "name": "My Ext", "version": "1.0.0", "entrypoint": "main.py",
    }))
    (src / "main.py").write_text("def activate(ctx):\n    return ctx\n")
    host = ExtensionHost(tmp_path / "exts")
    ext_id = host.install_from_directory(src)
    assert ext_id == "myext"
    assert (host._dir / "myext" / "extension.json").is_file()
    host.enable("myext")
    assert host._enabled["myext"] is True
    host.disable("myext")
    assert host._enabled["myext"] is False
    assert host.remove("myext")
    assert not (host._dir / "myext").exists()
    assert not host.remove("myext")


def test_check_permission_prompt(tmp_path):
    _write_extension(tmp_path, "p")
    answers = []

    def prompt(req):
        answers.append(req)
        return PermissionGrantMode.ALLOW_SESSION

    host = ExtensionHost(tmp_path / "exts", prompt=prompt)
    ext = discover(tmp_path)[0]
    assert host.check_permission(ext.manifest.id, "fs.read")
    assert answers[0]["permission"] == "fs.read"
    # session grant is remembered -> no second prompt
    assert host.check_permission(ext.manifest.id, "fs.read")
    assert len(answers) == 1


def test_check_permission_denied_by_default(tmp_path):
    _write_extension(tmp_path, "p")
    host = ExtensionHost(tmp_path / "exts", prompt=None)  # no prompt -> deny
    ext = discover(tmp_path)[0]
    assert host.check_permission(ext.manifest.id, "fs.write") is False


def test_safe_mode_denies_everything(tmp_path):
    _write_extension(tmp_path, "p")
    host = ExtensionHost(
        tmp_path / "exts",
        prompt=lambda req: PermissionGrantMode.ALLOW_ALWAYS,
        safe_mode=True,
    )
    ext = discover(tmp_path)[0]
    assert host.check_permission(ext.manifest.id, "fs.read") is False


def test_activate_loads_entrypoint(tmp_path):
    _write_extension(tmp_path, "plug")
    host = ExtensionHost(tmp_path / "exts")
    ext = discover(tmp_path)[0]
    result = host.activate(ext, context={"app": "npp"})
    assert result == {"id": "plug"}
    # cached on second call
    assert host.activate(ext) is result


def test_activate_requires_hook(tmp_path):
    d = tmp_path / "nohook"
    d.mkdir()
    (d / "extension.json").write_text(json.dumps({"id": "nohook", "name": "N", "entrypoint": "m.py"}))
    (d / "m.py").write_text("x = 1\n")
    host = ExtensionHost(tmp_path / "exts")
    ext = discover(tmp_path)[0]
    with pytest.raises(ExtensionError):
        host.activate(ext)


def test_state_roundtrip(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.enable("a")
    host._grants["a"] = {"fs.read": PermissionGrantMode.ALLOW_ALWAYS.value}
    state_path = tmp_path / "state.json"
    host.save_state(state_path)
    host2 = ExtensionHost(tmp_path / "exts")
    host2.restore_state(state_path)
    assert host2._enabled == {"a": True}
    assert host2._grants["a"]["fs.read"] == PermissionGrantMode.ALLOW_ALWAYS.value


# ---------------------------------------------------------------- M7 recovery

def test_mark_failed_disables_and_records(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.enable("plug")
    host.mark_failed("plug", "boom")
    assert host.failed_ids() == ["plug"]
    assert host.recovery_report()["plug"] == "boom"
    # a failed extension is reported as disabled in installed()
    assert host._enabled["plug"] is False


def test_mark_failed_without_message_defaults(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.mark_failed("plug")
    assert host.recovery_report()["plug"] == "activation failed"


def test_failed_extension_is_held_back_from_installed(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    _write_extension(host._dir, "plug")
    ext = discover(host._dir)[0]
    assert ext.enabled is True
    host.mark_failed("plug", "bad import")
    discovered = host.installed()
    assert discovered[0].enabled is False


def test_clear_and_recover_failed(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.mark_failed("a")
    host.mark_failed("b", "x")
    recovered = host.recover_failed()
    assert sorted(recovered) == ["a", "b"]
    assert host.failed_ids() == []


def test_failure_ledger_persists_across_restart(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.mark_failed("a", "crashed")
    state_path = tmp_path / "state.json"
    host.save_state(state_path)

    host2 = ExtensionHost(tmp_path / "exts")
    host2.restore_state(state_path)
    assert host2.recovery_report() == {"a": "crashed"}
    assert host2.failed_ids() == ["a"]


def test_clear_failure_re_enables(tmp_path):
    host = ExtensionHost(tmp_path / "exts")
    host.mark_failed("a", "x")
    host.clear_failure("a")
    assert host.failed_ids() == []
    assert host._enabled.get("a", True) is False  # still disabled, but not failed
