# this_file: tests/test_profile_oauth.py
"""No real grants, browsers, network calls or credential stores."""

import asyncio
from unittest.mock import Mock

import keyring
import mcp2cli
import pytest
from keyring.backends.null import Keyring
from mcp.shared.auth import OAuthToken

from clitwy.backends import mcp2cli_adapter as adapter
from clitwy.backends.base import BackendRegistry
from clitwy.core.catalog import load_catalog
from clitwy.core.models import AuthState, Job, Profile
from clitwy.mcp import login
from clitwy.secrets import oauth
from clitwy.services import auth_service

URL = "https://fixture.example/mcp"
WORK = Profile(provider_id="mcp:fixture", name="work")
DEFAULT = Profile(provider_id="mcp:fixture")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    monkeypatch.delenv("CLITWY_OAUTH_KEYRING", raising=False)
    monkeypatch.setattr(mcp2cli, "OAUTH_DIR", tmp_path / "oauth")
    monkeypatch.setattr(keyring, "get_keyring", lambda: pytest.fail("unexpected keyring access"))


def test_backend_auth_dispatch_and_status_schema():
    provider = load_catalog(include_user=False)["mcp:aimlapi"]
    profile = Profile(provider_id=provider.id)
    registry = BackendRegistry()
    backend = Mock(id=provider.backend)
    registry.register(backend)
    backend.auth_status.return_value = AuthState(state="expired")
    state = auth_service.status(provider, profile, registry=registry)
    assert state.model_dump(mode="json") == {"state": "expired", "message": ""}
    backend.auth_status.assert_called_once_with(provider, profile)
    for operation in (auth_service.login, auth_service.logout, auth_service.refresh):
        method = getattr(backend, "auth_" + operation.__name__)
        method.return_value = Job(kind=operation.__name__)
        assert operation(provider, profile, {}, registry=registry) is method.return_value
        method.assert_called_once_with(provider, profile, {})
    with pytest.raises(ValueError):
        auth_service.logout(provider, WORK, {}, registry=registry)


def test_same_endpoint_separate_profiles(tmp_path):
    assert oauth.cache_dir(DEFAULT) == tmp_path / "cache/mcp2cli"
    for profile in (WORK, DEFAULT):
        storage = adapter.token_storage(URL, oauth.cache_dir(profile))
        asyncio.run(storage.set_tokens(OAuthToken(access_token=profile.name, token_type="Bearer")))
    for profile in (WORK, DEFAULT):
        assert oauth.status(URL, profile).state == "authenticated"
        assert oauth.cached_bearer(URL, oauth.cache_dir(profile)) == profile.name
    oauth.logout(URL, WORK)
    assert oauth.status(URL, WORK).state == "unauthenticated"
    assert oauth.status(URL, DEFAULT).state == "authenticated"


def test_keyring_through_native_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITWY_OAUTH_KEYRING", "1")
    backend = Mock(priority=1)
    data = {}
    backend.get_password.side_effect = lambda s, k: data.get((s, k))
    backend.set_password.side_effect = lambda s, k, v: data.update({(s, k): v})
    backend.delete_password.side_effect = lambda s, k: data.pop((s, k))
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    cache = oauth.cache_dir(WORK)
    original = mcp2cli.FileTokenStorage
    with adapter.preserve_requested_scope(URL, cache):
        auth = mcp2cli.build_oauth_provider(
            URL, client_id="fixture", client_secret="private", flow="authorization_code", manual_callback=True
        )
        storage = auth.context.storage
        token = OAuthToken(access_token="access", refresh_token="refresh", token_type="Bearer", expires_in=600)
        asyncio.run(storage.set_tokens(token))
    assert mcp2cli.FileTokenStorage is original
    reopened = adapter.token_storage(URL, cache)
    assert asyncio.run(reopened.get_client_info()).client_secret == "private"
    assert asyncio.run(reopened.get_tokens()) == token
    assert oauth.cached_bearer(URL, cache) == "access"
    assert login.saved_grant(login.Binding("mcx-fixture-mcpo", (), URL, cache_dir=str(cache)))
    assert oauth.status(URL, DEFAULT).state == "unauthenticated"
    assert not any(p.is_file() for p in tmp_path.rglob("*"))
    oauth.logout(URL, WORK)
    assert not data
    monkeypatch.setattr(keyring, "get_keyring", Keyring)
    with pytest.raises(ValueError, match="keyring"):
        adapter.token_storage(URL, cache)


def test_wrapper_uses_saved_profile_unless_backend_selects_another(monkeypatch):
    from clitwy.mcp import runtime
    from clitwy.secrets.profiles import save_profile, use_profile

    monkeypatch.delenv("CLITWY_PROVIDER_ID", raising=False)
    monkeypatch.delenv("CLITWY_PROFILE", raising=False)
    profile = Profile(provider_id="mcp:pika", name="home")
    save_profile(profile)
    use_profile(profile.provider_id, profile.name)
    assert runtime.wrapper_profile("mcx-pika-mcpo") == profile
    monkeypatch.setenv("CLITWY_PROVIDER_ID", profile.provider_id)
    monkeypatch.setenv("CLITWY_PROFILE", "default")
    assert runtime.wrapper_profile("mcx-pika-mcpo").name == "default"


def test_expired_and_malformed_grants(tmp_path):
    storage = adapter.token_storage(URL, oauth.cache_dir(WORK))
    storage._tokens_path.write_text('{"access_token":"expired","expires_in":2}')
    assert oauth.status(URL, WORK).state == "expired"
    assert not oauth.refresh_profile(URL, WORK)
    storage._tokens_path.write_text("[]")
    assert oauth.status(URL, WORK).state == "unknown"


def test_profile_refresh_keeps_existing_refresh_token(monkeypatch):
    from functools import partial

    import httpx2
    from mcp.shared.auth import OAuthClientInformationFull

    issuer = "https://issuer.example"
    storage = adapter.token_storage(URL, oauth.cache_dir(WORK))
    client = OAuthClientInformationFull(client_id="fixture", issuer=issuer, token_endpoint_auth_method="none")
    asyncio.run(storage.set_client_info(client))
    asyncio.run(storage.set_tokens(OAuthToken(access_token="old", token_type="Bearer", refresh_token="reuse")))

    def send(request):
        assert request.url.host == "issuer.example"
        if request.method == "GET":
            return httpx2.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": issuer + "/authorize",
                    "token_endpoint": issuer + "/token",
                },
            )
        assert b"refresh_token=reuse" in request.content
        return httpx2.Response(200, json={"access_token": "new", "token_type": "Bearer"})

    monkeypatch.setattr(httpx2, "AsyncClient", partial(httpx2.AsyncClient, transport=httpx2.MockTransport(send)))
    assert oauth.refresh_profile(URL, WORK)
    assert oauth.cached_bearer(URL, oauth.cache_dir(WORK)) == "new"
    assert asyncio.run(storage.get_tokens()).refresh_token == "reuse"
    assert oauth.status(URL, DEFAULT).state == "unauthenticated"


def test_locked_keyring_fails_logout_without_disclosure(monkeypatch, tmp_path):
    from keyring.errors import KeyringLocked

    from clitwy.backends.mcp import MCPBackend

    monkeypatch.setenv("CLITWY_OAUTH_KEYRING", "1")
    backend = Mock(priority=1)
    backend.get_password.side_effect = KeyringLocked("fixture-private")
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    provider = load_catalog(include_user=False)["mcp:pika"]
    profile = Profile(provider_id=provider.id)
    assert MCPBackend().auth_status(provider, profile).state == "unknown"
    task = MCPBackend().auth_logout(provider, profile, {})
    assert task.state == "failed" and task.finished
    assert "fixture-private" not in task.model_dump_json()
    assert all(b"fixture-private" not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())


def test_profile_login_passes_client_settings_only_to_child(monkeypatch):
    provider = load_catalog(include_user=False)["mcp:pika"]
    profile = Profile(provider_id=provider.id, name="work", env={"CLIENT_KEY_FIXTURE": "fixture-private"})
    binding = login.Binding(provider.name, ("fixture",), URL, profile=profile, provider=provider)
    command = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(login.subprocess, "run", command)
    assert login.login(binding)
    assert command.call_args.kwargs["env"]["CLIENT_KEY_FIXTURE"] == "fixture-private"
    assert "fixture-private" not in repr(binding) + repr(command.call_args.args)
