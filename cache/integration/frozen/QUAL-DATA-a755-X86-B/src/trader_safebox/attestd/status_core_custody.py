"""Fixed protected Core socket custody only; never a current STATUS observation."""

from __future__ import annotations

import os
import socket
import stat
import struct
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_safebox.attestd.accounts import (
    _file_identity,
    _mount_snapshot,
    _parent,
    _readonly_export,
)
from trader_safebox.attestd.status_current_wire import require

if TYPE_CHECKING:
    from collections.abc import Iterator
_CORE_UID, _ATTESTD_UID, _BRAINRUN_GID = 1001, 1120, 1110
_NAME = "status-current.sock"
CMSG_CLOEXEC = int(socket.MSG_CMSG_CLOEXEC)


def _entry(directory: int) -> tuple[int, ...]:
    info = os.stat(_NAME, dir_fd=directory, follow_symlinks=False)
    require(
        condition=stat.S_ISSOCK(info.st_mode)
        and (info.st_uid, info.st_gid) == (_CORE_UID, _BRAINRUN_GID)
        and info.st_mode == stat.S_IFSOCK | 0o660
        and info.st_nlink == 1
    )
    return _file_identity(info)


def _peer(raw: socket.socket) -> bytes:
    require(
        condition=type(raw) is socket.socket
        and raw.family == socket.AF_UNIX
        and raw.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
    )
    value = raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", value)
    require(condition=pid >= 0 and uid == _CORE_UID and gid >= 0)
    return value


@dataclass(frozen=True, slots=True)
class CoreCustody:
    connection: socket.socket
    directory: int
    mounts: bytes
    identity: tuple[int, ...]

    @property
    def path(self) -> str:
        return f"/proc/self/fd/{self.directory}/{_NAME}"

    def peer(self) -> bytes:
        result = _peer(self.connection)
        self.check()
        return result

    def write_eof(self) -> None:
        self.connection.shutdown(socket.SHUT_WR)

    def check(self) -> None:
        require(
            condition=_entry(self.directory) == self.identity and _mount_snapshot() == self.mounts
        )


@contextmanager
def core_custody() -> Iterator[CoreCustody]:
    require(condition=os.getresuid() == (_ATTESTD_UID,) * 3)
    with (
        _parent("status") as directory,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC) as raw,
    ):
        mounts = _mount_snapshot()
        _readonly_export(mounts, device=os.fstat(directory).st_dev)
        raw.setblocking(False)  # noqa: FBT003 -- Owned native nonblocking stream.
        result = CoreCustody(raw, directory, mounts, _entry(directory))
        yield result
        result.check()
