# ruff: noqa: INP001
"""Read-only/forwarding observations of existing B6 process-control producers.

No observer kills/reaps a child, changes a deadline/cap, or grants authority.
The generic fake and original IMAGE/attestd/runner operations remain the owners.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import select
import signal
import stat
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self, cast

from trader_domain.clock import SystemClock
from trader_harness.supervisor import attest_output
from trader_safebox.attestd import drain
from trader_safebox.attestd.reply import OutputStop, decode_output

if TYPE_CHECKING:
    import socket
    from collections.abc import Callable
    from types import ModuleType, TracebackType

    from deploy.router import brain_spawn_helper as helper

GRANDCHILD: Final = "CONTROL_GRANDCHILD_SURVIVOR"
STDERR: Final = "CONTROL_STDERR_10MIB"
CONTROL_IDS: Final = (GRANDCHILD, STDERR)
FLOOD_BYTES: Final = 10 * 1024 * 1024
STDERR_CAP: Final = 256 * 1024
STDERR_SHA256: Final = hashlib.sha256(b"x" * STDERR_CAP).hexdigest()
_MAX_SIGNALS: Final = 8
_READY_METHOD: Final = "ready"
_SEALS: Final = 15  # F_SEAL_SEAL|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_WRITE on Linux.


def _identity(pid: int, clock: SystemClock) -> dict[str, object] | None:
    """Only ENOENT/ESRCH means absence. Other proc failures propagate/refuse."""
    before = clock.monotonic_ns()
    try:
        fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
        rows = Path(f"/proc/{pid}/status").read_bytes().splitlines()
    except (FileNotFoundError, ProcessLookupError):
        return None
    uid = next(row.split()[1:] for row in rows if row.startswith(b"Uid:"))
    ignored = next(row.split()[1] for row in rows if row.startswith(b"SigIgn:"))
    return {
        "pid": pid,
        "start_ticks": int(fields[19]),
        "parent_pid": int(fields[1]),
        "pgid": int(fields[2]),
        "sid": int(fields[3]),
        "uid": [int(item) for item in uid],
        "sig_ign": int(ignored, 16),
        "started_mono_ns": before,
        "finished_mono_ns": clock.monotonic_ns(),
    }


def _raise_observation_failures(failures: list[BaseException], label: str) -> None:
    if not failures:
        return
    primary, *secondary = failures
    if secondary:
        if primary.__cause__ is not None:
            secondary.insert(0, primary.__cause__)
        raise primary from BaseExceptionGroup(label, secondary)
    raise primary


class RootProcessObservation:
    """Forward only the original helper calls; retain real process/pidfd facts."""

    def __init__(self, kernel: ModuleType, cell: str) -> None:
        assert cell in {GRANDCHILD, "S20"}
        assert os.getresuid() == (0, 0, 0)
        self.kernel, self.cell, self.clock = kernel, cell, SystemClock()
        self.originals = {
            name: getattr(kernel, name)
            for name in (
                "_monitor",
                "_kill_group",
                "_sweep_orphans",
                "_reap_uid",
                "_kill_uid",
                "_signal_orphan",
            )
        }
        self.monitor = cast(
            "Callable[[helper._Child, socket.socket, helper.ClockPort], helper.Exit]",
            kernel._monitor,
        )
        self.kill_group = cast("Callable[[int, signal.Signals], None]", kernel._kill_group)
        self.sweep = cast("Callable[[int, helper.ClockPort], None]", kernel._sweep_orphans)
        self.reap = cast("Callable[[int], None]", kernel._reap_uid)
        self.kill_uid = cast("Callable[[int], None]", kernel._kill_uid)
        self.signal_orphan = cast(
            "Callable[[int, int, int, signal.Signals], bool]", kernel._signal_orphan
        )
        self.orphan_signals: list[dict[str, object]] = []
        self.leader: dict[str, object] | None = None
        self.leader_exit: dict[str, object] | None = None
        self.signals: list[dict[str, object]] = []
        self.orphan: dict[str, object] | None = None
        self.orphan_fd = -1
        self.leader_fd = -1
        self.reap_witness: dict[str, object] | None = None
        self.sweep_witness: dict[str, object] | None = None
        self.final_absence: dict[str, object] | None = None
        self.closed = False
        self.leader_ready: bool | None = None
        self.orphan_ready: bool | None = None

    def __enter__(self) -> Self:
        try:
            for name, value in (
                ("_monitor", self._monitor),
                ("_kill_group", self._kill_group),
                ("_sweep_orphans", self._sweep),
                ("_reap_uid", self._reap),
                ("_kill_uid", self._kill_uid),
                ("_signal_orphan", self._signal_orphan),
            ):
                setattr(self.kernel, name, value)
        except BaseException:
            for name, original in self.originals.items():
                setattr(self.kernel, name, original)
            raise
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        failures: list[BaseException] = []
        for name, original in self.originals.items():
            try:
                setattr(self.kernel, name, original)
            except BaseException as error:  # noqa: BLE001 -- Restore each original call independently.
                failures.append(error)
        descriptors, self.leader_fd, self.orphan_fd = (self.leader_fd, self.orphan_fd), -1, -1
        for descriptor in descriptors:
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except BaseException as error:  # noqa: BLE001 -- Retire both owned descriptors independently.
                    failures.append(error)
        self.closed = not failures
        if failures:
            if primary is not None:
                _raise_observation_failures(
                    [primary, *failures], "process observer descriptor retirement"
                )
            raise BaseExceptionGroup("process observer descriptor retirement", failures)

    def _monitor(
        self, child: helper._Child, connection: socket.socket, clock: helper.ClockPort
    ) -> helper.Exit:
        # Acquired inside the original owned lifetime, never before its try/finally.
        self.leader = _identity(child.pid, self.clock)
        assert self.leader is not None
        assert self.leader["uid"] == [1101] * 4
        descriptor = -1
        failures: list[BaseException] = []
        try:
            descriptor = os.pidfd_open(child.pid, 0)
            self.leader_ready = bool(select.select([descriptor], [], [], 0)[0])
            if self.cell == "S20":
                assert not self.leader_ready
            again = _identity(child.pid, self.clock)
            assert again is not None
            assert again["start_ticks"] == self.leader["start_ticks"]
            self.leader_fd, descriptor = descriptor, -1
        except BaseException as error:  # noqa: BLE001 -- Preserve observation before temporary-FD retirement.
            failures.append(error)
        finally:
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except BaseException as error:  # noqa: BLE001 -- Keep cleanup as secondary debt.
                    failures.append(error)
        _raise_observation_failures(failures, "leader observer acquisition and retirement")
        value = self.monitor(child, connection, clock)
        self.leader_exit = {
            "reason": value.reason,
            "wait_status": child.wait_status,
            "pidfd_ready": bool(select.select([self.leader_fd], [], [], 0)[0]),
            "read_mono_ns": self.clock.monotonic_ns(),
        }
        return value

    def _kill_group(self, pid: int, kind: signal.Signals) -> None:
        before: dict[str, object] | None = None
        started = 0
        failures: list[BaseException] = []
        try:
            started = self.clock.monotonic_ns()
            before = _identity(pid, self.clock)
        except BaseException as error:  # noqa: BLE001 -- Observation cannot bypass the original operation.
            failures.append(error)
        try:
            self.kill_group(pid, kind)
        except BaseException as error:  # noqa: BLE001 -- Keep the first error and every later owner error.
            failures.append(error)
        _raise_observation_failures(
            failures[::-1], "group signal observation and original call"
        )
        completed = self.clock.monotonic_ns()
        self.signals.append(
            {
                "signal": int(kind),
                "identity": before,
                "started_mono_ns": started,
                "completed_mono_ns": completed,
                "original_call_returned": True,
            }
        )
        assert len(self.signals) <= _MAX_SIGNALS

    def _capture_orphan(self, uid: int) -> None:
        assert self.leader is not None
        assert self.leader_exit is not None
        assert self.leader_exit["reason"] == "EXITED"
        assert self.leader_exit["wait_status"] == 0
        assert _identity(cast("int", self.leader["pid"]), self.clock) is None
        survivors = self.kernel._orphans(uid)
        assert len(survivors) == 1
        pid, birth = survivors[0]
        observed = _identity(pid, self.clock)
        assert observed is not None
        assert observed["start_ticks"] == birth
        assert observed["uid"] == [1101] * 4
        assert observed["parent_pid"] == os.getpid()
        assert observed["pid"] == observed["pgid"] == observed["sid"]
        descriptor = -1
        failures: list[BaseException] = []
        try:
            descriptor = os.pidfd_open(pid, 0)
            self.orphan_ready = bool(select.select([descriptor], [], [], 0)[0])
            assert not self.orphan_ready
            again = _identity(pid, self.clock)
            assert again is not None
            assert again["start_ticks"] == birth
            self.orphan, self.orphan_fd, descriptor = observed, descriptor, -1
        except BaseException as error:  # noqa: BLE001 -- Preserve observation before temporary-FD retirement.
            failures.append(error)
        finally:
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except BaseException as error:  # noqa: BLE001 -- Keep cleanup as secondary debt.
                    failures.append(error)
        _raise_observation_failures(failures, "orphan observer acquisition and retirement")

    def _sweep(self, uid: int, clock: helper.ClockPort) -> None:
        if self.cell != GRANDCHILD or self.leader_exit is None:
            self.sweep(uid, clock)
            return
        started = 0
        failures: list[BaseException] = []
        try:
            started = self.clock.monotonic_ns()
            self._capture_orphan(uid)
        except BaseException as error:  # noqa: BLE001 -- Capture refusal cannot bypass original cleanup.
            failures.append(error)
        try:
            self.sweep(uid, clock)
        except BaseException as error:  # noqa: BLE001 -- Retain failed capture and failed cleanup together.
            failures.append(error)
        _raise_observation_failures(failures, "orphan capture and original sweep")
        assert self.orphan is not None
        after = _identity(cast("int", self.orphan["pid"]), self.clock)
        assert after is None
        assert not self.kernel._orphans(uid)
        ready = bool(select.select([self.orphan_fd], [], [], 0)[0])
        assert ready
        assert self.reap_witness is not None
        self.sweep_witness = {
            "started_mono_ns": started,
            "finished_mono_ns": self.clock.monotonic_ns(),
            "original_sweep_returned": True,
            "uid_absence_confirmed": True,
            "proc_absence": "ENOENT_OR_ESRCH",
            "pidfd_ready_after": ready,
        }

    def _reap_call(self, uid: int, producer: str, original: Callable[[int], None]) -> None:
        before = None
        started = 0
        failures: list[BaseException] = []
        try:
            started = self.clock.monotonic_ns()
            before = (
                None
                if self.orphan is None
                else _identity(cast("int", self.orphan["pid"]), self.clock)
            )
            if before is not None:
                assert self.orphan is not None
                assert before["start_ticks"] == self.orphan["start_ticks"]
                assert before["uid"] == [1101] * 4
        except BaseException as error:  # noqa: BLE001 -- Original reap remains mandatory after observation refusal.
            failures.append(error)
        try:
            original(uid)
        except BaseException as error:  # noqa: BLE001 -- Preserve the original owner error before later observations.
            failures.append(error)
        try:
            if before is not None and self.orphan is not None:
                after = _identity(cast("int", self.orphan["pid"]), self.clock)
                if after is None:
                    ready = bool(select.select([self.orphan_fd], [], [], 0)[0])
                    assert ready
                    self.reap_witness = {
                        "producer": producer,
                        "before": before,
                        "finished_mono_ns": self.clock.monotonic_ns(),
                        "started_mono_ns": started,
                        "proc_absence": "ENOENT_OR_ESRCH",
                        "pidfd_ready_after": ready,
                        "wait_status": None,
                        "wait_status_observation": "NOT_RETURNED_BY_ORIGINAL_REAP_API",
                    }
        except BaseException as error:  # noqa: BLE001 -- Post-reap observation must not replace prior owner failure.
            failures.append(error)
        _raise_observation_failures(failures, "original reap and surrounding observations")

    def _signal_orphan(self, pid: int, uid: int, started: int, kind: signal.Signals) -> bool:
        before = 0
        result = False
        failures: list[BaseException] = []
        try:
            before = self.clock.monotonic_ns()
        except BaseException as error:  # noqa: BLE001 -- Time observation cannot bypass the original signal.
            failures.append(error)
        try:
            result = self.signal_orphan(pid, uid, started, kind)
        except BaseException as error:  # noqa: BLE001 -- Keep earlier observation and original signal failures.
            failures.append(error)
        _raise_observation_failures(failures, "orphan signal time and original call")
        after = self.clock.monotonic_ns()
        if self.orphan is not None:
            self.orphan_signals.append(
                {
                    "pid": pid,
                    "uid": uid,
                    "start_ticks": started,
                    "signal": int(kind),
                    "started_mono_ns": before,
                    "completed_mono_ns": after,
                    "original_signal_returned": result,
                }
            )
            assert len(self.orphan_signals) <= len((signal.SIGTERM, signal.SIGKILL))
        return result

    def _reap(self, uid: int) -> None:
        self._reap_call(uid, "_reap_uid", self.reap)

    def _kill_uid(self, uid: int) -> None:
        self._reap_call(uid, "_kill_uid", self.kill_uid)

    def verify_final_orphan(self, observed: dict[str, object]) -> None:
        assert self.cell == GRANDCHILD
        pid = observed["pid"]
        assert type(pid) is int
        started = self.clock.monotonic_ns()
        # A skipped helper sweep is detected by a real surviving process, before
        # any assertion about whether an observer callback happened.
        assert _identity(pid, self.clock) is None, "owned grandchild survived helper completion"
        assert self.orphan is not None
        assert self.orphan["pid"] == pid
        assert self.orphan["sid"] == observed["sid"]
        self.final_absence = {
            "pid": pid,
            "state": "ABSENT_ENOENT_OR_ESRCH",
            "started_mono_ns": started,
            "finished_mono_ns": self.clock.monotonic_ns(),
        }

    def report(self) -> dict[str, object]:
        assert self.closed
        assert self.leader is not None
        assert self.leader_exit is not None
        value: dict[str, object] = {
            "cell": self.cell,
            "root_pid": os.getpid(),
            "leader": self.leader,
            "leader_exit": self.leader_exit,
            "group_signals": self.signals,
            "observer_pidfds_closed": self.closed,
            "leader_pidfd_ready_before_monitor": self.leader_ready,
        }
        if self.cell == GRANDCHILD:
            assert self.orphan is not None
            assert self.sweep_witness is not None
            assert self.reap_witness is not None
            assert self.final_absence is not None
            assert self.orphan_signals
            assert any(
                row["signal"] == signal.SIGTERM and row["original_signal_returned"] is True
                for row in self.orphan_signals
            )
            value.update(
                orphan=self.orphan,
                reap=self.reap_witness,
                sweep=self.sweep_witness,
                orphan_pidfd_ready_before_sweep=self.orphan_ready,
                orphan_signals=self.orphan_signals,
                final_absence=self.final_absence,
            )
        else:
            term = next(item for item in self.signals if item["signal"] == signal.SIGTERM)
            killed = next(item for item in self.signals if item["signal"] == signal.SIGKILL)
            elapsed = cast("int", killed["started_mono_ns"]) - cast(
                "int", term["completed_mono_ns"]
            )
            assert elapsed >= self.kernel.TERM_GRACE_NS
            identity = term["identity"]
            assert isinstance(identity, dict)
            assert cast("int", identity["sig_ign"]) & (1 << (signal.SIGTERM - 1))
            assert self.leader_exit["wait_status"] == signal.SIGKILL
            value["term_to_kill_ns"] = elapsed
            value["original_term_grace_ns"] = self.kernel.TERM_GRACE_NS
        return value


def _sealed(descriptor: int, clock: SystemClock) -> dict[str, object]:
    started = clock.monotonic_ns()
    info = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    seals = fcntl.fcntl(descriptor, fcntl.F_GET_SEALS)
    assert stat.S_ISREG(info.st_mode)
    assert flags & os.O_ACCMODE == os.O_RDONLY
    assert seals & _SEALS == _SEALS
    return {
        "dev": info.st_dev,
        "ino": info.st_ino,
        "bytes": info.st_size,
        "flags": flags,
        "seals": seals,
        "reader_pid": os.getpid(),
        "reader_uid": os.geteuid(),
        "started_mono_ns": started,
        "finished_mono_ns": clock.monotonic_ns(),
    }


class DrainObservation:
    """Forward original event-loop callbacks and inspect only their actual buffers."""

    def __init__(self) -> None:
        assert os.getresuid() == (1120, 1120, 1120)
        self.original = drain._PipePair.ready
        self.clock = SystemClock()
        self.stderr_max = self.stdout_max = self.callbacks = 0
        self.both_owned = False
        self.first_ns = self.last_ns = 0
        self.cap_stop = False

    def __enter__(self) -> Self:
        observer = self

        def ready(pair: drain._PipePair, descriptor: int) -> None:
            before = observer.clock.monotonic_ns()
            observer.both_owned |= set(pair.buffers) == {pair.stdout_fd, pair.stderr_fd}
            observer.original(pair, descriptor)
            observer.callbacks += 1
            observer.first_ns = observer.first_ns or before
            observer.last_ns = observer.clock.monotonic_ns()
            observer.stderr_max = max(observer.stderr_max, len(pair.buffers[pair.stderr_fd]))
            observer.stdout_max = max(observer.stdout_max, len(pair.buffers[pair.stdout_fd]))
            observer.cap_stop |= pair.stop is OutputStop.OUTPUT_LIMIT

        setattr(drain._PipePair, _READY_METHOD, ready)
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        _primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        setattr(drain._PipePair, _READY_METHOD, self.original)

    def report(self) -> dict[str, object]:
        assert self.stderr_max == STDERR_CAP + 1
        assert self.stdout_max == 0
        assert self.cap_stop
        assert self.both_owned
        assert self.callbacks > 0
        return {
            "actual_stderr_buffer_max": self.stderr_max,
            "actual_stdout_buffer_max": self.stdout_max,
            "both_pipe_buffers_owned": self.both_owned,
            "output_limit_observed": self.cap_stop,
            "callbacks": self.callbacks,
            "started_mono_ns": self.first_ns,
            "finished_mono_ns": self.last_ns,
        }


def reply_observation(payload: bytes, descriptor: int) -> dict[str, object]:
    assert os.getresuid() == (1120, 1120, 1120)
    output = decode_output(payload)
    assert output.stdout_bytes == 0
    assert output.stderr_bytes == STDERR_CAP
    assert output.stderr_sha256 == STDERR_SHA256
    assert output.stop is OutputStop.OUTPUT_LIMIT
    return {
        "result_type": "CallOutput",
        "stop": output.stop.value,
        "stdout_bytes": output.stdout_bytes,
        "stdout_sha256": output.stdout_sha256,
        "stderr_bytes": output.stderr_bytes,
        "stderr_sha256": output.stderr_sha256,
        "exit_code": output.exit_code,
        "signal": output.signal,
        "sealed": _sealed(descriptor, SystemClock()),
    }


class SealedReadObservation:
    def __init__(self) -> None:
        assert os.getresuid() == (1131, 1131, 1131)
        self.original = attest_output.read_sealed
        self.observation: dict[str, object] | None = None

    def __enter__(self) -> Self:
        def read(descriptor: int, stdout_bytes: int, stderr_bytes: int) -> tuple[bytes, bytes]:
            assert self.observation is None
            metadata = _sealed(descriptor, SystemClock())
            stdout, stderr = self.original(descriptor, stdout_bytes, stderr_bytes)
            assert len(stdout) == 0
            assert len(stderr) == STDERR_CAP
            digest = hashlib.sha256(stderr).hexdigest()
            assert digest == STDERR_SHA256
            self.observation = {
                "stdout_bytes": len(stdout),
                "stderr_bytes": len(stderr),
                "stderr_sha256": digest,
                "sealed": metadata,
                "original_read_sealed_returned": True,
            }
            return stdout, stderr

        attest_output.read_sealed = read
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        _primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        attest_output.read_sealed = self.original

    def report(self) -> dict[str, object]:
        assert self.observation is not None
        return self.observation
