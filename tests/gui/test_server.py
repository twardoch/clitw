# this_file: tests/gui/test_server.py
"""Local web boundaries, command parity and reconnectable background work."""

import json
import shlex
import sys
import threading
import time
from concurrent.futures import CancelledError
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

pytest.importorskip("jinja2")
pytest.importorskip("starlette")
from starlette.testclient import TestClient

from clitwy.cli import app
from clitwy.core import procs
from clitwy.gui.identity import auth_worker
from clitwy.gui.server import create_app
from clitwy.services.profile_service import profile_show

pytestmark = pytest.mark.gui
ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "web"))
    with TestClient(create_app("launch"), base_url=ORIGIN) as browser:
        yield browser


def login(client: TestClient) -> str:
    response = client.get("/?token=launch", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert response.headers["referrer-policy"] == "no-referrer"
    return client.app.state.csrf


def test_catalog_when_serving_pages_then_reuse_startup_snapshot(client: TestClient):
    snapshot = client.app.state.catalog
    assert snapshot.providers
    login(client)
    assert client.get("/").status_code == 200
    assert client.get("/catalog").status_code == 200
    assert client.app.state.catalog is snapshot
    with TestClient(create_app(), base_url=ORIGIN) as other:
        assert other.app.state.catalog is not snapshot


def test_access_when_token_origin_or_csrf_invalid_then_forbidden(client: TestClient):
    assert client.get("/jobs").status_code == client.get("/?token=wrong").status_code == 403
    csrf = login(client)
    assert client.get("/jobs", headers={"Host": "example.org"}).status_code == 403
    assert client.get("/jobs", headers={"Origin": ORIGIN + ".invalid"}).status_code == 403
    path = "/jobs/unknown/cancel"
    assert client.post(path).status_code == 403
    assert client.post(path, data={"csrf": "ö"}).status_code == 403
    assert client.post(path, headers={"Origin": "null", "X-CSRF-Token": csrf}).status_code == 403
    assert client.post(path, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code == 404
    assert client.post(path, content=b"", headers={"Content-Type": "multipart/form-data"}).status_code == 400
    assert client.post(path, content=b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
    response = client.get("/jobs")
    assert response.status_code == 200
    assert response.headers["referrer-policy"] == "same-origin"


def test_jobs_when_reconnecting_then_remaining_events_and_history(client: TestClient):
    login(client)

    def work(cancel, log):
        log("alpha")
        log("beta")
        raise ValueError("private detail")

    job = client.app.state.jobs.start("Example", "clitwy status", work)
    path = f"/jobs/{job.id}"
    response = client.get(path + "/events")
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["message"] for event in events[:2]] == ["alpha", "beta"]
    assert events[-1]["state"] == "failed"
    assert "private detail" not in response.text
    assert client.get(path + "/events", headers={"Last-Event-ID": "2"}).text.count("data: ") == 1
    assert "Example" in client.get("/jobs").text
    assert "clitwy status" in client.get(path).text


def test_cancel_when_running_then_signals_worker(client: TestClient):
    csrf = login(client)
    started, stopped = threading.Event(), threading.Event()

    def work(cancel, log):
        started.set()
        if cancel.wait(5):
            stopped.set()

    job = client.app.state.jobs.start("Wait", "clitwy status", work)
    assert started.wait(2)
    response = client.post(f"/jobs/{job.id}/cancel", data={"csrf": csrf})
    assert response.status_code == 200 and stopped.wait(2)
    assert client.app.state.jobs.get(job.id).state == "cancelled"


def test_profile_add_when_replaying_hint_then_same_effect(client: TestClient, tmp_path: Path, monkeypatch):
    monkeypatch.setattr("clitwy.gui.identity.service.secret_list", lambda: SimpleNamespace(refs=[]))
    monkeypatch.setattr("clitwy.gui.identity.auth_service.status", lambda *a, **k: SimpleNamespace(state="unknown"))
    fields = {"csrf": login(client), "provider": "mcp:octen", "name": "work"}
    response = client.post("/profiles/add", data=fields)
    hint = response.headers["X-Clitwy-Command"]
    assert hint in response.text
    expected = profile_show("mcp:octen", "work")
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "cli"))
    result = CliRunner().invoke(app, shlex.split(hint)[1:])
    assert result.exit_code == 0, result.output
    assert profile_show("mcp:octen", "work") == expected


def test_auth_cancel_when_signing_in_then_stops_child(client: TestClient, tmp_path: Path, monkeypatch):
    csrf = login(client)
    started = tmp_path / "started"
    stopped = threading.Event()
    run = procs.run

    def fake_login(argv, **kwargs):
        assert argv[3:5] == ["auth", "login"]
        child = "import pathlib,sys,time; pathlib.Path(sys.argv[1]).touch(); time.sleep(5)"
        try:
            return run([sys.executable, "-c", child, str(started)], **kwargs)
        except CancelledError:
            stopped.set()
            raise

    monkeypatch.setattr(procs, "run", fake_login)
    worker = auth_worker(["auth", "login", "local:example"])
    job = client.app.state.jobs.start("Sign in", "clitwy auth login local:example", worker)
    deadline = time.monotonic() + 3
    while not started.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert started.exists()
    client.post(f"/jobs/{job.id}/cancel", data={"csrf": csrf})
    assert stopped.wait(2)


@pytest.mark.parametrize("missing", ["jinja2", "uvicorn", "starlette", "python_multipart"])
def test_gui_when_extra_missing_then_install_hint(monkeypatch, missing):
    from importlib.util import find_spec

    monkeypatch.setattr("clitwy.gui.server.serve", lambda *_: pytest.fail("Started an incomplete GUI"))
    monkeypatch.setattr("importlib.util.find_spec", lambda module: None if module == missing else find_spec(module))
    result = CliRunner().invoke(app, ["gui", "--no-browser"])
    assert result.exit_code == 2 and "clitwy[gui]" in result.output
