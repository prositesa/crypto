"""OS-level writer lock of one database file (ARCHITECTURE.md AR-D-07 SW-1 and SW-5).

Exactly one handle at a time may hold the lock of ``core.db`` or of ``market.db``. Every
read-write open goes through ``WriterLock.acquire`` first, in ``core`` and in ``core --emergency``
(which also takes the D-01 single-instance lock) and in any maintenance tool (SW-5: ``ctl
restore`` and by-hand migrations run only while ``core`` is stopped, because they cannot get this
lock while it runs).

Mechanism (Linux, the only platform since the decision of 2026-10-15; Linux port task L3):
``fcntl.flock(LOCK_EX | LOCK_NB)`` on the sidecar file ``<database>.writer-lock``. The kernel owns
the truth:

* a ``flock`` lock belongs to the open file description, so a second acquisition is refused even
  from the same process: a second ``WriterLock`` object opens the sidecar again, gets a
  description of its own, and the kernel refuses it while the first one holds the lock;
* the kernel releases it when the last descriptor of that description is closed. That is part of
  the holder's death however it dies (SIGKILL, a crash, the OOM killer) and happens before the
  death is reported to anyone, so a stale lock file never blocks the next start. The descriptor
  is opened ``O_CLOEXEC``: a program the holder starts would otherwise inherit it and keep the
  lock after the holder has died;
* the lock is advisory and covers the whole file, so the diagnostic record can be read while the
  lock is held.

Never ``fcntl.lockf`` or ``F_SETLK``: those POSIX record locks belong to the PROCESS. A second
``WriterLock`` of the same process would be granted, and closing ANY descriptor of the file in
that process drops them all, so the probe of ``verify_still_held`` would silently give away the
lock it checks. For the same reason only the sidecar is ever opened here, never the database
file: SQLite holds POSIX record locks on the database file, and closing any descriptor of that
file in this process would drop them (sqlite.org "How To Corrupt An SQLite Database File", 2.2).

The sidecar is the SIBLING of the database file, in the same directory: a directory bind mount
that gives the directory a second path reaches the same sidecar (one inode, one lock). It is named
after the CANONICAL path of the database file (``database_file.resolve_database_file``, which
refuses a symbolic link, a ``..`` segment, a hard link and a file bind mount, because a second
name of the file would otherwise get its own lock). The sidecar itself is opened ``O_NOFOLLOW``
(a symbolic link planted on its name is refused), must be a regular file with exactly ONE name,
is created owner-only (``WRITER_LOCK_FILE_MODE``: an account that could open it could take the
lock and keep ``core`` from starting), and must still be the file under its name once the lock is
held: a sidecar replaced in between would leave this process holding the lock of a file that
nobody else opens.

One name, because ``O_NOFOLLOW`` stops only a symbolic link: a hard link of ANOTHER file planted on
the sidecar name (``os.link(market.db, core.db.writer-lock)`` needs nothing but write access to
the directory) opens as a regular file, and taking the lock writes the record into it, so the
first open would truncate that other file (review finding SA-1: ``market.db`` lost every row). A
sidecar with ``st_nlink != 1`` is therefore refused before it is locked, read or truncated, a link
made while it is being locked is refused once the lock is held, one made later makes
``verify_still_held`` answer False (the lock no longer provably guards only this database), and
``release`` never truncates a file that has another name.

Restarts and the emergency path. The kernel frees the lock of a dead holder at once, but a holder
that is still dying (blocked in uninterruptible I/O on the disk, it ends only when that I/O does)
still holds it. Every restart and ``core --emergency`` path must therefore call
``open_writer(wait_for_dead_holder=True)``: at most ``WRITER_LOCK_ATTEMPTS`` attempts,
``WRITER_LOCK_RETRY_INTERVAL_NS`` apart on the injected ``LockWaiter`` (never ``time.sleep``),
ending in ``WriterLockHeldError`` when the holder is alive. Only a refusal that survives the wait
means "another instance is running".

The diagnostic record (pid, acquisition time) is written after the lock is held and blanked on a
clean release. A record found while the lock is free means the previous holder did not release
cleanly. It is DIAGNOSTIC ONLY: it is never used to decide whether the lock is free, and a clean
exit is not proven by a blank record (a power loss can lose the blanking or the writing of the
record). Recovery after a start must run unconditionally, whatever ``previous_exit_unclean`` says.
"""

import contextlib
import errno
import fcntl
import json
import os
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Protocol, Self

from pydantic import BaseModel, ConfigDict, ValidationError

from trader.store.constants import (
    HOLDER_RECORD_MAX_BYTES,
    WRITER_LOCK_ATTEMPTS,
    WRITER_LOCK_FILE_MODE,
    WRITER_LOCK_RETRY_INTERVAL_NS,
    WRITER_LOCK_SUFFIX,
)
from trader.store.database_file import (
    DatabaseFile,
    require_initial_core_path,
    resolve_database_file,
)
from trader.store.errors import StoreError, StoreRefusal, WriterLockHeldError
from trader_domain.clock import NS_PER_S, Clock

# flock(2): a lock held through another open file description is EWOULDBLOCK (EAGAIN on Linux).
# Any other error proves nothing about the holder.
_CONTENTION_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})
_EXCLUSIVE = fcntl.LOCK_EX | fcntl.LOCK_NB
# The sidecar: read-write (the record is written into it), created when missing, never through a
# symbolic link, never inherited by a program this process starts.
_SIDECAR_FLAGS = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
# A second look at the sidecar (the probe, the holder record): flock needs no write access, and a
# look never creates the file.
_LOOK_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
# What a lock file holds when nobody wrote a record: nothing, or padding (NUL, white space).
_BLANK_RECORD_BYTES = b"\x00 \r\n\t"


class LockWaiter(Protocol):
    """The pause between two attempts of a waiting ``acquire``. Injected, so that a test decides
    what happens during the wait and no logic of the lock ever sleeps."""

    def wait_ns(self, duration_ns: int) -> None:
        """Return after ``duration_ns`` nanoseconds (a test double may return at once)."""
        ...


class ExistingCoreFailure(Protocol):
    """One-way physical failure evidence owned by the existing-Core opener."""

    @property
    def failed(self) -> bool: ...

    def record(self, error: BaseException) -> None: ...

    def poison(self, error: BaseException) -> None: ...


class EventLockWaiter:
    """The real pause: a timed wait on an event that nobody sets. The timeout alone bounds it
    (the clock rule bans ``time.sleep``; ruff TID251)."""

    def __init__(self) -> None:
        """Create the private event."""
        self._never_set = threading.Event()

    def wait_ns(self, duration_ns: int) -> None:
        """Wait ``duration_ns`` nanoseconds."""
        self._never_set.wait(duration_ns / NS_PER_S)


class HolderInfo(BaseModel):
    """What a holder wrote into the lock file. Diagnostic only; may be stale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pid: int
    acquired_ts_utc_ns: int


class LockAcquisition(BaseModel):
    """Result of a successful ``acquire``.

    ``previous_exit_unclean`` is DIAGNOSTIC ONLY: it says the lock file still carried a record
    when the lock was taken. A blank record does not prove a clean exit (power loss), so recovery
    must run unconditionally and never be skipped because this is False.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    previous_exit_unclean: bool
    previous_holder: HolderInfo | None


def lock_path_for(database_path: Path) -> Path:
    """Path of the writer-lock sidecar of exactly ``database_path`` (as spelled).

    ``WriterLock`` applies this to the canonical path of the database file, so callers that want
    the sidecar of an existing database use ``WriterLock.path`` after ``acquire`` or pass the
    canonical path (``resolve_database_file``).
    """
    return database_path.with_name(database_path.name + WRITER_LOCK_SUFFIX)


def _parse_record(raw: bytes) -> HolderInfo | None:
    """Parse a diagnostic record; None for empty, partial or foreign content."""
    if not raw.strip(_BLANK_RECORD_BYTES):
        return None
    try:
        return HolderInfo.model_validate(json.loads(raw.decode("utf-8")))
    except (ValueError, ValidationError):
        return None


def _read_holder(path: Path) -> HolderInfo | None:
    """Read the diagnostic record of the lock file at ``path``; None when unreadable."""
    try:
        fd = os.open(path, _LOOK_FLAGS)
    except OSError:
        return None
    try:
        raw = os.read(fd, HOLDER_RECORD_MAX_BYTES)
    except OSError:
        return None
    finally:
        os.close(fd)
    return _parse_record(raw)


def _names_problem(count: int) -> str:
    return (
        f"has {count} names (a hard link): it may be another file under a second name, so it is "
        "never locked, read or truncated as a lock file (SW-1)"
    )


def _sidecar_problem(status: os.stat_result) -> str | None:
    """Why the file behind a sidecar descriptor cannot be the lock file, or None."""
    if not stat.S_ISREG(status.st_mode):
        return "is not a regular file"
    if status.st_nlink != 1:
        return _names_problem(status.st_nlink)
    return None


def _open_sidecar(path: Path) -> int:
    """Open (create when missing) the sidecar at ``path``: a regular file with exactly one name,
    checked before anything locks, reads or truncates it (module docstring)."""
    try:
        fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot open lock file {path}: {exc}") from exc
    try:
        status = os.fstat(fd)
    except OSError as exc:
        os.close(fd)
        raise StoreError(
            StoreRefusal.OPEN_FAILED, f"cannot examine lock file {path}: {exc}"
        ) from exc
    problem = _sidecar_problem(status)
    if problem is not None:
        os.close(fd)
        raise StoreError(StoreRefusal.PATH_INVALID, f"lock file {path} {problem}")
    return fd


def _require_name_leads_to(fd: int, path: Path) -> None:
    """With the lock held: ``path`` must still name the locked file (no swap in between), and
    that file must still have one name (no hard link made in between)."""
    try:
        locked = os.fstat(fd)
        named = path.lstat()
    except OSError as exc:
        raise StoreError(
            StoreRefusal.OPEN_FAILED, f"cannot examine lock file {path}: {exc}"
        ) from exc
    if (named.st_dev, named.st_ino) != (locked.st_dev, locked.st_ino):
        raise StoreError(
            StoreRefusal.PATH_INVALID, f"lock file {path} was replaced while it was being locked"
        )
    if locked.st_nlink != 1:
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"lock file {path} {_names_problem(locked.st_nlink)}; the link was made while it was "
            "being locked",
        )


class WriterLock:
    """The exclusive writer lock of one database file. Not thread-safe; one owner."""

    def __init__(self, database_path: Path, clock: Clock, waiter: LockWaiter | None = None) -> None:
        """Prepare the lock of ``database_path``; nothing is touched until ``acquire``.

        ``waiter`` makes the pause of a waiting ``acquire`` (``EventLockWaiter`` when None).
        """
        self._database_path = database_path
        self._path = lock_path_for(database_path)
        self._clock = clock
        self._waiter: LockWaiter = EventLockWaiter() if waiter is None else waiter
        self._fd: int | None = None
        self._database: DatabaseFile | None = None
        self._existing_core_failure: ExistingCoreFailure | None = None
        self._existing_core_kernel_owned = False
        self._existing_core_record_written = False
        self._existing_core_release_attempted = False
        self._existing_core_release_errors: list[BaseException] = []

    @property
    def path(self) -> Path:
        """Path of the sidecar lock file.

        Before ``acquire`` this is the sidecar of the path as spelled; ``acquire`` replaces it by
        the sidecar of the canonical path of the database file.
        """
        return self._path

    @property
    def database(self) -> DatabaseFile | None:
        """Canonical path and identity of the guarded database file; None until acquired."""
        return self._database

    @property
    def held(self) -> bool:
        """True between a successful ``acquire`` and ``release``."""
        return self._fd is not None

    def acquire(
        self, *, wait_for_dead_holder: bool = False, create_database: bool = True
    ) -> LockAcquisition:
        """Take the lock or raise ``WriterLockHeldError`` (fail closed on any doubt).

        The database file is resolved first (``resolve_database_file``: it is created empty when it
        does not exist, a second name, a link or a plain-name violation is refused), and the
        sidecar is the one of its canonical path, so every accepted spelling of the file reaches
        the same lock.

        ``create_database=False`` is for ``core --emergency`` (P5 E16), which takes this same
        single-instance lock WITHOUT creating or opening the database: an existing file is only
        examined (never opened, as always); a MISSING file is neither created nor guarded, and
        the sidecar is the one of the spelled path, which the name checks of
        ``resolve_database_file`` have just proven to be its own canonical path (a ``core``
        started later creates the file there and reaches this very sidecar). ``database`` then
        stays None.

        Without ``wait_for_dead_holder`` the lock is tried once and the call never waits. With it
        the lock is tried up to ``WRITER_LOCK_ATTEMPTS`` times, ``WRITER_LOCK_RETRY_INTERVAL_NS``
        apart on the injected waiter, so that a holder that is still dying has time to end. Every
        restart and emergency path passes True (module docstring).
        """
        if self._fd is not None:
            raise StoreError(StoreRefusal.WRITER_ALREADY_OPEN, f"{self._path} is already held")
        database: DatabaseFile | None
        try:
            database = resolve_database_file(self._database_path, create=create_database)
        except StoreError as exc:
            if create_database or exc.refusal is not StoreRefusal.DATABASE_MISSING:
                raise
            database = None
        path = lock_path_for(self._database_path if database is None else database.path)
        fd = _open_sidecar(path)
        try:
            self._lock(fd, path, attempts=WRITER_LOCK_ATTEMPTS if wait_for_dead_holder else 1)
        except BaseException:
            os.close(fd)
            raise
        try:
            _require_name_leads_to(fd, path)
            if database is not None:
                self._require_file_unchanged(database)
            previous = self._take_over_record(fd)
        except BaseException:
            self._unlock_and_close(fd)
            raise
        self._fd = fd
        self._path = path
        self._database = database
        return previous

    def _lock(self, fd: int, path: Path, *, attempts: int) -> None:
        """``flock`` the sidecar: ``attempts`` tries at most, the injected pause between two."""
        contention: OSError | None = None
        for attempt in range(attempts):
            if attempt:
                self._waiter.wait_ns(WRITER_LOCK_RETRY_INTERVAL_NS)
            try:
                fcntl.flock(fd, _EXCLUSIVE)
            except OSError as exc:
                if exc.errno not in _CONTENTION_ERRNOS:
                    raise StoreError(
                        StoreRefusal.OPEN_FAILED, f"cannot lock {path}: {exc}"
                    ) from exc
                contention = exc
            else:
                return
        holder = _read_holder(path)
        raise WriterLockHeldError(
            f"{path} is locked by another handle (holder record: {holder})", holder
        ) from contention

    def acquire_existing_core(
        self,
        *,
        wait_for_dead_holder: bool,
        check: Callable[[], None],
        deadline_ns: int,
        failure: ExistingCoreFailure,
    ) -> LockAcquisition:
        """Guard a proven existing Core; missing Core never opens a sidecar.

        A valid existing Core may need its original diagnostic sidecar created.
        The emergency opener's missing-database allowance is not used here.
        """
        if self._fd is not None or self._existing_core_release_errors:
            raise StoreError(StoreRefusal.WRITER_ALREADY_OPEN, "existing Core lock has custody")
        if self._database_path.name != "core.db" or type(deadline_ns) is not int:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "existing Core deadline required")
        self._existing_core_failure = failure

        def current() -> None:
            check()
            if self._clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("existing Core startup deadline expired")

        current()
        database = resolve_database_file(self._database_path, create=False)
        self._require_file_unchanged(database)
        current()
        path = lock_path_for(database.path)
        try:
            # The descriptor becomes owned before fstat/flock or a diagnostic write.
            fd = os.open(path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)
            self._fd, self._path, self._database = fd, path, database
            self._check_existing_core_sidecar(fd, database.device)
            self._lock_existing_core(
                fd, path, current, deadline_ns, wait_for_dead_holder=wait_for_dead_holder
            )
            current()
            _require_name_leads_to(fd, path)
            self._require_file_unchanged(database)
            previous = self._take_over_existing_core_record(fd, current, failure)
            current()
            self._require_file_unchanged(database)
        except BaseException as error:
            failure.record(error)
            try:
                self.release_existing_core(durability_failed=failure.failed)
            except BaseException as cleanup:  # noqa: BLE001 -- Retain the primary and the actual close error.
                raise BaseExceptionGroup(
                    "existing Core lock acquisition and cleanup failed", [error, cleanup]
                ) from None
            raise
        else:
            return previous

    @staticmethod
    def _check_existing_core_sidecar(fd: int, device: int) -> None:
        status = os.fstat(fd)
        if (
            _sidecar_problem(status) is not None
            or status.st_uid != os.geteuid()
            or status.st_dev != device
        ):
            raise StoreError(StoreRefusal.PATH_INVALID, "existing Core sidecar identity refused")

    def acquire_initial_core(
        self,
        *,
        wait_for_dead_holder: bool,
        check: Callable[[], None],
        deadline_ns: int,
        failure: ExistingCoreFailure,
    ) -> None:
        """Exclude native writers of an absent Core without changing a holder record.

        The Store's subsequent O_EXCL is the creation decision. Until it succeeds,
        neither this operation nor its retirement truncates an existing sidecar.
        """
        if self._fd is not None or self._existing_core_release_errors:
            raise StoreError(StoreRefusal.WRITER_ALREADY_OPEN, "initial Core lock has custody")
        if type(deadline_ns) is not int:
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial Core deadline required")
        self._existing_core_failure = failure

        def current() -> None:
            check()
            if self._clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("initial Core deadline expired")

        current()
        path = require_initial_core_path(self._database_path)
        device = path.parent.stat().st_dev
        try:
            self._fd = os.open(self._path, _SIDECAR_FLAGS, WRITER_LOCK_FILE_MODE)
            self._check_existing_core_sidecar(self._fd, device)
            self._lock_existing_core(
                self._fd,
                self._path,
                current,
                deadline_ns,
                wait_for_dead_holder=wait_for_dead_holder,
            )
            current()
            _require_name_leads_to(self._fd, self._path)
            require_initial_core_path(path)
        except BaseException as error:
            failure.record(error)
            try:
                self.release_existing_core(durability_failed=failure.failed)
            except BaseException as cleanup:  # noqa: BLE001 -- Keep original refusal and uncertain lock retirement.
                raise BaseExceptionGroup(
                    "initial Core exclusion and cleanup failed", [error, cleanup]
                ) from None
            raise

    def bind_initial_core(
        self, database: DatabaseFile, *, check: Callable[[], None]
    ) -> LockAcquisition:
        """Bind the actual exclusively created file before publishing our diagnostic record."""
        fd, failure = self._fd, self._existing_core_failure
        if (
            fd is None
            or failure is None
            or not self._existing_core_kernel_owned
            or self._database is not None
            or database.path != self._database_path
        ):
            raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial Core exclusion required")
        check()
        self._check_existing_core_sidecar(fd, database.device)
        _require_name_leads_to(fd, self._path)
        self._require_file_unchanged(database)
        self._database = database
        result = self._take_over_existing_core_record(fd, check, failure)
        check()
        self._require_file_unchanged(database)
        return result

    def _lock_existing_core(
        self,
        fd: int,
        path: Path,
        check: Callable[[], None],
        deadline_ns: int,
        *,
        wait_for_dead_holder: bool,
    ) -> None:
        attempts = WRITER_LOCK_ATTEMPTS if wait_for_dead_holder else 1
        contention: OSError | None = None
        for attempt in range(attempts):
            check()
            if attempt:
                remaining = deadline_ns - self._clock.monotonic_ns()
                if remaining <= 0:
                    check()
                self._waiter.wait_ns(min(WRITER_LOCK_RETRY_INTERVAL_NS, remaining))
                check()
            try:
                fcntl.flock(fd, _EXCLUSIVE)
            except OSError as error:
                if error.errno not in _CONTENTION_ERRNOS:
                    raise
                contention = error
            else:
                self._existing_core_kernel_owned = True
                return
        raise WriterLockHeldError(
            "existing Core writer lock held", _read_holder(path)
        ) from contention

    def _take_over_existing_core_record(
        self, fd: int, check: Callable[[], None], failure: ExistingCoreFailure
    ) -> LockAcquisition:
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, HOLDER_RECORD_MAX_BYTES)
        previous = _parse_record(raw)
        record = HolderInfo(pid=os.getpid(), acquired_ts_utc_ns=self._clock.now_utc_ns())
        body = record.model_dump_json().encode("utf-8")
        check()
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        self._existing_core_record_written = True
        check()
        if os.write(fd, body) != len(body):
            raise OSError(errno.EIO, "short existing Core lock record write")
        check()
        try:
            os.fsync(fd)
        except BaseException as error:
            failure.poison(error)
            raise
        return LockAcquisition(
            previous_exit_unclean=bool(raw.strip(_BLANK_RECORD_BYTES)), previous_holder=previous
        )

    @property
    def existing_core_debt(self) -> bool:
        """An actual held or uncertain descriptor, never a retirement grant."""
        return self._fd is not None

    def release_existing_core(self, *, durability_failed: bool) -> None:
        """Retire this descriptor once; a failed sync never permits record mutation."""
        failure = self._existing_core_failure
        fd = self._fd
        if fd is None:
            return
        if self._existing_core_release_attempted:
            raise BaseExceptionGroup(
                "existing Core lock close remains uncertain", self._existing_core_release_errors
            )
        self._existing_core_release_attempted = True
        errors: list[BaseException] = []
        if (
            self._existing_core_kernel_owned
            and self._existing_core_record_written
            and not durability_failed
        ):
            try:
                if os.fstat(fd).st_nlink == 1:
                    os.ftruncate(fd, 0)
            except BaseException as error:  # noqa: BLE001 -- Do not skip descriptor retirement after a record failure.
                errors.append(error)
                if failure is not None:
                    failure.record(error)
        # Closing the original descriptor releases its flock. Never unlock first
        # and then leave an ambiguous live descriptor available to another writer.
        try:
            os.close(fd)
        except BaseException as error:  # noqa: BLE001 -- Preserve uncertain physical descriptor ownership.
            errors.append(error)
            if failure is not None:
                failure.record(error)
        else:
            self._fd = None
            self._database = None
            self._existing_core_kernel_owned = False
        self._existing_core_release_errors.extend(errors)
        if errors:
            raise BaseExceptionGroup("existing Core lock retirement failed", errors)

    @staticmethod
    def _require_file_unchanged(database: DatabaseFile) -> None:
        """With the lock held: the file must still be the one that was resolved (no race)."""
        problems = database.problems()
        if problems:
            raise StoreError(StoreRefusal.PATH_INVALID, f"{database.path}: " + "; ".join(problems))

    def database_problems(self) -> list[str]:
        """Differences between the database file now and the file this lock was taken for, and
        a lock file that has gained a second name.

        A hard link made while the lock is held is the case this exists for: the lock is still
        held, but a second name now reaches the file past it (SW-1). The ``-wal`` and ``-shm``
        files are judged with the database file (``DatabaseFile.problems``).
        """
        if self._database is None or self._fd is None:
            return ["the writer lock is not held, so the database file is not guarded"]
        found = self._database.problems()
        try:
            names = os.fstat(self._fd).st_nlink
        except OSError as exc:
            return [*found, f"lock file {self._path} cannot be examined ({exc})"]
        if names != 1:
            found.append(f"lock file {self._path.name} {_names_problem(names)}")
        return found

    def _take_over_record(self, fd: int) -> LockAcquisition:
        """Read the previous record, then write ours. Called with the lock held."""
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, HOLDER_RECORD_MAX_BYTES)
        previous = _parse_record(raw)
        unclean = bool(raw.strip(_BLANK_RECORD_BYTES))
        record = HolderInfo(pid=os.getpid(), acquired_ts_utc_ns=self._clock.now_utc_ns())
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, record.model_dump_json().encode("utf-8"))
        # Best effort to make the record survive a power loss; it stays diagnostic only.
        os.fsync(fd)
        return LockAcquisition(previous_exit_unclean=unclean, previous_holder=previous)

    def verify_still_held(self) -> bool:
        """Try to take the same lock through a second open of the sidecar; True only when the
        kernel refuses it.

        A refusal because of contention proves the lock is still held (by this object). The probe
        opens the SIDECAR only, never the database file (module docstring), and it must reach the
        very file this object locked: a sidecar replaced under its name, or one that has gained a
        second name (hard link), means the lock no longer provably guards this database alone,
        and False is returned without probing. If the probe gets the lock, ours was lost: the
        probe lock is dropped again and False is returned. Any other error of the probe proves
        nothing, so the answer is False as well (fail closed: an unverified lock is not reported
        as held).
        """
        if self._fd is None:
            return False
        try:
            probe = os.open(self._path, _LOOK_FLAGS)
        except OSError:
            return False
        try:
            return self._reaches_the_sidecar(probe) and self._probe_is_refused(probe)
        except OSError:
            return False
        finally:
            os.close(probe)

    def _reaches_the_sidecar(self, probe: int) -> bool:
        """The probe opened the very file this object locked, and that file has one name."""
        if self._fd is None:
            return False
        held = os.fstat(self._fd)
        seen = os.fstat(probe)
        same = (seen.st_dev, seen.st_ino) == (held.st_dev, held.st_ino)
        return same and held.st_nlink == 1

    @staticmethod
    def _probe_is_refused(probe: int) -> bool:
        """``flock`` through ``probe``: True when refused for contention, else False."""
        try:
            fcntl.flock(probe, _EXCLUSIVE)
        except OSError as exc:
            return exc.errno in _CONTENTION_ERRNOS
        fcntl.flock(probe, fcntl.LOCK_UN)
        return False

    def release(self) -> None:
        """Blank the record, unlock and close. Idempotent.

        The record is blanked only while the sidecar still has one name: a file that has gained
        another name is never truncated (module docstring); its record then stays, which the next
        start reads as an unclean exit (diagnostic only).
        """
        if self._existing_core_failure is not None:
            self.release_existing_core(durability_failed=self._existing_core_failure.failed)
            return
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if os.fstat(fd).st_nlink == 1:
                os.ftruncate(fd, 0)
        finally:
            self._unlock_and_close(fd)

    def release_after_durability_failure(self) -> None:
        """Retire only the retained kernel FD after failed disk synchronization.

        The diagnostic record stays unchanged: no truncate, write, fsync, renewal,
        replacement or lock takeover is attempted. Closing this owned description
        releases the kernel flock. Normal release() keeps its existing behavior.
        """
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)

    @staticmethod
    def _unlock_and_close(fd: int) -> None:
        """Unlock (best effort: closing the last descriptor releases it anyway) and close."""
        try:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self) -> Self:
        """Context manager entry: acquire without waiting."""
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Context manager exit: release."""
        self.release()
