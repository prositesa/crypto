"""FN24 heartbeat loop for ``alive.json`` and the glue from the previous record to restart evidence.

``AliveLoop`` writes one ``PowerAlive`` per tick through an injected write callable
(``AliveRecorder.write`` in production) at the interval its caller supplies. The first write
happens before the first sleep, so a fresh start leaves a record at once. A write failure is
re-raised unchanged and ends the loop for good: a later ``run()`` raises ``AliveLoopError`` and
writes nothing, so a failed fsync is never followed by another write (PLAN FN23: never retry an
fsync). ``stop()`` ends the loop at its next await without waiting for the rest of the interval;
a stop requested before ``run()`` is honoured too. Each ``run()`` waits on its own stop event,
made inside that run's event loop, so the loop may run again under a new event loop. A sleeper
error is raised; a sleeper that ends cancelled while no stop was requested is raised as
``AliveLoopError``, never taken as a tick.

``restart_from_alive`` maps the record the previous process left (or its absence) to this start's
``RestartEvidence`` through ``classify_restart``: absence is explicit UNKNOWN, never an invented
outage, and every refusal (``ClockJumpError``, an invalid boot id) passes through unchanged.

Nothing here reads a production clock, a boot id or a setting, and nothing is wired into the
service: the caller injects the clocks, the boot id, the sleeper and the interval (the real key
``runtime.heartbeat.interval_s`` is read only by later wiring).
"""

import asyncio
from collections.abc import Awaitable, Callable

from trader.sys.power.alive import POWER_ALIVE_VERSION, PowerAlive
from trader.sys.power.boot import valid_boot_id
from trader.sys.power.restart import RestartEvidence, classify_restart


def restart_from_alive(
    previous: PowerAlive | None,
    *,
    current_boot_id: str,
    now_utc_ns: int,
    now_mono_ns: int,
    precision_s: int,
) -> RestartEvidence:
    """This start's boot class and outage window from the previous power record, or UNKNOWN."""
    if previous is None:
        return classify_restart(
            previous_boot_id=None,
            previous_ts_utc_ns=None,
            previous_ts_mono_ns=None,
            current_boot_id=current_boot_id,
            now_utc_ns=now_utc_ns,
            now_mono_ns=now_mono_ns,
            precision_s=precision_s,
        )
    if type(previous) is not PowerAlive:
        raise TypeError("previous must be a native PowerAlive or None")
    return classify_restart(
        previous_boot_id=previous.boot_id,
        previous_ts_utc_ns=previous.ts_utc_ns,
        previous_ts_mono_ns=previous.ts_mono_ns,
        current_boot_id=current_boot_id,
        now_utc_ns=now_utc_ns,
        now_mono_ns=now_mono_ns,
        precision_s=precision_s,
    )


class AliveLoopError(RuntimeError):
    """The alive loop cannot go on: a write failed, it is running, or its sleeper was cancelled."""


class AliveLoop:
    """One writer of the power record per tick; stops on request or on the first write failure."""

    def __init__(
        self,
        *,
        write: Callable[[PowerAlive], None],
        boot_id: str,
        utc_ns: Callable[[], int],
        mono_ns: Callable[[], int],
        sleep: Callable[[int], Awaitable[None]],
        interval_s: int,
    ) -> None:
        if type(interval_s) is not int or interval_s <= 0:
            raise ValueError("interval_s must be a positive native integer")
        for name, value in (("write", write), ("utc_ns", utc_ns), ("mono_ns", mono_ns)):
            if not callable(value):
                raise TypeError(f"{name} must be callable")
        if not callable(sleep):
            raise TypeError("sleep must be callable")
        self._write = write
        self._boot_id = valid_boot_id(boot_id)
        self._utc_ns = utc_ns
        self._mono_ns = mono_ns
        self._sleep = sleep
        self._interval_s = interval_s
        self._stop_requested = False
        self._wake: asyncio.Event | None = None
        self._running = False
        self._failed = False
        self._writes = 0

    @property
    def writes(self) -> int:
        """Records written durably by this loop so far."""
        return self._writes

    def stop(self) -> None:
        """End the loop at its next await, or before its first write when it has not started.

        The request is permanent. A write already in progress completes or raises.
        """
        self._stop_requested = True
        if self._wake is not None:
            self._wake.set()

    def _write_once(self) -> None:
        record = PowerAlive(
            v=POWER_ALIVE_VERSION,
            boot_id=self._boot_id,
            ts_utc_ns=self._utc_ns(),
            ts_mono_ns=self._mono_ns(),
        )
        try:
            self._write(record)
        except BaseException:
            self._failed = True
            raise
        self._writes += 1

    async def _pause(self, wake: asyncio.Event) -> None:
        """Sleep one interval or until stop, whichever is first.

        A sleeper error, or an error of the stop wait itself, is raised. A sleeper that ends
        cancelled while no stop was requested is raised as ``AliveLoopError``, never a tick.
        """
        sleeper = asyncio.ensure_future(self._sleep(self._interval_s))
        stopper = asyncio.ensure_future(wake.wait())
        try:
            await asyncio.wait((sleeper, stopper), return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (sleeper, stopper):
                if not task.done():
                    task.cancel()
            await asyncio.gather(sleeper, stopper, return_exceptions=True)
        if not stopper.cancelled():
            stopper.result()
        if sleeper.cancelled() and self._stop_requested:
            return
        try:
            sleeper.result()
        except asyncio.CancelledError as error:
            raise AliveLoopError("the sleeper ended cancelled without a stop request") from error

    async def run(self) -> None:
        """Write, then pause, until stopped; a write failure ends the loop for good, re-raised."""
        if self._failed:
            raise AliveLoopError("alive loop ended on a write failure; it never writes again")
        if self._running:
            raise AliveLoopError("alive loop is already running")
        self._running = True
        wake = asyncio.Event()
        self._wake = wake
        try:
            while not self._stop_requested:
                self._write_once()
                await self._pause(wake)
        finally:
            self._wake = None
            self._running = False
