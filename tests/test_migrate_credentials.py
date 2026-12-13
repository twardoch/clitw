# this_file: tests/test_migrate_credentials.py
"""Exercise confirmed imports against private state and a simulated keyring."""

import json
from unittest.mock import Mock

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
