"""Identity of a database file: one file, one name, one lock (ARCHITECTURE.md AR-D-07 SW-1, SW-5).

The writer lock lives in a sidecar file whose name is derived from the name of the database file,
and SQLite derives the names of ``-wal`` and ``-shm`` the same way. A second NAME for the same
file therefore gets a second lock and its own WAL: two read-write connections on one database,
the corruption precondition AR-D-07 exists to prevent. Windows has several ways to give one file a
second name:

* a trailing dot or space (``core.db.``) or an alternate data stream (``core.db::$DATA``): Win32
  strips or ignores them, the sidecar name does not;
* the 8.3 short name (``A_LONG~1.DB``) and a different letter case;
* a path with ``..`` segments, a junction or symlink in the directory part;
* an NTFS hard link (``os.link``): needs no privilege, and the second name is a real directory
  entry, not a spelling.

This module settles the identity once, before the lock is taken:

* ``database_name_problem`` refuses the spellings that cannot be a plain file name (also used by
  ``DatabaseSettings``);
* ``resolve_database_file`` opens (``create=True``: creates) the file, takes the canonical path
  from the operating system (``os.path.realpath``: long name, on-disk case, links resolved) and
  the identity (volume serial number and file index) from the open file, and refuses a file that
  is a reparse point, has more than one name, or resolves to a different file than the one that
  was opened;
* ``DatabaseFile.problems`` re-checks that later (``Store.verify_handles``): a hard link made
  while a writer is running is reported as a violation of SW-1.

The lock sidecar and the SQLite connection both use the canonical path, so every spelling that is
accepted reaches the same lock and the same ``-wal`` and ``-shm`` files.
"""

import os
import stat
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from trader.store.constants import (
    RESERVED_DEVICE_NAMES,
    SHORT_NAME_PATTERN,
    SQLITE_SHM_SUFFIX,
    SQLITE_WAL_SUFFIX,
    WINDOWS_MAX_PATH,
    WINDOWS_RESERVED_NAME_CHARS,
    WINDOWS_STREAM_SEPARATOR,
    WINDOWS_STRIPPED_TRAILING_CHARS,
    WRITER_LOCK_SUFFIX,
)
from trader.store.errors import StoreError, StoreRefusal
from trader.store.volume import strip_extended_prefix

# Longest sidecar name appended to the database file name.
LONGEST_SIDECAR_SUFFIX = max(
    len(WRITER_LOCK_SUFFIX), len(SQLITE_WAL_SUFFIX), len(SQLITE_SHM_SUFFIX)
)


def database_name_problem(name: str) -> str | None:
    """Why ``name`` cannot be the plain name of a database file on Windows, or None when it can."""
    if name != name.rstrip(WINDOWS_STRIPPED_TRAILING_CHARS):
        return (
            "database file name ends in a dot or a space: Windows strips them, so the name is "
            "a second spelling of another file"
        )
    if WINDOWS_STREAM_SEPARATOR in name:
        return "database file name contains ':' (an NTFS alternate data stream)"
    bad = sorted(
        {char for char in name if char in WINDOWS_RESERVED_NAME_CHARS or not char.isprintable()}
    )
    if bad:
        return f"database file name contains characters Windows does not allow: {bad!r}"
    if name.split(".", 1)[0].rstrip(" ").upper() in RESERVED_DEVICE_NAMES:
        return "database file name is a reserved Windows device name"
    if SHORT_NAME_PATTERN.fullmatch(name):
        return "database file name has the form of an 8.3 short name (NAME~1.EXT)"
    return None


def path_length_problem(path: Path) -> str | None:
    """Why the file plus its longest sidecar does not fit in ``MAX_PATH``, or None when it does."""
    if len(str(path)) + LONGEST_SIDECAR_SUFFIX >= WINDOWS_MAX_PATH:
        return (
            "database path is too long: the file plus its sidecars must stay below "
            f"{WINDOWS_MAX_PATH} characters (long paths are disabled on this PC)"
        )
    return None


def _is_reparse_point(path: Path) -> bool:
    """True when the final component of ``path`` is a symlink, junction or other reparse point."""
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _names_problem(count: int) -> str:
    return (
        f"has {count} names (an NTFS hard link): a second name gets a second writer lock and its "
        "own -wal and -shm files (SW-1 forbids two writers on one file)"
    )


class DatabaseFile(BaseModel):
    """The canonical path and the identity of one database file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path
    volume_serial: int
    file_index: int

    @property
    def key(self) -> tuple[int, int]:
        """Identity that is the same for every accepted name of the file."""
        return (self.volume_serial, self.file_index)

    def problems(self) -> list[str]:
        """Differences between the file now and the file that was resolved (empty when sound)."""
        try:
            status = self.path.stat()
            reparse = _is_reparse_point(self.path)
        except OSError as exc:
            return [f"database file cannot be examined ({exc})"]
        found: list[str] = []
        if (status.st_dev, status.st_ino) != self.key:
            found.append("database file is no longer the file that was locked (replaced or moved)")
        if status.st_nlink != 1:
            found.append(f"database file {_names_problem(status.st_nlink)}")
        if reparse:
            found.append("database file has become a reparse point (symlink or junction)")
        return found


def _status_of(path: Path, *, create: bool) -> os.stat_result:
    """``fstat`` of the database file opened read-write (created when ``create``), else ``stat``."""
    try:
        if not create:
            return path.stat()
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_BINARY)
        try:
            return os.fstat(fd)
        finally:
            os.close(fd)
    except FileNotFoundError as exc:
        if create:
            raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}") from exc
        raise StoreError(
            StoreRefusal.DATABASE_MISSING,
            f"{path} does not exist; only the writer creates a database",
        ) from exc
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot examine {path}: {exc}") from exc


def resolve_database_file(path: Path, *, create: bool) -> DatabaseFile:
    """Canonical path and identity of the database file at ``path``.

    ``create=True`` is for the writer: a missing file is created empty (SQLite reads an empty file
    as a new database), because the lock must be derived from a file that exists. ``create=False``
    is for readers and never creates anything.

    Raises:
        StoreError: ``PATH_INVALID`` for a name that is not plain, a file that is not a regular
            file, a reparse point or a hard link; ``DATABASE_MISSING`` for a missing file when
            ``create`` is false; ``OPEN_FAILED`` for any other error of the operating system.
    """
    problem = database_name_problem(path.name)
    if problem is not None:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{path}: {problem}")
    status = _status_of(path, create=create)
    try:
        if not stat.S_ISREG(status.st_mode):
            raise StoreError(StoreRefusal.PATH_INVALID, f"{path} is not a regular file")
        if status.st_nlink != 1:
            raise StoreError(StoreRefusal.PATH_INVALID, f"{path} {_names_problem(status.st_nlink)}")
        if _is_reparse_point(path):
            raise StoreError(
                StoreRefusal.PATH_INVALID,
                f"{path} is a symlink, junction or other reparse point; the database must be a "
                "plain file",
            )
        canonical = Path(strip_extended_prefix(os.path.realpath(path)))
        found = canonical.stat()
    except OSError as exc:
        raise StoreError(StoreRefusal.OPEN_FAILED, f"cannot examine {path}: {exc}") from exc
    if (found.st_dev, found.st_ino) != (status.st_dev, status.st_ino):
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"{path} resolves to {canonical}, which is a different file (changed while being "
            "opened)",
        )
    length_problem = path_length_problem(canonical)
    if length_problem is not None:
        raise StoreError(StoreRefusal.PATH_INVALID, f"{canonical}: {length_problem}")
    return DatabaseFile(path=canonical, volume_serial=status.st_dev, file_index=status.st_ino)
