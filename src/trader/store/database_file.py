"""Identity of a database file: one file, one name, one lock (ARCHITECTURE.md AR-D-07 SW-1, SW-5).

The writer lock lives in a sidecar file whose name is derived from the name of the database file,
and SQLite derives the names of ``-wal`` and ``-shm`` the same way. A second NAME for the same
file therefore gets a second lock and its own WAL: two read-write connections on one database,
the corruption precondition AR-D-07 exists to prevent. On Linux (the only platform since the
decision of 2026-10-15) one file can get a second name through:

* a symbolic link, as the file itself or anywhere in the directory part, including the
  ``/proc/self/fd/N`` aliases of an open file;
* a ``..`` segment (``/data/x/../state/core.db``);
* a hard link (``os.link``): needs no privilege, and the second name is a real directory entry;
* a file bind mount (the file is a mount point of its own).

A directory bind mount gives the whole directory a second path; the sidecar and the ``-wal`` and
``-shm`` files then sit in the same directory under both paths, so they are the same files and the
lock on the sidecar is one lock (writer_lock.py), and the Store keys its writers by the file
identity below.

This module settles the identity once, before the lock is taken:

* ``database_name_problem`` and ``database_path_problem`` refuse what cannot be a plain name or
  path (also used by ``DatabaseSettings``): no NUL or other control characters, no ``..``, the
  name plus the sidecar suffix within NAME_MAX and the path within PATH_MAX;
* ``resolve_database_file`` refuses a path that is a symbolic link (``lstat``) or that is not its
  own resolved path (``os.path.realpath`` equality), creates a missing file for the writer, takes
  the identity ``(st_dev, st_ino)`` and refuses a file that is not a regular file, has more than
  one name (``st_nlink``), is on another device than its directory (a file bind mount), or was
  replaced while it was being examined;
* ``DatabaseFile.problems`` re-checks that later (``Store.verify_handles``): a hard link made
  while a writer is running is reported as a violation of SW-1.

SQLite keeps two more files beside the database, ``<db>-wal`` and ``<db>-shm``, and finds them by
NAME only: the WAL header does not bind a WAL to its database. A ``-wal`` hard-linked to another
database's ``-wal`` makes SQLite apply one database's frames to the other (review finding SA-2:
``market.db`` ended up holding ``core.db``'s table); a ``-wal`` on another file system (a file
bind mount of a tmpfs file) keeps committed transactions off the disk; a symbolic link sends the
WAL anywhere. ``sqlite_sidecar_problems`` therefore requires each of the two files, when it exists
(a WAL left by a crash is legitimate and is recovered), to be a regular file, not a symbolic link,
with one name, on the database's own device. ``resolve_database_file`` refuses what it finds and
``DatabaseFile.problems`` reports it (the writer lock runs that check with the lock held, before
SQLite opens anything, and ``verify_handles`` repeats it). A same-device file bind mount on the
two names is seen only in the mount table: the Store checks that (volume.py,
``mount_point_problems``).

An existing database file is never opened here, only examined with ``stat``: closing any
descriptor of a file drops every POSIX record lock this process holds on it, SQLite's own locks
included (sqlite.org "How To Corrupt An SQLite Database File", 2.2). Only a file this module
creates itself (``O_EXCL``) is opened, and no SQLite connection can hold a lock on a file that did
not exist.
"""

import os
import stat
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from trader.store.constants import (
    DATABASE_FILE_MODE,
    NAME_MAX,
    PARENT_SEGMENT,
    PATH_MAX,
    SQLITE_SHM_SUFFIX,
    SQLITE_WAL_SUFFIX,
    WRITER_LOCK_SUFFIX,
)
from trader.store.errors import StoreError, StoreRefusal

# Longest sidecar name appended to the database file name.
LONGEST_SIDECAR_SUFFIX = max(
    len(WRITER_LOCK_SUFFIX), len(SQLITE_WAL_SUFFIX), len(SQLITE_SHM_SUFFIX)
)
# The files SQLite itself keeps beside a WAL database, found by name (module docstring).
SQLITE_SIDECAR_SUFFIXES = (SQLITE_WAL_SUFFIX, SQLITE_SHM_SUFFIX)
_NOT_A_FILE_NAME = frozenset({"", ".", PARENT_SEGMENT})


def _encoded(text: str) -> bytes | None:
    """``text`` in the file system encoding (the bytes the kernel counts), or None when it cannot
    be written in it (an ASCII locale and a non-ASCII name)."""
    try:
        return os.fsencode(text)
    except UnicodeEncodeError:
        return None


def _unprintable(text: str) -> list[str]:
    """NUL, control, format and separator characters other than the space, sorted."""
    return sorted({char for char in text if not char.isprintable()})


def database_name_problem(name: str) -> str | None:
    """Why ``name`` cannot be the plain name of a database file, or None when it can."""
    if name in _NOT_A_FILE_NAME:
        return "database file name must name a file (not empty, '.' or '..')"
    bad = _unprintable(name)
    if bad:
        return f"database file name contains NUL, control or other unprintable characters: {bad!r}"
    encoded = _encoded(name)
    if encoded is None:
        return "database file name cannot be written in the file system encoding of this process"
    if len(encoded) + LONGEST_SIDECAR_SUFFIX > NAME_MAX:
        return (
            f"database file name is too long: {len(encoded)} bytes plus the "
            f"{LONGEST_SIDECAR_SUFFIX} of the sidecar suffix exceed NAME_MAX {NAME_MAX}"
        )
    return None


def _directory_name_problem(part: str) -> str | None:
    """Why one directory name of a database path is not usable, or None."""
    if part == PARENT_SEGMENT:
        return "database path contains a '..' segment (a second spelling of the path)"
    bad = _unprintable(part)
    if bad:
        return f"database path contains NUL, control or other unprintable characters: {bad!r}"
    encoded = _encoded(part)
    if encoded is None:
        return "database path cannot be written in the file system encoding of this process"
    if len(encoded) > NAME_MAX:
        return f"a directory name in the database path is longer than NAME_MAX {NAME_MAX}"
    return None


def database_path_problem(path: Path) -> str | None:
    """Why the directory part of ``path`` or its whole length is not usable, or None.

    A ``..`` segment is a second spelling of a path; NUL and control characters have no place in
    a path; each directory name must fit in NAME_MAX; the file plus its longest sidecar must stay
    below PATH_MAX (which counts the terminating NUL).
    """
    for part in path.parent.parts:
        problem = None if part == path.anchor else _directory_name_problem(part)
        if problem is not None:
            return problem
    encoded = _encoded(str(path))
    if encoded is None:
        return "database path cannot be written in the file system encoding of this process"
    if len(encoded) + LONGEST_SIDECAR_SUFFIX >= PATH_MAX:
        return (
            "database path is too long: the file plus its sidecars must stay below PATH_MAX "
            f"{PATH_MAX} bytes"
        )
    return None


def _names_problem(count: int) -> str:
    return (
        f"has {count} names (a hard link): a second name gets a second writer lock and its own "
        "-wal and -shm files (SW-1 forbids two writers on one file)"
    )


def _device_of_directory(directory: Path) -> int:
    """``st_dev`` of the directory that holds the database (the file must be on the same one)."""
    return directory.stat().st_dev


_BIND_MOUNT_PROBLEM = (
    "is on another device than its directory (a file bind mount): a second name of one file gets "
    "a second writer lock and its own -wal and -shm files (SW-1)"
)


def sqlite_sidecar_paths(path: Path) -> tuple[Path, ...]:
    """The ``-wal`` and ``-shm`` files SQLite keeps beside the database file ``path``."""
    return tuple(path.with_name(path.name + suffix) for suffix in SQLITE_SIDECAR_SUFFIXES)


def _sqlite_sidecar_status_problem(name: str, status: os.stat_result, device: int) -> str | None:
    """Why the ``-wal`` or ``-shm`` file ``name`` with ``status`` cannot be SQLite's own."""
    if stat.S_ISLNK(status.st_mode):
        return (
            f"{name} is a symbolic link: SQLite would keep this database's WAL or shared memory "
            "in another file (SW-1)"
        )
    if not stat.S_ISREG(status.st_mode):
        return f"{name} is not a regular file"
    if status.st_nlink != 1:
        return (
            f"{name} has {status.st_nlink} names (a hard link): two databases would share one "
            "WAL or shared memory and apply each other's frames (SW-1)"
        )
    if status.st_dev != device:
        return (
            f"{name} is on another device than the database file (a file bind mount): committed "
            "transactions would live on another file system (DB-01, SW-1)"
        )
    return None


def _sqlite_sidecar_problem(sidecar: Path, device: int) -> str | None:
    """Why the ``-wal`` or ``-shm`` file ``sidecar`` cannot be SQLite's own, or None."""
    try:
        status = sidecar.lstat()
    except FileNotFoundError:
        return None  # SQLite creates it; nothing to judge
    except OSError as exc:
        return f"{sidecar.name} cannot be examined ({exc})"
    return _sqlite_sidecar_status_problem(sidecar.name, status, device)


def sqlite_sidecar_problems(path: Path, device: int) -> list[str]:
    """Why the ``-wal`` or ``-shm`` file beside the database file ``path`` (on ``device``) cannot
    be SQLite's own; empty when both are sound or absent (module docstring). Only ``lstat``."""
    found = (_sqlite_sidecar_problem(sidecar, device) for sidecar in sqlite_sidecar_paths(path))
    return [problem for problem in found if problem is not None]


class DatabaseFile(BaseModel):
    """The resolved path and the identity of one database file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path
    device: int
    inode: int

    @property
    def key(self) -> tuple[int, int]:
        """Identity that is the same for every name of the file: ``(st_dev, st_ino)``."""
        return (self.device, self.inode)

    def problems(self) -> list[str]:
        """Differences between the file now and the file that was resolved, and a ``-wal`` or
        ``-shm`` file that cannot be SQLite's own (empty when sound).

        Only ``stat`` calls: the file is never opened (module docstring).
        """
        try:
            status = self.path.lstat()
            directory_device = _device_of_directory(self.path.parent)
            resolved = os.path.realpath(self.path)
        except OSError as exc:
            return [f"database file cannot be examined ({exc})"]
        found: list[str] = []
        if (status.st_dev, status.st_ino) != self.key:
            found.append("database file is no longer the file that was locked (replaced or moved)")
        if stat.S_ISLNK(status.st_mode):
            found.append("database file has become a symbolic link")
        if status.st_nlink != 1:
            found.append(f"database file {_names_problem(status.st_nlink)}")
        if directory_device != status.st_dev:
            found.append(f"database file {_BIND_MOUNT_PROBLEM}")
        if resolved != str(self.path):
            found.append(
                f"database path now resolves to {resolved} (a directory in it was replaced by a "
                "symbolic link or moved)"
            )
        found += sqlite_sidecar_problems(self.path, self.device)
        return found


def _create_empty(path: Path) -> os.stat_result:
    """Create the missing database file empty (``O_EXCL``: never an existing file, never through
    a symbolic link) and return its ``fstat``. A file that appeared in the meantime is examined
    with ``lstat`` instead, without opening it."""
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fd = os.open(path, flags, DATABASE_FILE_MODE)
    except FileExistsError:
        try:
            return path.lstat()
        except OSError as exc:
            raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot examine {path}: {exc}") from exc
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot create {path}: {exc}") from exc
    try:
        return os.fstat(fd)
    finally:
        os.close(fd)


def _lstat_or_none(path: Path) -> os.stat_result | None:
    """``lstat`` of ``path``; None when nothing exists under that name."""
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot examine {path}: {exc}") from exc


def _refuse_symlink(path: Path, status: os.stat_result) -> None:
    if stat.S_ISLNK(status.st_mode):
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"{path} is a symbolic link; the database must be a plain file under its own name",
        )


def _require_own_resolved_path(path: Path) -> Path:
    """The path itself, when ``os.path.realpath`` gives it back unchanged; else ``PATH_INVALID``."""
    resolved = os.path.realpath(path)
    if resolved != str(path):
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"{path} is not its own resolved path ({resolved}): a symbolic link in the path or a "
            "relative spelling would give the file a second name; configure the resolved path",
        )
    return Path(resolved)


def resolve_database_file(path: Path, *, create: bool) -> DatabaseFile:
    """Resolved path and identity of the database file at ``path``.

    ``create=True`` is for the writer: a missing file is created empty (SQLite reads an empty file
    as a new database), because the lock must be derived from a file that exists. ``create=False``
    is for readers and never creates anything. An existing file is never opened (module
    docstring).

    Raises:
        StoreError: ``PATH_INVALID`` for a name or path that is not plain, a symbolic link, a path
            that is not its own resolved path, a file that is not a regular file, a hard link, a
            file bind mount, a file replaced while it was examined, or a ``-wal`` or ``-shm`` file
            that cannot be SQLite's own (``sqlite_sidecar_problems``); ``DATABASE_MISSING`` for a
            missing file when ``create`` is false; ``OPEN_FAILED`` for any other error of the
            operating system.
    """
    problem = database_name_problem(path.name) or database_path_problem(path)
    if problem is not None:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path}: {problem}")
    existing = _lstat_or_none(path)
    if existing is not None:
        _refuse_symlink(path, existing)
    resolved = _require_own_resolved_path(path)
    if existing is None and not create:
        raise StoreError(
            StoreRefusal.DATABASE_MISSING,
            f"{path} does not exist; only the writer creates a database",
        )
    status = _create_empty(path) if existing is None else existing
    _refuse_symlink(path, status)
    if not stat.S_ISREG(status.st_mode):
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path} is not a regular file")
    if status.st_nlink != 1:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path} {_names_problem(status.st_nlink)}")
    try:
        directory_device = _device_of_directory(resolved.parent)
        found = resolved.stat()
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot examine {path}: {exc}") from exc
    if directory_device != status.st_dev:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path} {_BIND_MOUNT_PROBLEM}")
    if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"{path} is now a different file than the one examined (replaced while being opened)",
        )
    sidecars = sqlite_sidecar_problems(resolved, status.st_dev)
    if sidecars:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path}: " + "; ".join(sidecars))
    return DatabaseFile(path=resolved, device=status.st_dev, inode=status.st_ino)


def require_initial_core_path(path: Path) -> Path:
    """A canonical, absent Core name; never open an existing file or create a parent.

    This is only a metadata check. The initializing Store must still create with
    O_EXCL while holding the original writer lock; this check cannot grant creation.
    """
    if path.name != "core.db":
        raise StoreError(StoreRefusal.INVALID_ARGUMENT, "initial Core path required")
    try:
        resolve_database_file(path, create=False)
    except StoreError as error:
        if error.refusal is not StoreRefusal.DATABASE_MISSING:
            raise
    else:
        raise StoreError(StoreRefusal.OPEN_FAILED, "Core already exists; initialization refused")
    require_initial_core_sidecars_absent(path)
    return path


def require_initial_core_sidecars_absent(path: Path) -> None:
    """Never initialize a missing Core alongside retained SQLite history artifacts."""
    retained = (*sqlite_sidecar_paths(path), path.with_name(path.name + "-journal"))
    for sidecar in retained:
        if _lstat_or_none(sidecar) is not None:
            raise StoreError(
                StoreRefusal.PATH_INVALID, "initial Core SQLite sidecar already exists"
            )
