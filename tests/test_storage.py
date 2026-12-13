# this_file: tests/test_storage.py
"""State selection, safe writes and 2.x registry compatibility."""

import os
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from clitwy.core import fsutil, paths, registry


@pytest.mark.parametrize("base", [PureWindowsPath("C:/Data"), PurePosixPath("/data")])
def test_state_path_precedence(base):
    old, new = base / "old", base / "new"
    assert paths.state_path(base, False, None, None) == base / "clitwy"
    assert paths.state_path(base, True, None, None) == base / "clitw"
    assert paths.state_path(base, True, None, old) == old
    assert paths.state_path(base, True, new, old) == new


def test_home_uses_existing_legacy_directory_in_place(monkeypatch, tmp_path):
    for key in ("CLITWY_HOME", "CLITW_HOME"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert paths.home() == tmp_path / "clitwy"
    (tmp_path / "clitw").mkdir()
    assert paths.home() == tmp_path / "clitw"
    monkeypatch.setenv("CLITW_HOME", str(tmp_path / "old"))
    assert paths.home() == tmp_path / "old"
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path / "new"))
    assert paths.bin_dir() == tmp_path / "new/bin"
    assert not paths.home().exists()


def test_free_text_profile_names_stay_distinct_and_local(monkeypatch, tmp_path):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    names = ("..", "work", "WORK", "a/b", "a\\b", "🗝", "NUL")
    dirs = {paths.profile_dir("../../provider", name).resolve() for name in names}
    assert len(dirs) == len(names)
    assert all(path.is_relative_to(tmp_path / "profiles") for path in dirs)


def test_atomic_write_and_backup_when_replace_fails(monkeypatch, tmp_path):
    path = fsutil.private_dir(tmp_path / "config") / "data"
    fsutil.atomic(path, "sëcret")
    backup = fsutil.backup(path)
    assert backup.read_bytes() == path.read_bytes()
    if os.name == "posix":
        assert path.parent.stat().st_mode & 0o777 == 0o700
        assert path.stat().st_mode & 0o777 == backup.stat().st_mode & 0o777 == 0o600

    def fail(*args):
        raise PermissionError

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PermissionError):
        fsutil.atomic(path, b"new")
    assert path.read_text(encoding="utf-8") == "sëcret"
    assert set(path.parent.iterdir()) == {path, backup}


def test_registry_roundtrip_and_invalid_state(monkeypatch, tmp_path):
    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    baked = registry.binding_path("mcp")
    assert registry.records(baked) == {}
    data = {"custom": {"source_type": "mcp", "extra": ["preserved"]}}
    with registry.install_lock():
        registry.write(baked, data)
    assert registry.records(baked) == data
    baked.write_text("[]")
    with pytest.raises(TypeError):
        registry.records(baked)
    if os.name == "posix":
        link = registry.binding_path("openapi")
        link.symlink_to(baked)
        with pytest.raises(ValueError, match="symlink"):
            registry.records(link)


def test_openapi_launcher_keeps_its_own_home(monkeypatch, tmp_path):
    from clitwy.openapi.state import wrapper

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    assert b"os.environ['CLITWY_HOME']" in wrapper("mcx-demo-api")
    assert b"os.environ['CLITW_HOME']" in wrapper("mcx-demo-api", package="clitw")


def test_registry_serializes_threads(monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from filelock import Timeout

    monkeypatch.setenv("CLITWY_HOME", str(tmp_path))
    with ThreadPoolExecutor() as pool, registry.install_lock(), pytest.raises(Timeout):
        pool.submit(registry.install_lock().acquire, timeout=0).result(timeout=3)
