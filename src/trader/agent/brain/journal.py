"""Core's durable brain journal (.cache/brain-design/PLAN.md, C4/C5 and B7).

The service supplies an existing private directory, Clock and pure state_digest
strategy for the derived tables. No default state, provider registry, new record
codec or database lives here. A checkpoint hashes the accepted prefix BEFORE
itself; its strategy must be the same on replay. Production ProviderBook state
verification remains the composition owner's obligation.

Daily files use B0 JournalEntry unchanged. Each completed line is fsynced before
publication; uncertain writes latch JOURNAL_BROKEN. Recovery preserves every byte,
verifies canonical lines, links, daily anchors and checkpoint aggregates, then
fsyncs the recovered files before returning. A real directory flock excludes a
second cooperating owner. There is no socket, process, vault or trading path.

Hash linkage detects corrupt bytes and missing internal links, not removal of a
valid final prefix without an independently retained expected tip. This owner
neither invents an anti-rollback receipt nor silently repairs a damaged journal.
"""

import fcntl
import os
import re
import stat
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from types import TracebackType
from typing import Final, Self, get_args

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_records import (
    GENESIS_HASH,
    MAX_LINE_BYTES,
    RECORD_PAIRS,
    TERMINAL_RECORD_VERSION,
    ChainError,
    CheckpointRecord,
    CheckpointRecordV2,
    DayAnchorRecord,
    JournalEntry,
    JournalKindCount,
    JournalRecord,
    KindCount,
    LegacyRecordKind,
    RecordKind,
    read_entry,
    verify_chain,
)
from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY, Clock, utc_datetime_from_ns

StateDigest = Callable[[tuple[JournalEntry, ...]], str]
"""Trusted composition's pure digest of derived state at this exact accepted prefix."""
_DAY_NS: Final = NS_PER_S * SECONDS_PER_DAY
_DAY_NAME: Final = re.compile(r"brain-([0-9]{4})([0-9]{2})([0-9]{2})\.jsonl")
_EPOCH_DAY: Final = date(1970, 1, 1)
_DIR_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS: Final = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
_APPEND_FLAGS: Final = os.O_WRONLY | os.O_APPEND | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
_PRIVATE_MODE: Final = 0o600
_write = os.write
_sync = os.fsync


class JournalBrokenError(RuntimeError):
    """A fixed, data-free refusal; composition disables the brain, never the hub."""

    def __init__(self) -> None:
        super().__init__("JOURNAL_BROKEN")


def _private_file(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == _PRIVATE_MODE
        and info.st_nlink == 1
    )


def _day_name(day: int) -> str:
    return utc_datetime_from_ns(day * _DAY_NS).strftime("brain-%Y%m%d.jsonl")


def _name_day(name: str) -> int:
    match = _DAY_NAME.fullmatch(name)
    if match is None:
        raise JournalBrokenError
    try:
        value = date(*(int(part) for part in match.groups()))
    except ValueError:
        raise JournalBrokenError from None
    return (value - _EPOCH_DAY).days


def _native_record(record: object) -> JournalRecord:
    """Revalidate native B0 records even when an unsafe model constructor was used."""
    if (
        not isinstance(record, JournalRecord)
        or type(record.kind) is not RecordKind
        or type(record.v) is not int
        or type(record) is not RECORD_PAIRS.get((record.kind, record.v))
    ):
        raise ValueError("a native brain journal record is required")
    try:
        return read_entry(JournalEntry.seal(GENESIS_HASH, record).line()).record
    except (ChainError, TypeError, ValueError):
        raise ValueError("a native brain journal record is required") from None


def _needs_modern_checkpoint(entries: list[JournalEntry]) -> bool:
    """Keep legacy18 closed; existing modern counts also carry new version1 kinds."""
    legacy_kinds = get_args(LegacyRecordKind)
    return any(
        entry.record.v >= TERMINAL_RECORD_VERSION or entry.record.kind not in legacy_kinds
        for entry in entries
    )


def _kind_counts(counts: Counter[RecordKind]) -> tuple[KindCount, ...]:
    return tuple(
        KindCount.model_validate({"kind": kind, "count": counts[kind]}, strict=True)
        for kind in sorted(counts)
    )


def _kind_counts_v2(counts: Counter[RecordKind]) -> tuple[JournalKindCount, ...]:
    return tuple(JournalKindCount(kind=kind, count=counts[kind]) for kind in sorted(counts))


class BrainJournal:
    """One exclusive Linux journal owner; append acknowledgement means completed fsync.

    The supplied directory must already belong to this uid and exclude group/other
    access. Only daily journal files belong inside it. close releases ownership;
    it never truncates, repairs or acknowledges an uncertain write.
    """

    def __init__(self, directory: Path, clock: Clock, *, state_digest: StateDigest) -> None:
        if not callable(state_digest):
            raise TypeError("a derived-state digest strategy is required")
        self._clock = clock
        self._state_digest = state_digest
        self._dir_fd: int | None = None
        self._file_fd: int | None = None
        self._name: str | None = None
        self._day: int | None = None
        self._entries: list[JournalEntry] = []
        self._counts: Counter[RecordKind] = Counter()
        self._day_count = 0
        self._size = 0
        self._identity: tuple[int, int] | None = None
        self._broken = False
        self._closed = False
        try:
            self._dir_fd = os.open(directory, _DIR_FLAGS)
            self._claim_directory()
            self._restore()
        except Exception:  # noqa: BLE001 - state strategy/IO errors become data-free refusals.
            self._broken = True
            self.close()
            raise JournalBrokenError from None

    @classmethod
    def open(cls, directory: Path, clock: Clock, *, state_digest: StateDigest) -> Self:
        """Verify and durably recover the existing directory before accepting appends."""
        return cls(directory, clock, state_digest=state_digest)

    @property
    def broken(self) -> bool:
        """Whether this owner latched an uncertain I/O or verification failure."""
        return self._broken

    @property
    def tip(self) -> str:
        """The latest fsynced entry hash, or the native genesis of an empty journal."""
        self._healthy()
        return self._entries[-1].record_hash if self._entries else GENESIS_HASH

    def replay(self) -> tuple[JournalEntry, ...]:
        """An immutable snapshot of the verified, durably recovered native entries."""
        self._healthy()
        return tuple(self._entries)

    def tail_from(self, count: int, tip: str) -> tuple[tuple[JournalEntry, ...], int, str]:
        """Read the current verified tail only for the caller's exact held prefix."""
        self._healthy()
        current_count = len(self._entries)
        if type(count) is not int or not 0 <= count <= current_count or type(tip) is not str:
            raise ValueError("journal prefix is unavailable")
        original_tip = GENESIS_HASH if count == 0 else self._entries[count - 1].record_hash
        if tip != original_tip:
            raise ValueError("journal prefix is unavailable")
        current_tip = (
            GENESIS_HASH if current_count == 0 else self._entries[current_count - 1].record_hash
        )
        return tuple(self._entries[count:current_count]), current_count, current_tip

    def append(self, record: JournalRecord) -> JournalEntry:
        """Durably append one strict application record before its downstream effect.

        DAY_ANCHOR/CHECKPOINT are journal-owned. Invalid caller inputs produce no
        line; I/O or strategy failures latch this owner and never return success.
        """
        self._healthy()
        native = _native_record(record)
        if native.kind in {RecordKind.DAY_ANCHOR, RecordKind.CHECKPOINT}:
            raise ValueError("journal boundary records are journal-owned")
        now = self._now()
        day = native.at_utc_ns // _DAY_NS
        if day != now // _DAY_NS or (self._day is not None and day < self._day):
            raise ValueError("a record belongs to the current journal day")
        try:
            self._day_for(day, now)
            return self._append(native)
        except Exception:  # noqa: BLE001 - state strategy/IO errors become data-free refusals.
            self._broken = True
            raise JournalBrokenError from None

    def checkpoint(self) -> JournalEntry:
        """Append native aggregate/state evidence over the prefix before this record."""
        self._healthy()
        now = self._now()
        day = now // _DAY_NS
        if self._day is not None and day < self._day:
            raise ValueError("the journal day cannot move backwards")
        try:
            self._day_for(day, now)
            return self._checkpoint(now)
        except Exception:  # noqa: BLE001 - state strategy/IO errors become data-free refusals.
            self._broken = True
            raise JournalBrokenError from None

    def close(self) -> None:
        """Release descriptors/lock without changing or repairing journal bytes."""
        self._closed = True
        try:
            if self._file_fd is not None:
                fd, self._file_fd = self._file_fd, None
                os.close(fd)
        finally:
            if self._dir_fd is not None:
                fd, self._dir_fd = self._dir_fd, None
                os.close(fd)

    def __enter__(self) -> Self:
        self._healthy()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _healthy(self) -> None:
        if self._broken or self._closed:
            raise JournalBrokenError

    def _directory(self) -> int:
        if self._dir_fd is None:
            raise JournalBrokenError
        return self._dir_fd

    def _now(self) -> int:
        value = self._clock.now_utc_ns()
        if type(value) is not int or not 0 <= value <= MAX_INT64:
            raise ValueError("a native UTC nanosecond reading is required")
        return value

    def _claim_directory(self) -> None:
        info = os.fstat(self._directory())
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise JournalBrokenError
        fcntl.flock(self._directory(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _restore(self) -> None:
        # Resolve names through the held directory descriptor, never a second pathname lookup.
        names = os.listdir(self._directory())  # noqa: PTH208 - descriptor-relative traversal.
        daily = sorted((_name_day(name), name) for name in names)
        for index, (day, name) in enumerate(daily):
            old_tip = self.tip
            previous_count = self._day_count
            fd = os.open(name, _READ_FLAGS, dir_fd=self._directory())
            try:
                info = os.fstat(fd)
                if not _private_file(info):
                    raise JournalBrokenError
                entries = self._read(fd, old_tip)
                self._restore_day(day, entries, old_tip, previous_count)
                if index < len(daily) - 1 and entries[-1].record.kind is not RecordKind.CHECKPOINT:
                    raise JournalBrokenError
                _sync(fd)
                self._identity = (info.st_dev, info.st_ino)
                self._size = info.st_size
            finally:
                os.close(fd)
            self._name = name
        _sync(self._directory())
        if self._name is not None:
            self._file_fd = os.open(self._name, _APPEND_FLAGS, dir_fd=self._directory())
            self._held_file()

    @staticmethod
    def _read(fd: int, start: str) -> tuple[JournalEntry, ...]:
        lines: list[bytes] = []
        with os.fdopen(os.dup(fd), "rb") as stream:
            while line := stream.readline(MAX_LINE_BYTES + 2):
                if not line.endswith(b"\n") or len(line) > MAX_LINE_BYTES + 1:
                    raise JournalBrokenError
                lines.append(line[:-1])
        if not lines:
            raise JournalBrokenError
        return verify_chain(lines, start=start)

    def _restore_day(
        self, day: int, entries: tuple[JournalEntry, ...], previous_tip: str, previous_count: int
    ) -> None:
        anchor = entries[0].record
        if not isinstance(anchor, DayAnchorRecord) or (
            anchor.utc_day != day
            or anchor.at_utc_ns // _DAY_NS != day
            or anchor.previous_last_hash != previous_tip
            or anchor.previous_records != previous_count
        ):
            raise JournalBrokenError
        self._day = day
        self._counts.clear()
        self._day_count = 0
        for index, entry in enumerate(entries):
            record = entry.record
            if index and isinstance(record, DayAnchorRecord):
                raise JournalBrokenError
            if isinstance(record, (CheckpointRecord, CheckpointRecordV2)):
                self._check_checkpoint(record)
            elif record.at_utc_ns // _DAY_NS != day:
                raise JournalBrokenError
            self._published(entry)

    def _check_checkpoint(self, record: CheckpointRecord | CheckpointRecordV2) -> None:
        needs_v2 = _needs_modern_checkpoint(self._entries)
        if needs_v2 != isinstance(record, CheckpointRecordV2):
            raise JournalBrokenError
        expected_counts = _kind_counts_v2(self._counts) if needs_v2 else _kind_counts(self._counts)
        if (
            record.utc_day != self._day
            or record.records != self._day_count
            or record.kind_counts != expected_counts
            or record.state_sha256 != self._state_digest(tuple(self._entries))
        ):
            raise JournalBrokenError

    def _day_for(self, day: int, now: int) -> None:
        if self._day == day:
            return
        if self._day is not None:
            self._checkpoint(now)
            if self._file_fd is not None:
                fd, self._file_fd = self._file_fd, None
                os.close(fd)
        previous_tip, previous_count = self.tip, self._day_count
        name = _day_name(day)
        self._file_fd = os.open(
            name, _APPEND_FLAGS | os.O_CREAT | os.O_EXCL, _PRIVATE_MODE, dir_fd=self._directory()
        )
        info = os.fstat(self._file_fd)
        if not _private_file(info):
            raise JournalBrokenError
        self._identity = (info.st_dev, info.st_ino)
        self._size = 0
        self._name, self._day = name, day
        self._day_count = 0
        self._counts.clear()
        self._append(
            DayAnchorRecord(
                at_utc_ns=now,
                utc_day=day,
                previous_last_hash=previous_tip,
                previous_records=previous_count,
            )
        )
        _sync(self._directory())

    def _checkpoint(self, now: int) -> JournalEntry:
        if self._day is None:
            raise JournalBrokenError
        if _needs_modern_checkpoint(self._entries):
            return self._append(
                CheckpointRecordV2(
                    at_utc_ns=now,
                    utc_day=self._day,
                    records=self._day_count,
                    kind_counts=_kind_counts_v2(self._counts),
                    state_sha256=self._state_digest(tuple(self._entries)),
                )
            )
        return self._append(
            CheckpointRecord(
                at_utc_ns=now,
                utc_day=self._day,
                records=self._day_count,
                kind_counts=_kind_counts(self._counts),
                state_sha256=self._state_digest(tuple(self._entries)),
            )
        )

    def _held_file(self) -> int:
        if self._file_fd is None or self._name is None:
            raise JournalBrokenError
        info = os.fstat(self._file_fd)
        named = os.stat(self._name, dir_fd=self._directory(), follow_symlinks=False)
        if (
            not _private_file(info)
            or (info.st_dev, info.st_ino) != self._identity
            or (named.st_dev, named.st_ino) != self._identity
            or info.st_size != self._size
        ):
            raise JournalBrokenError
        return self._file_fd

    def _append(self, record: JournalRecord) -> JournalEntry:
        entry = JournalEntry.seal(self.tip, record)
        body = entry.line() + b"\n"
        fd = self._held_file()
        offset = 0
        while offset < len(body):
            count = _write(fd, body[offset:])
            if not 0 < count <= len(body) - offset:
                raise JournalBrokenError
            offset += count
        _sync(fd)
        self._size += len(body)
        self._published(entry)
        return entry

    def _published(self, entry: JournalEntry) -> None:
        self._entries.append(entry)
        self._counts[entry.record.kind] += 1
        self._day_count += 1
