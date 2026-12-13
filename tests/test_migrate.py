# this_file: tests/test_migrate.py
"""Upgrade a legacy state directory without contacting any provider."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from clitwy.builders import _outfile
from clitwy.cli import main
from clitwy.core.registry import binding_path, export_path, records, write
from clitwy.paths import provider_path


def test_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    state = tmp_path / "old state"
    public = tmp_path / "user bin"
    monkeypatch.setenv("CLITW_HOME", str(state))
    monkeypatch.setenv("PATH", str(public))
    name = "mcx-archive-wayback-api"
    from clitwy.openapi.install import main as install

    assert install([name]) == 0
    private = provider_path(name)
    old = private.read_bytes().replace(b"CLITWY_HOME", b"CLITW_HOME")
    private.write_bytes(old)
    bindings = records(binding_path("openapi"))
    bindings[name]["wrapper_sha256"] = hashlib.sha256(old).hexdigest()
    write(binding_path("openapi"), bindings)
    public.mkdir()
    dest = _outfile(public, name)
    if os.name != "nt":
        dest.symlink_to(provider_path(name))
        write(export_path("openapi"), {str(public.resolve()): {name: "link"}})
    (state / "credentials.json").write_text('{"KEY":"do-not-print"}')
    write(state / "registry/baked.json", {})
    capsys.readouterr()
    args = ["--json", "migrate", "--bin-dir", str(public)]
    assert main([*args, "--dry-run"]) == 0
    dry = capsys.readouterr().out
    assert "do-not-print" not in dry
    report = json.loads(dry)
    assert report["state"]["credentials"] and report["state"]["baked"]
    assert name in report["changes"]
    if os.name != "nt":
        assert name in report["state"]["path"] and dest.is_symlink()
    assert not _outfile(public, "tw-groups").exists()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["changes"] == report["changes"]
    assert json.loads(subprocess.check_output([dest, "--list", "--json"]))[0]["path"] == "/wayback/available"
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["changes"] == []
    dest.write_bytes(b"edited")
    assert main(args) != 0
    assert dest.read_bytes() == b"edited"


def test_detect_when_legacy_console_scripts_shadow_bins_then_no_execution(tmp_path, monkeypatch):
    from clitwy.services.migrate_service import detect, migrate

    root = tmp_path / "absent"
    monkeypatch.setenv("CLITWY_HOME", str(root))
    monkeypatch.setenv("PATH", str(tmp_path))
    path = _outfile(tmp_path, "mcx-test-mcp")
    path.write_text("#!/usr/bin/python\nfrom clitwy.cli import provider_main\nsys.exit(provider_main())\n")
    path.chmod(0o755)
    assert detect()["console_scripts"] == ["mcx-test-mcp"]
    assert migrate(tmp_path, dry_run=True)["changes"]
    assert not root.exists()


def test_sync_vendor_and_preserve_unmanaged_commands(tmp_path, monkeypatch):
    from clitwy.builders import sync_shims
    from clitwy.core.catalog import load_catalog
    from clitwy.core.paths import default_bin

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    provider = load_catalog(include_user=False)["navidm:bannerbear"]
    sync_shims(provider, "install")
    paths = [_outfile(default_bin(), name) for name in provider.launchers]
    assert all(p.is_file() for p in paths)
    if os.name != "nt":
        assert "clitwy serve bannerbear-mcp " in paths[0].read_text()
        assert "clitwy run bannerbear-cli " in paths[1].read_text()
    paths[0].write_bytes(b"edited")
    sync_shims(provider, "uninstall")
    assert paths[0].read_bytes() == b"edited"
    assert all(not p.exists() for p in paths[1:])


def test_migration_refreshes_owned_shims_when_interpreter_changes(tmp_path, monkeypatch):
    import sys

    from clitwy.builders import sync_shims
    from clitwy.core.catalog import load_catalog
    from clitwy.core.paths import default_bin
    from clitwy.services.migrate_service import migrate

    state = tmp_path / "pinned home"
    monkeypatch.setenv("CLITWY_HOME", str(state))
    public = default_bin()
    provider = load_catalog(include_user=False)["navidm:bannerbear"]
    with monkeypatch.context() as old:
        old.setattr(sys, "executable", str(tmp_path / "missing" / "python"))
        migrate()
        sync_shims(provider, "install")
    alias = _outfile(public, "tw-doctor")
    tool = _outfile(public, "bannerbear-cli")
    before = tool.read_bytes()
    assert "tw-doctor" in migrate(dry_run=True)["changes"]
    assert "tw-doctor" in migrate()["changes"]
    assert not migrate()["changes"]
    sync_shims(provider, "upgrade")
    assert before != tool.read_bytes()
    if os.name != "nt":
        assert str(state) in alias.read_text()
    subprocess.run([alias, "--help"], capture_output=True, check=True, timeout=20)


def test_migration_retains_unbound_exports_and_recognizes_private_bin(tmp_path, monkeypatch):
    from clitwy.core.paths import bin_dir
    from clitwy.core.registry import records
    from clitwy.openapi.install import main as install
    from clitwy.services.migrate_service import migrate

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "private"))
    name = "mcx-archive-wayback-api"
    assert install([name]) == 0
    before = provider_path(name).read_bytes()
    report = migrate(bin_dir())
    assert name not in report["conflicts"]
    assert provider_path(name).read_bytes() == before
    if os.name != "nt":
        assert name not in report["changes"]
    public = tmp_path / "other"
    public.mkdir()
    stale = "mcx-deleted-api"
    stale_path = _outfile(public, stale)
    if os.name != "nt":
        stale_path.symlink_to(provider_path(stale))
        digest = "link"
    else:
        from clitwy.shims import create

        digest = create(stale_path, b"recorded")
    ledger = export_path("openapi")
    write(ledger, {str(public): {stale: digest}})
    for dry_run in (True, False):
        report = migrate(public, dry_run=dry_run)
        assert report["conflicts"] == [stale]
        assert name in report["changes"]
        assert os.path.lexists(stale_path)
        assert records(ledger)[str(public)][stale] == digest


def test_publish_never_replaces_command_created_after_occupancy_check(tmp_path, monkeypatch):
    from clitwy.shims import publish

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "private"))
    dest = _outfile(tmp_path, "tw-doctor")
    original = os.path.lexists

    def raced(path):
        existed = original(path)
        if path == dest and not existed:
            dest.write_bytes(b"foreign")
        return existed

    monkeypatch.setattr(os.path, "lexists", raced)
    with pytest.raises(FileExistsError):
        publish(tmp_path, {"tw-doctor": "alias"})
    assert dest.read_bytes() == b"foreign"
