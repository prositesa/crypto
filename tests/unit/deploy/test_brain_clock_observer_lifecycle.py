"""Synthetic scheduling tests and separately-authored native group witnesses.

Ordinary tests do not prove Root/process/namespace authority. The closed native
function must be invoked by ROOT in an owned throwaway Linux process; it is not
collected as a passing ROOT_REQUIRED pytest case. No provider/credential IO.
"""

# ruff: noqa: INP001 -- Existing standalone deploy test namespace.
from __future__ import annotations

import json
import os
import select
import selectors
import signal
import sys
from contextlib import contextmanager, suppress
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from deploy.router import supervisor as kernel
from tests.unit.deploy.test_brain_child_census import _child
from tests.unit.deploy.test_brain_helper_barrier import _armed, _ready_descriptor
from tests.unit.deploy.test_brain_helper_barrier import barrier_owner as barrier_owner  # noqa: PLC0414 -- Fixture reexport.

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator


def test_group_unbound_rollback_never_signals_inherited_parent_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic native-owned fork ID; no process is signalled by this unit test."""
    signals: list[tuple[str, int, int]] = []
    monkeypatch.setattr(os, "kill", lambda pid, number: signals.append(("pid", pid, number)))
    monkeypatch.setattr(
        kernel, "_signal_group", lambda pid, number: signals.append(("group", pid, number))
    )
    group = kernel._HelperGroup(pid=234)
    kernel._rollback_spawn(234, group)
    assert signals == [("pid", 234, signal.SIGKILL)]
    assert not group.bound
    assert not group.terminal
    assert group.pid == 234  # Still owned/unreaped, never a guessed cleanup receipt.


def test_consumed_leader_retires_numeric_group_before_later_callback_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signalled: list[int] = []
    monkeypatch.setattr(kernel, "_signal_group", lambda pid, _number: signalled.append(pid))
    monkeypatch.setattr(os, "kill", lambda pid, _number: signalled.append(pid))
    group = kernel._HelperGroup(pid=234, bound=True, terminal=True)
    group.consumed(234)
    group.kill()
    assert signalled == []
    assert group.pid is None
    assert not group.bound
    assert group.terminal


def test_group_binds_only_actual_native_own_session(monkeypatch: pytest.MonkeyPatch) -> None:
    group = kernel._HelperGroup(pid=234, start=11)
    monkeypatch.setattr(os, "getpid", lambda: 100)
    monkeypatch.setattr(kernel, "_proc_group_record", lambda _pid: (100, 100, 100, 11))
    with pytest.raises(kernel.SupervisorError, match="not ready"):
        group.bind()
    assert not group.bound
    monkeypatch.setattr(kernel, "_proc_group_record", lambda _pid: (100, 234, 234, 11))
    group.bind()
    assert vars(group)["bound"] is True
    assert group.start == 11


@pytest.mark.parametrize("defect", ["wrong-parent", "duplicate", "malformed"])
def test_incomplete_native_census_is_never_an_empty_cleanup_proof(
    monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    """Corrupt only the named negative evidence of an actual owned live child."""
    hits: list[str] = []
    with _child() as (pid, descriptor):
        native_read = kernel._ProcCensus._read
        native_scandir = os.scandir
        selected_reads = 0

        def corrupt_selected_read(
            view: kernel._ProcCensus, relative: str, limit: int
        ) -> tuple[bytes, kernel._ProcIdentity]:
            nonlocal selected_reads
            data, identity = native_read(view, relative, limit)
            if relative != f"{pid}/stat":
                return data, identity
            selected_reads += 1
            if defect == "malformed":
                hits.append(defect)
                return data[:-1], identity
            if defect == "wrong-parent" and selected_reads == 2:
                # The first full native record already classified this actual
                # child as ours; only the confirming record's PPID is corrupted.
                head, tail = data.rsplit(b") ", 1)
                fields = tail.split()
                assert fields[1] == str(os.getpid()).encode("ascii")
                fields[1] = b"0"
                hits.append(defect)
                return head + b") " + b" ".join(fields) + b"\n", identity
            return data, identity

        @contextmanager
        def duplicate_selected_entry(root_fd: int) -> Iterator[Iterator[os.DirEntry[str]]]:
            with native_scandir(root_fd) as entries:

                def duplicated() -> Iterator[os.DirEntry[str]]:
                    for entry in entries:
                        yield entry
                        if entry.name == str(pid):
                            hits.append(defect)
                            yield entry

                yield duplicated()

        if defect == "duplicate":
            monkeypatch.setattr(os, "scandir", duplicate_selected_entry)
        else:
            monkeypatch.setattr(kernel._ProcCensus, "_read", corrupt_selected_read)
        with pytest.raises(kernel.SupervisorError):
            kernel._native_children()
        assert hits == [defect]
        assert kernel._proc_not_owned(pid) is False
        assert not select.select([descriptor], [], [], 0)[0]


def _synthetic_reaper(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[kernel.Supervisor, kernel._HelperGroup, list[int], dict[int, tuple[int, int, int, int]]]:
    owner = object.__new__(kernel.Supervisor)
    group = kernel._HelperGroup(pid=234, start=11, bound=True, terminal=True)
    group.members[235] = (-1, (100, 234, 234, 12))
    ordinary = kernel.Runtime(kernel.ServiceSpec("sshd", ("/usr/bin/true",), Path("/")))
    ordinary.child = kernel.Child(236, -1)
    owner.services = {"sshd": ordinary}
    owner._installation_run = None
    owner._release_run = None
    owner._source_migration = None
    owner._portal_tls = None  # __init__ default: no Portal TLS owner is bound.
    owner._helper_group = group
    records = {234: (100, 234, 234, 11), 235: (100, 234, 234, 12), 236: (100, 236, 236, 13)}
    consumed: list[int] = []
    monkeypatch.setattr(kernel, "_signal_group", lambda _pid, _number: None)
    monkeypatch.setattr(os, "close", lambda _fd: None)
    monkeypatch.setattr(kernel.Supervisor, "_invalidate_helper", lambda _self, _now: None)

    def capture(_group: kernel._HelperGroup) -> dict[int, tuple[int, int, int, int]]:
        return dict(records)

    monkeypatch.setattr(kernel._HelperGroup, "capture", capture)

    def waitid(kind: int, pid: int, _flags: int) -> SimpleNamespace | None:
        assert kind != os.P_ALL  # Held anchor cannot spin/starve others via P_ALL.
        assert pid != 234
        return SimpleNamespace(si_pid=pid) if pid in records else None

    monkeypatch.setattr(os, "waitid", waitid)

    def consume(_self: kernel.Supervisor, pid: int, _now: int) -> None:
        consumed.append(pid)
        records.pop(pid)
        group.consumed(pid)
        if pid == 236:
            ordinary.child = None

    monkeypatch.setattr(kernel.Supervisor, "_consume_child", consume)
    return owner, group, consumed, records


def test_held_leader_is_last_and_unrelated_ready_exit_still_progresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, group, consumed, _records = _synthetic_reaper(monkeypatch)
    owner._reap_helper_group(100)
    assert consumed == [235, 236, 234]
    assert group.members == {}
    assert owner._helper_group is None
    assert owner.services["sshd"].child is None


def test_denied_census_holds_admission_but_does_not_starve_known_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, group, consumed, _records = _synthetic_reaper(monkeypatch)

    def denied(_group: kernel._HelperGroup) -> dict[int, tuple[int, int, int, int]]:
        raise PermissionError

    monkeypatch.setattr(kernel._HelperGroup, "capture", denied)
    owner._reap_helper_group(100)
    assert consumed == [235, 236]
    assert owner._helper_group is group
    assert group.uncertain
    assert 234 not in consumed


def test_kernel_abort_does_not_restart_an_expired_application_stop_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic Clock/debt only: expiry cannot create a fresh cleanup window."""
    owner = object.__new__(kernel.Supervisor)
    owner._helper_group = kernel._HelperGroup(pid=234)
    owner.clock = kernel.NativeClock()
    monkeypatch.setattr(owner.clock, "mono_ns", lambda: 30 * kernel.NS)
    owner.helper_timeout_ns = 120 * kernel.NS
    owner._helper_cleanup_until = 120 * kernel.NS
    owner.stopping_at, owner.ssh_stop_at = 0, None
    reaped: list[int] = []
    monkeypatch.setattr(kernel, "_signal_descendants", lambda _number: None)
    monkeypatch.setattr(kernel._HelperGroup, "kill", lambda _group: None)
    monkeypatch.setattr(kernel.Supervisor, "_reap", lambda _self, now: reaped.append(now))

    def forbidden_wait(*_args: object) -> None:
        raise AssertionError("expired stop was extended")

    monkeypatch.setattr(select, "select", forbidden_wait)
    with pytest.raises(kernel.SupervisorError, match="cleanup unconfirmed"):
        owner._abort_helper_group()
    assert reaped == [30 * kernel.NS]
    assert owner._helper_group.pid == 234
    assert not owner._helper_group.terminal


def test_close_refuses_retained_group_debt_after_service_row_disappears() -> None:
    owner = object.__new__(kernel.Supervisor)
    owner.services = {}
    owner._installation_run = None
    owner._release_run = None
    owner._portal_tls = None  # __init__ default: no Portal TLS owner is bound.
    owner._helper_group = kernel._HelperGroup(pid=234, terminal=True)
    with pytest.raises(kernel.SupervisorError, match="live children"):
        owner.close()
    assert owner._helper_group.pid == 234


def test_retained_group_debt_does_not_release_kernel_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = object.__new__(kernel.Supervisor)
    owner._helper_group = kernel._HelperGroup(pid=234, terminal=True)
    owner._release_run = None
    owner._portal_tls = None  # __init__ default: no Portal TLS owner is bound.
    closed: list[str] = []
    owner.logs = object.__new__(kernel.LogSink)
    owner.keys = object.__new__(kernel.KeyPayload)
    monkeypatch.setattr(kernel.LogSink, "close", lambda _self: closed.append("logs"))
    monkeypatch.setattr(kernel.KeyPayload, "close", lambda _self: closed.append("keys"))
    owner._close_finished_resources()
    assert closed == []
    assert owner._helper_group.pid == 234
    owner._helper_group = None
    owner._close_finished_resources()
    assert closed == ["logs", "keys"]


def _genuine_pending_birth(
    owner: kernel.Supervisor,
) -> tuple[kernel.Child, kernel._HelperBarrier, kernel._HelperGroup]:
    row = owner.services["brain-helper"]
    program = """import os,signal

def acknowledge(number,frame):
 os.write(4,bytes.fromhex('627261696e2d68656c7065722d72656164792d76310a'))
 os.close(4)
signal.signal(signal.SIGUSR1,acknowledge)
print('ARMED',flush=True)
while True: signal.pause()
"""
    child = owner._start_helper(
        (sys.executable, "-I", "-B", "-c", program),
        owner.run_dir.path,
        row.spec.environment(),
        None,
    )
    row.child, row.state, row.started = child, kernel.State.RUNNING, owner.clock.mono_ns()
    owner.selector.register(child.log_fd, selectors.EVENT_READ, row)
    barrier = kernel._HelperBarrier(child, owner._helper_deadline(row.started))
    owner._helper_barrier = barrier
    _armed(child.log_fd)  # Scheduling only; the child has emitted no readiness.
    group = owner._helper_group
    assert group is not None
    return child, barrier, group


def _retire_genuine_pending_birth(owner: kernel.Supervisor) -> None:
    group = owner._helper_group
    if group is not None:
        if group.pidfd is None:
            raise RuntimeError("OWNED_HELPER_BIRTH_PIDFD_REQUIRED")
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(group.pidfd, signal.SIGKILL)
    deadline = _native_now() + _NATIVE_WAIT_SECONDS
    while owner._helper_group is not None or owner.services["brain-helper"].child is not None:
        owner._reap(owner.clock.mono_ns())
        if owner._helper_group is None and owner.services["brain-helper"].child is None:
            return
        remaining = deadline - _native_now()
        if remaining <= 0:
            raise RuntimeError("OWNED_HELPER_CENTRAL_REAP_TIMEOUT")
        select.select([], [], [], min(0.001, remaining))


def test_genuine_pending_helper_holds_consumers_without_invalidating_owned_birth(
    barrier_owner: kernel.Supervisor,
) -> None:
    """Real current-UID process lifecycle; existing directory profile is DATA.

    No Root/mount/full factory proof. No native PID/stat, bound or ready value
    is supplied by this test. Actual production birth/poll/reap own those facts.
    """
    owner = barrier_owner
    try:
        child, barrier, group = _genuine_pending_birth(owner)
        assert group.pid == child.pid
        assert group.pidfd is not None
        assert vars(group)["bound"] is False
        assert kernel._proc_group_record(child.pid)[:3] == (os.getpid(), child.pid, child.pid)
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None

        assert not owner._helper_allows("attestd", owner.clock.mono_ns())
        assert owner._helper_barrier is barrier
        assert owner._helper_group is group
        assert _ready_descriptor(child) is not None
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
        assert vars(group)["bound"] is False

        signal.pidfd_send_signal(group.pidfd, signal.SIGUSR1)
        deadline = _native_now() + _NATIVE_WAIT_SECONDS
        while barrier.ready_mono_ns is None:
            assert owner._helper_barrier is barrier
            descriptor = _ready_descriptor(child)
            assert descriptor is not None
            remaining = deadline - _native_now()
            assert remaining > 0, "actual marker/EOF deadline"
            assert select.select([descriptor], [], [], remaining)[0]
            owner._helper_tick(owner.clock.mono_ns())
        assert owner._helper_allows("attestd", owner.clock.mono_ns())
        assert owner._helper_barrier is barrier
        assert owner._helper_group is group
        assert vars(group)["bound"] is True
        assert _ready_descriptor(child) is None
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    finally:
        # Sole real Kernel waiter retires birth before the old fixture finalizer.
        _retire_genuine_pending_birth(owner)


_NATIVE_WAIT_SECONDS = 5


def _native_now() -> float:
    return SystemClock().monotonic_ns() / 1_000_000_000


def _native_read_observer(child: kernel.Child, deadline: float) -> int:
    raw = bytearray()
    while b"\n" not in raw:
        remaining = deadline - _native_now()
        if remaining <= 0 or not select.select([child.log_fd], [], [], remaining)[0]:
            raise RuntimeError("OWNED_HELPER_FIXTURE_TIMEOUT")
        part = os.read(child.log_fd, 128)
        if not part:
            raise RuntimeError("OWNED_HELPER_FIXTURE_EOF")
        raw.extend(part)
        if len(raw) > 128:
            raise RuntimeError("OWNED_HELPER_FIXTURE_LIMIT")
    observer = int(bytes(raw).splitlines()[0])
    assert observer > 0
    while kernel._proc_group_read(observer, "stat").rsplit(b") ", 1)[1].split()[0] != b"T":
        if _native_now() >= deadline:
            raise RuntimeError("OWNED_OBSERVER_STOP_TIMEOUT")
        select.select([], [], [], min(0.001, max(0, deadline - _native_now())))
    return observer


def _native_close_peer(peer: int, peer_fd: int) -> None:
    try:
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(peer_fd, signal.SIGKILL)
        deadline = _native_now() + _NATIVE_WAIT_SECONDS
        while os.waitid(os.P_PIDFD, peer_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            if _native_now() >= deadline:
                raise RuntimeError("OWNED_ORIGINAL_PEER_REAP_TIMEOUT")
            select.select([], [], [], min(0.001, max(0, deadline - _native_now())))
        actual, _status = os.waitpid(peer, 0)
        assert actual == peer
    finally:
        os.close(peer_fd)


def _native_finish_group(group: kernel._HelperGroup, peer_fd: int) -> int:
    """Dedicated Root fixture only: native leader stays WNOWAIT through child reap."""
    deadline = _native_now() + _NATIVE_WAIT_SECONDS
    group.kill()
    while not group.observe_terminal():
        if _native_now() >= deadline:
            raise RuntimeError("OWNED_HELPER_TERMINAL_TIMEOUT")
        select.select([], [], [], min(0.001, max(0, deadline - _native_now())))
    group.kill()
    while True:
        group.capture()
        for pid in tuple(group.members):
            observed = os.waitid(
                os.P_PIDFD, group.members[pid][0], os.WEXITED | os.WNOHANG | os.WNOWAIT
            )
            if observed is not None:
                actual, status = os.waitpid(pid, 0)
                assert actual == pid
                assert os.WIFSIGNALED(status)
                group.consumed(pid)
        remaining = group.capture()
        if not group.members and not any(
            pid != group.pid and record[1:3] == (group.pid, group.pid)
            for pid, record in remaining.items()
        ):
            break
        if _native_now() >= deadline:
            raise RuntimeError("OWNED_OBSERVER_REAP_TIMEOUT")
        select.select([], [], [], min(0.001, max(0, deadline - _native_now())))
    assert os.waitid(os.P_PIDFD, peer_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    assert group.pid is not None
    leader = group.pid
    actual, status = os.waitpid(leader, 0)
    group.consumed(actual)
    assert actual == leader
    assert os.WIFSIGNALED(status)
    group.close()
    return status


def _native_group_birth_control() -> None:
    """ROOT executes in an isolated dedicated throwaway process, never pytest.

    Real Root/subreaper/group/adoption witness; helper/peer programs are synthetic
    process DATA, not an approved attestd deployment or CLOCK read-rights proof.
    """
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise RuntimeError("ROOT_REQUIRED")
    kernel.harden_root()
    peer = os.fork()
    if peer == 0:
        os.setsid()
        os.setgroups([])
        os.setresgid(1120, 1120, 1120)
        os.setresuid(1120, 1120, 1120)
        while True:
            signal.pause()
    peer_fd = os.pidfd_open(peer)
    group = kernel._HelperGroup()
    child: kernel.Child | None = None
    leader_reaped = False
    script = """import os,signal
child=os.fork()
if child==0:
 os.setgroups([])
 os.setresgid(1120,1120,1120)
 os.setresuid(1120,1120,1120)
 os.kill(os.getpid(),signal.SIGSTOP)
 signal.pause()
else:
 print(child,flush=True)
 os.kill(os.getpid(),signal.SIGSTOP)
 signal.pause()
"""
    try:
        child = kernel._fork_exec(
            (sys.executable, "-I", "-B", "-c", script),
            Path("/"),
            {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            None,
            track_pidfd=True,
            helper_group=group,
        )
        deadline = _native_now() + _NATIVE_WAIT_SECONDS
        observer = _native_read_observer(child, deadline)
        group.bind()
        assert os.getpgid(observer) == os.getsid(observer) == child.pid
        status = _native_finish_group(group, peer_fd)
        leader_reaped = True
        sys.stdout.write(
            json.dumps(
                {
                    "status": "NATIVE_CLOCK_GROUP_BIRTH_PROOF",
                    "root_uid": os.getuid(),
                    "leader": child.pid,
                    "observer": observer,
                    "original_peer_alive": True,
                    "group_members_reaped_before_leader": True,
                    "observer_was_stopped_before_pdeath": True,
                    "native_terminal_status": status,
                    "synthetic_process_DATA": True,
                    "P0_or_phase_acceptance": False,
                }
            )
            + "\n"
        )
        sys.stdout.flush()
    finally:
        try:
            if group.pid is not None and not leader_reaped:
                _native_finish_group(group, peer_fd)
        finally:
            if child is not None:
                os.close(child.log_fd)
                kernel._close_child_channels(child)
            _native_close_peer(peer, peer_fd)
