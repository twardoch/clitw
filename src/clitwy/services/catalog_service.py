# this_file: src/clitwy/services/catalog_service.py
"""Offline provider discovery with the existing service metadata presentation."""

from collections.abc import Collection, Mapping

from clitwy.backends.local import LocalBackend
from clitwy.core.catalog import load_catalog
from clitwy.core.models import (
    BundleInstall,
    GraphQLInstall,
    LocalInstall,
    MCPInstall,
    OpenAPIInstall,
    Profile,
    Provider,
)
from clitwy.core.registry import binding_path, records, registry_dir, uninstalled_names
from clitwy.service_info import TYPED, _fields, _merge, _record, resolve_service


def _details(provider: Provider, installed: bool) -> dict:
    name = provider.name
    custom = getattr(provider, "_custom", False)
    origin = "user" if custom else "bundled"
    availability = "installed" if installed else "user-defined" if custom else "bundled"
    spec = provider.install
    fields = {
        "info": provider.description,
        "docs": provider.docs,
        "url": provider.homepage,
        "tags": provider.tags,
        **provider.pricing,
    }
    if isinstance(spec, (MCPInstall, OpenAPIInstall)) and TYPED.fullmatch(name):
        row = _record(name, availability, origin)
        if isinstance(spec, OpenAPIInstall):
            fields["openapi"] = spec.spec
            fields["url"] = provider.homepage or spec.base
        else:
            fields["url"] = provider.homepage or spec.url
    else:
        row = {
            "name": name,
            "id": provider.id,
            "backend": provider.backend,
            "license": provider.license,
            "availability": availability,
            "kind": sorted(provider.kind),
            "auth": [a.kind for a in provider.auth],
            "sources": {},
        }
    row["aliases"] = [alias for alias in provider.legacy_names if alias != name]
    _merge(row, _fields(fields, private=custom), origin)
    changes = getattr(provider, "_overrides", set())
    edits = dict(provider.pricing) if "pricing" in changes else {}
    if "tags" in changes:
        edits["tags"] = provider.tags
    if note := getattr(provider, "note", None):
        edits["note"] = note
    _merge(row, edits, "user")
    return row


def _vendor_installed(provider: Provider, row: dict) -> bool:
    """Check local receipts without running provider diagnostics or contacting services."""
    if provider.backend == "clianything":
        from clitwy.backends.clianything.runtime import receipt

        return bool(receipt(provider))
    if provider.backend == "opencli":
        from clitwy.backends.opencli import installed
    else:
        from clitwy.backends.navidm import installed
    return installed(provider, row)


def _installed_names(providers: Mapping[str, Provider]) -> set[str]:
    graphql = records(registry_dir() / "graphql.json")
    names = {
        p.id for p in providers.values() if isinstance(p.install, GraphQLInstall) and graphql.get(p.id) == p.install.url
    }
    for backend in ("opencli", "navidm", "clianything"):
        for key, row in records(registry_dir() / f"{backend}.json").items():
            provider = providers.get(key)
            if provider and provider.backend == backend and isinstance(row, dict) and _vendor_installed(provider, row):
                names.add(key)
    for p in providers.values():
        if isinstance(p.install, BundleInstall) and names.issuperset(p.install.members):
            names.add(p.id)
    for backend in ("mcp", "openapi"):
        for name, binding in records(binding_path(backend)).items():
            if not isinstance(binding, dict):
                continue
            meta = binding.get("clitw_mcp") if backend == "mcp" else binding
            if isinstance(meta, dict) and not meta.get("hold"):
                names.add(name)
    for provider in providers.values():
        spec = provider.install
        if isinstance(spec, (LocalInstall, MCPInstall)) and spec.command:
            # A legacy launcher with the same name cannot establish a local command pin.
            names.difference_update({provider.name, *provider.launchers})
            if LocalBackend().status(provider, Profile(provider_id=provider.id)).installed:
                names.add(provider.id)
    return names - uninstalled_names()


class CatalogService:
    """Supply installed provider IDs or launcher names from the caller's registry snapshot."""

    def __init__(
        self, providers: Mapping[str, Provider] | None = None, *, installed: Collection[str] | None = None
    ) -> None:
        self.providers = load_catalog() if providers is None else providers
        self.installed = _installed_names(self.providers) if installed is None else set(installed)

    def _installed(self, p: Provider) -> bool:
        return p.id in self.installed or p.name in self.installed or bool(self.installed.intersection(p.launchers))

    def info(self, name: str) -> dict:
        if name in self.providers:
            provider = self.providers[name]
            return _details(provider, self._installed(provider))
        for p in self.providers.values():
            if name == p.name or name in p.launchers or name in p.legacy_names:
                return _details(p, self._installed(p))
        rows = {p.name: _details(p, self._installed(p)) for p in self.providers.values()}
        return resolve_service(name, rows)

    def search(
        self,
        query: str = "",
        *,
        backend: str | None = None,
        kind: str | None = None,
        tags: Collection[str] = (),
        auth: str | None = None,
        license: str | None = None,
        platform: str | None = None,
        installed: bool | None = None,
    ) -> list[dict]:
        """Match all query words and all requested facets without running any providers."""
        terms = query.casefold().split()
        required = {tag.casefold() for tag in tags}
        results = []
        for p in self.providers.values():
            if (
                (backend and backend != p.backend)
                or (kind and kind not in p.kind)
                or (license and license != p.license)
            ):
                continue
            if auth and not any(a.kind == auth for a in p.auth):
                continue
            if platform and not any(r.kind == "platform" and r.name == platform for r in p.requires):
                continue
            if required and not required.issubset(tag.casefold() for tag in p.tags):
                continue
            active = self._installed(p)
            if installed is not None and installed != active:
                continue
            row = _details(p, active)
            text = " ".join(
                [
                    p.id,
                    p.backend,
                    *p.launchers,
                    *p.legacy_names,
                    *p.tags,
                    *(v for v in row.values() if isinstance(v, str)),
                ]
            ).casefold()
            if all(word in text for word in terms):
                results.append(row)
        return sorted(results, key=lambda row: row["name"].casefold())
