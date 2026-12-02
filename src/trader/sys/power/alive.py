"""FN24 durable power record ``alive.json``: one atomic fsynced writer, one refusing reader.

``core.alive`` (``heartbeat.py``) lives in the run directory and is lost with it on a host
reboot. This record is a SEPARATE file for a persistent data directory and carries the boot id,
so the next start can read when and under which boot the Core was last alive.

The writer mirrors the discipline of the Core heartbeat writer without importing it: a held,
canonical, owned directory that nobody else may write; a private temporary file created with
O_CREAT|O_EXCL|O_NOFOLLOW; a full write; fsync of the file; identity rechecks; ``os.replace``;
fsync of the directory. An fsync is never retried: a failed one is raised. One recorder per
directory: a fresh recorder removes the temporary files an earlier killed recorder left.

The reader returns ``None`` only when the record is absent. Every other anomaly raises.

Nothing here reads a clock, a setting or the risk state, and nothing is wired into the service.
"""

import os
import re
import stat
import sys
from pathlib import Path
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from trader.sys.power.boot import valid_boot_id
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

ALIVE_JSON_NAME: Final = "alive.json"
POWER_ALIVE_VERSION: Final = 1
MAX_POWER_ALIVE_BYTES: Final = 1024
"""Engineering bound: the canonical record is about 120 bytes."""
_READ_CHUNK: Final = 512
_FILE_MODE: Final = 0o600
_TEMP_NAME: Final = re.compile(r"\.alive\.json\.[0-9]+\.[0-9]+")
if sys.platform == "linux":  # the product is Linux only; the pure record imports on any host
    _DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    _TEMP_FLAGS: Final = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    _READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    """O_NONBLOCK: a FIFO in place of the record must be refused, never waited on."""

_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class PowerAliveError(ValueError):
    """The power record or its directory cannot be trusted as one stable, private record."""


class PowerAlive(BaseModel):
    """When and under which boot the Core was last alive; a fact, never an authority."""

    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    v: int
    boot_id: str
    ts_utc_ns: _Nat
    ts_mono_ns: _Nat

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != POWER_ALIVE_VERSION:
            raise ValueError("version must be native integer one")
        return value

    @field_validator("boot_id", mode="before")
    @classmethod
    def _boot_id(cls, value: object) -> object:
        return valid_boot_id(value)

    def to_bytes(self) -> bytes:
        """The one canonical JSON byte form of this record."""
        return canonical_bytes(self.model_dump())


def decode_power_alive(payload: bytes) -> PowerAlive:
    """Parse exactly the canonical bytes of one record; anything else is refused."""
    if type(payload) is not bytes:
        raise TypeError("payload must be native bytes")
    try:
        record = PowerAlive.model_validate(loads_strict(payload))
    except (CanonicalJsonError, ValidationError) as error:
        raise PowerAliveError("power record is not one strict versioned record") from error
    if record.to_bytes() != payload:
        raise PowerAliveError("power record is not canonical JSON")
    return record


def _owner(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("owner_uid must be a non-negative native integer")
    return value


def _check_directory(info: os.stat_result, owner_uid: int) -> None:
    if info.st_uid != owner_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
        raise PowerAliveError("power record directory must be owned and not foreign-writable")


def _open_directory(directory: Path, owner_uid: int) -> tuple[int, os.stat_result]:
    if directory.resolve(strict=True) != directory:
        raise PowerAliveError("power record directory must be canonical")
    descriptor = os.open(directory, _DIRECTORY_FLAGS)
    try:
        info = os.fstat(descriptor)
        _check_directory(info, owner_uid)
    except BaseException as error:
        try:
            os.close(descriptor)
        except OSError as cleanup:
            raise BaseExceptionGroup(
                "power directory open cleanup failed", [error, cleanup]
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
        raise PowerAliveError("power record must be one owned private regular file")


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _read(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = os.read(descriptor, _READ_CHUNK)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_POWER_ALIVE_BYTES:
            raise PowerAliveError("power record exceeds the size bound")
        chunks.append(chunk)


class AliveRecorder:
    """One held owned directory; atomic, fsynced, no-follow replacements of ``alive.json``."""

    def __init__(self, directory: Path) -> None:
        fd, info = _open_directory(directory, os.geteuid())
        try:
            self._remove_stale(fd)
        except BaseException as error:
            try:
                os.close(fd)
            except BaseException as cleanup:  # noqa: BLE001 -- Retain cancellation and cleanup errors.
                raise BaseExceptionGroup(
                    "power recorder construction cleanup failed", [error, cleanup]
                ) from None
            raise
        self._fd: int | None = fd
        self._directory = directory
        self._identity = _identity(info)
        self._sequence = 0
        self._previous: tuple[int, int] | None = None
        self._sync_failed = False

    @staticmethod
    def _remove_stale(fd: int) -> None:
        """Remove what a killed recorder left; a temporary name is never a directory of ours."""
        for entry in sorted(os.listdir(fd)):
            if _TEMP_NAME.fullmatch(entry) is None:
                continue
            if stat.S_ISDIR(os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode):
                raise PowerAliveError("power record temporary name is a directory")
            os.unlink(entry, dir_fd=fd)

    def _parent(self) -> int:
        if self._fd is None:
            raise PowerAliveError("power recorder is closed")
        info = self._directory.lstat()
        _check_directory(info, os.geteuid())
        if _identity(os.fstat(self._fd)) != self._identity:
            raise PowerAliveError("power record directory descriptor identity changed")
        if (
            _identity(info) != self._identity
            or self._directory.resolve(strict=True) != self._directory
        ):
            raise PowerAliveError("power record directory identity changed")
        return self._fd

    def _target(self, fd: int) -> None:
        try:
            info = os.stat(ALIVE_JSON_NAME, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            if self._previous is not None:
                raise PowerAliveError("power record disappeared") from None
            return
        _check_record(info, os.geteuid())
        if self._previous is not None and _identity(info) != self._previous:
            raise PowerAliveError("power record identity changed")

    @staticmethod
    def _own_temp(fd: int, name: str, written: os.stat_result) -> None:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        _check_record(info, os.geteuid())
        if _identity(info) != _identity(written):
            raise PowerAliveError("power record temporary file identity changed")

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
        # A failed fsync ends disk writes; leave the unproven file for the next process.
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
            raise BaseExceptionGroup("power record write cleanup failed", failures)

    def write(self, record: PowerAlive) -> None:
        """Replace the record durably, or raise and leave the previous record in place."""
        if type(record) is not PowerAlive:
            raise TypeError("record must be a native PowerAlive")
        payload = record.to_bytes()
        fd = self._parent()
        if self._sync_failed:
            raise PowerAliveError("a failed fsync ends this recorder's writes")
        self._target(fd)
        self._sequence += 1
        name = f".{ALIVE_JSON_NAME}.{os.getpid()}.{self._sequence}"
        opened = os.open(name, _TEMP_FLAGS, _FILE_MODE, dir_fd=fd)
        written: os.stat_result | None = None
        try:
            written = os.fstat(opened)
            os.fchmod(opened, _FILE_MODE)
            offset = 0
            while offset < len(payload):
                count = os.write(opened, payload[offset:])
                if count <= 0:
                    raise OSError("power record write refused")
                offset += count
            self._sync_failed = True
            os.fsync(opened)
            self._sync_failed = False
            self._parent()
            self._target(fd)
            self._own_temp(fd, name, written)
            os.replace(name, ALIVE_JSON_NAME, src_dir_fd=fd, dst_dir_fd=fd)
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


def _open_record(parent: int) -> int | None:
    try:
        return os.open(ALIVE_JSON_NAME, _READ_FLAGS, dir_fd=parent)
    except FileNotFoundError:
        return None


def read_power_alive(directory: Path, *, owner_uid: int) -> PowerAlive | None:
    """Read one stable record, or ``None`` only when it is absent; every anomaly raises."""
    owner = _owner(owner_uid)
    parent, _ = _open_directory(directory, owner)
    try:
        descriptor = _open_record(parent)
        if descriptor is None:
            return None
        try:
            before = os.fstat(descriptor)
            _check_record(before, owner)
            payload = _read(descriptor)
            after = os.fstat(descriptor)
            current = os.stat(ALIVE_JSON_NAME, dir_fd=parent, follow_symlinks=False)
            _check_record(current, owner)
            if _identity(before) != _identity(current):
                raise PowerAliveError("power record was replaced during the read")
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ):
                raise PowerAliveError("power record changed during the read")
        finally:
            os.close(descriptor)
    finally:
        os.close(parent)
    return decode_power_alive(payload)
