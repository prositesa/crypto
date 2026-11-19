# Existing deploy tests use namespace imports without a package initializer.
# ruff: noqa: INP001
"""L9 policy and real local process/FD witnesses; no IMAGE/UID/C1-C7 acceptance.

All key material is synthetic. Ordinary pytest runs as the official Linux UID1000.
Privileged IMAGE integration, account/group permissions and stop timing stay separate.
"""

from __future__ import annotations

import base64
import errno
import fcntl
import hashlib
import io
import json
import os
import select
import selectors
import signal
import socket
import stat
import struct
import sys
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterator

import pytest
from deploy.router import supervisor as sup

NS = 1_000_000_000
SYNTHETIC_RAW = b"Q" * 32
SYNTHETIC_TEXT = "tvk1." + base64.urlsafe_b64encode(SYNTHETIC_RAW).decode().rstrip("=") + ".AAAAAA"
PAYLOAD = ("current=" + SYNTHETIC_TEXT + "\nnext=\n").encode()


@dataclass
class Clock:
    wall: int = 1000 * NS
    mono: int = 0

    def wall_ns(self) -> int:
        return self.wall

    def mono_ns(self) -> int:
        return self.mono

    def advance(self, seconds: int) -> None:
        self.wall += seconds * NS
        self.mono += seconds * NS


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[sup.Supervisor]:
    directories = []
    for name in ("run", "logs", "state", "heartbeat"):
        path = tmp_path / name
        path.mkdir(mode=0o700)
        directories.append(sup.SafeDirectory(path, os.geteuid()))
    run, logs, state, heartbeat = directories
    keys = sup.KeyPayload(bytearray(PAYLOAD))
    instance = sup.Supervisor(
        (
            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), tmp_path),
            sup.core_service(tmp_path, tmp_path / "bootstrap.toml", (2345,)),
            sup.ServiceSpec("portal", ("/fixture/python", "-m", "fixture"), tmp_path, (2345,)),
        ),
        clock=Clock(),
        keys=keys,
        run=run,
        logs=sup.LogSink(logs, keys, io.StringIO()),
        state=state,
        heartbeat=heartbeat,
        build_utc_ns=1000 * NS,
        watchdog_poll_s=2,
        jitter=lambda: 1.0,
    )
    try:
        yield instance
    finally:
        # Policy tests install metadata-only children, never live processes.
        for row in instance.services.values():
            assert row.child is None or row.child.log_fd == -1
            row.child = None
        instance.close()
        for directory in directories:
            directory.close()


def test_restart_backoff_cap_jitter_and_crash_loop() -> None:
    policy = sup.RestartPolicy()
    delays = []
    for index in range(10):
        now = index * NS
        state, deadline = policy.exited(now, now, 75, 1.0)
        assert state == sup.State.BACKOFF
        delays.append((deadline - now) // NS)
    assert delays == [1, 2, 4, 8, 16, 32, 64, 128, 256, 300]
    state, deadline = policy.exited(10 * NS, 10 * NS, 75, 0.0)
    assert (state, deadline) == (sup.State.CRASH_LOOP, 910 * NS)
    jittered = sup.RestartPolicy(failures=3)
    assert jittered.exited(0, 0, 75, 0.0) == (sup.State.BACKOFF, 4 * NS)
    assert sup.RestartPolicy().exited(0, 0, 78, 0.0) == (sup.State.CONFIGURATION, 300 * NS)


def test_restart_reset_ten_minutes_and_expire_one_hour() -> None:
    policy = sup.RestartPolicy(failures=8)
    assert policy.exited(0, 600 * NS, 1, 1.0) == (sup.State.BACKOFF, 601 * NS)
    assert policy.failures == 1
    for index in range(9):
        policy.exited((601 + index) * NS, (601 + index) * NS, 1, 1.0)
    assert policy.exited(610 * NS, 610 * NS, 75, 1.0)[0] == sup.State.CRASH_LOOP
    assert policy.exited(4210 * NS, 4210 * NS, 78, 1.0)[0] == sup.State.CONFIGURATION
    assert len(policy.crashes) == 0


@pytest.mark.parametrize("jitter", [-0.01, 1.01, float("nan"), float("inf")])
def test_restart_refuses_invalid_jitter(jitter: float) -> None:
    with pytest.raises(sup.SupervisorError, match="timing"):
        sup.RestartPolicy().exited(0, 0, 75, jitter)


def test_restart_refuses_monotonic_regression() -> None:
    with pytest.raises(sup.SupervisorError, match="timing"):
        sup.RestartPolicy().exited(NS, 0, 75, 0.5)


def test_clock_gate_build_mark_stability_and_timeout() -> None:
    gate = sup.ClockGate(1005 * NS, 0)
    assert not gate.ready(1000 * NS, 0)
    assert not gate.ready(1006 * NS, 6 * NS)
    assert not gate.ready(1035 * NS, 35 * NS)
    assert gate.ready(1036 * NS, 36 * NS)
    assert not gate.timed_out
    timeout = sup.ClockGate(10_000 * NS, 0)
    assert not timeout.ready(1000 * NS, 0)
    assert timeout.ready(1600 * NS, 600 * NS)
    assert timeout.timed_out


def test_clock_gate_step_back_and_slow_offset_drift_reset_window() -> None:
    gate = sup.ClockGate(0, 0)
    assert not gate.ready(1000 * NS, 0)
    assert not gate.ready(1020 * NS, 20 * NS)
    assert not gate.ready(1010 * NS, 21 * NS)
    assert not gate.ready(1039 * NS, 50 * NS)
    assert gate.ready(1040 * NS, 51 * NS)
    drift = sup.ClockGate(0, 0)
    assert not drift.ready(1000 * NS, 0)
    for second in range(1, 31):
        assert not drift.ready((1000 + second) * NS + second * NS // 2, second * NS)
    with pytest.raises(sup.SupervisorError, match="regression"):
        drift.ready(2000 * NS, 29 * NS)


def test_fixed_environment_and_exact_drop_privileges_command(tmp_path: Path) -> None:
    core = sup.core_service(tmp_path, tmp_path / "bootstrap.toml", (1234,))
    assert core.environment() == {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "PYTHONUTF8": "1",
        "HOME": "/home/core",
    }
    assert core.command() == (
        "/usr/bin/setpriv",
        "--reuid=1001",
        "--regid=1001",
        "--groups=1234",
        "--no-new-privs",
        "--bounding-set=-all",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--",
        "/usr/bin/prlimit",
        "--core=0",
        "--nproc=512",
        "--",
        str(tmp_path / "venv/bin/python"),
        "-I",
        "-B",
        "-m",
        "trader.sys.service",
        "--bootstrap",
        str(tmp_path / "bootstrap.toml"),
        "--vault-key-fd",
        "3",
    )
    portal = sup.ServiceSpec("portal", ("/fixture/python",), tmp_path)
    assert portal.command()[1:4] == ("--reuid=1002", "--regid=1002", "--clear-groups")
    assert portal.environment()["HOME"] == "/home/portal"
    sshd = sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), tmp_path)
    assert sshd.command() == sshd.argv
    assert sshd.environment()["HOME"] == "/"


@pytest.mark.parametrize("groups", [(True,), (-1,), (12, 12)])
def test_service_refuses_invalid_supplementary_groups(
    tmp_path: Path, groups: tuple[int, ...]
) -> None:
    with pytest.raises(sup.SupervisorError, match="groups"):
        sup.ServiceSpec("core", ("/fixture/python",), tmp_path, groups)


def test_fifo_custody_fresh_pipes_and_wipe(tmp_path: Path) -> None:
    incoming, writer = os.pipe2(os.O_CLOEXEC)
    os.write(writer, PAYLOAD)
    os.close(writer)
    keys = sup.KeyPayload.take_fifo(incoming)
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(incoming)
    held = []
    for _ in range(2):
        descriptor = keys.pipe(uid=os.geteuid())
        try:
            info = os.fstat(descriptor)
            assert stat.S_ISFIFO(info.st_mode)
            assert info.st_uid == os.geteuid()
            assert stat.S_IMODE(info.st_mode) == 0o600
            assert not os.get_inheritable(descriptor)
            assert os.read(descriptor, 1024) == PAYLOAD
            assert os.read(descriptor, 1) == b""
            held.append((info.st_dev, info.st_ino))
        finally:
            os.close(descriptor)
    assert held[0] != held[1]
    assert SYNTHETIC_TEXT not in repr(keys)
    keys.close()
    assert keys._payload == bytearray()
    with pytest.raises(sup.SupervisorError, match="closed"):
        keys.pipe(uid=os.geteuid())
    regular = os.open(tmp_path / "not-fifo", os.O_CREAT | os.O_RDWR, 0o600)
    with pytest.raises(sup.SupervisorError, match="FIFO"):
        sup.KeyPayload.take_fifo(regular)
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(regular)


def test_payload_limit_and_opaque_malformed_delivery() -> None:
    buffer = bytearray(b"x" * 1024)
    with pytest.raises(sup.SupervisorError, match="limit"):
        sup.KeyPayload(buffer)
    assert buffer == bytes(1024)
    malformed = sup.KeyPayload(bytearray(b"deliberately malformed synthetic data"))
    try:
        descriptor = malformed.pipe(uid=os.geteuid())
        try:
            assert os.read(descriptor, 1024) == b"deliberately malformed synthetic data"
        finally:
            os.close(descriptor)
    finally:
        malformed.close()


def test_secure_directory_atomic_mode_and_refusals(tmp_path: Path) -> None:
    path = tmp_path / "owned"
    path.mkdir(mode=0o700)
    owned = sup.SafeDirectory(path, os.geteuid())
    try:
        owned.write("mark", b"one")
        inode = (path / "mark").stat().st_ino
        owned.write("mark", b"two")
        assert owned.read("mark", 3) == b"two"
        assert (path / "mark").stat().st_ino != inode
        assert stat.S_IMODE((path / "mark").stat().st_mode) == 0o600
        with pytest.raises(sup.SupervisorError, match="limit"):
            owned.read("mark", 2)
        (path / "link").symlink_to(path / "mark")
        with pytest.raises(sup.SupervisorError, match="ownership"):
            owned.write("link", b"refused")
        os.link(path / "mark", path / "hardlink")
        with pytest.raises(sup.SupervisorError, match="ownership"):
            owned.read("hardlink", 5)
        with pytest.raises(sup.SupervisorError, match="name"):
            owned.write("../escape", b"refused")
        path.chmod(0o770)
        with pytest.raises(sup.SupervisorError, match="identity"):
            owned.write("new", b"refused")
        assert not (path / "new").exists()
    finally:
        owned.close()


def test_heartbeat_native_integer_freshness_and_process_generation(runtime: sup.Supervisor) -> None:
    heartbeat = runtime.heartbeat
    assert heartbeat is not None
    assert not sup.heartbeat_fresh(heartbeat, 100 * NS, 20 * NS)
    for payload in (
        b'{"ts_mono_ns":true}',
        b'{"ts_mono_ns":"90000000000"}',
        b'{"ts_mono_ns":90000000000,"ts_mono_ns":90000000000}',
        b'{"ts_mono_ns":101000000000}',
        b'{"ts_mono_ns":10000000000}',
    ):
        heartbeat.write("core.alive", payload)
        assert not sup.heartbeat_fresh(heartbeat, 100 * NS, 20 * NS)
    heartbeat.write("core.alive", b'{"ts_mono_ns":40000000000}')
    assert sup.heartbeat_fresh(heartbeat, 100 * NS, 20 * NS)
    assert not sup.heartbeat_fresh(heartbeat, 100 * NS + 1, 20 * NS)


def test_watchdog_does_not_keep_extending_kill_deadline(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(sup, "_signal_group", lambda pid, number: calls.append((pid, number)))
    row = runtime.services["core"]
    row.child, row.state, row.started = sup.Child(555, -1), sup.State.RUNNING, 0
    runtime._watchdog(60 * NS)
    assert calls == []
    runtime._watchdog(62 * NS)
    assert calls == [(555, signal.SIGTERM)]
    deadline = row.kill_at
    runtime._watchdog(64 * NS)
    assert row.kill_at == deadline == 87 * NS
    assert calls == [(555, signal.SIGTERM)]


def test_stop_order_and_budgets_are_idempotent(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[int, int]] = []
    descendants: list[int] = []
    monkeypatch.setattr(sup, "_signal_group", lambda pid, number: calls.append((pid, number)))
    monkeypatch.setattr(sup, "_signal_descendants", descendants.append)
    for index, row in enumerate(runtime.services.values(), start=10):
        row.child = sup.Child(index, -1)
    runtime.stop(0)
    runtime.stop(NS)
    assert calls == [(12, signal.SIGTERM), (11, signal.SIGTERM)]
    runtime._stop_tick(24 * NS)
    assert descendants == []
    runtime._stop_tick(25 * NS)
    assert descendants == [signal.SIGTERM]
    runtime._stop_tick(27 * NS)
    assert descendants == [signal.SIGTERM]
    runtime._stop_tick(28 * NS)
    assert descendants == [signal.SIGTERM, signal.SIGKILL]
    with pytest.raises(sup.SupervisorError, match="target"):
        runtime.request_restart("core", 30 * NS)


def test_status_clock_mark_and_clock_gate_use_actual_supplied_inputs(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    starts: list[str] = []

    def start(row: sup.Runtime, now: int) -> None:
        starts.append(row.spec.name)
        row.child, row.started, row.state = sup.Child(900, -1), now, sup.State.RUNNING

    monkeypatch.setattr(runtime, "start", start)
    monkeypatch.setattr(runtime, "_reap", lambda _now: None)
    runtime.tick()
    assert starts == ["sshd"]
    first = runtime.run_dir.read("status.json", 8192)
    clock = cast("Clock", runtime.clock)
    clock.advance(4)
    runtime.tick()
    assert runtime.run_dir.read("status.json", 8192) == first
    clock.advance(1)
    runtime.tick()
    assert runtime.run_dir.read("status.json", 8192) != first
    clock.advance(25)
    runtime.tick()
    assert starts == ["sshd", "core", "portal"]
    assert runtime.state_dir.read("clock.mark", 8192) == b"1000000000000"
    clock.advance(30)
    runtime.tick()
    assert runtime.state_dir.read("clock.mark", 8192) == b"1060000000000"
    status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
    assert status["clock_timeout"] is False
    assert status["services"]["core"]["state"] == "RUNNING"
    assert b"current=" not in (runtime.run_dir.read("status.json", 8192) or b"")


def test_log_scrubs_key_representations_filters_and_rate_limits(runtime: sup.Supervisor) -> None:
    sink = runtime.logs
    patterns = (
        SYNTHETIC_TEXT,
        SYNTHETIC_RAW.decode(),
        SYNTHETIC_RAW.hex(),
        base64.b64encode(SYNTHETIC_RAW).decode(),
        base64.urlsafe_b64encode(SYNTHETIC_RAW).decode().rstrip("="),
    )
    for value in patterns:
        sink.emit("core", "WARNING " + value + "\r\x00\x1b", 0)
    for index in range(30):
        sink.emit("core", f"WARNING count {index}", 0)
    sink.emit("portal", "state RUNNING", 0, transition=True)
    sink.emit("portal", "ordinary informational output", 0)
    output = cast("io.StringIO", sink.stdout).getvalue()
    assert len([line for line in output.splitlines() if " core:" in line]) == 20
    assert "portal: state RUNNING" in output
    assert "ordinary informational" not in output
    logged = (sink.directory.path / "core.log").read_text(encoding="utf-8")
    for value in patterns:
        assert value not in output
        assert value not in logged
    assert not any(character in logged for character in ("\r", "\x00", "\x1b"))
    sink.emit("core", "ERROR new window", 60 * NS)
    assert "ERROR new window" in cast("io.StringIO", sink.stdout).getvalue()


def test_log_rotation_retains_eight_total_files(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sup, "LOG_BYTES", 32)
    for index in range(15):
        runtime.logs.emit("core", f"{index:02d} " + "x" * 20, index)
    files = sorted(runtime.logs.directory.path.glob("core.log*"))
    assert {path.name for path in files} == {"core.log", *(f"core.log.{i}" for i in range(1, 8))}
    assert (
        (runtime.logs.directory.path / "core.log.7").read_text(encoding="utf-8").startswith("07 ")
    )
    assert all(path.stat().st_size <= 32 for path in files)


def test_log_records_do_not_split_secret_tokens_or_join_restarts(runtime: sup.Supervisor) -> None:
    row = runtime.services["core"]
    split = len(SYNTHETIC_TEXT) // 2
    runtime._feed_log(row, ("WARNING " + SYNTHETIC_TEXT[:split]).encode(), 0)
    runtime._feed_log(row, (SYNTHETIC_TEXT[split:] + "\n").encode(), 0)
    runtime._feed_log(row, b"x" * 9000, 0)
    runtime._feed_log(row, b"private-tail\nWARNING recovered\n", 0)
    log = (runtime.logs.directory.path / "core.log").read_text(encoding="utf-8")
    assert log == "WARNING ***\nWARNING recovered\n"
    assert not row.pending
    assert not row.dropping_line


class Peer:
    def __init__(self, uid: int, gid: int = 0) -> None:
        self.uid, self.gid = uid, gid

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        assert (level, option, size) == (socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        return struct.pack("3i", 123, self.uid, self.gid)


@pytest.mark.parametrize(
    ("uid", "allowed"), [(0, True), (1003, True), (1000, False), (1002, False)]
)
def test_control_authorizes_exact_peer_uid_not_group(uid: int, *, allowed: bool) -> None:
    assert sup.peer_allowed(cast("socket.socket", Peer(uid, 1003))) is allowed


def test_control_real_peer_credentials_are_kernel_values() -> None:
    left, right = socket.socketpair()
    try:
        assert sup.peer_allowed(left) is (os.geteuid() in {0, 1003})
    finally:
        left.close()
        right.close()


def test_harden_and_service_launch_refuse_nonroot_before_side_effects(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with pytest.raises(sup.SupervisorError, match="root"):
        sup.harden_root()
    with pytest.raises(sup.SupervisorError, match="root"):
        runtime.start(runtime.services["core"], 0)
    with pytest.raises(sup.SupervisorError, match=r"^control ownership refused$"):
        runtime.listen(1234)
    assert all(row.child is None for row in runtime.services.values())


def _collect(child: sup.Child) -> tuple[bytes, int]:
    output = bytearray()
    pidfd = os.pidfd_open(child.pid)
    poller = select.poll()
    poller.register(pidfd, select.POLLIN)
    poller.register(child.log_fd, select.POLLIN | select.POLLHUP)
    reaped = False
    deadline = sup.NativeClock.mono_ns() + 5 * NS
    try:
        while True:
            remaining = (deadline - sup.NativeClock.mono_ns()) // 1_000_000
            assert remaining > 0, "synthetic child exceeded bounded deadline"
            events = poller.poll(remaining)
            assert events, "synthetic child failed to finish in bounded wait"
            for descriptor, _ in events:
                if descriptor == child.log_fd:
                    while True:
                        try:
                            part = os.read(child.log_fd, 65536)
                        except BlockingIOError:
                            break
                        if not part:
                            poller.unregister(child.log_fd)
                            break
                        output.extend(part)
                if descriptor == pidfd:
                    _, status = os.waitpid(child.pid, 0)
                    reaped = True
                    while True:
                        try:
                            part = os.read(child.log_fd, 65536)
                        except BlockingIOError:
                            break
                        if not part:
                            break
                        output.extend(part)
                    return bytes(output), os.waitstatus_to_exitcode(status)
    finally:
        if not reaped:
            os.kill(child.pid, signal.SIGKILL)
            os.waitpid(child.pid, 0)
        os.close(pidfd)
        os.close(child.log_fd)


def test_real_child_has_only_fixed_environment_fd3_fifo_and_no_extra_fds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SUPERVISOR_SYNTHETIC_SECRET", "must-not-be-inherited")
    keys = sup.KeyPayload(bytearray(PAYLOAD))
    incoming = keys.pipe(uid=os.geteuid())
    sentinel = fcntl.fcntl(incoming, fcntl.F_DUPFD_CLOEXEC, 50)
    os.set_inheritable(sentinel, True)  # noqa: FBT003 -- Deliberately inherited negative control.
    program = """
import hashlib, json, os, resource, stat
info = os.fstat(3)
payload = bytearray()
while True:
    part = os.read(3, 1024)
    if not part:
        break
    payload.extend(part)
os.close(3)
extras = []
for name in os.listdir('/proc/self/fd'):
    fd = int(name)
    if fd > 2:
        try:
            os.fstat(fd)
        except OSError:
            continue
        extras.append(fd)
print(json.dumps({
    'digest': hashlib.sha256(payload).hexdigest(),
    'fifo': stat.S_ISFIFO(info.st_mode), 'pipe_uid': info.st_uid,
    'mode': stat.S_IMODE(info.st_mode), 'env': dict(os.environ),
    'extras': extras, 'core_limit': list(resource.getrlimit(resource.RLIMIT_CORE)),
    'pid': os.getpid(), 'sid': os.getsid(0),
}))
payload[:] = bytes(len(payload))
"""
    env = sup.ServiceSpec("core", (sys.executable,), tmp_path).environment()
    try:
        child = sup._fork_exec((sys.executable, "-I", "-c", program), tmp_path, env, incoming)
    finally:
        os.close(incoming)
        os.close(sentinel)
        keys.close()
    output, code = _collect(child)
    assert code == 0
    report = json.loads(output)
    assert report["digest"] == hashlib.sha256(PAYLOAD).hexdigest()
    assert report["fifo"] is True
    assert report["pipe_uid"] == os.geteuid()
    assert report["mode"] == 0o600
    assert report["env"] == env
    assert report["extras"] == []
    assert report["core_limit"] == [0, 0]
    assert report["sid"] == report["pid"] == child.pid
    assert SYNTHETIC_TEXT.encode() not in output


def test_real_child_without_key_has_no_fd3_and_exec_failure_is_closed(tmp_path: Path) -> None:
    program = """
import json, os
try:
    os.fstat(3)
except OSError:
    exists = False
else:
    exists = True
print(json.dumps({'key_fd_exists': exists}))
"""
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    child = sup._fork_exec((sys.executable, "-I", "-c", program), tmp_path, env, None)
    output, code = _collect(child)
    assert (json.loads(output), code) == ({"key_fd_exists": False}, 0)
    failed = sup._fork_exec(("/does-not-exist/synthetic-command",), tmp_path, env, None)
    assert _collect(failed) == (b"", 127)


def test_declared_core_requires_watchdog_delivery_and_persisted_mark_is_floor(
    runtime: sup.Supervisor,
) -> None:
    run, logs, state = runtime.run_dir, runtime.logs, runtime.state_dir
    state.write("clock.mark", b"5000000000000")

    def construct(services: list[sup.ServiceSpec], poll: int | None) -> sup.Supervisor:
        return sup.Supervisor(
            services,
            clock=runtime.clock,
            keys=runtime.keys,
            run=run,
            logs=logs,
            state=state,
            heartbeat=runtime.heartbeat,
            build_utc_ns=1000 * NS,
            watchdog_poll_s=poll,
        )

    with pytest.raises(sup.SupervisorError, match="watchdog"):
        construct([row.spec for row in runtime.services.values()], None)
    standalone = construct([runtime.services["sshd"].spec], None)
    try:
        assert standalone.gate.floor_ns == 5000 * NS
        assert not standalone.gate.ready(1000 * NS, 0)
    finally:
        standalone.close()
    state.write("clock.mark", b"+1")
    with pytest.raises(sup.SupervisorError, match="mark"):
        construct([runtime.services["sshd"].spec], None)


def test_raw_key_crossing_newlines_and_single_byte_chunks_is_never_logged(
    runtime: sup.Supervisor,
) -> None:
    raw = b"synthetic\nraw\rkey\x00" + b"Z" * 14
    text = "tvk1." + base64.urlsafe_b64encode(raw).decode().rstrip("=") + ".AAAAAA"
    keys = sup.KeyPayload(bytearray(("current=" + text + "\nnext=\n").encode()))
    runtime.logs.close()
    runtime.logs = sup.LogSink(runtime.logs.directory, keys, io.StringIO())
    row = runtime.services["core"]
    try:
        for byte in b"WARNING " + raw + b"\n":
            runtime._feed_log(row, bytes((byte,)), 0)
        assert (runtime.logs.directory.path / "core.log").read_bytes() == b"WARNING ***\n"
        assert (
            cast("io.StringIO", runtime.logs.stdout).getvalue() == "supervisor core: WARNING ***\n"
        )
        assert not row.secret_tail
    finally:
        keys.close()


@pytest.mark.parametrize(
    ("frame", "accepted"),
    [
        (b'{"verb":"status"}\n', True),
        (b'{"verb":"restart","service":"core"}\n', True),
        (b'{"verb":"restart","service":"unknown"}\n', False),
        (b'{"verb":"restart","service":"core","argv":["/bin/sh"]}\n', False),
        (b'{"verb":"status","verb":"restart"}\n', False),
        (b'{"verb":"status"}\n{"verb":"restart","service":"core"}\n', False),
        (b'{"verb":"status"}', False),
        (b"x" * 1025 + b"\n", False),
    ],
)
def test_control_actual_socket_closed_verbs_and_frames(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch, frame: bytes, *, accepted: bool
) -> None:
    # This test qualifies framing/dispatch only; kernel UID authorization has separate witnesses.
    monkeypatch.setattr(sup, "peer_allowed", lambda _connection: True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    path = runtime.run_dir.path / "fixture-control.sock"
    server.bind(str(path))
    server.listen(1)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    runtime.control = server
    try:
        client.connect(str(path))
        client.sendall(frame)
        runtime._control_request(123 * NS)
        response = json.loads(client.recv(8192))
        if frame == b'{"verb":"status"}\n':
            assert response["ts_mono_ns"] == 123 * NS
            assert "services" in response
        else:
            assert response == {"accepted": accepted}
        if accepted and b"restart" in frame:
            assert runtime.services["core"].retry_at == 123 * NS
        else:
            assert runtime.services["core"].retry_at == 0
    finally:
        runtime.control = None
        server.close()
        client.close()
        path.unlink()


def test_real_exited_child_is_reaped_once_and_applies_exit78_policy(
    runtime: sup.Supervisor,
) -> None:
    row = runtime.services["core"]
    child = sup._fork_exec(
        (sys.executable, "-I", "-c", "import sys; print('ordinary child log'); sys.exit(78)"),
        row.spec.cwd,
        row.spec.environment(),
        None,
    )
    row.child, row.started = child, 0
    runtime.selector.register(child.log_fd, selectors.EVENT_READ, row)
    descriptor = os.pidfd_open(child.pid)
    poller = select.poll()
    poller.register(descriptor, select.POLLIN)
    try:
        assert poller.poll(5000), "synthetic exit child exceeded bounded wait"
        runtime._reap(5 * NS)
        observed = runtime.services["core"]
        assert observed.child is None
        assert observed.state == sup.State.CONFIGURATION
        assert row.retry_at == 305 * NS
        assert (runtime.logs.directory.path / "core.log").read_text(encoding="utf-8") == (
            "ordinary child log\nstate CONFIGURATION\n"
        )
        with pytest.raises(ChildProcessError):
            os.waitpid(child.pid, os.WNOHANG)
        runtime._reap(6 * NS)
        assert row.policy.failures == 0
        assert not row.policy.crashes
    finally:
        os.close(descriptor)
        if row.child is not None:
            try:
                os.kill(child.pid, signal.SIGKILL)
                os.waitpid(child.pid, 0)
            except (ProcessLookupError, ChildProcessError):
                pass
            runtime._close_log(row)
            row.child = None


def test_repeated_exit78_always_retries_five_minutes_without_crash_pollution() -> None:
    policy = sup.RestartPolicy()
    for index in range(2):
        policy.exited(index * NS, index * NS, 75, 1.0)
    history = tuple(policy.crashes)
    failures = policy.failures
    for index in range(12):
        now = (20 + index * 300) * NS
        assert policy.exited(now, now, 78, 1.0) == (sup.State.CONFIGURATION, now + 300 * NS)
        assert tuple(policy.crashes) == history
        assert policy.failures == failures
    now = 3400 * NS
    assert policy.exited(now, now, 75, 1.0) == (sup.State.BACKOFF, now + 4 * NS)
    assert tuple(policy.crashes) == (*history, now)


def test_healthy_clock_beyond_ten_minutes_never_gets_timeout_flag() -> None:
    gate = sup.ClockGate(1000 * NS, 0)
    assert not gate.ready(1000 * NS, 0)
    assert gate.ready(1030 * NS, 30 * NS)
    for second in (600, 601, 1200, 3600):
        assert gate.ready((1000 + second) * NS, second * NS)
        assert not gate.timed_out
    fallback = sup.ClockGate(10_000 * NS, 0)
    assert not fallback.ready(1000 * NS, 0)
    assert fallback.ready(1600 * NS, 600 * NS)
    assert fallback.timed_out
    assert fallback.ready(10_000 * NS, 601 * NS)
    assert fallback.ready(10_030 * NS, 631 * NS)
    assert fallback.timed_out


def test_core_owned_regular_file_swap_to_fifo_refuses_without_blocking(tmp_path: Path) -> None:
    program = """
import importlib.util, json, os, signal, stat, sys
spec = importlib.util.spec_from_file_location('supervisor_fifo_fixture', sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
directory = module.SafeDirectory(__import__('pathlib').Path(sys.argv[2]), os.geteuid())
directory.write('record', b'synthetic-safe-metadata')
original_open = os.open
observed = {}
def swapped_open(name, flags, mode=0o777, *, dir_fd=None):
    if name == 'record' and dir_fd == directory.fd and not observed:
        os.unlink(name, dir_fd=dir_fd)
        os.mkfifo(name, 0o600, dir_fd=dir_fd)
        observed['swapped'] = True
        observed['nonblocking'] = bool(flags & os.O_NONBLOCK)
        descriptor = original_open(name, flags, mode, dir_fd=dir_fd)
        observed['opened_fifo'] = stat.S_ISFIFO(os.fstat(descriptor).st_mode)
        # Restore a regular pathname before SafeDirectory performs its post-open checks.
        # The opened FD still names the FIFO and must itself be refused.
        os.unlink(name, dir_fd=dir_fd)
        replacement = original_open(
            name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dir_fd
        )
        os.write(replacement, b'synthetic-replacement-metadata')
        os.close(replacement)
        observed['restored_regular'] = stat.S_ISREG(os.stat(name, dir_fd=dir_fd).st_mode)
        return descriptor
    return original_open(name, flags, mode, dir_fd=dir_fd)
def timeout(number, frame):
    raise TimeoutError('bounded FIFO-open witness')
signal.signal(signal.SIGALRM, timeout)
os.open = swapped_open
signal.alarm(2)
code = 0
try:
    directory.read('record', 1024)
except module.SupervisorError as refused:
    observed['refusal'] = str(refused)
except TimeoutError:
    observed['timed_out'] = True
    code = 2
else:
    observed['incorrectly_read'] = True
    code = 3
finally:
    signal.alarm(0)
    os.open = original_open
    directory.close()
print(json.dumps(observed, sort_keys=True))
sys.exit(code)
"""
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    child = sup._fork_exec(
        (sys.executable, "-I", "-c", program, sup.__file__, str(tmp_path)),
        tmp_path,
        env,
        None,
    )
    output, code = _collect(child)
    assert code == 0, output.decode("utf-8", errors="replace")
    assert json.loads(output) == {
        "swapped": True,
        "nonblocking": True,
        "opened_fifo": True,
        "restored_regular": True,
        "refusal": "file ownership refused",
    }


_FLOOR_MARK = b"5000000000000"
_MARK_DAMAGES = ["text", "digits", "symlink", "hardlink", "mode"]


def _no_space(monkeypatch: pytest.MonkeyPatch, directory: sup.SafeDirectory) -> dict[str, bool]:
    """Kernel-shaped ENOSPC for new files in one held directory; every other open is real."""
    real = os.open
    disk = {"full": True}

    def guarded(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if disk["full"] and dir_fd == directory.fd and flags & os.O_CREAT:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), path)
        return real(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", guarded)
    return disk


def _fake_starts(
    instance: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[str], list[tuple[int, int]]]:
    starts: list[str] = []
    signals: list[tuple[int, int]] = []

    def start(row: sup.Runtime, now: int) -> None:
        starts.append(row.spec.name)
        row.child, row.started, row.state = sup.Child(900 + len(starts), -1), now, sup.State.RUNNING

    monkeypatch.setattr(instance, "start", start)
    monkeypatch.setattr(instance, "_reap", lambda _now: None)
    monkeypatch.setattr(sup, "_signal_group", lambda pid, number: signals.append((pid, number)))
    return starts, signals


def _damage_mark(state: sup.SafeDirectory, outside: Path, damage: str) -> None:
    mark = state.path / "clock.mark"
    if damage == "text":
        state.write("clock.mark", b"+1")
    elif damage == "digits":
        # More digits than int() parses, still inside the LINE_LIMIT read bound.
        limit = sys.get_int_max_str_digits()
        assert 0 < limit < sup.LINE_LIMIT
        state.write("clock.mark", b"9" * (limit + 1))
    elif damage == "symlink":
        outside.write_bytes(_FLOOR_MARK)
        outside.chmod(0o600)
        mark.symlink_to(outside)
    else:
        state.write("clock.mark", _FLOOR_MARK)
        if damage == "hardlink":
            os.link(mark, state.path / "clock.mark.alias")
        else:
            mark.chmod(0o640)


def _mark_identity(state: sup.SafeDirectory) -> tuple[int, int, int, bytes]:
    mark = state.path / "clock.mark"
    info = mark.lstat()
    content = os.fsencode(str(mark.readlink())) if mark.is_symlink() else mark.read_bytes()
    return info.st_ino, info.st_mode, info.st_nlink, content


def _assert_mark_kept(
    state: sup.SafeDirectory, outside: Path, fault: str, kept: bytes | None
) -> None:
    """No fake mark is written and a refused path is never healed or followed."""
    if fault == "symlink":
        assert (state.path / "clock.mark").is_symlink()
    else:
        assert state.read("clock.mark", 8192) == kept
    assert outside.read_bytes() == b"7"


@pytest.mark.parametrize("damage", _MARK_DAMAGES)
def test_core_writable_refused_clock_mark_keeps_ssh_supervised_and_product_held(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, damage: str
) -> None:
    state = runtime.state_dir
    # The fixture state directory stands in for the actual Core-writable /data/state.
    monkeypatch.setattr(sup, "CORE_UID", state.uid)
    outside = tmp_path / "outside.mark"
    _damage_mark(state, outside, damage)
    before = _mark_identity(state)
    clock = Clock()
    held = sup.Supervisor(
        [row.spec for row in runtime.services.values()],
        clock=clock,
        keys=runtime.keys,
        run=runtime.run_dir,
        logs=runtime.logs,
        state=state,
        heartbeat=runtime.heartbeat,
        build_utc_ns=1000 * NS,
        watchdog_poll_s=2,
        jitter=lambda: 1.0,
    )
    starts, signals = _fake_starts(held, monkeypatch)
    try:
        for seconds in (0, 31, 30, 60, 600):
            clock.advance(seconds)
            held.tick()
        assert starts == ["sshd"]
        assert signals == []
        # Refused bytes or paths are never healed or rewritten into a false floor.
        assert _mark_identity(state) == before
        if damage == "symlink":
            assert outside.read_bytes() == _FLOOR_MARK
        status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
        assert status["ts_mono_ns"] == clock.mono
        assert status["services"]["sshd"]["state"] == "RUNNING"
        assert {status["services"][name]["state"] for name in ("core", "portal")} == {"WAITING"}
    finally:
        for row in held.services.values():
            row.child = None
        held.close()


@pytest.mark.parametrize("damage", _MARK_DAMAGES)
def test_root_or_self_owned_state_still_refuses_bad_clock_mark(
    runtime: sup.Supervisor, tmp_path: Path, damage: str
) -> None:
    state = runtime.state_dir
    assert state.uid != sup.CORE_UID
    _damage_mark(state, tmp_path / "outside.mark", damage)
    before = _mark_identity(state)
    with pytest.raises(sup.SupervisorError, match="refused"):
        sup.Supervisor(
            [runtime.services["sshd"].spec],
            clock=Clock(),
            keys=runtime.keys,
            run=runtime.run_dir,
            logs=runtime.logs,
            state=state,
            heartbeat=None,
            build_utc_ns=1000 * NS,
            watchdog_poll_s=None,
        )
    assert _mark_identity(state) == before


@pytest.mark.parametrize("fault", ["no-space", "symlink"])
def test_clock_mark_write_failure_keeps_ssh_and_holds_only_new_product_starts(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fault: str
) -> None:
    starts, signals = _fake_starts(runtime, monkeypatch)
    clock = cast("Clock", runtime.clock)
    state = runtime.state_dir
    mark, outside = state.path / "clock.mark", tmp_path / "outside.mark"
    outside.write_bytes(b"7")
    outside.chmod(0o600)
    disk = _no_space(monkeypatch, state)
    disk["full"] = False

    def damage(*, on: bool) -> None:
        if fault == "no-space":
            disk["full"] = on
        elif on:
            mark.unlink(missing_ok=True)
            mark.symlink_to(outside)
        else:
            mark.unlink()

    damage(on=True)
    runtime.tick()
    clock.advance(31)
    runtime.tick()
    assert starts == ["sshd"]
    _assert_mark_kept(state, outside, fault, None)
    damage(on=False)
    clock.advance(30)
    runtime.tick()
    assert starts == ["sshd"]
    assert state.read("clock.mark", 8192) == b"1061000000000"
    clock.advance(1)
    runtime.tick()
    assert starts == ["sshd", "core", "portal"]
    core = runtime.services["core"]
    running = core.child
    damage(on=True)
    clock.advance(59)
    runtime.tick()
    # A failed write never gains kill rights over an already running Core.
    assert core.child is running
    assert core.state == sup.State.RUNNING
    assert signals == []
    core.child, core.state, core.retry_at = None, sup.State.BACKOFF, clock.mono
    clock.advance(1)
    runtime.tick()
    assert starts == ["sshd", "core", "portal"]
    assert runtime.services["sshd"].state == sup.State.RUNNING
    _assert_mark_kept(state, outside, fault, b"1061000000000")


def test_status_write_failure_keeps_ssh_supervised_and_status_honestly_stale(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    starts, signals = _fake_starts(runtime, monkeypatch)
    clock = cast("Clock", runtime.clock)
    disk = _no_space(monkeypatch, runtime.run_dir)
    runtime.tick()
    clock.advance(5)
    runtime.tick()
    assert starts == ["sshd"]
    assert runtime.run_dir.read("status.json", 8192) is None
    assert list(runtime.run_dir.path.iterdir()) == []
    disk["full"] = False
    clock.advance(5)
    runtime.tick()
    status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
    assert status["ts_mono_ns"] == 10 * NS
    assert status["services"]["sshd"]["state"] == "RUNNING"
    assert signals == []


def test_log_write_failure_drops_record_and_keeps_stdout_filter(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    disk = _no_space(monkeypatch, runtime.logs.directory)
    runtime._feed_log(runtime.services["sshd"], b"Accepted publickey\nWARNING disk full\n", 0)
    runtime.logs.emit("core", "state BACKOFF", 0, transition=True)
    assert cast("io.StringIO", runtime.logs.stdout).getvalue() == (
        "supervisor sshd: WARNING disk full\nsupervisor core: state BACKOFF\n"
    )
    assert list(runtime.logs.directory.path.iterdir()) == []
    disk["full"] = False
    runtime.logs.emit("sshd", "Accepted publickey after cleanup", NS)
    assert (runtime.logs.directory.path / "sshd.log").read_text(encoding="utf-8") == (
        "Accepted publickey after cleanup\n"
    )


class _ClosedPipe(io.StringIO):
    def write(self, text: str, /) -> int:
        del text
        raise BrokenPipeError(errno.EPIPE, os.strerror(errno.EPIPE))


def test_log_stdout_failure_keeps_file_record(runtime: sup.Supervisor) -> None:
    sink = sup.LogSink(runtime.logs.directory, runtime.keys, _ClosedPipe())
    try:
        sink.emit("sshd", "WARNING stdout pipe gone", 0)
        sink.emit("core", "state RUNNING", 0, transition=True)
    finally:
        sink.close()
    directory = runtime.logs.directory.path
    assert (directory / "sshd.log").read_text(encoding="utf-8") == "WARNING stdout pipe gone\n"
    assert (directory / "core.log").read_text(encoding="utf-8") == "state RUNNING\n"


@pytest.mark.parametrize("fault", ["no-space", "custody"])
def test_log_write_failure_episode_is_named_once_on_stdout_and_recovery_reported(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    starts, signals = _fake_starts(runtime, monkeypatch)
    clock = cast("Clock", runtime.clock)
    stdout = cast("io.StringIO", runtime.logs.stdout)
    directory = runtime.logs.directory
    log = directory.path / "sshd.log"
    disk = _no_space(monkeypatch, directory)
    disk["full"] = fault == "no-space"
    if fault == "custody":
        # A refused log file (custody, not space) is dropped and named, never healed.
        log.write_bytes(b"")
        log.chmod(0o640)
    sshd = runtime.services["sshd"]
    for _ in range(3):
        runtime._feed_log(sshd, b"Accepted publickey\n", clock.mono)
    runtime.tick()
    clock.advance(5)
    runtime._feed_log(sshd, b"Accepted publickey\n", clock.mono)
    runtime.tick()
    label = "OSError ENOSPC" if fault == "no-space" else "SupervisorError"
    failed = f"supervisor sshd: WARNING log write failed ({label}); records dropped\n"
    recovered = "supervisor sshd: log write recovered\n"
    assert stdout.getvalue().count(failed) == 1
    assert recovered not in stdout.getvalue()
    if fault == "custody":
        assert stat.S_IMODE(log.stat().st_mode) == 0o640
        assert log.read_bytes() == b""
        log.chmod(0o600)
    disk["full"] = False
    runtime._feed_log(sshd, b"Accepted publickey after repair\n", clock.mono)
    clock.advance(5)
    runtime.tick()
    clock.advance(5)
    runtime.tick()
    assert stdout.getvalue().count(failed) == 1
    assert stdout.getvalue().count(recovered) == 1
    assert log.read_text(encoding="utf-8") == "Accepted publickey after repair\n"
    assert starts == ["sshd"]
    assert signals == []


def test_status_write_failure_episode_is_named_once_on_stdout_and_recovery_reported(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    starts, signals = _fake_starts(runtime, monkeypatch)
    clock = cast("Clock", runtime.clock)
    stdout = cast("io.StringIO", runtime.logs.stdout)
    disk = _no_space(monkeypatch, runtime.run_dir)
    failed = "supervisor status: WARNING status write failed (OSError ENOSPC); status stale\n"
    recovered = "supervisor status: status write recovered\n"
    runtime.tick()
    clock.advance(5)
    runtime.tick()
    assert runtime.run_dir.read("status.json", 8192) is None
    assert stdout.getvalue().count(failed) == 1
    assert recovered not in stdout.getvalue()
    disk["full"] = False
    clock.advance(5)
    runtime.tick()
    clock.advance(5)
    runtime.tick()
    assert stdout.getvalue().count(failed) == 1
    assert stdout.getvalue().count(recovered) == 1
    status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
    assert status["ts_mono_ns"] == 15 * NS
    assert starts == ["sshd"]
    assert signals == []


def test_log_short_write_then_no_space_leaves_only_complete_records(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    sink = runtime.logs
    sink.emit("sshd", "first record", 0)
    real = os.write
    calls: list[int] = []

    def short_then_full(descriptor: int, data: memoryview, /) -> int:
        calls.append(len(data))
        if len(calls) == 1:
            return real(descriptor, bytes(data[:4]))
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    monkeypatch.setattr(os, "write", short_then_full)
    sink.emit("sshd", "second record", NS)
    monkeypatch.setattr(os, "write", real)
    assert calls == [len(b"second record\n"), len(b"second record\n") - 4]
    sink.emit("sshd", "third record", 2 * NS)
    # Only whole newline-terminated records remain; no fragment joins the next record.
    assert (sink.directory.path / "sshd.log").read_bytes() == b"first record\nthird record\n"


@pytest.mark.parametrize("mark", ["OK", "REFUSED", "UNWRITTEN"])
def test_status_names_clock_mark_hold(
    runtime: sup.Supervisor, monkeypatch: pytest.MonkeyPatch, mark: str
) -> None:
    owner = runtime
    if mark == "REFUSED":
        # The fixture state directory stands in for the actual Core-writable /data/state.
        monkeypatch.setattr(sup, "CORE_UID", runtime.state_dir.uid)
        runtime.state_dir.write("clock.mark", b"+1")
        owner = sup.Supervisor(
            [row.spec for row in runtime.services.values()],
            clock=Clock(),
            keys=runtime.keys,
            run=runtime.run_dir,
            logs=runtime.logs,
            state=runtime.state_dir,
            heartbeat=runtime.heartbeat,
            build_utc_ns=1000 * NS,
            watchdog_poll_s=2,
            jitter=lambda: 1.0,
        )
    starts, signals = _fake_starts(owner, monkeypatch)
    clock = cast("Clock", owner.clock)
    disk = _no_space(monkeypatch, runtime.state_dir)
    disk["full"] = mark == "UNWRITTEN"
    try:
        owner.tick()
        # The status written in the same tick already names the hold.
        status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
        assert status["clock_mark"] == mark
        assert owner.status(clock.mono)["clock_mark"] == mark
        assert status["clock_timeout"] is False
        assert status["services"]["sshd"]["state"] == "RUNNING"
        if mark == "UNWRITTEN":
            disk["full"] = False
            clock.advance(60)
            owner.tick()
            status = json.loads(runtime.run_dir.read("status.json", 8192) or b"")
            assert status["clock_mark"] == "OK"
        assert starts == ["sshd"]
        assert signals == []
    finally:
        if owner is not runtime:
            for row in owner.services.values():
                row.child = None
            owner.close()


@pytest.mark.parametrize("product", ["core", "portal"])
def test_maintenance_factory_never_accepts_a_product_graph(
    runtime: sup.Supervisor,
    product: str,
) -> None:
    spec = sup.ServiceSpec(product, ("/fixture/python",), runtime.run_dir.path)
    with pytest.raises(sup.SupervisorError, match="sshd-first unique services required"):
        sup.Supervisor.for_maintenance(
            spec,
            clock=runtime.clock,
            keys=runtime.keys,
            run=runtime.run_dir,
            logs=runtime.logs,
        )
    assert set(runtime.services) == {"sshd", "core", "portal"}


def test_output_only_sink_does_not_relabel_an_ordinary_native_directory(
    runtime: sup.Supervisor,
) -> None:
    assert runtime.run_dir.uid == os.geteuid()
    if os.geteuid() != 0:
        with pytest.raises(sup.SupervisorError, match="native Root control"):
            sup.LogSink.for_unpersisted_output(runtime.run_dir, runtime.keys, io.StringIO())
    assert not runtime.logs._unpersisted


def _root_maintenance_native_case(directory: Path) -> None:  # noqa: PLR0915 -- Whole owned Root FS/cleanup control.
    """Actual Root FS/factory custody; no actual sshd/CLI or release acceptance."""
    from deploy.router import supervisor_image as image  # noqa: PLC0415 -- Root-only filesystem reader witness.

    assert os.geteuid() == 0
    directory.mkdir(mode=0o700)
    control = sup.SafeDirectory(directory, 0)
    keys = sup.KeyPayload(bytearray(PAYLOAD))
    output = io.StringIO()
    owner = None
    try:
        sink = sup.LogSink.for_unpersisted_output(control, keys, output)
        owner = sup.Supervisor.for_maintenance(
            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")),
            clock=sup.NativeClock(),
            keys=keys,
            run=control,
            logs=sink,
        )
        assert set(owner.services) == {"sshd"}
        for refused in (
            sup.ServiceSpec("sshd", ("/fixture/sshd", "-D"), Path("/")),
            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), directory),
        ):
            with pytest.raises(sup.SupervisorError, match="SSH only"):
                sup.Supervisor.for_maintenance(
                    refused,
                    clock=sup.NativeClock(),
                    keys=keys,
                    run=control,
                    logs=sink,
                )
        with pytest.raises(sup.SupervisorError, match="sshd groups refused"):
            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/"), (1001,))
        foreign_runtime = sup.Runtime(sup.ServiceSpec("core", ("/fixture/python",), Path("/")))
        with pytest.raises(sup.SupervisorError, match="cannot launch"):
            owner.start(foreign_runtime, 0)
        owner.services["core"] = foreign_runtime
        try:
            with pytest.raises(sup.SupervisorError, match="SSH only"):
                owner.tick()
        finally:
            del owner.services["core"]
        assert owner.state_dir is control
        assert owner._state_owner() == 0
        assert owner.status(0)["maintenance"] is True
        assert owner.status(0)["clock_mark"] == "UNAVAILABLE"
        assert owner.status(0)["log_persistence"] == "UNCONFIRMED"
        owner.refuse_pid_receipt()
        assert owner.status(0)["pid_receipt"] == "UNCONFIRMED"
        _, _, ticks = image._proc(os.getpid())
        control.write(
            "supervisor.pid", json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode()
        )
        stale_status = json.dumps(
            {"ts_mono_ns": sup.NativeClock.mono_ns(), "stopping": False}
        ).encode()
        control.write("status.json", stale_status)
        control.retire_supervisor_pid()
        assert control.read("supervisor.pid", 1024) is None
        assert control.read("status.json", 1024) == stale_status
        with pytest.MonkeyPatch.context() as paths:
            paths.setattr(image, "RUN", directory)
            with pytest.raises(image.ImageError, match="liveness metadata absent"):
                image.liveness(cast("image.Kernel", sup))
        sink.emit("sshd", "WARNING " + SYNTHETIC_TEXT, 0)
        sink.report(0)
        assert SYNTHETIC_TEXT not in output.getvalue()
        assert "***" in output.getvalue()
        assert not (directory / "sshd.log").exists()
        assert not (directory / "clock.mark").exists()
        control.write("supervisor.pid", b"foreign-owned-DATA")
        os.chown(directory / "supervisor.pid", 1, -1)
        with pytest.raises(sup.SupervisorError, match="ownership"):
            control.retire_supervisor_pid()
        assert (directory / "supervisor.pid").stat().st_uid == 1
    finally:
        if owner is not None:
            owner.close()
        keys.close()
        control.close()


def test_owned_pid_retirement_refuses_hostile_targets_without_healing(
    runtime: sup.Supervisor,
) -> None:
    run = runtime.run_dir
    run.write("supervisor.pid", b"actual-owned-DATA")
    run.retire_supervisor_pid()
    assert run.read("supervisor.pid", 1024) is None
    target = run.path / "untouched"
    target.write_bytes(b"untouched")
    target.chmod(0o600)
    link = run.path / "supervisor.pid"
    link.symlink_to(target)
    with pytest.raises(sup.SupervisorError):
        run.retire_supervisor_pid()
    assert link.is_symlink()
    assert target.read_bytes() == b"untouched"
    link.unlink()
    os.link(target, link)
    with pytest.raises(sup.SupervisorError):
        run.retire_supervisor_pid()
    assert link.exists()
    assert target.stat().st_nlink == 2


def _root_pid_write_fault_case(directory: Path, fault: str) -> None:  # noqa: PLR0915, C901 -- Whole real-filesystem fault and cleanup witness.
    """Actual Root PID path and syscalls; serve/TLS are observations, not SSH proof."""
    from deploy.router import supervisor_image as image  # noqa: PLC0415 -- Explicit Root-only IMAGE path.

    assert os.geteuid() == 0
    directory.mkdir(mode=0o700)
    run, logs, state, heartbeat = (
        directory / name for name in ("run", "logs", "state", "heartbeat")
    )
    for path in (run, logs, state, heartbeat, state / "core", state / "core-logs"):
        path.mkdir(mode=0o700)
        if path in (state, heartbeat, state / "core", state / "core-logs"):
            os.chown(path, image.CORE_UID, -1)
    pid_path, status_path = run / "supervisor.pid", run / "status.json"
    _, _, ticks = image._proc(os.getpid())
    old_pid = json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode()
    old_status = json.dumps({"ts_mono_ns": sup.NativeClock.mono_ns(), "stopping": False}).encode()
    initial = sup.SafeDirectory(run, 0)
    try:
        initial.write("supervisor.pid", old_pid)
        initial.write("status.json", old_status)
    finally:
        initial.close()
    identity = run.stat().st_dev, run.stat().st_ino
    actual_fsync, actual_open = os.fsync, os.open
    directory_syncs = 0
    observed_visible: list[bytes] = []
    served: list[bool] = []

    def injected_fsync(descriptor: int) -> None:
        nonlocal directory_syncs
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == identity:
            directory_syncs += 1
            if fault in {"postcommit", "retirement"} and directory_syncs == 2:
                # This is the actual path after SafeDirectory.write's real os.replace.
                assert pid_path.is_file()
                assert stat.S_IMODE(pid_path.stat().st_mode) == 0o600
                observed_visible.append(pid_path.read_bytes())
                assert json.loads(observed_visible[-1]) == {
                    "pid": os.getpid(),
                    "start_ticks": ticks,
                }
                raise OSError("DATA directory fsync after PID replacement")
            if fault == "retirement" and directory_syncs == 3:
                assert not pid_path.exists()
                raise OSError("DATA retirement fsync unconfirmed")
        actual_fsync(descriptor)

    def injected_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if fault == "prewrite" and flags & os.O_CREAT and flags & os.O_EXCL and dir_fd is not None:
            info = os.fstat(dir_fd)
            if (info.st_dev, info.st_ino) == identity:
                assert os.fsdecode(path).startswith(".supervisor-")
                assert not pid_path.exists()
                raise OSError("DATA PID temporary write not started")
        return actual_open(path, flags, mode, dir_fd=dir_fd)

    def observe_serve(owner: sup.Supervisor) -> None:
        assert not pid_path.exists()
        assert set(owner.services) == {"sshd"}
        assert owner.status(0)["maintenance"] is True
        assert owner.status(0)["pid_receipt"] == "UNCONFIRMED"
        served.append(True)

    reader, writer = os.pipe()
    os.write(writer, PAYLOAD)
    os.close(writer)
    with pytest.MonkeyPatch.context() as paths:
        for name, value in {
            "RUN": run,
            "LOGS": logs,
            "STATE": state,
            "CORE_RUN": heartbeat,
        }.items():
            paths.setattr(image, name, value)
        paths.setattr(image, "FD3", reader)  # Actual owned FIFO, not a fake Root key grant.
        paths.setattr(image, "ensure_tls", lambda _kernel: "ROOT_FS_ONLY_DATA")
        paths.setattr(sup.Supervisor, "serve", observe_serve)
        paths.setattr(os, "fsync", injected_fsync)
        paths.setattr(os, "open", injected_open)
        if fault == "retirement":
            with pytest.raises(OSError, match="retirement fsync"):
                image.run_services(cast("image.Kernel", sup), None, strict_modes_no=False)
            assert served == []
        else:
            image.run_services(cast("image.Kernel", sup), None, strict_modes_no=False)
            assert served == [True]
        assert not pid_path.exists()
        assert status_path.read_bytes() == old_status
        with pytest.raises(image.ImageError, match="liveness metadata absent"):
            image.liveness(cast("image.Kernel", sup))
    assert (len(observed_visible) == 1) == (fault in {"postcommit", "retirement"})
    assert directory_syncs >= 2


if __name__ == "__main__":
    import tempfile

    if sys.argv[1:] != ["--root-maintenance"]:
        raise SystemExit("explicit isolated Root maintenance selector required")
    with tempfile.TemporaryDirectory(prefix="supervisor-maintenance-") as temporary:
        _root_maintenance_native_case(Path(temporary) / "control")
        for fault in ("prewrite", "postcommit", "retirement"):
            _root_pid_write_fault_case(Path(temporary) / fault, fault)
    sys.stdout.write(
        json.dumps({"status": "ROOT_MAINTENANCE_FS_ONLY_PASS", "ssh_or_release_accepted": False})
        + "\n"
    )


# Real local socket/FD and proc witnesses below run as ordinary Linux UID1000.
# They do not establish Root0, uid1001 preparation or a deployed private mount.
def test_source_transport_refuses_and_closes_received_rights(tmp_path: Path) -> None:
    path = tmp_path / "public-data"
    path.write_bytes(b"public fixture only")
    descriptor = os.open(path, os.O_RDONLY)
    before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
    try:
        sender, receiver = socket.socketpair()
        with sender, receiver:
            sender.sendmsg(
                [b'{"verb":"sbox-source-status"}\n'],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", descriptor))],
            )
            during = {entry.name for entry in Path("/proc/self/fd").iterdir()}
            with pytest.raises(sup.SupervisorError, match="ancillary"):
                sup._source_control_piece(receiver)
            assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == during
        assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
    finally:
        os.close(descriptor)


def test_source_transport_preserves_closed_plain_frame() -> None:
    frame = b'{"verb":"sbox-source-status"}\n'
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(frame)
        assert sup._source_control_piece(receiver) == frame


def test_source_root_peer_rejects_actual_ordinary_native_uid() -> None:
    assert os.getuid() == os.geteuid() == 1000
    sender, receiver = socket.socketpair()
    with sender, receiver:
        with pytest.raises(sup.SupervisorError, match="Root"):
            sup._source_root_peer(receiver)
        sender.sendall(b"ordinary peer remains data")
        assert receiver.recv(64) == b"ordinary peer remains data"


def test_source_process_reads_actual_self_birth_and_uid_without_foreign_ns_link() -> None:
    view = sup._ProcCensus()
    try:
        birth, identities = sup._source_process(view, os.getpid())
        assert birth[3] > 0
        assert identities == (os.getuid(), os.geteuid(), os.geteuid(), os.geteuid())
        assert birth == sup._source_process(view, os.getpid())[0]
    finally:
        view.close()


def _root_source_borrower_native_case(directory: Path) -> None:  # noqa: PLR0915 -- One closed native Root lifecycle witness.
    """Root-only manual driver seam. No keys, real CLI, import or topology approval.

    The driver must provide an isolated /data mount and an empty fixed source category.
    This uses actual peer credentials and pidfds, never substituted UID/birth observers.
    """
    from deploy.router import supervisor_image as image  # noqa: PLC0415 -- Root-only fixed producer.

    assert os.getresuid() == (0, 0, 0)
    directory.mkdir(mode=0o700)
    control = sup.SafeDirectory(directory, 0)
    source = image._source_directory(cast("image.Kernel", sup))
    keys = sup.KeyPayload(bytearray(PAYLOAD))
    owner = None
    child = None
    connection = None
    endpoint = directory / "borrow.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) is None
        owner = sup.Supervisor.for_maintenance(
            sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")),
            clock=sup.NativeClock(),
            keys=keys,
            run=control,
            logs=sup.LogSink.for_unpersisted_output(control, keys, io.StringIO()),
        )
        left, right = socket.socketpair()
        with left, right:
            missing = owner._source_request(right, "sbox-source-status", 0)
        assert missing == {
            "format": "trader.vps.sbox-source.v1",
            "operation_id": None,
            "stage": "UNKNOWN_HELD",
            "generation": None,
            "accepted": False,
        }
        owner.bind_sbox_source(source, None)
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(3)
        child = os.fork()
        if child == 0:
            try:
                listener.close()
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                client.connect(str(endpoint))
                client.sendall(b"native Root lifecycle only")
                assert client.recv(1) == b"R"
                client.close()
            except (OSError, AssertionError):
                os._exit(79)
            os._exit(0)
        connection, _ = listener.accept()
        connection.settimeout(3)
        assert connection.recv(64) == b"native Root lifecycle only"
        reply = owner._source_request(connection, "core-key-borrow", 0)
        assert reply == {
            "format": "trader.vps.sbox-source.v1",
            "operation_id": None,
            "stage": "UNARMED",
            "generation": None,
            "accepted": True,
        }
        migration = owner._source_migration
        assert migration is not None
        assert set(migration.borrowers) == {child}
        with pytest.raises(sup.SupervisorError, match="physical cleanup unconfirmed"):
            migration.close()
        assert set(migration.borrowers) == {child}
        # No selected Core preparation means no latch, key pipe or child launch.
        refused = owner._source_request(connection, "sbox-source-prepare", 0)
        assert refused["accepted"] is False
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) is None
        connection.sendall(b"R")
        waited, status = os.waitpid(child, 0)
        assert waited == child
        assert status == 0
        child = None
        migration.retire_borrowers()
        assert migration.borrowers == {}
        migration.close()
        assert migration.can_close()
        # A durable old intent is a restart hold, not permission to run preparation again.
        source.write(
            "intent.json", b'{"operation_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}', mode=0o400
        )
        restored = sup._SourceMigration(owner, source, None)
        assert restored.status(accepted=True)["stage"] == "UNKNOWN_HELD"
        assert restored.latched
        assert restored.begin(0) is True
        assert restored.run is None
        assert restored.groups == {}
        restored.close()
    finally:
        if connection is not None:
            connection.close()
        listener.close()
        if child is not None and child > 0:
            with suppress(ProcessLookupError):
                os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        if owner is not None:
            owner.close()
        keys.close()
        source.close()
        control.close()


def _root_source_unknown_work_native_case(directory: Path) -> None:  # noqa: PLR0915 -- One actual native unknown-work/no-adoption witness.
    """Root-only isolated driver. Real uid1001 work is refused, never adopted/killed.

    The selected release is public fixture DATA, not an installed-release approval.
    No preparation child, CLI, vault access or key transport may be reached here.
    """
    from deploy.router import supervisor_image as image  # noqa: PLC0415 -- Fixed Root producer.

    assert os.getresuid() == (0, 0, 0)
    assert os.getppid() > 0  # Supplemental Root helper, never PID1 acceptance.
    assert sup.image_role_identity(os.getpid())[3] == os.getppid()
    directory.mkdir(mode=0o700)
    handles = []
    keys = sup.KeyPayload(bytearray(PAYLOAD))
    owner = None
    child = None
    reader, writer = os.pipe()
    try:
        for name, uid in (("run", 0), ("logs", 0), ("state", 1001), ("heartbeat", 1001)):
            path = directory / name
            path.mkdir(mode=0o700)
            os.chown(path, uid, uid)
            handles.append(sup.SafeDirectory(path, uid))
        run, logs, state, heartbeat = handles
        source = image._source_directory(cast("image.Kernel", sup))
        handles.append(source)
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) is None
        core = sup.core_service(directory, directory / "bootstrap.toml", (1004,))
        owner = sup.Supervisor(
            (sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")), core),
            clock=sup.NativeClock(),
            keys=keys,
            run=run,
            logs=sup.LogSink(logs, keys, io.StringIO()),
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=0,
            watchdog_poll_s=2,
        )
        preparation = image.wrapper_command(
            cast("image.Kernel", sup),
            "vault",
            directory,
            ("vault", "backup", "--prepare-sbox-import"),
        )
        owner.bind_sbox_source(source, preparation)
        migration = owner._source_migration
        assert migration is not None
        child = os.fork()
        if child == 0:
            try:
                os.close(reader)
                os.setgroups([])
                os.setresgid(1001, 1001, 1001)
                os.setresuid(1001, 1001, 1001)
                os.write(writer, b"Q")
                os.close(writer)
                signal.pause()
            except OSError:
                os._exit(79)
            os._exit(0)
        os.close(writer)
        writer = -1
        assert os.read(reader, 1) == b"Q"
        assert migration.begin(sup.NativeClock.mono_ns())
        intent = source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400)
        assert intent is not None
        migration.tick()
        assert migration.stage == "UNKNOWN_HELD"
        assert migration.latched
        assert migration.run is None
        assert migration.groups == {}
        assert os.waitpid(child, os.WNOHANG) == (0, 0)
        assert child not in migration.borrowers
        assert source.read("started.json", sup.CONTROL_LIMIT, mode=0o400) is None
        assert source.read("quiesced.json", sup.CONTROL_LIMIT, mode=0o400) is None
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) == intent
        with pytest.raises(sup.SupervisorError, match="holds product"):
            owner._source_start_allowed(owner.services["core"])
        owner._source_start_allowed(owner.services["sshd"])
        with pytest.raises(sup.SupervisorError, match="restart"):
            owner.request_restart("core", sup.NativeClock.mono_ns())
        # A fresh real Root peer cannot borrow after the durable latch.
        sender, receiver = socket.socketpair()
        with sender, receiver:
            before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
            refused_borrow = owner._source_request(
                receiver, "core-key-borrow", sup.NativeClock.mono_ns()
            )
            assert refused_borrow == migration.status(accepted=False)
            assert refused_borrow["stage"] == "UNKNOWN_HELD"
            assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) == intent
    finally:
        if reader >= 0:
            os.close(reader)
        if writer >= 0:
            os.close(writer)
        if child is not None and child > 0:
            with suppress(ProcessLookupError):
                os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        if owner is not None:
            owner.close()
        keys.close()
        for handle in reversed(handles):
            handle.close()


def test_source_unknown_retires_owned_native_group_data_but_does_not_assert_reaped(
    tmp_path: Path,
) -> None:
    """Actual ordinary process cleanup only; the state shell is DATA, not Root admission."""
    group = sup._HelperGroup()
    run = sup._SourceRun(group)
    child = None
    reaped = False
    try:
        child = sup._fork_exec(
            (sys.executable, "-I", "-c", "import os,signal;os.write(1,b'LIVE');signal.pause()"),
            tmp_path,
            {"PATH": "/usr/bin:/bin"},
            None,
            helper_group=group,
        )
        run.child = child
        assert select.select([child.log_fd], [], [], 3)[0] == [child.log_fd]
        assert os.read(child.log_fd, 4) == b"LIVE"
        group.bind()
        assert group.pidfd is not None
        assert not sup._source_pidfd_terminal(group.pidfd)
        # No native constructor is bypassed to obtain permission. This shell exercises
        # only retirement of the already genuinely owned group created just above.
        state_data = object.__new__(sup._SourceMigration)
        state_data.run = run
        state_data.operation = None
        state_data.admitted = False
        state_data.unknown()
        assert state_data.latched
        assert state_data.stage == "UNKNOWN_HELD"
        assert run.closed is False
        assert run.status is None
        assert select.select([group.pidfd], [], [], 3)[0] == [group.pidfd]
        assert group.observe_terminal()
        waited, status = os.waitpid(child.pid, 0)
        group.consumed(child.pid)
        reaped = True
        assert waited == child.pid
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        # Physical cleanup is independent evidence; unknown() never fabricated it.
        assert run.closed is False
        assert run.status is None
    finally:
        if child is not None:
            if not reaped:
                group.kill()
                assert group.pidfd is not None
                assert select.select([group.pidfd], [], [], 3)[0] == [group.pidfd]
                assert group.observe_terminal()
                os.waitpid(child.pid, 0)
                group.consumed(child.pid)
            os.close(child.log_fd)
        group.close()


def _root_source_complete_native_case(directory: Path) -> None:  # noqa: PLR0912, PLR0915 -- One whole actual Root/uid1001 retirement and native CLI transaction.
    """Isolated Root driver only; public fixture, not installed-image/deployment proof.

    Root creates a fresh public encrypted fixture and then assigns that fixture to
    uid1001. That setup is DATA, not preparation of a user's private Core source.
    The target uses actual Supervisor-owned processes, native identities, FD3 and CLI.
    """
    from deploy.router import supervisor_image as image  # noqa: PLC0415 -- Fixed Root consumer.

    from trader.admin.vault.fileformat import FileKeys, derive  # noqa: PLC0415 -- Public fixture setup only.
    from trader.admin.vault.filevault import FileVault  # noqa: PLC0415 -- Public fixture setup only.
    from trader.admin.vault.secret import Secret  # noqa: PLC0415 -- Synthetic record, never a credential.
    from trader.admin.vault.vault import DEFAULT_NAMESPACE  # noqa: PLC0415 -- Exact existing format.
    from trader.admin.vault.vaultkey import VaultKey  # noqa: PLC0415 -- Public synthetic token checksum.
    from trader_domain.clock import SystemClock  # noqa: PLC0415 -- Real fixture crypto owner Clock.

    assert os.getresuid() == (0, 0, 0)
    assert os.getppid() > 0  # Supplemental Root helper, never PID1 acceptance.
    assert sup.image_role_identity(os.getpid())[3] == os.getppid()
    sup.harden_root()
    vault_path = Path("/data/vault")
    assert not vault_path.exists()  # Never inspect, adopt or overwrite an existing vault.
    vault_path.mkdir(mode=0o700)
    key = VaultKey(b"Q" * 32)
    try:
        payload = ("current=" + key.render_text() + "\nnext=\n").encode("ascii")
        file_keys = FileKeys(derive(key), None, ())
    finally:
        key.wipe()
    fixture = FileVault.create(
        str(vault_path), file_keys, expected_uid=0, namespace=DEFAULT_NAMESPACE, clock=SystemClock()
    )
    with Secret(b"PUBLIC-ROOT-TRANSITION-FIXTURE") as value:
        fixture.store("public_probe", value)
    generation = fixture.generation()
    before = (vault_path / "vault.tv1").read_bytes()
    assert (vault_path / "vault.tv1").stat().st_nlink > 1
    history = {
        entry.relative_to(vault_path).as_posix(): (entry.stat().st_ino, entry.read_bytes())
        for entry in vault_path.rglob("*")
        if entry.is_file()
        and entry.relative_to(vault_path).as_posix() not in {"vault.tv1", "vault.lock"}
    }
    # Eligible public-fixture ownership only. No production file or private source is touched.
    for entry in vault_path.rglob("*"):
        os.chown(entry, 1001, 1001, follow_symlinks=False)
    os.chown(vault_path, 1001, 1001)
    del fixture, file_keys
    assert not directory.exists()
    for parent in directory.parents:
        info = parent.stat()
        assert info.st_uid == 0
        assert not info.st_mode & 0o022
        assert info.st_mode & 0o001  # Driver must provide a traversable public-fixture ancestry.
    directory.mkdir(mode=0o755)
    directory.chmod(0o755)  # Only this newly created public DATA leaf, never an ancestor.
    handles = []
    keys = sup.KeyPayload(bytearray(payload))
    owner = None
    try:
        for name, uid in (("run", 0), ("logs", 0), ("state", 1001), ("heartbeat", 1001)):
            path = directory / name
            path.mkdir(mode=0o700)
            os.chown(path, uid, uid)
            handles.append(sup.SafeDirectory(path, uid))
        run, logs, state, heartbeat = handles
        source = image._source_directory(cast("image.Kernel", sup))
        handles.append(source)
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) is None
        program = (
            "import os,signal;"
            "from trader.admin.vault.process_guard import guard_process;guard_process();"
            "p=os.fork();"
            "os.write(1,b'OWNED_READY\\n');"
            "signal.pause()"
        )
        core = sup.ServiceSpec("core", (sys.executable, "-I", "-c", program), directory, (1004,))
        portal = sup.ServiceSpec(
            "portal",
            (
                sys.executable,
                "-I",
                "-c",
                "import os,signal;os.write(1,b'PORTAL_READY');signal.pause()",
            ),
            directory,
        )
        owner = sup.Supervisor(
            (sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")), core, portal),
            clock=sup.NativeClock(),
            keys=keys,
            run=run,
            logs=sup.LogSink(logs, keys, io.StringIO()),
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=0,
            watchdog_poll_s=2,
        )
        preparation = sup.ServiceSpec(
            "core",
            (
                sys.executable,
                "-I",
                "-m",
                "trader.admin.vault",
                "--vault-key-fd",
                "3",
                "vault",
                "backup",
                "--prepare-sbox-import",
            ),
            directory,
            (1004,),
        )
        owner.bind_sbox_source(source, preparation)
        for name in ("core", "portal"):
            row = owner.services[name]
            owner.start(row, owner.clock.mono_ns())
            assert row.child is not None
            assert select.select([row.child.log_fd], [], [], 3)[0] == [row.child.log_fd]
            assert os.read(row.child.log_fd, sup.READ_BYTES)
        original_pids: set[int] = set()
        for name in ("core", "portal"):
            child = owner.services[name].child
            assert child is not None
            original_pids.add(child.pid)
        assert len(original_pids) == 2
        migration = owner._source_migration
        assert migration is not None
        left, right = socket.socketpair()
        with left, right:
            reply = owner._source_request(right, "sbox-source-prepare", owner.clock.mono_ns())
        assert reply["accepted"] is True
        intent = source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400)
        assert intent is not None
        assert source.read("started.json", sup.CONTROL_LIMIT, mode=0o400) is None
        deadline = owner.clock.mono_ns() + sup.APPLICATION_GRACE * NS
        while migration.stage not in {"PREPARED", "UNKNOWN_HELD"}:
            now = owner.clock.mono_ns()
            assert now < deadline
            owner._reap(now)
            migration.drain()
            migration.tick()
            select.select([], [], [], 0.01)
        assert migration.stage == "PREPARED"
        assert migration.generation == generation
        assert migration.groups == {}
        assert migration.borrowers == {}
        assert migration.run is not None
        assert migration.run.status == 0
        assert migration.run.closed
        assert migration.run.eof
        assert migration.run.child is not None
        assert migration.run.child.log_fd == -1
        assert not migration.group_cleanup_unconfirmed
        assert not migration.borrower_cleanup_unconfirmed
        assert all(owner.services[name].child is None for name in ("core", "portal"))
        for pid in original_pids:
            with pytest.raises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)
        assert sup._source_core_census() == set()
        assert (vault_path / "vault.tv1").read_bytes() == before
        assert (vault_path / "vault.tv1").stat().st_nlink == 1
        assert {
            entry.relative_to(vault_path).as_posix(): (entry.stat().st_ino, entry.read_bytes())
            for entry in vault_path.rglob("*")
            if entry.is_file()
            and entry.relative_to(vault_path).as_posix() not in {"vault.tv1", "vault.lock"}
        } == history
        assert source.read("prepared.json", sup.CONTROL_LIMIT, mode=0o400) is not None
        pid = migration.run.child.pid
        operation = migration.operation
        assert migration.begin(owner.clock.mono_ns())
        assert migration.run.child.pid == pid
        assert migration.operation == operation
        assert source.read("intent.json", sup.CONTROL_LIMIT, mode=0o400) == intent
        migration.close()
    finally:
        try:
            if owner is not None:
                try:
                    owner._abort()
                finally:
                    owner.close()
        finally:
            keys.close()
            for handle in reversed(handles):
                handle.close()


@pytest.mark.parametrize("role", ["core", "preparation"])
def test_source_consumed_close_failure_preserves_reap_truth_and_runtime_callback_data(  # noqa: PLR0915 -- Whole native process/FD-fault retirement oracle.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
) -> None:
    """Actual owned process/FD fault. DATA state is not native Root admission."""
    group = sup._HelperGroup()
    child = None
    reaped = False
    retained_fd = None
    original_close = os.close
    try:
        child = sup._fork_exec(
            (sys.executable, "-I", "-c", "pass"),
            tmp_path,
            {"PATH": "/usr/bin:/bin"},
            None,
            helper_group=group,
        )
        assert group.pidfd is not None
        assert select.select([group.pidfd], [], [], 3)[0] == [group.pidfd]
        assert group.observe_terminal()
        group.capture()
        assert group.members == {}
        waited, status = os.waitpid(child.pid, 0)
        reaped = True
        assert waited == child.pid
        assert status == 0
        retained_fd = group.pidfd
        assert retained_fd is not None
        state_data = object.__new__(sup._SourceMigration)
        state_data.groups = {role: group}
        state_data.run = sup._SourceRun(group, child) if role == "preparation" else None
        state_data.operation = None
        state_data.admitted = False
        state_data.group_cleanup_unconfirmed = False
        attempts: list[int] = []

        def fail_owned_close(descriptor: int) -> None:
            if descriptor == retained_fd:
                attempts.append(descriptor)
                raise OSError(errno.EIO, "synthetic owned close failure")
            original_close(descriptor)

        with monkeypatch.context() as fault:
            fault.setattr(os, "close", fail_owned_close)
            assert state_data.consumed(child.pid, status) is (role == "preparation")
            assert state_data.consumed(child.pid, status) is False
        assert attempts == [retained_fd]
        assert state_data.stage == "UNKNOWN_HELD"
        assert state_data.group_cleanup_unconfirmed
        assert state_data.groups == {}
        assert group.pid is None
        assert vars(group)["pidfd"] is None
        if role == "preparation":
            assert state_data.run is not None
            assert state_data.run.status == status
            assert state_data.run.closed is False
        # The deliberately failed close left this exact descriptor open. Only
        # test cleanup retires it; production kept uncertainty and never retried it.
        os.fstat(retained_fd)
    finally:
        if retained_fd is not None:
            original_close(retained_fd)
        if child is not None:
            if not reaped:
                group.kill()
                os.waitpid(child.pid, 0)
            original_close(child.log_fd)
        if group.pidfd is not None:
            group.close()


def _observed_runtime_authority_data(row: sup.Runtime) -> tuple[sup.Child | None, int | None]:
    """Read current fields after a real callback; no static-narrowing assumption."""
    return row.child, row.kill_at


@pytest.mark.parametrize("fault", ["drain", "log-close"])
def test_source_reap_cleanup_failure_retires_numeric_runtime_before_next_tick(  # noqa: C901, PLR0915 -- Whole actual waitpid/FD-fault/next-tick schedule.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Real ordinary process and FD fault; DATA owner is not Root/uid1001 admission."""
    group = sup._HelperGroup()
    child = None
    reaped = False
    attempts: list[int] = []
    original_read, original_close = os.read, os.close
    with ExitStack() as resources:
        handles = []
        for name in ("run", "logs", "state", "heartbeat"):
            path = tmp_path / name
            path.mkdir(mode=0o700)
            handle = sup.SafeDirectory(path, os.geteuid())
            resources.callback(handle.close)
            handles.append(handle)
        run, logs, state, heartbeat = handles
        keys = sup.KeyPayload(bytearray(PAYLOAD))
        resources.callback(keys.close)
        sink = sup.LogSink(logs, keys, io.StringIO())
        resources.callback(sink.close)
        owner = sup.Supervisor(
            (
                sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), tmp_path),
                sup.core_service(tmp_path, tmp_path / "bootstrap.toml", (1004,)),
            ),
            clock=sup.NativeClock(),
            keys=keys,
            run=run,
            logs=sink,
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=0,
            watchdog_poll_s=2,
        )
        resources.callback(owner.selector.close)
        source_data = object.__new__(sup._SourceMigration)
        source_data.owner = owner
        source_data.directory = run
        source_data.preparation = None
        source_data.groups = {"core": group}
        source_data.borrowers = {}
        source_data.run = None
        source_data.operation = None
        source_data.generation = None
        source_data.stage = "QUIESCING"
        source_data.latched = True
        source_data.admitted = False
        source_data.borrower_cleanup_unconfirmed = False
        source_data.group_cleanup_unconfirmed = False
        owner._source_migration = source_data
        row = owner.services["core"]
        try:
            child = sup._fork_exec(
                (sys.executable, "-I", "-c", "print('PUBLIC_CHILD')"),
                tmp_path,
                {"PATH": "/usr/bin:/bin"},
                None,
                helper_group=group,
                track_pidfd=True,
            )
            row.child = child
            row.kill_at = owner.clock.mono_ns()
            owner.selector.register(child.log_fd, selectors.EVENT_READ, row)
            assert group.pidfd is not None
            assert select.select([group.pidfd], [], [], 3)[0] == [group.pidfd]
            old_pid, log_fd = child.pid, child.log_fd
            witness_fd = os.dup(group.pidfd)
            resources.callback(original_close, witness_fd)

            def fail_read(descriptor: int, count: int) -> bytes:
                if descriptor == log_fd and fault == "drain":
                    raise OSError(errno.EIO, "synthetic retired log read")
                return original_read(descriptor, count)

            def fail_close(descriptor: int) -> None:
                if descriptor == log_fd and fault == "log-close":
                    attempts.append(descriptor)
                    raise OSError(errno.EIO, "synthetic retired log close")
                original_close(descriptor)

            with monkeypatch.context() as failure:
                failure.setattr(os, "read", fail_read)
                failure.setattr(os, "close", fail_close)
                source_data.reap(owner.clock.mono_ns())
            with pytest.raises(ChildProcessError):
                os.waitid(os.P_PIDFD, witness_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            reaped = True
            active, kill_at = _observed_runtime_authority_data(row)
            assert active is None  # First old-source failure: actual stale numeric authority.
            assert kill_at is None
            assert row.cleanup_unconfirmed
            assert row.retiring_io is not None
            assert not hasattr(row.retiring_io, "pid")
            assert row.retiring_io.log_fd == -1
            assert row.retiring_io.ready_fd is None
            assert row.retiring_io.pid_fd is None
            assert source_data.stage == "UNKNOWN_HELD"
            assert source_data.group_cleanup_unconfirmed
            assert source_data.groups == {}
            signals: list[int] = []
            # Ordinary DATA has no Root launch authority. Defer only unrelated
            # SSH startup; keep the real next-tick kill-authority branch active.
            owner.services["sshd"].retry_at = owner.clock.mono_ns() + sup.APPLICATION_GRACE * sup.NS
            with monkeypatch.context() as observation:
                observation.setattr(sup, "_signal_group", lambda pid, _signal: signals.append(pid))
                owner.tick()
            assert old_pid not in signals
            assert _observed_runtime_authority_data(row)[0] is None
            with pytest.raises(sup.SupervisorError, match="cleanup unconfirmed"):
                owner.close()
            if fault == "log-close":
                assert attempts == [log_fd]
                os.fstat(log_fd)  # The injected failure deliberately never called native close.
            else:
                assert attempts == []
        finally:
            if child is not None and not reaped:
                group.kill()
                assert group.pidfd is not None
                assert select.select([group.pidfd], [], [], 3)[0] == [group.pidfd]
                assert group.observe_terminal()
                os.waitpid(child.pid, 0)
                group.consumed(child.pid)
            closed_fault_fd = attempts[0] if attempts else None
            if closed_fault_fd is not None:
                original_close(closed_fault_fd)  # Known unclosed injected FD; test cleanup only.
            if child is not None:
                for descriptor in (child.log_fd, child.ready_fd, child.pid_fd):
                    if descriptor is not None and descriptor >= 0 and descriptor != closed_fault_fd:
                        original_close(descriptor)
            if group.pidfd is not None:
                group.close()


# --- ROLE=workshop mount observation (ROOT_BENCH_LEAF_ACK S2.1, Q-B9, Q-B13) ---------------------


class _MountCensus:
    """DATA stand-in of the guarded procfs census: its fixed mountinfo bytes, checked, closed."""

    def __init__(self, mounts: bytes) -> None:
        self.mounts = mounts
        self.checked = 0
        self.closed = 0

    def check(self) -> None:
        self.checked += 1

    def close(self) -> None:
        self.closed += 1


@dataclass(frozen=True)
class _Vfs:
    f_flag: int


class _MountOs:
    """The kernel's view of ``os``: euid and statvfs are DATA; every other name is the real one."""

    def __init__(self, euid: int, readonly: frozenset[bytes]) -> None:
        self.euid = euid
        self.readonly = readonly

    def geteuid(self) -> int:
        return self.euid

    def statvfs(self, path: bytes) -> _Vfs:
        return _Vfs(os.ST_RDONLY if path in self.readonly else 0)

    def __getattr__(self, name: str) -> object:
        return getattr(os, name)


_ROOT_ID = 24  # the one visible container root mount's kernel mount ID (field 1)


def _mount_line(
    mount_id: int,
    device: str,
    root: str,
    point: str,
    options: str = "rw",
    *,
    parent: int = _ROOT_ID,
) -> bytes:
    """One mountinfo line; ``parent`` is field 2, the kernel ID of the mount it sits on."""
    return (
        f"{mount_id} {parent} {device} {root} {point} {options},relatime shared:{mount_id} - "
        "ext4 /dev/nvme1n1 rw"
    ).encode("ascii")


_ROOTFS = f"{_ROOT_ID} 1 0:31 / / rw,relatime - overlay overlay rw".encode("ascii")
_SI = _mount_line(36, "259:3", "/workshop/data", "/data/si")
_SI_OUT = _mount_line(37, "259:3", "/si-out", "/data/si-out")


def _observe(
    monkeypatch: pytest.MonkeyPatch,
    lines: list[bytes],
    *,
    euid: int = 0,
    readonly: frozenset[bytes] = frozenset(),
) -> tuple[bool, _MountCensus]:
    census = _MountCensus(b"\n".join(lines) + b"\n")
    monkeypatch.setattr(sup, "_ProcCensus", lambda: census)
    monkeypatch.setattr(sup, "os", _MountOs(euid, readonly))
    return sup.workshop_mount_observation(), census


def _with(*extra: bytes) -> list[bytes]:
    return [_ROOTFS, _SI, _SI_OUT, *extra]


_NONE: frozenset[bytes] = frozenset()
_LAYOUTS: dict[str, tuple[list[bytes], frozenset[bytes], bool]] = {
    "the-two-leaf-mounts": (_with(), _NONE, True),
    "the-two-leaf-mounts-in-another-line-order": ([_SI_OUT, _SI, _ROOTFS], _NONE, True),
    "a-mount-outside-data-is-not-counted": (
        _with(_mount_line(40, "0:50", "/", "/run/elsewhere")),
        _NONE,
        True,
    ),
    "si-missing": ([_ROOTFS, _SI_OUT], _NONE, False),
    "si-twice": (_with(_mount_line(38, "259:4", "/again", "/data/si", parent=36)), _NONE, False),
    "si-ro-option": (
        [_ROOTFS, _mount_line(36, "259:3", "/workshop/data", "/data/si", "ro"), _SI_OUT],
        _NONE,
        False,
    ),
    "si-ro-statvfs": (_with(), frozenset({b"/data/si"}), False),
    "si-out-missing": ([_ROOTFS, _SI], _NONE, False),
    "si-out-twice": (
        _with(_mount_line(39, "259:4", "/again", "/data/si-out", parent=37)),
        _NONE,
        False,
    ),
    "si-out-ro-option": (
        [_ROOTFS, _SI, _mount_line(37, "259:3", "/si-out", "/data/si-out", "ro")],
        _NONE,
        False,
    ),
    "si-out-ro-statvfs": (_with(), frozenset({b"/data/si-out"}), False),
    "foreign-sb": (_with(_mount_line(40, "259:3", "/sb", "/data/sb")), _NONE, False),
    "foreign-state": (_with(_mount_line(40, "259:3", "/vps/state", "/data/state")), _NONE, False),
    "foreign-vault": (_with(_mount_line(40, "259:3", "/vps/vault", "/data/vault")), _NONE, False),
    "other-data-mount": (_with(_mount_line(40, "259:4", "/brain", "/data/brain")), _NONE, False),
    "nested-under-si": (
        _with(_mount_line(40, "259:4", "/x", "/data/si/keys", parent=36)),
        _NONE,
        False,
    ),
    "nested-alias-under-si-out": (
        _with(_mount_line(40, "259:3", "/workshop/data", "/data/si-out/alias", parent=37)),
        _NONE,
        False,
    ),
    "escaped-name-is-not-si": (
        [_ROOTFS, _mount_line(36, "259:3", "/workshop/data", "/data/si\\040x"), _SI_OUT],
        _NONE,
        False,
    ),
}


@pytest.mark.parametrize("layout", sorted(_LAYOUTS))
def test_workshop_mount_observation_requires_one_rw_si_one_rw_si_out_and_no_foreign_mount(
    monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    lines, readonly, expected = _LAYOUTS[layout]
    observed, census = _observe(monkeypatch, lines, readonly=readonly)
    assert observed is expected
    assert (census.checked, census.closed) == (1, 1)  # the census is rechecked, then retired


def test_workshop_mount_observation_requires_root_before_any_census(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden() -> object:
        raise AssertionError("no census without the Root observer")

    monkeypatch.setattr(sup, "_ProcCensus", forbidden)
    monkeypatch.setattr(sup, "os", _MountOs(1000, _NONE))
    with pytest.raises(sup.SupervisorError, match=r"^workshop mount observer root required$"):
        sup.workshop_mount_observation()


def _leaves(si_parent: int, out_parent: int) -> list[bytes]:
    return [
        _mount_line(36, "259:3", "/workshop/data", "/data/si", parent=si_parent),
        _mount_line(37, "259:3", "/si-out", "/data/si-out", parent=out_parent),
    ]


_DATA_MOUNT = _mount_line(30, "259:3", "/sb", "/data")  # nvme1/sb mounted at /data, first
_STACKED_DATA = _mount_line(40, "259:5", "/elsewhere", "/data")  # mounted after the leaves
_ELSEWHERE = _mount_line(41, "0:50", "/", "/run/elsewhere")
_STACKED_ROOT = b"50 24 0:60 / / rw,relatime - overlay overlay rw"

# ROOT_BENCH_REVIEW_ACK c00d7001 decision2: no mount at /data at all, exactly one visible
# container root mount, and each leaf's parent mount ID is exactly that root's mount ID.
_PROVENANCE: dict[str, tuple[list[bytes], bool]] = {
    "valid-two-leaf-baseline": ([_ROOTFS, *_leaves(_ROOT_ID, _ROOT_ID)], True),
    "foreign-private-source-at-data-under-the-leaves": (
        [_ROOTFS, _DATA_MOUNT, *_leaves(30, 30)],
        False,
    ),
    "docker-data-volume-under-the-leaves": (
        [_ROOTFS, _mount_line(30, "259:3", "/docker/volume", "/data"), *_leaves(30, 30)],
        False,
    ),
    "data-stacked-over-the-leaves-hides-them": (
        [_ROOTFS, *_leaves(_ROOT_ID, _ROOT_ID), _STACKED_DATA],
        False,
    ),
    "data-stacked-over-the-leaves-listed-first": (
        [_ROOTFS, _STACKED_DATA, *_leaves(_ROOT_ID, _ROOT_ID)],
        False,
    ),
    "si-parent-is-an-unlisted-mount": ([_ROOTFS, *_leaves(99, _ROOT_ID)], False),
    "si-out-parent-is-another-visible-mount": (
        [_ROOTFS, _ELSEWHERE, *_leaves(_ROOT_ID, 41)],
        False,
    ),
    "si-parent-is-si-out": ([_ROOTFS, *_leaves(37, _ROOT_ID)], False),
    "si-out-parent-is-the-roots-own-parent": ([_ROOTFS, *_leaves(_ROOT_ID, 1)], False),
    "root-mount-missing": (_leaves(_ROOT_ID, _ROOT_ID), False),
    "root-mount-stacked-leaves-on-the-first": (
        [_ROOTFS, _STACKED_ROOT, *_leaves(_ROOT_ID, _ROOT_ID)],
        False,
    ),
    "root-mount-stacked-leaves-on-the-second": (
        [_ROOTFS, _STACKED_ROOT, *_leaves(50, 50)],
        False,
    ),
}


@pytest.mark.parametrize("layout", sorted(_PROVENANCE))
def test_workshop_mount_observation_requires_both_leaves_on_the_one_container_root_mount(
    monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    """Kernel mount IDs, never line order: a /data mount, hidden parent or second root refuse."""
    lines, expected = _PROVENANCE[layout]
    observed, census = _observe(monkeypatch, lines)
    assert observed is expected
    assert (census.checked, census.closed) == (1, 1)


def _pair(si_device: str, si_root: str, out_device: str, out_root: str) -> list[bytes]:
    return [
        _ROOTFS,
        _mount_line(36, si_device, si_root, "/data/si"),
        _mount_line(37, out_device, out_root, "/data/si-out"),
    ]


_SEPARATION: dict[str, tuple[list[bytes], bool]] = {
    "same-source": (_pair("259:3", "/workshop/data", "259:3", "/workshop/data"), False),
    "si-out-contains-si": (_pair("259:3", "/workshop/data", "259:3", "/workshop"), False),
    "si-contains-si-out": (_pair("259:3", "/workshop", "259:3", "/workshop/si-out"), False),
    "si-out-is-the-whole-device": (_pair("259:3", "/workshop/data", "259:3", "/"), False),
    "si-is-the-whole-device": (_pair("259:3", "/", "259:3", "/si-out"), False),
    "escaped-equal-roots": (_pair("259:3", "/work\\040shop", "259:3", "/work\\040shop"), False),
    "disjoint-roots-one-device": (_pair("259:3", "/workshop/data", "259:3", "/si-out"), True),
    "sibling-roots-sharing-a-prefix": (_pair("259:3", "/si", "259:3", "/si-out"), True),
    "equal-roots-two-devices": (_pair("259:3", "/x", "259:4", "/x"), True),
    "escaped-sibling-roots": (_pair("259:3", "/si", "259:3", "/si\\040out"), True),
}


@pytest.mark.parametrize("layout", sorted(_SEPARATION))
def test_workshop_mount_observation_refuses_si_and_si_out_from_one_or_nested_sources(
    monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    """One device: neither root equal to or containing the other, by components, either way."""
    lines, expected = _SEPARATION[layout]
    observed, census = _observe(monkeypatch, lines)
    assert observed is expected
    assert census.closed == 1


@pytest.mark.parametrize(
    ("raw", "components"),
    [
        (b"/", ()),
        (b"/data", (b"data",)),
        (b"/data/si-out", (b"data", b"si-out")),
        (b"/si out", (b"si out",)),
    ],
)
def test_mount_components_are_whole_decoded_path_components(
    raw: bytes, components: tuple[bytes, ...]
) -> None:
    assert sup._mount_components(raw) == components
    assert sup._mount_within((), components)  # "/" contains every root
    assert sup._mount_within(components, components)  # a root contains itself (equal roots)
    assert not sup._mount_within((b"si",), (b"si-out",))  # never a bare string prefix


@pytest.mark.parametrize("raw", [b"", b"data/si", b"/data//si", b"/data/./si", b"/data/../sb"])
def test_a_malformed_mount_path_is_refused_never_normalized(raw: bytes) -> None:
    with pytest.raises(sup.SupervisorError, match=r"^workshop mount path refused$"):
        sup._mount_components(raw)


@pytest.mark.parametrize("point", ["/data/../data/sb", "/data/./sb", "/data//si"])
def test_a_malformed_mount_point_line_refuses_the_whole_observation(
    monkeypatch: pytest.MonkeyPatch, point: str
) -> None:
    lines = _with(_mount_line(40, "259:4", "/x", point))
    with pytest.raises(sup.SupervisorError, match=r"^workshop mount path refused$"):
        _observe(monkeypatch, lines)


@pytest.mark.parametrize("root", ["/workshop/../si-out", "/./si-out"])
def test_a_malformed_si_out_root_refuses_the_separation_check(
    monkeypatch: pytest.MonkeyPatch, root: str
) -> None:
    with pytest.raises(sup.SupervisorError, match=r"^workshop mount path refused$"):
        _observe(monkeypatch, _pair("259:3", "/workshop/data", "259:3", root))


def _release_control_data() -> dict[str, object]:
    return {
        "verb": "release.observe",
        "operation": "observe",
        "request_id": "a" * 32,
        "candidate": "stage-" + "b" * 32,
        "bundle_sha256": "c" * 64,
    }


def test_release_control_accepts_only_closed_original_purposes_and_candidate_names() -> None:
    fields = _release_control_data()
    expected = ("a" * 32, "observe", "stage-" + "b" * 32, "c" * 64)
    assert sup._release_key(fields) == expected
    for verb in ("release.observe", "release.poll"):
        assert sup._release_key({**fields, "verb": verb}) == expected
    selfcheck = {
        **fields,
        "verb": "release.selfcheck",
        "operation": "selfcheck",
        "candidate": "0.0.0.dev1",
    }
    assert sup._release_key(selfcheck) == ("a" * 32, "selfcheck", "0.0.0.dev1", "c" * 64)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("verb", "restart"),
        ("verb", "release.selfcheck"),
        ("operation", "activate"),
        ("operation", ["observe"]),
        ("request_id", "A" * 32),
        ("request_id", "a" * 31),
        ("request_id", True),
        ("candidate", "../escape"),
        ("candidate", "/data/releases/0.0.0.dev1"),
        ("candidate", "stage-" + "b" * 31),
        ("candidate", ["0.0.0.dev1"]),
        ("bundle_sha256", "C" * 64),
        ("bundle_sha256", "c" * 63),
        ("bundle_sha256", None),
    ],
)
def test_release_control_fault_cannot_supply_path_uid_or_arbitrary_command(
    field: str, value: object
) -> None:
    healthy = _release_control_data()
    assert sup._release_key(healthy)[1] == "observe"
    with pytest.raises(sup.SupervisorError, match="release frame"):
        sup._release_key({**healthy, field: value})
    assert sup._release_key(healthy)[1] == "observe"


@pytest.mark.parametrize("field", ["verb", "operation", "request_id", "candidate", "bundle_sha256"])
def test_release_control_requires_every_binding_and_refuses_additional_authority(
    field: str,
) -> None:
    fields = _release_control_data()
    assert sup._release_key(fields)[0] == "a" * 32
    missing = dict(fields)
    del missing[field]
    with pytest.raises(sup.SupervisorError, match="release frame"):
        sup._release_key(missing)
    for name, value in (("uid", 0), ("argv", ["/bin/sh"]), ("path", "/foreign")):
        with pytest.raises(sup.SupervisorError, match="release frame"):
            sup._release_key({**fields, name: value})


def test_release_selfcheck_uses_only_original_keyless_l8_argv_and_core_privilege_drop() -> None:
    name = "stage-" + "b" * 32
    argv = sup._release_selfcheck_argv(name)
    assert argv == (
        "/data/releases/" + name + "/venv/bin/python",
        "-I",
        "-B",
        "-m",
        "trader.sys.service.selfcheck",
        "--bootstrap",
        "/etc/trader/bootstrap.toml",
    )
    spec = sup.ServiceSpec("core", argv, Path("/data/releases") / name, (1004,))
    command = spec.command()
    assert "--reuid=1001" in command
    assert "--regid=1001" in command
    assert "--no-new-privs" in command
    assert "--bounding-set=-all" in command
    assert "--inh-caps=-all" in command
    assert "--ambient-caps=-all" in command
    assert "--vault-key-fd" not in argv
    assert not any(key.startswith("TRADER_VAULT_KEY") for key in spec.environment())


@pytest.mark.parametrize(
    "name", ["../escape", "/foreign", "stage-" + "b" * 31, "version", "1.0/child"]
)
def test_release_selfcheck_cannot_take_a_source_path_or_foreign_candidate(name: str) -> None:
    assert sup._release_selfcheck_argv("1.0.0")[4] == "trader.sys.service.selfcheck"
    with pytest.raises(sup.SupervisorError, match="release candidate"):
        sup._release_selfcheck_argv(name)


@pytest.mark.parametrize("operation", ["observe", "selfcheck"])
def test_release_finish_does_not_promote_declared_uid_data_to_a_native_observation(
    operation: str,
) -> None:
    # Ordinary official pytest is uid1000. Never patch UID0 or claim this DATA is a child witness.
    assert os.getresuid() != (0, 0, 0)
    key = ("a" * 32, operation, "1.0.0", "c" * 64)
    run = sup._ReleaseRun(key, 0, sup._HelperGroup())
    run.eof = True
    run.pending.extend(b'{"state":"PASS"}\n')
    declared = (0, 0, 0, 0) if operation == "observe" else (1001, 1001, 1001, 1001)
    answer = sup._release_finish(run, declared, 0)
    assert answer["state"] == "REFUSED"
    assert answer["observation"] is None
    assert answer["reason"] == "NATIVE_OBSERVATION_UNCONFIRMED"


@pytest.mark.parametrize(
    ("eof", "failed", "exit_code"), [(False, False, 0), (True, True, 0), (True, False, -1)]
)
def test_release_finish_ordinary_role_refusal_does_not_measure_declared_lifecycle_conditions(
    eof: bool, failed: bool, exit_code: int
) -> None:
    # These three variants exercise the SAME earlier actual UID1000 refusal, not EOF/failure/exit.
    # Genuine Root/owned-child healthy-first lifecycle controls remain explicit native debt.
    assert os.getresuid() != (0, 0, 0)
    run = sup._ReleaseRun(("a" * 32, "observe", "1.0.0", "c" * 64), 0, sup._HelperGroup())
    run.eof, run.failed = eof, failed
    run.pending.extend(b"not a native Root observation\n")
    answer = sup._release_finish(run, (os.geteuid(),) * 4, exit_code)
    assert answer["state"] == "REFUSED"
    assert answer["observation"] is None


@pytest.mark.parametrize(
    "name", ["bind_release_channel", "_release_request", "_release_tick", "_abort_release"]
)
def test_release_declaring_method_substitution_refuses_before_foreign_dispatch(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign release callback executed")

    sup._release_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(sup.Supervisor, name, foreign)
        with pytest.raises(sup.SupervisorError, match="declaring source"):
            sup._release_source_check()
    assert calls == []
    sup._release_source_check()


def _release_foreign_declaring_code(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("foreign release declaring code executed")


@pytest.mark.parametrize("name", ["_release_source_check", "_release_tick"])
def test_release_retained_function_code_change_refuses_before_source_callback(
    monkeypatch: pytest.MonkeyPatch, runtime: sup.Supervisor, name: str
) -> None:
    sup._release_source_check()
    original_request = sup.Supervisor._release_request
    function = (
        sup._release_source_check
        if name == "_release_source_check"
        else sup.Supervisor._release_tick
    )
    with monkeypatch.context() as patch:
        patch.setattr(function, "__code__", _release_foreign_declaring_code.__code__)
        with pytest.raises(sup.SupervisorError, match="declaring source"):
            original_request(runtime, _release_control_data(), 0)
    sup._release_source_check()


@pytest.mark.parametrize("name", ["_release_exec_probe", "_release_file_identity"])
def test_release_proof_helper_namespace_is_declaring_source_not_a_foreign_callback(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    calls: list[str] = []

    def foreign(*_args: object, **_kwargs: object) -> object:
        calls.append(name)
        raise AssertionError("foreign release proof helper executed")

    sup._release_source_check()
    with monkeypatch.context() as patch:
        patch.setattr(sup, name, foreign)
        with pytest.raises(sup.SupervisorError, match="declaring source"):
            sup._release_source_check()
    assert calls == []
    sup._release_source_check()


@pytest.mark.parametrize("name", ["_release_exec_probe", "_release_file_identity"])
def test_release_proof_helper_same_object_code_is_checked_at_declaration(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    sup._release_source_check()
    original = getattr(sup, name)
    with monkeypatch.context() as patch:
        patch.setattr(original, "__code__", _release_foreign_declaring_code.__code__)
        with pytest.raises(sup.SupervisorError, match="declaring source"):
            sup._release_source_check()
    sup._release_source_check()
