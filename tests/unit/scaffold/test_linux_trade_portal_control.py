"""Closed Gate registry and external metadata mechanics; DATA is no native credit."""

from __future__ import annotations

import errno
import os
import stat
import sys
from typing import TYPE_CHECKING

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

CASE = "core-trade-portal"
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual Linux filesystem/tool controls"
)


@pytest.fixture
def data() -> ModuleType:
    # Lazy: the baseline registry node must collect on the unchanged original Gate.
    from scripts import linux_trade_portal_data  # noqa: PLC0415 -- Baseline registry node has no new-module import.

    return linux_trade_portal_data


def test_new_graph_case_is_admitted_only_by_original_fixed_b_test_registry() -> None:
    """Baseline causal node: existing Core10 admits before the missing new case refuses."""
    old = gate.RouterJob("pytest", "B", target="test", root_control="core-trade")
    assert old.root_control == "core-trade"
    current = gate.RouterJob("pytest", "B", target="test", root_control=CASE)
    assert current.root_control == CASE
    parsed = gate._parser().parse_args(
        [
            "router-pytest",
            "GRAPH-REGISTRY-DATA",
            "--leg",
            "B",
            "--target",
            "test",
            "--root-control",
            CASE,
        ]
    )
    assert gate._router_job_of(parsed) == current


@pytest.mark.parametrize(("leg", "target"), [("A", "test"), ("B", "test2"), ("B", "test3")])
def test_new_case_never_borrows_other_phase_target_or_io_leg(leg: str, target: str) -> None:
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", leg, target=target, root_control=CASE)


@pytest.mark.parametrize(
    ("uid", "gid", "mode", "expected"),
    [(0, 0, stat.S_IFDIR | 0o755, "ROOT_SAFE"), (1000, 1000, stat.S_IFDIR | 0o750, "LEGACY")],
)
def test_only_two_declared_directory_metadata_states_are_supported_data(
    data: ModuleType, uid: int, gid: int, mode: int, expected: str
) -> None:
    assert data.data_disposition(uid, gid, mode, ()) == expected


@pytest.mark.parametrize(
    ("uid", "gid", "mode", "attrs"),
    [
        (1002, 1002, stat.S_IFDIR | 0o700, ()),
        (0, 1004, stat.S_IFDIR | 0o755, ()),
        (1000, 1000, stat.S_IFDIR | 0o755, ()),
        (0, 0, stat.S_IFDIR | 0o777, ()),
        (0, 0, stat.S_IFDIR | 0o1755, ()),
        (0, 0, stat.S_IFREG | 0o755, ()),
        (0, 0, stat.S_IFLNK | 0o755, ()),
        (False, 0, stat.S_IFDIR | 0o755, ()),
        (0, 0, stat.S_IFDIR | 0o755, ("system.posix_acl_access",)),
    ],
)
def test_unknown_metadata_or_xattr_never_receives_a_window_data(
    data: ModuleType, uid: int, gid: int, mode: int, attrs: tuple[str, ...]
) -> None:
    with pytest.raises(RuntimeError):
        data.data_disposition(uid, gid, mode, attrs)


def _root() -> None:
    if os.getresuid() != (0,) * 3 or os.getresgid() != (0,) * 3:
        pytest.skip("actual Root resource mechanics required; DATA policy tests still run")


def _fds() -> set[int]:
    result = set()
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Transient native FD inventory.
        descriptor = int(name)
        try:
            os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            continue  # The transient same-thread /proc enumerator has closed.
        result.add(descriptor)
    return result


def test_real_root_safe_directory_is_unchanged_and_all_held_fds_close(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    parent = os.open(tmp_path, data.DIR_FLAGS)
    before_fds = _fds()
    window = None
    try:
        window = data.DataWindow._owned(parent, "data")
        before = directory.stat()
        window.activate()
        window.restore()
        after = directory.stat()
        assert (after.st_dev, after.st_ino, after.st_uid, after.st_gid, after.st_mode) == (
            before.st_dev,
            before.st_ino,
            before.st_uid,
            before.st_gid,
            before.st_mode,
        )
        assert window.report()["ownership_window_applied"] is False
    finally:
        if window is not None:
            window.close()
        assert _fds() == before_fds
        os.close(parent)


def test_real_legacy_directory_restores_same_inode_owner_mode_and_existing_entry(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    if not data._has_chown():
        pytest.skip("actual existing CAP_CHOWN required; no capability added")
    capabilities = int(data._proc_fields(os.getpid())["CapEff"], 16)
    if not capabilities & ((1 << 1) | (1 << 2)):
        pytest.skip(
            "ordinary Root lacks native search; genuine capped UID1000 reader remains required"
        )
    directory = tmp_path / "data"
    directory.mkdir(mode=0o750)
    entry = directory / "existing.json"
    entry.write_bytes(b"declared test DATA")
    entry_info = entry.lstat()
    os.chown(directory, 1000, 1000)
    parent = os.open(tmp_path, data.DIR_FLAGS)
    window = None
    try:
        # A capped Root without search uses the genuine metadata reader in the native case.
        # This direct resource control refuses that unsupported profile; it never fakes the peer.
        try:
            window = data.DataWindow._owned(parent, "data")
        except PermissionError:
            pytest.skip(
                "ordinary profile has no search; official Root reader control remains required"
            )
        before = directory.stat()
        window.activate()
        changed = directory.stat()
        assert (changed.st_uid, changed.st_gid, stat.S_IMODE(changed.st_mode)) == (0, 0, 0o755)
        window.restore()
        after = directory.stat()
        assert (after.st_dev, after.st_ino, after.st_uid, after.st_gid, after.st_mode) == (
            before.st_dev,
            before.st_ino,
            before.st_uid,
            before.st_gid,
            before.st_mode,
        )
        assert entry.lstat() == entry_info
        assert window.report()["entries_preserved"] is True
        # Ctime is observed, not asserted equal to an un-restorable old timestamp.
        assert window.report()["ctime_changed"] == (before.st_ctime_ns != after.st_ctime_ns)
    finally:
        if window is not None:
            window.close()
        os.close(parent)


def test_named_replacement_survives_and_is_never_adopted_or_chowned(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    parent = os.open(tmp_path, data.DIR_FLAGS)
    window = data.DataWindow._owned(parent, "data")
    try:
        directory.rename(tmp_path / "original")
        directory.mkdir(mode=0o755)
        foreign = directory.lstat()
        with pytest.raises(RuntimeError):
            window.activate()
        assert directory.lstat() == foreign
        with pytest.raises(RuntimeError):
            window.restore()
        assert directory.lstat() == foreign
    finally:
        window.close()
        os.close(parent)


def test_foreign_entry_is_preserved_and_never_reported_as_success(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    parent = os.open(tmp_path, data.DIR_FLAGS)
    window = data.DataWindow._owned(parent, "data")
    try:
        window.activate()
        foreign = directory / "foreign.json"
        foreign.write_bytes(b"declared foreign DATA")
        before = foreign.lstat()
        with pytest.raises(RuntimeError, match="PREEXISTING_ENTRIES_CHANGED"):
            window.restore()
        assert foreign.lstat() == before
        with pytest.raises(RuntimeError):
            window.report()
    finally:
        window.close()
        os.close(parent)
