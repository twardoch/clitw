# this_file: tests/test_opencli_vexy.py
"""Vexy command contracts using a local process without a browser."""

import json
import sys
from pathlib import Path

import pytest

from clitwy.backends.opencli import OpenCLIBackend, runtime
from clitwy.core.errors import WriteBlocked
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
