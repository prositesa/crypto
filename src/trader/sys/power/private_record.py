"""One atomic fsynced private-record writer and one refusing reader, for any small record file.

The writer follows the discipline of ``alive.py`` (which keeps its own copy until a later round
migrates it): a held, canonical, owned directory that nobody else may write; a private temporary
file created with O_CREAT|O_EXCL|O_NOFOLLOW and mode 0600; a full write; fsync of the file;
identity rechecks of the directory, the target and the temporary file; ``os.replace``; fsync of
the directory. A failed fsync ends the writer's writes and is never retried. Its temporary file
is preserved after that failure; other failures remove only its own temporary file. One writer
per record: a fresh writer removes the temporary
files an earlier killed writer of the same record left. Those names are derived from the record
name alone (``.<name>.<digits>.<digits>``), never supplied by a caller, so a writer can never
match, and so never unlink, another record or another record's live temporary file.

The reader returns ``None`` only when the record is absent. Every other anomaly raises.

Bytes go in and bytes come out: the record's codec belongs to its caller. Nothing here reads a
clock, a setting or the risk state.
"""

import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

_READ_CHUNK: Final = 512
_FILE_MODE: Final = 0o600
_PLAIN_NAME: Final = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")
if sys.platform == "linux":  # the product is Linux only; the spec imports on any host
    _DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    _TEMP_FLAGS: Final = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    _READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    """O_NONBLOCK: a FIFO in place of the record must be refused, never waited on."""


class PrivateRecordError(ValueError):
    """The record or its directory cannot be trusted as one stable, private record."""


def temp_name(name: str, pid: int, sequence: int) -> str:
    """The temporary name a writer of record ``name`` uses for one write."""
    return f".{name}.{pid}.{sequence}"


@dataclass(frozen=True, slots=True)
class RecordSpec:
    """One record file: its plain name and its size bound.

    The pattern of its temporary names is derived from the name, never taken from a caller.
    """

    name: str
    max_bytes: int

    def __post_init__(self) -> None:
        if type(self.name) is not str or _PLAIN_NAME.fullmatch(self.name) is None:
            raise ValueError("record name must be one plain lowercase file name")
        if type(self.max_bytes) is not int or not 0 < self.max_bytes <= 1024 * 1024:
            raise ValueError("max_bytes must be a native integer in 1..1 MiB")

    @property
    def temp_pattern(self) -> re.Pattern[str]:
        """Exactly ``.<name>.<digits>.<digits>``: no record name, no other record's temp names.

        A record name never starts with a dot, and the last two dot-separated fields of a
        temporary name are its digits, so the name it belongs to is the rest: one name only.
        """
        return re.compile(re.escape(f".{self.name}.") + "[0-9]+[.][0-9]+")


def _spec(value: object) -> RecordSpec:
    if type(value) is not RecordSpec:
        raise TypeError("spec must be a native RecordSpec")
    return value


def _owner(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("owner_uid must be a non-negative native integer")
    return value


def _check_directory(info: os.stat_result, owner_uid: int) -> None:
    if info.st_uid != owner_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
        raise PrivateRecordError("record directory must be owned and not foreign-writable")


def _open_directory(directory: Path, owner_uid: int) -> tuple[int, os.stat_result]:
    if directory.resolve(strict=True) != directory:
        raise PrivateRecordError("record directory must be canonical")
    descriptor = os.open(directory, _DIRECTORY_FLAGS)
    try:
        info = os.fstat(descriptor)
        _check_directory(info, owner_uid)
    except BaseException as error:
        try:
            os.close(descriptor)
        except OSError as cleanup:
            raise BaseExceptionGroup(
                "record directory open cleanup failed", [error, cleanup]
            ) from None
        raise
    return descriptor, info


def _check_record(info: os.stat_result, owner_uid: int) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != owner_uid
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_nlink != 1
    ):
        raise PrivateRecordError("record must be one owned private regular file")


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _read(descriptor: int, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = os.read(descriptor, _READ_CHUNK)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > max_bytes:
            raise PrivateRecordError("record exceeds the size bound")
        chunks.append(chunk)


def _open_record(parent: int, name: str) -> int | None:
    try:
        return os.open(name, _READ_FLAGS, dir_fd=parent)
    except FileNotFoundError:
        return None


def _read_at(parent: int, spec: RecordSpec, owner: int) -> bytes | None:
    """Read one stable record through a held directory descriptor; ``None`` only if absent."""
    descriptor = _open_record(parent, spec.name)
    if descriptor is None:
        return None
    try:
        before = os.fstat(descriptor)
        _check_record(before, owner)
        payload = _read(descriptor, spec.max_bytes)
        after = os.fstat(descriptor)
        current = os.stat(spec.name, dir_fd=parent, follow_symlinks=False)
        _check_record(current, owner)
        if _identity(before) != _identity(current):
            raise PrivateRecordError("record was replaced during the read")
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ):
            raise PrivateRecordError("record changed during the read")
    finally:
        os.close(descriptor)
    return payload


def read_private_record(directory: Path, spec: RecordSpec, *, owner_uid: int) -> bytes | None:
    """Read one stable record, or ``None`` only when it is absent; every anomaly raises."""
    checked = _spec(spec)
    owner = _owner(owner_uid)
    parent, _ = _open_directory(directory, owner)
    try:
        return _read_at(parent, checked, owner)
    finally:
        os.close(parent)


class PrivateRecordWriter:
    """One held owned directory; atomic, fsynced, no-follow replacements of one record."""

    def __init__(self, directory: Path, spec: RecordSpec) -> None:
        checked = _spec(spec)
        fd, info = _open_directory(directory, os.geteuid())
        try:
            self._remove_stale(fd, checked)
        except BaseException as error:
            try:
                os.close(fd)
            except BaseException as cleanup:  # noqa: BLE001 -- Retain cancellation and cleanup errors.
                raise BaseExceptionGroup(
                    "record writer construction cleanup failed", [error, cleanup]
                ) from None
            raise
        self._fd: int | None = fd
        self._directory = directory
        self._spec = checked
        self._identity = _identity(info)
        self._sequence = 0
        self._previous: tuple[int, int] | None = None
        self._sync_failed = False

    @staticmethod
    def _remove_stale(fd: int, spec: RecordSpec) -> None:
        """Remove what a killed writer left; a temporary name is never a directory of ours."""
        pattern = spec.temp_pattern
        for entry in sorted(os.listdir(fd)):
            if pattern.fullmatch(entry) is None:
                continue
            if stat.S_ISDIR(os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode):
                raise PrivateRecordError("record temporary name is a directory")
            os.unlink(entry, dir_fd=fd)

    def _parent(self) -> int:
        if self._fd is None:
            raise PrivateRecordError("record writer is closed")
        info = self._directory.lstat()
        _check_directory(info, os.geteuid())
        if _identity(os.fstat(self._fd)) != self._identity:
            raise PrivateRecordError("record directory descriptor identity changed")
        if (
            _identity(info) != self._identity
            or self._directory.resolve(strict=True) != self._directory
        ):
            raise PrivateRecordError("record directory identity changed")
        return self._fd

    def _target(self, fd: int) -> None:
        try:
            info = os.stat(self._spec.name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            if self._previous is not None:
                raise PrivateRecordError("record disappeared") from None
            return
        _check_record(info, os.geteuid())
        if self._previous is not None and _identity(info) != self._previous:
            raise PrivateRecordError("record identity changed")

    @staticmethod
    def _own_temp(fd: int, name: str, written: os.stat_result) -> None:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        _check_record(info, os.geteuid())
        if _identity(info) != _identity(written):
            raise PrivateRecordError("record temporary file identity changed")

    def read(self) -> bytes | None:
        """Read the record through the held directory; ``None`` only when it is absent."""
        fd = self._parent()
        self._target(fd)
        return _read_at(fd, self._spec, os.geteuid())

    def _finish_write(
        self,
        fd: int,
        opened: int,
        name: str,
        written: os.stat_result | None,
        primary: BaseException | None,
    ) -> None:
        failures: list[BaseException] = []
        try:
            os.close(opened)
        except OSError as error:
            failures.append(error)
        if not self._sync_failed:
            try:
                left = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if written is not None and _identity(left) == _identity(written):
                    os.unlink(name, dir_fd=fd)
            except FileNotFoundError:
                pass
            except OSError as error:
                failures.append(error)
        if failures:
            if primary is not None:
                failures.insert(0, primary)
            raise BaseExceptionGroup("private record write cleanup failed", failures)

    def write(self, payload: bytes) -> None:
        """Replace the record durably, or raise.

        A failure before ``os.replace`` (a refused write, a failed file fsync, a changed
        directory, record or temporary file) raises and leaves the previous record in place.
        A failed directory fsync comes after ``os.replace``: it raises, it is not retried, and
        the NEW record is installed but not proven durable. It remains readable, but this
        writer never writes again. A failed file fsync leaves the temporary file untouched.
        """
        if type(payload) is not bytes:
            raise TypeError("payload must be native bytes")
        if len(payload) > self._spec.max_bytes:
            raise PrivateRecordError("record exceeds the size bound")
        target = self._spec.name
        fd = self._parent()
        if self._sync_failed:
            raise PrivateRecordError("a failed fsync ends this writer's writes")
        self._target(fd)
        self._sequence += 1
        name = temp_name(target, os.getpid(), self._sequence)
        opened = os.open(name, _TEMP_FLAGS, _FILE_MODE, dir_fd=fd)
        written: os.stat_result | None = None
        try:
            written = os.fstat(opened)
            os.fchmod(opened, _FILE_MODE)
            offset = 0
            while offset < len(payload):
                count = os.write(opened, payload[offset:])
                if count <= 0:
                    raise OSError("record write refused")
                offset += count
            self._sync_failed = True
            os.fsync(opened)
            self._sync_failed = False
            self._parent()
            self._target(fd)
            self._own_temp(fd, name, written)
            os.replace(name, target, src_dir_fd=fd, dst_dir_fd=fd)
            self._sync_failed = True
            self._previous = _identity(written)
            os.fsync(fd)
            self._sync_failed = False
        finally:
            self._finish_write(fd, opened, name, written, sys.exception())

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)
