"""FN27 snapshot files and stopped-core restore, on the original Store owners.

No opener or financial writer is added here. ``SnapshotSQLiteOwner`` is the missing narrow
original-Store hook: a separate source read connection must perform one VACUUM main INTO and
close, and detached-copy readers must retain ReaderConnection's query-only authorizer. The
current original ReaderConnection.open requires WAL and refuses VACUUM INTO; neither refusal
is bypassed. Missing hooks fail before publication. Composition and Linux qualification remain
separate obligations.

The caller runs this synchronous leaf off the Core loop. One original owner serializes snapshot,
census and restore work. Absolute monotonic deadlines are never renewed. A failed fsync poisons
the attempt: descriptors close, but no subsequent product-file mutation or fsync is attempted.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import os
import sqlite3
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, Self

from trader.store.connection import CheckpointMode
from trader.store.constants import CORE_DB_FILENAME
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.errors import StoreError
from trader.store.migrate import schema_digest
from trader.store.settings import DatabaseSettings
from trader.store.writer_lock import WriterLock
from trader_domain.backup_model import (
    MARKER_MAX_BYTES,
    CheckStatus,
    DailySnapshotCheck,
    SnapshotKind,
    SnapshotMarker,
    decode_marker,
    encode_marker,
    marker_name,
    parse_snapshot_name,
    snapshot_name,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from contextlib import AbstractContextManager
    from pathlib import Path
    from threading import Event
    from types import TracebackType

    from trader.store.connection import CheckpointResult, ReaderConnection, WriterConnection
    from trader.store.migrate import SchemaFact
    from trader_domain.clock import Clock

_COPY_BYTES: Final = 64 * 1024  # bounded I/O buffer, not a time or speed claim
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_CREATE_FLAGS: Final = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_FOREIGN_WRITE: Final = 0o022


class SnapshotError(ValueError):
    """A concrete snapshot/path/check failure; never trading authority."""


class MissingSnapshotHookError(SnapshotError):
    """Original Store copy/read/retirement support has not been attached."""


class MissingMarketRecoveryHookError(SnapshotError):
    pass


class SnapshotDeadlineError(TimeoutError):
    pass


class SnapshotCancelledError(InterruptedError):
    pass


class SnapshotDurabilityError(OSError):
    """No subsequent product-file mutation is permitted on this attempt."""


class OriginalSnapshotFailureOwner(Protocol):
    """Original Core health sink; records real errors without lending SQL authority."""

    def record_existing_core_failure(self, error: BaseException) -> None: ...


def _durability_fault(error: BaseException) -> bool:
    if isinstance(error, BaseExceptionGroup):
        return any(_durability_fault(child) for child in error.exceptions)
    if isinstance(error, SnapshotDurabilityError):
        return True
    if isinstance(error, OSError):
        return error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT, errno.EROFS}
    if isinstance(error, sqlite3.Error):
        code = getattr(error, "sqlite_errorcode", None)
        return type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}
    return (
        isinstance(error, StoreError)
        and isinstance(error.__cause__, sqlite3.Error)
        and _durability_fault(error.__cause__)
    )


class DurabilityFailure:
    """One-way storage-failure latch shared with original mutating owners.

    A producer poisons it at the actual failed fsync/SQLite IOERR/FULL boundary, before its
    own cleanup can raise or group another failure. It grants no permission and has no reset.
    Ordinary cancellation/deadline expiry alone does not poison it.
    """

    __slots__ = ("_failed",)

    def __init__(self) -> None:
        self._failed = False

    @property
    def failed(self) -> bool:
        return self._failed

    def poison(self) -> None:
        self._failed = True


def _finish_cleanup(primary: BaseException | None, action: Callable[[], object]) -> None:
    """Run one retirement once, retaining its body failure and every cleanup failure."""
    try:
        action()
    except BaseException as cleanup:
        if primary is None or cleanup is primary:
            raise
        raise BaseExceptionGroup("operation and cleanup both failed", [primary, cleanup]) from None


@contextmanager
def _cleanup_after(action: Callable[[], object]) -> Iterator[None]:
    try:
        yield
    except BaseException as error:
        _finish_cleanup(error, action)
        raise
    else:
        action()


@contextmanager
def _managed[T](manager: AbstractContextManager[T]) -> Iterator[T]:
    """Preserve a body failure even when the original reader/snapshot exit also fails."""
    value = manager.__enter__()
    try:
        yield value
    except BaseException as error:
        exit_args = (type(error), error, error.__traceback__)
        _finish_cleanup(error, lambda: manager.__exit__(*exit_args))
        raise
    else:
        manager.__exit__(None, None, None)


class _Descriptor:
    def __init__(self, fd: int) -> None:
        self.value: int | None = fd

    @property
    def fd(self) -> int:
        if self.value is None:
            raise SnapshotError("descriptor already retired")
        return self.value

    def close(self) -> None:
        fd, self.value = self.value, None
        if fd is not None:
            os.close(fd)


@dataclass(frozen=True, slots=True)
class SnapshotBudget:
    clock: Clock
    deadline_ns: int
    cancellation: Event

    def __post_init__(self) -> None:
        if type(self.deadline_ns) is not int or self.deadline_ns < 0:
            raise ValueError("deadline_ns must be an absolute monotonic integer")

    def check(self) -> None:
        if self.cancellation.is_set():
            raise SnapshotCancelledError("snapshot operation cancelled")
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise SnapshotDeadlineError("snapshot absolute deadline expired")


@dataclass(frozen=True, slots=True)
class FileIdentity:
    device: int
    inode: int
    size_bytes: int
    modified_ns: int

    @classmethod
    def from_stat(cls, status: os.stat_result) -> FileIdentity:
        return cls(status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns)


class Directory:
    """A retained canonical, non-foreign-writable directory descriptor; never creates parents."""

    def __init__(self, path: Path, owner_uid: int, *, durability: DurableIO | None = None) -> None:
        self._durability = durability
        if not path.is_absolute() or str(path) != os.path.realpath(path):
            raise SnapshotError("snapshot directory must be its canonical absolute path")
        self.path, self.owner_uid = path, owner_uid
        try:
            self._descriptor = _Descriptor(os.open(path, _DIRECTORY_FLAGS))
        except BaseException as error:
            self.record_failure(error)
            raise
        try:
            # Native lifetime exclusion only; no Python mutex is held across directory I/O.
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            status = os.fstat(self.fd)
            if status.st_uid != owner_uid or status.st_mode & _FOREIGN_WRITE:
                raise SnapshotError("snapshot directory ownership or write permissions changed")  # noqa: TRY301 - close the opened directory fd on every refusal
            self.key = (status.st_dev, status.st_ino)
            self.check()
        except BaseException as error:
            self.record_failure(error)
            _finish_cleanup(error, self.close)
            raise

    @property
    def fd(self) -> int:
        return self._descriptor.fd

    def record_failure(self, error: BaseException) -> None:
        if self._durability is not None:
            self._durability.record_failure(error)

    def check(self) -> None:
        try:
            self._check_current()
        except BaseException as error:
            self.record_failure(error)
            raise

    def _check_current(self) -> None:
        held, named = os.fstat(self.fd), self.path.lstat()
        if (held.st_dev, held.st_ino) != self.key or (named.st_dev, named.st_ino) != self.key:
            raise SnapshotError("snapshot directory identity changed")
        if not stat.S_ISDIR(named.st_mode) or named.st_uid != self.owner_uid:
            raise SnapshotError("snapshot directory is no longer owned")
        if named.st_mode & _FOREIGN_WRITE or str(self.path) != os.path.realpath(self.path):
            raise SnapshotError("snapshot directory is no longer private and canonical")

    def close(self) -> None:
        try:
            self._descriptor.close()
        except BaseException as error:
            self.record_failure(error)
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _: type[BaseException] | None,
        error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        if error is not None:
            self.record_failure(error)
        _finish_cleanup(error, self.close)


def _entry(name: str) -> None:
    if type(name) is not str or name in {"", ".", ".."} or "/" in name or "\x00" in name:
        raise SnapshotError("one plain file name is required")


@dataclass(frozen=True, slots=True)
class SnapshotTarget:
    """The one already-created empty output file, retained through the copy owner's call."""

    directory: Directory
    name: str
    fd: int
    key: tuple[int, int]

    @property
    def path(self) -> Path:
        return self.directory.path / self.name

    def check(self) -> os.stat_result:
        self.directory.check()
        held = os.fstat(self.fd)
        named = os.stat(self.name, dir_fd=self.directory.fd, follow_symlinks=False)
        if (held.st_dev, held.st_ino) != self.key or (named.st_dev, named.st_ino) != self.key:
            raise SnapshotError("snapshot file identity changed")
        for seen in (held, named):
            if (
                not stat.S_ISREG(seen.st_mode)
                or seen.st_nlink != 1
                or seen.st_uid != self.directory.owner_uid
                or seen.st_mode & _FOREIGN_WRITE
                or seen.st_dev != self.directory.key[0]
            ):
                raise SnapshotError("snapshot file ownership, type, links or device changed")
        return held


class SnapshotSQLiteOwner(Protocol):
    """Implemented on the original Store, never by a caller-provided permission flag.

    vacuum_into validates its retained source owner/DatabaseFile, opens a separate source read
    connection, limits ATTACH to target, preserves source read-only behavior, applies the supplied
    progress/deadline check, and closes every connection before return. open_copy returns the
    original query-only ReaderConnection for the immutable detached copy (DELETE or WAL mode).
    """

    def vacuum_into(
        self,
        source: DatabaseFile,
        target: SnapshotTarget,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None: ...

    def open_copy(self, database: DatabaseFile, settings: DatabaseSettings) -> ReaderConnection: ...

    def retire_for_restore(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        """Join original readers/jobs and checkpoint/close any original SQLite handle.

        Return only with SQLite sidecars absent. A corrupt/unretired WAL cannot be discarded.
        Poison durability at an actual storage failure before any cleanup/grouping.
        """
        ...

    def release_restore_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        """Release kernel exclusion; on a durability fault do not rewrite its diagnostic record.

        The current WriterLock.release truncates that record. Its original owner needs the
        narrow non-mutating release hook for this error path; this leaf never reaches private FDs.
        """
        ...


class DurableIO(DurabilityFailure):
    """Attempt-local fsync poison. No automatic retry or file mutation after its first error."""

    def __init__(self, *, failure_owner: OriginalSnapshotFailureOwner | None = None) -> None:
        super().__init__()
        self._failure_owner = failure_owner

    def record_failure(self, error: BaseException) -> None:
        if self._failure_owner is not None:
            self._failure_owner.record_existing_core_failure(error)
        if _durability_fault(error):
            self.poison()

    def mutation(self) -> None:
        if self.failed:
            raise SnapshotError("attempt poisoned by a failed fsync")

    def sync(self, fd: int) -> None:
        self.mutation()
        try:
            os.fsync(fd)
        except OSError as error:
            self.record_failure(error)
            self.poison()
            raise SnapshotDurabilityError(error.errno, str(error)) from error


@contextmanager
def _opened(directory: Directory, name: str, *, create: bool = False) -> Iterator[SnapshotTarget]:
    try:
        _entry(name)
        directory.check()
        owner = _Descriptor(
            os.open(name, _CREATE_FLAGS if create else _READ_FLAGS, 0o600, dir_fd=directory.fd)
        )
        with _cleanup_after(owner.close):
            try:
                fd = owner.fd
                status = os.fstat(fd)
                target = SnapshotTarget(directory, name, fd, (status.st_dev, status.st_ino))
                target.check()
                yield target
            except BaseException as error:
                directory.record_failure(error)
                raise
    except BaseException as error:
        directory.record_failure(error)
        raise


@contextmanager
def _new_file(directory: Directory, name: str, io: DurableIO) -> Iterator[SnapshotTarget]:
    """Remove only this operation's unpublished inode on ordinary failure/cancellation."""
    with _opened(directory, name, create=True) as target:
        try:
            yield target
        except BaseException as error:
            io.record_failure(error)
            _finish_cleanup(error, lambda: _discard_unpublished(target, io))
            raise


def _discard_unpublished(target: SnapshotTarget, io: DurableIO) -> None:
    if io.failed:
        return
    try:
        named = os.stat(target.name, dir_fd=target.directory.fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if (named.st_dev, named.st_ino) != target.key:
        raise SnapshotError("owned cleanup refused: temporary name changed identity")
    target.directory.check()
    io.mutation()
    os.unlink(target.name, dir_fd=target.directory.fd)
    io.sync(target.directory.fd)


def _publish_new(target: SnapshotTarget, final: str, io: DurableIO, budget: SnapshotBudget) -> None:
    """Publish without overwriting an entry that appeared after the initial observation."""
    target.check()
    budget.check()
    io.mutation()
    os.link(
        target.name,
        final,
        src_dir_fd=target.directory.fd,
        dst_dir_fd=target.directory.fd,
        follow_symlinks=False,
    )
    _check_published_links(target, final)
    io.mutation()
    os.unlink(target.name, dir_fd=target.directory.fd)


def _check_published_links(target: SnapshotTarget, final: str) -> None:
    """The two transient names must still reach the actual held inode before unlinking either."""
    target.directory.check()
    held = os.fstat(target.fd)
    pending = os.stat(target.name, dir_fd=target.directory.fd, follow_symlinks=False)
    published = os.stat(final, dir_fd=target.directory.fd, follow_symlinks=False)
    for seen in (held, pending, published):
        if (
            (seen.st_dev, seen.st_ino) != target.key
            or not stat.S_ISREG(seen.st_mode)
            or seen.st_nlink != 2  # noqa: PLR2004 - exactly the pending and new final link
            or seen.st_uid != target.directory.owner_uid
            or seen.st_mode & _FOREIGN_WRITE
            or seen.st_dev != target.directory.key[0]
        ):
            raise SnapshotError("published links do not both identify the held owned inode")


def _write(fd: int, data: bytes, budget: SnapshotBudget) -> None:
    view = memoryview(data)
    while view:
        budget.check()
        count = os.write(fd, view)
        if count <= 0:
            raise OSError("snapshot write made no progress")
        view = view[count:]


def _digest(target: SnapshotTarget, budget: SnapshotBudget) -> str:
    before = FileIdentity.from_stat(target.check())
    digest, offset = hashlib.sha256(), 0
    while True:
        budget.check()
        chunk = os.pread(target.fd, _COPY_BYTES, offset)
        if not chunk:
            break
        digest.update(chunk)
        offset += len(chunk)
    if before != FileIdentity.from_stat(target.check()) or offset != before.size_bytes:
        raise SnapshotError("snapshot changed during digest")
    return digest.hexdigest()


def _settings_at(settings: DatabaseSettings, path: Path) -> DatabaseSettings:
    return DatabaseSettings(
        path=path,
        synchronous=settings.synchronous,
        busy_timeout_ms=settings.busy_timeout_ms,
        wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
    )


def _inspect_copy(
    database: DatabaseFile,
    settings: DatabaseSettings,
    expected: SchemaFact,
    kind: SnapshotKind,
    owner: SnapshotSQLiteOwner,
    budget: SnapshotBudget,
) -> DailySnapshotCheck | None:
    budget.check()
    with (
        _managed(owner.open_copy(database, _settings_at(settings, database.path))) as reader,
        _managed(reader.snapshot(budget.check)),
    ):
        if reader.query("PRAGMA quick_check") != [("ok",)]:
            raise SnapshotError("copy quick_check failed")
        if kind is not SnapshotKind.DAILY:
            return None
        integrity = reader.query("PRAGMA integrity_check")
        history = reader.query(
            "SELECT version,name,checksum,schema_sha256 FROM schema_migrations "
            "ORDER BY version DESC LIMIT 1"
        )
        if (
            history
            != [
                (
                    expected.version,
                    expected.migration_name,
                    expected.checksum,
                    expected.schema_sha256,
                )
            ]
            or schema_digest(reader) != expected.schema_sha256
        ):
            raise SnapshotError("copy schema does not match its observed source schema")
        tables = reader.query("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")
        counts: dict[str, int] = {}
        for row in tables:
            budget.check()
            name = row[0]
            if type(name) is not str:
                raise SnapshotError("copy table census is malformed")
            quoted = '"' + name.replace('"', '""') + '"'
            count = reader.query("SELECT count(*) FROM " + quoted)  # noqa: S608 - quoted schema identifier
            if len(count) != 1 or len(count[0]) != 1 or type(count[0][0]) is not int:
                raise SnapshotError("copy table row count is malformed")
            counts[name] = count[0][0]
        return DailySnapshotCheck(
            CheckStatus.OK if integrity == [("ok",)] else CheckStatus.FAILED,
            expected.version,
            expected.version,
            counts,
        )


@dataclass(frozen=True, slots=True)
class SnapshotResult:
    path: Path
    marker: SnapshotMarker


class SnapshotCompletion:
    """One call's output at durable publication, before its directory is retired.

    A result here does not turn a failed call into success. Retirement errors still propagate;
    the original caller can retain the completed work alongside those errors without retrying it.
    """

    __slots__ = ("_result",)

    def __init__(self) -> None:
        self._result: SnapshotResult | None = None

    @property
    def result(self) -> SnapshotResult | None:
        return self._result


def _require_source(source: DatabaseFile, settings: DatabaseSettings, expected: SchemaFact) -> None:
    if source.path != settings.path or source.path.name != CORE_DB_FILENAME:
        raise SnapshotError("snapshot source must be the original core.db")
    if expected.database_name != CORE_DB_FILENAME or source.problems():
        raise SnapshotError("source database identity or schema kind changed")


def create_snapshot(  # noqa: PLR0913 - explicit original source, schema, custody and immutable budget
    *,
    source: DatabaseFile,
    settings: DatabaseSettings,
    directory: Path,
    owner_uid: int,
    kind: SnapshotKind,
    created_utc_ms: int,
    expected_schema: SchemaFact,
    budget: SnapshotBudget,
    sqlite_owner: SnapshotSQLiteOwner | None,
    completion: SnapshotCompletion | None = None,
    failure_owner: OriginalSnapshotFailureOwner | None = None,
) -> SnapshotResult:
    """Copy and check the actual database; publish the bound COMPLETE marker last.

    An interrupted file without a marker remains incomplete. Failed-fsync files are retained
    untouched for owned recovery, and never get a COMPLETE marker from this operation.
    """
    if sqlite_owner is None:
        raise MissingSnapshotHookError("original Store VACUUM INTO/detached-reader hook is missing")
    _require_source(source, settings, expected_schema)
    name = snapshot_name(kind, created_utc_ms)
    pending, marker_pending = "." + name + ".pending", "." + name + ".marker-pending"
    budget.check()
    io = DurableIO(failure_owner=failure_owner)
    with Directory(directory, owner_uid, durability=io) as destination:
        if source.device != destination.key[0]:
            raise SnapshotError("snapshot publication requires the source filesystem")
        if any(os.path.lexists(destination.path / value) for value in (name, marker_name(name))):
            raise FileExistsError("snapshot or COMPLETE marker already exists")
        with _new_file(destination, pending, io) as target:
            try:
                sqlite_owner.vacuum_into(source, target, budget.check, durability=io)
            except (SnapshotCancelledError, SnapshotDeadlineError):
                raise
            except (OSError, sqlite3.Error):
                # The original copy owner must not retry an IOERR or failed SQLite sync;
                # retaining this incomplete file is safer than mutating it after that error.
                io.poison()
                raise
            _require_source(source, settings, expected_schema)
            target.check()
            database = resolve_database_file(target.path, create=False)
            daily = _inspect_copy(database, settings, expected_schema, kind, sqlite_owner, budget)
            digest = _digest(target, budget)
            marker = SnapshotMarker(
                name, kind, created_utc_ms, target.check().st_size, digest, CheckStatus.OK, daily
            )
            budget.check()
            io.sync(target.fd)
            target.check()
            destination.check()
            _publish_new(target, name, io, budget)
        io.sync(destination.fd)
        with _new_file(destination, marker_pending, io) as marker_file:
            _write(marker_file.fd, encode_marker(marker), budget)
            io.sync(marker_file.fd)
            marker_file.check()
            destination.check()
            budget.check()
            _publish_new(marker_file, marker_name(name), io, budget)
        io.sync(destination.fd)
        result = SnapshotResult(directory / name, marker)
        if completion is not None:
            # This original publisher alone records its output at the durable boundary.
            completion._result = result  # noqa: SLF001 - closed per-call publication output
        return result


def _read_marker(directory: Directory, name: str, budget: SnapshotBudget) -> SnapshotMarker:
    with _opened(directory, marker_name(name)) as target:
        before = FileIdentity.from_stat(target.check())
        budget.check()
        data = os.pread(target.fd, MARKER_MAX_BYTES + 1, 0)
        marker = decode_marker(data)
        if marker.name != name or before != FileIdentity.from_stat(target.check()):
            raise SnapshotError("COMPLETE marker identity changed")
        return marker


def verify_snapshot(
    *,
    directory: Directory,
    name: str,
    settings: DatabaseSettings,
    expected_schema: SchemaFact,
    budget: SnapshotBudget,
    sqlite_owner: SnapshotSQLiteOwner,
) -> SnapshotMarker:
    """Fresh marker, file identity, full digest and database checks; never cached permission."""
    marker = _read_marker(directory, name, budget)
    parse_snapshot_name(name, kind=marker.kind)
    with _opened(directory, name) as target:
        if target.check().st_size != marker.size_bytes or _digest(target, budget) != marker.sha256:
            raise SnapshotError("snapshot bytes do not match their current COMPLETE marker")
        database = resolve_database_file(target.path, create=False)
        daily = _inspect_copy(
            database, settings, expected_schema, marker.kind, sqlite_owner, budget
        )
        if daily != marker.daily_check:
            raise SnapshotError("snapshot daily observations changed")
        target.check()
    return marker


def _copy_file(source: SnapshotTarget, target: SnapshotTarget, budget: SnapshotBudget) -> None:
    before = FileIdentity.from_stat(source.check())
    offset = 0
    while True:
        budget.check()
        data = os.pread(source.fd, _COPY_BYTES, offset)
        if not data:
            break
        _write(target.fd, data, budget)
        offset += len(data)
    if before != FileIdentity.from_stat(source.check()) or offset != before.size_bytes:
        raise SnapshotError("source changed during owned copy")


def restore_snapshot(
    *,
    directory: Path,
    name: str,
    settings: DatabaseSettings,
    expected_schema: SchemaFact,
    owner_uid: int,
    budget: SnapshotBudget,
    sqlite_owner: SnapshotSQLiteOwner | None,
) -> Path:
    """SW-5: exclude the actual Core writer, preserve the prior DB, then replace atomically.

    The original owner must retire its readers/jobs and sidecars. A WAL is never renamed or
    discarded as if it were detached from its database. The prior file is copied and fsynced
    before replacing main; a crash leaves either complete main and a preserved prior copy.
    """
    if sqlite_owner is None:
        raise MissingSnapshotHookError(
            "original Store stopped-core retirement/read hook is missing"
        )
    if settings.path.name != CORE_DB_FILENAME:
        raise SnapshotError("restore destination must be the original core.db")
    budget.check()
    io = DurableIO()
    with (
        Directory(directory, owner_uid) as snapshots,
        Directory(settings.path.parent, owner_uid) as state,
    ):
        marker = verify_snapshot(
            directory=snapshots,
            name=name,
            settings=settings,
            expected_schema=expected_schema,
            budget=budget,
            sqlite_owner=sqlite_owner,
        )
        if snapshots.key[0] != state.key[0]:
            raise SnapshotError("restore publication must stay on the same filesystem")
        lock = WriterLock(settings.path, budget.clock)
        lock.acquire(create_database=False)
        with _cleanup_after(
            lambda: sqlite_owner.release_restore_lock(lock, durability_failed=io.failed)
        ):
            database = lock.database
            if database is None or not lock.verify_still_held():
                raise SnapshotError("existing core.db and kernel exclusion are required")
            sqlite_owner.retire_for_restore(database, lock, budget.check, durability=io)
            if database.problems() or any(
                os.path.lexists(path) for path in sqlite_sidecar_paths(database.path)
            ):
                raise MissingSnapshotHookError(
                    "original Store must checkpoint/close all SQLite sidecars"
                )
            return _replace_stopped(snapshots, name, marker, state, database, budget, lock, io=io)


def _replace_stopped(  # noqa: PLR0913 - original file/kernel custody plus one shared poison latch
    snapshots: Directory,
    name: str,
    marker: SnapshotMarker,
    state: Directory,
    database: DatabaseFile,
    budget: SnapshotBudget,
    lock: WriterLock,
    *,
    io: DurableIO,
) -> Path:
    staged, prior = ".core.restore-" + name, ".core.before-" + name
    with _opened(snapshots, name) as source, _new_file(state, staged, io) as replacement:
        _copy_file(source, replacement, budget)
        if _digest(replacement, budget) != marker.sha256:
            raise SnapshotError("restored staging copy differs from the COMPLETE snapshot")
        io.sync(replacement.fd)
        with _opened(state, database.path.name) as current, _new_file(state, prior, io) as backup:
            if current.key != database.key:
                raise SnapshotError("core.db changed after kernel exclusion")
            _copy_file(current, backup, budget)
            io.sync(backup.fd)
        io.sync(state.fd)
        budget.check()
        if not lock.verify_still_held() or database.problems():
            raise SnapshotError("stopped-core exclusion changed before restore publication")
        replacement.check()
        state.check()
        budget.check()
        io.mutation()
        os.replace(staged, database.path.name, src_dir_fd=state.fd, dst_dir_fd=state.fd)
        io.sync(state.fd)
    return state.path / prior


def checkpoint_on_graceful_stop(
    writer: WriterConnection, budget: SnapshotBudget
) -> CheckpointResult:
    """Use only the existing owner writer's TRUNCATE method; no idle job or extra writer."""
    budget.check()
    if not writer.lock_still_held():
        raise SnapshotError("original Store writer lock is no longer held")
    return writer.checkpoint(CheckpointMode.TRUNCATE)
