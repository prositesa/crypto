"""Safe reads of the existing atomic ``core.alive`` record; no second writer."""

import os
import stat
from pathlib import Path
from typing import Final

from trader_domain.health_wire import CoreHealth

ALIVE_NAME: Final = "core.alive"
MAX_ALIVE_BYTES: Final = 16 * 1024
_READ_CHUNK: Final = 4096
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
"""O_NONBLOCK: a FIFO in place of the record must be refused, never waited on."""
_FILE_MODE: Final = 0o600


class HeartbeatError(ValueError):
    """The heartbeat cannot be trusted as one stable, private record."""


def _owner(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("owner_uid must be a non-negative native integer")
    return value


def _check_directory(info: os.stat_result, owner_uid: int) -> None:
    if info.st_uid != owner_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
        raise HeartbeatError("heartbeat directory must be owned and not foreign-writable")


def _directory(directory: Path, owner_uid: int) -> int:
    if directory.resolve(strict=True) != directory:
        raise HeartbeatError("heartbeat directory must be canonical")
    descriptor = os.open(directory, _DIRECTORY_FLAGS)
    try:
        _check_directory(os.fstat(descriptor), owner_uid)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _check_record(info: os.stat_result, owner_uid: int) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != owner_uid
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_nlink != 1
    ):
        raise HeartbeatError("heartbeat must be one owned private regular file")


def _read(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = os.read(descriptor, _READ_CHUNK)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_ALIVE_BYTES:
            raise HeartbeatError("heartbeat record exceeds the size bound")
        chunks.append(chunk)


def read_alive(directory: Path, *, owner_uid: int) -> CoreHealth:
    """Read one stable heartbeat or refuse it; an atomic replacement is never mixed in."""
    owner = _owner(owner_uid)
    parent = _directory(directory, owner)
    try:
        descriptor = os.open(ALIVE_NAME, _READ_FLAGS, dir_fd=parent)
        try:
            before = os.fstat(descriptor)
            _check_record(before, owner)
            payload = _read(descriptor)
            after = os.fstat(descriptor)
            current = os.stat(ALIVE_NAME, dir_fd=parent, follow_symlinks=False)
            _check_record(current, owner)
            if (before.st_dev, before.st_ino) != (current.st_dev, current.st_ino):
                raise HeartbeatError("heartbeat was replaced during the read")
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ):
                raise HeartbeatError("heartbeat changed during the read")
        finally:
            os.close(descriptor)
    finally:
        os.close(parent)
    return CoreHealth.model_validate_json(payload)
