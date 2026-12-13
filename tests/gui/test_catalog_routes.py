# this_file: tests/gui/test_catalog_routes.py
"""Exercise the browser's offline catalog and provider actions in an empty home."""

import shlex
import time

import pytest
from typer.testing import CliRunner

from clitwy.cli import app
from clitwy.core.models import RunResult
from clitwy.services.catalog_service import CatalogService

pytestmark = pytest.mark.gui
pytest.importorskip("starlette")
pytest.importorskip("jinja2")


@pytest.fixture
def client(tmp_path, monkeypatch):
    from starlette.testclient import TestClient

    from clitwy.gui.server import create_app

    for key in ("HOME", "USERPROFILE", "XDG_DATA_HOME", "CLITWY_HOME", "APPDATA", "XDG_BIN_HOME"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.delenv("CLITW_DOTENV", raising=False)
    server = create_app("fixture")
    origin = "http://127.0.0.1:8000"
    with TestClient(server, base_url=origin) as browser:
        browser.get("/?token=fixture", follow_redirects=False)
        browser.headers.update({"Origin": origin, "X-CSRF-Token": server.state.csrf})
        yield browser


def submit(client, path):
    response = client.post(path, follow_redirects=False)
    assert response.status_code == 303
    until = time.monotonic() + 5
    while time.monotonic() < until:
        job = client.app.state.jobs.history()[0]
        if job.state in {"succeeded", "failed", "cancelled"}:
            assert job.state == "succeeded", job
            return shlex.split(response.headers["X-Clitwy-Command"])
        time.sleep(0.01)
    pytest.fail("Job timed out")


def test_catalog_facets_and_pages(client):
    first = client.get("/catalog").context
    assert first["total"] == sum(first["facets"]["backend"].values()) >= 717
    second = client.get(first["next_url"]).context
    assert second["page"] == 2 and second["previous_url"]
    assert {p["id"] for p in first["providers"]}.isdisjoint(p["id"] for p in second["providers"])
    filtered = client.get("/catalog?backend=opencli&installed=false").context
    assert filtered["total"] == first["facets"]["backend"]["opencli"]
    assert filtered["facets"]["kind"]["cli"] == filtered["total"]
    assert client.get("/catalog?tags=geography&q=countries").context["total"] > 0
    assert client.get("/catalog?page=-1").status_code == 400
    assert client.get("/catalog?installed=bogus").status_code == 400
    assert client.get("/providers/unknown").status_code == 404
    assert client.post("/providers/graphql:countries/delete").status_code == 404


def test_catalog_warm_response(client):
    from clitwy.core.registry import binding_path, write

    providers = CatalogService().providers.values()
    for backend in ("mcp", "openapi"):
        write(binding_path(backend), {p.name: {"clitw_mcp": {}} for p in providers if p.backend == backend})
    assert client.get("/catalog?installed=true").context["total"] >= 398
    timings = []
    for _ in range(3):
        start = time.perf_counter()
        assert client.get("/catalog?q=apple").status_code == 200
        timings.append(time.perf_counter() - start)
    assert min(timings) < 0.1, timings


def test_gui_install_matches_cli_and_discovery_is_cached(client, monkeypatch):
    path = "/providers/graphql:countries"
    cmd = submit(client, path + "/install")
    assert cmd == ["clitwy", "install", "graphql:countries"]
    assert client.get(path).context["installed"]
    assert submit(client, path + "/upgrade") == ["clitwy", "upgrade", "graphql:countries"]
    assert submit(client, path + "/check") == ["clitwy", "--profile", "default", "check", "graphql:countries", "--json"]
    assert client.get(path).context["health"] == "Installed · connectivity unknown"
    calls = []

    def discover(*args, **kwargs):
        calls.append(args)
        return RunResult(exit_code=0, data=["countries", "regions"])

    with monkeypatch.context() as patch:
        patch.setattr("clitwy.gui.routes.catalog._invoke", discover)
        submit(client, path + "/discover")
    for _ in range(2):
        assert client.get(path).context["commands"] == ["countries", "regions"]
    assert len(calls) == 1
    assert submit(client, path + "/uninstall") == ["clitwy", "uninstall", "graphql:countries"]
    assert not client.get(path).context["installed"]
    assert CliRunner().invoke(app, cmd[1:]).exit_code == 0
    assert client.get(path).context["installed"]
    assert client.get(path).context["commands"] == []


def test_dashboard_and_settings(client, tmp_path, monkeypatch):
    dashboard = client.get("/").context
    assert dashboard["installed"] == sum(dashboard["counts"].values()) == 0
    assert {"Node", "npm", "uv", "Chrome", "OpenCLI extension"} <= dashboard["runtimes"].keys()
    settings = client.get("/settings").context
    assert str(tmp_path.resolve()) in settings["paths"].values()
    assert settings["keyring"] and settings["migration"]
    assert submit(client, "/settings/refresh") == ["clitwy", "catalog", "--all"]
    submit(client, "/providers/graphql:countries/install")
    monkeypatch.setattr(
        "clitwy.gui.routes.catalog._invoke",
        lambda *a, **k: RunResult(exit_code=1, data=[{"connectivity": "unreachable", "authentication": "unknown"}]),
    )
    submit(client, "/providers/graphql:countries/check")
    context = client.get("/").context
    assert context["counts"]["graphql"] == 1
    assert context["attention"][0]["id"] == "graphql:countries"


def test_provider_commands_and_invalid_tenant(client):
    assert "train" in client.get("/providers/opencli:12306").context["commands"]
    response = client.post("/providers/openapi:adyen/install", data={"base_url": "https://user:secret@example.com"})
    assert response.status_code == 400 and "secret" not in response.text
    assert len(CatalogService().providers) == client.get("/catalog").context["total"]


def test_detail_when_agent_config_is_invalid_then_other_actions_remain_available(client, tmp_path):
    config = tmp_path / ".codex/config.toml"
    config.parent.mkdir()
    config.write_text("invalid secret-token")
    response = client.get("/providers/graphql:countries")
    assert response.status_code == 200 and "secret-token" not in response.text
    assert "codex" in response.context["unavailable_agents"]


def test_payment_required_needs_attention(client, monkeypatch):
    path = "/providers/graphql:countries"
    submit(client, path + "/install")
    report = {"connectivity": "reachable", "http_status": 402}
    monkeypatch.setattr("clitwy.gui.routes.catalog._invoke", lambda *_: RunResult(exit_code=1, data=[report]))
    submit(client, path + "/check")
    assert client.get(path).context["health"] == "Payment required"
    assert client.get("/").context["attention"][0]["reason"] == "Payment required"
