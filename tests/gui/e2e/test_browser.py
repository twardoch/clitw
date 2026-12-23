# this_file: tests/gui/e2e/test_browser.py
"""Run with uv run --extra gui --group gui-test pytest -m gui tests/gui/e2e."""

from __future__ import annotations

from threading import Event
from typing import TYPE_CHECKING

import pytest

from clitwy.core.models import RunResult

if TYPE_CHECKING:
    from pathlib import Path

    from playwright.sync_api import Page

pytestmark = pytest.mark.gui


@pytest.mark.parametrize("outcome", ["succeeded", "cancelled"])
def test_dashboard_install(page: Page, monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    from playwright.sync_api import expect

    from clitwy.gui.routes import catalog

    finish = Event()

    calls: list[tuple[list[str], Event]] = []

    def install(args: list[str], cancel: Event) -> RunResult:
        calls.append((args, cancel))
        assert finish.wait(timeout=10)
        return RunResult(exit_code=0)

    monkeypatch.setattr(catalog, "_invoke", install)
    expect(page.locator("h1")).to_contain_text("Dashboard")
    page.get_by_role("link", name="Catalog", exact=True).first.click()
    page.get_by_role("searchbox").fill("countries")
    try:
        page.locator("article").filter(has_text="graphql:countries").get_by_role("button", name="Install").click()
        page.wait_for_url("**/jobs/*")
        expect(page.locator("#job-status")).to_have_text("running")
        with page.expect_response("**/events"):
            page.reload()
        if outcome == "cancelled":
            page.get_by_role("button", name="Cancel job").click()
    finally:
        finish.set()
    expect(page.locator("#job-status")).to_have_text(outcome)
    expect(page.locator("#job-log")).to_contain_text("Completed" if outcome == "succeeded" else "Cancelled")
    assert len(calls) == 1
    args, cancel = calls[0]
    assert args == ["install", "graphql:countries"]
    assert cancel.is_set() == (outcome == "cancelled")
    assert page.goto("/jobs").ok
    expect(page.locator("main")).to_contain_text("graphql:countries")


def test_search_typed_before_htmx_loads(page: Page) -> None:
    from playwright.sync_api import expect

    held = []
    page.route("**/static/htmx-*", held.append)
    with page.expect_request("**/static/htmx-*"):
        page.goto("/catalog", wait_until="commit")
    page.get_by_role("searchbox").fill("countries")
    held[0].continue_()
    expect(page.locator("#results")).to_contain_text("graphql:countries")


def test_server_stops_when_a_connection_is_never_released(page: Page, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows skips the server's detach step when a browser resets a connection."""
    import asyncio

    async def wait_closed(server: asyncio.Server) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(asyncio.Server, "wait_closed", wait_closed)
    assert page.goto("/").ok  # The server fixture checks that the server stops.


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_accessibility(page: Page, scheme: str) -> None:
    from axe_core_python.sync_playwright import Axe

    page.emulate_media(color_scheme=scheme)
    if scheme == "dark":
        page.set_viewport_size({"width": 390, "height": 844})
    axe = Axe()
    for path in ("/", "/catalog", "/providers/mcp:octen", "/profiles", "/agents", "/skills", "/jobs", "/settings"):
        assert page.goto(path).ok
        failures = {
            rule["id"]: [node["target"] for node in rule["nodes"]]
            for rule in axe.run(page)["violations"]
            if rule["impact"] in {"critical", "serious"}
        }
        assert not failures, (path, failures)
        assert page.locator("h1").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
        page.keyboard.press("Tab")
        assert page.locator("a:focus").inner_text() == "Skip to content"
        page.keyboard.press("Enter")
        assert page.locator("main:focus").is_visible()


def test_masked_edit_import_export(page: Page) -> None:
    from playwright.sync_api import expect

    assert page.goto("/providers/mcp:octen").ok
    edit = page.locator('form[action="/env/set"]')
    edit.locator('[name="key"]').fill("TEST_API_KEY")
    value = edit.locator('[name="value"]')
    expect(value).to_have_attribute("type", "password")
    value.fill("fixture-one")
    edit.get_by_role("button").click()
    expect(page.locator("main")).to_contain_text("TEST_API_KEY = ****")
    assert "fixture-one" not in page.content()
    assert page.goto("/profiles?provider=mcp:octen&profile=default").ok
    expect(page.locator("main")).to_contain_text("TEST_API_KEY")
    assert "fixture-one" not in page.content()
    upload = page.locator('form[action="/env/import"]')
    upload.locator('[name="file"]').set_input_files(
        {"name": ".env", "mimeType": "text/plain", "buffer": b"SECOND_TOKEN=fixture-two\n"}
    )
    upload.get_by_role("button", name="Import .env").click()
    expect(page.locator("main")).to_contain_text("SECOND_TOKEN")
    assert "fixture-two" not in page.content()
    export = page.locator('form[action="/env/export"]')
    export.get_by_role("checkbox").check()
    with page.expect_download() as download:
        export.get_by_role("button").click()
    assert "fixture-two" in download.value.path().read_text()


@pytest.mark.parametrize("javascript", [True, False])
def test_agent_preview_apply_restore(page: Page, tmp_path: Path, javascript: bool) -> None:
    from playwright.sync_api import expect

    config = tmp_path / ".codex/config.toml"
    config.parent.mkdir(exist_ok=True)
    original = "# preserved\n"
    config.write_text(original)
    assert page.goto("/agents?provider=mcp:octen").ok
    page.get_by_role("combobox", name="Access for codex").select_option("mcp")
    page.get_by_role("button", name="Preview changes for codex").click()
    expect(page.get_by_role("dialog").locator("pre")).to_contain_text("octen")
    assert config.read_text() == original
    if javascript:
        expect(page.get_by_role("button", name="Close", exact=True)).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.get_by_role("button", name="Apply changes")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("dialog")).to_have_count(0)
    else:
        page.get_by_role("button", name="Apply changes").click()
    assert "octen" in config.read_text()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Restore backup for codex").click()
    assert config.read_text() == original


@pytest.mark.slow
def test_local_dashboard_and_search_budgets(page: Page) -> None:
    """Measure browser timings locally, outside the shared CI runners."""
    page.evaluate("""() => {
        new PerformanceObserver(list => {
            const entry = list.getEntriesByName('first-contentful-paint')[0];
            if (entry) document.documentElement.dataset.paint = entry.startTime;
        }).observe({type: 'paint', buffered: true});
    }""")
    paint = float(page.locator("html[data-paint]").get_attribute("data-paint"))
    assert page.goto("/catalog").ok
    page.evaluate("""() => {
        document.querySelector('input[type=search]').addEventListener('input', () => performance.mark('input'));
        document.addEventListener('htmx:afterSwap', () => requestAnimationFrame(() => {
            performance.measure('results', 'input');
            document.querySelector('#results').dataset.measured = 'true';
        }));
    }""")
    page.get_by_role("searchbox").fill("countries")
    page.locator("#results[data-measured]").wait_for()
    assert "graphql:countries" in page.locator("#results").inner_text()
    elapsed = page.evaluate("performance.getEntriesByName('results')[0].duration")
    request = page.evaluate("""performance.getEntriesByType('resource')
        .find(entry => entry.name.includes('/catalog?') && entry.name.includes('countries')).duration""")
    print(f"Dashboard FCP {paint:.0f} ms, search request {request:.0f} ms, input to results {elapsed:.0f} ms")
    assert paint < 300
    assert request < 100
    assert elapsed < 150
