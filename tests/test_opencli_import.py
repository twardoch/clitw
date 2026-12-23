# this_file: tests/test_opencli_import.py
"""Validate the shipped OpenCLI snapshot without the upstream checkout."""

import json
from collections import Counter
from importlib.resources import files

from clitwy.core.models import Provider


def test_opencli_catalog_when_imported_then_preserves_commands() -> None:
    data = files("clitwy").joinpath("catalog/sources/opencli.json").read_bytes()
    providers = [Provider.model_validate(row) for row in json.loads(data)]
    assert len({p.id for p in providers}) == len(providers) == 176
    assert all(p.source.commit.startswith("b5f7624") and p.license == "Apache-2.0" for p in providers)
    commands = [c for p in providers for c in p.install.commands]
    assert Counter(c["access"] for c in commands) == {"read": 956, "write": 321}
    assert all(c.keys() >= {"name", "strategy", "args", "columns"} for c in commands)
