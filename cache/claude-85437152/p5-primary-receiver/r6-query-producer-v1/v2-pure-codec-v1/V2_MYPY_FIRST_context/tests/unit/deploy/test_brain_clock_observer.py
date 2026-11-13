"""CLOCK owner tests. Fake native facts below are explicitly synthetic DATA.

Real socket tests qualify only bounded Unix transport/FD handling, not UID1120,
Root source custody, native namespace rights, account authority or readiness.
"""

# ruff: noqa: INP001 -- Existing standalone deploy test namespace.
from __future__ import annotations

import array
import hashlib
import json
import os
import select
import signal
import socket
import struct
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from deploy.router import brain_clock_probe as probe
from deploy.router import brain_root_policy as policy_module
from deploy.router import brain_spawn_helper as helper
from deploy.router import supervisor as kernel

from trader_domain.clock import SystemClock

_NONCE = "a" * 64
_BOOT = "00000000-0000-0000-0000-000000000001"
_BASE = (((1, 2, 3), (1, 4, 5), (1, 6, 7)), 11)


class _Clock:
    def monotonic_ns(self) -> int:
        return 100


def _observation() -> helper.ClockObservation:
    return helper.ClockObservation(_NONCE, 234, 1120, 11, _BOOT, "time:[42]", 99, 1, 4, 1, 6)


@dataclass
class _Operation:
    closed: bool = False
    aborts: int = 0
    result: helper.ClockObservation | None = None

    @property
    def descriptors(self) -> tuple[int, ...]:
        return ()

    def abort(self) -> None:
        self.aborts += 1

    def poll(self) -> helper.ClockObservation | None:
        return self.result


def test_metadata_worker_death_keeps_slot_until_actual_operation_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic terminal facts: EOF/reap alone never certify descendant cleanup."""
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    calls: list[int] = []
    operation = _Operation()
    worker = helper._WorkerLease(first, phase=helper._WorkerPhase.METADATA, operation=operation)
    workers = {123: worker}

    def waited(pid: int, _flags: int) -> tuple[int, int]:
        calls.append(pid)
        return pid, 9

    monkeypatch.setattr(os, "waitpid", waited)
    try:
        helper._reap_workers(workers, _Clock())
        assert len(workers) == 1
        assert worker.wait_status == 9
        assert operation.aborts > 0
        assert calls == [123]
        operation.closed = True
        helper._reap_workers(workers, _Clock())
        assert workers == {}
        assert calls == [123]  # Never wait/kill a reused numerical worker PID.
    finally:
        first.close()
        second.close()


def test_stop_never_restarts_metadata_cleanup_budget_or_discards_unclosed_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic scheduling only; no native PID/UID signals or wait facts claimed."""
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    operation = _Operation()
    worker = helper._WorkerLease(
        first,
        phase=helper._WorkerPhase.METADATA,
        operation=operation,
        cleanup_deadline=150,
        wait_status=9,
    )
    workers = {123: worker}
    budgets: list[int] = []

    def waited(_workers: object, _clock: object, budget: int) -> bool:
        budgets.append(budget)
        return False

    monkeypatch.setattr(helper, "_wait_workers", waited)
    try:
        with pytest.raises(helper.HeldError, match="cleanup not confirmed"):
            helper._stop_workers(workers, _Clock())
        assert budgets == [50, 50]
        assert workers == {123: worker}
        assert worker.metadata_failed
        assert operation.aborts > 0
        assert not operation.closed
    finally:
        first.close()
        second.close()


def test_metadata_result_cannot_precede_genuine_operation_terminal_state() -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    operation = _Operation(result=_observation())
    worker = helper._WorkerLease(
        first, phase=helper._WorkerPhase.METADATA, operation=operation, deadline=200
    )
    second.setblocking(False)  # noqa: FBT003 -- Native socket flag API.
    try:
        helper._poll_metadata(worker, _Clock())
        assert worker.metadata_failed
        assert not worker.metadata_sent
        with pytest.raises(BlockingIOError):
            second.recv(1024)
        assert worker.operation is operation
        assert not operation.closed
    finally:
        first.close()
        second.close()


@pytest.mark.parametrize("uid", [0, 1120, 1108])
def test_metadata_phase_never_reinterprets_unapproved_cli_uid_notice(uid: int) -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        second.send(struct.pack("=I", uid))
        worker = helper._WorkerLease(first)
        with pytest.raises(helper.HeldError, match="UID outside"):
            helper._record_worker_uid(worker, acknowledge=True)
        assert worker.phase is helper._WorkerPhase.WAITING_UID
        assert worker.operation is None
    finally:
        first.close()
        second.close()


def test_original_worker_deadline_refuses_before_metadata_control_bytes() -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    second.setblocking(False)  # noqa: FBT003 -- Native socket flag API.
    # No factory/credentials/CLI port is used by this deliberately expired DATA path.
    leased = helper._LeasedPolicy(cast("helper.RootPolicy", object()), Path("/"), first, _Clock())
    try:
        with pytest.raises(helper.HeldError, match="deadline"):
            leased.clock_observation((234, 1120, 1120), _NONCE, deadline_ns=99)
        with pytest.raises(BlockingIOError):
            second.recv(1024)
        assert leased.descriptor is None
        assert leased.acknowledged_uid is None
    finally:
        first.close()
        second.close()


def test_real_private_socket_credentials_are_measured_not_relabelled() -> None:
    """Actual current UID transport, explicitly NOT a Root/1120 authority proof."""
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        first.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        second.send(b"bounded-DATA")
        assert (
            probe._private_receive(first, (os.getpid(), os.getuid(), os.getgid()))
            == b"bounded-DATA"
        )
        second.send(b"wrong-peer")
        with pytest.raises(probe.ClockProbeHeldError):
            probe._private_receive(first, (os.getpid() + 1, os.getuid(), os.getgid()))
    finally:
        first.close()
        second.close()


def test_real_private_socket_refuses_and_closes_unexpected_received_rights() -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    read_fd, write_fd = os.pipe()
    try:
        first.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
        second.sendmsg(
            [b"forbidden-right"],
            [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [read_fd]))],
        )
        with pytest.raises(probe.ClockProbeHeldError):
            probe._private_receive(first, (os.getpid(), os.getuid(), os.getgid()))
        assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
    finally:
        os.close(read_fd)
        os.close(write_fd)
        first.close()
        second.close()


@pytest.mark.parametrize("value", [True, 0, -1, 300001])
def test_protected_budget_data_never_coerces_boolean_or_out_of_bound_wait(value: int) -> None:
    fields = {
        "core_frame_timeout_ms": 5000,
        "attest_exchange_timeout_ms": 300000,
        "cancel_timeout_ms": 30000,
        "control_queue_size": 32,
        "observation_max_age_ms": 300000,
        "attestd_frame_timeout_ms": value,
        "helper_cleanup_timeout_ms": 120000,
        "version_timeout_ms": 10000,
        "version_frame_timeout_ms": 5000,
        "version_cleanup_timeout_ms": 120000,
        "format": "brain.runtime-policy.v1",
    }
    raw = (json.dumps(fields, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    with pytest.raises(helper.HeldError):
        policy_module._decode_clock_budgets(raw)


class _Guard:
    def _boot_id(self) -> str:
        return _BOOT

    def _clock_domain(self) -> str:
        return "time:[42]"


class _View:
    pid = 234
    uid = 1120
    closes = 0
    peer_socket: socket.socket | None = None

    def close(self) -> None:
        self.closes += 1
        if self.peer_socket is not None:
            self.peer_socket.close()


def _synthetic_terminal_operation(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[probe.PeerOperation, _View]:
    """No native UID/stat/PID claim: exercise final native-result admission ordering only."""
    operation = object.__new__(probe.PeerOperation)
    view = _View()
    operation.guard = cast("probe.Guard", _Guard())
    operation.boot, operation.domain = _BOOT, "time:[42]"
    operation.view = cast("probe._PeerView", view)
    operation.mounts, operation.base = b"mounts", _BASE
    operation.deadline_ns, operation.cleanup_deadline_ns = 200, 400
    channel, other = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    view.peer_socket = other
    operation.pid, operation.pidfd, operation.channel = (
        456,
        os.open("/dev/null", os.O_RDONLY),
        channel,
    )
    operation.stage, operation.before, operation.measured = (
        "REAP",
        cast("probe._PeerSnapshot", object()),
        99,
    )
    operation.failed, operation.closed, operation.wait_status, operation.result = (
        False,
        False,
        0,
        None,
    )
    monkeypatch.setattr(probe, "_root", lambda: None)
    monkeypatch.setattr(probe, "_schedule_now", lambda: 100)
    monkeypatch.setattr(probe, "_root_mounts", lambda _view: b"mounts")
    monkeypatch.setattr(probe, "_base_peer", lambda _view, _mounts: _BASE)
    monkeypatch.setattr(probe, "_guard_bytes", lambda: b"pinned-DATA")
    monkeypatch.setattr(probe, "_COORDINATOR_SHA", hashlib.sha256(b"pinned-DATA").hexdigest())
    monkeypatch.setattr(probe.PeerOperation, "_terminal", lambda _self: True)

    def abort(owner: probe.PeerOperation) -> None:
        owner.failed = True

    monkeypatch.setattr(probe.PeerOperation, "abort", abort)

    def close_owned(owner: probe.PeerOperation) -> None:
        if owner.channel is not None:
            owner.channel.close()
            owner.channel = None
        if owner.pidfd is not None:
            os.close(owner.pidfd)
            owner.pidfd = None
        view.close()
        owner.closed = True

    monkeypatch.setattr(probe.PeerOperation, "_close_owned", close_owned)
    return operation, view


def test_intentional_post_exit_zero_reap_is_accepted_without_alive_observer_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operation, view = _synthetic_terminal_operation(monkeypatch)
    result = operation.poll()
    assert result is not None
    assert result.peer_pid == 234
    assert result.monotonic_ns == 99
    assert operation.closed
    assert view.closes == 1
    assert operation.wait_status == 0


@pytest.mark.parametrize(
    "failure", ["deadline", "peer-exit", "root-domain", "source", "observer-exit"]
)
def test_no_root_stamp_after_deadline_or_changed_original_or_root_fences(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    operation, view = _synthetic_terminal_operation(monkeypatch)
    if failure == "deadline":
        monkeypatch.setattr(probe, "_schedule_now", lambda: 201)
    elif failure == "peer-exit":

        def peer_exited(_view: object, _mounts: bytes) -> tuple[tuple[tuple[int, ...], ...], int]:
            raise ProcessLookupError

        monkeypatch.setattr(probe, "_base_peer", peer_exited)
    elif failure == "root-domain":
        monkeypatch.setattr(_Guard, "_clock_domain", lambda _self: "time:[43]")
    elif failure == "observer-exit":
        operation.wait_status = 78 << 8
    else:
        monkeypatch.setattr(probe, "_guard_bytes", lambda: b"changed-source")
    with pytest.raises(probe.ClockProbeHeldError):
        operation.poll()
    assert operation.closed
    assert operation.result is None
    assert view.closes == 1


@pytest.mark.parametrize("mismatch", ["start", "domain"])
def test_original_peer_pre_mismatch_never_reads_root_monotonic(
    monkeypatch: pytest.MonkeyPatch, mismatch: str
) -> None:
    """Synthetic native DATA; failure must precede the actual Root stamp boundary."""
    operation, view = _synthetic_terminal_operation(monkeypatch)
    measured: list[str] = []
    operation.stage, operation.before, operation.measured = "PRE", None, None
    snapshot = probe._PeerSnapshot(
        _BASE[0], 12 if mismatch == "start" else 11, "time:[43]", (None, None, None), b"mounts"
    )
    monkeypatch.setattr(probe, "_private_receive", lambda *_args: b"synthetic-PRE")
    monkeypatch.setattr(probe, "_decode_observer", lambda *_args: snapshot)
    monkeypatch.setattr(_Guard, "_clock_feature_domain", lambda *_args: "time:[43]", raising=False)
    monkeypatch.setattr(_Guard, "_mono", lambda _self: measured.append("forbidden"), raising=False)
    assert view.peer_socket is not None
    view.peer_socket.send(b"make-actual-socket-readable")
    try:
        with pytest.raises(probe.ClockProbeHeldError):
            operation._step()
        assert measured == []
        assert operation.measured is None
        assert operation.result is None
    finally:
        operation._close_owned()


def test_owned_close_fault_never_retries_a_retired_reused_foreign_fd(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual own FD reuse, not synthetic native UID/process authority."""
    first, second = os.pipe()
    real_close = os.close
    operation = object.__new__(probe.PeerOperation)
    operation.pid, operation.wait_status = None, None
    operation.pidfd, operation.channel = None, None
    view = type("OwnedViewDATA", (), {"descriptors": [first, second]})()
    operation.view = cast("probe._PeerView", view)
    operation.closed = False
    fired = False

    def close_then_fault(descriptor: int) -> None:
        nonlocal fired
        real_close(descriptor)
        if descriptor == second and not fired:
            fired = True
            raise OSError("synthetic after-close fault")

    monkeypatch.setattr(os, "close", close_then_fault)
    foreign: int | None = None
    try:
        with pytest.raises(OSError, match="after-close"):
            operation._close_owned()
        foreign = os.open("/dev/null", os.O_RDONLY)
        if foreign != second:
            os.dup2(foreign, second)
            real_close(foreign)
            foreign = second
        operation._close_owned()
        assert operation.closed
        assert os.fstat(foreign).st_ino > 0
    finally:
        if foreign is not None:
            real_close(foreign)
        for descriptor in tuple(view.descriptors):
            real_close(descriptor)


def _wait_notice_child(pid: int) -> int:
    deadline = SystemClock().monotonic_ns() + _NATIVE_SECONDS * 1_000_000_000
    while True:
        actual, status = os.waitpid(pid, os.WNOHANG)
        if actual:
            assert actual == pid
            return status
        remaining = deadline - SystemClock().monotonic_ns()
        if remaining <= 0:
            raise RuntimeError("OWNED_NOTICE_CHILD_REAP_TIMEOUT")
        select.select([], [], [], min(0.001, remaining / 1_000_000_000))


def test_real_private_fork_uid1101_ack_is_not_a_metadata_notice() -> None:
    """Actual own fork/socket/ACK; announced UID DATA is not a CLI UID credential claim."""
    assert signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    pid: int | None = None
    reaped = False
    try:
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            first.close()
            try:
                helper._announce_uid(second, 1101, SystemClock())
                os.write(write_fd, b"AFTER_UID1101_ACK")
            except BaseException:  # noqa: BLE001 -- Exact owned child reports only native status.
                os._exit(78)
            os._exit(0)
        second.close()
        os.close(write_fd)
        write_fd = -1
        assert select.select([first], [], [], _NATIVE_SECONDS)[0] == [first]
        assert select.select([read_fd], [], [], 0)[0] == []
        worker = helper._WorkerLease(first)
        helper._record_worker_uid(worker, acknowledge=True)
        assert worker.uid == 1101
        assert worker.phase is helper._WorkerPhase.ACKNOWLEDGED
        assert worker.nonce is None
        assert worker.operation is None
        assert not worker.metadata_failed
        assert select.select([read_fd], [], [], _NATIVE_SECONDS)[0] == [read_fd]
        assert os.read(read_fd, 64) == b"AFTER_UID1101_ACK"
        status = _wait_notice_child(pid)
        reaped = True
        assert status == 0
    finally:
        try:
            if pid is not None and pid > 0 and not reaped:
                # Check actual parent ownership before signalling this unreaped fork ID.
                actual, _status = os.waitpid(pid, os.WNOHANG)
                if actual == 0:
                    os.kill(pid, signal.SIGKILL)
                    _wait_notice_child(pid)
        finally:
            first.close()
            second.close()
            os.close(read_fd)
            if write_fd >= 0:
                os.close(write_fd)


@pytest.mark.parametrize(
    "payload",
    [b"M", b"M" + b"a" * 63, b"M" + b"a" * 65, b"M" + b"g" * 64, b"X" + b"a" * 64, b"Mxxx"],
)
def test_malformed_private_metadata_shapes_never_become_uid_or_observer(payload: bytes) -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        second.send(payload)
        worker = helper._WorkerLease(first)
        with pytest.raises(helper.HeldError):
            helper._record_worker_uid(worker, acknowledge=True)
        assert worker.phase is helper._WorkerPhase.WAITING_UID
        assert worker.uid is None
        assert worker.nonce is None
        assert worker.operation is None
        second.setblocking(False)  # noqa: FBT003 -- Native socket flag API.
        with pytest.raises(BlockingIOError):
            second.recv(1024)
    finally:
        first.close()
        second.close()


def test_exact_metadata_shape_stays_metadata_without_fabricating_a_producer() -> None:
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        second.send(b"M" + _NONCE.encode("ascii"))
        worker = helper._WorkerLease(first)
        # No policy/clock/peer owner: accept only the private phase shape, remain HELD.
        helper._record_worker_uid(worker, acknowledge=False)
        assert worker.phase is helper._WorkerPhase.METADATA
        assert worker.uid is None
        assert worker.nonce == _NONCE
        assert worker.operation is None
        assert worker.metadata_failed
        second.setblocking(False)  # noqa: FBT003 -- Native socket flag API.
        with pytest.raises(BlockingIOError):
            second.recv(1024)
    finally:
        first.close()
        second.close()


_NATIVE_SECONDS = 5


def _native_schedule() -> int:
    return SystemClock().monotonic_ns()


def _native_close_process(child: kernel.Child) -> None:
    if child.pid_fd is None:
        raise RuntimeError("OWNED_PEER_PIDFD_REQUIRED")
    try:
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(child.pid_fd, signal.SIGKILL)
        deadline = _native_schedule() + _NATIVE_SECONDS * 1_000_000_000
        while os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            if _native_schedule() >= deadline:
                raise RuntimeError("OWNED_PEER_REAP_TIMEOUT")
            select.select([], [], [], 0.001)
        actual, _status = os.waitpid(child.pid, 0)
        assert actual == child.pid
    finally:
        os.close(child.log_fd)
        kernel._close_child_channels(child)


def _native_observer_control() -> None:  # noqa: PLR0915 -- Closed native witness owns all cleanup.
    """Closed Root witness; requires the real protected coordinator installed.

    ROOT invokes in one dedicated session-leader process. ServiceSpec.command is
    real; the exec peer's Python body is synthetic process DATA, not attestd,
    account authority, provider work or deployment acceptance. Missing native
    rights/guards fail; no dumpable setter, fake stat or fallback exists.
    """
    probe._root()
    assert os.getpid() == os.getpgrp() == os.getsid(0)
    owner = probe.ClockProbe()
    baseline = owner.measure()
    address = "\0brain-clock-observer-fixture-" + str(os.getpid())
    peer_script = """import socket,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
 s.connect(sys.argv[1])
 s.sendall(b'ready')
 s.recv(1)
"""
    # Abstract socket names cannot be argv strings (NUL); use its printable name
    # and construct the abstract prefix in the synthetic exec fixture body.
    printable = address[1:]
    declaration = kernel.ServiceSpec(
        "attestd",
        (
            sys.executable,
            "-I",
            "-B",
            "-c",
            peer_script.replace("sys.argv[1]", "'\\0'+sys.argv[1]"),
            printable,
        ),
        Path("/"),
        (kernel.BRAINRUN_GID,),
    )
    child: kernel.Child | None = None
    operation: probe.PeerOperation | None = None
    observer: int | None = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(address)
        listener.listen(1)
        listener.settimeout(_NATIVE_SECONDS)
        try:
            child = kernel._fork_exec(
                declaration.command(),
                declaration.cwd,
                declaration.environment(),
                None,
                track_pidfd=True,
            )
            with listener.accept()[0] as connection:
                connection.settimeout(_NATIVE_SECONDS)
                peer = struct.unpack(
                    "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                )
                assert peer == (child.pid, 1120, 1120)
                assert connection.recv(5) == b"ready"
                deadline = _native_schedule() + _NATIVE_SECONDS * 1_000_000_000
                operation = owner.begin_peer(
                    *peer, deadline_ns=deadline, cleanup_deadline_ns=deadline
                )
                assert vars(operation)["pid"] is None  # Before native fork, not a later PID notice.
                assert vars(operation)["closed"] is False
                result = None
                while result is None:
                    result = operation.poll()
                    observer = operation.pid
                    if result is None:
                        if _native_schedule() >= deadline:
                            raise RuntimeError("OWNED_OBSERVER_RESULT_TIMEOUT")
                        select.select(operation.descriptors, [], [], 0.001)
                assert operation.closed
                assert operation.wait_status == 0
                assert observer is not None
                assert observer > 0
                assert child.pid_fd is not None
                assert (
                    os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                    is None
                )
                assert result.peer_pid == peer[0]
                assert result.peer_uid == 1120
                assert result.boot_id == baseline.boot_id
                assert result.time_namespace == baseline.time_namespace
                assert baseline.monotonic_ns <= result.monotonic_ns <= owner.measure().monotonic_ns
                assert result.peer_start_ticks > 0
                assert result.peer_proc_ino > 0
                assert result.peer_ns_ino > 0
                assert operation.descriptors == ()
                sys.stdout.write(
                    json.dumps(
                        {
                            "status": "NATIVE_CLOCK_OBSERVER_PROOF",
                            "root_uid": os.getuid(),
                            "peer_pid": peer[0],
                            "peer_uid": peer[1],
                            "observer_pid": observer,
                            "observer_native_exit_status": operation.wait_status,
                            "original_peer_alive_after_observer_reap": True,
                            "peer_start_ticks": result.peer_start_ticks,
                            "peer_proc_dev": result.peer_proc_dev,
                            "peer_proc_ino": result.peer_proc_ino,
                            "peer_ns_dev": result.peer_ns_dev,
                            "peer_ns_ino": result.peer_ns_ino,
                            "synthetic_exec_peer_DATA": True,
                            "P0_or_phase_acceptance": False,
                        }
                    )
                    + "\n"
                )
                sys.stdout.flush()
        finally:
            try:
                if operation is not None and not operation.closed:
                    operation.abort()
                    cleanup_deadline = _native_schedule() + _NATIVE_SECONDS * 1_000_000_000
                    while not operation.closed:
                        with suppress(probe.ClockProbeHeldError):
                            operation.poll()
                        if not operation.closed:
                            if _native_schedule() >= cleanup_deadline:
                                raise RuntimeError("OWNED_OBSERVER_CLEANUP_TIMEOUT")
                            select.select(operation.descriptors, [], [], 0.001)
            finally:
                if child is not None:
                    _native_close_process(child)
