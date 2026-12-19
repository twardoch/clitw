# this_file: tests/test_opencli_vexy.py
"""Vexy command contracts using a local process without a browser."""

import json
import sys
import tomllib
from importlib.resources import files
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clitwy import api
from clitwy.backends.opencli import OpenCLIBackend, plugins, runtime
from clitwy.cli import app
from clitwy.core.errors import Unconfigured, WriteBlocked
from clitwy.core.models import Profile
from clitwy.secrets.profiles import save_profile


@pytest.fixture
def vexy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> OpenCLIBackend:
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    monkeypatch.delenv("VEXY_INVOICE_URL", raising=False)
    monkeypatch.delenv("VEXY_SALDEO_PRIVATE", raising=False)
    script = tmp_path / "fake.py"
    script.write_text("""
import json, os, sys
args = sys.argv[1:]
if args[0] == "--profile":
    assert args[1] == "office"
    args = args[2:]
if args[0] == "list":
    site = args[2]
    name = "contractor-add" if site == "vexy-saldeo" else "statement-download"
    result = {"commands": [{"command": f"{site} {name}", "access": "write" if site == "vexy-saldeo" else "read"}]}
elif "--help" in args:
    result = {"site": args[0], "name": args[1], "access": "read"}
else:
    result = {"profile": sys.argv[2]}
if "VEXY_INVOICE_URL" in os.environ:
    result["url"] = os.environ["VEXY_INVOICE_URL"]
    result["private"] = json.loads(os.environ["VEXY_SALDEO_PRIVATE"])
print(json.dumps(result))
""")
    monkeypatch.setattr(runtime, "command", lambda: [sys.executable, str(script)])
    return OpenCLIBackend()


@pytest.mark.parametrize(("site", "timeout"), [("vexy-wise", 90), ("vexy-paypal", 90), ("other", 30)])
def test_statement_download_when_running_then_allow_browser_wait(
    vexy: OpenCLIBackend, monkeypatch: pytest.MonkeyPatch, site: str, timeout: int
) -> None:
    save_profile(Profile(provider_id=f"opencli:{site}", name="work", opencli_profile="office"))
    timeouts = []
    invoke = runtime.invoke

    def observe(args, **kwargs):
        timeouts.append(kwargs["timeout"])
        return invoke(args, **kwargs)

    monkeypatch.setattr(runtime, "invoke", observe)
    result = vexy.run_plugin(site, "statement-download", [], profile="work")
    assert result.data == {"profile": "office"}
    assert timeouts == [30, 30, timeout]


def test_vexy_when_inherited_secrets_then_mask_discovery_and_output(
    vexy: OpenCLIBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VEXY_INVOICE_URL", "https://example.invalid/signed")
    monkeypatch.setenv("VEXY_SALDEO_PRIVATE", json.dumps({"nip": "fixture-number"}))
    discovery = runtime.invoke(["list", "--site", "vexy-wise"])
    execution = vexy.run_plugin("vexy-wise", "statement-download", [])
    for result in (discovery, execution):
        assert result.data["url"] == result.data["private"] == "[REDACTED]"
        assert "fixture-number" not in result.stdout and "signed" not in result.stdout


def test_vexy_when_write_then_require_permission(vexy: OpenCLIBackend) -> None:
    with pytest.raises(WriteBlocked, match="--allow-write"):
        vexy.run_plugin("vexy-saldeo", "contractor-add", ["--apply=true"])


def test_vexy_inventory_when_loaded_then_cover_pinned_sites_and_writes() -> None:
    inventory = plugins.vexy()
    pins = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text(encoding="utf-8"))
    pin = pins["opencli-plugins"]["vexy-opencli-plugins"]
    assert inventory["source"]["commit"] == pin["source_commit"]
    assert inventory["version"] == pin["version"] and inventory["npm"] == pin["npm"]
    sites = plugins.vexy_sites()
    assert len(sites) == 85 and sum(map(len, sites.values())) == 228
    assert sites["vexy-mellow"] == ["invoice-pdf", "invoices", "tasks"]
    writes = {(row["site"], row["name"]) for row in plugins.vexy_commands() if row["access"] != "read"}
    assert writes == {("vexy-saldeo", name) for name in ("contractor-add", "contractor-update", "document-fill")}
    assert all(row["access"] in {"read", "write"} for row in plugins.vexy_commands())


def test_vexy_commands_when_site_filtered_then_exact_and_validated() -> None:
    rows = plugins.vexy_commands("vexy-mellow")
    assert [row["name"] for row in rows] == ["invoice-pdf", "invoices", "tasks"]
    assert {arg["name"] for arg in rows[0]["args"]} >= {"number", "out", "url"}
    assert plugins.vexy_commands("vexy-nope") == []
    assert api.vexy_commands("vexy-mellow") == rows
    with pytest.raises(Unconfigured):
        plugins.vexy_commands("bad site")


@pytest.mark.parametrize(
    ("site", "command", "args", "expected"),
    [
        ("vexy-wise", "statement-download", [], 90),
        ("vexy-mellow", "invoice-pdf", ["--number", "DEMO-1"], 90),
        ("vexy-aws", "invoices", [], 330),
        ("vexy-aws", "invoices", ["--timeout", "60"], 90),
        ("vexy-aws", "invoices", ["--timeout=5"], 35),
        ("vexy-aws", "invoices", ["--timeout", "99999"], 3600),
        ("vexy-aws", "invoices", ["--timeout", "soon"], 330),
        ("vexy-openai", "invoices", ["--timeout", "600"], 30),
        ("other", "anything", [], 30),
    ],
)
def test_timeout_when_command_known_then_allow_its_wait(
    site: str, command: str, args: list[str], expected: float
) -> None:
    assert plugins.timeout(site, command, args) == expected


def test_vexy_cli_when_listing_then_offline_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runtime, "command", lambda: pytest.fail("the inventory must not start OpenCLI"))
    cli = CliRunner()
    rows = json.loads(cli.invoke(app, ["--json", "opencli", "vexy", "vexy-mellow"]).stdout)
    assert [row["name"] for row in rows] == ["invoice-pdf", "invoices", "tasks"]
    assert rows[1]["access"] == "read" and rows[1]["args"] == ["tab", "source"]
    text = cli.invoke(app, ["opencli", "vexy"])
    assert text.exit_code == 0 and "vexy-saldeo contractor-add\twrite" in text.stdout
    assert cli.invoke(app, ["opencli", "vexy", "vexy-nope"]).exit_code != 0
