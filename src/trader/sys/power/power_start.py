"""FN24/FN25 power start and clean stop: the one call the service makes at start, in its order.

The service makes this call once per Core start, before any heartbeat of the run (PLAN FN24 and
FN25; P5 7.6 start sequence). Nothing here is wired into the service yet.

Order. ``power_start`` runs four steps, always in this order and each exactly once:

1. ``read_power_alive``: the FN24 record the previous run left in ``alive.json``. No heartbeat of
   this run exists yet, so the record is never this run's own.
2. ``restart_from_alive``: this start's boot class and outage window from that record, or UNKNOWN.
3. ``CrashLogRecorder.record_start``: this start, durably, with the record read in step 1 as the
   heartbeat credit (its boot id and ``ts_mono_ns``; none when step 1 gave no record).
4. ``crashes_in_hour``: retained crashes not proven older than an hour, on the log step 3 returned.

UNKNOWN, never zero, never a lost start. A failure of the evidence becomes a reason of the closed
enum ``PowerUnknown`` and the later steps still run:

- ``PowerAliveError`` from step 1 (the record or its directory cannot be trusted) is
  ALIVE_REFUSED, and an ``OSError`` of that read (a missing directory, for example) is
  ALIVE_UNREADABLE. Step 2 then gets no record and gives UNKNOWN, never an invented outage. The
  start IS still recorded (step 3) and counted (step 4): a crash loop whose ``alive.json`` is
  damaged is still a crash loop, and a start skipped for it would hide the loop. It is recorded
  without a credit, the conservative choice: a credit only ages an older boot's last start, so
  without one the count is never lower.
- ``ClockJumpError`` from step 2 is CLOCK_JUMP, and any other refusal of its window (no elapsed
  UTC time since the record, or less than a millisecond) is OUTAGE_WINDOW_REFUSED; the restart is
  then UNKNOWN. The credit is still given: it is a monotonic stamp of the record's own boot, which
  a UTC step does not touch, and ``append_start`` itself ignores one that proves nothing.
- ``CrashLogError`` from step 3 (the stored log cannot be trusted, or this start breaks its
  order) is CRASH_LOG_REFUSED, ``PrivateRecordError`` (its file or directory) is
  CRASH_LOG_FILE_REFUSED. The count is then ``None``, never zero crashes. This is diagnostic
  evidence: it neither grants resume nor asks for a human wait. Whether the start reached the
  disk is not known, so no clean stop is recorded for this run (below). An ``OSError`` from the
  durable recorder is raised unchanged: in particular a failed fsync ends startup, with no
  heartbeat or later cleanup write.

Step 4 cannot refuse once step 3 returned this start as the newest entry, at its own stamps (both
are checked); anything else that is raised, a wrong argument or a collaborator that breaks its
contract included, is a defect, never evidence, and is raised.

Clock. ``power_start`` takes its stamps as caller integers and reads no clock. ``PowerStart``
takes ONE injected clock pair: ``begin`` reads it once for the start stamps, and ``alive_loop``
hands the same two callables to the ``AliveLoop``, so the crash log's start stamp and every
heartbeat of the run come from one monotonic source. The start stamps are also the ``now`` of
steps 2 and 4: an age measured from the start stamp never excludes a retained crash on unproven
elapsed time. The count is conservative over the retained log. That source must be CLOCK_BOOTTIME
(``crash_log.py``: every
monotonic stamp comes from that one clock). ``trader_domain.clock.SystemClock.monotonic_ns`` is
CLOCK_MONOTONIC, so the BOOTTIME source is OPEN: no reader of it exists yet, and the composition
root must inject one before this is wired.

Loop. ``PowerStart.alive_loop`` builds the run's ``AliveLoop`` only after ``begin`` returned, so the
r4a hazard (``alive.json`` holds an earlier run's heartbeat until this run's first write, measured
in 608f088cc) can never invert into a start that reads its own run's heartbeat. The loop's interval
is the start's ``precision_s``: the heartbeat interval is the precision of the next start's window.

Clean stop. ``power_clean_stop`` requests the loop's stop FIRST. Its caller must already have
joined an active loop; ``PowerStart.aclean_stop`` owns that join before recording a clean stop.
``PowerStart.clean_stop`` refuses an active loop, so no heartbeat follows the recorded clean
stop. It records nothing when this start is not known to be in the log
(START_NOT_RECORDED): the newest entry could then be an earlier run's of this boot, and marking it
clean would hide that run's crash. An unrecorded clean stop counts this run as a crash at the next
start, the conservative answer.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol

from trader.sys.power.alive import PowerAlive, PowerAliveError, read_power_alive
from trader.sys.power.alive_loop import AliveLoop, restart_from_alive
from trader.sys.power.boot import valid_boot_id
from trader.sys.power.crash_log import CrashLog, CrashLogError, crashes_in_hour
from trader.sys.power.outage import ClockJumpError, valid_stamp
from trader.sys.power.private_record import PrivateRecordError
from trader.sys.power.restart import RESTART_UNKNOWN, RestartEvidence

_MAX_NS: Final = 2**63 - 1


class PowerStartError(RuntimeError):
    """A power start used out of its order, or a collaborator that broke its contract."""


class PowerUnknown(StrEnum):
    """Why a part of the power evidence is UNKNOWN: a closed set, one reason per failed step."""

    ALIVE_REFUSED = "ALIVE_REFUSED"
    """``alive.json`` or its directory cannot be trusted (``PowerAliveError``)."""
    ALIVE_UNREADABLE = "ALIVE_UNREADABLE"
    """Reading ``alive.json`` or its directory failed (``OSError``)."""
    CLOCK_JUMP = "CLOCK_JUMP"
    """The clocks cannot give an honest outage window (``ClockJumpError``)."""
    OUTAGE_WINDOW_REFUSED = "OUTAGE_WINDOW_REFUSED"
    """No elapsed UTC time, or less than a millisecond, since the previous heartbeat."""
    CRASH_LOG_REFUSED = "CRASH_LOG_REFUSED"
    """The stored crash log cannot be trusted, or this start breaks its order."""
    CRASH_LOG_FILE_REFUSED = "CRASH_LOG_FILE_REFUSED"
    """``crashes.json`` or its directory cannot be trusted (``PrivateRecordError``)."""
    START_NOT_RECORDED = "START_NOT_RECORDED"
    """Clean stop only: this start is not known to be in the log, so no clean stop is recorded."""


ALIVE_REASONS: Final = frozenset({PowerUnknown.ALIVE_REFUSED, PowerUnknown.ALIVE_UNREADABLE})
WINDOW_REASONS: Final = frozenset({PowerUnknown.CLOCK_JUMP, PowerUnknown.OUTAGE_WINDOW_REFUSED})
RECORD_REASONS: Final = frozenset(
    {
        PowerUnknown.CRASH_LOG_REFUSED,
        PowerUnknown.CRASH_LOG_FILE_REFUSED,
    }
)
STOP_REASONS: Final = RECORD_REASONS | {PowerUnknown.START_NOT_RECORDED}
_START_GROUPS: Final = (ALIVE_REASONS, WINDOW_REASONS, RECORD_REASONS)
_ORDER: Final = tuple(PowerUnknown)


def _stamp(value: object, name: str) -> int:
    stamp = valid_stamp(value, name)
    if stamp > _MAX_NS:
        raise ValueError(f"{name} must fit a signed 64-bit nanosecond stamp")
    return stamp


def _owner(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("owner_uid must be a non-negative native integer")
    return value


def _precision(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("precision_s must be a positive native integer")
    return value


@dataclass(frozen=True, slots=True)
class StartStamps:
    """This start: its boot id and its UTC and monotonic stamps, each read once by the caller."""

    boot_id: str
    utc_ns: int
    mono_ns: int

    def __post_init__(self) -> None:
        valid_boot_id(self.boot_id)
        _stamp(self.utc_ns, "utc_ns")
        _stamp(self.mono_ns, "mono_ns")


class AliveReader(Protocol):
    """``read_power_alive``'s shape: the record, ``None`` only when absent, every anomaly raised."""

    def __call__(self, directory: Path, *, owner_uid: int) -> PowerAlive | None: ...


@dataclass(frozen=True, slots=True)
class AliveSource:
    """Where the previous run's ``alive.json`` is read: its directory, its owner and the reader."""

    directory: Path
    owner_uid: int
    reader: AliveReader = read_power_alive

    def __post_init__(self) -> None:
        if not isinstance(self.directory, Path):
            raise TypeError("directory must be a Path")
        _owner(self.owner_uid)
        if not callable(self.reader):
            raise TypeError("reader must be callable")

    def read(self) -> PowerAlive | None:
        """The previous run's record, or ``None`` when there is none; every anomaly raises."""
        record = self.reader(self.directory, owner_uid=self.owner_uid)
        if record is not None and type(record) is not PowerAlive:
            raise TypeError("the alive reader returns a native PowerAlive or None")
        return record


class StartRecorder(Protocol):
    """``CrashLogRecorder``'s shape: each call returns the log it stored."""

    def record_start(
        self,
        *,
        boot_id: str,
        start_utc_ns: int,
        start_mono_ns: int,
        alive_boot_id: str | None,
        alive_mono_ns: int | None,
    ) -> CrashLog: ...

    def record_clean_stop(self, *, boot_id: str) -> CrashLog: ...


class StopRequest(Protocol):
    """``AliveLoop.stop``'s shape: a permanent stop request that never raises."""

    def stop(self) -> None: ...


def _start_reasons(value: object) -> frozenset[PowerUnknown]:
    if type(value) is not tuple or any(type(item) is not PowerUnknown for item in value):
        raise TypeError("unknown must be a tuple of native PowerUnknown reasons")
    reasons = frozenset(value)
    if value != tuple(item for item in _ORDER if item in reasons):
        raise ValueError("unknown reasons are distinct and in their enum order")
    if PowerUnknown.START_NOT_RECORDED in reasons:
        raise ValueError("START_NOT_RECORDED is a clean-stop reason only")
    if any(len(reasons & group) > 1 for group in _START_GROUPS):
        raise ValueError("each step gives at most one reason")
    if reasons & ALIVE_REASONS and reasons & WINDOW_REASONS:
        raise ValueError("a refused alive read leaves no window to refuse")
    return reasons


@dataclass(frozen=True, slots=True)
class PowerStartEvidence:
    """What one start learned: its restart evidence and its crash count, or why each is UNKNOWN.

    ``restart`` is ``RESTART_UNKNOWN`` when there was no previous record (no reason: absence is
    explicit UNKNOWN), when the read was refused (an ALIVE reason) or when the window was refused
    (a WINDOW reason). ``crashes_in_hour`` is ``None`` exactly when this start could not be
    recorded (a RECORD reason), never zero crashes. These are diagnostic facts, not a resume gate.
    ``unknown`` lists the
    reasons in their enum order, at most one per step.
    """

    restart: RestartEvidence
    crashes_in_hour: int | None
    unknown: tuple[PowerUnknown, ...]

    def __post_init__(self) -> None:
        if type(self.restart) is not RestartEvidence:
            raise TypeError("restart must be native RestartEvidence")
        reasons = _start_reasons(self.unknown)
        if reasons - RECORD_REASONS and self.restart.known:
            raise ValueError("a refused alive read or window leaves the restart UNKNOWN")
        if reasons & RECORD_REASONS:
            if self.crashes_in_hour is not None:
                raise ValueError("an unrecorded start has no crash count, never zero")
        elif type(self.crashes_in_hour) is not int or self.crashes_in_hour < 0:
            raise ValueError("a recorded start carries its non-negative native crash count")

    @property
    def start_recorded(self) -> bool:
        """Whether this start is known to be in the stored crash log."""
        return not frozenset(self.unknown) & RECORD_REASONS


@dataclass(frozen=True, slots=True)
class CleanStop:
    """Whether this run's clean stop is recorded; ``unknown`` says why when it is not."""

    unknown: PowerUnknown | None

    def __post_init__(self) -> None:
        if self.unknown is None:
            return
        if type(self.unknown) is not PowerUnknown or self.unknown not in STOP_REASONS:
            raise ValueError("a clean stop is recorded, or unknown for a clean-stop reason")

    @property
    def recorded(self) -> bool:
        return self.unknown is None


def _record_failure(error: CrashLogError | PrivateRecordError) -> PowerUnknown:
    if isinstance(error, CrashLogError):
        return PowerUnknown.CRASH_LOG_REFUSED
    return PowerUnknown.CRASH_LOG_FILE_REFUSED


def _read_previous(alive: AliveSource) -> tuple[PowerAlive | None, PowerUnknown | None]:
    """Step 1: the previous run's record, or no record and why it was refused."""
    try:
        previous = alive.read()
    except PowerAliveError:
        return None, PowerUnknown.ALIVE_REFUSED
    except OSError:
        return None, PowerUnknown.ALIVE_UNREADABLE
    return previous, None


def _classify(
    previous: PowerAlive | None, start: StartStamps, precision_s: int
) -> tuple[RestartEvidence, PowerUnknown | None]:
    """Step 2: the restart evidence, or UNKNOWN and why its window was refused."""
    try:
        restart = restart_from_alive(
            previous,
            current_boot_id=start.boot_id,
            now_utc_ns=start.utc_ns,
            now_mono_ns=start.mono_ns,
            precision_s=precision_s,
        )
    except ClockJumpError:
        return RESTART_UNKNOWN, PowerUnknown.CLOCK_JUMP
    except ValueError:
        return RESTART_UNKNOWN, PowerUnknown.OUTAGE_WINDOW_REFUSED
    return restart, None


def _check_started(log: object, start: StartStamps) -> CrashLog:
    if type(log) is not CrashLog:
        raise PowerStartError("the crash recorder returns a native CrashLog")
    newest = log.entries[-1]
    stored = (newest.boot_id, newest.start_utc_ns, newest.start_mono_ns, newest.clean_stop)
    if stored != (start.boot_id, start.utc_ns, start.mono_ns, False):
        raise PowerStartError("the crash recorder's newest start is not this start")
    return log


def _record(
    recorder: StartRecorder, start: StartStamps, previous: PowerAlive | None
) -> tuple[CrashLog | None, PowerUnknown | None]:
    """Step 3: this start recorded with the record read in step 1 as its credit, or why not."""
    try:
        log = recorder.record_start(
            boot_id=start.boot_id,
            start_utc_ns=start.utc_ns,
            start_mono_ns=start.mono_ns,
            alive_boot_id=None if previous is None else previous.boot_id,
            alive_mono_ns=None if previous is None else previous.ts_mono_ns,
        )
    except (CrashLogError, PrivateRecordError) as error:
        return None, _record_failure(error)
    return _check_started(log, start), None


def _reasons(*reasons: PowerUnknown | None) -> tuple[PowerUnknown, ...]:
    return tuple(reason for reason in reasons if reason is not None)


def power_start(
    *, alive: AliveSource, recorder: StartRecorder, start: StartStamps, precision_s: int
) -> PowerStartEvidence:
    """Read, classify, record, count: one Core start, before any heartbeat of its run.

    Every step runs, in this order, whatever an earlier one refused (module docstring); a
    refusal is a typed UNKNOWN reason, never an invented outage, never zero crashes.
    """
    if type(alive) is not AliveSource:
        raise TypeError("alive must be a native AliveSource")
    if type(start) is not StartStamps:
        raise TypeError("start must be native StartStamps")
    precision = _precision(precision_s)
    if not callable(getattr(recorder, "record_start", None)):
        raise TypeError("recorder must record starts")
    previous, alive_reason = _read_previous(alive)
    restart, window_reason = _classify(previous, start, precision)
    log, record_reason = _record(recorder, start, previous)
    reasons = _reasons(alive_reason, window_reason, record_reason)
    if log is None:
        return PowerStartEvidence(restart=restart, crashes_in_hour=None, unknown=reasons)
    count = crashes_in_hour(
        log, boot_id=start.boot_id, now_utc_ns=start.utc_ns, now_mono_ns=start.mono_ns
    )
    return PowerStartEvidence(restart=restart, crashes_in_hour=count, unknown=reasons)


def _request_stop(loop: StopRequest | None) -> None:
    if loop is not None:
        loop.stop()


def _check_stopped(log: object, boot_id: str) -> None:
    if type(log) is not CrashLog:
        raise PowerStartError("the crash recorder returns a native CrashLog")
    newest = log.entries[-1]
    if newest.boot_id != boot_id or not newest.clean_stop:
        raise PowerStartError("the crash recorder's newest start did not stop cleanly")


def _record_clean_stop(
    recorder: StartRecorder, *, boot_id: str, evidence: PowerStartEvidence
) -> CleanStop:
    if not evidence.start_recorded:
        return CleanStop(unknown=PowerUnknown.START_NOT_RECORDED)
    try:
        log = recorder.record_clean_stop(boot_id=boot_id)
    except (CrashLogError, PrivateRecordError) as error:
        return CleanStop(unknown=_record_failure(error))
    _check_stopped(log, boot_id)
    return CleanStop(unknown=None)


def power_clean_stop(
    *,
    loop: StopRequest | None,
    recorder: StartRecorder,
    boot_id: str,
    evidence: PowerStartEvidence,
) -> CleanStop:
    """Stop the run's alive loop first, then record its clean stop; never for an unrecorded start.

    ``loop`` is ``None`` when the run never built one. A refused clean-stop record is a typed
    UNKNOWN reason: the next start then counts this run as a crash, the conservative answer.
    """
    boot = valid_boot_id(boot_id)
    if type(evidence) is not PowerStartEvidence:
        raise TypeError("evidence must be native PowerStartEvidence")
    if not callable(getattr(recorder, "record_clean_stop", None)):
        raise TypeError("recorder must record clean stops")
    if loop is not None and not callable(getattr(loop, "stop", None)):
        raise TypeError("loop must take a stop request")
    _request_stop(loop)
    return _record_clean_stop(recorder, boot_id=boot, evidence=evidence)


@dataclass(frozen=True, slots=True)
class PowerClock:
    """ONE injected clock pair: host UTC, and the monotonic source of the crash log and the loop.

    The monotonic source must be CLOCK_BOOTTIME (module docstring: that source is OPEN).
    """

    utc_ns: Callable[[], int]
    mono_ns: Callable[[], int]

    def __post_init__(self) -> None:
        readings: tuple[object, ...] = (self.utc_ns, self.mono_ns)
        for reading in readings:
            if not callable(reading):
                raise TypeError("the clock pair is two callables")


class PowerStart:
    """One Core start: ``begin`` once, then at most one alive loop, then one clean stop.

    ``alive_loop`` refuses before ``begin`` returned, so no heartbeat of this run can exist when
    step 1 reads the previous run's record. A ``begin`` that raised spends the object: it never
    begins again and builds no loop, so one start is never recorded twice.
    """

    def __init__(
        self,
        *,
        alive: AliveSource,
        recorder: StartRecorder,
        boot_id: str,
        clock: PowerClock,
        precision_s: int,
    ) -> None:
        if type(alive) is not AliveSource:
            raise TypeError("alive must be a native AliveSource")
        if type(clock) is not PowerClock:
            raise TypeError("clock must be a native PowerClock")
        for name in ("record_start", "record_clean_stop"):
            if not callable(getattr(recorder, name, None)):
                raise TypeError(f"recorder must provide {name}")
        self._alive = alive
        self._recorder = recorder
        self._boot_id = valid_boot_id(boot_id)
        self._clock = clock
        self._precision_s = _precision(precision_s)
        self._begun = False
        self._evidence: PowerStartEvidence | None = None
        self._loop: AliveLoop | None = None
        self._stopped = False

    @property
    def evidence(self) -> PowerStartEvidence | None:
        """This start's evidence once ``begin`` returned, else ``None``."""
        return self._evidence

    def begin(self, *, start: StartStamps | None = None) -> PowerStartEvidence:
        """Use the captured start, or read it once from the same injected clock pair."""
        if self._begun:
            raise PowerStartError("a power start begins once")
        self._begun = True
        if start is None:
            start = StartStamps(
                boot_id=self._boot_id, utc_ns=self._clock.utc_ns(), mono_ns=self._clock.mono_ns()
            )
        if start.boot_id != self._boot_id:
            raise PowerStartError("captured power start belongs to a different boot")
        evidence = power_start(
            alive=self._alive,
            recorder=self._recorder,
            start=start,
            precision_s=self._precision_s,
        )
        self._evidence = evidence
        return evidence

    def alive_loop(
        self,
        *,
        write: Callable[[PowerAlive], None],
        sleep: Callable[[int], Awaitable[None]],
    ) -> AliveLoop:
        """The run's one heartbeat loop, on the start's clock pair, only after ``begin``."""
        if self._evidence is None:
            raise PowerStartError("the alive loop is built only from a completed start")
        if self._stopped:
            raise PowerStartError("a stopped start builds no alive loop")
        if self._loop is not None:
            raise PowerStartError("a power start builds one alive loop")
        loop = AliveLoop(
            write=write,
            boot_id=self._boot_id,
            utc_ns=self._clock.utc_ns,
            mono_ns=self._clock.mono_ns,
            sleep=sleep,
            interval_s=self._precision_s,
        )
        self._loop = loop
        return loop

    def clean_stop(self) -> CleanStop:
        """Stop the loop first, then record the clean stop of this start (``power_clean_stop``)."""
        if self._evidence is None:
            raise PowerStartError("a clean stop needs a completed start")
        if self._stopped:
            raise PowerStartError("a power start stops once")
        if self._loop is not None and self._loop.running:
            raise PowerStartError("an active alive loop needs aclean_stop and its join")
        self._stopped = True
        if self._loop is not None:
            self._loop.check_stopped()
        return power_clean_stop(
            loop=self._loop,
            recorder=self._recorder,
            boot_id=self._boot_id,
            evidence=self._evidence,
        )

    async def aclean_stop(self) -> CleanStop:
        """Stop and join the loop before the clean record; loop failures remain visible."""
        if self._evidence is None:
            raise PowerStartError("a clean stop needs a completed start")
        if self._stopped:
            raise PowerStartError("a power start stops once")
        self._stopped = True
        if self._loop is not None:
            self._loop.stop()
            await self._loop.wait_stopped()
        return power_clean_stop(
            loop=None,
            recorder=self._recorder,
            boot_id=self._boot_id,
            evidence=self._evidence,
        )
