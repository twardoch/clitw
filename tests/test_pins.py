# this_file: tests/test_pins.py
"""Check the upstream snapshot without requiring local checkouts."""

import re
import tomllib
from importlib.resources import files


def test_catalog_pins_cover_upstreams() -> None:
    pins = tomllib.loads(files("clitwy").joinpath("catalog/pins.toml").read_text(encoding="utf-8"))
    plugins = pins["opencli-plugins"]
    connectors = pins["thenavidm"]
    assert set(plugins) == {"opencli-plugin-flow", "opencli-plugin-gsc", "vexy-opencli-plugins"}
    assert plugins["vexy-opencli-plugins"]["npm"] == "opencli-plugin-vexy"
    assert len(connectors) == 39
    assert pins["cli-anything"]["source_commit"].startswith("34f5195")
    assert pins["mcp2cli"]["version"] == "3.9.0"
    assert pins["opencli"]["npm"] == "@jackwener/opencli"
    assert connectors["whatsapp-mcp"]["npm"] == "@thenavidm/whatsapp-mcp"
    assert connectors["instagram-mcp"]["python"] == "thenavidm-instagram-mcp"

    for pin in (pins["cli-anything"], pins["mcp2cli"], pins["opencli"], *plugins.values(), *connectors.values()):
        assert re.fullmatch(r"[0-9a-f]{40}", pin["source_commit"]), pin
        assert all(value.strip() for value in pin.values()), pin
    for name, pin in ({"opencli": pins["opencli"], "mcp2cli": pins["mcp2cli"]} | plugins | connectors).items():
        package = "python" if name in {"instagram-mcp", "mcp2cli"} else "npm"
        assert set(pin) == {"source_commit", package, "version"}, name
