# this_file: scripts/check_examples.py
"""Run the offline documentation examples using only the installed wheel."""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer

import httpx

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(sys.executable).parent


def check_gui(home: str, env: dict[str, str]) -> None:
    # Run the interpreter directly so Windows has no launcher process between us and the server.
    argv = [sys.executable, "-I", "-m", "clitwy", "gui", "--no-browser"]
    with subprocess.Popen(argv, cwd=home, env=env, stdout=subprocess.PIPE, text=True) as server:
        deadline = Timer(30, server.kill)
        deadline.start()
        try:
            url = server.stdout.readline().strip()
            if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/\?token=[\w-]+", url):
                raise SystemExit("GUI did not report a private loopback URL")
            response = httpx.get(url, follow_redirects=True, trust_env=False, timeout=10)
            if response.status_code != 200 or "<h1>Dashboard</h1>" not in response.text:
                raise SystemExit("GUI dashboard did not load")
        finally:
            server.terminate()
            server.wait(timeout=10)
            deadline.cancel()


def check(page: Path) -> int:
    text = page.read_text(encoding="utf-8")
    examples = re.findall(r"^```(sh|bash|python)\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    if page.name == "README.md" and (
        len(text.splitlines()) >= 200 or not {"sh", "python"} <= {lang for lang, _ in examples}
    ):
        raise SystemExit("README must contain executable shell and Python examples and stay under 200 lines")
    count = 0
    with TemporaryDirectory() as home:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLITW_", "CLITWY_", "XDG_"))}
        env.update(
            HOME=home,
            PATH=os.pathsep.join((str(BIN), os.defpath)),
            XDG_BIN_HOME=str(Path(home) / "bin"),
            XDG_DATA_HOME=str(Path(home) / "data"),
            USERPROFILE=home,
            APPDATA=home,
            LOCALAPPDATA=home,
            CLITWY_HOME=str(Path(home) / "state"),
            UV_TOOL_BIN_DIR=str(Path(home) / "bin"),
            UV_TOOL_DIR=str(Path(home) / "tools"),
            npm_config_prefix=str(Path(home) / "npm"),
            PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring",
        )
        if page.name == "README.md":
            check_gui(home, env)
            print("Verified the installed GUI dashboard on loopback")
        for lang, code in examples:
            commands = (
                [[sys.executable, "-I", "-c", code]]
                if lang == "python"
                else [shlex.split(line, comments=True) for line in code.splitlines()]
            )
            for argv in filter(None, commands):
                if lang != "python":
                    if argv[0] not in {"clitwy", "mcx"}:
                        raise SystemExit(f"{page}: unsupported example {argv}")
                    argv[0] = str(BIN / (argv[0] + (".exe" if os.name == "nt" else "")))
                subprocess.run(argv, cwd=home, env=env, check=True, stdout=subprocess.DEVNULL, timeout=30)
                count += 1
    return count


if __name__ == "__main__":
    import clitwy

    if not Path(clitwy.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise SystemExit("Expected clitwy installed in the isolated environment")
    pages = [ROOT / "README.md", *sorted((ROOT / "src_docs/md").glob("*.md"))]
    print(f"Verified {sum(map(check, pages))} installed-wheel examples")
