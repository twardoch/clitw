# this_file: tests/gui/test_frontend.py
"""Offline rendering and untrusted data on the shared GUI pages."""

from pathlib import Path

import pytest

from clitwy.core.models import Job, JobEvent

pytestmark = pytest.mark.gui
jinja2 = pytest.importorskip("jinja2")
GUI = Path(__file__).parents[2] / "src/clitwy/gui"
TEMPLATES = jinja2.Environment(loader=jinja2.FileSystemLoader(GUI / "templates"), autoescape=True)


def test_shell_when_offline_then_loads_licensed_local_scripts() -> None:
    base = TEMPLATES.get_template("base.html")
    dashboard = base.render(active="dashboard")
    for package, html in (
        ("htmx-2.0.11", base.render(active="catalog")),
        ("alpine-csp-3.17.6", base.render(active="profiles", message="Saved")),
    ):
        name = f"{package}.min.js"
        assert f'src="/static/{name}"' in html
        assert name not in dashboard
        assert (GUI / "static" / name).stat().st_size > 10000
        assert "Permission" in (GUI / "static" / f"{package}.LICENSE").read_text()


def test_job_when_log_contains_markup_then_escapes_server_replay() -> None:
    job = Job(kind="Install", state="running", events=[JobEvent(kind="log", message="<x>")])
    html = TEMPLATES.get_template("jobs.html").render(
        active="jobs", job=job, jobs=[job], command="<example>", csrf="test-csrf"
    )
    assert "&lt;x&gt;" in html and "&lt;example&gt;" in html
    assert f"/jobs/{job.id}/events" in html and "test-csrf" in html


def test_catalog_when_untrusted_then_escapes_search_and_results() -> None:
    html = TEMPLATES.get_template("catalog.html").render(
        active="catalog",
        filters={},
        facets={"tags": {"<tag>": 1}},
        q="<query>",
        total=1,
        pages=1,
        providers=[{"id": "sample", "name": "Example", "description": "<script>"}],
    )
    for value in ("tag", "query", "script"):
        assert f"&lt;{value}&gt;" in html
    assert "/providers/sample/install" in html
