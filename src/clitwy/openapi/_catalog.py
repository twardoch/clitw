# this_file: src/clitwy/openapi/_catalog.py
"""Read the shipped provider bindings without accessing the network or local configuration."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files


@dataclass(frozen=True)
class Tool:
    name: str
    source: str
    base: str
    auth: str
    description: str
    provider_id: str | None = None


@dataclass(frozen=True)
class Probe:
    method: str
    route: str
    arguments: list[str] | str
    source: str = ""
    base: str = ""
    auth: str = "="


# These provider-specific bearer values are OAuth grants even when supplied by a caller.
_OAUTH_VARIABLES = {"DROPBOX_ACCESS_TOKEN", "EBAY_TOKEN", "RINGCENTRAL_TOKEN", "SLACK_BOT_TOKEN", "ZOOM_ACCESS_TOKEN"}


def auth_kind(binding: str) -> str:
    variables = re.findall(r"env:([A-Z][A-Z0-9_]*)", binding)
    if any("OAUTH" in variable.split("_") or variable in _OAUTH_VARIABLES for variable in variables):
        return "o"
    return "k" if variables else ""


@lru_cache(maxsize=1)
def _presets() -> dict[str, dict]:
    return json.loads(files(__package__).joinpath("catalog.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def legacy_aliases() -> dict[str, str]:
    return {old: name for name, preset in _presets().items() for old in preset["legacy"]}


@lru_cache(maxsize=1)
def providers() -> dict[str, tuple[Tool, Probe]]:
    return {
        name: (
            Tool(name, preset["source"], preset["base"], preset["auth"], preset["description"]),
            Probe(**preset["probe"]),
        )
        for name, preset in _presets().items()
    }


def catalog() -> dict[str, str]:
    """Return the descriptions of the public OpenAPI CLI presets."""
    return {name: tool.description for name, (tool, _) in providers().items()}
