"""Owned Core STATUS socket in the already-provisioned protected status category."""

from __future__ import annotations

import errno
import fcntl
import grp
import os
import socket
import stat
from typing import TYPE_CHECKING

from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_account_context as context
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader.sys.service.brain_status_rpc import StatusCurrentRpc

if TYPE_CHECKING:
    from trader.agent.brain.runtime import BrainRuntime

_NAME = "status-current.sock"
_MODE = 0o660


def _need(*, condition: bool) -> None:
    if not condition:
        raise RuntimeRefusedError("STATUS_CURRENT_LISTENER_UNAVAILABLE")


def _group() -> int:
    _need(condition=os.getuid() == os.geteuid() == context._CORE_UID)  # noqa: SLF001 -- Existing fixed Core custody policy.
    try:
        group = grp.getgrnam("brainrun").gr_gid
    except KeyError:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_GROUP_REQUIRED") from None
    _need(condition=group in {*os.getgroups(), os.getegid()})
    return group


def _stamp(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode, info.st_nlink


def _refused(directory: context._Directories) -> None:
    """A nonblocking native probe: every result except ECONNREFUSED remains held."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.setblocking(False)  # noqa: FBT003 -- Never wait on a live/full backlog.
        result = probe.connect_ex(f"/proc/self/fd/{directory.fd}/{_NAME}")
        _need(condition=result == errno.ECONNREFUSED)


class BrainStatusListener:
    def __init__(
        self, runtime: BrainRuntime, publisher: context.AccountContextPublisher, *, timeout_ms: int
    ) -> None:
        self.runtime = runtime
        self.publisher = publisher
        self.producer = CoreStatusCurrentProducer(runtime, publisher)
        self.rpc = StatusCurrentRpc(runtime, self.producer, timeout_ms=timeout_ms)
        self._directory: context._Directories | None = None
        self._socket: socket.socket | None = None
        self._identity: tuple[int, ...] | None = None
        self._closed = False
        self._failed = False

    def _current(self) -> os.stat_result:
        directory = self._directory
        if directory is None:
            raise RuntimeRefusedError("STATUS_CURRENT_LISTENER_UNAVAILABLE")
        directory.check()
        info = os.stat(_NAME, dir_fd=directory.fd, follow_symlinks=False)
        _need(condition=_stamp(info) == self._identity)
        return info

    def _recover(self, group: int) -> None:
        directory = self._directory
        if directory is None:
            raise RuntimeRefusedError("STATUS_CURRENT_LISTENER_UNAVAILABLE")
        directory.check()
        try:
            before = os.stat(_NAME, dir_fd=directory.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        _need(
            condition=stat.S_ISSOCK(before.st_mode)
            and before.st_uid == context._CORE_UID  # noqa: SLF001 -- Fixed Core custody.
            and before.st_gid == group
            and stat.S_IMODE(before.st_mode) == _MODE
            and before.st_nlink == 1
        )
        held = os.open(_NAME, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory.fd)
        try:
            identity = _stamp(before)
            _need(condition=_stamp(os.fstat(held)) == identity)
            _refused(directory)
            _need(
                condition=_stamp(os.fstat(held))
                == _stamp(os.stat(_NAME, dir_fd=directory.fd, follow_symlinks=False))
                == identity
            )
            directory.check()
            # All sanctioned socket writers hold this same directory lock. This is
            # compare/delete under serialization, not a kernel conditional unlink.
            os.unlink(_NAME, dir_fd=directory.fd)
            _need(condition=_stamp(os.fstat(held)) == (*identity[:-1], 0))
            os.fsync(directory.fd)
            directory.check()
            try:
                os.stat(_NAME, dir_fd=directory.fd, follow_symlinks=False)
            except FileNotFoundError:
                return
            raise RuntimeRefusedError("STATUS_CURRENT_LISTENER_UNAVAILABLE")
        finally:
            os.close(held)

    async def start(self) -> None:
        _need(condition=not self._closed and self._directory is None)
        group = _group()
        try:
            directory = context._Directories("status")  # noqa: SLF001 -- Reuse the actual protected status-category owner.
            self._directory = directory
            fcntl.flock(directory.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            directory.check()
            owned = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._socket = owned
            self._recover(group)
            # Held directory and lifetime lock; bind never replaces a raced path.
            owned.bind(f"/proc/self/fd/{directory.fd}/{_NAME}")
            info = os.stat(_NAME, dir_fd=directory.fd, follow_symlinks=False)
            _need(
                condition=stat.S_ISSOCK(info.st_mode)
                and info.st_uid == context._CORE_UID  # noqa: SLF001 -- Existing fixed Core custody policy.
                and info.st_nlink == 1
            )
            self._identity = _stamp(info)
            self._current()
            os.chown(_NAME, -1, group, dir_fd=directory.fd, follow_symlinks=False)
            self._identity = (*self._identity[:3], group, *self._identity[4:])
            self._current()
            os.chmod(_NAME, _MODE, dir_fd=directory.fd, follow_symlinks=False)
            self._identity = (*self._identity[:4], stat.S_IFSOCK | _MODE, self._identity[5])
            self._current()
            os.fsync(directory.fd)
            owned.listen(1)
            await self.rpc.start(owned)
            self._current()
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        if self._closed:
            _need(condition=not self._failed)
            return
        self._closed = True
        try:
            await self.rpc.close()
        except BaseException:
            self._failed = True
            raise
        finally:
            try:
                if self._socket is not None:
                    self._socket.close()
                if self._identity is not None:
                    try:
                        self._current()
                    except FileNotFoundError:
                        pass
                    else:
                        directory = self._directory
                        if directory is None:
                            raise RuntimeRefusedError("STATUS_CURRENT_LISTENER_UNAVAILABLE")
                        os.unlink(_NAME, dir_fd=directory.fd)
                        os.fsync(directory.fd)
            except (OSError, RuntimeError, ValueError):
                self._failed = True
                raise
            finally:
                if self._directory is not None:
                    self._directory.close()
