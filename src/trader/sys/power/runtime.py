"""Owned FN24 records on the existing service heartbeat tick; no background writer.

The service constructs ``PowerRecords`` once before its first heartbeat, calls ``heartbeat``
from its existing heartbeat loop, then ``close(clean_stop=...)`` after that loop is joined.
Construction reads the previous run before opening this run's alive writer. Each failed
construction or close retires both owned recorder descriptors, retaining every cleanup error.

All timestamps come from the injected ``PowerClock``. Its monotonic reader must be the one
CLOCK_BOOTTIME source supplied by clock.py. These records are diagnostic facts; no count,
clock discontinuity or unknown observation decides LIVE resume or a human wait here.
"""

from pathlib import Path
from typing import cast

from trader.sys.power.alive import POWER_ALIVE_VERSION, AliveRecorder, PowerAlive, read_power_alive
from trader.sys.power.boot import valid_boot_id
from trader.sys.power.crash_log import CrashLogRecorder
from trader.sys.power.power_start import (
    AliveSource,
    CleanStop,
    PowerClock,
    PowerStart,
    PowerStartError,
    PowerStartEvidence,
    StartStamps,
)


class PowerRecords:
    """One process's crash log and persistent heartbeat, driven by its existing owner."""

    def __init__(
        self,
        directory: Path,
        *,
        owner_uid: int,
        boot_id: str,
        clock: PowerClock,
        precision_s: int,
        start: StartStamps | None = None,
    ) -> None:
        self._previous_alive: PowerAlive | None = None

        def read_previous(directory: Path, *, owner_uid: int) -> PowerAlive | None:
            # Capture the original one read before this run opens its alive writer.
            record = read_power_alive(directory, owner_uid=owner_uid)
            self._previous_alive = record
            return record

        source = AliveSource(directory=directory, owner_uid=owner_uid, reader=read_previous)
        boot = valid_boot_id(boot_id)
        if type(clock) is not PowerClock:
            raise TypeError("clock must be a native PowerClock")
        if type(precision_s) is not int or precision_s <= 0:
            raise ValueError("precision_s must be a positive native integer")
        self._closed = True
        self._failed = False
        self._stop: CleanStop | None = None
        self._clock = clock
        self._boot_id = boot
        self._alive: AliveRecorder | None = None
        self._crashes = CrashLogRecorder(directory)
        try:
            self._start = PowerStart(
                alive=source,
                recorder=self._crashes,
                boot_id=boot,
                clock=clock,
                precision_s=precision_s,
            )
            self._evidence = self._start.begin(start=start)
            self._alive = AliveRecorder(directory)
        except BaseException as error:
            failures = self._close_recorders()
            if failures:
                raise BaseExceptionGroup(
                    "power record construction cleanup failed", [error, *failures]
                ) from None
            raise
        self._closed = False

    @property
    def evidence(self) -> PowerStartEvidence:
        return self._evidence

    @property
    def start_stamps(self) -> StartStamps:
        """The captured start from the completed original begin; no reread or gap policy."""
        return cast("StartStamps", self._start.start_stamps)

    @property
    def previous_alive(self) -> PowerAlive | None:
        """The original validated previous read; None is absent/refused, as evidence explains."""
        return self._previous_alive

    def heartbeat(self) -> PowerAlive:
        """Persist one tick on the start's clock pair; never retry after a write failure."""
        if self._closed or self._alive is None:
            raise PowerStartError("power records are closed")
        if self._failed:
            raise PowerStartError("a failed heartbeat ends this run's power writes")
        record = PowerAlive(
            v=POWER_ALIVE_VERSION,
            boot_id=self._boot_id,
            ts_utc_ns=self._clock.utc_ns(),
            ts_mono_ns=self._clock.mono_ns(),
        )
        try:
            self._alive.write(record)
        except BaseException:
            self._failed = True
            raise
        return record

    def _close_recorders(self) -> list[BaseException]:
        failures: list[BaseException] = []
        for recorder in (self._alive, self._crashes):
            if recorder is not None:
                try:
                    recorder.close()
                except BaseException as error:  # noqa: BLE001 -- Close the other owned writer too.
                    failures.append(error)
        self._alive = None
        return failures

    def close(self, *, clean_stop: bool) -> CleanStop | None:
        """Record a requested clean stop, then close both writers even when it failed.

        The caller joins its existing heartbeat loop first. ``clean_stop=False`` performs no
        disk write. A failed heartbeat precludes a clean-stop record; its evidence is retained.
        A close attempt is final and idempotent, so no failed fsync is repeated by cleanup.
        """
        if type(clean_stop) is not bool:
            raise TypeError("clean_stop must be a native bool")
        if self._closed:
            return self._stop
        self._closed = True
        primary: BaseException | None = None
        if clean_stop and self._failed:
            primary = PowerStartError("a failed heartbeat cannot record a clean stop")
        elif clean_stop:
            try:
                self._stop = self._start.clean_stop()
            except BaseException as error:  # noqa: BLE001 -- Always retire both owned writers.
                primary = error
        failures = self._close_recorders()
        if primary is not None:
            if failures:
                raise BaseExceptionGroup("power stop and cleanup failed", [primary, *failures])
            raise primary
        if failures:
            raise BaseExceptionGroup("power record close failed", failures)
        return self._stop
