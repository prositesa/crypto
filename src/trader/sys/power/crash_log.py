"""FN25 crash-loop evidence: the last starts of the Core and whether each run stopped cleanly.

``crashes.json`` lives in a persistent data directory and is written only through the atomic
private-record writer. It holds the last ``MAX_CRASH_ENTRIES`` starts in append order, each
``{boot_id, start_utc_ns, start_mono_ns, clean_stop, last_alive_mono_ns}``, and ``truncated``:
whether a start was ever dropped. A start whose predecessor run did not stop cleanly is a crash;
``crashes_in_hour`` counts them within the last hour and feeds ``ResumeFacts.crashes_in_hour``
(PLAN.md FN25: more than ``CRASH_LOOP_LIMIT`` crashes in one hour is ENGINE_FAULT, HUMAN-only).

Clocks. Nothing here reads a clock or a setting: the caller supplies every stamp. UTC stamps come
from the host UTC clock. Every monotonic stamp, ``start_mono_ns``, ``now_mono_ns`` and the FN24
heartbeat's ``ts_mono_ns``, comes from ONE clock, CLOCK_BOOTTIME, never a mix: it restarts with
each boot, is never stepped and runs while the host is suspended, so a distance between two of
its readings in one boot is the real time between them up to its slew. Its readings are compared
only within one boot. NTP slews its frequency by at most the kernel's MAXFREQ, ``SLEW_PPM``, so it
can run that much faster than real time: every monotonic distance is scaled down by ``SLEW_PPM``
and rounded down before it is compared with the hour, and a crash at the hour boundary is never
dropped. A time daemon that slews faster through the kernel tick (adjtimex ADJ_TICK) is outside
this bound.

Ordering. Append order is the log order. A boot id never returns once a later boot has started,
and within one boot the start UTC and monotonic stamps strictly increase: a backward UTC step
inside one boot is a clock jump and is refused with ``CrashLogError``, until the next boot or
until real time passes the earlier stamp. UTC stamps of different boots are never compared, so
one start stamped under a clock that ran ahead (bad RTC or NTP after a power cut) never refuses
the starts of later boots: they are appended after it, and no acknowledged start is dropped for
it. A start of a boot not yet in the log is therefore always accepted.

Heartbeat credit (version 3). Each start takes the FN24 heartbeat the caller read from
``alive.json`` before it (its boot id and ``ts_mono_ns``), or none. Only a heartbeat of the boot of
the newest entry before this start, stamped at or after that entry's start, counts. Any other is
ignored, stores nothing and never refuses the start. One of another boot proves nothing about the
newest start. One of that boot stamped before that entry's start is an earlier run's:
``alive.json`` changes only with a heartbeat, and the FN24 loop writes its first one only once it
runs, so the record still holds an earlier run's heartbeat whenever the newest run was killed,
crashed or lost power between its recorded start and its first heartbeat, a window no start order
closes. Such a heartbeat proves only that the boot ran up to a point before its last start, which
that start's own stamp already proves, so ignoring it is the conservative answer; refusing it would
block the first start after such a power cut and every start of a crash loop that dies before its
first heartbeat. When this start opens a new boot, a counted heartbeat proves the older boot ran at
least ``last_alive_mono_ns - start_mono_ns`` after its last start, both read on that boot's clock.
The credit is stored on the older boot's entry, its last start, as ``last_alive_mono_ns``, not on
the new entry: there it sits beside the start stamp of the same clock, so the entry alone checks
that it is never below its start (``append_start`` only stores one that is not), and it stays valid
when the entries before it are dropped. Within one boot nothing is stored, since the monotonic
distance between its starts already ages them. Only the last start of a boot that a later boot
followed carries a heartbeat; the newest start never does.

Counting. ``crashes_in_hour`` takes the current boot id, ``now_utc_ns`` and ``now_mono_ns``, read
right after the current start is recorded. The newest entry must be that start: no start, or a
newest start of another boot, is refused, and so are ``now_mono_ns`` before its monotonic stamp and
its UTC stamp more than ``FUTURE_TOLERANCE_NS`` past ``now_utc_ns``. Every refusal is a blocked
resume for the caller, never zero crashes. Every start is aged by the least age the log proves,
all of it monotonic time of one boot at a time, never a UTC stamp:

- a start of the current boot is ``now_mono_ns`` minus its monotonic stamp old;
- the last start of an older boot is at least as old as the first start of the boot after it,
  plus the run time its heartbeat proves (none without a counted heartbeat);
- an earlier start of an older boot is older than that boot's last start by their monotonic
  distance.

A start counts when its least age is within the hour. The least age is never more than the true
age, so the count never falls below the true count, whatever error a UTC stamp carries and however
the UTC clock steps between the newest start and ``now``. The price is the time no heartbeat
proves, plus the slew margin: the time from an older boot's last heartbeat to the next boot's
first start (the rest of that boot's run, at most one heartbeat interval, the outage and the
next boot up to its Core start) is never credited, so a crash keeps counting for that much
longer than an hour. An older boot without a counted heartbeat (none, or only an earlier run's) is
credited nothing after its last start, and that chains across boots: when no boot left a counted
heartbeat, the last start of every older boot is proven only as old as the current boot's first
start, so twelve single-start boots that all ended uncleanly count 11 crashes at the twelfth start
however far apart they were, until that start is more than an hour old by the current boot's clock.

Truncation. Past ``MAX_CRASH_ENTRIES`` the oldest start is dropped and ``truncated`` becomes true
for good. The oldest start of a truncated log counts as a crash when it falls in the hour, since
its predecessor is unknown; the first start of a log never truncated has no predecessor and is
not a crash.
"""

from pathlib import Path
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from trader.sys.power.boot import valid_boot_id
from trader.sys.power.private_record import (
    PrivateRecordWriter,
    RecordSpec,
    read_private_record,
)
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

CRASHES_JSON_NAME: Final = "crashes.json"
CRASH_LOG_VERSION: Final = 3
"""Version 3 adds ``last_alive_mono_ns``; versions 2 and 3 were never released, so no migration."""
MAX_CRASH_ENTRIES: Final = 64
"""Engineering bound: well above CRASH_LOOP_LIMIT + 1, so a crash loop is always visible."""
MAX_CRASH_LOG_BYTES: Final = 16 * 1024
"""Engineering bound: one canonical entry is at most 181 bytes, 64 entries under 12 KiB."""
HOUR_NS: Final = 3600 * 1_000_000_000
FUTURE_TOLERANCE_NS: Final = 5 * 1_000_000_000
"""Engineering bound on a current-boot stamp ahead of ``now``; beyond it the count is refused."""
SLEW_PPM: Final = 500
"""The kernel's MAXFREQ: NTP runs CLOCK_BOOTTIME at most this many ppm faster than real time."""
CRASH_RECORD: Final = RecordSpec(name=CRASHES_JSON_NAME, max_bytes=MAX_CRASH_LOG_BYTES)

_PPM: Final = 1_000_000
_MAX_NS: Final = 2**63 - 1
_Nat = Annotated[int, Field(strict=True, ge=0, le=_MAX_NS)]
_MODEL: Final = ConfigDict(
    frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
)


class CrashLogError(ValueError):
    """The crash log cannot be trusted: a blocked resume, never zero crashes."""


class CrashEntry(BaseModel):
    """One start of the Core, whether that run later stopped cleanly, and its boot's heartbeat."""

    model_config = _MODEL

    boot_id: str
    start_utc_ns: _Nat
    start_mono_ns: _Nat
    clean_stop: bool
    last_alive_mono_ns: _Nat | None
    """The last heartbeat of this boot, proven when the next boot started; ``None`` otherwise."""

    @field_validator("boot_id", mode="before")
    @classmethod
    def _boot_id(cls, value: object) -> object:
        return valid_boot_id(value)

    @model_validator(mode="after")
    def _alive_after_start(self) -> "CrashEntry":
        if self.last_alive_mono_ns is not None and self.last_alive_mono_ns < self.start_mono_ns:
            raise ValueError("a boot's heartbeat never lies before its last start")
        return self


class CrashLog(BaseModel):
    """The last starts in append order; whether an older start was ever dropped."""

    model_config = _MODEL

    v: int
    truncated: bool
    entries: tuple[CrashEntry, ...] = Field(min_length=1, max_length=MAX_CRASH_ENTRIES)

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != CRASH_LOG_VERSION:
            raise ValueError("version must be native integer three")
        return value

    @field_validator("entries", mode="before")
    @classmethod
    def _array(cls, value: object) -> object:
        """A decoded JSON array is the tuple it encodes; nothing else is converted."""
        return tuple(value) if type(value) is list else value

    @model_validator(mode="after")
    def _ordered(self) -> "CrashLog":
        if self.truncated and len(self.entries) != MAX_CRASH_ENTRIES:
            raise ValueError("a truncated log holds exactly MAX_CRASH_ENTRIES starts")
        if self.entries[-1].last_alive_mono_ns is not None:
            raise ValueError("the newest start carries no heartbeat")
        ended: set[str] = set()
        for earlier, later in zip(self.entries, self.entries[1:], strict=False):
            if later.boot_id != earlier.boot_id:
                ended.add(earlier.boot_id)
                if later.boot_id in ended:
                    raise ValueError("a boot id never returns once a later boot has started")
                continue
            if later.start_utc_ns <= earlier.start_utc_ns:
                raise ValueError("start UTC stamps of one boot must strictly increase")
            if later.start_mono_ns <= earlier.start_mono_ns:
                raise ValueError("start monotonic stamps of one boot must strictly increase")
            if earlier.last_alive_mono_ns is not None:
                raise ValueError("only the last start of a boot carries its heartbeat")
        return self

    def to_bytes(self) -> bytes:
        """The one canonical JSON byte form of this log."""
        return canonical_bytes(self.model_dump())


def decode_crash_log(payload: bytes) -> CrashLog:
    """Parse exactly the canonical bytes of one log; anything else is refused."""
    if type(payload) is not bytes:
        raise TypeError("payload must be native bytes")
    try:
        log = CrashLog.model_validate(loads_strict(payload))
    except (CanonicalJsonError, ValidationError) as error:
        raise CrashLogError("crash log is not one strict ordered versioned log") from error
    if log.to_bytes() != payload:
        raise CrashLogError("crash log is not canonical JSON")
    return log


def _log_or_none(log: object) -> CrashLog | None:
    if log is not None and type(log) is not CrashLog:
        raise TypeError("log must be a native CrashLog or None")
    return log


def _ns(value: object, name: str) -> int:
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise ValueError(f"{name} must be a non-negative native integer")
    return value


def _heartbeat(boot_id: object, mono_ns: object) -> tuple[str, int] | None:
    """The heartbeat read before a start as (boot id, monotonic stamp); both parts or neither."""
    if boot_id is None and mono_ns is None:
        return None
    return valid_boot_id(boot_id), _ns(mono_ns, "alive_mono_ns")


def _credited(
    entries: tuple[CrashEntry, ...], boot_id: str, heartbeat: tuple[str, int] | None
) -> tuple[CrashEntry, ...]:
    """The entries with their newest start credited with its boot's heartbeat at a boot change.

    A heartbeat of another boot, or of the newest start's boot stamped before that start (an
    earlier run's, left in ``alive.json`` when the newest run ended before its first heartbeat),
    proves nothing about the newest start: the entries come back unchanged, never refused.
    """
    if heartbeat is None:
        return entries
    previous = entries[-1]
    alive_boot, alive_mono = heartbeat
    if alive_boot != previous.boot_id:
        return entries
    if alive_mono < previous.start_mono_ns:
        return entries
    if boot_id == previous.boot_id:
        return entries
    return (*entries[:-1], previous.model_copy(update={"last_alive_mono_ns": alive_mono}))


def append_start(
    log: CrashLog | None,
    *,
    boot_id: str,
    start_utc_ns: int,
    start_mono_ns: int,
    alive_boot_id: str | None,
    alive_mono_ns: int | None,
) -> CrashLog:
    """The log with one more start; past ``MAX_CRASH_ENTRIES`` the oldest is dropped for good.

    ``alive_boot_id`` and ``alive_mono_ns`` are the boot id and ``ts_mono_ns`` of the FN24
    heartbeat the caller read from ``alive.json`` before this start, or both ``None`` when there
    is no such record. A heartbeat of the newest entry's boot stamped at or after that entry's
    start is credited to it when this start opens a new boot. Any other heartbeat, an earlier
    run's included, stores nothing and never refuses the start (module docstring).
    """
    current = _log_or_none(log)
    heartbeat = _heartbeat(alive_boot_id, alive_mono_ns)
    entry = CrashEntry(
        boot_id=boot_id,
        start_utc_ns=start_utc_ns,
        start_mono_ns=start_mono_ns,
        clean_stop=False,
        last_alive_mono_ns=None,
    )
    if current is None:
        kept: tuple[CrashEntry, ...] = ()
        dropped = False
    else:
        dropped = len(current.entries) == MAX_CRASH_ENTRIES
        credited = _credited(current.entries, entry.boot_id, heartbeat)
        kept = credited[1:] if dropped else credited
    try:
        return CrashLog(v=CRASH_LOG_VERSION, truncated=dropped, entries=(*kept, entry))
    except ValidationError as error:
        raise CrashLogError("the new start breaks the log order") from error


def mark_clean_stop(log: CrashLog | None, *, boot_id: str) -> CrashLog:
    """The log with its newest start, of this same boot, marked as stopped cleanly."""
    current = _log_or_none(log)
    boot = valid_boot_id(boot_id)
    if current is None:
        raise CrashLogError("a clean stop needs a recorded start")
    newest = current.entries[-1]
    if newest.boot_id != boot:
        raise CrashLogError("the newest start belongs to another boot")
    if newest.clean_stop:
        raise CrashLogError("the newest start already stopped cleanly")
    stopped = newest.model_copy(update={"clean_stop": True})
    return CrashLog(
        v=CRASH_LOG_VERSION, truncated=current.truncated, entries=(*current.entries[:-1], stopped)
    )


def _proven(distance_ns: int) -> int:
    """The least real time a monotonic distance proves: scaled down by the slew, rounded down."""
    return distance_ns * (_PPM - SLEW_PPM) // _PPM


def _least_ages(entries: tuple[CrashEntry, ...], now_mono_ns: int) -> list[int]:
    """The least age of each start before ``now`` that the log proves, in nanoseconds.

    Walking back, each start is aged by its monotonic distance from the reference of its boot,
    scaled down by the slew: ``now`` for the current boot. An older boot's reference is its
    heartbeat, or its last start without one, and its starts are older still by the age of the
    first start of the boot after it.
    """
    later = entries[-1]
    base = 0
    reference = now_mono_ns
    ages: list[int] = []
    for entry in reversed(entries):
        if entry.boot_id != later.boot_id:
            base = ages[-1]
            reference = entry.start_mono_ns
            if entry.last_alive_mono_ns is not None:
                reference = entry.last_alive_mono_ns
        ages.append(base + _proven(reference - entry.start_mono_ns))
        later = entry
    ages.reverse()
    return ages


def crashes_in_hour(
    log: CrashLog | None, *, boot_id: str, now_utc_ns: int, now_mono_ns: int
) -> int:
    """Starts at most an hour old whose predecessor run did not stop cleanly.

    Call it right after the current start is recorded, with the current boot id and ``now`` read
    from the same clocks as the start stamps. Raises ``CrashLogError`` when no start is recorded,
    when the newest start is not of the current boot, when ``now_mono_ns`` lies before that start,
    or when its UTC stamp lies beyond the future tolerance; never returns zero for them. Each start
    is aged by its least proven age (module docstring), so the count never falls below the true
    count, whatever clock error a UTC stamp carries.
    """
    current = _log_or_none(log)
    boot = valid_boot_id(boot_id)
    _ns(now_utc_ns, "now_utc_ns")
    _ns(now_mono_ns, "now_mono_ns")
    if current is None:
        raise CrashLogError("the current boot's start is not recorded")
    entries = current.entries
    newest = entries[-1]
    if newest.boot_id != boot:
        raise CrashLogError("the newest start is not of the current boot")
    if now_mono_ns < newest.start_mono_ns:
        raise CrashLogError("now lies before the newest start in monotonic time")
    if newest.start_utc_ns > now_utc_ns + FUTURE_TOLERANCE_NS:
        raise CrashLogError("a start stamp lies beyond the future tolerance")
    ages = _least_ages(entries, now_mono_ns)
    count = 0
    for index, age in enumerate(ages):
        if age > HOUR_NS:
            continue
        crashed = current.truncated if index == 0 else not entries[index - 1].clean_stop
        count += crashed
    return count


def read_crash_log(directory: Path, *, owner_uid: int) -> CrashLog | None:
    """Read the stored log, or ``None`` only when it is absent; every anomaly raises."""
    payload = read_private_record(directory, CRASH_RECORD, owner_uid=owner_uid)
    return None if payload is None else decode_crash_log(payload)


class CrashLogRecorder:
    """The one writer of ``crashes.json`` in one held private directory."""

    def __init__(self, directory: Path) -> None:
        self._writer = PrivateRecordWriter(directory, CRASH_RECORD)

    def _stored(self) -> CrashLog | None:
        payload = self._writer.read()
        return None if payload is None else decode_crash_log(payload)

    def record_start(
        self,
        *,
        boot_id: str,
        start_utc_ns: int,
        start_mono_ns: int,
        alive_boot_id: str | None,
        alive_mono_ns: int | None,
    ) -> CrashLog:
        """Append this start, with the heartbeat read before it, durably; return the stored log."""
        log = append_start(
            self._stored(),
            boot_id=boot_id,
            start_utc_ns=start_utc_ns,
            start_mono_ns=start_mono_ns,
            alive_boot_id=alive_boot_id,
            alive_mono_ns=alive_mono_ns,
        )
        self._writer.write(log.to_bytes())
        return log

    def record_clean_stop(self, *, boot_id: str) -> CrashLog:
        """Mark the newest start of this boot as stopped cleanly, durably."""
        log = mark_clean_stop(self._stored(), boot_id=boot_id)
        self._writer.write(log.to_bytes())
        return log

    def close(self) -> None:
        self._writer.close()
