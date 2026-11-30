# this_file: tests/test_uninstall.py
"""Verify persistent removal through the CLI and standalone builder."""

import json

import pytest

from clitwy.builders import _export, _outfile, openapi_main
from clitwy.cli import main
from clitwy.mcp.install import install
from clitwy.mcp.login import packaged_bindings
from clitwy.paths import provider_path, registry_dir, uninstalled_names


@pytest.mark.parametrize(
    ("service", "url"),
    [
        ("mailersend", "https://mcp.mailersend.com/mcp"),
        ("elevenlabs-tools", "https://api.elevenlabs.io/v1/mcp"),
    ],
)
def test_uninstall_mcp_removes_owned_export_and_prevents_rediscovery(tmp_path, monkeypatch, service, url):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "state"))
    name = f"mcx-{service}-mcpo"
    keep = "mcx-fixture-mcp"
    config = tmp_path / "servers.json"
    config.write_text(
        json.dumps(
            {
                "mcpServers": {
                    service: {"url": url},
                    "fixture": {"url": "https://example.org/mcp"},
                }
            }
        )
    )
    assert install(str(config), []) == 0
    exports = tmp_path / "published"
    assert _export("mcp", {name, keep}, exports) == 0
    assert {binding.name for binding in packaged_bindings()} == {name, keep}

    assert main(["uninstall", name]) == 0
    assert main(["uninstall", name]) == 0
    assert uninstalled_names() == {name}
    assert not provider_path(name).exists()
    assert not _outfile(exports, name).exists() and not _outfile(exports, name).is_symlink()
    assert _outfile(exports, keep).exists()
    assert {binding.name for binding in packaged_bindings()} == {keep}
    assert main(["run", name, "--list"]) == 127
    assert main(["mcp", "install", "--config", str(config), name]) == 1
    assert main(["mcp", "install", "--endpoint", name, "https://example.com/mcp"]) == 1

    checked = []

    def discover(source, conf, rows):
        checked.extend(rows)
        return rows

    assert install(str(config), [], discover=discover) == 0
    assert checked == [keep]
    assert set(json.loads((registry_dir() / "baked.json").read_bytes())) == {keep}


def test_uninstall_openapi_preserves_modified_wrapper_and_removes_owned_wrapper(tmp_path, monkeypatch):
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "state"))
    name = "mcx-archive-wayback-api"
    exports = tmp_path / "published"
    assert openapi_main(["--bin-dir", str(exports), name]) == 0
    wrapper = provider_path(name)
    original = wrapper.read_bytes()
    wrapper.write_bytes(b"modified")
    assert main(["uninstall", name]) == 1
    assert wrapper.read_bytes() == b"modified"
    assert not uninstalled_names()

    wrapper.write_bytes(original)
    assert main(["uninstall", name]) == 0
    assert not wrapper.exists() and not _outfile(exports, name).is_symlink()
    assert not _outfile(exports, name).exists()
    assert main(["run", name, "--list"]) == 127
    assert name not in json.loads((registry_dir() / "openapi.json").read_bytes())
