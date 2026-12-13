# this_file: tests/test_migrate_credentials.py
"""Exercise confirmed imports against private state and a simulated keyring."""

import json
import os
from unittest.mock import Mock, patch

import keyring
import pytest

from clitwy.cli import main
from clitwy.core import procs
from clitwy.core.fsutil import atomic
from clitwy.core.models import RunResult, SecretRef
from clitwy.credentials import available_keys
from clitwy.secrets import profiles
from clitwy.secrets.store import KeyringStore
from clitwy.services.migrate_service import migrate
from clitwy.services.run_service import run

KEY = "OCTEN_API_KEY"
REF = SecretRef(path=f"clitwy/mcp:octen/default/{KEY}")


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv(KEY, raising=False)
    monkeypatch.delenv("CLITW_DOTENV", raising=False)
    monkeypatch.delenv("CLITWY_DOTENV", raising=False)
    monkeypatch.setattr(keyring, "get_keyring", lambda: pytest.fail("unexpected keyring access"))
    path = tmp_path / "credentials.json"
    atomic(path, json.dumps({KEY: "legacy-value", "MAGNIFIC_API_KEY": "other-value", "unknown": "retained"}))
    return path


@pytest.fixture
def backend(monkeypatch):
    data = {}
    backend = Mock(priority=1)
    backend.get_password.side_effect = lambda s, k: data.get((s, k))
    backend.set_password.side_effect = lambda s, k, v: data.update({(s, k): v})
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    return backend


def test_only_confirm_accesses_keyring(legacy, capsys):
    before = legacy.read_bytes()
    for args in (["--confirm", "--dry-run"], [], ["--auto"]):
        assert main(["migrate", *args]) == 0
    assert main(["migrate", "--auto", "--confirm"]) != 0
    assert "legacy-value" not in str(capsys.readouterr())
    assert legacy.read_bytes() == before
    assert not (legacy.parent / "profiles.json").exists()


def test_confirm_preserves_source_and_resolves_in_provider(legacy, backend, monkeypatch, capsys):
    before = legacy.read_bytes()
    original = available_keys()[KEY]
    assert main(["--json", "migrate", "--confirm"]) == 0
    output = capsys.readouterr()
    assert "legacy-value" not in str(output)
    assert REF.path in json.loads(output.out)["imported"]
    assert legacy.read_bytes() == before
    assert not migrate(confirm=True)["imported"]
    assert backend.set_password.call_count == 2
    assert profiles.get_env("openapi:magnific")["MAGNIFIC_API_KEY"].path.endswith("/default/MAGNIFIC_API_KEY")
    assert profiles.get_env("mcp:octen") == {KEY: REF}
    assert "legacy-value" not in (legacy.parent / "profiles.json").read_text()
    legacy.rename(legacy.with_suffix(".old"))

    def invoke(argv, *, env, redact, **kwargs):
        assert env[KEY] == original and original in redact
        assert "MAGNIFIC_API_KEY" not in env
        return RunResult(exit_code=0)

    monkeypatch.delenv("MAGNIFIC_API_KEY", raising=False)
    monkeypatch.setattr(procs, "run", invoke)
    assert run("mcp:octen", ["--list"], capture=True).exit_code == 0


def test_existing_profile_and_secret_win(legacy, backend):
    KeyringStore().set(REF, "existing")
    profiles.update_env({"MAGNIFIC_API_KEY": "existing"}, "openapi:magnific")
    assert main(["migrate", "--confirm"]) != 0
    assert KeyringStore().get(REF) == "existing"
    assert profiles.get_env("mcp:octen") == {}
    assert profiles.get_env("openapi:magnific") == {"MAGNIFIC_API_KEY": "existing"}


def test_locked_keyring_does_not_leak_or_remove_source(legacy, backend, capsys):
    backend.set_password.side_effect = RuntimeError("legacy-value")
    assert main(["migrate", "--confirm"]) != 0
    assert "legacy-value" not in str(capsys.readouterr())
    assert available_keys()[KEY] == "legacy-value"
    assert not (legacy.parent / "profiles.json").exists()


def test_unknown_keys_are_retained_without_opening_keyring(legacy):
    atomic(legacy, '{"UNREVIEWED":"private"}')
    assert not migrate(confirm=True)["imported"]
    assert legacy.read_text() == '{"UNREVIEWED":"private"}'
    assert not (legacy.parent / "profiles.json").exists()


def test_malformed_source_fails_without_exposing_values(legacy, capsys):
    atomic(legacy, '{"unknown":["legacy-value"]}')
    assert main(["migrate", "--confirm"]) != 0
    assert "legacy-value" not in str(capsys.readouterr())
    assert legacy.read_text() == '{"unknown":["legacy-value"]}'


@pytest.mark.parametrize("variable", ["CLITW_DOTENV", "CLITWY_DOTENV"])
def test_selected_dotenv_still_overrides_migrated_secret(legacy, backend, monkeypatch, variable):
    dotenv = legacy.parent / "selected.env"
    dotenv.write_text("PREFERRED=preferred\nOCTEN_API_KEY=${PREFERRED}\n")
    monkeypatch.setenv(variable, str(dotenv))
    monkeypatch.delenv("PREFERRED", raising=False)
    seen = []

    def invoke(argv, *, env, **kwargs):
        with patch.dict(os.environ, env, clear=True):
            seen.append(available_keys()[KEY])
        return RunResult(exit_code=0)

    monkeypatch.setattr(procs, "run", invoke)
    assert run("mcp:octen", ["--list"], capture=True).exit_code == 0
    assert REF.path in migrate(confirm=True)["imported"]
    assert run("mcp:octen", ["--list"], capture=True).exit_code == 0
    monkeypatch.setenv(KEY, "exported")
    assert run("mcp:octen", ["--list"], capture=True).exit_code == 0
    assert seen == ["preferred", "preferred", "exported"]
    assert KeyringStore().get(REF) == "legacy-value"


def test_probe_only_credentials_are_not_attached_to_tenant_endpoints(legacy):
    from clitwy.credentials import binding_variables, bundled_variables
    from clitwy.migrate.credentials import _bindings
    from clitwy.openapi._catalog import providers

    excluded = bundled_variables() - set().union(*_bindings().values())
    tenant_probes = set().union(
        *(binding_variables(probe.auth) for tool, probe in providers().values() if not tool.base)
    )
    assert excluded == tenant_probes
    atomic(legacy, json.dumps(dict.fromkeys(excluded, "private")))
    assert not migrate(confirm=True)["imported"]
    assert set(available_keys()) >= excluded


@pytest.mark.parametrize("data", [[], {"mcx-test": None}, {"mcx-test": {"clitw_mcp": "malformed"}}])
def test_bad_registry_stops_before_publishing_or_importing(legacy, data, capsys):
    atomic(legacy.parent / "registry/baked.json", json.dumps(data))
    assert main(["migrate", "--confirm"]) != 0
    assert "registry" in capsys.readouterr().err
    assert not (legacy.parent / "test-bin").exists()
    assert not (legacy.parent / ".migrated-3").exists()


@pytest.mark.parametrize("row", [None, [], {"tw-doctor": None}])
def test_bad_shim_receipt_stops_before_publishing_or_importing(legacy, row, capsys):
    public = (legacy.parent / "test-bin").resolve()
    ledger = legacy.parent / "registry/shim-exports.json"
    original = json.dumps({str(public): row})
    atomic(ledger, original)
    assert main(["migrate", "--confirm"]) != 0
    assert "shim" in capsys.readouterr().err
    assert not public.exists()
    assert ledger.read_text() == original
    assert not (legacy.parent / ".migrated-3").exists()
