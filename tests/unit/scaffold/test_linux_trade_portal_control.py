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
            "--label",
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
        raise RuntimeError("official native Root resource profile required")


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


def native_real_root_safe_directory_is_unchanged_and_all_held_fds_close(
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
        try:
            if window is not None:
                window.close()
            assert _fds() == before_fds
        finally:
            data.close_descriptors((parent,), primary=sys.exception())


def native_real_legacy_directory_restores_same_inode_owner_mode_and_existing_entry(
    tmp_path: Path, data: ModuleType, custody: ModuleType
) -> None:
    _root()
    if not data._has_chown():
        raise RuntimeError("actual existing CAP_CHOWN required; no capability added")
    directory = tmp_path / "data"
    directory.mkdir(mode=0o750)
    entry = directory / "existing.json"
    entry.write_bytes(b"declared test DATA")
    entry_info = entry.lstat()
    held_entry = os.open(entry, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    os.chown(directory, 1000, 1000)
    parent = os.open(tmp_path, data.DIR_FLAGS)
    window = None
    try:
        window = data.DataWindow._owned(parent, "data", custody=custody)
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
        assert os.fstat(held_entry) == entry_info
        assert window.report()["entries_preserved"] is True
        # Ctime is observed, not asserted equal to an un-restorable old timestamp.
        assert window.report()["ctime_changed"] == (before.st_ctime_ns != after.st_ctime_ns)
    finally:
        try:
            if window is not None:
                window.close()
        finally:
            data.close_descriptors((held_entry, parent), primary=sys.exception())


def native_named_replacement_survives_and_is_never_adopted_or_chowned(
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
        try:
            window.close()
        finally:
            data.close_descriptors((parent,), primary=sys.exception())


def native_foreign_entry_is_preserved_and_never_reported_as_success(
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
        try:
            window.close()
        finally:
            data.close_descriptors((parent,), primary=sys.exception())


def test_each_actual_descriptor_retires_and_primary_keeps_cleanup_cause(data: ModuleType) -> None:
    before = _fds()
    reader, writer = os.pipe()
    identities = {fd: (os.fstat(fd).st_dev, os.fstat(fd).st_ino) for fd in (reader, writer)}
    primary = ValueError("declared original failure")
    try:
        with pytest.raises(ValueError, match="declared original failure") as refused:
            data.close_descriptors((2**31 - 1, reader, writer), primary=primary)
        assert refused.value is primary
        assert isinstance(primary.__cause__, BaseExceptionGroup)
        assert any(
            isinstance(error, OSError) and error.errno == errno.EBADF
            for error in primary.__cause__.exceptions
        )
        assert "DATA_DESCRIPTOR_RETIREMENT_UNCONFIRMED" in primary.__notes__
        assert _fds() == before
    finally:
        # A failing control may leave a live original pipe. Never close a reused numeric slot.
        for fd, identity in identities.items():
            try:
                info = os.fstat(fd)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
            else:
                if (info.st_dev, info.st_ino) == identity:
                    os.close(fd)


def test_unbound_source16_program_refuses_before_any_courier_effect() -> None:
    from scripts import linux_trade_portal_control  # noqa: PLC0415 -- Newmodule stays lazy for the original registry baseline.

    with pytest.raises(RuntimeError, match="SOURCE16_FD7_DEPENDENCY_UNAVAILABLE"):
        linux_trade_portal_control.validate_source({})


def run_native_data_controls(
    directory: Path, data: ModuleType, custody: ModuleType
) -> dict[str, int | str]:
    """Four fixed real Root filesystem subjects; never ordinary pytest skip/pass credit."""
    _root()
    cases = (
        native_real_root_safe_directory_is_unchanged_and_all_held_fds_close,
        native_named_replacement_survives_and_is_never_adopted_or_chowned,
        native_foreign_entry_is_preserved_and_never_reported_as_success,
    )
    for index, run in enumerate(cases):
        target = directory / str(index)
        target.mkdir(mode=0o700)
        run(target, data)
    target = directory / "legacy"
    target.mkdir(mode=0o700)
    native_real_legacy_directory_restores_same_inode_owner_mode_and_existing_entry(
        target, data, custody
    )
    return {"profile": "OFFICIAL_NATIVE_ROOT_REQUIRED", "cases": 4}


def _window_receipt() -> dict[str, object]:
    first = {
        "dev": 1,
        "ino": 2,
        "uid": 1000,
        "gid": 1000,
        "mode": stat.S_IFDIR | 0o750,
        "ctime_ns": 100,
    }
    return {
        "before": {
            "stat": first,
            "disposition": "LEGACY",
            "xattr_names": [],
            "entry_count": 2,
            "entry_metadata_sha256": "a" * 64,
            "reader_witness": None,
        },
        "after": {**first, "ctime_ns": 101},
        "ownership_window_applied": True,
        "entries_preserved": True,
        "restored": True,
        "ctime_changed": True,
    }


def test_window_receipt_decodes_real_shape_without_claiming_native_facts() -> None:
    from scripts import linux_trade_portal_control as control  # noqa: PLC0415 -- Baseline registry must collect without the new module.

    assert control.valid_data_window(_window_receipt()) is True


@pytest.mark.parametrize(
    "field",
    [
        "ino",
        "uid",
        "gid",
        "mode",
        "ctime_ns",
        "entry_count",
        "xattr",
        "restored",
        "preserved",
        "extra",
    ],
)
def test_window_receipt_rejects_unrestored_foreign_or_unmeasured_fields(field: str) -> None:
    from scripts import linux_trade_portal_control as control  # noqa: PLC0415 -- Baseline registry must collect without the new module.

    receipt = _window_receipt()
    if field in {"ino", "uid", "gid", "mode"}:
        after = receipt["after"]
        assert isinstance(after, dict)
        after[field] += 1
    elif field == "ctime_ns":
        receipt["ctime_changed"] = False
    elif field in {"entry_count", "xattr"}:
        before = receipt["before"]
        assert isinstance(before, dict)
        before["entry_count" if field == "entry_count" else "xattr_names"] = (
            257 if field == "entry_count" else ["security.capability"]
        )
    elif field == "restored":
        receipt["restored"] = False
    elif field == "preserved":
        receipt["entries_preserved"] = False
    else:
        receipt["extra"] = True
    assert control.valid_data_window(receipt) is False
