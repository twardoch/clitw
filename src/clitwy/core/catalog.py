# this_file: src/clitwy/core/catalog.py
"""Read the merged offline catalog and optional personal catalog.yaml.

The overlay has a providers list of complete custom records and an overrides
mapping keyed by provider ID. Only note, tags and pricing may be overridden.
"""

from importlib.resources import files
from pathlib import Path

import yaml
from platformdirs import user_data_path
from pydantic import Field, PrivateAttr, TypeAdapter, field_validator

from clitwy.service_info import PRICING, _fields

from .models import Options, Provider, ProviderId, Record, Text


def _prices(value: Options | None) -> Options | None:
    if value and value.keys() - (PRICING & _fields(value, private=True).keys()):
        raise ValueError("Invalid pricing")
    return value


class CatalogEntry(Provider):
    _custom: bool = PrivateAttr(default=False)
    _overrides: set[str] = PrivateAttr(default_factory=set)

    note: Text | None = None


class Override(Record):
    note: Text | None = None
    tags: list[Text] | None = None
    pricing: Options | None = None

    _validate_prices = field_validator("pricing")(_prices)


class Overlay(Record):
    providers: list[CatalogEntry] = Field(default_factory=list)
    overrides: dict[ProviderId, Override] = Field(default_factory=dict)


def overlay_path() -> Path:
    current = user_data_path("com.twardoch.clitwy", appauthor=False) / "data/catalog.yaml"
    legacy = user_data_path("com.twardoch.clitw", appauthor=False) / "data/catalog.yaml"
    return legacy if not current.exists() and legacy.exists() else current


def _names(provider: Provider) -> set[str]:
    return {name.casefold() for name in (provider.id, provider.name, *provider.launchers, *provider.legacy_names)}


def _index(providers: list[CatalogEntry]) -> dict[str, CatalogEntry]:
    entries = {p.id: p for p in providers}
    if len(entries) != len(providers):
        raise ValueError("Duplicate provider ID")
    return entries


def load_catalog(overlay: Path | None = None, *, include_user: bool = True) -> dict[str, CatalogEntry]:
    """Validate all records before returning them. Never quote private overlay data on error."""
    data = files("clitwy").joinpath("catalog/providers.json").read_bytes()
    providers = TypeAdapter(list[CatalogEntry]).validate_json(data)
    if not include_user:
        return _index(providers)
    path = overlay or overlay_path()
    if overlay is None and not path.exists():
        return _index(providers)
    try:
        extra = Overlay.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        reserved = {name for p in providers for name in _names(p)}
        for provider in extra.providers:
            names = _names(provider)
            if reserved & names:
                raise ValueError("Duplicate provider name, launcher or alias")
            reserved.update(names)
            _prices(provider.pricing)
            provider._custom = True
        entries = _index(providers + extra.providers)
        for key, edit in extra.overrides.items():
            changes = edit.model_dump(exclude_none=True)
            entries[key] = entries[key].model_copy(update=changes)
            entries[key]._overrides = set(changes)
        return entries
    except (OSError, ValueError, KeyError, yaml.YAMLError, RecursionError):
        raise ValueError(
            "Invalid catalog overlay. Check provider IDs, names, aliases, notes, tags and pricing."
        ) from None
