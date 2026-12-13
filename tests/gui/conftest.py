# this_file: tests/gui/conftest.py
"""Keep GUI tests and their child processes off the operating system keyring."""

import keyring
import pytest
from keyring.backends.null import Keyring


@pytest.fixture(autouse=True)
def isolated_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    monkeypatch.setattr(keyring, "get_keyring", Keyring)
