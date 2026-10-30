"""Clock/process unit DATA seams and an explicit, unrun standalone native Root leg.

Unit substitutes below are not native proc/UID/mount or authentication proof.
--root-native-clock requires real root, the fixed protected installed coordinator,
native openat2/pidfd/proc access and an actual uid1120 child peer. Missing rights
FAIL that leg; no skip, assumed GLOBAL, fake UID/stat or claimed native positive.
"""

from __future__ import annotations

import json
import os
import select
import signal
import socket
import struct
import sys
from dataclasses import replace

import pytest
from deploy.router import brain_clock_probe as probe
from deploy.router import brain_startup_coordinator as coordinator

_BOOT = "01234567-0123-4567-89ab-0123456789ab"
_PID = 234
_UID = 1120
_IDENTITIES = ((7, 1, 0, 0, 0, 1), (7, 99, 0, 1120, 1120, 1), (7, 101, 0, 1120, 1120, 1))
_OFFSETS = b"monotonic 0 0\nboottime 0 0\n"
_FEATURES = (None, None, None)
_SNAPSHOT = probe._PeerSnapshot(
    _IDENTITIES, 123, "kernel-global", _FEATURES, b"synthetic-mount-data"
)


class GuardData:
    """Pure injected unit guard DATA; it does not load privileged code."""

    def __init__(self) -> None:
        self.domain = "kernel-global"
        self.boot = _BOOT
        self.mono_calls = 0
        self.after_stamp: object = None

    def _boot_id(self) -> str:
        return self.boot

    def _clock_domain(self) -> str:
        return self.domain

    def _mono(self) -> int:
        self.mono_calls += 1
        if callable(self.after_stamp):
            self.after_stamp()
        return 456


class ViewData:
    def __init__(self) -> None:
        self.values = [_SNAPSHOT, _SNAPSHOT]
        self.closed = False

    def snapshot(self) -> probe._PeerSnapshot:
        return self.values.pop(0)

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def data_seams(monkeypatch: pytest.MonkeyPatch) -> tuple[GuardData, ViewData]:
    guard, view = GuardData(), ViewData()
    monkeypatch.setattr(probe, "_root", lambda: None)
    monkeypatch.setattr(probe, "_load_guard", lambda: guard)
    monkeypatch.setattr(probe, "_PeerView", lambda *_args: view)
    return guard, view


def test_observation_returns_exact_peer_directory_anchors_after_domain_equality(
    data_seams: tuple[GuardData, ViewData],
) -> None:
    guard, view = data_seams
    result = probe.ClockProbe().observe_peer(_PID, _UID, _UID)
    assert result == probe.PeerStamp(_BOOT, "kernel-global", 456, _PID, _UID, 123, 7, 99, 7, 101)
    assert guard.mono_calls == 1
    assert view.closed


@pytest.mark.parametrize("domain", ["time:[42]", "kernel-global"])
def test_foreign_peer_current_domain_is_refused_before_root_monotonic_read(
    data_seams: tuple[GuardData, ViewData],
    domain: str,
) -> None:
    guard, view = data_seams
    guard.domain = "time:[43]" if domain == "time:[42]" else "time:[42]"
    view.values[0] = replace(_SNAPSHOT, domain=domain)
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe.ClockProbe().observe_peer(_PID, _UID, _UID)
    assert guard.mono_calls == 0
    assert view.closed


@pytest.mark.parametrize(
    "changed", ["start", "proc", "namespace", "features", "mount", "boot", "domain"]
)
def test_post_stamp_mutation_is_refused_and_owned_view_closed(
    data_seams: tuple[GuardData, ViewData],
    changed: str,
) -> None:
    guard, view = data_seams
    if changed == "start":
        view.values[1] = replace(_SNAPSHOT, start_ticks=124)
    elif changed == "proc":
        view.values[1] = replace(_SNAPSHOT, identities=(_IDENTITIES[0], (7, 98), _IDENTITIES[2]))
    elif changed == "namespace":
        view.values[1] = replace(_SNAPSHOT, identities=(_IDENTITIES[0], _IDENTITIES[1], (7, 102)))
    elif changed == "features":
        view.values[1] = replace(_SNAPSHOT, features=("time:[42]", "time:[44]", _OFFSETS))
    elif changed == "mount":
        view.values[1] = replace(_SNAPSHOT, mounts=b"changed-mount-data")
    elif changed == "boot":
        guard.after_stamp = lambda: setattr(guard, "boot", "11234567-0123-4567-89ab-0123456789ab")
    else:
        guard.after_stamp = lambda: setattr(guard, "domain", "time:[42]")
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe.ClockProbe().observe_peer(_PID, _UID, _UID)
    assert guard.mono_calls == 1
    assert view.closed


@pytest.mark.parametrize(
    ("pid", "uid", "gid"), [(0, 1120, 1120), (True, 1120, 1120), (234, 0, 1120), (234, 1120, 0)]
)
def test_foreign_or_non_native_credentials_never_open_peer_view(
    monkeypatch: pytest.MonkeyPatch,
    pid: int,
    uid: int,
    gid: int,
) -> None:
    opened: list[object] = []
    monkeypatch.setattr(probe, "_root", lambda: None)
    monkeypatch.setattr(probe, "_PeerView", lambda *_args: opened.append("unexpected"))
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe.ClockProbe().observe_peer(pid, uid, gid)
    assert opened == []


@pytest.mark.parametrize(
    "case", ["realuid", "saveduid", "fsuid", "gid", "pid", "duplicate", "partial"]
)
def test_status_data_requires_every_native_credential_and_exact_process(case: str) -> None:
    data = b"Pid:\t234\nTgid:\t234\nUid:\t1120 1120 1120 1120\nGid:\t1120 1120 1120 1120\n"
    if case in {"realuid", "saveduid", "fsuid"}:
        values = [b"1120"] * 4
        values[{"realuid": 0, "saveduid": 2, "fsuid": 3}[case]] = b"0"
        data = data.replace(b"Uid:\t1120 1120 1120 1120", b"Uid:\t" + b" ".join(values))
    elif case == "gid":
        data = data.replace(b"Gid:\t1120", b"Gid:\t0", 1)
    elif case == "pid":
        data = data.replace(b"Tgid:\t234", b"Tgid:\t235")
    elif case == "duplicate":
        data += b"Uid:\t1120 1120 1120 1120\n"
    else:
        data = data.replace(b"1120 1120 1120 1120", b"1120 1120 1120", 1)
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe._credentials(data, _PID, _UID, _UID)


def stat_data(*, state: bytes = b"S", ticks: bytes = b"123") -> bytes:
    return (
        b"234 (synthetic ) comm with spaces) " + b" ".join([state, *([b"0"] * 18), ticks]) + b"\n"
    )


def test_proc_stat_data_uses_field22_after_the_whole_comm() -> None:
    assert probe._start_ticks(stat_data(), _PID) == 123


@pytest.mark.parametrize(
    "data",
    [
        stat_data(state=b"Z"),
        stat_data(state=b"X"),
        stat_data(ticks=b"0"),
        stat_data(ticks=b"-1"),
        stat_data(ticks=b"9223372036854775808"),
        b"234 (short) S\n",
        b"235 (wrong) S\n",
    ],
)
def test_dead_reused_or_malformed_stat_data_refuses(data: bytes) -> None:
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe._start_ticks(data, _PID)


def test_global_and_distinct_child_domain_reuse_exact_guard_rules() -> None:
    assert coordinator._clock_feature_domain(_FEATURES, _FEATURES) == "kernel-global"
    present = ("time:[42]", "time:[43]", _OFFSETS)
    assert coordinator._clock_feature_domain(present, present) == "time:[42]"
    for features in [(None, "time:[42]", None), ("time:[42]", "time:[43]", None)]:
        with pytest.raises(ValueError):
            coordinator._clock_feature_domain(features, features)


def test_native_absence_requires_actual_enoent_not_permission_or_unknown_syscall() -> None:
    import errno  # noqa: PLC0415 -- Isolated error DATA test, no native call.

    def absent(_fd: int, _name: str, _flags: int) -> int:
        raise OSError(errno.ENOENT, "synthetic absent feature")

    assert coordinator._clock_open_feature(0, "time", 0, absent) is None
    for code in (errno.EACCES, errno.EPERM, errno.ENOSYS, errno.EINVAL):

        def denied(_fd: int, _name: str, _flags: int, selected: int = code) -> int:
            raise OSError(selected, "synthetic denied native lookup")

        with pytest.raises(OSError):
            coordinator._clock_open_feature(0, "time", 0, denied)


def test_fixed_guard_digest_is_checked_before_any_module_exec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        probe, "_guard_bytes", lambda: b"raise AssertionError('must not execute')\n"
    )
    with pytest.raises(probe.ClockProbeHeldError, match="CLOCK_NATIVE_OBSERVATION_UNAVAILABLE"):
        probe._load_guard()


def _native_child(address: str, uid: int) -> None:
    try:
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(10)
            client.connect(address)
            client.sendall(b"ready")
            client.recv(1)
    finally:
        os._exit(0)


def _reap_owned(pid: int) -> None:
    waited, _status = os.waitpid(pid, os.WNOHANG)
    if waited:
        return
    os.kill(pid, signal.SIGKILL)
    # This is our unreaped child; its PID cannot be reused before waitpid.
    os.waitpid(pid, 0)


def _native(case: str) -> None:
    """Explicit actual Root leg; missing native prerequisites fail, never skip."""
    if case not in {"peer", "exit", "wrong-uid"}:
        raise RuntimeError("explicit native clock case required")
    probe._root()
    owner = probe.ClockProbe()
    baseline = owner.measure()  # Mandatory real protected module/native proc qualification.
    address = "\0brain-clock-probe-fixture-" + str(os.getpid())
    pid: int | None = None
    passed = False
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(address)
        listener.listen(1)
        listener.settimeout(10)
        try:
            pid = os.fork()
            if pid == 0:
                listener.close()
                _native_child(address, 1000 if case == "wrong-uid" else _UID)
            with listener.accept()[0] as connection:
                connection.settimeout(10)
                peer = struct.unpack(
                    "3i",
                    connection.getsockopt(
                        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
                    ),
                )
                assert peer[0] == pid
                assert connection.recv(5) == b"ready"
                if case == "peer":
                    observed = owner.observe_peer(*peer)
                    assert observed.peer_pid == pid
                    assert observed.peer_uid == _UID
                    assert observed.boot_id == baseline.boot_id
                    assert observed.time_namespace == baseline.time_namespace
                    assert observed.monotonic_ns >= baseline.monotonic_ns
                    assert observed.peer_start_ticks > 0
                    assert observed.peer_proc_ino > 0
                    assert observed.peer_ns_ino > 0
                else:
                    if case == "exit":
                        exit_fd = os.pidfd_open(pid, 0)
                        try:
                            connection.sendall(b"x")
                            exit_poll = select.poll()
                            exit_poll.register(exit_fd, select.POLLIN)
                            assert exit_poll.poll(10000), "actual owned peer did not exit"
                            # Keep the exited child UNREAPED until after the negative
                            # observation so this case cannot rely on numeric PID reuse.
                        finally:
                            os.close(exit_fd)
                    try:
                        owner.observe_peer(*peer)
                    except probe.ClockProbeHeldError:
                        pass
                    else:
                        raise AssertionError("actual exited/foreign peer was accepted")
                passed = True
        finally:
            if pid is not None and pid > 0:
                _reap_owned(pid)
    print(
        json.dumps(
            {
                "case": case,
                "status": "ROOT_CLOCK_NATIVE_PASS" if passed else "ROOT_CLOCK_NATIVE_FAILED",
            }
        )
    )  # noqa: T201 -- Explicit actual native test result.


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--root-native-clock":
        raise RuntimeError("explicit --root-native-clock <peer|exit|wrong-uid> required")
    _native(sys.argv[2])
