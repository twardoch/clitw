# this_file: tests/test_health.py
"""Cover account status evidence and installed launcher inventory boundaries."""

import json
import os
import time
from contextlib import nullcontext

import httpx
import pytest

from clitwy import health, health_probes
from clitwy.cli import main
from clitwy.mcp.install import cli_install
from clitwy.migrate import legacy as health_legacy


@pytest.mark.parametrize(("amount", "expected"), [("3.25", "positive"), ("0", "empty"), ("bad", "unknown")])
def test_account_response_reports_only_valid_balance_and_scoped_credentials(monkeypatch, amount, expected):
    def stream(method, url, **kwargs):
        assert method == "GET" and url == "https://api.example.test/balance"
        assert kwargs["headers"] == {"Authorization": "Bearer current"}
        assert kwargs["follow_redirects"] is False
        return nullcontext(httpx.Response(200, json={"data": {"balance": amount}, "private": "do not print"}))

    monkeypatch.setattr(health_probes.httpx, "stream", stream)
    row = health_probes.http(
        health.result("mcx-example-apik", "openapi", "key"),
        {"url": "https://api.example.test/balance", "field": "data.balance", "unit": "USD"},
        "Authorization:Bearer env:EXAMPLE_KEY",
        {"EXAMPLE_KEY"},
        {"EXAMPLE_KEY": "current", "UNRELATED_KEY": "ignore"},
        time.monotonic() + 1,
    )
    assert row["connectivity"] == "reachable"
    assert row["authentication"] == "verified"
    assert row["balance"] == expected
    assert "private" not in row and "current" not in json.dumps(row)


def test_balance_supports_account_quota_and_invalid_key_sentinel():
    row = health.result("mcx-example-mcpk", "mcp", "key")
    result = health_probes.balance(
        row,
        {"field": "quota.0.limit", "subtract": "quota.0.used", "unit": "credits"},
        {"quota": [{"limit": 10, "used": 8}]},
    )
    assert result["amount"] == "2" and result["balance"] == "positive"
    result = health_probes.balance(
        health.result("mcx-example-mcpk", "mcp", "key"),
        {"field": "credits", "invalid": -1},
        {"credits": -1},
    )
    assert result["authentication"] == "required" and result["balance"] == "unknown"


@pytest.mark.parametrize("paid", [False, True])
def test_check_octen_requires_account_read_and_makes_billable_probe_opt_in(tmp_path, monkeypatch, capsys, paid):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", str(tmp_path))
    assert cli_install(["octen"]) == 0
    capsys.readouterr()
    calls = []

    def invoke(command, args, env, deadline, **kwargs):
        calls.append(args)
        if args == health.DISCOVERY:
            return ["monitor-list", "pulse-search"], None, None
        return {"content": [{"type": "text", "text": "{}"}]}, None, None

    monkeypatch.setattr(health.mcp_probe, "invoke", invoke)
    monkeypatch.setattr(health_probes, "invoke", invoke)
    status = main(["check", "octen", "--json", *(["--allow-paid"] if paid else [])])
    (row,) = json.loads(capsys.readouterr().out)
    assert row["connectivity"] == "reachable" and row["authentication"] == "verified"
    assert row["balance"] == ("funded" if paid else "unknown")
    assert status == (0 if paid else 2)
    assert calls[:2] == [health.DISCOVERY, ["--json", "monitor-list", "--limit", "1"]]
    assert len(calls) == (3 if paid else 2)
    if paid:
        assert calls[2] == [
            "--json",
            "pulse-search",
            "--query",
            "Octen documentation",
            "--mode",
            "lite",
            "--count",
            "1",
        ]


@pytest.mark.skipif(os.name == "nt", reason="legacy shell launcher")
def test_check_lists_legacy_discovery_and_reports_unsupported_external_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", str(tmp_path))
    legacy = tmp_path / "mcx-local-mcp"
    legacy.write_text("#!/bin/sh\n# managed by mcxadmin-mcp2cli\nprintf '[\"local-tool\"]\\n'\n")
    legacy.chmod(0o700)
    unsupported = tmp_path / "mcx-unsupported"
    unsupported.write_text("#!/bin/sh\nexit 99\n")
    unsupported.chmod(0o700)
    assert main(["check", "--json"]) == 2
    legacy_result, unsupported_result = json.loads(capsys.readouterr().out)
    assert legacy_result["connectivity"] == "reachable"
    assert legacy_result["authentication"] == "not_required"
    assert unsupported_result["reason"] == "external_launcher"


@pytest.mark.parametrize(("status", "expected"), [(200, 0), (401, 1), (500, 2)])
def test_anonymous_read_outcome_preserves_reachability(monkeypatch, tmp_path, status, expected):
    probe = {"status": "passed" if status == 200 else "failed", "http_status": status}
    monkeypatch.setattr(health.api_probe, "check", lambda *args, **kwargs: probe)
    row = health.result("mcx-example-api", "openapi", "anonymous")
    report = health.api_check(row, {}, {}, {}, 1, tmp_path)
    assert report["connectivity"] == "reachable"
    assert health.outcome(report) == expected


def test_blank_legacy_launcher_has_no_binding():
    assert health_legacy.openapi("mcx-example-api", "  \n", {}) is None


@pytest.mark.parametrize("suffix", ["", "\n", "   \n"])
def test_legacy_openapi_binding_preserves_per_account_environment_template(tmp_path, suffix):
    from clitwy.openapi._catalog import providers

    spec = tmp_path / "source.json"
    spec.write_text("{}")
    body = (
        "#!/bin/sh\n# managed by mcxadmin-openapi\n"
        '  export MCX_OPENAPI_AUTH_0="Bearer ${EXAMPLE_ACCOUNT_KEY}"\n'
        '  set -- --auth-header Authorization:env:MCX_OPENAPI_AUTH_0 "$@"\n'
        f'exec mcp2cli --spec "{spec}" --base-url https://api.elevenlabs.io "$@"\n'
    )
    binding = health_legacy.openapi("mcx-elevenlabs-secondary-apik", body + suffix, {})
    assert binding["auth"] == "Authorization:Bearer env:EXAMPLE_ACCOUNT_KEY"
    assert (
        health_legacy.catalog_name("mcx-elevenlabs-secondary-apik", binding["base_url"], providers())
        == "mcx-elevenlabs-apik"
    )
    assert health_legacy.catalog_name("mcx-elevenlabs-secondary-apik", "https://api.example.test", providers()) is None


def test_bundled_metered_reads_have_no_default_live_probe():
    plans = health.catalog()
    for service in ("brave-search", "ceramic", "google-custom-search", "keiro", "langsearch"):
        plan = plans[f"mcx-{service}-apik"]
        assert plan.get("metered") or plan.get("url")
    posts = set()
    for name, plan in plans.items():
        if "url" in plan:
            assert plan["url"].startswith("https://")
            assert plan.get("method", "GET") in ("GET", "POST")
            assert plan["docs"].startswith("https://")
        if plan.get("method") == "POST":
            posts.add((name, plan["url"]))
    assert posts == {("mcx-lalal-apik", "https://www.lalal.ai/api/v1/limits/minutes_left/")}


@pytest.mark.parametrize(
    ("mode", "expected"), [("POSTPAID", "not_applicable"), ("PREPAID", "empty"), (None, "unknown")]
)
def test_runpod_zero_balance_uses_billing_mode(mode, expected):
    row = health.result("mcx-runpod-apik", "openapi", "key")
    probe = health.catalog()["mcx-runpod-apik"]
    assert health_probes.balance(row, probe, {"balanceAmount": 0, "billingMode": mode})["balance"] == expected


def test_proxy_keeps_gateway_reachability_when_upstream_socket_is_missing(tmp_path):
    row = dict(health.result("mcx-proxy-mcp", "mcp", "anonymous"), connectivity="reachable")
    report = health_probes.proxy_server(row, {"config": str(tmp_path / "cfg.json")}, time.monotonic() + 1)
    assert report["gateway_connectivity"] == "reachable"
    assert report["connectivity"] == "unknown"
