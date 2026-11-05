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

if TYPE_CHECKING:
    from types import ModuleType

_CASES = ("alive", "before-guard", "after-guard-before-pidfd", "wrong-parent")
_FAULT_CASE = "unreported-worker"
_PAIR = struct.Struct("!II")
_WAIT_S = 3


def _helper(*, census: bool = False) -> ModuleType:
    filename = "supervisor.py" if census else "brain_spawn_helper.py"
    path = Path(__file__).resolve().parents[3] / "deploy/router" / filename
    module_name = "_native_parent_census" if census else "_native_parent_death_helper"
    spec = importlib.util.spec_from_file_location(module_name, path)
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
    coordinator: int,
    birth: int,
    gate: int,
    report: int,
    unused: tuple[int, ...],
    wrong: bool,
    *,
    unreported: bool = False,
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
        if unreported:
            assert os.waitid(os.P_PID, child, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
            os.write(birth, b"B")  # Native child exists, but its PID is never reported.
        else:
            os.write(birth, _PAIR.pack(child, count))
        os.close(birth)
        # Do not open a child pidfd or reap it: coordinator owns the orphan wait.
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGCHLD})
        signal.pause()
    except BaseException:  # noqa: BLE001 -- Fixed child fault result, no external payload.
        os._exit(71)
    os._exit(72)


def _scenario(case: str) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 -- One owned-process lifecycle.
    assert case in (*_CASES, _FAULT_CASE)
    assert os.getuid() == os.geteuid() == 1000
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    library = ctypes.CDLL(None, use_errno=True)
    assert library.prctl(36, 1, 0, 0, 0) == 0
    assert _subreaper() == 1
    assert _helper(census=True)._native_children() == {}  # Refuse before fork without full proc.
    before_fds = set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Isolated census.
    birth_r, birth_w = os.pipe2(os.O_CLOEXEC)
    gate_r, gate_w = os.pipe2(os.O_CLOEXEC)
    report_r, report_w = os.pipe2(os.O_CLOEXEC)
    descriptors = {birth_r, birth_w, gate_r, gate_w, report_r, report_w}
    owned: dict[str, int] = {}
    pidfds: dict[str, int] = {}
    statuses: dict[str, int] = {}

    def close(fd: int) -> None:
        if fd in descriptors:
            descriptors.remove(fd)
            os.close(fd)

    def reap(name: str) -> int:
        pid = owned[name]
        if name not in pidfds:
            pidfds[name] = os.pidfd_open(pid, 0)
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
                unreported=case == _FAULT_CASE,
            )
            os._exit(70)
        owned["parent"] = parent
        pidfds["parent"] = os.pidfd_open(parent, 0)
        for fd in (birth_w, gate_r, report_w):
            close(fd)
        if case == _FAULT_CASE:
            assert _read(birth_r, 1) == b"B"
            raise RuntimeError("unreported worker fixture fault")
        worker, caller_pidfds = _PAIR.unpack(_read(birth_r, _PAIR.size))
        assert worker > 0
        owned["worker"] = worker
        assert caller_pidfds == 0
        close(birth_r)
        if case == "before-guard":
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
        signal.alarm(0)
        if case != _FAULT_CASE:
            close(gate_w)
        try:
            # Reparent first; /proc then names only THIS isolated subreaper's children.
            if "parent" in owned:
                if "parent" not in pidfds:
                    pidfds["parent"] = os.pidfd_open(owned["parent"], 0)
                with suppress(ProcessLookupError):
                    signal.pidfd_send_signal(pidfds["parent"], signal.SIGKILL)
                reap("parent")
            # Reuse the native PPid/waitid/starttime census, never the optional task file.
            for pid in _helper(census=True)._native_children():
                assert pid > 0
                if pid not in owned.values():
                    owned[f"adopted-{pid}"] = pid
            for name in tuple(owned):
                if name not in pidfds:
                    pidfds[name] = os.pidfd_open(owned[name], 0)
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
        if case == _FAULT_CASE:
            assert "worker" not in statuses
            assert len(statuses) == 2
            (unknown_wait,) = [
                value for key, value in statuses.items() if key.startswith("adopted-")
            ]
            assert unknown_wait == int(signal.SIGKILL)
            sys.stdout.write(
                json.dumps(
                    {
                        "reaped": 2,
                        "unknown_wait": unknown_wait,
                        "uid": os.geteuid(),
                        "fds_closed": fds_closed,
                    }
                )
            )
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


def test_unreported_worker_failure_is_preserved_after_native_cleanup() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--coordinator", _FAULT_CASE],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=15,
        start_new_session=True,
    )
    assert result.returncode != 0
    assert "RuntimeError: unreported worker fixture fault" in result.stderr
    assert len(result.stdout) <= 1024
    assert json.loads(result.stdout) == {
        "reaped": 2,
        "unknown_wait": int(signal.SIGKILL),
        "uid": 1000,
        "fds_closed": True,
    }


if __name__ == "__main__":
    assert len(sys.argv) == 3
    assert sys.argv[1] == "--coordinator"
    sys.stdout.write(json.dumps(_scenario(sys.argv[2]), sort_keys=True, separators=(",", ":")))
