# this_file: src/clitwy/opencli.py
"""Run OpenCLI from Python: find or install it, choose a Chrome profile and explain failures.

``clitwy opencli run`` is the shell form of :meth:`OpenCLI.stream`. This module runs any
OpenCLI command with whichever 2.1+ version is newest on the machine. The provider backend
in ``clitwy.backends.opencli`` is separate: it checks a pinned inventory and blocks writes.

    from clitwy.opencli import OpenCLI

    result = OpenCLI().run("hackernews", "top", "--limit", "3")
    print(result.data)
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from clitwy.core import procs
from clitwy.core.errors import ClitwyError, PrereqMissing
from clitwy.core.models import NAME, RunResult
from clitwy.runtimes import chrome, probe
from clitwy.runtimes.node import MINIMUM

PACKAGE = "@jackwener/opencli"
# The versions that find() accepts. Windows batch files, such as npm's bun.cmd, cannot take ^2.1.0.
RELEASES = f"{PACKAGE}@2.1.0 - 2"
EXTENSION = "ildkmabpimmkaediidaifkhjpohdnifk"
STORE = f"https://chromewebstore.google.com/detail/opencli/{EXTENSION}"
OLDEST = (2, 1, 0)
NEWEST = (3, 0, 0)
MAIN = Path(PACKAGE) / "dist/src/main.js"
# Commands that never need a Chrome profile, except "adapter test".
LOCAL = {"adapter", "completion", "convention-audit", "daemon", "doctor", "help", "list", "plugin", "profile", "skills"}
INSTALL_TIMEOUT = 600.0
QUERY_TIMEOUT = 30.0
RECONNECT = 8.0  # Extensions take a few seconds to return after the daemon starts.
STEADY = 3  # Equal one-second readings before trusting the list of connected profiles.
UNAVAILABLE = 69
TEMPFAIL = 75


class OpenCLIError(ClitwyError):
    """A failed command. ``code`` is OpenCLI's own, such as AUTH_REQUIRED, or one from this module."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "UNKNOWN",
        hint: str = "",
        exit_code: int = 1,
        result: RunResult | None = None,
    ) -> None:
        super().__init__(f"{message}\n{hint}" if hint else message)
        self.message = message
        self.code = code
        self.hint = hint
        self.exit_code = exit_code
        self.result = result


class ProfileError(OpenCLIError):
    """No usable Chrome profile. ``profiles`` lists the connected ones."""

    def __init__(self, message: str, *, code: str, hint: str, profiles: list[BrowserProfile]) -> None:
        super().__init__(message, code=code, hint=hint, exit_code=UNAVAILABLE)
        self.profiles = profiles


@dataclass(frozen=True)
class Installation:
    """One OpenCLI copy and the command that starts it."""

    path: Path
    version: str
    command: tuple[str, ...]


@dataclass(frozen=True)
class BrowserProfile:
    """A Chrome profile known to OpenCLI. Each one can be signed in to different accounts."""

    id: str
    alias: str | None
    connected: bool
    default: bool
    extension_version: str | None = None

    @property
    def name(self) -> str:
        return self.alias or self.id


# --------------------------------------------------------------------------- installation


def _notify(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _bun_home() -> Path:
    return Path(os.environ.get("BUN_INSTALL") or Path.home() / ".bun")


def _number(version: str) -> tuple[int, ...]:
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
    return tuple(map(int, match.groups())) if match else (0, 0, 0)


def version_of(script: Path) -> str | None:
    """The version of an OpenCLI package, or None when the file is something else."""
    try:
        package = json.loads((script.parents[2] / "package.json").read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(package, dict) or package.get("name") != PACKAGE or not script.is_file():
        return None
    return str(package.get("version"))


def compatible(version: str | None) -> bool:
    """Whether clitwy can work with this OpenCLI version."""
    return OLDEST <= _number(version or "") < NEWEST


def newer_or_equal(version: str, other: str) -> bool:
    return _number(version) >= _number(other)


def _scripts() -> list[Path]:
    """Entry points of npm and Bun installations, in PATH order. Runs nothing."""
    found = []
    for folder in map(Path, os.get_exec_path()):
        link = folder / "opencli"
        with suppress(OSError, RuntimeError):
            if link.is_symlink():
                found.append(link.resolve(strict=True))
        found.append(folder / "node_modules" / MAIN)  # npm on Windows
    found.append(_bun_home() / "install/global/node_modules" / MAIN)
    if prefix := os.environ.get("npm_config_prefix"):
        found.append(Path(prefix) / ("node_modules" if os.name == "nt" else "lib/node_modules") / MAIN)
    return list(dict.fromkeys(found))


@cache
def _node() -> str | None:
    """The full path of a recent enough Node.js, so that a caller's own PATH cannot change it."""
    return shutil.which("node") if _number(probe("node", "--version") or "") >= MINIMUM["opencli"] else None


def find_bun() -> str | None:
    """Locate Bun on PATH, in its own folder or installed from the bun-wheel package."""
    folders = [None, _bun_home() / "bin", Path(sys.executable).parent, Path.home() / ".local/bin"]
    return next((path for folder in folders if (path := shutil.which("bun", path=folder and str(folder)))), None)


def find() -> Installation | None:
    """Return the newest compatible OpenCLI on this machine. PATH order breaks ties."""
    copies = [(version, script) for script in _scripts() if (version := version_of(script))]
    usable = [copy for copy in copies if compatible(copy[0])]
    if usable:
        version, script = max(usable, key=lambda copy: _number(copy[0]))
        if node := _node():
            return Installation(script, version, (node, str(script)))
        if bun := find_bun():  # OpenCLI and its daemon also run under Bun.
            return Installation(script, version, (bun, str(script)))
        raise OpenCLIError(
            "OpenCLI needs Node.js 20.18.1 or later, or Bun",
            code="RUNTIME_MISSING",
            hint="Run: clitwy opencli setup",
            exit_code=UNAVAILABLE,
        )
    # A desktop launcher or wrapper script: the package behind it cannot be inspected.
    launcher = shutil.which("opencli")
    # cmd.exe would interpret & and % in the arguments of a batch file.
    if launcher and not copies and not launcher.lower().endswith((".cmd", ".bat")):
        return Installation(Path(launcher), probe("opencli", "--version") or "unknown", (launcher,))
    return None


def _install(argv: list[str], what: str, notify: Callable[[str], None]) -> None:
    notify(f"Installing {what}: {procs.shown(argv)}")
    try:
        # Installer output goes to stderr on failure only: stdout belongs to the command.
        result = procs.run(argv, timeout=INSTALL_TIMEOUT, check=False)
        problem = (result.stderr or result.stdout).strip() if result.exit_code else ""
    except (ClitwyError, TimeoutError) as exc:
        problem = str(exc)
    if problem:
        raise OpenCLIError(
            f"Could not install {what}: {problem}",
            code="INSTALL_FAILED",
            hint=f"Try it yourself: {procs.shown(argv)}",
            exit_code=UNAVAILABLE,
        )


def ensure_bun(notify: Callable[[str], None] = _notify) -> str:
    """Return Bun, installing the bun-wheel package from PyPI when it is missing."""
    if bun := find_bun():
        return bun
    uv = shutil.which("uv")
    argv = [uv, "tool", "install"] if uv else [sys.executable, "-m", "pip", "install"]
    _install([*argv, "bun-wheel"], "Bun", notify)
    folder = probe("uv", "tool", "dir", "--bin") if uv else None
    if bun := find_bun() or (folder and shutil.which("bun", path=folder)):
        return bun
    raise OpenCLIError(
        "Bun was installed but cannot be found",
        code="INSTALL_FAILED",
        hint="Add the folder with the bun command to PATH.",
        exit_code=UNAVAILABLE,
    )


def install(*, upgrade: bool = False, notify: Callable[[str], None] = _notify) -> Installation:
    """Return a working OpenCLI, installing it (and Bun) with Bun when needed."""
    try:
        found = find()
    except OpenCLIError:  # OpenCLI is here but nothing can run it.
        ensure_bun(notify)
        found = find()
    if found and not upgrade:
        return found
    _install([ensure_bun(notify), "install", "--global", RELEASES], "OpenCLI", notify)
    if found := find():
        return found
    raise OpenCLIError(
        "OpenCLI was installed but cannot be found",
        code="INSTALL_FAILED",
        hint=f"Look for it in {_bun_home() / 'bin'}.",
        exit_code=UNAVAILABLE,
    )


# --------------------------------------------------------------------------- Chrome


def chrome_profiles() -> list[dict]:
    """Chrome's own profiles: folder, display name and whether the extension is installed."""
    folder = {
        "Darwin": Path.home() / "Library/Application Support/Google/Chrome",
        "Windows": Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data",
    }.get(platform.system(), Path.home() / ".config/google-chrome")
    try:
        names = json.loads((folder / "Local State").read_bytes())["profile"]["info_cache"]
        return [
            {
                "folder": key,
                "name": str(value.get("name") or key),
                "extension": (folder / key / "Extensions" / EXTENSION).is_dir(),
            }
            for key, value in names.items()
        ]
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return []


def open_store(chrome_profile: str | None = None) -> None:
    """Open the extension's Web Store page, in a given Chrome profile when named."""
    browser = chrome.detect().get("chrome")
    if chrome_profile is None:
        if browser:
            subprocess.Popen([browser, STORE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(STORE)
        return
    known = chrome_profiles()
    folder = next((p["folder"] for p in known if chrome_profile in (p["folder"], p["name"])), None)
    if not browser or not folder:
        raise OpenCLIError(
            f"Chrome has no profile {chrome_profile!r}",
            code="CHROME_PROFILE_UNKNOWN",
            hint="Use one of: " + (", ".join(p["name"] for p in known) or "none found"),
            exit_code=2,
        )
    argv = [browser, f"--profile-directory={folder}", STORE]
    subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# --------------------------------------------------------------------------- commands


def _split(args: list[str]) -> tuple[str | None, list[str]]:
    """Separate a leading ``--profile NAME`` from the rest."""
    if args and args[0].startswith("--profile="):
        return args[0].partition("=")[2], args[1:]
    if len(args) > 1 and args[0] == "--profile":
        return args[1], args[2:]
    return None, args


def _browser_profile(args: list[str]) -> str | None:
    """The ``--profile`` of a browser subcommand, which OpenCLI prefers to the leading one.

    Site commands are left alone: there it can be the adapter's own option.
    """
    if args[:1] != ["browser"]:
        return None
    options = args[: args.index("--")] if "--" in args else args
    for index, option in enumerate(options):
        if option.startswith("--profile="):
            return option.partition("=")[2]
        if option == "--profile" and index + 1 < len(options):
            return options[index + 1]
    return None


def _site(args: list[str]) -> str:
    """The site a command belongs to, also for ``adapter test SITE/COMMAND``."""
    return args[2].partition("/")[0] if args[:2] == ["adapter", "test"] and len(args) > 2 else args[0]


@contextmanager
def _forwarded(process: subprocess.Popen) -> Iterator[None]:
    """Pass a request to stop clitwy on to the command, so that it never runs on alone."""
    names = [n for n in ("SIGTERM", "SIGHUP") if hasattr(signal, n)]
    if threading.current_thread() is not threading.main_thread():
        names = []
    old = {}
    for name in names:
        number = getattr(signal, name)
        if signal.getsignal(number) is not signal.SIG_IGN:  # Such as under nohup.
            old[number] = signal.signal(number, lambda received, _: process.send_signal(received))
    try:
        yield
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)


def _typed_interrupt() -> bool:
    """Whether Ctrl+C came from our terminal, which also sends it to the command."""
    if os.name != "posix":
        return True
    try:
        with open("/dev/tty") as terminal:
            return os.tcgetpgrp(terminal.fileno()) == os.getpgrp()
    except OSError:
        return False


def _may_use_browser(args: list[str]) -> bool:
    if not args or args[0].startswith("-") or (args[0] in LOCAL and args[:2] != ["adapter", "test"]):
        return False
    options = args[: args.index("--")] if "--" in args else args
    return not {"-h", "--help"} & set(options)


def _saved(site: str) -> str | None:
    """The browser profile chosen for this site with ``remember``."""
    from clitwy.secrets.profiles import get_profile

    return get_profile(f"opencli:{site}").opencli_profile if re.fullmatch(NAME, site) else None


def _failure(result: RunResult) -> OpenCLIError | None:
    """Turn OpenCLI's error envelope or a bare nonzero exit into an exception."""
    error = result.data.get("error") if isinstance(result.data, dict) and result.data.get("ok") is False else None
    if isinstance(error, dict):
        code = error.get("exitCode")
        return OpenCLIError(
            str(error.get("message") or "OpenCLI failed"),
            code=str(error.get("code") or "UNKNOWN"),
            hint=str(error.get("hint") or ""),
            exit_code=code if isinstance(code, int) and code else result.exit_code or 1,
            result=result,
        )
    if result.exit_code:
        text = (result.stderr or result.stdout).strip() or f"OpenCLI exited with {result.exit_code}"
        return OpenCLIError(text, exit_code=result.exit_code, result=result)
    return None


def _not_started(problem: Exception) -> OpenCLIError:
    return OpenCLIError(
        f"Could not start OpenCLI: {problem}",
        code="START_FAILED",
        hint="Run: clitwy opencli setup",
        exit_code=UNAVAILABLE,
    )


def _refused(problem: ClitwyError) -> OpenCLIError:
    return OpenCLIError(
        str(problem),
        code="ARGUMENT_REFUSED",
        hint="Install Node.js 20.18.1 or later, or Bun from bun.sh, so that OpenCLI does not start from a batch file.",
        exit_code=2,
    )


class OpenCLI:
    """Runs OpenCLI commands.

    profile: Chrome profile ID or alias for every command. Otherwise OPENCLI_PROFILE, the one
        saved with ``remember``, OpenCLI's default or the only connected profile is used.
    auto_install: install OpenCLI, and Bun if needed, on first use.
    env: complete environment for the commands; default the current one. OpenCLI itself is
        always looked up, and installed, with the current one.
    """

    def __init__(
        self,
        profile: str | None = None,
        *,
        auto_install: bool = True,
        env: Mapping[str, str] | None = None,
        notify: Callable[[str], None] = _notify,
    ) -> None:
        self.profile = profile
        self.auto_install = auto_install
        self.env = env
        self.notify = notify
        self._found: Installation | None = None
        self._connected: set[str] = set()  # Names already seen connected.

    @property
    def installation(self) -> Installation:
        if self._found is None:
            self._found = install(notify=self.notify) if self.auto_install else find()
        if self._found is None:
            raise OpenCLIError(
                "OpenCLI is not installed",
                code="NOT_INSTALLED",
                hint="Run: clitwy opencli setup",
                exit_code=UNAVAILABLE,
            )
        return self._found

    def _capture(self, args: list[str], timeout: float) -> RunResult:
        argv = [*self.installation.command, *args]
        try:
            return procs.run(argv, env=self.env, timeout=timeout, check=False)
        except PrereqMissing as exc:
            raise _not_started(exc) from exc
        except ClitwyError as exc:
            raise _refused(exc) from exc
        except TimeoutError:
            raise OpenCLIError(
                f"opencli {args[0]} did not finish in {timeout:g} seconds",
                code="TIMEOUT",
                hint="Its outcome is unknown. Check the site before repeating a command that changes something.",
                exit_code=TEMPFAIL,
            ) from None

    def _query(self, *args: str) -> dict:
        result = self._capture(list(args), QUERY_TIMEOUT)
        if error := _failure(result):
            raise error
        return result.data if isinstance(result.data, dict) else {}

    def run(self, *args: str, profile: str | None = None, timeout: float = 120, check: bool = True) -> RunResult:
        """Run one command and capture it. ``result.data`` holds the decoded JSON.

        Raises OpenCLIError on failure unless ``check`` is false. Never repeats a command.
        """
        given, rest = _split(list(args))
        chosen = self.choose(rest, profile or given)
        if _browser_profile(rest):
            chosen = None  # Already among the arguments.
        result = self._capture([*(["--profile", chosen] if chosen else []), *rest], timeout)
        error = _failure(result)
        if error and check:
            raise error
        return result

    def stream(self, args: list[str], *, ask: Callable[[ProfileError, str], str | None] | None = None) -> int:
        """Run one command on this terminal, as if ``opencli`` had been called directly.

        ``ask`` picks a profile when several are connected. If it returns None, OpenCLI runs
        without one and reports the problem itself.
        """
        given, rest = _split(args)
        explained = False
        try:
            chosen = self.choose(rest, given)
        except ProfileError as exc:
            if exc.code != "PROFILE_REQUIRED":
                raise
            chosen = ask(exc, rest[0]) if ask else None
            explained = ask is not None and chosen is None
        if _browser_profile(rest):
            chosen = None  # Already among the arguments.
        argv = [*self.installation.command, *(["--profile", chosen] if chosen else []), *rest]
        try:
            process = subprocess.Popen(procs.startable(argv, self.env), env=self.env)
        except OSError as exc:
            raise _not_started(exc) from exc
        except ClitwyError as exc:
            raise _refused(exc) from exc
        with process, _forwarded(process):
            while True:
                try:
                    code = process.wait()
                    break
                except KeyboardInterrupt:
                    if not _typed_interrupt():
                        process.send_signal(signal.SIGINT)
        if code == UNAVAILABLE and not explained and (advice := self.advice()):
            self.notify(advice)
        return 128 - code if code < 0 else code

    # ----------------------------------------------------------------------- profiles

    def profiles(self) -> list[BrowserProfile]:
        """Chrome profiles known to OpenCLI, connected or saved."""
        rows = self._query("profile", "list").get("profiles") or []
        return [
            BrowserProfile(
                id=row["contextId"],
                alias=row.get("alias"),
                connected=row.get("connected") is True,
                default=row.get("default") is True,
                extension_version=row.get("extensionVersion"),
            )
            for row in rows
        ]

    def _daemon(self) -> tuple[bool, set[str]]:
        """Whether the daemon has run long enough for extensions to return, and their profile IDs."""
        result = self._capture(["daemon", "status"], QUERY_TIMEOUT)
        data = result.data if isinstance(result.data, dict) else {}
        uptime = data.get("uptime")
        rows = [p for p in data.get("profiles") or [] if isinstance(p, dict) and p.get("extensionConnected")]
        return isinstance(uptime, (int, float)) and uptime >= RECONNECT, {str(p.get("contextId")) for p in rows}

    def connected(self) -> list[BrowserProfile]:
        """Connected profiles, once every extension has had time to reconnect."""
        if self._daemon()[0]:
            return self._online()
        self._capture(["doctor"], QUERY_TIMEOUT)  # Starts the daemon if it is stopped.
        seen, steady, deadline = self._online(), 1, time.monotonic() + RECONNECT
        while (steady < STEADY or not seen) and time.monotonic() < deadline:
            time.sleep(1)
            now = self._online()
            steady = steady + 1 if now == seen else 1
            seen = now
        return seen

    def _online(self) -> list[BrowserProfile]:
        return [p for p in self.profiles() if p.connected]

    def _uses_browser(self, args: list[str]) -> bool:
        """Ask OpenCLI whether a site command needs Chrome. Unknown counts as yes."""
        if args[0] in ("adapter", "auth", "browser") or len(args) < 2:
            return args[0] in ("adapter", "auth", "browser")
        result = self._capture([*args[:2], "--help", "-f", "json"], QUERY_TIMEOUT)
        return not (isinstance(result.data, dict) and result.data.get("browser") is False)

    def choose(self, args: list[str], wanted: str | None = None) -> str | None:
        """Decide which profile to pass for a command, or None to leave it to OpenCLI.

        Different profiles can hold different accounts, so this never guesses between several:
        it raises ProfileError with the choices.
        """
        env = os.environ if self.env is None else self.env
        wanted = _browser_profile(args) or wanted or self.profile
        if not _may_use_browser(args) or env.get("OPENCLI_CDP_ENDPOINT"):
            return wanted
        wanted = wanted or env.get("OPENCLI_PROFILE") or _saved(_site(args))
        if wanted in self._connected:
            return wanted
        settled, ids = self._daemon()
        if settled and (wanted in ids or (not wanted and len(ids) == 1)):
            self._connected |= ids
            return wanted
        if not self._uses_browser(args):
            return wanted
        online = self.connected()
        if not wanted and any(p.default for p in online):
            return None
        self._connected.update(name for p in online for name in (p.id, p.alias) if name)
        if wanted:
            if wanted in self._connected:
                return wanted
            # OpenCLI itself would wait a long time for a name that may not exist.
            raise ProfileError(
                f"Chrome profile {wanted!r} is not connected to OpenCLI",
                code="PROFILE_NOT_CONNECTED",
                hint=_choices(online) + "\nOpen Chrome with that profile, or choose another with --profile NAME.",
                profiles=online,
            )
        if len(online) > 1:
            raise ProfileError(
                f"{len(online)} Chrome profiles are connected to OpenCLI; choose one",
                code="PROFILE_REQUIRED",
                hint=_ways(online, _site(args)),
                profiles=online,
            )
        return online[0].id if online else None

    def find_profile(self, *args: str, match: Callable[[object], bool], timeout: float = 60) -> BrowserProfile | None:
        """Run a read-only command in each connected profile; return the first whose data matches.

        Use it to find the account that owns something. Profiles that fail, such as signed-out
        ones, are skipped.
        """
        for profile in self.connected():
            with suppress(OpenCLIError):
                if match(self.run(*args, profile=profile.id, timeout=timeout).data):
                    return profile
        return None

    def remember(self, name: str, site: str | None = None) -> BrowserProfile:
        """Use a profile from now on: for one site in clitwy, or as OpenCLI's own default."""
        profile = next((p for p in self.profiles() if name in (p.id, p.alias)), None)
        if profile is None:
            online = self.connected()
            hint = _choices(online)
            raise ProfileError(f"OpenCLI knows no profile {name!r}", code="PROFILE_UNKNOWN", hint=hint, profiles=online)
        if site is None:
            self._query("profile", "use", profile.id)
            return profile
        from clitwy.secrets.profiles import get_profile, save_profile

        saved = get_profile(f"opencli:{site}")
        save_profile(saved.model_copy(update={"opencli_profile": profile.id}))
        return profile

    # ----------------------------------------------------------------------- help

    def advice(self) -> str:
        """What to do about an unavailable browser, from the current state of the bridge."""
        try:
            online = self.connected()
        except OpenCLIError as exc:
            return f"{exc}\nTry: clitwy opencli run daemon restart"
        if len(online) > 1 and not any(p.default for p in online):
            return _ways(online, "SITE")
        if online:
            return "Chrome is connected. If the problem stays, try: clitwy opencli run daemon restart"
        installed = [p["name"] for p in chrome_profiles() if p["extension"]]
        if installed:
            return (
                "No Chrome profile is connected to OpenCLI. The extension is installed in: "
                f"{', '.join(installed)}.\nOpen Chrome with one of them and check that the extension is switched on."
            )
        return "The OpenCLI extension is not installed in Chrome. Run: clitwy opencli setup-extension"

    def setup_extension(self, *, chrome_profile: str | None = None, timeout: float = 180) -> list[BrowserProfile]:
        """Return the connected profiles, first helping to install the extension if there are none.

        With ``chrome_profile`` (a name from ``chrome_profiles``) it adds the extension to that
        profile even when others are connected.
        """
        before = self.connected()
        if before and chrome_profile is None:
            return before
        has_it = any(p["extension"] and chrome_profile in (p["folder"], p["name"]) for p in chrome_profiles())
        if before and has_it:
            self.notify(
                f"The extension is already installed in {chrome_profile}. If that profile is not listed below, "
                "open it in Chrome and check that the extension is switched on."
            )
            return before
        open_store(chrome_profile)
        self.notify(
            f"Opened {STORE}\n1. Choose Add to Chrome, then Add extension.\n"
            "2. Leave that Chrome window open. Waiting for it to connect…"
        )
        known = {p.id for p in before}
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            time.sleep(2)
            now = self._online()
            if {p.id for p in now} - known:
                return now
        raise ProfileError(
            f"No new Chrome profile connected in {timeout:g} seconds",
            code="EXTENSION_MISSING",
            hint=f"Install the extension from {STORE} and check that it is switched on in chrome://extensions.",
            profiles=before,
        )


def _choices(profiles: list[BrowserProfile]) -> str:
    return "Connected: " + (", ".join(p.name for p in profiles) or "none")


def _ways(profiles: list[BrowserProfile], site: str) -> str:
    name = profiles[0].name
    return (
        f"{_choices(profiles)}. For example, with {name}:\n"
        f"  once:           clitwy opencli run --profile {name} {site} ...\n"
        f"  for one site:   clitwy opencli use {name} --site {site}\n"
        f"  for everything: clitwy opencli use {name}\n"
        f"  this shell:     export OPENCLI_PROFILE={name}"
    )
