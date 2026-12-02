"""Closed Gate registry and external metadata mechanics; DATA is no native credit."""

from __future__ import annotations

import errno
import os
import socket
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol

import pytest
from scripts import linux_gate as gate

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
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


class _Closable(Protocol):
    def close(self) -> None: ...


@contextmanager
def _native_fixture(
    data: ModuleType,
) -> Iterator[tuple[list[int], list[Callable[[], None]], list[_Closable]]]:
    """Retire all fixed native fixture resources, preserving the body primary."""
    fds: list[int] = []
    before_close: list[Callable[[], None]] = []
    windows: list[_Closable] = []
    try:
        yield fds, before_close, windows
    finally:
        primary = sys.exception()
        errors: list[BaseException] = []
        for operation in (*before_close, *(window.close for window in windows)):
            try:
                operation()
            except BaseException as error:  # noqa: BLE001 -- Actual independent cleanup must continue.
                errors.append(error)
        try:
            data.close_descriptors(tuple(fds))
        except BaseException as error:  # noqa: BLE001 -- Retain every actual FD close failure.
            errors.append(error)
        if errors:
            cleanup = BaseExceptionGroup("native fixture retirement", errors)
            if primary is not None:
                primary.add_note("NATIVE_FIXTURE_RETIREMENT_UNCONFIRMED")
                raise primary from cleanup
            raise cleanup


def native_real_root_safe_directory_is_unchanged_and_all_held_fds_close(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    before_fds = _fds()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    directory.chmod(0o755)
    with _native_fixture(data) as (fds, _before_close, windows):
        parent = os.open(tmp_path, data.DIR_FLAGS)
        fds.append(parent)
        window = data.DataWindow._owned(parent, "data")
        windows.append(window)
        before = directory.stat()
        window.activate()
        active = window.active_parent()
        fds.append(active)
        assert _identity(active) == (before.st_dev, before.st_ino)
        window.restore()
        with pytest.raises(RuntimeError):
            window.active_parent()
        after = directory.stat()
        assert (after.st_dev, after.st_ino, after.st_uid, after.st_gid, after.st_mode) == (
            before.st_dev,
            before.st_ino,
            before.st_uid,
            before.st_gid,
            before.st_mode,
        )
        assert window.report()["ownership_window_applied"] is False
    assert _fds() == before_fds


def native_real_legacy_directory_restores_same_inode_owner_mode_and_existing_entry(
    tmp_path: Path, data: ModuleType, custody: ModuleType
) -> None:
    _root()
    if not data._has_chown():
        raise RuntimeError("actual existing CAP_CHOWN required; no capability added")
    before_fds = _fds()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o750)
    directory.chmod(0o750)
    born = directory.lstat()
    with _native_fixture(data) as (fds, before_close, windows):
        held_directory = os.open(directory, data.DIR_FLAGS)
        fds.append(held_directory)
        entry = directory / "existing.json"
        entry.write_bytes(b"declared test DATA")
        entry_info = entry.lstat()
        held_entry = os.open(entry, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        fds.append(held_entry)
        parent = os.open(tmp_path, data.DIR_FLAGS)
        fds.append(parent)

        def retire_fresh_fixture() -> None:
            # Only this fresh test-owned directory, never the pre-existing /data.
            fresh = os.fstat(held_directory)
            named = os.stat("data", dir_fd=parent, follow_symlinks=False)
            assert (fresh.st_dev, fresh.st_ino) == (born.st_dev, born.st_ino)
            assert (named.st_dev, named.st_ino) == (fresh.st_dev, fresh.st_ino)
            os.fchown(held_directory, 0, 0)
            os.fchmod(held_directory, 0o700)

        before_close.append(retire_fresh_fixture)
        os.chown(directory, 1000, 1000)
        window = data.DataWindow._owned(parent, "data", custody=custody)
        windows.append(window)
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
        assert window.report()["ctime_changed"] == (before.st_ctime_ns != after.st_ctime_ns)
    assert _fds() == before_fds


def native_named_replacement_survives_and_is_never_adopted_or_chowned(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    directory.chmod(0o755)
    with _native_fixture(data) as (fds, _before_close, windows):
        parent = os.open(tmp_path, data.DIR_FLAGS)
        fds.append(parent)
        window = data.DataWindow._owned(parent, "data")
        windows.append(window)
        directory.rename(tmp_path / "original")
        directory.mkdir(mode=0o755)
        directory.chmod(0o755)
        foreign = directory.lstat()
        with pytest.raises(RuntimeError):
            window.activate()
        assert directory.lstat() == foreign
        with pytest.raises(RuntimeError):
            window.restore()
        assert directory.lstat() == foreign


def native_foreign_entry_is_preserved_and_never_reported_as_success(
    tmp_path: Path, data: ModuleType
) -> None:
    _root()
    directory = tmp_path / "data"
    directory.mkdir(mode=0o755)
    directory.chmod(0o755)
    with _native_fixture(data) as (fds, _before_close, windows):
        parent = os.open(tmp_path, data.DIR_FLAGS)
        fds.append(parent)
        window = data.DataWindow._owned(parent, "data")
        windows.append(window)
        window.activate()
        foreign = directory / "foreign.json"
        foreign.write_bytes(b"declared foreign DATA")
        before = foreign.lstat()
        with pytest.raises(RuntimeError, match="PREEXISTING_ENTRIES_CHANGED"):
            window.restore()
        assert foreign.lstat() == before
        with pytest.raises(RuntimeError):
            window.report()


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


@pytest.mark.parametrize("changed", [None, "source16", "fixture"])
def test_current_public_fixture_pins_bind_the_actual_source(changed: str | None) -> None:
    from scripts import linux_trade_portal_control as control  # noqa: PLC0415 -- Same fixed consumer.

    root = Path(__file__).resolve().parents[3]
    source = dict.fromkeys(control.EXPORT_SOURCE, b"")
    for name in (
        control.SOURCE16_FIXTURE,
        control.FIXTURE,
        "scripts/linux_trade_portal_data.py",
        "deps/locks/dash.lock",
    ):
        source[name] = (root / name).read_bytes()
    if changed is None:
        control.validate_source(source)
        return
    target = control.SOURCE16_FIXTURE if changed == "source16" else control.FIXTURE
    source[target] += b"\n"
    with pytest.raises(RuntimeError) as refused:
        control.validate_source(source)
    assert refused.value.args == ("TRADE_PORTAL_NATIVE_REFUSED",)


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


@pytest.fixture
def control() -> ModuleType:
    from scripts import linux_trade_portal_control  # noqa: PLC0415 -- Original baseline registry must still collect lazily.

    return linux_trade_portal_control


def _identity(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


def _retire_test_fds(rows: list[int], identities: dict[int, tuple[int, int]]) -> None:
    # Test cleanup is also custody-bound: never close a slot reused for a foreign FD.
    for fd in dict.fromkeys(rows):
        try:
            if _identity(fd) == identities[fd]:
                os.close(fd)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise


def test_reader_fork_refusal_closes_both_actual_socketpair_descriptors(
    data: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    anchor = os.open(tmp_path, data.DIR_FLAGS)
    before = _fds()
    peers: list[socket.socket] = []
    pair = data.socket.socketpair
    primary = OSError(errno.EAGAIN, "declared fork refusal")

    def sockets(*args: object) -> tuple[socket.socket, socket.socket]:
        left, right = pair(*args)
        peers.extend((left, right))
        return left, right

    def refuse() -> int:
        raise primary

    try:
        with monkeypatch.context() as patch:
            patch.setattr(data.socket, "socketpair", sockets)
            patch.setattr(data.os, "fork", refuse)
            with pytest.raises(OSError, match="declared fork refusal") as refused:
                data._reader(object(), anchor)  # No child/UID/namespace operation can begin.
        assert refused.value is primary
        assert _fds() == before
    finally:
        for peer in peers:
            assert isinstance(peer, socket.socket)
            peer.close()
        os.close(anchor)


@pytest.mark.parametrize("where", ["second-pipe", "fork"])
def test_launch_acquisition_refusal_retires_all_actual_pipes(
    control: ModuleType, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    reader, writer = os.pipe()
    before = _fds()
    held: list[int] = []
    identities = {fd: _identity(fd) for fd in (reader, writer)}
    pipe = os.pipe2
    primary = OSError(errno.EMFILE, "declared acquisition refusal")
    calls = 0

    def pipes(flags: int) -> tuple[int, int]:
        nonlocal calls
        calls += 1
        if calls == 2 and where == "second-pipe":
            raise primary
        result = pipe(flags)
        held.extend(result)
        identities.update({fd: _identity(fd) for fd in result})
        return result

    def refuse() -> int:
        raise primary

    try:
        with monkeypatch.context() as patch:
            patch.setattr(control.os, "pipe2", pipes)
            patch.setattr(control.os, "fork", refuse)
            with pytest.raises(OSError, match="declared acquisition refusal") as refused:
                control._launch(object(), "core", (reader,))
        assert refused.value is primary
        assert _fds() == before
    finally:
        _retire_test_fds([*held, reader, writer], identities)


def test_second_control_socketpair_refusal_retires_first_actual_pair(
    control: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _fds()
    held: list[socket.socket] = []
    pair = socket.socketpair
    primary = OSError(errno.EMFILE, "declared second socketpair refusal")
    calls = 0

    def sockets() -> tuple[socket.socket, socket.socket]:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise primary
        result = pair()
        held.extend(result)
        return result

    try:
        with monkeypatch.context() as patch:
            patch.setattr(control.socket, "socketpair", sockets)
            with pytest.raises(OSError, match="declared second socketpair refusal") as refused:
                control._control_socketpairs()
        assert refused.value is primary
        assert _fds() == before
    finally:
        for peer in held:
            peer.close()


def test_captured_parent_close_eio_retains_capture_primary_and_actual_fd_closes(
    data: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    before = _fds()
    parent = os.open(tmp_path, data.DIR_FLAGS)
    identities = {parent: _identity(parent)}
    primary = ValueError("declared capture failure")
    close = os.close

    def refuse() -> None:
        raise primary

    def closes(fd: int) -> None:
        close(fd)
        if fd == parent:
            raise OSError(errno.EIO, "declared parent close outcome")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(data.os, "close", closes)
            with pytest.raises((ValueError, OSError)) as refused:
                data._capture_parent(parent, refuse)
        assert refused.value is primary
        assert _fds() == before
        assert primary.__cause__ is not None
    finally:
        _retire_test_fds([parent], identities)


@pytest.mark.parametrize("where", ["reader", "pidfd"])
def test_launch_close_failure_keeps_primary_and_retires_other_actual_descriptors(
    control: ModuleType, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    # A genuine same-UID owned process is stopped BEFORE any native witness/UID path.
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", "import sys; sys.stdin.buffer.read(1)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    source, other = os.pipe()
    before = _fds()
    held: list[int] = []
    pidfds: list[int] = []
    identities = {fd: _identity(fd) for fd in (source, other)}
    pipe, pidfd_open, close = os.pipe2, os.pidfd_open, os.close
    primary = ValueError("declared readiness failure")
    failed = False

    def pipes(flags: int) -> tuple[int, int]:
        result = pipe(flags)
        held.extend(result)
        identities.update({fd: _identity(fd) for fd in result})
        return result

    def pidfd(pid: int, flags: int) -> int:
        result = pidfd_open(pid, flags)
        pidfds.append(result)
        identities[result] = _identity(result)
        return result

    def closes(fd: int) -> None:
        nonlocal failed
        close(fd)
        target = held[0] if where == "reader" else pidfds[0] if pidfds else -1
        if fd == target and not failed:
            failed = True
            raise OSError(errno.EIO, "declared close outcome")

    def ready(_fd: int, _timer: int) -> None:
        raise primary

    try:
        with monkeypatch.context() as patch:
            patch.setattr(control.os, "pipe2", pipes)
            patch.setattr(control.os, "fork", lambda: process.pid)
            patch.setattr(control.os, "pidfd_open", pidfd)
            patch.setattr(control.os, "close", closes)
            with pytest.raises((ValueError, OSError)) as refused:
                control._launch(SimpleNamespace(_ready=ready), "core", (source,))
        assert refused.value is primary
        assert _fds() == before
        assert primary.__cause__ is not None
    finally:
        _retire_test_fds([*held, *pidfds, source, other], identities)
        if process.stdin is not None:
            process.stdin.close()
        try:
            process.wait(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


def _partial_retirement_case(
    control: ModuleType,
    data: ModuleType,
    tmp_path: Path,
    retained: int,
    *,
    close_failure: bool = False,
) -> None:
    from scripts import linux_si9_root_control as original  # noqa: PLC0415 -- Actual original timer primitive, no Root impersonation.

    before = _fds()
    target = tmp_path / "ordinary-window"
    target.mkdir(mode=0o700)
    captured = target.stat()
    window_fd = os.open(target, data.DIR_FLAGS)
    os.fchmod(window_fd, 0o755)
    held = [os.open(tmp_path, data.DIR_FLAGS) for _ in range(3 + retained)]
    identities = {fd: _identity(fd) for fd in (window_fd, *held)}
    primary = ValueError("declared partial acquisition failure")
    restored: list[bool] = []

    class Window:
        def restore(self, *, timer: int) -> None:
            original._role_active(timer)
            for fd in held:
                with pytest.raises(OSError, match=r"\[Errno 9\]"):
                    os.fstat(fd)
            fresh = os.fstat(window_fd)
            named = target.stat()
            assert (fresh.st_dev, fresh.st_ino) == (captured.st_dev, captured.st_ino)
            assert (named.st_dev, named.st_ino) == (fresh.st_dev, fresh.st_ino)
            os.fchmod(window_fd, stat.S_IMODE(captured.st_mode))
            restored.append(True)

        def report(self) -> dict[str, bool]:
            assert restored == [True]
            return {"ordinary_owned_callback_only": True}

        def close(self) -> None:
            os.close(window_fd)

    prefixes = [SimpleNamespace(created=False, close=lambda fd=fd: os.close(fd)) for fd in held[3:]]

    close = os.close

    def closes(fd: int) -> None:
        close(fd)
        if fd == held[0]:
            raise OSError(errno.EIO, "declared retirement close outcome")

    def fail_body() -> None:
        with pytest.MonkeyPatch.context() as patch:
            if close_failure:
                patch.setattr(control.os, "close", closes)
            try:
                raise primary
            finally:
                control._retire_graph(
                    SimpleNamespace(_timer=original._timer),
                    data,
                    signals=None,
                    owner=None,
                    window=Window(),
                    prefixes=prefixes,
                    children=[],
                    sockets=[],
                    parents={"ordinary": held[0]},
                    payload=held[1],
                    directory=held[2],
                    primary=sys.exception(),
                )

    try:
        with pytest.raises((ValueError, OSError)) as refused:
            fail_body()
        assert refused.value is primary
        fresh = target.stat()
        assert (fresh.st_dev, fresh.st_ino, fresh.st_uid, fresh.st_gid) == (
            captured.st_dev,
            captured.st_ino,
            captured.st_uid,
            captured.st_gid,
        )
        if close_failure:
            assert restored == []
            assert stat.S_IMODE(fresh.st_mode) == 0o755
            assert "TRADE_PORTAL_RETIREMENT_UNCONFIRMED" in primary.__notes__
            assert isinstance(primary.__cause__, BaseExceptionGroup)
        else:
            assert restored == [True]
            assert fresh.st_mode == captured.st_mode
        assert _fds() == before
    finally:
        _retire_test_fds([window_fd, *held], identities)
        target.chmod(stat.S_IMODE(captured.st_mode))


def test_healthy_two_control_socketpairs_keep_channels_distinct_and_all_descriptors_retire(
    control: ModuleType,
) -> None:
    before = _fds()
    peers = control._control_socketpairs()
    try:
        core, deploy_core, portal, deploy_portal = peers
        assert core.send(b"c") == 1
        assert deploy_core.recv(1) == b"c"
        assert portal.send(b"p") == 1
        assert deploy_portal.recv(1) == b"p"
    finally:
        for peer in peers:
            peer.close()
    assert _fds() == before


def test_successful_capture_is_not_published_if_parent_retirement_is_unknown(
    data: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    before = _fds()
    parent = os.open(tmp_path, data.DIR_FLAGS)
    captured = os.open(tmp_path, data.DIR_FLAGS)
    identities = {fd: _identity(fd) for fd in (parent, captured)}
    retired: list[bool] = []
    close = os.close

    def close_capture() -> None:
        close(captured)
        retired.append(True)

    def closes(fd: int) -> None:
        close(fd)
        if fd == parent:
            raise OSError(errno.EIO, "declared parent close outcome")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(data.os, "close", closes)
            with pytest.raises(BaseExceptionGroup, match="data descriptor retirement"):
                data._capture_parent(parent, lambda: SimpleNamespace(close=close_capture))
        assert retired == [True]
        assert _fds() == before
    finally:
        _retire_test_fds([parent, captured], identities)


@pytest.mark.parametrize("retained", [0, 1, 4])
def test_partial_prefix_retirement_preserves_primary_and_restores_actual_owned_directory(
    control: ModuleType, data: ModuleType, tmp_path: Path, retained: int
) -> None:
    _partial_retirement_case(control, data, tmp_path, retained)


def test_partial_retirement_unknown_close_keeps_primary_all_fd_attempts_and_window_debt(
    control: ModuleType, data: ModuleType, tmp_path: Path
) -> None:
    _partial_retirement_case(control, data, tmp_path, 1, close_failure=True)


def test_close_helper_load_refusal_occurs_before_any_control_socket_effect(
    control: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _fds()
    primary = OSError(errno.EIO, "declared helper load refusal")
    pair = socket.socketpair
    peers: list[socket.socket] = []
    calls: list[bool] = []

    def load() -> None:
        raise primary

    def sockets() -> tuple[socket.socket, socket.socket]:
        if calls:
            raise OSError(errno.EMFILE, "declared second socketpair refusal")
        calls.append(True)
        result = pair()
        peers.extend(result)
        return result

    try:
        with monkeypatch.context() as patch:
            patch.setattr(control, "_data_module", load)
            patch.setattr(control.socket, "socketpair", sockets)
            with pytest.raises(OSError, match="declared helper load refusal") as refused:
                control._control_socketpairs()
        assert refused.value is primary
        assert calls == []
        assert _fds() == before
    finally:
        for peer in peers:
            peer.close()


@pytest.mark.parametrize("failure", [False, True])
def test_native_fixture_custody_uses_actual_fds_without_claiming_root_profile(
    data: ModuleType, tmp_path: Path, failure: bool
) -> None:
    before = _fds()
    reader, writer = os.pipe()
    parent = os.open(tmp_path, data.DIR_FLAGS)
    identities = {fd: _identity(fd) for fd in (reader, writer, parent)}
    primary = ValueError("declared fixture body failure")
    retired: list[int] = []

    class Window:
        def __init__(self, descriptor: int, *, refuse: bool = False) -> None:
            self.descriptor = descriptor
            self.refuse = refuse

        def close(self) -> None:
            os.close(self.descriptor)
            retired.append(self.descriptor)
            if self.refuse:
                raise OSError(errno.EIO, "declared fixture close outcome")

    def body() -> None:
        with _native_fixture(data) as (fds, _before_close, windows):
            fds.append(parent)
            windows.extend((Window(reader, refuse=failure), Window(writer)))
            if failure:
                raise primary

    try:
        if failure:
            with pytest.raises(ValueError, match="declared fixture body failure") as refused:
                body()
            assert refused.value is primary
            assert isinstance(primary.__cause__, BaseExceptionGroup)
            assert "NATIVE_FIXTURE_RETIREMENT_UNCONFIRMED" in primary.__notes__
        else:
            body()
        assert retired == [reader, writer]
        assert _fds() == before
    finally:
        _retire_test_fds([reader, writer, parent], identities)


@pytest.mark.parametrize("path", ["/", "/data"])
def test_original_native_parent_constructor_keeps_its_closed_paths_and_no_effects(
    path: str,
) -> None:

    from scripts import linux_si9_root_control as original  # noqa: PLC0415 -- Real original read-only boundary.

    before = _fds()
    with pytest.raises(original.ControlError, match="SI9_ROOT_CONTROL_REFUSED"):
        original._role_parent(Path(path))
    assert _fds() == before


def test_new_fixed_root_anchor_observes_actual_os_identity_and_closes_its_fd(
    data: ModuleType,
) -> None:
    before = _fds()
    descriptor = data._root_anchor()
    identity = _identity(descriptor)
    try:
        held = os.fstat(descriptor)
        named = Path("/").stat(follow_symlinks=False)
        assert identity == (named.st_dev, named.st_ino)
        assert (held.st_uid, held.st_gid) == (0, 0)
        assert stat.S_ISDIR(held.st_mode)
        assert held.st_mode & 0o022 == 0
    finally:
        _retire_test_fds([descriptor], {descriptor: identity})
    assert _fds() == before


@pytest.mark.parametrize("path", ["/usr/local/lib", "/opt", "/run"])
def test_original_supported_parent_constructor_still_returns_its_actual_held_inode(
    path: str,
) -> None:
    from scripts import linux_si9_root_control as original  # noqa: PLC0415 -- Actual unchanged closed resource primitive.

    before = _fds()
    descriptor = original._role_parent(Path(path))
    identity = _identity(descriptor)
    try:
        named = Path(path).stat(follow_symlinks=False)
        assert identity == (named.st_dev, named.st_ino)
    finally:
        _retire_test_fds([descriptor], {descriptor: identity})
    assert _fds() == before


def test_protected_auxiliary_helpers_load_with_cached_partial_regular_tests_package(
    tmp_path: Path,
) -> None:
    """Actual protected helpers/imports, never their Root-only positive controls."""
    control = gate._trade_portal_control_module()
    root = Path(__file__).resolve().parents[3]
    partial = tmp_path / "public-export"
    for relative in control.EXPORT_SOURCE:
        if relative.startswith("tests/"):
            target = partial / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((root / relative).read_bytes())
    assert not (partial / "tests/unit/scaffold").exists()
    assert not (partial / "tests/unit/dash").exists()
    program = r"""
import importlib, importlib.util, sys
from pathlib import Path
root, partial = map(Path, sys.argv[1:])
sys.path.insert(0, str(partial))
import tests, tests.unit
before = (list(tests.__path__), list(tests.unit.__path__))
# Restoring sys.path does not replace the cached regular packages' __path__.
sys.path[:0] = [str(root), str(root / "src")]
for name, missing in (
    ("tests.unit.scaffold.test_linux_trade_portal_control", "tests.unit.scaffold"),
    ("tests.unit.dash.test_server_inherited_tls", "tests.unit.dash"),
):
    try:
        importlib.import_module(name)
    except ModuleNotFoundError as error:
        assert error.name == missing
    else:
        raise AssertionError("partial regular package unexpectedly found protected helper")
spec = importlib.util.spec_from_file_location(
    "_actual_closed_portal", root / "scripts/linux_trade_portal_control.py"
)
assert spec is not None and spec.loader is not None
control = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = control
spec.loader.exec_module(control)
windows, tls = control._auxiliary_modules()
assert callable(windows.run_native_data_controls)
assert callable(tls.run_native_fd7_controls)
assert Path(windows.__file__).resolve() == (
    root / "tests/unit/scaffold/test_linux_trade_portal_control.py"
)
assert Path(tls.__file__).resolve() == root / "tests/unit/dash/test_server_inherited_tls.py"
assert before == (list(tests.__path__), list(tests.unit.__path__))
print("PROTECTED_AUXILIARY_IMPORTS_CONFIRMED_NO_ROOT_CONTROLS_CALLED")
"""
    from tests.support.owned_subprocess import run_owned  # noqa: PLC0415 -- Test-only runner must not be imported by the native protected helper.

    result = run_owned(
        (sys.executable, "-I", "-B", "-c", program, str(root), str(partial)),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "PROTECTED_AUXILIARY_IMPORTS_CONFIRMED_NO_ROOT_CONTROLS_CALLED"


def test_native_fixture_imports_from_exact_declared_export_without_rest_dataset(
    tmp_path: Path,
) -> None:
    """Actual closed export and original Domain parser; no native role or fake Root."""
    control = gate._trade_portal_control_module()
    root = Path(__file__).resolve().parents[3]
    exported = tmp_path / "declared-export"
    for relative in control.EXPORT_SOURCE:
        target = exported / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((root / relative).read_bytes())
    assert not (exported / "tests/unit/binance_market/rest_data").exists()
    program = r"""
import sys
from pathlib import Path
exported = Path(sys.argv[1])
sys.path[:0] = [str(exported), str(exported / "src")]
from tests.unit.service import trade_portal_native_controls as native
from trader.adapters.binance.parse_market_rest import parse_trade_tickers_24h
from trader_domain.contract_family import ContractVenue
from trader_domain.trade_display import TradeTicker24h, TradeVolumeUnit
payload = native.ticker_payload("BTCUSD_PERP")
parsed = parse_trade_tickers_24h(ContractVenue.COIN_M, [payload])
assert parsed.rejected == 0
assert len(parsed.value) == 1
tick = parsed.value[0]
assert isinstance(tick, TradeTicker24h)
assert tick.symbol == "BTCUSD_PERP"
assert tick.venue is ContractVenue.COIN_M
assert tick.volume_unit is TradeVolumeUnit.CONTRACT_BASE
print("NATIVE_DECLARED_EXPORT_IMPORT_AND_DOMAIN_DATA_CONFIRMED")
"""
    from tests.support.owned_subprocess import run_owned  # noqa: PLC0415 -- The native helper must not import the test-only session runner.

    result = run_owned(
        (sys.executable, "-I", "-B", "-c", program, str(exported)),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "NATIVE_DECLARED_EXPORT_IMPORT_AND_DOMAIN_DATA_CONFIRMED"
