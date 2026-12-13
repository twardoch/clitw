# this_file: src/clitwy/services/run_service.py
"""Run typed providers or a pre-existing 2.x private launcher."""

import subprocess
import sys
from collections.abc import Sequence

from clitwy.api import KINDS
from clitwy.backends import get_backend, resolve
from clitwy.core import procs
from clitwy.core.errors import ClitwyError
from clitwy.core.models import RunResult
from clitwy.names import UnknownProvider, resolve_provider
from clitwy.paths import bin_dir, provider_argv, provider_path, uninstalled_names
from clitwy.secrets.profiles import get_profile


def _legacy(name: str, args: Sequence[str], capture: bool) -> RunResult:
    from clitwy.core.catalog import load_catalog
    from clitwy.credentials import available_keys, saved_values

    installed = {p.stem for p in bin_dir().glob("mcx-*") if p.is_file()}
    canonical = resolve_provider(name, installed - uninstalled_names())
    try:
        argv = [*provider_argv(canonical), *args]
        if capture:
            keys = available_keys()
            secrets = set(saved_values().values())
            for provider in load_catalog().values():
                secrets.update(keys[a.env] for a in provider.auth if a.env in keys)
                secrets.update(keys[s.name] for s in provider.settings if s.secret and s.name in keys)
            return procs.run(argv, check=False, redact=secrets)
        return RunResult(exit_code=subprocess.run(argv, check=False).returncode)
    except (OSError, ValueError) as exc:
        return _failure(126, f"Cannot start {canonical}: {exc}", capture)


def run(
    name: str, args: Sequence[str] = (), *, capture: bool = False, profile: str | None = None, allow_write: bool = False
) -> RunResult:
    try:
        try:
            provider = resolve(name)
        except UnknownProvider:
            if ":" in name or profile:
                raise
            return _legacy(name, args, capture)
        selected = get_profile(provider.id, profile)
        if provider.name in uninstalled_names():
            raise UnknownProvider(f"{name} was uninstalled.")
        if allow_write:
            selected.options["allow_write"] = True
        backend = get_backend(provider.backend)
        if (
            provider.backend in KINDS
            and not getattr(provider, "_custom", False)
            and not provider_path(provider.name).exists()
            and backend.install(provider, {}).state != "succeeded"
        ):
            raise ClitwyError(f"Could not install {name}.")
        try:
            return backend.run(provider, selected, list(args), capture=capture)
        except ClitwyError as exc:
            if exc.result is None:
                raise
            if not capture:
                sys.stdout.write(exc.result.stdout)
                sys.stderr.write(exc.result.stderr)
            return exc.result
    except (ValueError, ClitwyError, OSError) as exc:
        code = 127 if isinstance(exc, UnknownProvider) else getattr(exc, "exit_code", 2)
        return _failure(code, str(exc), capture)


def _failure(code: int, message: str, capture: bool) -> RunResult:
    if not capture:
        print(message, file=sys.stderr)
    return RunResult(exit_code=code, stderr=message + "\n")
