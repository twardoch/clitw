# this_file: tests/gui/e2e/conftest.py
"""Run the actual GUI with a fresh browser context, home and loopback port per test."""

from __future__ import annotations

import os
import socket
from threading import Thread
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from playwright.sync_api import Browser, Page


@pytest.fixture(scope="module")
def chromium() -> Iterator[Browser]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CLITWY_TEST_CHROMIUM"))
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, str]]:
    import uvicorn

    for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "legacy"))
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "state"))
    monkeypatch.chdir(tmp_path)

    from clitwy.gui.server import SHUTDOWN_SECONDS, create_app

    with socket.create_server(("127.0.0.1", 0)) as sock:
        api = create_app()
        config = uvicorn.Config(
            api, log_level="warning", proxy_headers=False, ws="none", timeout_graceful_shutdown=SHUTDOWN_SECONDS
        )
        app = uvicorn.Server(config)
        thread = Thread(target=app.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{sock.getsockname()[1]}", api.state.token
        finally:
            app.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "GUI did not stop"


@pytest.fixture
def javascript() -> bool:
    return True


@pytest.fixture
def page(chromium: Browser, server: tuple[str, str], javascript: bool) -> Iterator[Page]:
    url, token = server
    page = chromium.new_page(base_url=url, java_script_enabled=javascript)
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        assert page.goto(f"/?token={token}").ok
        assert page.url == f"{url}/"
        yield page
        assert not errors
    finally:
        page.close()
