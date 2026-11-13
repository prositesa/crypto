# Existing deploy tests use standalone IMAGE namespace imports.
# ruff: noqa: INP001
"""Owned process/FD controls; synthetic releases and directory profiles are DATA.

No provider, credential, model, charter or install approval is produced. Ordinary
uid1000 controls do not prove native Root or fixed production mount custody.
The separate closed Root driver contains hardening inside a real child process.
"""

from __future__ import annotations

import array
import fcntl
import io
import json
import os
import select
import selectors
import signal
import socket
import stat
import sys
import termios
import time
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, NoReturn, cast

import pytest
from deploy.router import brain_runtime_policy as runtime_policy
from deploy.router import brain_spawn_helper as helper
from deploy.router import supervisor as sup
from deploy.router import supervisor_image as image
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Short actual Unix socket paths.
from tests.unit.deploy.test_supervisor import Clock

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_RESULT_CAP = 8192


def _root_state_specs(
    root: Path, kind: str, directories: list[sup.SafeDirectory]
) -> tuple[tuple[sup.ServiceSpec, ...], sup.SafeDirectory | None, int | None]:
    if kind in {"brain", "brain-ssh"}:
        release = image.BrainRelease(
            Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64
        )
        program = image.ActiveRelease(Path("/data/releases/1"), 0)
        table = image.brain_services(cast("image.Kernel", sup), program, release, ("codex_cli",))
        return (table.specs if kind == "brain" else table.specs[:1]), None, None
    specs: tuple[sup.ServiceSpec, ...] = (
        sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")),
    )
    if kind != "core":
        return specs, None, None
    heartbeat_path = root / "heartbeat"
    heartbeat_path.mkdir(mode=0o700)
    os.chown(heartbeat_path, 1001, 1001)
    heartbeat = sup.SafeDirectory(heartbeat_path, 1001)
    directories.append(heartbeat)
    specs += (
        sup.core_service(Path("/data/releases/1"), Path("/etc/trader/bootstrap.toml"), (1004,)),
    )
    return specs, heartbeat, 2


def _root_state_child(root: Path, kind: str, result_fd: int) -> NoReturn:
    """Only original 934 Kernel APIs: real Root directories/control; no child launch."""
    result: dict[str, object] = {"kind": kind, "actual_uid": os.geteuid(), "pid": os.getpid()}
    instance: sup.Supervisor | None = None
    directories: list[sup.SafeDirectory] = []
    keys = sup.KeyPayload(bytearray())
    clock = Clock()
    try:
        for name in ("run", "logs", "state"):
            path = root / name
            path.mkdir(mode=0o700)
            directories.append(sup.SafeDirectory(path, 0))
        run, logs, state = directories
        specs, heartbeat, poll = _root_state_specs(root, kind, directories)
        instance = sup.Supervisor(
            specs,
            clock=clock,
            keys=keys,
            run=run,
            logs=sup.LogSink(logs, keys, io.StringIO()),
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=0,
            watchdog_poll_s=poll,
        )
        instance.listen(1005)
        admitted: list[str] = []

        def stop_only_tick(owner: sup.Supervisor) -> None:
            admitted.append("NATIVE_CUSTODY_ADMITTED")
            owner.stopping_at = clock.mono_ns()

        result.update(
            state_uid=state.uid,
            heartbeat_uid=None if heartbeat is None else heartbeat.uid,
            service_names=list(instance.services),
            ssh_argv=list(specs[0].argv),
            tick_after_ownership=admitted,
            control_is_real_socket=instance.control is not None,
        )
        # Contain actual prctl/signal changes in this child. Tick is a scheduling
        # cut AFTER the real serve ownership guard; it launches no services.
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sup.Supervisor, "tick", stop_only_tick)
            try:
                instance.serve()
            except sup.SupervisorError as error:
                result.update(outcome="HELD", code=str(error))
            else:
                result["outcome"] = "ADMITTED"
        result["no_service_children"] = all(row.child is None for row in instance.services.values())
    except BaseException as error:  # noqa: BLE001 -- Fork child must never unwind parent fixtures.
        result.update(outcome="UNEXPECTED", exception_type=type(error).__name__)
    finally:
        if instance is not None:
            instance.close()
        keys.close()
        for directory in reversed(directories):
            directory.close()
    raw = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(raw) > _RESULT_CAP:
        os._exit(71)
    try:
        view = memoryview(raw)
        while view:
            written = os.write(result_fd, view)
            if written <= 0:
                os._exit(71)
            view = view[written:]
        os.close(result_fd)
    except OSError:
        os._exit(71)
    os._exit(0)


def _root_state_case(root: Path, kind: str) -> dict[str, object]:
    if os.geteuid() != 0:
        return {"outcome": "ROOT_REQUIRED", "actual_uid": os.geteuid(), "kind": kind}
    root.mkdir(mode=0o700)
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        try:
            _root_state_child(root, kind, write_fd)
        except BaseException:  # noqa: BLE001 -- Never unwind parent pytest cleanup in a fork child.
            os._exit(71)
    os.close(write_fd)
    alive = pid
    pid_fd = os.pidfd_open(pid, 0)
    try:
        assert select.select([read_fd], [], [], 10)[0], "owned Root state fixture deadline"
        data = bytearray()
        while len(data) <= _RESULT_CAP:
            assert select.select([read_fd], [], [], 10)[0], "owned Root result stream deadline"
            part = os.read(read_fd, _RESULT_CAP + 1 - len(data))
            if not part:
                break
            data.extend(part)
        assert 0 < len(data) <= _RESULT_CAP
        result = json.loads(data)
        assert type(result) is dict
        poller = select.poll()
        poller.register(pid_fd, select.POLLIN)
        assert poller.poll(5000), "owned Root state fixture reap deadline"
        _, status = os.waitpid(pid, 0)
        alive = 0
        assert status == 0
        assert result["pid"] == pid
        return cast("dict[str, object]", result)
    finally:
        if alive:
            with suppress(ProcessLookupError):
                os.kill(alive, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitpid(alive, 0)
        os.close(read_fd)
        os.close(pid_fd)


@pytest.mark.parametrize("kind", ["brain", "brain-ssh"])
def test_brain_role_root_state_admission_uses_existing_kernel_api(
    tmp_path: Path, kind: str
) -> None:
    result = _root_state_case(tmp_path / kind, kind)
    if os.geteuid() != 0:
        assert result["outcome"] == "ROOT_REQUIRED"
        return
    print("BRAIN_ROOT_STATE_PROOF " + json.dumps(result, sort_keys=True), flush=True)  # noqa: T201 -- Retain actual native guard failure before desired assertion.
    assert result["outcome"] == "ADMITTED", result
    assert result["state_uid"] == 0
    assert result["tick_after_ownership"] == ["NATIVE_CUSTODY_ADMITTED"]
    assert result["no_service_children"] is True


@pytest.mark.parametrize("kind", ["vps", "core"])
def test_normal_vps_or_core_root_state_remains_refused(tmp_path: Path, kind: str) -> None:
    result = _root_state_case(tmp_path / kind, kind)
    if os.geteuid() != 0:
        assert result["outcome"] == "ROOT_REQUIRED"
        return
    assert result["outcome"] == "HELD", result
    assert result["tick_after_ownership"] == []
    assert result["state_uid"] == 0
    assert result["no_service_children"] is True


def _native_root_state_control() -> None:
    """ROOT-only closed driver, compatible with committed 934 original APIs."""
    if os.geteuid() != 0:
        raise AssertionError("actual native Root required")
    import shutil  # noqa: PLC0415 -- Root control owns only its named /run fixture.

    root = Path(f"/run/brain-state-barrier-fixture-{os.getpid()}")
    root.mkdir(mode=0o700)
    try:
        rows = {
            kind: _root_state_case(root / kind, kind)
            for kind in ("brain", "brain-ssh", "vps", "core")
        }
        good = all(rows[k]["outcome"] == "ADMITTED" for k in ("brain", "brain-ssh"))
        denied = all(rows[k]["outcome"] == "HELD" for k in ("vps", "core"))
        print(  # noqa: T201 -- Synthetic release/paths, actual Root custody and guard outcomes only.
            "BRAIN_ROOT_STATE_PROOF "
            + json.dumps(
                {
                    "status": "ROOT_STATE_PASS" if good and denied else "ROOT_STATE_RED",
                    "rows": rows,
                    "controls": 4,
                    "fixed_production_paths_or_deployment_proof": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        assert good
        assert denied
    finally:
        shutil.rmtree(root)


_BARRIER_MARKER = b"brain-helper-ready-v1\n"


def _armed(descriptor: int) -> None:
    data = bytearray()
    while len(data) < 6:
        assert select.select([descriptor], [], [], 5)[0], "fixture child did not arm signal handler"
        part = os.read(descriptor, 6 - len(data))
        assert part
        data.extend(part)
    assert data == b"ARMED\n"


def _wait_child(child: sup.Child) -> None:
    descriptor = os.pidfd_open(child.pid, 0)
    try:
        poller = select.poll()
        poller.register(descriptor, select.POLLIN)
        assert poller.poll(5000), "owned fixture process death deadline"
    finally:
        os.close(descriptor)


def _kill_child(child: sup.Child) -> None:
    try:
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError:
        return
    with suppress(ProcessLookupError):
        os.killpg(child.pid, signal.SIGKILL)
    with suppress(ChildProcessError):
        os.waitpid(child.pid, 0)


def _retire_fixture_children(owner: sup.Supervisor) -> None:
    """Native own-child signals; the real Kernel remains the only consuming waiter."""
    _marker_emit(
        {
            "kind": "FIXTURE_CLEANUP_ENTER",
            "group_present": owner._helper_group is not None,
            "owned_child_pids": [
                row.child.pid for row in owner.services.values() if row.child is not None
            ],
        }
    )
    group = owner._helper_group
    if group is not None:
        if group.pidfd is None:
            raise RuntimeError("fixture helper birth pidfd unavailable")
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(group.pidfd, signal.SIGKILL)
    for row in owner.services.values():
        child = row.child
        if child is None or (group is not None and child.pid == group.pid):
            continue
        # WNOWAIT proves this exact still-owned child before pidfd_open/signalling.
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        descriptor = os.pidfd_open(child.pid, 0)
        try:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        finally:
            os.close(descriptor)
    clock = SystemClock()
    deadline = clock.monotonic_ns() + 5_000_000_000
    while owner._helper_group is not None or any(
        row.child is not None for row in owner.services.values()
    ):
        owner._reap(owner.clock.mono_ns())
        if owner._helper_group is None and all(
            row.child is None for row in owner.services.values()
        ):
            break
        remaining = deadline - clock.monotonic_ns()
        if remaining <= 0:
            raise RuntimeError("fixture native central cleanup not confirmed")
        select.select([], [], [], min(0.001, remaining / 1_000_000_000))
    owner._helper_tick(owner.clock.mono_ns())
    _marker_emit(
        {
            "kind": "FIXTURE_CLEANUP_RETURNED",
            "group_absent": owner._helper_group is None,
            "all_rows_without_children": all(row.child is None for row in owner.services.values()),
            "wall_ns": _MARKER_DIAG_CLOCK.monotonic_ns(),
        }
    )


@pytest.fixture
def barrier_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sup.Supervisor]:
    directories = []
    for name in ("run", "logs", "state"):
        path = tmp_path / name
        path.mkdir(mode=0o700)
        directories.append(sup.SafeDirectory(path, os.geteuid()))
    run, logs, state = directories
    keys = sup.KeyPayload(bytearray())
    specs = (
        sup.ServiceSpec("sshd", ("/fixture/ssh",), Path("/")),
        sup.ServiceSpec("brain-helper", ("/fixture/helper", "--ready-fd", "4"), Path("/")),
        sup.ServiceSpec("attestd", ("/fixture/attestd",), Path("/"), (1110,)),
        sup.ServiceSpec("runner@codex_cli", ("/fixture/runner",), Path("/"), (1110,)),
    )
    owner = sup.Supervisor(
        specs,
        clock=Clock(),
        keys=keys,
        run=run,
        logs=sup.LogSink(logs, keys, io.StringIO()),
        state=state,
        heartbeat=None,
        build_utc_ns=0,
        watchdog_poll_s=None,
        helper_cleanup_timeout_ms=120000,
        jitter=lambda: 1.0,
    )
    endpoint = tmp_path / "helper.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(endpoint))
    endpoint.chmod(0o660)
    listener.listen(1)

    def owned_test_endpoint() -> tuple[int, tuple[int, ...]]:
        # Declared DATA path/owner profile, all actual native file metadata.
        info = endpoint.lstat()
        if (
            not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_gid != os.getegid()
            or stat.S_IMODE(info.st_mode) != 0o660
        ):
            raise sup.SupervisorError("synthetic endpoint custody refused")
        descriptor = os.open(endpoint, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        stamp = sup._helper_file_identity(info)
        assert sup._helper_file_identity(os.fstat(descriptor)) == stamp
        return descriptor, stamp

    monkeypatch.setattr(sup, "_helper_endpoint", owned_test_endpoint)
    try:
        yield owner
    finally:
        _retire_fixture_children(owner)
        owner.close()
        listener.close()
        for directory in reversed(directories):
            directory.close()


def _fixture_child(
    owner: sup.Supervisor,
    name: str,
    *,
    payload: bytes = _BARRIER_MARKER,
    ignore_term: bool = False,
    close_notice: bool = True,
) -> sup.Child:
    # ARMED is only a test scheduling fence, never the production readiness marker.
    program = (
        "import os,signal\n"
        "def acknowledge(number,frame):\n"
        f" os.write(4,bytes.fromhex('{payload.hex()}'))\n"
        + (" os.close(4)\n" if close_notice else "")
        + "signal.signal(signal.SIGUSR1,acknowledge)\n"
        + ("signal.signal(signal.SIGTERM,signal.SIG_IGN)\n" if ignore_term else "")
        + "print('ARMED',flush=True)\nwhile True: signal.pause()\n"
    )
    row = owner.services[name]
    arguments = (
        (sys.executable, "-I", "-c", program),
        owner.run_dir.path,
        row.spec.environment(),
        None,
    )
    if name == "brain-helper":
        assert owner._helper_allows(name, owner.clock.mono_ns())
        child = owner._start_helper(*arguments)
    else:
        child = sup._fork_exec(*arguments)
    row.child, row.state, row.started = child, sup.State.RUNNING, owner.clock.mono_ns()
    owner.selector.register(child.log_fd, selectors.EVENT_READ, row)
    if name == "brain-helper":
        owner._helper_barrier = sup._HelperBarrier(child, owner._helper_deadline(row.started))
    _armed(child.log_fd)
    return child


def _ready_descriptor(child: sup.Child) -> int | None:
    return child.ready_fd


def _barrier_snapshot(owner: sup.Supervisor) -> sup._HelperBarrier | None:
    return owner._helper_barrier


_MARKER_DIAG_CLOCK = SystemClock()
_MARKER_DIAG_SINK: Callable[[dict[str, object]], None] | None = None


def _marker_fd_data(descriptor: int | None) -> dict[str, object]:
    if descriptor is None or descriptor < 0:
        return {"fd": descriptor, "available": False}
    try:
        info = os.fstat(descriptor)
        row: dict[str, object] = {
            "fd": descriptor,
            "available": True,
            "dev": info.st_dev,
            "ino": info.st_ino,
            "mode": info.st_mode,
            "flags": fcntl.fcntl(descriptor, fcntl.F_GETFL),
        }
        if stat.S_ISFIFO(info.st_mode):
            # FIONREAD counts bytes without stealing a byte or the EOF from the owner.
            count = array.array("i", [0])
            fcntl.ioctl(descriptor, termios.FIONREAD, count)
            row["unread_bytes"] = count[0]
    except OSError as exc:
        return {"fd": descriptor, "errno": exc.errno}
    else:
        return row


def _marker_proc_bytes(pid: int, leaf: str) -> bytes:
    assert leaf in {"status", "schedstat"}
    descriptor = os.open(
        f"/proc/{pid}/{leaf}", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    )
    try:
        raw = os.read(descriptor, 8193)
        if len(raw) > 8192:
            raise ValueError("owned proc observation over cap")
        return raw
    finally:
        os.close(descriptor)


def _marker_owned_proc(child: sup.Child, start: int) -> dict[str, object]:
    # start is from the original group's retained birth, not a newly adopted PID.
    before = sup._proc_group_record(child.pid)
    if before[0] != os.getpid() or before[3] != start:
        raise ValueError("owned child birth changed before observation")
    selected: dict[str, str] = {}
    allowed = {
        b"State",
        b"SigPnd",
        b"ShdPnd",
        b"SigBlk",
        b"SigIgn",
        b"SigCgt",
        b"voluntary_ctxt_switches",
        b"nonvoluntary_ctxt_switches",
    }
    for line in _marker_proc_bytes(child.pid, "status").splitlines():
        key, sep, value = line.partition(b":")
        if sep and key in allowed:
            selected[key.decode("utf-8")] = value.strip().decode("utf-8")
    proc: dict[str, object] = {
        "birth": list(before),
        "selected_status": selected,
        "schedstat": [int(x) for x in _marker_proc_bytes(child.pid, "schedstat").split()],
    }
    try:
        writer = Path(f"/proc/{child.pid}/fd/4").stat()
        proc["writer_fd4"] = {"dev": writer.st_dev, "ino": writer.st_ino, "mode": writer.st_mode}
    except OSError as exc:
        proc["writer_fd4"] = {"errno": exc.errno}
    if sup._proc_group_record(child.pid) != before:
        raise ValueError("owned child birth changed during observation")
    return proc


def _marker_observation(owner: sup.Supervisor, child: sup.Child, phase: str) -> dict[str, object]:
    begin = _MARKER_DIAG_CLOCK.monotonic_ns()
    row: dict[str, object] = {
        "phase": phase,
        "wall_ns": begin,
        "thread_cpu_ns": time.thread_time_ns(),
        "pid": child.pid,
        "ready": _marker_fd_data(child.ready_fd),
        "log": _marker_fd_data(child.log_fd),
        "pidfd": _marker_fd_data(child.pid_fd),
    }
    barrier = owner._helper_barrier
    if barrier is not None and barrier.child is child:
        pending = bytes(barrier.pending)
        row["barrier"] = {
            "deadline": barrier.deadline,
            "pending_size": len(pending),
            "pending_is_marker_prefix": _BARRIER_MARKER.startswith(pending),
            "pending_hex": pending.hex() if _BARRIER_MARKER.startswith(pending) else None,
            "endpoint_held": barrier.endpoint_fd is not None,
            "ready_mono_ns": barrier.ready_mono_ns,
        }
    group = owner._helper_group
    row["owned_birth"] = group is not None and group.pid == child.pid and group.start is not None
    if (
        group is not None
        and group.pid == child.pid
        and group.start is not None
        and child.pid_fd is not None
    ):
        try:
            waited = os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            row["wait_nonconsuming"] = (
                None
                if waited is None
                else {
                    "pid": waited.si_pid,
                    "code": waited.si_code,
                    "status": waited.si_status,
                }
            )
            row["proc"] = _marker_owned_proc(child, group.start)
        except (OSError, ValueError, sup.SupervisorError) as exc:
            row["proc_observation_error"] = {
                "type": type(exc).__name__,
                "errno": getattr(exc, "errno", None),
            }
    row["observation_wall_ns"] = _MARKER_DIAG_CLOCK.monotonic_ns() - begin
    return row


def _marker_emit(row: dict[str, object]) -> None:
    if _MARKER_DIAG_SINK is not None:
        _MARKER_DIAG_SINK(row)


def _acknowledge(owner: sup.Supervisor, child: sup.Child) -> None:
    assert _ready_descriptor(child) is not None
    observations = [_marker_observation(owner, child, "before_signal")]
    try:
        signal_at = _MARKER_DIAG_CLOCK.monotonic_ns()
        os.kill(child.pid, signal.SIGUSR1)
        for attempt in range(3):
            descriptor = _ready_descriptor(child)
            if descriptor is None:
                break
            begin = _MARKER_DIAG_CLOCK.monotonic_ns()
            readable = select.select([descriptor], [], [], 5)[0]
            end = _MARKER_DIAG_CLOCK.monotonic_ns()
            sample = _marker_observation(owner, child, "after_select")
            sample.update(
                {
                    "attempt": attempt,
                    "signal_at_ns": signal_at,
                    "select_begin_ns": begin,
                    "select_end_ns": end,
                    "selected_fd": descriptor,
                    "readable": readable,
                }
            )
            observations.append(sample)
            assert readable, "owned marker/EOF deadline"
            owner._helper_tick(owner.clock.mono_ns())
            observations.append(_marker_observation(owner, child, "after_owner_tick"))
    finally:
        _marker_emit({"kind": "MARKER_EOF_OBSERVATION_ONLY", "samples": observations})


def test_supervisor_holds_consumers_until_owned_helper_generation_ready(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper")
    assert child.pid_fd is not None
    descriptor = _ready_descriptor(child)
    assert descriptor is not None
    assert os.get_blocking(descriptor) is False
    assert os.get_inheritable(descriptor) is False
    assert owner._helper_allows("sshd", 0)
    assert not owner._helper_allows("attestd", 0)
    assert not owner._helper_allows("runner@codex_cli", 0)
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", 0)
    assert owner._helper_allows("runner@codex_cli", 0)
    assert child.ready_fd is None
    assert owner._helper_barrier is not None
    assert owner._helper_barrier.child is child
    assert owner._helper_barrier.endpoint_fd is not None


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("empty", b""),
        ("partial", b"brain-helper-ready-v1"),
        ("wrong", b"not-ready\n"),
        ("extra", b"brain-helper-ready-v1\nx"),
    ],
)
def test_partial_wrong_extra_ack_never_releases_consumers(
    barrier_owner: sup.Supervisor,
    kind: str,
    payload: bytes,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper", payload=payload)
    _acknowledge(owner, child)
    assert not owner._helper_allows("attestd", 0), kind
    assert owner._helper_barrier is None
    assert owner._helper_allows("sshd", 0)


def test_endpoint_mutation_revokes_actual_ack(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", 0)
    endpoint = owner.run_dir.path.parent / "helper.sock"
    endpoint.chmod(0o600)
    assert not owner._helper_allows("attestd", 0)
    assert owner._helper_barrier is None


def test_complete_marker_without_eof_remains_pending(barrier_owner: sup.Supervisor) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper", close_notice=False)
    descriptor = _ready_descriptor(child)
    assert descriptor is not None
    os.kill(child.pid, signal.SIGUSR1)
    assert select.select([descriptor], [], [], 5)[0]
    owner._helper_tick(0)
    assert owner._helper_barrier is not None
    assert owner._helper_barrier.pending == _BARRIER_MARKER
    assert not owner._helper_allows("attestd", 0)
    assert not owner._helper_allows("runner@codex_cli", 0)
    assert owner._helper_allows("sshd", 0)


def test_socket_replacement_cannot_reuse_ack(barrier_owner: sup.Supervisor) -> None:
    owner = barrier_owner
    child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, child)
    assert owner._helper_allows("attestd", 0)
    endpoint = owner.run_dir.path.parent / "helper.sock"
    original = endpoint.lstat()
    endpoint.unlink()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as replacement:
        replacement.bind(str(endpoint))
        endpoint.chmod(0o660)
        replacement.listen(1)
        current = endpoint.lstat()
        assert (original.st_dev, original.st_ino) != (current.st_dev, current.st_ino)
        assert not owner._helper_allows("attestd", 0)
        assert owner._helper_barrier is None


def test_old_child_ack_is_not_new_owned_generation(barrier_owner: sup.Supervisor) -> None:
    owner = barrier_owner
    old_child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, old_child)
    assert owner._helper_allows("attestd", 0)
    old_barrier = owner._helper_barrier
    assert old_barrier is not None
    _retire_fixture_children(owner)
    fresh = _fixture_child(owner, "brain-helper")
    fresh_barrier = owner._helper_barrier
    assert fresh.pid != old_child.pid
    # Explicit stale-private-object DATA retained after the old native generation
    # fully retired; it cannot authorize the fresh actual owned birth.
    owner._helper_barrier = old_barrier
    assert not owner._helper_allows("attestd", 0)
    assert _barrier_snapshot(owner) is None
    assert fresh_barrier is not None
    fresh_barrier.close()


def test_helper_death_reaps_old_consumers_before_new_generation(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, helper_child)
    assert owner._helper_allows("attestd", 0)
    attestd = _fixture_child(owner, "attestd", ignore_term=True)
    runner = _fixture_child(owner, "runner@codex_cli", ignore_term=True)
    ssh = _fixture_child(owner, "sshd")
    os.kill(helper_child.pid, signal.SIGKILL)
    _wait_child(helper_child)
    owner._reap(0)
    assert owner._helper_barrier is None
    assert not owner._helper_allows("brain-helper", 0)
    clock = cast("Clock", owner.clock)
    clock.advance(sup.APPLICATION_GRACE)
    owner.tick()  # Actual Kernel KILL deadline; consumers deliberately ignored TERM.
    for child in (attestd, runner):
        _wait_child(child)
    owner._reap(0)
    assert owner._helper_allows("brain-helper", 0)
    assert owner.services["attestd"].child is None
    assert owner.services["runner@codex_cli"].child is None
    with pytest.raises(ChildProcessError):
        os.waitpid(helper_child.pid, os.WNOHANG)
    assert owner.services["sshd"].child is ssh
    assert os.waitid(os.P_PID, ssh.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    fresh = _fixture_child(owner, "brain-helper")
    assert fresh is not helper_child
    assert not owner._helper_allows("attestd", 0)
    _acknowledge(owner, fresh)
    assert owner._helper_allows("attestd", 0)


def test_pending_timeout_keeps_ssh_independent(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    ssh = _fixture_child(owner, "sshd")
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_barrier is None
    assert not owner._helper_allows("attestd", 120 * sup.NS)
    _wait_child(helper_child)
    owner._reap(120 * sup.NS)
    assert owner._helper_allows("sshd", 120 * sup.NS)
    assert owner.services["sshd"].child is ssh
    assert owner.services["attestd"].child is None


def test_cleanup_timeout_latches_held_after_real_ready_and_actual_kill_reap(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    helper_child = _fixture_child(owner, "brain-helper")
    _acknowledge(owner, helper_child)
    assert owner._helper_allows("attestd", 0)
    consumer = _fixture_child(owner, "attestd", ignore_term=True)
    ssh = _fixture_child(owner, "sshd")
    (owner.run_dir.path.parent / "helper.sock").chmod(0o600)
    owner._helper_tick(0)
    _wait_child(helper_child)
    owner._reap(0)
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_cleanup_held
    assert not owner._helper_allows("brain-helper", 120 * sup.NS)
    assert owner._helper_allows("sshd", 120 * sup.NS)
    assert owner.services["sshd"].child is ssh
    assert os.waitid(os.P_PID, consumer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    clock = cast("Clock", owner.clock)
    clock.advance(120)
    owner.tick()
    _wait_child(consumer)
    owner._reap(120 * sup.NS)
    owner._helper_tick(120 * sup.NS)
    assert owner._helper_cleanup_held
    assert not owner._helper_allows("attestd", 120 * sup.NS)


def test_missing_protected_budget_cannot_release_any_brain_role(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    owner.helper_timeout_ns = None  # Declared missing trusted-input DATA, never readiness.
    assert owner._helper_allows("sshd", 0)
    for name in ("brain-helper", "attestd", "runner@codex_cli"):
        assert not owner._helper_allows(name, 0)
        with pytest.raises(sup.SupervisorError, match="not ready"):
            owner._require_helper_generation(name, 0)


def test_control_socket_stays_responsive_during_pending_and_timeout(
    barrier_owner: sup.Supervisor,
) -> None:
    owner = barrier_owner
    _fixture_child(owner, "brain-helper")
    path = owner.run_dir.path / "control.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(2)
    server.setblocking(False)  # noqa: FBT003 -- Native socket API.
    info = path.lstat()
    owner.control_identity = info.st_dev, info.st_ino
    owner.control = server
    owner.selector.register(server, selectors.EVENT_READ, None)
    for now in (0, 120 * sup.NS):
        owner._helper_tick(now)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect(str(path))
            allowed = os.geteuid() in {0, sup.DEPLOY_UID}
            if allowed:
                client.sendall(b'{"verb":"status"}\n')
            owner._control_request(now)
            response = client.recv(8192)
            if allowed:
                document = json.loads(response)
                assert document["services"]["attestd"]["pid"] is None
                assert document["ts_mono_ns"] == now
            else:
                # Real native non-admin credentials remain denied promptly;
                # no SO_PEERCRED, UID or permission result is substituted.
                assert response == b""


def _fixture_line(descriptor: int) -> bytes:
    data = bytearray()
    while b"\n" not in data:
        assert select.select([descriptor], [], [], 5)[0], "owned fixture output deadline"
        part = os.read(descriptor, 4097 - len(data))
        assert part
        data.extend(part)
        assert len(data) <= 4096
    assert data.endswith(b"\n")
    return bytes(data)


def test_actual_exec_grants_only_fd4_and_never_fd3_or_other_parent_fds(tmp_path: Path) -> None:
    program = """
import fcntl,json,os,signal,stat
observed={}
for text in os.listdir('/proc/self/fd'):
 fd=int(text)
 try: info=os.fstat(fd)
 except OSError: continue
 observed[str(fd)]={'fifo':stat.S_ISFIFO(info.st_mode),
                    'flags':fcntl.fcntl(fd,fcntl.F_GETFL),'inheritable':os.get_inheritable(fd)}
print(json.dumps(observed),flush=True)
os.write(4,b'brain-helper-ready-v1\\n')
os.close(4)
while True: signal.pause()
"""
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    child = sup._fork_exec((sys.executable, "-I", "-c", program), tmp_path, env, None, ready_fd=4)
    try:
        document = json.loads(_fixture_line(child.log_fd))
        assert set(document) == {"0", "1", "2", "4"}
        assert document["4"]["fifo"] is True
        assert document["4"]["flags"] & os.O_ACCMODE == os.O_WRONLY
        assert document["4"]["flags"] & os.O_NONBLOCK
        assert document["4"]["inheritable"] is True
        descriptor = _ready_descriptor(child)
        assert descriptor is not None
        assert _fixture_line(descriptor) == _BARRIER_MARKER
        assert select.select([descriptor], [], [], 5)[0]
        assert os.read(descriptor, 1) == b""
        assert child.pid_fd is not None
        assert os.get_inheritable(child.pid_fd) is False
    finally:
        _kill_child(child)
        sup._close_child_channels(child)
        os.close(child.log_fd)


def test_exec_error_readiness_pipe_is_eof_and_never_success(tmp_path: Path) -> None:
    env = sup.ServiceSpec("sshd", ("/fixture/python",), Path("/")).environment()
    child = sup._fork_exec(("/does-not-exist/fixture-helper",), tmp_path, env, None, ready_fd=4)
    barrier = sup._HelperBarrier(child, 120 * sup.NS)
    try:
        _wait_child(child)
        descriptor = _ready_descriptor(child)
        assert descriptor is not None
        assert os.read(descriptor, 64) == b""
        with pytest.raises(sup.SupervisorError, match="not live"):
            barrier.poll(0)
        _, status = os.waitpid(child.pid, 0)
        assert os.waitstatus_to_exitcode(status) == 127
    finally:
        _kill_child(child)
        barrier.close()
        os.close(child.log_fd)
    assert child.ready_fd is None
    assert child.pid_fd is None


def _fd_snapshot() -> dict[int, tuple[int, int, int]]:
    result = {}
    for path in Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        try:
            info = os.fstat(descriptor)
        except OSError:
            continue
        result[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
    return result


def test_real_fork_pidfd_failure_reaps_child_and_closes_private_pipe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _fd_snapshot()
    real_fork = os.fork
    children: list[int] = []

    def forked() -> int:
        pid = real_fork()
        if pid > 0:
            children.append(pid)
        return pid

    def unavailable(_pid: int) -> int:
        raise OSError("synthetic pidfd unavailable")

    monkeypatch.setattr(os, "fork", forked)
    monkeypatch.setattr(sup, "_owned_pidfd", unavailable)
    env = sup.ServiceSpec("sshd", (sys.executable,), tmp_path).environment()
    with pytest.raises(OSError, match="synthetic pidfd unavailable"):
        sup._fork_exec((sys.executable, "-I", "-c", "pass"), tmp_path, env, None, ready_fd=4)
    assert len(children) == 1
    with pytest.raises(ChildProcessError):
        os.waitpid(children[0], os.WNOHANG)
    assert _fd_snapshot() == before


def test_typed_native_helper_launch_error_is_held_without_stopping_ssh(
    barrier_owner: sup.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = barrier_owner
    ssh = _fixture_child(owner, "sshd")

    def unavailable(_row: sup.Runtime, _now: int) -> None:
        raise OSError("synthetic unavailable native setup")

    monkeypatch.setattr(owner, "start", unavailable)
    row = owner.services["brain-helper"]
    owner._start_tick(row, 0)
    assert row.child is None
    assert row.state is sup.State.CONFIGURATION
    assert row.retry_at == sup.CONFIG_RETRY * sup.NS
    assert owner.services["sshd"].child is ssh
    assert owner._helper_allows("sshd", 0)
    assert not owner._helper_allows("attestd", 0)


def test_actual_image_declares_fixed_fd4_without_changing_fd3_or_models() -> None:
    safe = image.BrainRelease(Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64)
    release = image.ActiveRelease(Path("/data/releases/1"), 0)
    table = image.brain_services(cast("image.Kernel", sup), release, safe, ("codex_cli",))
    _ssh, helper_spec, attestd, runner = table.specs
    assert helper_spec.argv[-2:] == ("--ready-fd", "4")
    assert attestd.argv[-2:] == ("--listen-fd", "3")
    assert all("--ready-fd" not in spec.argv for spec in (_ssh, attestd, runner))
    assert all("--model" not in spec.argv for spec in table.specs)
    assert sup.HELPER_READY_MARKER == helper._STARTUP_MARKER == _BARRIER_MARKER
    assert sup.HELPER_READY_FD == helper._STARTUP_FD == 4


def _declared_brain_specs() -> tuple[sup.ServiceSpec, ...]:
    release = image.BrainRelease(
        Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64
    )
    return image.brain_services(
        cast("image.Kernel", sup),
        image.ActiveRelease(Path("/data/releases/1"), 0),
        release,
        ("codex_cli",),
    ).specs


def test_state_owner_classification_requires_complete_fixed_image_structure() -> None:
    specs = _declared_brain_specs()
    assert sup._brain_role_shape(specs)
    assert sup._brain_role_shape(specs[:1])
    assert sup._brain_role_shape(specs[:3])
    # Retained old declaration syntax identifies state custody only: the
    # actual launch guard still refuses its missing protected channel/budget.
    legacy = (specs[0], replace(specs[1], argv=specs[1].argv[:-2]), *specs[2:])
    assert sup._brain_role_shape(legacy)
    assert tuple(sup._UIDS[spec.name] for spec in specs) == (0, 0, 1120, 1133)


@pytest.mark.parametrize(
    "case",
    [
        "partial",
        "missing-helper",
        "missing-attestd",
        "mixed-core",
        "ssh-argv",
        "ssh-cwd",
        "helper-script",
        "helper-cwd",
        "helper-slot",
        "helper-ready-fd",
        "attest-release",
        "attest-fd-number",
        "runner-provider",
        "runner-flag",
        "runner-cwd",
        "runner-nproc",
        "duplicate",
        "oversized-scalar",
    ],
)
def test_malformed_partial_or_mixed_role_graph_never_gets_root_state(case: str) -> None:
    ssh, helper_spec, attestd, runner = _declared_brain_specs()
    graphs = {
        "partial": (ssh, helper_spec),
        "missing-helper": (ssh, attestd, runner),
        "missing-attestd": (ssh, helper_spec, runner),
        "mixed-core": (
            ssh,
            helper_spec,
            attestd,
            sup.core_service(Path("/release"), Path("/config"), (1004,)),
        ),
        "ssh-argv": (
            replace(ssh, argv=("/usr/sbin/sshd", "-D", "-e")),
            helper_spec,
            attestd,
            runner,
        ),
        "ssh-cwd": (replace(ssh, cwd=Path("/fixture/outside")), helper_spec, attestd, runner),
        "helper-script": (
            ssh,
            replace(
                helper_spec,
                argv=(*helper_spec.argv[:3], "/fixture/other.py", *helper_spec.argv[4:]),
            ),
            attestd,
            runner,
        ),
        "helper-cwd": (ssh, replace(helper_spec, cwd=Path("/fixture/outside")), attestd, runner),
        "helper-slot": (
            ssh,
            replace(
                helper_spec, argv=(*helper_spec.argv[:6], "/opt/other/slot", *helper_spec.argv[7:])
            ),
            attestd,
            runner,
        ),
        "helper-ready-fd": (
            ssh,
            replace(helper_spec, argv=(*helper_spec.argv[:-1], "3")),
            attestd,
            runner,
        ),
        "attest-release": (
            ssh,
            helper_spec,
            replace(attestd, argv=(*attestd.argv[:6], "/opt/brain-sb/other", *attestd.argv[7:])),
            runner,
        ),
        "attest-fd-number": (
            ssh,
            helper_spec,
            replace(attestd, argv=(*attestd.argv[:-1], "4")),
            runner,
        ),
        "runner-provider": (
            ssh,
            helper_spec,
            attestd,
            replace(runner, argv=(*runner.argv[:6], "claude_cli", *runner.argv[7:])),
        ),
        "runner-flag": (
            ssh,
            helper_spec,
            attestd,
            replace(runner, argv=(*runner.argv[:-2], "--model", "1")),
        ),
        "runner-cwd": (ssh, helper_spec, attestd, replace(runner, cwd=Path("/fixture/outside"))),
        "runner-nproc": (ssh, helper_spec, attestd, replace(runner, nproc=1)),
        "duplicate": (ssh, helper_spec, attestd, runner, runner),
        "oversized-scalar": (
            ssh,
            helper_spec,
            attestd,
            replace(runner, argv=(*runner.argv[:-1], "9" * 5000)),
        ),
    }
    assert not sup._brain_role_shape(graphs[case])


def test_wrong_native_listener_shape_is_refused_without_fstat_fabrication() -> None:
    ssh, helper_spec, attestd, runner = _declared_brain_specs()
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    try:
        wrong = (ssh, helper_spec, replace(attestd, listener_fd=read_fd), runner)
        assert not sup._brain_role_shape(wrong)
    finally:
        os.close(read_fd)
        os.close(write_fd)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as wrong_domain:
        wrong = (ssh, helper_spec, replace(attestd, listener_fd=wrong_domain.fileno()), runner)
        assert not sup._brain_role_shape(wrong)


@pytest.mark.parametrize("extra", ["heartbeat", "poll"])
def test_brain_role_with_heartbeat_or_poll_cannot_select_root_state(
    barrier_owner: sup.Supervisor,
    extra: str,
) -> None:
    owner = barrier_owner
    owner.services = {spec.name: sup.Runtime(spec) for spec in _declared_brain_specs()}
    assert owner._state_owner() == 0  # Expected role owner DATA, not observed Root authority.
    if extra == "heartbeat":
        owner.heartbeat = owner.state_dir
    else:
        owner.poll_ns = sup.NS
    with pytest.raises(sup.SupervisorError, match="role graph refused"):
        owner._state_owner()


def test_uid_flag_cannot_replace_real_directory_custody(barrier_owner: sup.Supervisor) -> None:
    owner = barrier_owner
    original = owner.state_dir.uid
    try:
        owner.state_dir.uid = os.geteuid() + 1
        with pytest.raises(sup.SupervisorError, match="directory"):
            owner._require_directory_custody()
    finally:
        owner.state_dir.uid = original


def _composition_data(monkeypatch: pytest.MonkeyPatch, events: list[object]) -> image.Kernel:
    """Table/ordering spies only: no native Root, fd, service or custody proof."""

    def directory(_path: Path, _uid: int) -> object:
        return SimpleNamespace(close=lambda: None, write=lambda *_args: None)

    def supervisor(specs: tuple[sup.ServiceSpec, ...], **fields: object) -> object:
        events.append((tuple(spec.name for spec in specs), fields["helper_cleanup_timeout_ms"]))
        return SimpleNamespace(listen=lambda _group: None, serve=lambda: None, close=lambda: None)

    monkeypatch.setattr(image, "require_root", lambda: None)
    return cast(
        "image.Kernel",
        SimpleNamespace(
            ServiceSpec=sup.ServiceSpec,
            SafeDirectory=directory,
            KeyPayload=sup.KeyPayload,
            LogSink=lambda *_args: None,
            NativeClock=sup.NativeClock,
            Supervisor=supervisor,
        ),
    )


@pytest.mark.parametrize("case", ["policy", "missing-budget", "listener", "channel"])
def test_typed_setup_refusal_keeps_exact_ssh_only_without_default_budget(
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    events: list[object] = []
    kernel = _composition_data(monkeypatch, events)
    safe = image.BrainRelease(Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64)
    declarations = image.brain_services(
        cast("image.Kernel", sup),
        image.ActiveRelease(Path("/data/releases/1"), 0),
        safe,
        (),
    )
    if case == "channel":
        specs = tuple(
            sup.ServiceSpec(spec.name, spec.argv[:-2], spec.cwd, nproc=spec.nproc)
            if spec.name == "brain-helper"
            else spec
            for spec in declarations.specs
        )
        declarations = image.Services(specs, 0, None)

    def publish() -> Path:
        events.append("publish")
        if case == "policy":
            raise runtime_policy.RuntimePolicyError("synthetic protected DATA refused")
        return Path("/synthetic-policy-DATA")

    def load() -> object:
        events.append("load")
        return object() if case == "missing-budget" else runtime_policy.defaults()

    def refused_listener() -> socket.socket:
        events.append("listener")
        raise image.ImageError("synthetic native listener refusal")

    monkeypatch.setattr(
        image,
        "_RUNTIME_POLICY",
        SimpleNamespace(
            RuntimePolicyError=runtime_policy.RuntimePolicyError,
            publish=publish,
            load=load,
        ),
    )
    monkeypatch.setattr(image, "brain_listener", refused_listener)
    image.run_brain_services(kernel, declarations)
    assert events[-1] == (("sshd",), None)
    assert all(not isinstance(event, tuple) or event[0] == ("sshd",) for event in events)
    if case in {"policy", "channel", "missing-budget"}:
        assert "listener" not in events
    if case == "channel":
        assert "publish" not in events
    if case == "listener":
        assert events == ["publish", "load", "listener", (("sshd",), None)]


def test_unexpected_policy_bug_is_not_converted_to_ssh_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []
    kernel = _composition_data(monkeypatch, events)
    safe = image.BrainRelease(Path("/opt/brain-sb/fixture-1"), "fixture-1", 1, "a" * 64, "b" * 64)
    declarations = image.brain_services(
        cast("image.Kernel", sup),
        image.ActiveRelease(Path("/data/releases/1"), 0),
        safe,
        (),
    )

    def unexpected() -> Path:
        raise RuntimeError("synthetic implementation bug")

    monkeypatch.setattr(
        image,
        "_RUNTIME_POLICY",
        SimpleNamespace(
            RuntimePolicyError=runtime_policy.RuntimePolicyError,
            publish=unexpected,
        ),
    )
    with pytest.raises(RuntimeError, match="synthetic implementation bug"):
        image.run_brain_services(kernel, declarations)
    assert events == []


def test_helper_notice_rejects_real_wrong_descriptor_and_closes_it(tmp_path: Path) -> None:
    path = tmp_path / "not-an-image-ready-pipe"
    path.write_bytes(b"synthetic")
    descriptor = os.open(path, os.O_WRONLY | os.O_CLOEXEC)
    # This is a genuinely owned ordinary descriptor, not fabricated fstat/uid.
    duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, 20)
    os.close(descriptor)
    with pytest.raises(helper.HeldError, match="pipe refused"):
        helper._StartupNotice(duplicate)
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(duplicate)
    assert path.read_bytes() == b"synthetic"


class _NativeStartupWitness:
    def __init__(self, gate: int, *, refused: bool) -> None:
        self.gate, self.refused = gate, refused
        self.phases: list[str] = []
        self.original = helper._daemon_startup

    def startup(self, clock: helper.ClockPort) -> None:
        self.phases.append("actual-startup-began")
        self.original(clock)
        self.phases.append("actual-startup-sweep-complete")
        if self.refused:
            raise helper.HeldError("synthetic post-sweep cleanup refusal")

    def worker_boundary(
        self, _workers: dict[int, helper._WorkerLease], _clock: helper.ClockPort
    ) -> None:
        try:
            os.fstat(4)
        except OSError as error:
            if error.errno != 9:
                raise
        else:
            raise AssertionError("startup pipe leaked into worker boundary")
        self.phases.append("worker-boundary-after-pipe-closed")
        os.read(self.gate, 1)
        raise SystemExit


def _native_startup_child(
    root: Path, refused: bool, writer: int, gate: int, report: int
) -> NoReturn:
    """Actual Root helper startup/sweep/listen, without any account operation."""
    witness = _NativeStartupWitness(gate, refused=refused)
    notice: helper._StartupNotice | None = None
    lock: int | None = None
    result: dict[str, object] = {"actual_uid": os.geteuid(), "phases": witness.phases}
    try:
        if writer != 4:
            os.dup2(writer, 4, inheritable=True)
            os.close(writer)
        notice = helper._StartupNotice(4)
        assert os.get_inheritable(4) is False
        lock = helper._daemon_lock(root)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(helper, "_daemon_startup", witness.startup)
            patch.setattr(helper, "_reap_workers", witness.worker_boundary)
            try:
                helper._accept_loop(
                    root / "helper.sock",
                    root / "calls",
                    lock,
                    cast("helper.RootPolicy", object()),
                    helper.MonotonicClock(),
                    startup_notice=notice,
                )
            except helper.HeldError:
                result["outcome"] = "STARTUP_REFUSED"
            except SystemExit:
                result["outcome"] = "STARTUP_STOPPED_AFTER_ACK"
    except BaseException as error:  # noqa: BLE001 -- Never unwind Root parent fixtures after fork.
        result.update(outcome="UNEXPECTED", exception_type=type(error).__name__)
    finally:
        if notice is not None:
            notice.close()
        if lock is not None:
            os.close(lock)
    raw = (json.dumps(result, sort_keys=True) + "\n").encode("ascii")
    try:
        assert 0 < len(raw) <= _RESULT_CAP
        assert os.write(report, raw) == len(raw)
        os.close(report)
    except BaseException:  # noqa: BLE001 -- A fixture reporting fault must exit this child.
        os._exit(71)
    os._exit(0)


def _native_startup_process(root: Path, *, refused: bool) -> tuple[sup.Child, int, int]:
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    gate_read, gate_write = os.pipe2(os.O_CLOEXEC)
    report_read, report_write = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        for descriptor in (reader, gate_write, report_read):
            os.close(descriptor)
        try:
            os.setsid()
            _native_startup_child(root, refused, writer, gate_read, report_write)
        except BaseException:  # noqa: BLE001 -- Exit instead of running parent pytest cleanup.
            os._exit(71)
    for descriptor in (writer, gate_read, report_write):
        os.close(descriptor)
    return sup.Child(pid, -1, reader, os.pidfd_open(pid, 0)), gate_write, report_read


def _await_native_startup(barrier: sup._HelperBarrier) -> bool:
    for _ in range(3):
        descriptor = _ready_descriptor(barrier.child)
        if descriptor is None:
            break
        assert select.select([descriptor], [], [], 120)[0], "Root startup deadline"
        try:
            if barrier.poll(sup.NativeClock.mono_ns()):
                return True
        except sup.SupervisorError:
            return False
    return False


def _native_startup_report(
    barrier: sup._HelperBarrier, report: int, *, refused: bool
) -> dict[str, object]:
    child = barrier.child
    _wait_child(child)
    with pytest.raises(sup.SupervisorError, match="not live"):
        barrier.poll(sup.NativeClock.mono_ns())
    _, status = os.waitpid(child.pid, 0)
    assert status == 0
    assert select.select([report], [], [], 5)[0]
    data = os.read(report, _RESULT_CAP + 1)
    assert 0 < len(data) <= _RESULT_CAP
    actual = json.loads(data)
    assert type(actual) is dict
    assert actual["actual_uid"] == 0
    if refused:
        assert actual["outcome"] == "STARTUP_REFUSED"
        assert actual["phases"] == ["actual-startup-began", "actual-startup-sweep-complete"]
    else:
        assert actual["outcome"] == "STARTUP_STOPPED_AFTER_ACK"
        assert actual["phases"] == [
            "actual-startup-began",
            "actual-startup-sweep-complete",
            "worker-boundary-after-pipe-closed",
        ]
    return {"actual_helper": actual, "raw_wait_status": status}


def _native_startup_case(root: Path, *, refused: bool) -> dict[str, object]:
    root.mkdir(mode=0o711)
    root.chmod(0o711)
    (root / "calls").mkdir(mode=0o711)
    (root / "calls").chmod(0o711)
    child, gate, report = _native_startup_process(root, refused=refused)
    barrier = sup._HelperBarrier(child, sup.NativeClock.mono_ns() + 120000 * 1_000_000)
    result: dict[str, object] = {"case": "refused" if refused else "ready", "child_pid": child.pid}
    try:
        with pytest.MonkeyPatch.context() as patch:
            # Actual Root/0711/socket0:1120/0660 and pidfd; only path is DATA.
            patch.setattr(sup, "_HELPER_ENDPOINT", root / "helper.sock")
            admitted = _await_native_startup(barrier)
            result["admitted_while_actual_child_live"] = admitted
            if refused:
                assert not admitted
                assert not (root / "helper.sock").exists()
            else:
                assert admitted
                assert barrier.endpoint_fd is not None
                assert _ready_descriptor(child) is None
                result["socket_identity"] = list(
                    sup._helper_file_identity((root / "helper.sock").lstat())
                )
                assert os.write(gate, b"X") == 1
            result.update(_native_startup_report(barrier, report, refused=refused))
    finally:
        _kill_child(child)
        barrier.close()
        os.close(gate)
        os.close(report)
    return result


def _native_helper_ready_control() -> None:
    """Separate native Root producer+consumer witness; no CLI/account/provider call."""
    if os.geteuid() != 0:
        raise AssertionError("actual native Root required")
    import shutil  # noqa: PLC0415 -- Own only this exact named /run fixture tree.

    root = Path(f"/run/brain-helper-startup-fixture-{os.getpid()}")
    root.mkdir(mode=0o711)
    root.chmod(0o711)
    try:
        rows = [
            _native_startup_case(root / "ready", refused=False),
            _native_startup_case(root / "refused", refused=True),
        ]
        print(  # noqa: T201 -- Actual Root/pipe/listener lifecycle, no release/CLI authority.
            "BRAIN_HELPER_STARTUP_PROOF "
            + json.dumps(
                {
                    "status": "NATIVE_HELPER_STARTUP_PASS",
                    "controls": 2,
                    "rows": rows,
                    "fixed_production_path_signed_release_or_P0_acceptance": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
    finally:
        shutil.rmtree(root)
