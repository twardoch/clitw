# this_file: tests/test_api_backends.py
"""Exercise the API backends through their public protocol."""

import json
from pathlib import Path

import pytest

from clitwy.backends.base import Backend
from clitwy.backends.graphql import GraphQLBackend
from clitwy.backends.openapi import OpenAPIBackend
from clitwy.core.errors import NotInstalled, Unconfigured
from clitwy.core.models import Profile, Provider
from clitwy.openapi.state import registry


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "home"))


def test_openapi_upgrade_retains_old_snapshot(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    backend = OpenAPIBackend()
    assert isinstance(backend, Backend) and backend.available().available
    spec = tmp_path / "api.json"
    provider = Provider(
        id="openapi:fixture",
        name="mcx-fixture-api",
        backend="openapi",
        kind={"cli"},
        source={"origin": "test", "version": "1", "generated_at": "2026-01-01T00:00:00Z"},
        install={"backend": "openapi", "spec": str(spec), "base": "https://example.invalid"},
    )
    profile = Profile(provider_id=provider.id)
    with pytest.raises(NotInstalled):
        backend.run(provider, profile, ["--list"], capture=True)
    with pytest.raises(Unconfigured):
        backend.serve_command(provider, profile)
    spec.write_text(
        json.dumps(
            {
                "openapi": "3.0.3",
                "info": {"title": "Fixture", "version": "1"},
                "paths": {"/info": {"get": {"operationId": "first", "responses": {"200": {"description": "OK"}}}}},
            }
        )
    )
    assert backend.install(provider, {}).state == "succeeded"
    old = Path(registry()[provider.name]["source"])
    saved = old.read_bytes()
    spec.write_text(spec.read_text().replace("first", "second"))
    assert backend.upgrade(provider, {}).state == "succeeded"
    current = backend.status(provider, profile)
    assert current.installed and current.version != old.stem
    assert old.read_bytes() == saved
    spec.write_text("{}")
    assert backend.upgrade(provider, {}).state == "failed"
    assert backend.status(provider, profile) == current
    assert backend.run(provider, profile, ["--list", "--compact"], capture=True).stdout.strip() == "second"
    assert backend.run(provider, profile, ["--list", "--compact"], capture=False).exit_code == 0
    assert "second" in capsys.readouterr().out
    assert backend.uninstall(provider, {}).state == "succeeded"
    assert not backend.status(provider, profile).installed


def test_graphql_catalog_and_install() -> None:
    backend = GraphQLBackend()
    assert isinstance(backend, Backend)
    (provider,) = backend.catalog_import("2026-12-13")
    profile = Profile(provider_id=provider.id)
    assert provider.id == "graphql:countries"
    assert backend.install(provider, {}).state == "succeeded"
    assert backend.status(provider, profile).installed
    assert backend.auth_status(provider, profile).state == "none"
    result = backend.run(provider, profile, ["--graphql", "https://example.invalid", "--list"], capture=True)
    assert result.exit_code and "configured endpoint" in result.stderr
    provider.install.url = "https://example.invalid/graphql"
    assert not backend.status(provider, profile).installed
    assert backend.upgrade(provider, {}).state == "succeeded"
    assert backend.status(provider, profile).installed
    assert backend.uninstall(provider, {}).state == "succeeded"
    assert not backend.status(provider, profile).installed


@pytest.mark.network
def test_graphql_lists_public_countries_commands() -> None:
    backend = GraphQLBackend()
    (provider,) = backend.catalog_import("2026-12-13")
    profile = Profile(provider_id=provider.id)
    assert backend.install(provider, {}).state == "succeeded"
    result = backend.run(provider, profile, ["--list", "--compact", "--refresh"], capture=True)
    assert result.exit_code == 0, result.stderr
    assert {"continent", "countries", "language"} <= set(result.stdout.split())
