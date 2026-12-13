# this_file: tests/gui/test_identity.py
"""Exercise real forms in an isolated home with offline credentials."""

import shlex

import pytest
from typer.testing import CliRunner

pytest.importorskip("jinja2")
pytest.importorskip("starlette")
from starlette.testclient import TestClient

from clitwy.agents.base import client
from clitwy.cli import app
from clitwy.core.models import RunResult
from clitwy.gui.server import create_app
from clitwy.secrets.store import FileStore
from clitwy.services import profile_service

pytestmark = pytest.mark.gui
ORIGIN = "http://127.0.0.1:8000"
PRIVATE = "private-marker-32<&>"
PROVIDER = "mcp:octen"


@pytest.fixture
def web(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_DATA_HOME", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.delenv("OCTEN_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(profile_service, "KeyringStore", FileStore)
    server = create_app("test-token")
    with TestClient(server, base_url=ORIGIN) as browser:
        browser.get("/?token=test-token", follow_redirects=False)
        browser.headers.update({"Origin": ORIGIN, "X-CSRF-Token": server.state.csrf})
        yield browser


def test_secrets_and_dotenv(web, tmp_path):
    ref = "clitwy/mcp:octen/default/OCTEN_API_KEY"
    scope = {"provider": PROVIDER, "profile": "work"}
    for url, data in [
        ("/profiles/add", {"provider": PROVIDER, "name": "work"}),
        ("/profiles/use", scope),
        ("/env/set", {**scope, "key": "TOKEN", "value": PRIVATE}),
        ("/secrets/set", {"ref": ref, "value": PRIVATE}),
        ("/auth/status", scope),
    ]:
        response = web.post(url, data=data)
        assert response.status_code == 200, url
        assert PRIVATE[:15] not in response.text + response.headers["X-Clitwy-Command"]
    assert web.post("/secrets/set", data={"ref": ref}).status_code == 400
    assert web.post("/secrets/reveal", data={"ref": ref}).status_code == 400
    assert "private-marker-32&lt;&amp;&gt;" in web.post("/secrets/reveal", data={"ref": ref, "confirm": "yes"}).text
    page = web.get("/profiles", params=scope)
    assert "TOKEN" in page.text and PRIVATE[:15] not in page.text
    target = tmp_path / "forbidden"
    upload = web.post("/env/import", data=scope, files={"file": (str(target), f"NEW='{PRIVATE}'")})
    assert upload.status_code == 200 and "NEW" in upload.text and PRIVATE[:15] not in upload.text
    assert web.post("/env/import", data={"path": str(target)}).status_code == 400
    assert web.post("/env/export", data=scope).status_code == 400
    download = web.post("/env/export", data={**scope, "path": str(target), "confirm": "yes"})
    assert download.text == f"TOKEN='{PRIVATE}'\nNEW='{PRIVATE}'\n"
    assert "attachment" in download.headers["Content-Disposition"] and not target.exists()
    assert web.post("/env/unset", data={**scope, "key": "NEW"}).status_code == 200
    assert web.post("/profiles/copy", data={**scope, "name": "second"}).status_code == 200
    assert web.post("/profiles/rm", data=scope).status_code == 200
    assert web.post("/secrets/rm", data={"ref": ref}).status_code == 200


@pytest.mark.parametrize("operation", ["login", "refresh", "logout"])
def test_oauth_job(web, monkeypatch, operation):
    calls = []

    def fake(argv, **kwargs):
        calls.append((argv, kwargs))
        return RunResult(exit_code=0, stderr=PRIVATE)

    monkeypatch.setattr("clitwy.gui.identity.procs.run", fake)
    response = web.post("/auth/" + operation, data={"provider": "mcp:pika", "profile": "default"})
    assert response.status_code == 200
    events = web.get(response.url.path + "/events").text
    assert '"state": "succeeded"' in events
    assert calls[0][0][-5:] == ["auth", operation, "mcp:pika", "--profile", "default"]
    assert calls[0][1]["cancel"] is not None
    assert PRIVATE[:15] not in events + response.text


def test_agent_preview_cli_apply_restore(web):
    data = {"provider": PROVIDER, "agent": "codex", "scope": "user", "mode": "mcp"}
    path = client("codex").path
    preview = web.post("/agents/preview", data=data)
    args = shlex.split(preview.headers["X-Clitwy-Command"])[1:]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0 and result.stdout == preview.context["diff"]
    assert not path.exists()
    assert web.post("/agents/apply", data=data).status_code == 400
    selection = preview.context["selection"]
    assert web.post("/agents/apply", data=selection).status_code == 200
    assert PROVIDER in path.read_text()
    assert web.post("/agents/apply", data=selection).status_code == 400
    restore = {"agent": "codex", "scope": "user", "confirm": "yes"}
    assert web.post("/agents/restore", data=restore).status_code == 200
    assert not path.exists()


def test_skill_lifecycle(web):
    data = {"provider": "clitwy", "agent": "shared", "scope": "user"}
    assert "clitwy" in web.get("/skills", params={"provider": "clitwy"}).context["markdown"]
    for action in ("install", "sync", "rm"):
        page = web.post("/skills/" + action, data=data)
        assert page.status_code == 200 and bool(page.context["skills"]) == (action != "rm")
    assert web.post("/skills/install", data={**data, "agent": "../escape"}).status_code == 400


def test_unicode_profile_rejects_malformed_upload(web):
    scope = {"provider": PROVIDER, "profile": "Zażółć"}
    assert web.post("/profiles/add", data={"provider": PROVIDER, "name": scope["profile"]}).status_code == 200
    invalid = web.post("/env/import", data=scope, files={"file": (".env", f"OK=1\nINVALID='{PRIVATE}")})
    assert invalid.status_code == 400 and PRIVATE[:15] not in invalid.text
    result = web.post("/env/export", data={**scope, "confirm": "yes"})
    assert result.status_code == 200 and result.content == b""


def test_offline_logout_only_removes_selected_grant(web, monkeypatch):
    from clitwy.backends import resolve
    from clitwy.backends.mcp2cli_adapter import token_storage
    from clitwy.secrets.oauth import cache_dir
    from clitwy.secrets.profiles import get_profile

    monkeypatch.delenv("CLITWY_OAUTH_KEYRING", raising=False)
    provider = resolve("mcp:pika")
    web.post("/profiles/add", data={"provider": provider.id, "name": "test"})
    files = []
    for name in ("default", "test"):
        path = token_storage(provider.install.url, cache_dir(get_profile(provider.id, name)))._tokens_path
        path.write_text('{"access_token":"fake-token"}')
        files.append(path)
    scope = {"provider": provider.id, "profile": "test"}
    assert web.post("/auth/status", data=scope).context["auth_status"] == "authenticated"
    response = web.post("/auth/logout", data=scope)
    assert '"state": "succeeded"' in web.get(response.url.path + "/events").text
    assert files[0].exists() and not files[1].exists()
    assert web.post("/auth/status", data=scope).context["auth_status"] == "unauthenticated"


def test_terminal_login_blocked_and_job_failure_masked(web, monkeypatch):
    assert web.post("/auth/login", data={"provider": PROVIDER}).status_code == 400
    assert not web.app.state.jobs.history()
    monkeypatch.setattr("clitwy.gui.identity.procs.run", lambda *a, **kw: RunResult(exit_code=1, stderr=PRIVATE))
    response = web.post("/auth/login", data={"provider": "mcp:pika"})
    events = web.get(response.url.path + "/events").text
    assert '"state": "failed"' in events and PRIVATE[:15] not in events


def test_agent_preview_does_not_expose_foreign_credentials(web):
    path = client("claude-code").path
    path.write_text('{"mcpServers":{"other":{"token":"private-marker-32"}}}')
    page = web.post("/agents/preview", data={"provider": PROVIDER, "agent": "claude-code", "mode": "mcp"})
    assert page.status_code == 200 and PRIVATE[:15] not in page.text


def test_environment_hints_prompt_before_writing(web, tmp_path):
    from clitwy.secrets.profiles import get_env

    runner = CliRunner()
    scope = {"provider": PROVIDER, "profile": "default"}
    response = web.post("/env/set", data={**scope, "key": "TOKEN", "value": PRIVATE})
    args = shlex.split(response.headers["X-Clitwy-Command"])[1:]
    assert runner.invoke(app, args, input="").exit_code != 0
    assert get_env(PROVIDER, "default") == {"TOKEN": PRIVATE}
    result = runner.invoke(app, args, input="replacement\n")
    assert result.exit_code == 0 and "replacement" not in result.output
    assert get_env(PROVIDER, "default") == {"TOKEN": "replacement"}
    local = tmp_path / ".env"
    local.write_text("OTHER=keep\n")
    path = tmp_path / "chosen.env"
    download = web.post("/env/export", data={**scope, "confirm": "yes"})
    args = shlex.split(download.headers["X-Clitwy-Command"])[1:]
    assert runner.invoke(app, args, input=f"{path}\n").exit_code == 0
    assert path.read_bytes() == download.content and local.read_text() == "OTHER=keep\n"
    upload = web.post("/env/import", data=scope, files={"file": (".env", download.content)})
    profile_service.env_unset("TOKEN", PROVIDER, "default")
    args = shlex.split(upload.headers["X-Clitwy-Command"])[1:]
    assert runner.invoke(app, args, input=f"{path}\n").exit_code == 0
    assert get_env(PROVIDER, "default") == {"TOKEN": "replacement"}


def test_malformed_agent_isolated_during_apply(web):
    data = {"provider": PROVIDER, "agent": "claude-code", "mode": "mcp"}
    selection = web.post("/agents/preview", data=data).context["selection"]
    broken = client("codex").path
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_text(f"broken = [{PRIVATE}")
    applied = web.post("/agents/apply", data=selection)
    assert applied.status_code == 200 and PROVIDER in client("claude-code").path.read_text()
    for page in (applied, web.get("/agents"), web.get(f"/providers/{PROVIDER}")):
        assert page.status_code == 200 and page.context["unavailable_agents"] == ["codex"]
        assert "Configuration unavailable for codex" in page.text
        assert page.context["exposures"][0]["agent"] == "claude-code"
        assert PRIVATE[:15] not in page.text
    assert web.post("/agents/preview", data={**data, "agent": "codex"}).status_code == 400
    assert broken.read_text() == f"broken = [{PRIVATE}"
    path = client("claude-code").path
    path.write_text("{invalid")
    assert web.post("/agents/restore", data={**data, "confirm": "yes"}).status_code == 400
    assert path.read_text() == "{invalid"
