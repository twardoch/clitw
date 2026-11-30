# this_file: hatch_build.py
"""Expose a console script for each bundled integration without importing runtime dependencies."""

import json
from pathlib import Path

from hatchling.metadata.plugin.interface import MetadataHookInterface


class ProviderScripts(MetadataHookInterface):
    def update(self, metadata: dict) -> None:
        package = Path(self.root) / "src/clitwy"
        openapi = json.loads((package / "openapi/catalog.json").read_text(encoding="utf-8"))
        names = [name for name, preset in openapi.items() if preset["base"]]
        names.extend(json.loads((package / "mcp/catalog.json").read_text()))
        scripts = {
            "clitwy": "clitwy.cli:main",
            "mcxadmin-build-mcp": "clitwy.builders:mcp_main",
            "mcxadmin-build-openapi": "clitwy.builders:openapi_main",
            "mcxadmin-auth": "clitwy.cli:auth",
            "mcxadmin-oauth": "clitwy.mcp.login:main",
        }
        for alias in [*names, "tw-groups", "tw-doctor"]:
            if alias in scripts:
                raise ValueError(f"Duplicate console script {alias}")
            scripts[alias] = "clitwy.cli:provider_main"
        metadata["scripts"] = scripts
