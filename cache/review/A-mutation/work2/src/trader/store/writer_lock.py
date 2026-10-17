"""OS-level writer lock of one database file (ARCHITECTURE.md AR-D-07 SW-1 and SW-5).

Exactly one handle at a time may hold the lock of ``core.db`` or of ``market.db``. Every
read-write open goes through ``WriterLock.acquire`` first, in ``core`` and in ``core --emergency``
(which also takes the D-01 single-instance lock) and in any maintenance tool (SW-5: ``ctl
restore`` and by-hand migrations run only while ``core`` is stopped, because they cannot get this
lock while it runs).

Mechanism: one byte at ``LOCK_REGION_OFFSET`` of the sidecar file ``<database>.writer-lock`` is
locked with ``msvcrt.locking`` (Win32 ``LockFile``). Windows owns the truth:

* the lock belongs to the open file handle, so a second acquisition is refused even from the same
  process (a second ``WriterLock`` object for the same file cannot succeed while the first holds
  it);
* the OS releases it when the holder dies, however it dies (kill, crash, power loss): a stale lock
  file never blocks the next start. Measured (docs/evidence/step-1b/ar-vp-experiments.md): once
  the dead process object is signalled, the next attempt succeeds at once (200 of 200 in one
  experiment; 143 of 200 in another, see below). The Win32 documentation of ``LockFile`` says the
  unlock time "depends upon available system resources", which is why ``wait_for_dead_holder``
  exists;
* the lock byte lies far beyond the diagnostic record, so other processes can read the record
  while the byte is locked.

The sidecar is named after the CANONICAL path of the database file, not after the spelling the
caller used (``database_file.resolve_database_file``): ``core.db.``, ``CORE.DB``, the 8.3 short
name and a path through a junction all reach the same sidecar, and a file with a second name (an
NTFS hard link) is refused, because a second name would otherwise get its own lock.

Restarts and the emergency path. A process that was killed a moment ago may still hold the byte for
a short time (review finding SWSC-15: after a hard kill of the launcher process the first attempt
was refused in 7 of 100 runs and the lock was free again within 57 ms). Every restart and
``core --emergency`` path must therefore call ``open_writer(wait_for_dead_holder=True)``; the wait
is bounded (ten attempts one second apart) and ends in ``WriterLockHeldError`` when the holder is
alive. Only a refusal that survives the wait means "another instance is running".

The diagnostic record (pid, acquisition time) is written after the lock is held and blanked on a
clean release. A record found while the lock is free means the previous holder did not release
cleanly. It is DIAGNOSTIC ONLY: it is never used to decide whether the lock is free, and a clean
exit is not proven by a blank record (a power loss can lose the blanking or the writing of the
record). Recovery after a start must run unconditionally, whatever ``previous_exit_unclean`` says.
"""

import contextlib
import errno
import json
import os
import sys
from pathlib import Path
from types import TracebackType
from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationError

from trader.store.constants import (
    HOLDER_RECORD_MAX_BYTES,
    LOCK_REGION_LENGTH,
    LOCK_REGION_OFFSET,
    WRITER_LOCK_SUFFIX,
)
from trader.store.database_file import DatabaseFile, resolve_database_file
from trader.store.errors import StoreError, StoreRefusal, WriterLockHeldError
from trader_domain.clock import Clock

if sys.platform == "win32":
    import msvcrt

_CONTENTION_ERRNOS = frozenset({errno.EACCES, errno.EDEADLOCK, errno.EAGAIN})
# What a lock file holds when nobody wrote a record: nothing, or padding (NUL, white space).
_BLANK_RECORD_BYTES = b"\x00 \r\n\t"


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
        with path.open("rb") as handle:
            raw = handle.read(HOLDER_RECORD_MAX_BYTES)
    except OSError:
        return None
    return _parse_record(raw)


class WriterLock:
    """The exclusive writer lock of one database file. Not thread-safe; one owner."""

    def __init__(self, database_path: Path, clock: Clock) -> None:
        """Prepare the lock of ``database_path``; nothing is touched until ``acquire``."""
        self._database_path = database_path
        self._path = lock_path_for(database_path)
        self._clock = clock
        self._fd: int | None = None
        self._database: DatabaseFile | None = None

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

    def acquire(self, *, wait_for_dead_holder: bool = False) -> LockAcquisition:
        """Take the lock or raise ``WriterLockHeldError`` (fail closed on any doubt).

        The database file is resolved first (``resolve_database_file``: it is created empty when it
        does not exist, a second name, a link or a plain-name violation is refused), and the
        sidecar is the one of its canonical path, so every accepted spelling of the file reaches
        the same lock.

        ``wait_for_dead_holder`` blocks inside the C runtime (``LK_LOCK``: up to ten attempts one
        second apart, then it gives up) so that a holder that was killed a moment ago has time to
        be reaped by the OS (the Win32 documentation of ``LockFile`` gives no bound). Without it
        the call never waits. Every restart and emergency path passes True (module docstring).
        """
        if sys.platform != "win32":
            raise StoreError(
                StoreRefusal.PLATFORM_UNSUPPORTED,
                "the writer lock is implemented for Windows only (the Store runs in core on "
                "Windows 11)",
            )
        if self._fd is not None:
            raise StoreError(StoreRefusal.WRITER_ALREADY_OPEN, f"{self._path} is already held")
        database = resolve_database_file(self._database_path, create=True)
        path = lock_path_for(database.path)
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_BINARY)
        except OSError as exc:
            raise StoreError(
                StoreRefusal.OPEN_FAILED, f"cannot open lock file {path}: {exc}"
            ) from exc
        try:
            os.lseek(fd, LOCK_REGION_OFFSET, os.SEEK_SET)
            mode = msvcrt.LK_LOCK if wait_for_dead_holder else msvcrt.LK_NBLCK
            msvcrt.locking(fd, mode, LOCK_REGION_LENGTH)
        except OSError as exc:
            os.close(fd)
            if exc.errno in _CONTENTION_ERRNOS:
                holder = _read_holder(path)
                raise WriterLockHeldError(
                    f"{path} is locked by another handle (holder record: {holder})", holder
                ) from exc
            raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot lock {path}: {exc}") from exc
        try:
            self._require_file_unchanged(database)
            previous = self._take_over_record(fd)
        except BaseException:
            self._unlock_and_close(fd)
            raise
        self._fd = fd
        self._path = path
        self._database = database
        return previous

    @staticmethod
    def _require_file_unchanged(database: DatabaseFile) -> None:
        """With the byte locked: the file must still be the one that was resolved (no race)."""
        problems = database.problems()
        if problems:
            raise StoreError(StoreRefusal.PATH_INVALID, f"{database.path}: " + "; ".join(problems))

    def database_problems(self) -> list[str]:
        """Differences between the database file now and the file this lock was taken for.

        A hard link made while the lock is held is the case this exists for: the lock is still
        held, but a second name now reaches the file past it (SW-1).
        """
        if self._database is None:
            return ["the writer lock is not held, so the database file is not guarded"]
        return self._database.problems()

    def _take_over_record(self, fd: int) -> LockAcquisition:
        """Read the previous record, then write ours. Called with the byte locked."""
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
        """Try to take the same lock through a second handle; True only when that is refused.

        A refusal because of contention proves the lock is still held (by this object). If the
        second handle gets the lock, ours was lost: the probe lock is dropped again and False is
        returned. Any other error of the probe proves nothing, so the answer is False as well (fail
        closed: an unverified lock is not reported as held).
        """
        if self._fd is None or sys.platform != "win32":
            return False
        try:
            probe = os.open(self._path, os.O_RDWR | os.O_BINARY)
        except OSError:
            return False
        try:
            return self._probe_is_refused(probe)
        except OSError:
            return False
        finally:
            os.close(probe)

    @staticmethod
    def _probe_is_refused(probe: int) -> bool:
        """Lock the byte through ``probe``: True when refused for contention, else False."""
        os.lseek(probe, LOCK_REGION_OFFSET, os.SEEK_SET)
        try:
            msvcrt.locking(probe, msvcrt.LK_NBLCK, LOCK_REGION_LENGTH)
        except OSError as exc:
            return exc.errno in _CONTENTION_ERRNOS
        os.lseek(probe, LOCK_REGION_OFFSET, os.SEEK_SET)
        msvcrt.locking(probe, msvcrt.LK_UNLCK, LOCK_REGION_LENGTH)
        return False

    def release(self) -> None:
        """Blank the record, unlock and close. Idempotent."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            os.ftruncate(fd, 0)
        finally:
            self._unlock_and_close(fd)

    @staticmethod
    def _unlock_and_close(fd: int) -> None:
        """Unlock the byte (best effort, closing the handle releases it anyway) and close."""
        try:
            with contextlib.suppress(OSError):
                os.lseek(fd, LOCK_REGION_OFFSET, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, LOCK_REGION_LENGTH)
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
