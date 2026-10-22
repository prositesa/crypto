"""Descriptor-bound authenticated read only; no writer, cache or service state.

Native opaque key holders are captured before I/O, without raw-key copying.
Filesystem checks precede original framing/key/auth/index/namespace checks. A
stable held descriptor may return a historical authenticated generation; no
latest/rollback/durability/signing claim or silent retry is made. Typed graphs
remain owner-trusted. Fixed own errors cover ordinary Exception paths only,
not asynchronous BaseException/caller frames/introspection/immutable erasure.
"""

import errno
import os
import stat
import sys
from typing import NoReturn, cast

from trader_safebox.vault.composition import _held_keys, _refuse, open_index_file
from trader_safebox.vault.errors import (
    InvalidNameError,
    VaultFileAbsentError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultPermissionError,
    VaultStorageError,
)
from trader_safebox.vault.fileformat import MAX_FILE_BYTES, VaultHeader
from trader_safebox.vault.index_codec import _namespace, _VaultIndex
from trader_safebox.vault.subkeys import Subkeys

type _Opened = tuple[VaultHeader, _VaultIndex, Subkeys]
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_open, _fstat, _read, _close = os.open, os.fstat, os.read, os.close
_UID_SENTINEL = 2**32 - 1
_DIRECTORY_MODE, _FILE_MODE = 0o700, 0o600


def _capture_keys(value: object) -> tuple[Subkeys, ...] | None:
    if type(value) is not tuple:
        return None
    try:
        captured = []
        for item in value:
            held = _held_keys(item)
            if held is None:
                return None
            captured.append(held)
        return tuple(captured)
    except Exception:  # noqa: BLE001 -- Defer malformed shape/constructor failure, not emptykeys.
        return None


def _capture_namespace(value: object) -> str | None:
    try:
        return value if _namespace(value) else None
    except Exception:  # noqa: BLE001 -- Namespace refusal must stay after authentication.
        return None


def _components(directory: object, uid: object) -> tuple[str, ...] | None:
    if (
        sys.platform != "linux"
        or os.name != "posix"
        or type(directory) is not str
        or not directory.startswith("/")
        or directory == "/"
        or "\0" in directory
        or type(uid) is not int
        or not 0 <= uid < _UID_SENTINEL
    ):
        return None
    parts = tuple(directory[1:].split("/"))
    return parts if all(part and part not in (".", "..") for part in parts) else None


def _fs_reason(error: OSError, *, primary: bool) -> str:
    code = error.errno
    if type(code) is int:
        if code in (errno.EACCES, errno.EPERM, errno.ELOOP, errno.ENOTDIR):
            return "PERMISSIONS"
        if code == errno.ENOENT and primary:
            return "ABSENT"
    return "STORAGE"


def _directory_ok(info: os.stat_result, uid: int, *, final: bool) -> bool:
    if not stat.S_ISDIR(info.st_mode):
        return False
    if final:
        return info.st_uid == uid and stat.S_IMODE(info.st_mode) == _DIRECTORY_MODE
    return info.st_uid in (0, uid) and not info.st_mode & 0o022


def _file_ok(info: os.stat_result, uid: int) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == uid
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
    )


def _snapshot(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
    )


def _crypto_reason(error: Exception) -> str:
    if type(error) is VaultFileCorruptError:
        return "CORRUPT"
    if type(error) is VaultFormatError:
        return "FORMAT"
    if type(error) is VaultKeyMissingError:
        return "MISSING"
    if type(error) is VaultKeyWrongError:
        return "WRONG"
    if type(error) is InvalidNameError:
        return "NAME"
    return "UNAVAILABLE"


def _authenticate(
    data: bytes, keys: tuple[Subkeys, ...] | None, namespace: str | None
) -> tuple[str, _Opened | None]:
    try:
        answer = open_index_file(
            data, cast("tuple[Subkeys, ...]", keys), expected_namespace=cast("str", namespace)
        )
    except Exception as error:  # noqa: BLE001 -- No foreign frame/blob/error survives the checker.
        return _crypto_reason(error), None
    return "UNAVAILABLE", answer


def _acquire(path: str, flags: int, fds: list[int], *, dir_fd: int | None = None) -> int:
    fd = _open(path, flags, dir_fd=dir_fd)
    try:
        fds.append(fd)
    except BaseException:
        # Registration can itself fail (e.g. MemoryError). This FD is not in the
        # owned list, so attempt its close exactly once, preserving the failure.
        try:  # noqa: SIM105 -- Avoid allocating a context manager on registration failure.
            _close(fd)
        except BaseException:  # noqa: BLE001, S110 -- Preserve original failure; no raw logging.
            pass
        raise
    return fd


def _perform(  # noqa: PLR0911 -- Each fixed stage refusal remains explicit.
    parts: tuple[str, ...],
    uid: int,
    keys: tuple[Subkeys, ...] | None,
    namespace: str | None,
    fds: list[int],
) -> tuple[str, _Opened | None]:
    primary = False
    try:
        parent = _acquire("/", _DIR_FLAGS, fds)
        if not _directory_ok(_fstat(parent), uid, final=False):
            return "PERMISSIONS", None
        for position, part in enumerate(parts):
            parent = _acquire(part, _DIR_FLAGS, fds, dir_fd=parent)
            if not _directory_ok(_fstat(parent), uid, final=position == len(parts) - 1):
                return "PERMISSIONS", None
        primary = True
        fd = _acquire("vault.tv1", _FILE_FLAGS, fds, dir_fd=parent)
        primary = False
        before = _fstat(fd)
        if not _file_ok(before, uid):
            return "PERMISSIONS", None
        if before.st_size < 0 or before.st_size > MAX_FILE_BYTES:
            return "CORRUPT", None
        chunks: list[bytes] = []
        size = 0
        while True:
            chunk = _read(fd, MAX_FILE_BYTES - size + 1)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                return "CORRUPT", None
            chunks.append(chunk)
        after = _fstat(fd)
        if size != before.st_size or _snapshot(before) != _snapshot(after):
            return "CORRUPT", None
        return _authenticate(b"".join(chunks), keys, namespace)
    except OSError as error:
        return _fs_reason(error, primary=primary), None
    except Exception:  # noqa: BLE001 -- Fixed storage refusal without path/library detail.
        return "STORAGE", None


def _close_once(fds: list[int], *, unwinding: bool) -> bool:
    failed = False
    pending: BaseException | None = None
    while fds:
        fd = fds.pop()
        try:
            _close(fd)
        except Exception:  # noqa: BLE001 -- One attempt; never retry an ambiguous FD number.
            failed = True
        except BaseException as error:  # noqa: BLE001 -- Preserve active process-control exception.
            if pending is None:
                pending = error
    if pending is not None and not unwinding:
        raise pending
    return failed


def _io_closed(
    parts: tuple[str, ...], uid: int, keys: tuple[Subkeys, ...] | None, namespace: str | None
) -> tuple[str, _Opened | None]:
    fds: list[int] = []
    unwinding = False
    try:
        reason, answer = _perform(parts, uid, keys, namespace, fds)
    except BaseException:
        unwinding = True
        raise
    finally:
        close_failed = _close_once(fds, unwinding=unwinding)
    if answer is not None and close_failed:
        return "STORAGE", None
    return reason, answer


def _refuse_read(reason: str) -> NoReturn:
    if reason == "ABSENT":
        raise VaultFileAbsentError
    if reason == "PERMISSIONS":
        raise VaultPermissionError
    if reason == "STORAGE":
        raise VaultStorageError
    _refuse(reason)


def read_index(
    directory: str, candidates: tuple[Subkeys, ...], *, expected_uid: int, expected_namespace: str
) -> _Opened:
    """Read only the explicit primary under checked descriptors; never fetch keys or retry."""
    keys = namespace = parts = answer = None
    reason = "PERMISSIONS"
    try:
        keys = _capture_keys(candidates)
        namespace = _capture_namespace(expected_namespace)
    except Exception:  # noqa: BLE001 -- Capture failures are deferred invalid-context sentinels.
        keys = namespace = None
    finally:
        del candidates, expected_namespace
    try:
        parts = _components(directory, expected_uid)
        if parts is not None:
            reason, answer = _io_closed(parts, expected_uid, keys, namespace)
    except Exception:  # noqa: BLE001 -- Outer fixed error is raised only after all owned refs clear.
        reason, answer = "STORAGE", None
    finally:
        del directory, expected_uid
        keys = namespace = parts = None
    if answer is None:
        _refuse_read(reason)
    return answer
