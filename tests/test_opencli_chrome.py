# this_file: tests/test_opencli_chrome.py
"""Run with -m chrome against an isolated Chrome profile and the pinned extension."""

import pytest

from clitwy.backends.opencli import runtime


@pytest.mark.chrome
def test_setup_when_extension_is_connected_then_skips_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runtime.webbrowser, "open", lambda url: pytest.fail("Unexpected browser navigation"))
    report = runtime.setup_extension(timeout=10)
    assert report["daemonRunning"] and report["extensionConnected"]
    assert report["cliVersion"] == runtime.PIN["version"]
