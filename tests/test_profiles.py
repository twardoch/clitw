# this_file: tests/test_profiles.py
"""Only isolated homes and simulated keyrings are used here."""

import os
from unittest.mock import Mock

import keyring
import pytest
from keyring.backends.null import Keyring

from clitwy.core.errors import Unconfigured
from clitwy.core.models import Profile, Provider, SecretRef
from clitwy.secrets import profiles
from clitwy.secrets.store import FileStore, KeyringStore, _warn_fallback
from clitwy.services import profile_service as api

ID = "local:demo"
REF = SecretRef(path=f"clitwy/{ID}/work/DEMO_TOKEN")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path))
    monkeypatch.setattr(keyring, "get_keyring", lambda: pytest.fail("unexpected keyring access"))
    monkeypatch.delenv("DEMO_TOKEN", raising=False)


def test_file_store_private_and_isolated(tmp_path, monkeypatch):
    store = FileStore()
    assert store.get(REF) is None
    store.set(REF, "private")
    assert store.list("clitwy/local:") == [REF]
    assert store.list("clitwy/mcp:") == []
    with pytest.raises(ValueError):
        store.set(REF, "broken\nvalue")
    assert FileStore().get(REF) == "private"
    path = tmp_path / "secrets.json"
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
        with monkeypatch.context() as patch:
            patch.setattr(os, "getuid", lambda: path.stat().st_uid + 1)
            with pytest.raises(ValueError, match="private"):
                store.get(REF)
    store.delete(REF)
    assert store.list("") == []
    if os.name == "posix":
        path.unlink()
        path.symlink_to(tmp_path / "missing")
        with pytest.raises(ValueError):
            store.set(REF, "private")


def test_keyring_and_secret_service(monkeypatch, tmp_path):
    backend = Mock(priority=1)
    data = {}
    backend.get_password.side_effect = lambda s, k: data.get((s, k))
    backend.set_password.side_effect = lambda s, k, v: data.update({(s, k): v})
    backend.delete_password.side_effect = lambda s, k: data.pop((s, k))
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    assert "private" not in api.secret_set(REF, "private").model_dump_json()
    assert api.secret_list().refs == [REF]
    assert api.secret_get(REF).value == "****"
    assert api.secret_get(REF, reveal=True).value == "private"
    assert all(b"private" not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    api.secret_remove(REF)
    assert api.secret_list().refs == []
    assert KeyringStore().get(REF) is None


def test_null_backend_warns_once_and_uses_file(monkeypatch, request):
    _warn_fallback.cache_clear()
    request.addfinalizer(_warn_fallback.cache_clear)
    monkeypatch.setattr(keyring, "get_keyring", Keyring)
    with pytest.warns(RuntimeWarning, match="keyring") as warnings:
        first, second = KeyringStore(), KeyringStore()
    first.set(REF, "private")
    assert second.get(REF) == "private"
    assert len(warnings) == 1
    assert FileStore().get(REF) == "private"


def test_profile_lifecycle_and_masked_dotenv_roundtrip(tmp_path):
    source = tmp_path / "source.env"
    source.write_text("DEMO_NAME='quoted \\' \\\\ ${LITERAL}'\nEMPTY=\n")
    output = tmp_path / "export.env"
    api.profile_add(Profile(provider_id=ID, name="work", oauth_dir="isolated"))
    assert api.profile_use(ID, "work").default == "work"
    assert profiles.get_profile("local:other").name == "default"
    assert api.env_import(source, ID).env == {"DEMO_NAME": "****", "EMPTY": "****"}
    assert "quoted" not in api.profile_show(ID).model_dump_json()
    api.env_export(output, ID)
    assert output.read_text() == source.read_text()
    if os.name == "posix":
        assert output.stat().st_mode & 0o777 == 0o600
    api.profile_copy(ID, "work", "other")
    assert profiles.get_profile(ID, "other").oauth_dir is None
    with pytest.raises(ValueError):
        api.profile_add(Profile(provider_id=ID, name="other"))
    api.env_unset("EMPTY", ID)
    assert "EMPTY" not in api.env_show(ID).env
    api.profile_remove(ID, "work")
    assert api.profile_list(ID).names == ["default", "other"]
    assert profiles.get_profile(ID).name == "default"


def test_precedence_and_redaction(tmp_path, monkeypatch):
    provider = Provider.model_validate(
        {
            "id": ID,
            "name": "Demo",
            "backend": "local",
            "kind": ["cli"],
            "install": {"backend": "local", "command": "demo"},
            "source": {"origin": "fixture", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
            "settings": [{"name": "DEMO_TOKEN", "secret": True, "default": "catalog"}],
        }
    )
    profile = Profile(provider_id=ID, name="work")
    store = FileStore()

    def check(expected, path=None):
        env, redact = profiles.resolve_env(provider, profile, path, store=store)
        assert env["DEMO_TOKEN"] == expected
        assert expected in redact

    check("catalog")
    api.env_set("DEMO_TOKEN", "global")
    check("global")
    profile.env["DEMO_TOKEN"] = REF
    store.set(REF, "stored")
    check("stored")
    store.delete(REF)
    with pytest.raises(Unconfigured, match="DEMO_TOKEN"):
        profiles.resolve_env(provider, profile, store=store)
    file = tmp_path / "test.env"
    file.write_text("DEMO_TOKEN=file\n")
    check("file", file)
    monkeypatch.setenv("DEMO_TOKEN", "process")
    check("process", file)


def test_profile_export_omits_secret_references_and_rejects_bad_scope(tmp_path):
    api.profile_add(Profile(provider_id=ID, name="work", env={"DEMO_TOKEN": REF, "OTHER": "literal"}))
    path = tmp_path / "export.env"
    assert api.env_export(path, ID, "work").env == {"OTHER": "****"}
    assert path.read_text() == "OTHER='literal'\n"
    with pytest.raises(ValueError, match="provider"):
        api.env_set("OTHER", "unexpected", name="work")
    assert api.env_show().env == {}


def test_keyring_failure_does_not_downgrade_to_file(monkeypatch, tmp_path):
    backend = Mock(priority=1)
    backend.set_password.side_effect = PermissionError
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    with pytest.raises(PermissionError):
        api.secret_set(REF, "private")
    assert not (tmp_path / "secrets.json").exists()


@pytest.mark.parametrize("line", ["BAD='FAKE_PRIVATE", "INVALID-KEY=FAKE_PRIVATE", "BAD=FAKE_PRIVATE\0"])
def test_bad_import_does_not_save_valid_prefix_or_expose_values(tmp_path, line):
    source = tmp_path / "source.env"
    source.write_text(f"FIRST=x\n{line}\n")
    with pytest.raises(ValueError) as error:
        api.env_import(source)
    assert "FAKE_PRIVATE" not in str(error.value)
    assert api.env_show().env == {}


def test_export_import_preserves_quoted_crlf(tmp_path):
    path = tmp_path / "export.env"
    api.env_set("LINES", "one\r\ntwo")
    api.env_export(path)
    api.env_import(path, ID)
    assert profiles.get_env(ID)["LINES"] == "one\r\ntwo"


@pytest.mark.parametrize("provider", [None, ID])
def test_nul_values_are_rejected_before_save(tmp_path, provider):
    with pytest.raises(ValueError) as error:
        api.env_set("TOKEN", "FAKE_PRIVATE\0", provider)
    assert "FAKE_PRIVATE" not in str(error.value)
    assert not (tmp_path / "profiles.json").exists()


def test_invalid_profile_file_does_not_expose_values(tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text('{"env":{"TOKEN":["FAKE_PRIVATE"]}}')
    path.chmod(0o600)
    with pytest.raises(ValueError) as error:
        api.env_show()
    assert "FAKE_PRIVATE" not in str(error.value)
