"""The engine uses its actual v2 membership as its cgroup parent."""

from __future__ import annotations

import ctypes
import errno
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_p6_capabilities as capabilities


@pytest.mark.parametrize(
    ("raw_membership", "components"),
    [
        (b"0::/init\n", ["init"]),
        (b"0::/\n", []),
        (b"0::/" + b"/".join([b"a" * 110] * 40) + b"\n", ["a" * 110] * 40),
    ],
)
def test_engine_uses_nonroot_membership_parent_before_owned_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw_membership: bytes, components: list[str]
) -> None:
    """Exercise the real owner flow on an isolated synthetic cgroup tree."""
    root = tmp_path / "cgroup"
    oversized = len(raw_membership) > capabilities._CGROUP_RECORD_LIMIT
    parent = root if oversized else root.joinpath(*components)
    parent.mkdir(parents=True)
    (parent / "cgroup.procs").write_text(f"{os.getpid()}\n", encoding="ascii")
    base = tmp_path / "owner"
    base.mkdir()
    monkeypatch.setattr(capabilities, "__file__", str(base / "a/b/c/capabilities.py"))
    path_open = Path.open
    original_open = os.open
    original_fstat = os.fstat
    records: list[dict[str, Any]] = []
    selected: list[int] = []

    def membership(path: Path, *args: Any, **kwargs: Any) -> Any:
        if str(path) == "/proc/self/cgroup":
            return io.BytesIO(raw_membership)
        return path_open(path, *args, **kwargs)

    def open_tree(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if oversized and path in components:
            return os.dup(kwargs["dir_fd"])
        return original_open(root if path == "/sys/fs/cgroup" else path, flags, *args, **kwargs)

    def root_owned(fd: int) -> os.stat_result:
        info = original_fstat(fd)
        values = list(info)
        values[4:6] = [0, 0]
        return os.stat_result(values)

    def fake_fstatfs(_fd: int, destination: Any) -> int:
        ctypes.cast(destination, ctypes.POINTER(ctypes.c_long))[0] = capabilities._CGROUP2_MAGIC
        return 0

    def record(_fd: int, _name: str, raw: bytes, _mode: int, _timer: int) -> None:
        records.append(json.loads(raw))

    def refuse_creation(fd: int, _name: str) -> dict[str, Any]:
        selected.append(original_fstat(fd).st_ino)
        return {"status": "REFUSED", "errno": errno.EPERM}

    monkeypatch.setattr(Path, "open", membership)
    monkeypatch.setattr(os, "open", open_tree)
    monkeypatch.setattr(os, "fstat", root_owned)
    monkeypatch.setattr(
        ctypes, "CDLL", lambda *_args, **_kwargs: SimpleNamespace(fstatfs=fake_fstatfs)
    )
    monkeypatch.setattr(capabilities, "_mkdir_engine_cgroup", refuse_creation)
    control = SimpleNamespace(_role_active=lambda _timer: None, _role_write=record)
    result = capabilities.run_engine(control, 1, None, -1, -1)
    if oversized:
        assert result["cgroup_create"] == {"status": "REFUSED_RECORD_BOUND"}
        assert not records
        assert not selected
        return
    assert result["cgroup_create"] == {"status": "REFUSED", "errno": errno.EPERM}
    assert selected == [parent.stat().st_ino]
    assert records[0]["format"] == "p6.engine-cgroup-intent.v2"
    assert records[0]["parent_components"] == components


@pytest.mark.parametrize(
    "raw",
    [
        b"1:name=systemd:/init\n",
        b"0::/../init\n",
        b"0::/init//x\n",
        b"0::/init\n0::/other\n",
        b"0::/init",
        b"0::/\xff\n",
        b"0::/nul\x00part\n",
    ],
)
def test_invalid_membership_has_no_root_fallback(raw: bytes) -> None:
    assert capabilities._cgroup_membership_components(raw) is None


def test_fence_checks_intent_when_owner_was_never_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "cgroup"
    parent = root / "init"
    parent.mkdir(parents=True)
    run = "a" * 32
    name = "p6-engine-" + run
    (parent / name).mkdir()
    info = parent.stat()
    identity = [info.st_dev, info.st_ino, info.st_mode, 0, 0]
    record = {
        "format": "p6.engine-cgroup-intent.v2",
        "run": run,
        "name": name,
        "parent": identity,
        "parent_components": ["init"],
    }
    path = tmp_path / "p6-engine-cgroup-intent.json"
    path.write_bytes(gate._role_canonical(record))
    path.chmod(0o444)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    original_open, original_stat, original_fstat = os.open, os.stat, os.fstat

    def open_tree(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        return original_open(root if path == "/sys/fs/cgroup" else path, flags, *args, **kwargs)

    def owner_zero(info: os.stat_result) -> os.stat_result:
        values = list(info)
        values[4:6] = [0, 0]
        return os.stat_result(values)

    monkeypatch.setattr(os, "open", open_tree)
    monkeypatch.setattr(os, "fstat", lambda fd: owner_zero(original_fstat(fd)))
    monkeypatch.setattr(
        os, "stat", lambda *args, **kwargs: owner_zero(original_stat(*args, **kwargs))
    )
    try:
        with pytest.raises(gate.InfraError, match="retirement unproved"):
            gate._p6_engine_fence_cgroup(directory, run)
    finally:
        os.close(directory)


@pytest.mark.parametrize(
    "case", ["intent_absent_child", "owner_v2", "legacy_v1", "mismatch", "partial", "symlink"]
)
def test_fence_preserves_parent_binding_and_legacy_records(
    case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "cgroup"
    root.mkdir()
    if case == "symlink":
        outside = tmp_path / "outside"
        outside.mkdir()
        (root / "init").symlink_to(outside, target_is_directory=True)
    parent = root if case == "legacy_v1" else root / "init"
    parent.mkdir(exist_ok=True)
    run = "a" * 32
    name = "p6-engine-" + run
    info = parent.stat()
    identity = [info.st_dev, info.st_ino, info.st_mode, 0, 0]
    version = "v1" if case == "legacy_v1" else "v2"
    record: dict[str, Any] = {
        "format": f"p6.engine-cgroup-intent.{version}",
        "run": run,
        "name": name,
        "parent": identity,
    }
    if version == "v2":
        record["parent_components"] = ["init"]
    if case != "legacy_v1":
        intent = tmp_path / "p6-engine-cgroup-intent.json"
        intent.write_bytes(b"{" if case == "partial" else gate._role_canonical(record))
        intent.chmod(0o444)
    if case in {"owner_v2", "legacy_v1", "mismatch"}:
        owner = record | {"format": f"p6.engine-cgroup-owner.{version}", "group": [1, 2, 3, 0, 0]}
        if case == "mismatch":
            owner["parent"] = [*identity[:1], identity[1] + 1, *identity[2:]]
        owner_path = tmp_path / "p6-engine-cgroup-owner.json"
        owner_path.write_bytes(gate._role_canonical(owner))
        owner_path.chmod(0o444)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    original_open, original_stat, original_fstat = os.open, os.stat, os.fstat

    def open_tree(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        return original_open(root if path == "/sys/fs/cgroup" else path, flags, *args, **kwargs)

    def owner_zero(value: os.stat_result) -> os.stat_result:
        fields = list(value)
        fields[4:6] = [0, 0]
        return os.stat_result(fields)

    monkeypatch.setattr(os, "open", open_tree)
    monkeypatch.setattr(os, "fstat", lambda fd: owner_zero(original_fstat(fd)))
    monkeypatch.setattr(
        os, "stat", lambda *args, **kwargs: owner_zero(original_stat(*args, **kwargs))
    )
    try:
        if case in {"mismatch", "partial", "symlink"}:
            with pytest.raises((gate.InfraError, OSError)):
                gate._p6_engine_fence_cgroup(directory, run)
        else:
            gate._p6_engine_fence_cgroup(directory, run)
    finally:
        os.close(directory)
