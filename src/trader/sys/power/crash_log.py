"""FN25 crash-loop evidence: the last starts of the Core and whether each run stopped cleanly.

``crashes.json`` lives in a persistent data directory and is written only through the atomic
private-record writer. It holds the last ``MAX_CRASH_ENTRIES`` starts, oldest first, each
``{boot_id, start_utc_ns, start_mono_ns, clean_stop}``. A start whose predecessor run did not stop
cleanly is a crash; ``crashes_in_hour`` counts them within the last hour and feeds
``ResumeFacts.crashes_in_hour`` (PLAN.md FN25: more than ``CRASH_LOOP_LIMIT`` crashes in one hour
is ENGINE_FAULT, HUMAN-only).

Ordering: start UTC stamps strictly increase along the log, and within one boot so do the
monotonic stamps. A log that breaks this, or a UTC stamp more than ``FUTURE_TOLERANCE_NS`` past
the caller's ``now``, is refused with ``CrashLogError``. The caller treats that refusal as a
blocked resume and never as zero crashes.

When the log is full, the predecessor of its oldest entry was dropped and is unknown, so that
entry counts as a crash when it falls in the hour: unknown evidence never lowers the count.

Nothing here reads a clock or a setting: every stamp and ``now`` is supplied by the caller.
"""

import re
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
CRASH_LOG_VERSION: Final = 1
MAX_CRASH_ENTRIES: Final = 64
"""Engineering bound: well above CRASH_LOOP_LIMIT + 1, so a crash loop is always visible."""
MAX_CRASH_LOG_BYTES: Final = 16 * 1024
"""Engineering bound: one canonical entry is about 120 bytes, 64 entries about 8 KiB."""
HOUR_NS: Final = 3600 * 1_000_000_000
FUTURE_TOLERANCE_NS: Final = 5 * 1_000_000_000
"""Engineering bound on a stamp ahead of ``now``; beyond it the log is refused, never zero."""
CRASH_RECORD: Final = RecordSpec(
    name=CRASHES_JSON_NAME,
    temp_pattern=re.compile(r"\.crashes\.json\.[0-9]+\.[0-9]+"),
    max_bytes=MAX_CRASH_LOG_BYTES,
)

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
    """The last starts, oldest first, in strict start order."""

    model_config = _MODEL

    v: int
    entries: tuple[CrashEntry, ...] = Field(min_length=1, max_length=MAX_CRASH_ENTRIES)

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != CRASH_LOG_VERSION:
            raise ValueError("version must be native integer one")
        return value

    @field_validator("entries", mode="before")
    @classmethod
    def _array(cls, value: object) -> object:
        """A decoded JSON array is the tuple it encodes; nothing else is converted."""
        return tuple(value) if type(value) is list else value

    @model_validator(mode="after")
    def _ordered(self) -> "CrashLog":
        for earlier, later in zip(self.entries, self.entries[1:], strict=False):
            if later.start_utc_ns <= earlier.start_utc_ns:
                raise ValueError("start UTC stamps must strictly increase")
            if later.boot_id == earlier.boot_id and later.start_mono_ns <= earlier.start_mono_ns:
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
    """The log with one more start; the oldest start is dropped past ``MAX_CRASH_ENTRIES``."""
    current = _log_or_none(log)
    entry = CrashEntry(
        boot_id=boot_id, start_utc_ns=start_utc_ns, start_mono_ns=start_mono_ns, clean_stop=False
    )
    kept = () if current is None else current.entries[-(MAX_CRASH_ENTRIES - 1) :]
    try:
        return CrashLog(v=CRASH_LOG_VERSION, entries=(*kept, entry))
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
    return CrashLog(v=CRASH_LOG_VERSION, entries=(*current.entries[:-1], stopped))


def crashes_in_hour(log: CrashLog | None, now_utc_ns: int) -> int:
    """Starts within 3600 s of ``now`` whose predecessor run did not stop cleanly.

    Raises ``CrashLogError`` for a stamp beyond the future tolerance; never returns zero for it.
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
        if index == 0:
            crashed = len(entries) == MAX_CRASH_ENTRIES
        else:
            crashed = not entries[index - 1].clean_stop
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
