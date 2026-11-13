"""Linux anchored device-file custody; no HTTP or external-operator authenticator."""

from __future__ import annotations

import fcntl
import os
import stat
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

from trader_dash._device_sources import _Sources
from trader_dash._device_state import (
    _STATE_BYTES,
    _decode,
    _encode,
    _policy,
    _require,
    _Snapshot,
    _State,
)
from trader_domain.portal_devices import DevicePolicy

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import TracebackType

    from trader_domain.clock import Clock

_DIRECTORY_MODE: Final = 0o700


_FILE_MODE: Final = 0o600


_STATE_NAME: Final = "devices.json"


_LOCK_NAME: Final = "devices.lock"


_NEXT_NAME: Final = "devices.next"


_READ_BYTES: Final = 65_536


class CustodyHeldError(RuntimeError):
    """No custody/authentication result may be used; error text has no raw material."""


class CustodyBusyError(CustodyHeldError):
    """Another actual custody operation owns the lock; no operation was attempted."""


@dataclass(frozen=True, slots=True)
class _Anchor:
    path: Path
    descriptor: int
    identity: tuple[int, ...]


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    _require(condition=stat.S_ISDIR(info.st_mode))
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _file_identity(info: os.stat_result, uid: int, gid: int) -> tuple[int, ...]:
    _require(
        condition=stat.S_ISREG(info.st_mode)
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
        and info.st_nlink == 1
        and (info.st_uid, info.st_gid) == (uid, gid)
        and info.st_size <= _STATE_BYTES
    )
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory_flags() -> int:
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


def _read_flags() -> int:
    return os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


def _anchors(directory: object) -> tuple[_Anchor, ...]:
    if not isinstance(directory, Path):
        raise TypeError("CUSTODY_PATH_REQUIRED")
    _require(condition=directory.is_absolute() and ".." not in directory.parts)
    result: list[_Anchor] = []
    descriptors: list[int] = []
    try:
        path = Path("/")
        opened = os.open(path, _directory_flags())
        descriptors.append(opened)
        result.append(_Anchor(path, opened, _directory_identity(os.fstat(opened))))
        for part in directory.parts[1:]:
            opened = os.open(part, _directory_flags(), dir_fd=result[-1].descriptor)
            descriptors.append(opened)
            path /= part
            result.append(_Anchor(path, opened, _directory_identity(os.fstat(opened))))
        return tuple(result)
    except BaseException as error:
        _close_failed_open(tuple(reversed(descriptors)), error)
        raise


def _close_failed_open(descriptors: tuple[int, ...], original: BaseException) -> None:
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            original.add_note("CUSTODY_FAILED_OPEN_CLOSE_HOLD")


def _close_original(descriptor: int, identity: tuple[int, ...]) -> bool:
    try:
        info = os.fstat(descriptor)
        _require(condition=(info.st_dev, info.st_ino) == identity[:2])
        os.close(descriptor)
    except (OSError, ValueError):
        return False
    return True


def _read_all(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    remaining = _STATE_BYTES + 1
    while remaining:
        raw = os.read(descriptor, min(remaining, _READ_BYTES))
        if not raw:
            break
        chunks.append(raw)
        remaining -= len(raw)
    result = b"".join(chunks)
    _require(condition=len(result) <= _STATE_BYTES)
    return result


def _write_all(descriptor: int, raw: bytes) -> None:
    offset = 0
    while offset < len(raw):
        written = os.write(descriptor, raw[offset:])
        _require(condition=written > 0)
        offset += written


class _DeviceFiles:
    """Own original directory/file descriptors and conservative failure holds."""

    def __init__(
        self,
        directory: Path,
        clock: Clock,
        policy: DevicePolicy,
        random_bytes: Callable[[int], bytes],
        *,
        create_lock: bool,
    ) -> None:
        if sys.platform != "linux":
            raise CustodyHeldError("LINUX_CUSTODY_REQUIRED")
        self._uids, self._gids = os.getresuid(), os.getresgid()
        self._uid, self._gid = os.geteuid(), os.getegid()
        _require(condition=self._uids == (self._uid,) * 3 and self._gids == (self._gid,) * 3)
        _require(condition=type(policy) is DevicePolicy)
        self._policy = _policy(asdict(policy))
        self._sources = _Sources.capture(clock, random_bytes)
        self._clock, self._random_bytes = clock, random_bytes
        self._last_ms: int | None = None
        self._mutex = threading.Lock()
        self._closed = self._failed = False
        self._anchors = _anchors(directory)
        self._root = self._anchors[-1].descriptor
        self._lock = -1
        try:
            info = os.fstat(self._root)
            _require(
                condition=(info.st_uid, info.st_gid) == (self._uid, self._gid)
                and stat.S_IMODE(info.st_mode) == _DIRECTORY_MODE
            )
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
            if create_lock:
                flags |= os.O_CREAT | os.O_EXCL
            self._lock = os.open(_LOCK_NAME, flags, _FILE_MODE, dir_fd=self._root)
            if create_lock:
                os.fchmod(self._lock, _FILE_MODE)
                os.fsync(self._lock)
                os.fsync(self._root)
            self._lock_identity = self._file(os.fstat(self._lock))
            _require(condition=os.fstat(self._lock).st_size == 0)
            self._current()
        except BaseException as error:
            opened = (self._lock,) if self._lock >= 0 else ()
            _close_failed_open(
                (*opened, *(anchor.descriptor for anchor in reversed(self._anchors))), error
            )
            raise

    def _file(self, info: os.stat_result) -> tuple[int, ...]:
        return _file_identity(info, self._uid, self._gid)

    def _current(self) -> None:
        if self._closed or self._failed:
            raise CustodyHeldError("CUSTODY_HELD_OR_CLOSED")
        self._sources.check(self._clock, self._random_bytes)
        _require(condition=os.getresuid() == self._uids and os.getresgid() == self._gids)
        for anchor in self._anchors:
            _require(
                condition=_directory_identity(os.fstat(anchor.descriptor))
                == _directory_identity(anchor.path.lstat())
                == anchor.identity
            )
        _require(
            condition=self._file(os.fstat(self._lock))
            == self._file(os.stat(_LOCK_NAME, dir_fd=self._root, follow_symlinks=False))
            == self._lock_identity
        )

    def _after_source_call(self, sources: _Sources, primary: BaseException | None) -> None:
        try:
            _require(condition=self._sources is sources)
            sources.check(self._clock, self._random_bytes)
        except ValueError:
            self._failed = True
            if primary is None:
                raise
            BaseException.add_note(primary, "CUSTODY_SOURCE_POSTCHECK_HOLD")

    @contextmanager
    def _guard(self) -> Iterator[None]:
        if not self._mutex.acquire(blocking=False):
            raise CustodyBusyError("CUSTODY_BUSY")
        locked = False
        try:
            self._current()
            try:
                fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CustodyBusyError("CUSTODY_BUSY") from None
            locked = True
            self._current()
            self._absent(_NEXT_NAME)
            yield
            self._current()
        except CustodyBusyError:
            raise
        except (OSError, ValueError, TypeError):
            self._failed = True
            raise CustodyHeldError("CUSTODY_HOLD") from None
        finally:
            active = sys.exception()
            try:
                if locked:
                    _require(condition=self._file(os.fstat(self._lock)) == self._lock_identity)
                    fcntl.flock(self._lock, fcntl.LOCK_UN)
            except (OSError, ValueError, CustodyHeldError):
                self._failed = True
                if active is None:
                    raise CustodyHeldError("CUSTODY_RELEASE_HOLD") from None
            finally:
                self._mutex.release()

    def _absent(self, name: str) -> None:
        try:
            os.stat(name, dir_fd=self._root, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise ValueError("CUSTODY_UNEXPECTED_FILE")

    def _load(self) -> _Snapshot:
        self._current()
        descriptor = os.open(_STATE_NAME, _read_flags(), dir_fd=self._root)
        try:
            identity = self._file(os.fstat(descriptor))
            raw = _read_all(descriptor)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
                == identity
            )
            state = _decode(raw)
            _require(condition=state.policy == self._policy and _encode(state) == raw)
            self._current()
            return _Snapshot(state, identity)
        finally:
            os.close(descriptor)

    def _target(self, snapshot: _Snapshot | None) -> None:
        if snapshot is None:
            self._absent(_STATE_NAME)
        else:
            _require(
                condition=self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
                == snapshot.identity
            )

    def _commit(self, snapshot: _Snapshot | None, state: _State) -> None:
        raw = _encode(state)
        _require(condition=_decode(raw) == state)
        self._current()
        self._target(snapshot)
        descriptor = os.open(
            _NEXT_NAME,
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
            _FILE_MODE,
            dir_fd=self._root,
        )
        try:
            os.fchmod(descriptor, _FILE_MODE)
            self._file(os.fstat(descriptor))
            _write_all(descriptor, raw)
            os.fsync(descriptor)
            identity = self._file(os.fstat(descriptor))
            os.lseek(descriptor, 0, os.SEEK_SET)
            _require(condition=_read_all(descriptor) == raw)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_NEXT_NAME, dir_fd=self._root, follow_symlinks=False))
                == identity
            )
            self._current()
            self._target(snapshot)
            os.replace(_NEXT_NAME, _STATE_NAME, src_dir_fd=self._root, dst_dir_fd=self._root)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
            )
            os.fsync(self._root)
            self._current()
        finally:
            os.close(descriptor)

    def close(self) -> None:
        """Close only this object's original descriptors; never remove persistent files."""
        if self._closed:
            return
        if not self._mutex.acquire(blocking=False):
            raise CustodyBusyError("CUSTODY_BUSY")
        try:
            self._closed = True
            failure = False
            originals = (
                (self._lock, self._lock_identity),
                *((a.descriptor, a.identity) for a in reversed(self._anchors)),
            )
            for descriptor, identity in originals:
                failure = not _close_original(descriptor, identity) or failure
            if failure:
                raise CustodyHeldError("CUSTODY_CLOSE_HOLD")
        finally:
            self._mutex.release()

    def _close_after_error(self, original: BaseException) -> None:
        try:
            self.close()
        except CustodyHeldError:
            original.add_note("CUSTODY_CLOSE_HOLD")

    def __enter__(self) -> Self:
        self._current()
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        if error is None:
            self.close()
        else:
            self._close_after_error(error)
