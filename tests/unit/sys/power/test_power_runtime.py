"""Actual FN24 record lifecycle and the manual hook used by the service heartbeat owner."""

import errno
import os
import sys
from pathlib import Path

import pytest

from trader.sys.power import runtime
from trader.sys.power.alive import ALIVE_JSON_NAME, read_power_alive
from trader.sys.power.crash_log import CRASHES_JSON_NAME, CrashLogRecorder, read_crash_log
from trader.sys.power.power_start import PowerClock, PowerStartError
from trader_domain.clock import NS_PER_S
from trader_domain.outage_model import BootClass

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="native directory descriptors")
BOOT = "11111111-2222-3333-4444-555555555555"
UTC = 1_800_000_000 * NS_PER_S


def _directory(tmp_path: Path) -> Path:
    directory = tmp_path / "power"
    directory.mkdir(mode=0o700)
    return directory


def _open(directory: Path, *, seconds: int = 0) -> runtime.PowerRecords:
    readings = iter((seconds, seconds + 10))
    monotonic = iter((seconds + 30, seconds + 40))
    return runtime.PowerRecords(
        directory,
        owner_uid=os.geteuid(),
        boot_id=BOOT,
        clock=PowerClock(
            utc_ns=lambda: UTC + next(readings) * NS_PER_S,
            mono_ns=lambda: next(monotonic) * NS_PER_S,
        ),
        precision_s=10,
    )


@linux_only
def test_existing_tick_records_start_heartbeat_clean_stop_and_next_restart(tmp_path: Path) -> None:
    directory = _directory(tmp_path)
    records = _open(directory)
    try:
        assert not records.evidence.restart.known
        assert records.evidence.crashes_in_hour == 0
        assert sorted(path.name for path in directory.iterdir()) == [CRASHES_JSON_NAME]
        beat = records.heartbeat()
        assert read_power_alive(directory, owner_uid=os.geteuid()) == beat
        assert beat.ts_utc_ns == UTC + 10 * NS_PER_S
        stopped = records.close(clean_stop=True)
        assert stopped is not None
        assert stopped.recorded
        log = read_crash_log(directory, owner_uid=os.geteuid())
        assert log is not None
        assert log.entries[-1].clean_stop
        assert records.close(clean_stop=True) == stopped
    finally:
        records.close(clean_stop=False)
    restarted = _open(directory, seconds=30)
    try:
        evidence = restarted.evidence
        assert evidence.restart.boot_class is BootClass.PROCESS_RESTART
        assert evidence.restart.window is not None
        assert evidence.restart.window.start_ms == beat.ts_utc_ns // 1_000_000
        assert evidence.crashes_in_hour == 0
        assert read_power_alive(directory, owner_uid=os.geteuid()) == beat
        assert sorted(path.name for path in directory.iterdir()) == [
            ALIVE_JSON_NAME,
            CRASHES_JSON_NAME,
        ]
    finally:
        restarted.close(clean_stop=False)


def test_bad_clock_is_rejected_before_any_recorder_is_allocated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allocated: list[Path] = []

    def unexpected(directory: Path) -> None:
        allocated.append(directory)
        raise AssertionError("a bad input allocated a recorder")

    monkeypatch.setattr(runtime, "CrashLogRecorder", unexpected)
    with pytest.raises(TypeError, match="PowerClock"):
        runtime.PowerRecords(
            Path("/unused"),
            owner_uid=1000,
            boot_id=BOOT,
            clock=None,  # type: ignore[arg-type]
            precision_s=10,
        )
    assert allocated == []


@linux_only
def test_backward_wall_step_keeps_a_genuine_later_durable_start(tmp_path: Path) -> None:
    directory = _directory(tmp_path)
    first = _open(directory)
    try:
        first.heartbeat()
    finally:
        first.close(clean_stop=False)
    corrected_utc = UTC - NS_PER_S
    second = runtime.PowerRecords(
        directory,
        owner_uid=os.geteuid(),
        boot_id=BOOT,
        clock=PowerClock(utc_ns=lambda: corrected_utc, mono_ns=lambda: 100 * NS_PER_S),
        precision_s=10,
    )
    try:
        assert second.evidence.start_recorded
        assert not second.evidence.restart.known
        assert second.evidence.crashes_in_hour == 1
        log = read_crash_log(directory, owner_uid=os.geteuid())
        assert log is not None
        assert len(log.entries) == 2
        assert log.entries[-1].start_utc_ns == corrected_utc
    finally:
        second.close(clean_stop=False)


@linux_only
def test_partial_construction_retires_the_crash_log_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: list[int] = []
    original = OSError(errno.EIO, "alive writer allocation failed")

    def crashes(directory: Path) -> CrashLogRecorder:
        recorder = CrashLogRecorder(directory)
        descriptor = recorder._writer._fd
        assert descriptor is not None
        held.append(descriptor)
        return recorder

    def refuse_alive(_directory: Path) -> None:
        raise original

    monkeypatch.setattr(runtime, "CrashLogRecorder", crashes)
    monkeypatch.setattr(runtime, "AliveRecorder", refuse_alive)
    with pytest.raises(OSError, match="alive writer allocation failed") as caught:
        _open(_directory(tmp_path))
    assert caught.value is original
    assert len(held) == 1
    with pytest.raises(OSError, match=r"[Bb]ad file descriptor") as closed:
        os.fstat(held[0])
    assert closed.value.errno == errno.EBADF


@linux_only
def test_failed_heartbeat_prevents_further_writes_but_retires_both_recorders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _directory(tmp_path)
    records = _open(directory)
    before = read_crash_log(directory, owner_uid=os.geteuid())
    original = OSError(errno.EIO, "heartbeat fsync failed")
    assert records._alive is not None
    alive_fd = records._alive._fd
    crash_fd = records._crashes._writer._fd

    def refuse(_record: object) -> None:
        raise original

    monkeypatch.setattr(records._alive, "write", refuse)
    with pytest.raises(OSError, match="heartbeat fsync failed") as caught:
        records.heartbeat()
    assert caught.value is original
    with pytest.raises(PowerStartError, match="failed heartbeat"):
        records.heartbeat()
    with pytest.raises(PowerStartError, match="failed heartbeat"):
        records.close(clean_stop=True)
    assert records.close(clean_stop=False) is None
    assert read_crash_log(directory, owner_uid=os.geteuid()) == before
    for descriptor in (alive_fd, crash_fd):
        assert descriptor is not None
        with pytest.raises(OSError, match=r"[Bb]ad file descriptor") as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF


@linux_only
def test_clean_stop_and_descriptor_cleanup_errors_remain_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    records = _open(_directory(tmp_path))
    original = OSError(errno.EIO, "clean record fsync failed")
    cleanup = OSError(errno.EIO, "crash recorder close failed")
    real_close = records._crashes.close

    def refuse_stop(*, boot_id: str) -> None:
        assert boot_id == BOOT
        raise original

    def close_then_fail() -> None:
        real_close()
        raise cleanup

    monkeypatch.setattr(records._crashes, "record_clean_stop", refuse_stop)
    monkeypatch.setattr(records._crashes, "close", close_then_fail)
    with pytest.raises(BaseExceptionGroup) as caught:
        records.close(clean_stop=True)
    assert caught.value.exceptions == (original, cleanup)
    assert records._alive is None
    assert records.close(clean_stop=False) is None
