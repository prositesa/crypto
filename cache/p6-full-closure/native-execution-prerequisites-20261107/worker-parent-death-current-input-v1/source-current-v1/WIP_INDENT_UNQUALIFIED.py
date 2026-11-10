"""Real UID1000 fork/prctl parent-death guards in a fresh isolated coordinator.

Only native guard branches are proved. A byte after the guard is a launch-boundary
marker, not a provider launch, root IMAGE/UID-drop, PTY, SF1, cap or P0 proof.
No test process changes its pytest parent's signals, subreaper or process group.
"""


# ruff: noqa: INP001 -- Existing tests/unit/deploy is a namespace.

from __future__ import annotations

import ctypes
import errno
import importlib.util
import json
import os
import select
import signal
import struct
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.scaffold.test_hypothesis import run_bounded

if TYPE_CHECKING:
    from types import ModuleType

_CASES = ("alive", "before-guard", "after-guard-before-pidfd", "wrong-parent")
_PAIR = struct.Struct("!II")
_WAIT_S = 3


def _helper() -> ModuleType:
    path = Path(__file__).resolve().parents[3] / "deploy/router/brain_spawn_helper.py"
    spec = importlib.util.spec_from_file_location("_native_parent_death_helper", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _read(fd: int, size: int) -> bytes:
    assert select.select([fd], [], [], _WAIT_S)[0], "owned pipe deadline"
    value = os.read(fd, size)
    assert len(value) == size
    return value


def _pidfds() -> int:
    count = 0
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Native FD facts only.
        try:
            target = str((Path("/proc/self/fd") / name).readlink())
        except FileNotFoundError:
            continue
        count += target == "anon_inode:[pidfd]"
    return count


def _subreaper() -> int:
    value = ctypes.c_int()
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(37, ctypes.byref(value), 0, 0, 0) == 0
    return value.value


def _worker(expected: int, gate: int, report: int) -> None:
    helper = _helper()
    try:
        assert _read(gate, 1) == b"S"
        try:
            helper._worker_identity(expected)
        except helper.HelperError:
            os.write(report, b"R")
            os._exit(78)
        assert helper._death_signal() == int(signal.SIGKILL)
        assert _subreaper() == 1
        assert os.getppid() == expected
        assert os.getpgrp() == os.getpid()
        os.write(report, b"G")
        assert _read(gate, 1) == b"L"
        os.write(report, b"L")
        os._exit(0)
    except BaseException:  # noqa: BLE001 -- Isolated fixture child must not run pytest cleanup.
        os._exit(70)


def _parent(
    coordinator: int, birth: int, gate: int, report: int, unused: tuple[int, ...], wrong: bool
) -> None:
    try:
        for fd in unused:
            os.close(fd)
        library = ctypes.CDLL(None, use_errno=True)
        assert library.prctl(1, signal.SIGKILL, 0, 0, 0) == 0
        assert os.getppid() == coordinator
        original = os.getpid()
        count = _pidfds()
        child = os.fork()
        if child == 0:
            os.close(birth)
            _worker(coordinator if wrong else original, gate, report)
            os._exit(70)
        os.close(gate)
        os.close(report)
        os.write(birth, _PAIR.pack(child, count))
        os.close(birth)
        # Do not open a child pidfd or reap it: coordinator owns the orphan wait.
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGCHLD})
        signal.pause()
    except BaseException:  # noqa: BLE001 -- Fixed child fault result, no external payload.
        os._exit(71)
    os._exit(72)


type _Point = tuple[int, int, int, int]


def _proc_point(pid: int) -> _Point:
    raw = Path(f"/proc/{pid}/stat").read_bytes()
    closing = raw.rfind(b")")
    tail = raw[closing + 2 :].split()
    if closing < 0 or len(tail) < 20 or int(raw.split(b" ", 1)[0]) != pid:
        raise RuntimeError("OWNED_PROCESS_STAT_REQUIRED")
    return pid, int(tail[1]), int(tail[3]), int(tail[19])


def _origin_current(origin: _Point) -> None:
    if (
        os.getpid() != origin[0]
        or os.getsid(0) != origin[0]
        or origin[2] != origin[0]
        or _proc_point(origin[0]) != origin
        or _subreaper() != 1
    ):
        raise RuntimeError("ORIGINAL_COORDINATOR_SESSION_REQUIRED")


def _adopted_current(origin: _Point, point: _Point) -> None:
    _origin_current(origin)
    if (
        point[0] == origin[0]
        or point[1] != origin[0]
        or point[2] != origin[2]
        or _proc_point(point[0]) != point
    ):
        raise RuntimeError("OWNED_ADOPTED_PROCESS_REQUIRED")


def _session_children(origin: _Point) -> tuple[_Point, ...]:
    _origin_current(origin)
    selected: list[_Point] = []
    for name in os.listdir("/proc"):  # noqa: PTH208 -- Kernel PID names, never process payloads.
        if not name.isdecimal() or int(name) == origin[0]:
            continue
        try:
            point = _proc_point(int(name))
        except FileNotFoundError:
            # An unreaped child cannot lose its PID. Final native ECHILD still decides cleanup.
            continue
        if point[2] == origin[2]:
            _adopted_current(origin, point)
            selected.append(point)
    _origin_current(origin)
    return tuple(selected)


def _retire_adopted(origin: _Point, point: _Point) -> tuple[int, int, bool]:
    _adopted_current(origin, point)
    pid = point[0]
    descriptor = os.pidfd_open(pid, 0)
    try:
        _adopted_current(origin, point)
        alive = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
        _adopted_current(origin, point)
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        assert select.select([descriptor], [], [], _WAIT_S)[0], "owned adopted exit deadline"
        waited, status = os.waitpid(pid, 0)
        assert waited == pid
        return pid, status, alive
    finally:
        os.close(descriptor)


def _scenario(
    case: str, *, lost_birth: bool = False, evidence: dict[str, object] | None = None
) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 -- One owned-process lifecycle.
    assert case in _CASES
    assert os.getuid() == os.geteuid() == 1000
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0
    assert _subreaper() == 1
    origin = _proc_point(os.getpid())
    _origin_current(origin)
    before_fds = set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Isolated census.
    birth_r, birth_w = os.pipe2(os.O_CLOEXEC)
    gate_r, gate_w = os.pipe2(os.O_CLOEXEC)
    report_r, report_w = os.pipe2(os.O_CLOEXEC)
    descriptors = {birth_r, birth_w, gate_r, gate_w, report_r, report_w}
    if lost_birth:
        # Only the fault control keeps this writer inherited: an unregistered worker stays alive.
        descriptors.add(os.dup(gate_w))
    owned: dict[str, int] = {}
    births: dict[str, _Point] = {}
    adopted: list[tuple[int, int, bool]] = []
    pidfds: dict[str, int] = {}
    statuses: dict[str, int] = {}

    def known_current(name: str) -> None:
        _origin_current(origin)
        birth = births[name]
        current = _proc_point(owned[name])
        parent = origin[0] if name == "parent" or "parent" not in owned else owned["parent"]
        if current != (birth[0], parent, birth[2], birth[3]) or current[2] != origin[2]:
            raise RuntimeError("ORIGINAL_CHILD_BIRTH_REQUIRED")

    def close(fd: int) -> None:
        if fd in descriptors:
            descriptors.remove(fd)
            os.close(fd)

    def reap(name: str) -> int:
        pid = owned[name]
        known_current(name)
        if name not in pidfds:
            pidfds[name] = os.pidfd_open(pid, 0)
        known_current(name)
        assert select.select([pidfds[name]], [], [], _WAIT_S)[0], "owned child exit deadline"
        waited, status = os.waitpid(pid, 0)
        assert waited == pid
        statuses[name] = status
        del owned[name]
        return status

    def alarm(_signum: int, _frame: object) -> None:
        raise TimeoutError("isolated coordinator deadline")

    signal.signal(signal.SIGALRM, alarm)
    signal.alarm(8)
    markers = b""
    try:
        parent = os.fork()
        if parent == 0:
            _parent(
                os.getppid(),
                birth_w,
                gate_r,
                report_w,
                (birth_r, gate_w, report_r),
                case == "wrong-parent",
            )
            os._exit(70)
        owned["parent"] = parent
        births["parent"] = _proc_point(parent)
        known_current("parent")
        pidfds["parent"] = os.pidfd_open(parent, 0)
        known_current("parent")
        for fd in (birth_w, gate_r, report_w):
            close(fd)
        if lost_birth:
            _read(birth_r, _PAIR.size)  # Opaque acknowledgement only: no PID decode or registration.
            failure = RuntimeError("OWNED_BIRTH_REPORT_LOST_BEFORE_REGISTRATION")
            if evidence is not None:
                evidence["original_error"] = failure
                evidence["unregistered_worker"] = "worker" not in owned
            raise failure
        worker, caller_pidfds = _PAIR.unpack(_read(birth_r, _PAIR.size))
        assert worker > 0
        owned["worker"] = worker
        births["worker"] = _proc_point(worker)
        known_current("worker")
        assert caller_pidfds == 0
        close(birth_r)
        if case == "before-guard":
            known_current("parent")
            signal.pidfd_send_signal(pidfds["parent"], signal.SIGKILL)
            assert reap("parent") == int(signal.SIGKILL)
            os.write(gate_w, b"S")
            markers += _read(report_r, 1)
            assert markers == b"R"
        else:
            os.write(gate_w, b"S")
            markers += _read(report_r, 1)
            if case == "wrong-parent":
                assert markers == b"R"
            else:
                assert markers == b"G"
                assert not select.select([pidfds["parent"]], [], [], 0)[0]
                assert "worker" not in pidfds  # No coordinator child pidfd either at this boundary.
                if case == "alive":
                    os.write(gate_w, b"L")
                    markers += _read(report_r, 1)
                    assert markers == b"GL"
            if case != "after-guard-before-pidfd":
                assert select.select([report_r], [], [], _WAIT_S)[0]
                assert os.read(report_r, 1) == b""  # Worker exited; parent never reaps it.
            assert "worker" not in pidfds
            known_current("parent")
            signal.pidfd_send_signal(pidfds["parent"], signal.SIGKILL)
            assert reap("parent") == int(signal.SIGKILL)
        assert "worker" not in pidfds
        opened_after_parent_reap = "parent" not in owned
        assert opened_after_parent_reap
        worker_status = reap("worker")  # Open only AFTER original parent death/adoption.
        assert select.select([report_r], [], [], _WAIT_S)[0]
        assert os.read(report_r, 1) == b""
        expected = (
            0
            if case == "alive"
            else int(signal.SIGKILL)
            if case == "after-guard-before-pidfd"
            else 78 << 8
        )
        assert worker_status == expected
        if case != "alive":
            assert b"L" not in markers
    finally:
        original_error = sys.exception()
        try:
            signal.alarm(0)
            close(gate_w)
            try:
                # Reparent first; /proc then names only THIS isolated subreaper's children.
                if "parent" in owned:
                    if "parent" not in pidfds:
                        pidfds["parent"] = os.pidfd_open(owned["parent"], 0)
                    with suppress(ProcessLookupError):
                        known_current("parent")
                signal.pidfd_send_signal(pidfds["parent"], signal.SIGKILL)
                    reap("parent")
                children: str | None
                try:
                    if lost_birth:
                        raise FileNotFoundError("OWNED_CHILDREN_LIST_UNAVAILABLE")
                    children = Path(f"/proc/self/task/{os.getpid()}/children").read_text(
                        encoding="ascii"
                    )
                except FileNotFoundError:
                    children = None
                points = (
                    _session_children(origin)
                    if children is None
                    else tuple(_proc_point(int(value)) for value in children.split())
                )
                for point in points:
                    pid = point[0]
                    assert pid > 0
                    if pid not in owned.values():
                        receipt = _retire_adopted(origin, point)
                        adopted.append(receipt)
                        statuses[f"adopted-{pid}"] = receipt[1]
                for name in tuple(owned):
                    if name not in pidfds:
                        pidfds[name] = os.pidfd_open(owned[name], 0)
                    known_current(name)
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(pidfds[name], signal.SIGKILL)
                    # Still require waitpid; never infer reaping from ESRCH.
                    reap(name)
                # A missing proc census never means success: require the kernel's ECHILD.
                unexpected = None
                native_error = None
                try:
                    unexpected = os.waitpid(-1, os.WNOHANG)
                except ChildProcessError as error:
                    native_error = error.errno
                assert native_error == errno.ECHILD
                assert unexpected is None, "isolated coordinator has unreaped children"
            finally:
                for fd in tuple(descriptors):
                    close(fd)
                for fd in pidfds.values():
                    os.close(fd)
            assert not owned
            fds_closed = set(os.listdir("/proc/self/fd")) == before_fds  # noqa: PTH208 -- Native census.
            assert fds_closed
            if evidence is not None:
                evidence["adopted"] = tuple(adopted)
                evidence["kernel_echild"] = native_error == errno.ECHILD and unexpected is None
                evidence["fds_closed"] = fds_closed
        except Exception as cleanup_error:
            if original_error is None:
                raise
            original_error.add_note(f"OWNED_CHILD_CLEANUP_UNCONFIRMED {type(cleanup_error).__name__}")
    return {
        "case": case,
        "uid": os.geteuid(),
        "markers": markers.decode("ascii"),
        "parent_wait": statuses["parent"],
        "worker_wait": statuses["worker"],
        "caller_child_pidfds": caller_pidfds,
        "worker_pidfd_opened_after_parent_reap": opened_after_parent_reap,
        "reaped": len(statuses),
        "fds_closed": fds_closed,
    }


@pytest.mark.parametrize("case", _CASES)
def test_native_worker_parent_death_guard_in_isolated_coordinator(case: str) -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--coordinator", case],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=15,
        start_new_session=True,
    )
    assert result.returncode == 0, result.stderr
    assert len(result.stdout) <= 1024
    receipt = json.loads(result.stdout)
    assert receipt["case"] == case
    assert receipt["uid"] == 1000
    assert receipt["caller_child_pidfds"] == 0
    assert receipt["worker_pidfd_opened_after_parent_reap"] is True
    assert receipt["parent_wait"] == int(signal.SIGKILL)
    assert receipt["worker_wait"] == (
        0
        if case == "alive"
        else int(signal.SIGKILL)
        if case == "after-guard-before-pidfd"
        else 78 << 8
    )
    assert receipt["reaped"] == 2
    assert receipt["fds_closed"] is True
    assert (
        receipt["markers"]
        == {
            "alive": "GL",
            "before-guard": "R",
            "after-guard-before-pidfd": "G",
            "wrong-parent": "R",
        }[case]
    )


if __name__ == "__main__":
    assert len(sys.argv) == 3
    assert sys.argv[1] == "--coordinator"
    sys.stdout.write(json.dumps(_scenario(sys.argv[2]), sort_keys=True, separators=(",", ":")))
