# this_file: src/clitwy/health/__init__.py
"""Check installed provider commands using fresh discovery and catalogued account reads."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path

from clitwy.core.registry import binding_path, export_path, records

from ..credentials import available_keys, binding_variables, reviewed_openapi
from ..mcp import config as mcp
from ..mcp import probe as mcp_probe
from ..migrate import legacy as health_legacy
from ..names import resolve_provider
from ..openapi import _catalog as api
from ..openapi import probe as api_probe
from ..openapi.state import NAME, registry
from ..paths import provider_argv, provider_path, uninstalled_names
from . import probes as health_probes
from .probes import failed

DISCOVERY = ["--refresh", "--list", "--compact", "--json"]


def catalog() -> dict[str, dict]:
    return json.loads(files("clitwy").joinpath("catalog", "health.json").read_text(encoding="utf-8"))


def path_commands() -> dict[str, Path]:
    """Inventory commands using shell precedence, including launchers from older installations."""
    candidates = set()
    for directory in os.get_exec_path():
        for path in Path(directory).glob("mcx-*"):
            name = path.stem if os.name == "nt" else path.name
            if NAME.fullmatch(name):
                candidates.add(name)
    return {name: Path(path) for name in candidates if (path := shutil.which(name))}


def result(name: str, kind: str, auth_mode: str) -> dict:
    anonymous = auth_mode == "anonymous"
    return {
        "name": name,
        "kind": kind,
        "connectivity": "unknown",
        "authentication": "not_required" if anonymous else "unknown",
        "balance": "not_applicable" if anonymous else "unknown",
        "reason": "no_reviewed_probe",
    }


def mcp_check(
    row: dict,
    entry: dict | None,
    path: Path | None,
    plan: dict,
    keys: dict,
    env: dict,
    deadline: float,
    paid: bool,
    *,
    legacy: dict | None = None,
) -> dict:
    name = row["name"]
    meta = entry["clitw_mcp"] if entry else {}
    if entry:
        from ..mcp.install import owned

        wrapper = provider_path(name)
        if not wrapper.is_file() or not owned(name, entry, wrapper):
            return failed(row, "unmanaged_wrapper")
        conf, configured = mcp.read_config(meta["config"], name)
        configured = configured.get(name)
        if configured is None:
            return failed(row, "removed")
        if meta.get("hold") or mcp.held(configured):
            return failed(row, "disabled_or_quarantined")
        connection = mcp.endpoint(configured, conf, source=meta["config"])
        if mcp.connection_pin(*connection) != meta["pin"]:
            return failed(row, "endpoint_changed")
        command = provider_argv(name)
    else:
        command = [str(path)]

    tools, reason, status = mcp_probe.invoke(command, DISCOVERY, env, deadline)
    row["operation"] = "tools/list"
    if reason:
        return failed(row, reason, status)
    if not isinstance(tools, list) or not all(isinstance(tool, str) and tool for tool in tools):
        return failed(row, "invalid_tool_list")
    if not tools:
        return failed(row, "empty_tool_list")

    row.update(connectivity="reachable", reason="discovery_only", tool_count=len(tools))
    if meta.get("mode") == "proxy" or (legacy or {}).get("mode") == "proxy":
        return health_probes.proxy_server(row, legacy or meta, deadline)
    if legacy and plan.get("tool"):
        return health_probes.mcp_tool(row, plan, tools, command, env, deadline, paid)
    if (
        entry
        and plan.get("tool")
        and connection[0] == "direct"
        and connection[1] == mcp.presets().get(name, {}).get("url")
    ):
        return health_probes.mcp_tool(row, plan, tools, command, env, deadline, paid)
    if meta.get("config") != "catalog" or meta.get("mode") != "direct":
        return row
    if plan.get("url"):
        return health_probes.http(row, plan, "", mcp.auth_variables(mcp.presets()[name]), keys, deadline)
    if row["authentication"] != "not_required":
        if missing := mcp.auth_variables(mcp.presets()[name]) - keys.keys():
            row.update(authentication="required", reason="missing_credential", missing_variables=sorted(missing))
        else:
            _, _, unsigned = mcp_probe.invoke(command, DISCOVERY, dict(env, CLITW_MCP_ANONYMOUS_CHECK="1"), deadline)
            if unsigned in (401, 403):
                row.update(authentication="verified", reason="authenticated_discovery")
    return row


def api_check(
    row: dict, entry: dict, plan: dict, keys: dict, timeout: float, work: Path, *, legacy_name: str | None = None
) -> dict:
    name = legacy_name or row["name"]
    auth = entry.get("auth", "")
    preset = api.providers().get(name)
    probe_auth = preset[1].auth if preset and entry.get("preset") else "="
    expected_keys = binding_variables(auth)
    if not legacy_name and probe_auth != "=":
        expected_keys |= binding_variables(probe_auth)
    if plan.get("url") and legacy_name:
        return health_probes.http(row, plan, auth, expected_keys, keys, time.monotonic() + timeout)
    if plan.get("url") and reviewed_openapi(name, entry):
        import hashlib

        wrapper = provider_path(name)
        if (
            wrapper.is_symlink()
            or not wrapper.is_file()
            or hashlib.sha256(wrapper.read_bytes()).hexdigest() != entry.get("wrapper_sha256")
        ):
            return failed(row, "unmanaged_wrapper")
        return health_probes.http(row, plan, auth, expected_keys, keys, time.monotonic() + timeout)
    if plan.get("metered"):
        return failed(row, "metered_read_skipped")
    probe = api_probe.check(name, entry, keys, None, timeout, work, verify_auth=True, legacy=legacy_name is not None)
    code = probe.get("http_status")
    if code is not None:
        row.update(http_status=code, connectivity="reachable")
    if operation := probe.get("operation"):
        row["operation"] = operation
    if probe["status"] == "passed":
        row["reason"] = "reviewed_read"
        if probe.get("auth_verified"):
            row.update(authentication="verified", reason="authenticated_read")
        elif missing := expected_keys - keys.keys():
            row.update(authentication="required", reason="missing_credential", missing_variables=sorted(missing))
        return row
    if probe["status"] == "skipped":
        return row
    reason = "connection_failed" if probe.get("network_error") in ("ConnectError", "gaierror") else "read_failed"
    return failed(row, reason, code)


def check(
    name: str,
    entries: tuple[dict | None, dict | None, Path | None],
    plans: dict,
    legacy_profiles: dict,
    keys: dict,
    env: dict,
    timeout: float,
    tmp: Path,
    paid: bool,
) -> dict:
    api_entry, mcp_entry, path = entries
    plan = plans.get(name, {})
    if api_entry is not None:
        preset = api.providers().get(name)
        probe_auth = preset[1].auth if preset and api_entry.get("preset") else ""
        mode = api.auth_kind(api_entry.get("auth", "")) or api.auth_kind(probe_auth)
        row = result(name, "openapi", "key" if mode == "k" else "oauth" if mode == "o" else "anonymous")
    elif mcp_entry is not None:
        row = result(name, "mcp", mcp_entry["clitw_mcp"]["auth_mode"])
    else:
        row = result(name, "external", "unknown")
    try:
        # A foreign path can shadow a managed provider with the same name.
        if path and not _current_launcher(name, path, api_entry, mcp_entry):
            return external_check(path, name, plans, legacy_profiles, keys, env, timeout, tmp, paid)
        if api_entry is not None:
            return api_check(row, api_entry, plan, keys, timeout, tmp / name)
        if mcp_entry is not None:
            return mcp_check(row, mcp_entry, path, plan, keys, env, time.monotonic() + timeout, paid)
        return row
    except (OSError, ValueError, TypeError, KeyError):
        return failed(row, "invalid_installation")


def external_check(
    path: Path, name: str, plans: dict, profiles: dict, keys: dict, env: dict, timeout: float, tmp: Path, paid: bool
) -> dict:
    with path.open("rb") as launcher:
        script = launcher.read(16385).decode(errors="replace")
    signature = script.splitlines()[:3]
    profile = profiles.get(name, {})
    if "# managed by mcxadmin-mcp2cli" in signature:
        meta = profile.get("mcx_mcp", {})
        preset = mcp.presets().get(name, {})
        auth = preset.get("auth_mode", "unknown") if preset else "anonymous" if name.endswith("-mcp") else "unknown"
        row = result(name, "external_mcp", auth)
        plan = (
            plans.get(name, {}) if meta.get("mode") == "direct" and profile.get("source") == preset.get("url") else {}
        )
        return mcp_check(row, None, path, plan, keys, env, time.monotonic() + timeout, paid, legacy=meta)
    if "# managed by mcxadmin-openapi" in signature and len(script) <= 16384:
        row = result(name, "legacy_openapi", "unknown")
        if entry := health_legacy.openapi(name, script, profiles):
            plan = plans.get(name, {})
            if plan.get("base_pattern") and re.fullmatch(plan["base_pattern"], entry["base_url"].rstrip("/")):
                scoped = dict(plan, url=entry["base_url"].rstrip("/") + plan["route"])
                auth = entry["auth"]
                return health_probes.http(row, scoped, auth, binding_variables(auth), keys, time.monotonic() + timeout)
            canonical = health_legacy.catalog_name(name, entry["base_url"], api.providers())
            if canonical:
                mode = api.auth_kind(entry["auth"])
                row = result(name, "legacy_openapi", "anonymous" if not mode else mode)
                return api_check(
                    row,
                    dict(entry, preset=True),
                    plans.get(canonical, {}),
                    keys,
                    timeout,
                    tmp / name,
                    legacy_name=canonical,
                )
        return failed(row, "unmatched_legacy_binding")
    plan = plans.get(name, {})
    if plan.get("marker") and plan["marker"] in script.splitlines()[:12] and plan.get("url"):
        row = result(name, "external", "key")
        return health_probes.http(row, plan, "", binding_variables(plan["auth"]), keys, time.monotonic() + timeout)
    return result(name, "external", "unknown") | {"reason": "external_launcher"}


def _current_launcher(name: str, path: Path, api_entry: dict | None, mcp_entry: dict | None) -> bool:
    if api_entry is None and mcp_entry is None:
        return False
    if path.resolve() == provider_path(name).resolve():
        return True
    from ..builders import _identity, _packaged

    kind = "openapi" if api_entry is not None else "mcp"
    recorded = records(export_path(kind)).get(str(path.parent.resolve()), {}).get(name)
    if recorded and recorded == _identity(path, provider_path(name)):
        return True
    if os.name == "nt":
        return _packaged(name, path)
    # Managed bin exports are receipt-verified copies of the wrapper, or package console scripts.
    if path.stat().st_size > 16384:
        return False
    body = path.read_bytes()
    target = provider_path(name)
    return (target.is_file() and body == target.read_bytes()) or (
        b"from clitwy.cli import provider_main" in body and b"sys.exit(provider_main())" in body
    )


def probe_reports(
    selectors: list[str],
    *,
    profile: str | None = None,
    env_file: Path | None = None,
    timeout: float = 25,
    jobs: int = 8,
    allow_paid: bool = False,
) -> Iterator[dict]:
    from clitwy.backends import get_backend, resolve
    from clitwy.core.catalog import load_catalog
    from clitwy.secrets.profiles import get_env, get_profile, resolve_env
    from clitwy.services import health_service

    if not math.isfinite(timeout) or timeout <= 0 or not 1 <= jobs <= 16:
        raise ValueError("use a positive finite timeout and 1–16 jobs")
    try:
        installed_api = registry()
        installed_mcp = {n: r for n, r in records(binding_path("mcp")).items() if "clitw_mcp" in r}
        paths = path_commands()
        legacy_profiles = health_legacy.baked()
        removed = uninstalled_names()
        plans = catalog()
        keys = {key: value for key, value in available_keys(env_file).items() if value}
    except (OSError, ValueError, TypeError):
        raise ValueError("could not load installed providers, probe catalog or credentials") from None
    candidates = {
        name for name in installed_api.keys() | installed_mcp.keys() | paths.keys() if NAME.fullmatch(name)
    } - removed
    aliases = {**api.legacy_aliases(), **mcp.legacy_aliases()}
    extra = {}
    names = set()
    for name in selectors:
        try:
            names.add(resolve_provider(name, candidates, aliases))
        except ValueError:
            provider = resolve(name)
            if provider.name in candidates:
                names.add(provider.name)
            else:
                extra[provider.id] = provider
    if not selectors:
        names = candidates
        extra = {p.id: p for p in health_service.installed() if p.name not in names}
    if not names and not extra:
        raise ValueError("no installed mcx- providers found")
    if allow_paid and not selectors:
        raise ValueError("--allow-paid requires explicit provider names")
    env = dict(
        os.environ, CI="1", CLITWY_MCP_NONINTERACTIVE="1", CLITW_MCP_NONINTERACTIVE="1", MCX_MCP_NONINTERACTIVE="1"
    )
    env.pop("CLITW_MCP_ANONYMOUS_CHECK", None)
    if env_file:
        env["CLITWY_DOTENV"] = env["CLITW_DOTENV"] = str(env_file.resolve())
    global_env = get_env()

    providers = {p.name: p for p in load_catalog().values() if p.backend in ("mcp", "openapi")}

    def probe(name: str, tmp: Path) -> dict:
        entries = installed_api.get(name), installed_mcp.get(name), paths.get(name)
        provider = providers.get(name)
        local_keys, local_env = keys, env
        if provider and (not entries[2] or _current_launcher(name, entries[2], *entries[:2])):
            selected = get_profile(provider.id, profile)
            if profile or selected.name != "default" or selected.env or global_env:
                if not get_backend(provider.backend).status(provider, selected).installed:
                    raise ValueError(f"No matching installed receipt for {name}")
                values, _ = resolve_env(provider, selected, env_file)
                local_keys = {**keys, **values}
                local_env = {**values, **env, "CLITWY_PROVIDER_ID": provider.id, "CLITWY_PROFILE": selected.name}
        elif profile:
            raise ValueError(f"No managed profile for {name}")
        return check(name, entries, plans, legacy_profiles, local_keys, local_env, timeout, tmp, allow_paid)

    with (
        tempfile.TemporaryDirectory(prefix="clitwy-health-") as directory,
        concurrent.futures.ThreadPoolExecutor(jobs) as pool,
    ):
        futures = [pool.submit(probe, name, Path(directory)) for name in sorted(names)]
        futures.extend(pool.submit(health_service.check, p, profile) for p in extra.values())
        for done in concurrent.futures.as_completed(futures):
            yield done.result()


def main(argv: list[str], *, profile: str | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clitwy check", description=__doc__)
    parser.add_argument("names", metavar="NAME", nargs="*", help="installed names or aliases (default: all)")
    parser.add_argument("--json", action="store_true", help="emit a JSON array")
    parser.add_argument("--env-file", type=Path, help="dotenv credentials (exported values take precedence)")
    parser.add_argument("--timeout", type=float, default=25, help="seconds per provider")
    parser.add_argument("--jobs", type=int, default=8, help="concurrent providers (1–16)")
    parser.add_argument("--allow-paid", action="store_true", help="allow catalogued billable balance checks")
    parser.add_argument("--profile", default=profile, help=argparse.SUPPRESS)
    opts = parser.parse_args(argv)
    reports = []
    try:
        for row in probe_reports(
            opts.names,
            profile=opts.profile,
            env_file=opts.env_file,
            timeout=opts.timeout,
            jobs=opts.jobs,
            allow_paid=opts.allow_paid,
        ):
            reports.append(row)
            if not opts.json:
                amount = f" ({row['amount']} {row['unit']})" if "amount" in row else ""
                print(
                    f"{row['name']}  connection={row['connectivity']}  auth={row['authentication']}  "
                    f"balance={row['balance']}{amount}  {row['reason']}",
                    flush=True,
                )
    except ValueError as exc:
        parser.error(str(exc))
    if opts.json:
        print(json.dumps(sorted(reports, key=lambda report: report["name"]), indent=2))
    counts = Counter(map(outcome, reports))
    print(
        f"{len(reports)} checked, {counts[0]} verified, {counts[1]} failed, {counts[2]} inconclusive",
        file=sys.stderr,
    )
    return 1 if counts[1] else 2 if counts[2] else 0


def outcome(row: dict) -> int:
    connection, auth, balance = (row[k] for k in ("connectivity", "authentication", "balance"))
    if (
        connection == "unreachable"
        or auth in ("required", "denied")
        or balance == "empty"
        or row.get("http_status") == 402
    ):
        return 1
    if (
        connection == "reachable"
        and row["reason"]
        in (
            "discovery_only",
            "authenticated_discovery",
            "reviewed_read",
            "authenticated_read",
            "account_read",
            "proxy_upstream_ready",
            "billable_read_succeeded",
        )
        and auth in ("verified", "not_required")
        and balance in ("positive", "funded", "not_applicable")
    ):
        return 0
    return 2
