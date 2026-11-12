"""FN25 crash-loop evidence: the last starts of the Core and whether each run stopped cleanly.

``crashes.json`` lives in a persistent data directory and is written only through the atomic
private-record writer. It holds the last ``MAX_CRASH_ENTRIES`` starts in append order, each
``{boot_id, start_utc_ns, start_mono_ns, clean_stop}``, and ``truncated``: whether a start was
ever dropped. A start whose predecessor run did not stop cleanly is a crash; ``crashes_in_hour``
counts them within the last hour and feeds ``ResumeFacts.crashes_in_hour`` (PLAN.md FN25: more
than ``CRASH_LOOP_LIMIT`` crashes in one hour is ENGINE_FAULT, HUMAN-only).

Ordering. Append order is the log order. A boot id never returns once a later boot has started,
and within one boot the start UTC and monotonic stamps strictly increase: a backward UTC step
inside one boot is a clock jump and is refused with ``CrashLogError``, until the next boot or
until real time passes the earlier stamp. UTC stamps of different boots are never compared, so
one start stamped under a clock that ran ahead (bad RTC or NTP after a power cut) never refuses
the starts of later boots: they are appended after it, and no acknowledged start is dropped for
it. A start of a boot not yet in the log is therefore always accepted.

Counting. The newest entry's boot is the current boot (the caller records its start before it
counts). Its newest stamp more than ``FUTURE_TOLERANCE_NS`` past the caller's ``now`` is refused
with ``CrashLogError``. A stamp of an older boot that lies ahead of ``now`` has an unknown true
time and counts as within the hour, so a clock that ran ahead never lowers the count. Every
refusal is a blocked resume for the caller, never zero crashes.

Truncation. Past ``MAX_CRASH_ENTRIES`` the oldest start is dropped and ``truncated`` becomes true
for good. The oldest start of a truncated log counts as a crash when it falls in the hour, since
its predecessor is unknown; the first start of a log never truncated has no predecessor and is
not a crash.

Nothing here reads a clock or a setting: every stamp and ``now`` is supplied by the caller.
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
CRASH_LOG_VERSION: Final = 2
"""Version 2 adds ``truncated`` and orders UTC stamps only within one boot."""
MAX_CRASH_ENTRIES: Final = 64
"""Engineering bound: well above CRASH_LOOP_LIMIT + 1, so a crash loop is always visible."""
MAX_CRASH_LOG_BYTES: Final = 16 * 1024
"""Engineering bound: one canonical entry is about 120 bytes, 64 entries about 8 KiB."""
HOUR_NS: Final = 3600 * 1_000_000_000
FUTURE_TOLERANCE_NS: Final = 5 * 1_000_000_000
"""Engineering bound on a current-boot stamp ahead of ``now``; beyond it the count is refused."""
CRASH_RECORD: Final = RecordSpec(name=CRASHES_JSON_NAME, max_bytes=MAX_CRASH_LOG_BYTES)

_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_MODEL: Final = ConfigDict(
    frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
)


class CrashLogError(ValueError):
    """The crash log cannot be trusted: a blocked resume, never zero crashes."""


class CrashEntry(BaseModel):
    """One start of the Core and whether that run later stopped cleanly."""

    model_config = _MODEL

    boot_id: str
    start_utc_ns: _Nat
    start_mono_ns: _Nat
    clean_stop: bool

    @field_validator("boot_id", mode="before")
    @classmethod
    def _boot_id(cls, value: object) -> object:
        return valid_boot_id(value)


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
            raise ValueError("version must be native integer two")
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


def append_start(
    log: CrashLog | None, *, boot_id: str, start_utc_ns: int, start_mono_ns: int
) -> CrashLog:
    """The log with one more start; past ``MAX_CRASH_ENTRIES`` the oldest is dropped for good."""
    current = _log_or_none(log)
    entry = CrashEntry(
        boot_id=boot_id, start_utc_ns=start_utc_ns, start_mono_ns=start_mono_ns, clean_stop=False
    )
    if current is None:
        kept: tuple[CrashEntry, ...] = ()
        dropped = False
    else:
        dropped = len(current.entries) == MAX_CRASH_ENTRIES
        kept = current.entries[1:] if dropped else current.entries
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


def crashes_in_hour(log: CrashLog | None, now_utc_ns: int) -> int:
    """Starts within 3600 s of ``now`` whose predecessor run did not stop cleanly.

    Call it after the current start is recorded: the newest entry's boot is the current boot.
    Raises ``CrashLogError`` when that boot's newest stamp lies beyond the future tolerance;
    never returns zero for it. A stamp of an older boot ahead of ``now`` counts as in the hour.
    """
    current = _log_or_none(log)
    if type(now_utc_ns) is not int or now_utc_ns < 0:
        raise ValueError("now_utc_ns must be a non-negative native integer")
    if current is None:
        return 0
    entries = current.entries
    if entries[-1].start_utc_ns > now_utc_ns + FUTURE_TOLERANCE_NS:
        raise CrashLogError("a start stamp lies beyond the future tolerance")
    count = 0
    for index, entry in enumerate(entries):
        if now_utc_ns - entry.start_utc_ns > HOUR_NS:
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

    def record_start(self, *, boot_id: str, start_utc_ns: int, start_mono_ns: int) -> CrashLog:
        """Append this start durably and return the log as stored."""
        log = append_start(
            self._stored(), boot_id=boot_id, start_utc_ns=start_utc_ns, start_mono_ns=start_mono_ns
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
