"""P5 E5 physical emergency journal and injected safety-only sink chain.

Rows use the accepted L0 codec/chain/replay. File modes, preallocation and fsync
are real operations, not Protocol proofs. Journal selection records durability
only: it grants no dispatch token, write licence, LIVE permission or readiness.
The critical path imports no Store, OMS, bus, risk engine or satellite.
"""

from __future__ import annotations

import errno
import fcntl
import os
import re
import stat
import threading
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import (
    DispatchRecord,
    EjKind,
    EjRow,
    JournalConflictError,
    JournalEvidence,
    JournalSink,
    JournalSource,
    SinkFailureError,
    ej_chain_verify,
    ej_replay,
    note_payload,
    record_payload,
)
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_records import GENESIS_HASH

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from trader_domain.clock import Clock

MIB = 1024 * 1024
MAX_FILE_NAME = 160
MERGED_RESERVE_BYTES = 4096
DIRECTORY_MODE = 0o700
FILE_MODE = 0o600
BOOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
SAFETY_PURPOSES = frozenset(
    {
        DispatchPurpose.PROTECT_STOP,
        DispatchPurpose.PROTECT_TP,
        DispatchPurpose.PROTECT_TRAIL,
        DispatchPurpose.CLEANUP,
        DispatchPurpose.EMERGENCY,
        DispatchPurpose.OUTAGE_CLOSE,
        DispatchPurpose.KILL_FLATTEN,
        DispatchPurpose.LIQ_REDUCE,
        DispatchPurpose.EXCESS_CLOSE,
        DispatchPurpose.CANCEL_ENTRY,
    }
)


class ClaimingSink(JournalSink, Protocol):
    """A JournalSink that also offers the dispatcher's exclusive TX2 CAS.

    claim_sent returns True only to the one call that durably marks the key handed
    in THIS sink; an already handed key (this boot or reloaded) answers False, never
    permission to resend. handed reports that durable fact without changing it.
    mark_sent remains the idempotent replay/migration operation.
    """

    def claim_sent(self, record: DispatchRecord) -> bool: ...
    def handed(self, key: DispatchKey) -> bool: ...


def copied(record: DispatchRecord) -> DispatchRecord:
    if type(record) is not DispatchRecord:
        raise JournalConflictError("JOURNAL_NATIVE_RECORD_REQUIRED")
    return DispatchRecord.from_body(record.body())


def copied_key(key: DispatchKey) -> DispatchKey:
    if (
        type(key) is not DispatchKey
        or type(key.intent_id) is not str
        or type(key.purpose) is not DispatchPurpose
    ):
        raise JournalConflictError("JOURNAL_NATIVE_KEY_REQUIRED")
    return DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)


def safety_record(record: DispatchRecord) -> bool:
    """Eligibility only; the actual gate still independently classifies the request."""
    record = copied(record)
    return (
        record.safety_exit
        and record.origin is not GateOrigin.AI
        and record.key.purpose in SAFETY_PURPOSES
        and (
            record.reduce_only
            or record.key.purpose
            in {
                DispatchPurpose.PROTECT_STOP,
                DispatchPurpose.PROTECT_TP,
                DispatchPurpose.PROTECT_TRAIL,
                DispatchPurpose.CANCEL_ENTRY,
                DispatchPurpose.CLEANUP,
            }
        )
    )


def same_record(left: DispatchRecord, right: DispatchRecord) -> bool:
    # Public accepted coalescer permits ONLY physical-source aliasing of a record.
    return not ej_replay(b"", (copied(left), copied(right))).halted


def _name(name: str) -> str:
    if (
        type(name) is not str
        or not name
        or len(name) > MAX_FILE_NAME
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or "\x00" in name
    ):
        raise SinkFailureError("JOURNAL_NAME_REFUSED")
    return name


def _positive(value: int, *, zero: bool = False) -> int:
    if type(value) is not int or value < (0 if zero else 1):
        raise ValueError("journal native positive integer required")
    return value


class StateDirectory:
    """Pinned private Core directory; test UIDs are actual local filesystem owners."""

    def __init__(self, path: Path, owner_uid: int) -> None:
        if (
            type(owner_uid) is not int
            or owner_uid < 0
            or os.geteuid() != owner_uid
            or not path.is_absolute()
        ):
            raise SinkFailureError("JOURNAL_OWNER_REFUSED")
        descriptor = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in path.parts[1:]:
                _name(part)
                child = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor
                )
                os.close(descriptor)
                descriptor = child
            self.fd, self.path, self.owner_uid = descriptor, path, owner_uid
            info = os.fstat(descriptor)
            self.identity = info.st_dev, info.st_ino
            self.check()
        except OSError:
            os.close(descriptor)
            raise SinkFailureError("JOURNAL_DIRECTORY_REFUSED") from None
        except SinkFailureError:
            os.close(descriptor)
            raise

    def check(self) -> None:
        held, current = os.fstat(self.fd), self.path.lstat()
        if (
            not stat.S_ISDIR(held.st_mode)
            or (held.st_dev, held.st_ino) != self.identity
            or (current.st_dev, current.st_ino) != self.identity
            or held.st_uid != self.owner_uid
            or stat.S_IMODE(held.st_mode) != DIRECTORY_MODE
        ):
            raise SinkFailureError("JOURNAL_DIRECTORY_REFUSED")

    def file(self, name: str, flags: int) -> int:
        self.check()
        descriptor = os.open(
            _name(name), flags | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=self.fd
        )
        try:
            self.file_check(name, descriptor)
        except (OSError, SinkFailureError):
            os.close(descriptor)
            raise
        return descriptor

    def file_check(self, name: str, descriptor: int) -> None:
        self.check()
        info = os.fstat(descriptor)
        visible = os.stat(_name(name), dir_fd=self.fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != self.owner_uid
            or stat.S_IMODE(info.st_mode) != FILE_MODE
            or info.st_nlink != 1
            or (info.st_dev, info.st_ino) != (visible.st_dev, visible.st_ino)
        ):
            raise SinkFailureError("JOURNAL_FILE_REFUSED")

    def acquire(self, name: str, *, existing_only: bool = False) -> int:
        if type(existing_only) is not bool:
            raise ValueError("journal native open mode required")
        descriptor = self.file(name, os.O_RDWR | (0 if existing_only else os.O_CREAT))
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(descriptor)
            raise SinkFailureError("JOURNAL_BUSY") from None
        return descriptor

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


def _read_file(directory: StateDirectory, name: str, descriptor: int, maximum: int) -> bytes:
    directory.file_check(name, descriptor)
    before = os.fstat(descriptor)
    if before.st_size > maximum:
        raise SinkFailureError("JOURNAL_SIZE_REFUSED")
    data = os.pread(descriptor, maximum + 1, 0)
    after = os.fstat(descriptor)
    if (
        len(data) != before.st_size
        or len(data) > maximum
        or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
    ):
        raise SinkFailureError("JOURNAL_CHANGED")
    return data


class JournalCustody:
    """One-use native directory/flock owner; no permission or caller-ready proof.

    Construction opens the existing private lock itself. Duplication preserves
    the same kernel open-file-description lock and verifies native inode custody.
    """

    def __init__(self, directory: Path, owner_uid: int) -> None:
        self._state = threading.Lock()
        self._directory: StateDirectory | None = StateDirectory(directory, owner_uid)
        self._lock = -1
        try:
            self._lock = self._directory.acquire(".journal.lock", existing_only=True)
        except (OSError, SinkFailureError):
            self.close()
            raise

    @classmethod
    def duplicate(cls, source: StateDirectory, descriptor: int) -> JournalCustody:
        if type(source) is not StateDirectory or type(descriptor) is not int or descriptor < 0:
            raise SinkFailureError("JOURNAL_CUSTODY_REFUSED")
        source.file_check(".journal.lock", descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self = cls.__new__(cls)
        self._state = threading.Lock()
        self._directory, self._lock = None, -1
        try:
            self._directory = StateDirectory(source.path, source.owner_uid)
            self._duplicate_from(source, descriptor)
        except (OSError, SinkFailureError):
            self.close()
            raise
        return self

    def _duplicate_from(self, source: StateDirectory, descriptor: int) -> None:
        with self._state:
            if self._directory is None or self._directory.identity != source.identity:
                raise SinkFailureError("JOURNAL_CUSTODY_CHANGED")
            self._lock = os.dup(descriptor)
            self._directory.file_check(".journal.lock", self._lock)

    def take(self, owner_uid: int) -> tuple[StateDirectory, int]:
        with self._state:
            native, descriptor = self._directory, self._lock
            if native is None or descriptor < 0:
                raise SinkFailureError("JOURNAL_CUSTODY_CONSUMED")
            if (
                type(owner_uid) is not int
                or native.owner_uid != owner_uid
                or os.geteuid() != owner_uid
            ):
                raise SinkFailureError("JOURNAL_CUSTODY_REFUSED")
            native.file_check(".journal.lock", descriptor)
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._directory, self._lock = None, -1
            return native, descriptor

    def close(self) -> None:
        with self._state:
            native, descriptor = self._directory, self._lock
            self._directory, self._lock = None, -1
            try:
                if descriptor >= 0:
                    os.close(descriptor)
            finally:
                if native is not None:
                    native.close()


class EmergencyJournal:
    """Actual preallocated/fsynced JournalSink; a torn source is preserved for replay."""

    name: JournalSource = "EMERGENCY"

    def __init__(
        self,
        directory: Path | JournalCustody,
        boot_id: str,
        clock: Clock,
        *,
        owner_uid: int,
        prealloc_mb: int,
        spare_files: int,
        existing_only: bool = False,
    ) -> None:
        if type(existing_only) is not bool:
            raise ValueError("journal native open mode required")
        if type(boot_id) is not str or BOOT.fullmatch(boot_id) is None or ".." in boot_id:
            raise ValueError("journal boot identity refused")
        self.capacity = _positive(prealloc_mb) * MIB
        if self.capacity > (1 << 63) - 1:
            raise ValueError("journal capacity exceeds native file offset")
        self.spare_files = _positive(spare_files, zero=True)
        self.clock, self.file_name = clock, boot_id + ".ejl"
        self._mutex = threading.RLock()
        self._lock = self._file = -1
        if type(directory) is JournalCustody:
            self._directory, self._lock = directory.take(owner_uid)
        else:
            if not isinstance(directory, Path):
                raise ValueError("journal native path or custody required")
            self._directory = StateDirectory(directory, owner_uid)
        self._closed = self._broken = False
        try:
            if self._lock < 0:
                self._lock = self._directory.acquire(".journal.lock", existing_only=existing_only)
            self._file = (
                self._directory.file(self.file_name, os.O_RDWR)
                if existing_only
                else self._open_active()
            )
            self._reload()
            if existing_only:
                self._verify_spares()
            else:
                self._prepare_spares()
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup:  # noqa: BLE001 - Preserve every cleanup failure with the original.
                raise BaseExceptionGroup(
                    "emergency journal construction and cleanup failed", [error, cleanup]
                ) from None
            if isinstance(error, OSError | ValueError | SinkFailureError):
                raise SinkFailureError("EMERGENCY_JOURNAL_UNAVAILABLE") from error
            raise

    @staticmethod
    def _close_after_error(descriptor: int, error: BaseException) -> None:
        """Retire a local FD once while keeping its original failure visible."""
        try:
            os.close(descriptor)
        except BaseException as cleanup:  # noqa: BLE001 - Preserve every cleanup failure with the original.
            raise BaseExceptionGroup(
                "emergency journal operation and descriptor cleanup failed", [error, cleanup]
            ) from None

    def _open_active(self) -> int:
        try:
            descriptor = self._directory.file(self.file_name, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            return self._directory.file(self.file_name, os.O_RDWR)
        try:
            try:
                os.posix_fallocate(descriptor, 0, self.capacity)
            except OSError as error:
                if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                    raise
                info = os.fstat(descriptor)
                self._directory.file_check(self.file_name, descriptor)
                retiring, descriptor = descriptor, -1
                self._close_after_error(retiring, error)
                # Allocation failed before any sync; remove only this fresh owned file.
                current = os.stat(self.file_name, dir_fd=self._directory.fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                    raise SinkFailureError("JOURNAL_IDENTITY_CHANGED") from None
                os.unlink(self.file_name, dir_fd=self._directory.fd)
                return self._take_spare()
            os.fsync(descriptor)
            os.fsync(self._directory.fd)
        except BaseException as error:
            if descriptor >= 0:
                # Failed sync/cancellation is terminal: retain the named file, close only.
                self._close_after_error(descriptor, error)
            raise
        return descriptor

    def _check_spare(self, data: bytes) -> None:
        if len(data) != self.capacity or any(data):
            raise SinkFailureError("JOURNAL_SPARE_REFUSED")

    @staticmethod
    def _same_inode(left: os.stat_result, right: os.stat_result) -> None:
        if (left.st_dev, left.st_ino) != (right.st_dev, right.st_ino):
            raise SinkFailureError("JOURNAL_IDENTITY_CHANGED")

    def _take_spare(self) -> int:
        for index in range(self.spare_files):
            name = f".spare-{index}.ejl"
            try:
                descriptor = self._directory.file(name, os.O_RDWR)
            except FileNotFoundError:
                continue
            try:
                data = _read_file(self._directory, name, descriptor, self.capacity)
                self._check_spare(data)
                # link is atomic no-replace. It never overwrites an unexpected active name.
                os.link(
                    name,
                    self.file_name,
                    src_dir_fd=self._directory.fd,
                    dst_dir_fd=self._directory.fd,
                    follow_symlinks=False,
                )
                info = os.stat(self.file_name, dir_fd=self._directory.fd, follow_symlinks=False)
                held = os.fstat(descriptor)
                self._same_inode(info, held)
                os.unlink(name, dir_fd=self._directory.fd)
                os.fsync(self._directory.fd)
            except BaseException as error:
                self._close_after_error(descriptor, error)
                raise
            else:
                return descriptor
        raise SinkFailureError("JOURNAL_NO_PREALLOCATED_SPARE")

    def _verify_spares(self) -> None:
        """Existing-only ownership never creates, reallocates or promotes a spare."""
        for index in range(self.spare_files):
            name = f".spare-{index}.ejl"
            descriptor = self._directory.file(name, os.O_RDONLY)
            try:
                self._check_spare(_read_file(self._directory, name, descriptor, self.capacity))
            finally:
                os.close(descriptor)
        self.spares_ready = True

    def _prepare_spares(self) -> None:
        for index in range(self.spare_files):
            name = f".spare-{index}.ejl"
            try:
                descriptor = self._directory.file(name, os.O_RDWR | os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                descriptor = self._directory.file(name, os.O_RDWR)
            allocated = True
            try:
                info = os.fstat(descriptor)
                if info.st_size == 0:
                    try:
                        os.posix_fallocate(descriptor, 0, self.capacity)
                    except OSError as error:
                        if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                            raise
                        allocated = False
                    if allocated:
                        # A sync failure is never the depleted-spare allocation outcome.
                        os.fsync(descriptor)
                if allocated:
                    data = _read_file(self._directory, name, descriptor, self.capacity)
                    self._check_spare(data)
            except BaseException as error:
                self._close_after_error(descriptor, error)
                raise
            os.close(descriptor)
            if not allocated:
                # The active journal is already durable; an allocation-only shortage is explicit.
                self.spares_ready = False
                return
        os.fsync(self._directory.fd)
        self.spares_ready = True

    def _reload(self) -> None:
        data = _read_file(self._directory, self.file_name, self._file, self.capacity)
        if len(data) != self.capacity:
            raise SinkFailureError("JOURNAL_PREALLOCATION_CHANGED")
        checked = ej_chain_verify(data)
        if not checked.verified or checked.torn_tail:
            raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")
        end = data.find(b"\x00")
        end = len(data) if end < 0 else end
        if end and data[end - 1 : end] != b"\n":
            # H2-D1: a final row whose newline is still filler (a write that stopped one byte
            # short) decodes as a complete row, but _append writes every row WITH its newline,
            # so physically it is a torn tail: reopening would append onto its line and break
            # the chain under a possibly-sent DISPATCH. Refuse exactly like a torn tail and
            # keep every byte for replay. Fail-closed reading of E5 SC9.2 on this hot path: the
            # live reopen never newline-repairs it; only the SQL-verified MERGED archive path
            # (replay.py _seal) writes its separator into the filler after such a row.
            raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")
        replay = ej_replay(data)
        if replay.halted:
            raise SinkFailureError("JOURNAL_REPLAY_REQUIRED")
        self._records = {
            item.key: item.record for item in replay.dispatches if item.record is not None
        }
        self._sent = {item.key for item in replay.dispatches if item.marked_sent}
        self._sequence = len(checked.rows)
        self._head = GENESIS_HASH if not checked.rows else checked.rows[-1].row_hash
        self._end = end

    def _write_all(self, encoded: bytes) -> None:
        offset = 0
        while offset < len(encoded):
            count = os.pwrite(self._file, encoded[offset:], self._end + offset)
            if count <= 0:
                raise OSError("journal short write")
            offset += count

    def _append(self, kind: EjKind, key: DispatchKey, payload: bytes) -> None:
        if self._closed or self._broken:
            raise SinkFailureError("JOURNAL_NOT_WRITABLE")
        timestamp = self.clock.now_utc_ns()
        if type(timestamp) is not int or timestamp < 0:
            raise SinkFailureError("JOURNAL_CLOCK_REFUSED")
        row = EjRow.seal(
            ej_seq=self._sequence + 1,
            ts_utc_ns=timestamp,
            kind=kind,
            actor="CORE",
            ref=key.intent_id,
            payload=payload,
            prev_hash=self._head,
        )
        encoded = row.encode() + b"\n"
        if self._end + len(encoded) > self.capacity - MERGED_RESERVE_BYTES:
            raise SinkFailureError("JOURNAL_PREALLOCATION_FULL")
        try:
            self._directory.file_check(self.file_name, self._file)
            self._write_all(encoded)
            os.fsync(self._file)
            self._directory.file_check(self.file_name, self._file)
        except OSError:
            self._broken = True
            raise SinkFailureError("JOURNAL_FSYNC_REFUSED") from None
        self._end += len(encoded)
        self._sequence, self._head = row.ej_seq, row.row_hash

    def reserve(self, record: DispatchRecord) -> None:
        record = copied(record)
        if record.journal_source != self.name or not safety_record(record):
            raise JournalConflictError("EMERGENCY_SAFETY_RECORD_REQUIRED")
        with self._mutex:
            old = self._records.get(record.key)
            if old is not None:
                if not same_record(old, record):
                    raise JournalConflictError("JOURNAL_KEY_CONFLICT")
                return
            if record.client_id is not None and any(
                item.client_id == record.client_id for item in self._records.values()
            ):
                raise JournalConflictError("JOURNAL_CLIENT_CONFLICT")
            self._append(EjKind.INTENT, record.key, record_payload(record))
            self._records[record.key] = record

    def mark_sent(self, key: DispatchKey) -> None:
        key = copied_key(key)
        with self._mutex:
            record = self._records.get(key)
            if record is None:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            if key not in self._sent:
                self._append(EjKind.DISPATCH, key, record_payload(record))
                self._sent.add(key)

    def claim_sent(self, record: DispatchRecord) -> bool:
        """Exclusive TX2: True only when THIS call fsynced the key's DISPATCH row."""
        record = copied(record)
        if record.journal_source != self.name or not safety_record(record):
            raise JournalConflictError("EMERGENCY_SAFETY_RECORD_REQUIRED")
        with self._mutex:
            old = self._records.get(record.key)
            if old is None:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            if not same_record(old, record):
                raise JournalConflictError("JOURNAL_KEY_CONFLICT")
            if record.key in self._sent:
                return False  # Durable DISPATCH row, this boot or reloaded after a restart.
            self._append(EjKind.DISPATCH, record.key, record_payload(old))
            self._sent.add(record.key)
            return True

    def handed(self, key: DispatchKey) -> bool:
        key = copied_key(key)
        with self._mutex:
            if self._closed:
                raise SinkFailureError("JOURNAL_CLOSED")
            return key in self._sent

    def note(self, key: DispatchKey, evidence: JournalEvidence) -> None:
        payload = note_payload(key, evidence)
        with self._mutex:
            if key not in self._records:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            self._append(EjKind.STEP, key, payload)

    def load_keys(self) -> Iterable[DispatchKey]:
        with self._mutex:
            if self._closed:
                raise SinkFailureError("JOURNAL_CLOSED")
            return ej_chain_verify(self.read_bytes()).readable_keys

    def read_bytes(self) -> bytes:
        with self._mutex:
            return _read_file(self._directory, self.file_name, self._file, self.capacity)

    def close(self) -> None:
        with self._mutex:
            self._closed = True
            descriptors: list[int] = []
            for name in ("_file", "_lock"):
                descriptor = getattr(self, name, -1)
                setattr(self, name, -1)
                if descriptor >= 0:
                    descriptors.append(descriptor)
            directory_fd, self._directory.fd = self._directory.fd, -1
            if directory_fd >= 0:
                descriptors.append(directory_fd)
        errors: list[BaseException] = []
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 - Retire every descriptor, then raise all failures.
                errors.append(error)
        if errors:
            if len(errors) == 1:
                raise errors[0]
            raise BaseExceptionGroup("emergency journal descriptor cleanup failed", errors)


class JournalChain:
    """Actual injected DbJournal -> EJ -> volatile consumption, never permission to send."""

    def __init__(
        self,
        database: ClaimingSink,
        emergency: ClaimingSink,
        volatile: ClaimingSink,
        clock: Clock,
        *,
        db_retry_s: int,
        emergency_open: bool,
        observe: Callable[[str, DispatchRecord], None],
    ) -> None:
        self.clock = clock
        self._retry_ns = _positive(db_retry_s) * 1_000_000_000
        if type(emergency_open) is not bool:
            raise ValueError("native emergency mode required")
        self.emergency_open = emergency_open
        self._observe = observe
        self._db_retry_after = 0
        self._mono = -1
        self._sinks = database, emergency, volatile
        if tuple(sink.name for sink in self._sinks) != ("DB", "EMERGENCY", "VOLATILE"):
            raise ValueError("journal sink order refused")
        self._selected: dict[DispatchKey, tuple[int, DispatchRecord]] = {}
        self._sent: set[DispatchKey] = set()
        # The sink index whose claim_sent returned True to THIS chain (this boot only).
        self._claimed: dict[DispatchKey, int] = {}
        self._mutex = threading.RLock()

    @property
    def database(self) -> ClaimingSink:
        """The injected DB sink, so a reader can prove it serves the same core.db journal."""
        return self._sinks[0]

    def _time(self) -> int:
        mono = self.clock.monotonic_ns()
        if type(mono) is not int or mono < 0 or mono < self._mono:
            raise SinkFailureError("JOURNAL_CLOCK_REFUSED")
        self._mono = mono
        return mono

    def _failed(self, index: int, record: DispatchRecord) -> None:
        if index == 0:
            self._db_retry_after = self._time() + self._retry_ns
        # A best-effort notification cannot disable a protective exit.
        with suppress(Exception):
            self._observe("DB_DEGRADED" if index == 0 else "EJ_UNWRITABLE", copied(record))

    def _reserve(self, record: DispatchRecord, start: int) -> tuple[int, DispatchRecord]:
        for index in range(start, len(self._sinks)):
            if index and not safety_record(record):
                break
            sink = self._sinks[index]
            routed = replace(record, journal_source=sink.name)
            try:
                sink.reserve(routed)
            except SinkFailureError:
                self._failed(index, routed)
                continue
            if index:
                with suppress(Exception):
                    self._observe(
                        "AUDIT_EXIT_VIA_JOURNAL" if index == 1 else "VOLATILE_SAFETY_EXIT",
                        copied(routed),
                    )
            return index, routed
        raise SinkFailureError("JOURNAL_CHAIN_UNAVAILABLE")

    def reserve(self, record: DispatchRecord) -> None:
        record = copied(record)
        with self._mutex:
            prior = self._selected.get(record.key)
            if prior is not None:
                if not same_record(prior[1], record):
                    raise JournalConflictError("JOURNAL_KEY_CONFLICT")
                return
            start = int(
                safety_record(record)
                and (self.emergency_open or self._time() < self._db_retry_after)
            )
            self._selected[record.key] = self._reserve(record, start)

    def mark_sent(self, key: DispatchKey) -> None:
        key = copied_key(key)
        with self._mutex:
            if key not in self._selected:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            if key in self._sent:
                return
            index, record = self._selected[key]
            while True:
                try:
                    self._sinks[index].mark_sent(key)
                except SinkFailureError:
                    self._failed(index, record)
                    index, record = self._reserve(record, index + 1)
                    self._selected[key] = index, record
                    continue
                self._sent.add(key)
                return

    def _handed_elsewhere(self, key: DispatchKey, selected: int, record: DispatchRecord) -> bool:
        """Whether a sink other than the selected one already durably handed this key."""
        if not safety_record(record):
            return False  # Entries never leave the DB sink, so no other sink can hold them.
        for index, sink in enumerate(self._sinks):
            if index == selected:
                continue
            try:
                if sink.handed(key):
                    return True
            except SinkFailureError:
                # An unreadable sink cannot veto a protective exit (M§54/INV-20). The
                # failure is reported; a durable copy it holds is replayed on recovery.
                self._failed(index, record)
        return False

    def claim_sent(self, record: DispatchRecord) -> bool:
        """The dispatcher's exclusive TX2 CAS across DB -> EJ -> volatile.

        True only to the one call whose selected sink durably marks the key handed.
        False when ANY sink already handed it (this boot or, for the DB and the
        physical EJ, before a restart): ALREADY_HANDED, never permission to resend.
        A failing selected sink moves a safety record on, as mark_sent does.
        """
        record = copied(record)
        key = record.key
        with self._mutex:
            selected = self._selected.get(key)
            if selected is None:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            index, routed = selected
            if not same_record(routed, record):
                raise JournalConflictError("JOURNAL_KEY_CONFLICT")
            if key in self._sent or self._handed_elsewhere(key, index, routed):
                self._sent.add(key)
                return False
            while True:
                try:
                    claimed = self._sinks[index].claim_sent(routed)
                except SinkFailureError:
                    self._failed(index, routed)
                    index, routed = self._reserve(routed, index + 1)
                    self._selected[key] = index, routed
                    continue
                if type(claimed) is not bool:
                    raise JournalConflictError("JOURNAL_NATIVE_CLAIM_REQUIRED")
                self._sent.add(key)
                if claimed:
                    self._claimed[key] = index
                return claimed

    def fallback_handed(self, key: DispatchKey) -> DispatchRecord | None:
        """The safety record THIS chain claimed through the EJ or the volatile sink, else None.

        The trade face's context supplier serves such a key without core.db, which may be
        unwritable or timing out (M§54/INV-20, RC-FT23). A key claimed through the DB sink is
        served from core.db by its own reader; a key another sink had already handed
        (ALREADY_HANDED) was never claimed here and is never served.
        """
        key = copied_key(key)
        with self._mutex:
            index = self._claimed.get(key)
            if not index:
                return None
            selected, record = self._selected[key]
            if selected < index or not safety_record(record):
                raise JournalConflictError("JOURNAL_CLAIM_ROUTE_CHANGED")
            return copied(record)

    def note(self, key: DispatchKey, evidence: JournalEvidence) -> None:
        note_payload(key, evidence)  # Validate before selecting or writing any sink.
        key = copied_key(key)
        with self._mutex:
            if key not in self._selected:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            index, record = self._selected[key]
            while True:
                try:
                    if key in self._sent:
                        self._sinks[index].mark_sent(key)
                    self._sinks[index].note(key, evidence)
                except SinkFailureError:
                    self._failed(index, record)
                    index, record = self._reserve(record, index + 1)
                    self._selected[key] = index, record
                    continue
                return

    def selected_record(self, key: DispatchKey) -> DispatchRecord:
        key = copied_key(key)
        with self._mutex:
            if key not in self._selected:
                raise JournalConflictError("JOURNAL_UNRESERVED_KEY")
            return copied(self._selected[key][1])

    def load_keys(self) -> Iterable[DispatchKey]:
        with self._mutex:
            return frozenset(key for sink in self._sinks for key in sink.load_keys())
