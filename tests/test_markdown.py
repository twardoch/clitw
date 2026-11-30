# this_file: tests/test_markdown.py
"""Readable per-record Markdown on every service listing route."""

import pytest

from clitwy import service_cli
from clitwy.cli import main


def test_catalog_uses_named_sections_and_preserves_kind_selection(capsys, monkeypatch):
    from clitwy import cli

    monkeypatch.setattr(cli, "catalog", lambda kind: {f"mcx-demo-{kind}": "Line one | two\ncontinues"})
    assert main(["catalog", "mcp", "--md"]) == 0
    assert capsys.readouterr().out == "## mcx-demo-mcp\n\nLine one \\| two continues\n"


def test_info_and_search_publish_full_details_and_links_in_requested_order(monkeypatch, capsys):
    rows = {
        "mcx-demo-api": {
            "name": "mcx-demo-api",
            "kind": "api",
            "auth": "key",
            "info": "Weather data. " * 20 + "Final sentence.",
            "note": "Conditions apply.",
            "price": 0,
            "currency": "USD",
            "price_unit": "request",
            "price_note": "First 100 requests",
            "price_as_of": "2026-01-01",
            "pricing_url": "https://example.org/rates",
            "docs": "https://example.org/docs",
            "url": "https://example.org",
            "openapi": "https://example.org/schema",
            "tags": ["weather"],
            "secret": "never-export-this",
        },
        "mcx-extra-mcp": {
            "name": "mcx-extra-mcp",
            "info": "More weather",
            "tags": ["weather"],
            "url": "https://a.example",
        },
    }
    monkeypatch.setattr(service_cli, "service_catalog", lambda path: rows)
    assert main(["info", "--md"]) == 0
    doc = capsys.readouterr().out
    assert [l for l in doc.splitlines() if l.startswith("## ")] == ["## mcx-demo-api", "## mcx-extra-mcp"]
    for value in (
        "Final sentence.",
        "0 USD / request",
        "First 100 requests",
        "2026-01-01",
        "Conditions apply.",
        "price unknown",
    ):
        assert value in doc
    for target in (
        "https://example.org/rates",
        "https://example.org/docs",
        "https://example.org/schema",
        "https://example.org",
    ):
        assert f"]({target})" in doc
    assert not any(line.startswith("|") for line in doc.splitlines()) and "never-export-this" not in doc
    assert main(["info", "--md", "demo-api"]) == 0
    assert capsys.readouterr().out.strip() == doc.partition("\n\n## mcx-extra-mcp")[0]
    assert main(["search", "weather", "--tag", "weather", "--sort", "url", "--md"]) == 0
    search = capsys.readouterr().out
    assert search.startswith("## mcx-extra-mcp") and doc.partition("\n\n## mcx-extra-mcp")[0] in search


@pytest.mark.parametrize("command", ["info", "catalog", "search"])
def test_json_markdown_conflict(command):
    with pytest.raises(SystemExit):
        main([command, "--md", "--json"])


def test_markdown_no_results_is_readable(capsys):
    assert main(["search", "--md", "testing-unmatched-xyz987"]) == 0
    assert capsys.readouterr().out == "No matching providers.\n"


def test_markdown_names_are_literal_and_links_preserve_destinations():
    from clitwy.markdown import link, section, text

    assert section("A [B]\n# C", text("<b> & **D**")) == ("## A \\[B\\] \\# C\n\n&lt;b&gt; &amp; \\*\\*D\\*\\*")
    assert link("Docs", "https://example.org/page(a)") == "[Docs](https://example.org/page%28a%29)"
    assert link("Docs", "http://[::1]:8080/docs") == "[Docs](http://[::1]:8080/docs)"
