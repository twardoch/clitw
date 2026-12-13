# this_file: src/clitwy/gui/catalog.py
"""Per-server catalog snapshot with fresh installation receipts and profile-scoped discovery."""

from collections import Counter
from math import ceil
from urllib.parse import urlencode

from starlette.requests import Request

from clitwy.core.catalog import load_catalog
from clitwy.core.models import Provider
from clitwy.services.catalog_service import CatalogService

PAGE_SIZE = 24
FACETS = ("backend", "kind", "tags", "auth", "license", "platform", "installed")


class Snapshot:
    def __init__(self) -> None:
        self.providers = load_catalog()
        self.by_name = {p.name: p for p in self.providers.values()}
        self.commands: dict[tuple[str, str], list[str]] = {}
        self.health: dict[tuple[str, str], str] = {}

    def service(self) -> CatalogService:
        return CatalogService(self.providers)

    def invalidate(self, provider_id: str) -> None:
        for cache in (self.commands, self.health):
            for key in list(cache):
                if key[0] == provider_id:
                    cache.pop(key, None)


def snapshot(request: Request) -> Snapshot:
    state = request.app.state
    if not hasattr(state, "catalog"):
        state.catalog = Snapshot()
    return state.catalog


def _values(p: Provider, installed: bool) -> dict:
    return {
        "backend": {p.backend},
        "kind": p.kind,
        "tags": set(p.tags),
        "auth": {a.kind for a in p.auth},
        "license": {p.license} if p.license else set(),
        "platform": {r.name for r in p.requires if r.kind == "platform"},
        "installed": {"true" if installed else "false"},
    }


def _card(p: Provider, installed: bool) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "backend": p.backend,
        "description": p.description,
        "license": p.license,
        "pricing": p.pricing.get("price_model"),
        "installed": installed,
        "manual": "Base URL required"
        if p.backend == "openapi" and not p.install.base
        else getattr(p.install, "reason", ""),
        "platform": [r.name for r in p.requires if r.kind == "platform"],
        "requires": [r.name + (r.version or "") for r in p.requires if r.kind != "platform"],
    }


def search(request: Request) -> dict:
    params = request.query_params
    q = params.get("q", "")
    page = int(params.get("page", "1"))
    filters = {k: params[k] for k in FACETS if params.get(k)}
    if page < 1 or filters.get("installed", "false") not in {"true", "false"}:
        raise ValueError("Invalid catalog parameters")
    catalog = snapshot(request)
    counts = {key: Counter() for key in FACETS}
    matches = []
    for row in catalog.service().search(q):
        p = catalog.by_name[row["name"]]
        installed = row["availability"] == "installed"
        values = _values(p, installed)
        # Exclude only the current facet from its counts, so alternatives remain selectable.
        missing = {key for key, choice in filters.items() if choice not in values[key]}
        if not missing:
            matches.append((p, installed))
        if len(missing) <= 1:
            for key in missing or FACETS:
                counts[key].update(values[key])
    for key, choice in filters.items():
        counts[key].setdefault(choice, 0)
    pages = max(1, ceil(len(matches) / PAGE_SIZE))
    page = min(page, pages)
    offset = (page - 1) * PAGE_SIZE

    def link(number: int) -> str:
        return "/catalog?" + urlencode(dict(filters, q=q, page=number))

    return {
        "q": q,
        "filters": filters,
        "page": page,
        "pages": pages,
        "total": len(matches),
        "facets": {key: dict(sorted(counter.items())) for key, counter in counts.items()},
        "previous_url": link(page - 1) if page > 1 else None,
        "next_url": link(page + 1) if page < pages else None,
        "providers": [_card(*match) for match in matches[offset : offset + PAGE_SIZE]],
    }
