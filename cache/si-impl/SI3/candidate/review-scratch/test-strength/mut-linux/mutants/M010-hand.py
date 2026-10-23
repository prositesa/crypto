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
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, NoReturn, cast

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


def _read_authenticated_fd(
    fd: int, uid: int, keys: tuple[Subkeys, ...] | None, namespace: str | None
) -> tuple[str, _Opened | None]:
    """Read/authenticate borrowed fresh offset-zero FD; never close, seek or retry.

    This is the original read tail, not an authentication/flock capability API.
    Its caller owns the descriptor and ordinary syscall-error mapping; the
    adjacent open helper applies that original mapping exactly once. An owner
    must retain the same checked parent/lock/old FD through any later mutation.
    No latestness, clock, transformation, key lookup or nonce is supplied here.
    """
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


def _open_authenticated_at(
    parent_fd: int,
    uid: int,
    keys: tuple[Subkeys, ...] | None,
    namespace: str | None,
    fds: list[int],
) -> tuple[str, _Opened | None, int | None]:
    """Open fixed primary under a caller-held checked parent and retain its FD.

    Every returned FD is already in the caller-owned list, including refusals
    after open. This function closes neither that list nor borrowed handles.
    None means no FD was returned/registered, not no syscall effect. Private
    tuple/int facts confer no authentication, lock or publication authority.
    Ordinary handler failures and active controls propagate to owner cleanup.
    """
    fd: int | None = None
    primary = True
    try:
        fd = _acquire("vault.tv1", _FILE_FLAGS, fds, dir_fd=parent_fd)
        primary = False
        reason, answer = _read_authenticated_fd(fd, uid, keys, namespace)
    except OSError as error:
        return _fs_reason(error, primary=primary), None, fd
    except Exception:  # noqa: BLE001 -- Original fixed storage refusal, without foreign detail.
        return "STORAGE", None, fd
    else:
        return reason, answer, fd


def _perform(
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
    except OSError as error:
        return _fs_reason(error, primary=primary), None
    except Exception:  # noqa: BLE001 -- Fixed storage refusal without path/library detail.
        return "STORAGE", None
    reason, answer, _ = _open_authenticated_at(parent, uid, keys, namespace, fds)
    return "UNAVAILABLE", answer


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


# The retained module documentation and read helpers describe the accepted
# reader. Everything below is a separate PRIVATE cache mechanics prototype.
type _PrimaryState = Literal["NOT_ATTEMPTED", "ATTEMPTED_UNKNOWN", "REPLACE_RETURNED"]
type _PreviousState = Literal["UNCHANGED", "ATTEMPTED_UNKNOWN", "REPLACE_RETURNED"]
type _BarrierState = Literal["NONE", "PREVIOUS_FSYNC_RETURNED", "PRIMARY_FSYNC_RETURNED"]
type _WriteReason = Literal["OK", "SHAPE", "PERMISSIONS", "STORAGE"]
type _FileIdentity = tuple[int, int]
_TEMP_TOKEN_HEX_CHARS = 16
_WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_w_open, _w_fstat, _w_fchmod = os.open, os.fstat, os.fchmod
_w_write, _w_fsync, _w_close = os.write, os.fsync, os.close
_w_link, _w_replace, _w_stat, _w_unlink = os.link, os.replace, os.stat, os.unlink


class _ReplaceOutcome(NamedTuple):
    """Closed syscall facts; reason alone never authorizes mutation replay."""

    primary: _PrimaryState
    previous: _PreviousState
    barrier: _BarrierState
    cleanup_failed: bool
    reason: _WriteReason
    possible_orphan: bool


@dataclass(slots=True, repr=False, eq=False)
class _WriteAttempt:
    """Private bookkeeping, never returned or used as an auth/lock capability."""

    primary: _PrimaryState = "NOT_ATTEMPTED"
    previous: _PreviousState = "UNCHANGED"
    barrier: _BarrierState = "NONE"
    cleanup_failed: bool = False
    reason: _WriteReason = "STORAGE"
    possible_orphan: bool = False
    fds: list[int] = field(default_factory=list)
    names: dict[str, _FileIdentity] = field(default_factory=dict)


def _write_shape(parent: object, old: object, data: object, token: object, uid: object) -> bool:
    """Check native shapes before len/comparison, not the caller's authentication."""
    return (
        sys.platform == "linux"
        and os.name == "posix"
        and type(parent) is int
        and parent >= 0
        and type(old) is int
        and old >= 0
        and type(uid) is int
        and 0 <= uid < _UID_SENTINEL
        and type(data) is bytes
        and len(data) <= MAX_FILE_BYTES
        and type(token) is str
        and len(token) == _TEMP_TOKEN_HEX_CHARS
        and all(character in "0123456789abcdef" for character in token)
    )


def _write_identity(info: os.stat_result) -> _FileIdentity:
    return info.st_dev, info.st_ino


def _write_named_file(parent: int, name: str, identity: _FileIdentity, uid: int) -> bool:
    """Check a fixed held-directory entry without following its final symlink."""
    info = _w_stat(name, dir_fd=parent, follow_symlinks=False)
    return _file_ok(info, uid) and _write_identity(info) == identity


def _write_preflight(parent: int, old: int, uid: int) -> bool:
    """Check held metadata and primary identity; raw FDs prove no flock or auth."""
    parent_info, old_info = _w_fstat(parent), _w_fstat(old)
    if (
        not _directory_ok(parent_info, uid, final=True)
        or not _file_ok(old_info, uid)
        or not 0 <= old_info.st_size <= MAX_FILE_BYTES
        or not _write_named_file(parent, "vault.tv1", _write_identity(old_info), uid)
    ):
        return False
    try:
        previous = _w_stat("vault.tv1.prev", dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return True
    return _file_ok(previous, uid)


def _register_write_fd(fd: int, fds: list[int]) -> None:
    """Register immediately or attempt the still-unregistered FD close once."""
    try:
        fds.append(fd)
    except BaseException:
        try:  # noqa: SIM105 -- Preserve first failure without allocating another manager.
            _w_close(fd)
        except BaseException:  # noqa: BLE001, S110 -- Preserve registration/control failure.
            pass
        raise


def _create_write_tmp(parent: int, name: str, uid: int, attempt: _WriteAttempt) -> int | None:
    """Only returned exclusive creation plus recorded identity owns a name.

    A creation that performs its effect then raises may leave an unregistered
    name/FD. Never infer ownership after that raised call, including EEXIST.
    """
    attempt.possible_orphan = True
    fd = _w_open(name, _WRITE_FLAGS, _FILE_MODE, dir_fd=parent)
    _register_write_fd(fd, attempt.fds)
    info = _w_fstat(fd)
    attempt.names[name] = _write_identity(info)
    attempt.possible_orphan = False
    _w_fchmod(fd, _FILE_MODE)
    if not _file_ok(_w_fstat(fd), uid):
        attempt.reason = "PERMISSIONS"
        return None
    return fd


def _write_all(fd: int, data: bytes) -> bool:
    """Advance only by positive native reported writes, bounded by the bytes."""
    view = memoryview(data)
    try:
        offset = 0
        while offset < len(view):
            written = _w_write(fd, view[offset:])
            if type(written) is not int or not 0 < written <= len(view) - offset:
                return False
            offset += written
        return True
    finally:
        view.release()


def _close_write_tmp(fd: int, attempt: _WriteAttempt) -> None:
    """Remove before one close attempt, so an ambiguous failure is never retried."""
    attempt.fds.remove(fd)
    try:
        _w_close(fd)
    except BaseException:
        attempt.cleanup_failed = True
        raise


def _link_write_previous(
    parent: int, old: int, name: str, uid: int, attempt: _WriteAttempt
) -> bool:
    """Retain a positively returned link identity before any previous replace."""
    attempt.possible_orphan = True
    _w_link("vault.tv1", name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
    info = _w_stat(name, dir_fd=parent, follow_symlinks=False)
    attempt.names[name] = _write_identity(info)
    attempt.possible_orphan = False
    fd = _w_open(name, _FILE_FLAGS, dir_fd=parent)
    _register_write_fd(fd, attempt.fds)
    linked = _w_fstat(fd)
    if (
        not _file_ok(linked, uid)
        or _write_identity(linked) != _write_identity(_w_fstat(old))
        or not _write_named_file(parent, name, _write_identity(linked), uid)
    ):
        attempt.reason = "PERMISSIONS"
        return False
    return True


def _perform_write_at(
    parent: int, old: int, data: bytes, token: str, uid: int, attempt: _WriteAttempt
) -> None:
    """Perform one conditional replacement with truthful attempted/returned facts."""
    if not _write_preflight(parent, old, uid):
        attempt.reason = "PERMISSIONS"
        return
    name, previous = f".vault.tv1.{token}.tmp", f".vault.tv1.{token}.prev.tmp"
    fd = _create_write_tmp(parent, name, uid, attempt)
    if fd is None or not _write_all(fd, data):
        return
    _w_fsync(fd)
    _close_write_tmp(fd, attempt)
    if not _write_named_file(parent, "vault.tv1", _write_identity(_w_fstat(old)), uid):
        attempt.reason = "PERMISSIONS"
        return
    if not _link_write_previous(parent, old, previous, uid, attempt):
        return
    if not _write_named_file(parent, previous, attempt.names[previous], uid):
        attempt.reason = "PERMISSIONS"
        return
    attempt.previous = "ATTEMPTED_UNKNOWN"
    _w_replace(previous, "vault.tv1.prev", src_dir_fd=parent, dst_dir_fd=parent)
    attempt.previous = "REPLACE_RETURNED"
    _w_fsync(parent)
    attempt.barrier = "PREVIOUS_FSYNC_RETURNED"
    if not _write_named_file(parent, name, attempt.names[name], uid):
        attempt.reason = "PERMISSIONS"
        return
    attempt.primary = "ATTEMPTED_UNKNOWN"
    _w_replace(name, "vault.tv1", src_dir_fd=parent, dst_dir_fd=parent)
    attempt.primary = "REPLACE_RETURNED"
    _w_fsync(parent)
    attempt.barrier = "PRIMARY_FSYNC_RETURNED"
    attempt.reason = "OK"


def _cleanup_write_at(parent: int, attempt: _WriteAttempt, *, unwinding: bool) -> None:
    """Attempt owned cleanup once, retaining commit facts and active control flow.

    Identity-check-then-unlink is conditional on the caller's cooperative lock
    and no concurrent name mutation. It is not an atomic unlink-by-inode and
    does not protect against malicious same-UID/root swaps or ambiguous close.
    """
    pending: BaseException | None = None
    while attempt.fds:
        fd = attempt.fds.pop()
        try:
            _w_close(fd)
        except Exception:  # noqa: BLE001 -- No foreign text escapes; no FD-number retry.
            attempt.cleanup_failed = True
        except BaseException as error:  # noqa: BLE001 -- First cleanup control waits for others.
            attempt.cleanup_failed = True
            if pending is None:
                pending = error
    while attempt.names:
        name, identity = attempt.names.popitem()
        try:
            info = _w_stat(name, dir_fd=parent, follow_symlinks=False)
            if _write_identity(info) == identity:
                _w_unlink(name, dir_fd=parent)
            else:
                attempt.cleanup_failed = attempt.possible_orphan = True
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001 -- Leave uncertain artifacts; never sweep or retry.
            attempt.cleanup_failed = True
        except BaseException as error:  # noqa: BLE001 -- Do not mask an active operation control.
            attempt.cleanup_failed = True
            if pending is None:
                pending = error
    if pending is not None and not unwinding:
        raise pending


def _write_os_reason(error: OSError) -> _WriteReason:
    """Map only safe errno facts; foreign error properties cannot escape."""
    try:
        code = error.errno
        if type(code) is int and code in (errno.EACCES, errno.EPERM, errno.ELOOP, errno.ENOTDIR):
            return "PERMISSIONS"
    except Exception:  # noqa: BLE001 -- No error text/property donation.
        return "STORAGE"
    return "STORAGE"


def _replace_complete_at(
    parent_fd: int, old_fd: int, prepared: bytes, token: str, *, expected_uid: int
) -> _ReplaceOutcome:
    """PRIVATE mechanics, conditional on a trusted authenticated locked owner.

    Borrowed FDs prove neither ancestor/authentication nor flock/lifetime. The
    future internal owner must hold its separate cooperative lock, authenticate
    complete old/new bytes and forbid close/reuse/in-place/name mutation until
    return. We never close/lock/unlock borrowed FDs. We do not authenticate,
    generate/time/order, create a primary, expose FileVault or confer readiness.

    A raised creation/link may leave an unregistered orphan. Cleanup requires a
    positively returned exclusive operation and retained identity, never just a
    matching token/inode after failure. Publication/previous/barrier facts stay
    independent of reason/cleanup failure; no rollback or retry after attempt.
    Returned fsync calls do not prove device/power-loss durability or rollback
    protection. Caller/library copies and async/introspection erasure excluded.
    """
    attempt = _WriteAttempt()
    unwinding = False
    try:
        try:
            if _write_shape(parent_fd, old_fd, prepared, token, expected_uid):
                _perform_write_at(parent_fd, old_fd, prepared, token, expected_uid, attempt)
            else:
                attempt.reason = "SHAPE"
        except OSError as error:
            attempt.reason = _write_os_reason(error)
        except Exception:  # noqa: BLE001 -- Return closed facts without foreign frame/text.
            attempt.reason = "STORAGE"
    except BaseException:
        unwinding = True
        raise
    finally:
        try:
            _cleanup_write_at(parent_fd, attempt, unwinding=unwinding)
        finally:
            del parent_fd, old_fd, prepared, token, expected_uid
    if attempt.cleanup_failed and attempt.reason == "OK":
        attempt.reason = "STORAGE"
    return _ReplaceOutcome(
        attempt.primary,
        attempt.previous,
        attempt.barrier,
        attempt.cleanup_failed,
        attempt.reason,
        attempt.possible_orphan,
    )
