"""SI3 SafeBox owner restored from the retained reader and CORE writer algorithms.

The private reader contracts below remain unchanged; the appended FileVault owns
initialization, CRUD, flock, generation backups, restore and rotation. No Core
module or credential source is imported.

Descriptor-bound authenticated read only; no writer, cache or service state.

Native opaque key holders are captured before I/O, without raw-key copying.
Filesystem checks precede original framing/key/auth/index/namespace checks. A
stable held descriptor may return a historical authenticated generation; no
latest/rollback/durability/signing claim or silent retry is made. Typed graphs
remain owner-trusted. Fixed own errors cover ordinary Exception paths only,
not asynchronous BaseException/caller frames/introspection/immutable erasure.
"""

import errno
import fcntl
import os
import re
import secrets
import stat
import sys
import threading
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, NamedTuple, NoReturn, Self, cast

from trader_safebox.vault.clock import Clock
from trader_safebox.vault.composition import (
    _held_keys,
    _refuse,
    open_entry_record,
    open_index_file,
    seal_entry_record,
    seal_index_file,
)
from trader_safebox.vault.errors import (
    EmptySecretError,
    InvalidNameError,
    SecretNotFoundError,
    SecretTooLargeError,
    SecretWipedError,
    VaultBusyError,
    VaultCommittedCleanupError,
    VaultCommitUncertainError,
    VaultExistsError,
    VaultFileAbsentError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultGenerationChangedError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultPermissionError,
    VaultStorageError,
    VaultUnavailableError,
)
from trader_safebox.vault.fileformat import MAX_FILE_BYTES, VaultHeader
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.index_codec import _namespace, _VaultIndex, make_index
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import Subkeys
from trader_safebox.vault.vault import (
    printable_name,
    target_name,
    validate_entry_name,
    validate_namespace,
    validate_prefix,
)
from trader_safebox.vault.vaultkey import IntakeProblem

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
    return reason, answer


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


# The original 32 reader/kernel definitions above remain AST-exact. This owner
# constructs their actual descriptor, authentication and cooperative-lock graph.
_LOCK_BUDGET_NS = 5_000_000_000
_LOCK_CADENCE_NS = 25_000_000
_NS_PER_SECOND = 1_000_000_000
_UINT64_MAX = 2**64 - 1
_BACKUP_COUNT = 10
_BATCH_STORE_FIELDS = 2
_BACKUP_RECOVERY_COUNT = _BACKUP_COUNT + 1
_BACKUP_NAME = re.compile(r"vault\.tv1\.g([0-9]{12,20})\Z")
_owner_nonce = secrets.token_bytes
_owner_token = secrets.token_hex
_owner_flock = fcntl.flock


class VaultState(StrEnum):
    ABSENT = "ABSENT"
    KEY_MISSING = "KEY_MISSING"
    KEY_MALFORMED = "KEY_MALFORMED"
    KEY_WRONG = "KEY_WRONG"
    FILE_CORRUPT = "FILE_CORRUPT"
    FORMAT_UNSUPPORTED = "FORMAT_UNSUPPORTED"
    PERMISSIONS = "PERMISSIONS"
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"
    OPEN = "OPEN"
    OPEN_UNDER_NEXT_KEY = "OPEN_UNDER_NEXT_KEY"


@dataclass(frozen=True, slots=True)
class VaultHealth:
    state: VaultState
    generation: int | None = None
    entry_count: int | None = None

    @property
    def allows_signing(self) -> bool:
        return self.state in (VaultState.OPEN, VaultState.OPEN_UNDER_NEXT_KEY)


@dataclass(frozen=True, slots=True)
class VaultCheck:
    entry_count: int


@dataclass(frozen=True, slots=True)
class CommitReceipt:
    generation: int
    committed: bool


@dataclass(frozen=True, slots=True)
class BackupRef:
    generation: int
    name: str


@dataclass(frozen=True, slots=True)
class BackupSelector:
    """None selects prev; an integer selects a managed generation, never a path."""

    generation: int | None = None

    def __post_init__(self) -> None:
        if self.generation is not None and (
            type(self.generation) is not int or not 0 <= self.generation <= _UINT64_MAX
        ):
            raise ValueError("invalid backup selector")


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _OwnerConfig:
    directory: str
    keys: FileKeys
    uid: int
    namespace: str
    clock: Clock


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _BatchInput:
    expected_generation: int
    stores: tuple[tuple[str, Secret], ...]
    deletes: tuple[str, ...]


@dataclass(slots=True, repr=False, eq=False)
class _Operation:
    kind: str
    name: str = ""
    value: Secret | None = None
    selector: BackupSelector | None = None
    destination: str = ""
    destination_uid: int = 0
    batch: _BatchInput | None = None
    import_image: bytes | None = None


@dataclass(slots=True, repr=False, eq=False)
class _OwnerResult:
    reason: str = "STORAGE"
    primary: _PrimaryState = "NOT_ATTEMPTED"
    barrier: _BarrierState = "NONE"
    cleanup_failed: bool = False
    generation: int = 0
    changed: bool = False
    backup: BackupRef | None = None


@dataclass(slots=True, repr=False, eq=False)
class _OwnerContext:
    config: _OwnerConfig
    result: _OwnerResult
    fds: list[int] = field(default_factory=list)
    parent: int = -1
    backup: int = -1
    old: int | None = None
    opened: _Opened | None = None
    managed: dict[str, tuple[int, int]] = field(default_factory=dict)


class _OwnerRefusalError(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def _key_candidates(keys: FileKeys) -> tuple[Subkeys, ...]:
    return tuple(key for key in (keys.current, keys.next) if key is not None)


def _selected_current(keys: FileKeys, selected: Subkeys) -> bool:
    current = keys.current
    return (
        current is not None and selected.index is current.index and selected.entry is current.entry
    )


def _intake_reason(keys: FileKeys) -> str:
    return (
        "KEY_MALFORMED"
        if any(p is not IntakeProblem.KEY_MISSING for p in keys.problems)
        else "MISSING"
    )


def _owner_reason(error: Exception) -> str:
    if type(error) is _OwnerRefusalError:
        return error.reason
    native_reasons: dict[type[Exception], str] = {
        SecretNotFoundError: "NOT_FOUND",
        EmptySecretError: "EMPTY",
        SecretTooLargeError: "TOO_LARGE",
        SecretWipedError: "WIPED",
        VaultFileAbsentError: "ABSENT",
        VaultPermissionError: "PERMISSIONS",
        VaultStorageError: "STORAGE",
        VaultBusyError: "BUSY",
        VaultExistsError: "EXISTS",
        VaultCommitUncertainError: "COMMIT_UNCERTAIN",
        VaultCommittedCleanupError: "COMMITTED_CLEANUP_FAILED",
    }
    if type(error) in native_reasons:
        return native_reasons[type(error)]
    if type(error) is VaultUnavailableError and error.args == ("KEY_MALFORMED",):
        return "KEY_MALFORMED"
    if isinstance(error, OSError):
        return _write_os_reason(error)
    return _crypto_reason(error)


def _raise_owner(reason: str) -> NoReturn:
    if reason == "ENTRY_NAME":
        raise InvalidNameError(
            "invalid entry name: use 2 to 41 characters, a-z 0-9 and underscore, "
            "starting with a letter"
        )
    if reason == "PREFIX":
        raise InvalidNameError("invalid prefix: use a-z 0-9 and underscore only")
    if reason == "BUSY":
        raise VaultBusyError
    if reason == "EXISTS":
        raise VaultExistsError
    if reason == "COMMIT_UNCERTAIN":
        raise VaultCommitUncertainError
    if reason == "COMMITTED_CLEANUP_FAILED":
        raise VaultCommittedCleanupError
    if reason == "KEY_MALFORMED":
        raise VaultUnavailableError("KEY_MALFORMED")
    if reason == "NOT_FOUND":
        raise SecretNotFoundError("secret not found")
    if reason == "EMPTY":
        raise EmptySecretError("empty secret")
    if reason == "WIPED":
        raise SecretWipedError("the secret was wiped")
    if reason == "TOO_LARGE":
        raise SecretTooLargeError("secret exceeds vault bound")
    _refuse_read(reason)


def _checked_read(directory: str, keys: FileKeys, uid: int, namespace: str) -> _Opened:
    answer = None
    reason = "STORAGE"
    try:
        answer = read_index(
            directory, _key_candidates(keys), expected_uid=uid, expected_namespace=namespace
        )
    except Exception as error:  # noqa: BLE001 -- Clear native key/path references before fixed error.
        reason = _owner_reason(error)
        if reason == "MISSING":
            reason = _intake_reason(keys)
    finally:
        del directory, keys, uid, namespace
    if answer is None:
        _raise_owner(reason)
    return answer


def assess(directory: str, keys: FileKeys, *, expected_uid: int, namespace: str) -> VaultHealth:
    """Observe the explicit primary; ordinary invalid/I/O/crypto inputs never escape."""
    health = VaultHealth(VaultState.STORAGE_UNAVAILABLE)
    try:
        if type(keys) is not FileKeys:
            return health
        opened = _checked_read(directory, keys, expected_uid, namespace)
        state = (
            VaultState.OPEN
            if _selected_current(keys, opened[2])
            else VaultState.OPEN_UNDER_NEXT_KEY
        )
        health = VaultHealth(state, opened[0].generation, len(opened[1].entries))
    except Exception as error:  # noqa: BLE001 -- Assessment exposes a closed state, no original text.
        reason = _owner_reason(error)
        states = {
            "ABSENT": VaultState.ABSENT,
            "MISSING": VaultState.KEY_MISSING,
            "KEY_MALFORMED": VaultState.KEY_MALFORMED,
            "WRONG": VaultState.KEY_WRONG,
            "CORRUPT": VaultState.FILE_CORRUPT,
            "FORMAT": VaultState.FORMAT_UNSUPPORTED,
            "PERMISSIONS": VaultState.PERMISSIONS,
        }
        if type(error) is VaultUnavailableError and error.args == ("KEY_MALFORMED",):
            reason = "KEY_MALFORMED"
        health = VaultHealth(states.get(reason, VaultState.STORAGE_UNAVAILABLE))
    finally:
        del directory, keys, expected_uid, namespace
    return health


def _owner_parent(parts: tuple[str, ...], uid: int, fds: list[int]) -> int:
    """Retain the original reader's ancestor checks without changing that reader."""
    parent = _acquire("/", _DIR_FLAGS, fds)
    if not _directory_ok(_fstat(parent), uid, final=False):
        raise _OwnerRefusalError("PERMISSIONS")
    for position, part in enumerate(parts):
        parent = _acquire(part, _DIR_FLAGS, fds, dir_fd=parent)
        if not _directory_ok(_fstat(parent), uid, final=position == len(parts) - 1):
            raise _OwnerRefusalError("PERMISSIONS")
    return parent


def _duration(clock: Clock, previous: int | None = None) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or value < 0 or (previous is not None and value < previous):
        raise _OwnerRefusalError("STORAGE")
    return value


def _lock_owner(ctx: _OwnerContext) -> None:
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        fd = os.open("vault.lock", flags | os.O_CREAT | os.O_EXCL, _FILE_MODE, dir_fd=ctx.parent)
    except FileExistsError:
        fd = _acquire("vault.lock", flags, ctx.fds, dir_fd=ctx.parent)
    else:
        _register_write_fd(fd, ctx.fds)
        os.fchmod(fd, _FILE_MODE)
    info = os.fstat(fd)
    if not _file_ok(info, ctx.config.uid) or info.st_size != 0 or info.st_nlink != 1:
        raise _OwnerRefusalError("PERMISSIONS")
    identity = _write_identity(info)
    previous = _duration(ctx.config.clock)
    deadline = previous + _LOCK_BUDGET_NS
    waiter = threading.Event()
    while True:
        now = _duration(ctx.config.clock, previous)
        previous = now
        if now >= deadline:
            raise _OwnerRefusalError("BUSY") from None
        try:
            _owner_flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno == errno.EINTR:
                continue
            if error.errno not in (errno.EAGAIN, errno.EACCES):
                raise
            now = _duration(ctx.config.clock, previous)
            previous = now
            remaining = deadline - now
            if remaining <= 0:
                raise _OwnerRefusalError("BUSY") from None
            waiter.wait(min(remaining, _LOCK_CADENCE_NS) / _NS_PER_SECOND)
            continue
        now = _duration(ctx.config.clock, previous)
        if now >= deadline:
            raise _OwnerRefusalError("BUSY") from None
        current = os.stat("vault.lock", dir_fd=ctx.parent, follow_symlinks=False)
        if (
            not _file_ok(current, ctx.config.uid)
            or current.st_size != 0
            or current.st_nlink != 1
            or _write_identity(current) != identity
        ):
            raise _OwnerRefusalError("PERMISSIONS")
        return


def _open_backup_directory(ctx: _OwnerContext) -> int:
    created = False
    try:
        os.mkdir("backup", _DIRECTORY_MODE, dir_fd=ctx.parent)
        created = True
    except FileExistsError:
        pass
    fd = _acquire("backup", _DIR_FLAGS, ctx.fds, dir_fd=ctx.parent)
    if created:
        os.fchmod(fd, _DIRECTORY_MODE)
    if not _directory_ok(os.fstat(fd), ctx.config.uid, final=True):
        raise _OwnerRefusalError("PERMISSIONS")
    if created:
        os.fsync(ctx.parent)
    ctx.backup = fd
    return fd


def _read_named(ctx: _OwnerContext, parent: int, name: str) -> tuple[_Opened, int]:
    fd = _acquire(name, _FILE_FLAGS, ctx.fds, dir_fd=parent)
    reason, opened = _read_authenticated_fd(
        fd, ctx.config.uid, _key_candidates(ctx.config.keys), ctx.config.namespace
    )
    if opened is None:
        if reason == "MISSING":
            reason = _intake_reason(ctx.config.keys)
        raise _OwnerRefusalError(reason)
    return opened, fd


def _backup_name(generation: int) -> str:
    return f"vault.tv1.g{generation:012d}"


def _scan_managed(ctx: _OwnerContext) -> list[int]:
    """Accept ten normal files plus one crash-before-prune recovery member."""
    generations: list[int] = []
    with os.scandir(ctx.backup) as entries:
        for entry in entries:
            match = _BACKUP_NAME.fullmatch(entry.name)
            if match is None or len(ctx.managed) >= _BACKUP_RECOVERY_COUNT:
                raise _OwnerRefusalError("PERMISSIONS")
            generation = int(match[1])
            if generation > _UINT64_MAX or entry.name != _backup_name(generation):
                raise _OwnerRefusalError("CORRUPT")
            opened, fd = _read_named(ctx, ctx.backup, entry.name)
            if opened[0].generation != generation:
                raise _OwnerRefusalError("CORRUPT")
            ctx.managed[entry.name] = generation, fd
            generations.append(generation)
    return generations


def _checked_unlink(ctx: _OwnerContext, parent: int, name: str, fd: int) -> None:
    if not _write_named_file(parent, name, _write_identity(os.fstat(fd)), ctx.config.uid):
        raise _OwnerRefusalError("PERMISSIONS")
    os.unlink(name, dir_fd=parent)


def _prune_backups(ctx: _OwnerContext) -> None:
    ordered = sorted(ctx.managed, key=lambda name: ctx.managed[name][0], reverse=True)
    for name in ordered[_BACKUP_COUNT:]:
        _, fd = ctx.managed[name]
        _checked_unlink(ctx, ctx.backup, name, fd)
        del ctx.managed[name]
    os.fsync(ctx.backup)


def _link_current_backup(ctx: _OwnerContext, expected_generation: int) -> BackupRef:
    # Recover the only allowed interrupted-prune member before adding another.
    _prune_backups(ctx)
    opened, fd = _read_named(ctx, ctx.parent, "vault.tv1")
    if opened[0].generation != expected_generation:
        raise _OwnerRefusalError("CORRUPT")
    name = _backup_name(expected_generation)
    identity = _write_identity(os.fstat(fd))
    if not _write_named_file(ctx.parent, "vault.tv1", identity, ctx.config.uid):
        raise _OwnerRefusalError("PERMISSIONS")
    try:
        os.link(
            "vault.tv1", name, src_dir_fd=ctx.parent, dst_dir_fd=ctx.backup, follow_symlinks=False
        )
    except FileExistsError:
        if name not in ctx.managed or not _write_named_file(
            ctx.backup, name, identity, ctx.config.uid
        ):
            raise _OwnerRefusalError("CORRUPT") from None
    else:
        backup_opened, backup_fd = _read_named(ctx, ctx.backup, name)
        if (
            backup_opened[0].generation != expected_generation
            or _write_identity(os.fstat(backup_fd)) != identity
        ):
            raise _OwnerRefusalError("CORRUPT")
        ctx.managed[name] = expected_generation, backup_fd
    _prune_backups(ctx)
    return BackupRef(expected_generation, name)


def _create_complete_at(parent: int, data: bytes, token: str, uid: int) -> _ReplaceOutcome:
    """Explicit init/absent restore only: exclusive hard-link publication, never replace."""
    attempt = _WriteAttempt()
    unwinding = False
    try:
        try:
            name = f".vault.tv1.{token}.tmp"
            fd = _create_write_tmp(parent, name, uid, attempt)
            if fd is not None and _write_all(fd, data):
                _w_fsync(fd)
                _close_write_tmp(fd, attempt)
                if not _write_named_file(parent, name, attempt.names[name], uid):
                    attempt.reason = "PERMISSIONS"
                else:
                    attempt.primary = "ATTEMPTED_UNKNOWN"
                    _w_link(
                        name,
                        "vault.tv1",
                        src_dir_fd=parent,
                        dst_dir_fd=parent,
                        follow_symlinks=False,
                    )
                    attempt.primary = "REPLACE_RETURNED"
                    _w_fsync(parent)
                    attempt.barrier = "PRIMARY_FSYNC_RETURNED"
                    attempt.reason = "OK"
        except OSError as error:
            attempt.reason = _write_os_reason(error)
        except Exception:  # noqa: BLE001 -- Only closed native stage facts leave this frame.
            attempt.reason = "STORAGE"
    except BaseException:
        unwinding = True
        raise
    finally:
        _cleanup_write_at(parent, attempt, unwinding=unwinding)
        del parent, data, token, uid
    return _ReplaceOutcome(
        attempt.primary,
        attempt.previous,
        attempt.barrier,
        attempt.cleanup_failed,
        attempt.reason,
        attempt.possible_orphan,
    )


def _apply_outcome(result: _OwnerResult, outcome: _ReplaceOutcome) -> None:
    result.primary = outcome.primary
    result.barrier = outcome.barrier
    result.cleanup_failed = outcome.cleanup_failed
    result.reason = outcome.reason
    if outcome.primary == "REPLACE_RETURNED" and outcome.barrier == "PRIMARY_FSYNC_RETURNED":
        result.changed = True
        result.reason = "COMMITTED_CLEANUP_FAILED" if outcome.cleanup_failed else "OK"
    elif outcome.primary != "NOT_ATTEMPTED":
        result.reason = "COMMIT_UNCERTAIN"


def _written_time(config: _OwnerConfig) -> int:
    value = config.clock.now_utc_ns()
    if type(value) is not int or not 0 <= value <= _UINT64_MAX:
        raise _OwnerRefusalError("STORAGE")
    return value


def _next_generation(values: list[int]) -> int:
    largest = max(values, default=0)
    if type(largest) is not int or not 0 <= largest < _UINT64_MAX:
        raise _OwnerRefusalError("STORAGE")
    return largest + 1


def _checked_token() -> str:
    token = _owner_token(8)
    if (
        type(token) is not str
        or len(token) != _TEMP_TOKEN_HEX_CHARS
        or any(c not in "0123456789abcdef" for c in token)
    ):
        raise _OwnerRefusalError("STORAGE")
    return token


def _publish(ctx: _OwnerContext, data: bytes, generation: int) -> None:
    token = _checked_token()
    ctx.result.generation = generation
    if ctx.old is None:
        outcome = _create_complete_at(ctx.parent, data, token, ctx.config.uid)
    else:
        outcome = _replace_complete_at(
            ctx.parent, ctx.old, data, token, expected_uid=ctx.config.uid
        )
    _apply_outcome(ctx.result, outcome)


def _previous_generation(ctx: _OwnerContext) -> int | None:
    try:
        opened, _ = _read_named(ctx, ctx.parent, "vault.tv1.prev")
    except FileNotFoundError:
        return None
    return opened[0].generation


def _rotate_index(ctx: _OwnerContext, opened: _Opened) -> tuple[_VaultIndex, Subkeys]:
    target = ctx.config.keys.next
    if target is None:
        raise _OwnerRefusalError("MISSING")
    records = []
    for record in opened[1].entries:
        value = open_entry_record(opened[2], ctx.config.namespace, record)
        try:
            records.append(
                seal_entry_record(
                    target,
                    ctx.config.namespace,
                    record.name,
                    value,
                    _owner_nonce,
                    created_utc_ns=record.created_utc_ns,
                    updated_utc_ns=record.updated_utc_ns,
                )
            )
        finally:
            value.wipe()
    return make_index(ctx.config.namespace, tuple(records)), target


def _retain_restore_source(
    ctx: _OwnerContext, source: _Opened, source_fd: int, source_parent: int, source_name: str
) -> None:
    """Keep the authenticated source durable before replacing a corrupt primary/prev."""
    name = _backup_name(source[0].generation)
    identity = _write_identity(os.fstat(source_fd))
    if not _write_named_file(source_parent, source_name, identity, ctx.config.uid):
        raise _OwnerRefusalError("PERMISSIONS")
    if name in ctx.managed:
        if not _write_named_file(ctx.backup, name, identity, ctx.config.uid):
            raise _OwnerRefusalError("CORRUPT")
        return
    _prune_backups(ctx)
    os.link(
        source_name, name, src_dir_fd=source_parent, dst_dir_fd=ctx.backup, follow_symlinks=False
    )
    opened, fd = _read_named(ctx, ctx.backup, name)
    if opened[0].generation != source[0].generation or _write_identity(os.fstat(fd)) != identity:
        raise _OwnerRefusalError("CORRUPT")
    ctx.managed[name] = source[0].generation, fd
    os.fsync(ctx.backup)


def _purge_rotation_history(ctx: _OwnerContext) -> None:
    for name, (_, fd) in tuple(ctx.managed.items()):
        _checked_unlink(ctx, ctx.backup, name, fd)
        del ctx.managed[name]
    if ctx.old is not None:
        _checked_unlink(ctx, ctx.parent, "vault.tv1.prev", ctx.old)
    os.fsync(ctx.backup)
    os.fsync(ctx.parent)


def _export_current(ctx: _OwnerContext, operation: _Operation) -> BackupRef:
    # This component needs no chown/capability or cross-user filesystem grant.
    # ROOT command composition owns any separately approved transfer policy.
    if operation.destination_uid != ctx.config.uid:
        raise _OwnerRefusalError("PERMISSIONS")
    parts = _components(operation.destination, operation.destination_uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    destination = _owner_parent(parts, operation.destination_uid, ctx.fds)
    if ctx.old is None or ctx.opened is None:
        raise _OwnerRefusalError("ABSENT")
    name = _backup_name(ctx.opened[0].generation)
    exists = True
    try:
        os.stat(name, dir_fd=destination, follow_symlinks=False)
    except FileNotFoundError:
        exists = False
    if exists:
        raise _OwnerRefusalError("EXISTS")
    before = os.fstat(ctx.old)
    if not _file_ok(before, ctx.config.uid) or not 0 <= before.st_size <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("PERMISSIONS")
    chunks: list[bytes] = []
    offset = 0
    while offset < before.st_size:
        chunk = os.pread(ctx.old, before.st_size - offset, offset)
        if not chunk:
            raise _OwnerRefusalError("STORAGE")
        chunks.append(chunk)
        offset += len(chunk)
    if _snapshot(before) != _snapshot(os.fstat(ctx.old)):
        raise _OwnerRefusalError("CORRUPT")
    outcome = _export_complete_at(destination, name, b"".join(chunks), ctx.config.uid)
    _apply_outcome(ctx.result, outcome)
    if ctx.result.reason != "OK":
        raise _OwnerRefusalError(ctx.result.reason)
    return BackupRef(ctx.opened[0].generation, name)


def _export_complete_at(parent: int, target: str, data: bytes, uid: int) -> _ReplaceOutcome:
    """Publish a ciphertext export once; partial bytes never occupy its final name."""
    attempt = _WriteAttempt()
    unwinding = False
    try:
        try:
            token = _checked_token()
            name = f".vault.tv1.{token}.tmp"
            fd = _create_write_tmp(parent, name, uid, attempt)
            if fd is not None and _write_all(fd, data):
                _w_fsync(fd)
                _close_write_tmp(fd, attempt)
                if not _write_named_file(parent, name, attempt.names[name], uid):
                    attempt.reason = "PERMISSIONS"
                else:
                    attempt.primary = "ATTEMPTED_UNKNOWN"
                    _w_link(
                        name, target, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False
                    )
                    attempt.primary = "REPLACE_RETURNED"
                    _w_fsync(parent)
                    attempt.barrier = "PRIMARY_FSYNC_RETURNED"
                    attempt.reason = "OK"
        except OSError as error:
            attempt.reason = _write_os_reason(error)
        except Exception:  # noqa: BLE001 -- Closed stage facts; never raw target/bytes/error.
            attempt.reason = "STORAGE"
    except BaseException:
        unwinding = True
        raise
    finally:
        _cleanup_write_at(parent, attempt, unwinding=unwinding)
        del parent, target, data, uid
    return _ReplaceOutcome(
        attempt.primary,
        attempt.previous,
        attempt.barrier,
        attempt.cleanup_failed,
        attempt.reason,
        attempt.possible_orphan,
    )


def _load_owner_current(ctx: _OwnerContext, kind: str) -> _Opened | None:
    parts = _components(ctx.config.directory, ctx.config.uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    ctx.parent = _owner_parent(parts, ctx.config.uid, ctx.fds)
    _lock_owner(ctx)
    reason, opened, old = _open_authenticated_at(
        ctx.parent,
        ctx.config.uid,
        _key_candidates(ctx.config.keys),
        ctx.config.namespace,
        ctx.fds,
    )
    ctx.old, ctx.opened = old, opened
    if kind == "create":
        if old is not None:
            raise _OwnerRefusalError("EXISTS")
        if reason != "ABSENT":
            raise _OwnerRefusalError(reason)
    elif kind != "restore" and opened is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys) if reason == "MISSING" else reason)
    elif (
        kind == "restore"
        and opened is None
        and reason not in ("ABSENT", "CORRUPT", "FORMAT", "WRONG", "MISSING")
    ):
        raise _OwnerRefusalError(reason)
    return opened


def _prepare_create(ctx: _OwnerContext, generations: list[int]) -> tuple[bytes, int]:
    target = ctx.config.keys.current
    if target is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys))
    if generations or _previous_generation(ctx) is not None:
        raise _OwnerRefusalError("EXISTS")
    data = seal_index_file(
        target,
        make_index(ctx.config.namespace, ()),
        1,
        _written_time(ctx.config),
        _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    return data, 1


def _prepare_restore(
    ctx: _OwnerContext,
    selector: BackupSelector | None,
    generations: list[int],
    opened: _Opened | None,
) -> tuple[bytes, int]:
    if selector is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    if selector.generation is None:
        source_name, source_parent = "vault.tv1.prev", ctx.parent
    else:
        source_name, source_parent = _backup_name(selector.generation), ctx.backup
        if source_name not in ctx.managed:
            raise _OwnerRefusalError("NOT_FOUND")
    source, source_fd = _read_named(ctx, source_parent, source_name)
    generations.append(source[0].generation)
    previous_generation = _previous_generation(ctx)
    if previous_generation is not None:
        generations.append(previous_generation)
    if opened is not None:
        generations.append(opened[0].generation)
    generation = _next_generation(generations)
    _retain_restore_source(ctx, source, source_fd, source_parent, source_name)
    data = seal_index_file(
        source[2],
        source[1],
        generation,
        _written_time(ctx.config),
        _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    return data, generation


def _store_index(
    ctx: _OwnerContext, operation: _Operation, opened: _Opened, written: int
) -> _VaultIndex:
    if operation.value is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    records = list(opened[1].entries)
    previous = next((record for record in records if record.name == operation.name), None)
    record = seal_entry_record(
        opened[2],
        ctx.config.namespace,
        operation.name,
        operation.value,
        _owner_nonce,
        created_utc_ns=written if previous is None else previous.created_utc_ns,
        updated_utc_ns=written,
    )
    records = [item for item in records if item.name != operation.name]
    records.append(record)
    return make_index(ctx.config.namespace, tuple(sorted(records, key=lambda item: item.name)))


def _raise_batch(reason: str) -> NoReturn:
    if reason == "GENERATION_CHANGED":
        raise VaultGenerationChangedError
    if reason == "INVALID_BATCH":
        raise VaultUnavailableError("INVALID_BATCH")
    _raise_owner(reason)


def _finish_batch(result: _OwnerResult) -> _OwnerResult:
    if result.reason != "OK":
        _raise_batch(result.reason)
    return result


def _batch_stores(value: object) -> tuple[tuple[str, Secret], ...] | None:
    if type(value) is not tuple:
        return None
    result: list[tuple[str, Secret]] = []
    for pair in value:
        if (
            type(pair) is not tuple
            or len(pair) != _BATCH_STORE_FIELDS
            or type(pair[1]) is not Secret
        ):
            return None
        result.append((_validate_public_name(pair[0]), pair[1]))
    return tuple(result)


def _batch_deletes(value: object) -> tuple[str, ...] | None:
    if type(value) is not tuple:
        return None
    return tuple(_validate_public_name(name) for name in value)


def _capture_batch(
    expected_generation: object, stores: object, deletes: object
) -> tuple[_BatchInput | None, str]:
    result = captured_stores = captured_deletes = None
    reason = "INVALID_BATCH"
    try:
        if type(expected_generation) is int and 0 <= expected_generation <= _UINT64_MAX:
            captured_stores = _batch_stores(stores)
            captured_deletes = _batch_deletes(deletes)
            if captured_stores is not None and captured_deletes is not None:
                names = tuple(name for name, _ in captured_stores) + captured_deletes
                if len(set(names)) == len(names):
                    result = _BatchInput(expected_generation, captured_stores, captured_deletes)
    except Exception as error:  # noqa: BLE001 -- Fixed refusal after caller references clear.
        reason = _owner_reason(error)
    finally:
        del expected_generation, stores, deletes
        captured_stores = captured_deletes = None
    return result, reason


def _check_batch_generation(operation: _Operation, opened: _Opened | None) -> None:
    if operation.kind != "batch":
        return
    if operation.batch is None or opened is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    if operation.batch.expected_generation != opened[0].generation:
        raise _OwnerRefusalError("GENERATION_CHANGED")


def _prepare_batch(
    ctx: _OwnerContext, operation: _Operation, opened: _Opened
) -> tuple[bytes, int] | None:
    batch = operation.batch
    if batch is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    records = tuple(record for record in opened[1].entries if record.name not in batch.deletes)
    if not batch.stores and len(records) == len(opened[1].entries):
        return None
    generation = _next_generation([opened[0].generation])
    written = _written_time(ctx.config)
    index = make_index(ctx.config.namespace, records)
    for name, value in batch.stores:
        index = _store_index(
            ctx, _Operation("store", name=name, value=value), (opened[0], index, opened[2]), written
        )
    data = seal_index_file(
        opened[2],
        index,
        generation,
        written,
        _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    return data, generation


def _prepare_update(
    ctx: _OwnerContext, operation: _Operation, opened: _Opened, generations: list[int]
) -> tuple[bytes, int] | None:
    if any(g > opened[0].generation for g in generations):
        raise _OwnerRefusalError("STORAGE")
    if operation.kind == "batch":
        return _prepare_batch(ctx, operation, opened)
    if operation.kind == "delete" and not any(
        record.name == operation.name for record in opened[1].entries
    ):
        return None
    generation = _next_generation([opened[0].generation])
    index, target = opened[1], opened[2]
    if operation.kind == "delete":
        records = tuple(record for record in index.entries if record.name != operation.name)
        index = make_index(ctx.config.namespace, records)
        written = _written_time(ctx.config)
    elif operation.kind == "store":
        written = _written_time(ctx.config)
        index = _store_index(ctx, operation, opened, written)
    elif operation.kind == "rotate":
        written = _written_time(ctx.config)
        index, target = _rotate_index(ctx, opened)
    else:
        raise _OwnerRefusalError("UNAVAILABLE")
    data = seal_index_file(
        target,
        index,
        generation,
        written,
        _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    if operation.kind == "rotate":
        _validate_rotation_candidate(data, target, ctx.config.namespace, generation)
    return data, generation


def _post_commit_history(ctx: _OwnerContext, kind: str, opened: _Opened | None) -> None:
    if kind == "rotate":
        _purge_rotation_history(ctx)
    if kind == "restore" and opened is None and ctx.old is not None:
        # The selected source was retained and authenticated before publication.
        # Never label the known-unopenable old primary a valid previous backup.
        _checked_unlink(ctx, ctx.parent, "vault.tv1.prev", ctx.old)
        os.fsync(ctx.parent)


@dataclass(frozen=True, slots=True)
class _ArchiveMember:
    parent: int
    name: str
    fd: int
    signature: tuple[int, ...]


def _archive_signature(info: os.stat_result) -> tuple[int, ...]:
    # Our hard links change ctime/nlink, not ciphertext, mode or held identity.
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_uid,
        info.st_gid,
        info.st_mode,
    )


def _capture_archive_member(ctx: _OwnerContext, parent: int, name: str) -> _ArchiveMember | None:
    try:
        fd = _acquire(name, _FILE_FLAGS, ctx.fds, dir_fd=parent)
    except FileNotFoundError:
        return None
    info = os.fstat(fd)
    if not _file_ok(info, ctx.config.uid) or not 0 <= info.st_size <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("PERMISSIONS")
    if not _write_named_file(parent, name, _write_identity(info), ctx.config.uid):
        raise _OwnerRefusalError("PERMISSIONS")
    return _ArchiveMember(parent, name, fd, _archive_signature(info))


def _capture_reinitialization(ctx: _OwnerContext) -> tuple[_ArchiveMember, ...]:
    """Capture safe opaque ciphertext; a lost key cannot authenticate old data."""
    members = []
    for name in ("vault.tv1", "vault.tv1.prev"):
        member = _capture_archive_member(ctx, ctx.parent, name)
        if member is not None:
            members.append(member)
            if name == "vault.tv1":
                ctx.old = member.fd
    _open_backup_directory(ctx)
    with os.scandir(ctx.backup) as entries:
        names: list[str] = []
        for entry in entries:
            match = _BACKUP_NAME.fullmatch(entry.name)
            if match is None or len(names) >= _BACKUP_RECOVERY_COUNT:
                raise _OwnerRefusalError("PERMISSIONS")
            generation = int(match[1])
            if generation > _UINT64_MAX or entry.name != _backup_name(generation):
                raise _OwnerRefusalError("CORRUPT")
            names.append(entry.name)
    for name in sorted(names):
        member = _capture_archive_member(ctx, ctx.backup, name)
        if member is None:
            raise _OwnerRefusalError("PERMISSIONS")
        members.append(member)
    if not members:
        raise _OwnerRefusalError("ABSENT")
    return tuple(members)


def _recovery_directory(
    ctx: _OwnerContext, parent: int, name: str, *, exclusive: bool = False
) -> int:
    created = False
    try:
        os.mkdir(name, _DIRECTORY_MODE, dir_fd=parent)
        created = True
    except FileExistsError:
        if exclusive:
            raise
    fd = _acquire(name, _DIR_FLAGS, ctx.fds, dir_fd=parent)
    if created:
        os.fchmod(fd, _DIRECTORY_MODE)
    info = os.fstat(fd)
    named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (
        not _directory_ok(info, ctx.config.uid, final=True)
        or not _directory_ok(named, ctx.config.uid, final=True)
        or _write_identity(named) != _write_identity(info)
    ):
        raise _OwnerRefusalError("PERMISSIONS")
    return fd


def _link_archive_member(ctx: _OwnerContext, member: _ArchiveMember, destination: int) -> None:
    before = os.fstat(member.fd)
    if _archive_signature(before) != member.signature or not _write_named_file(
        member.parent, member.name, _write_identity(before), ctx.config.uid
    ):
        raise _OwnerRefusalError("PERMISSIONS")
    # A performed-then-raised link remains in its exclusive archive, never swept.
    _w_fsync(member.fd)
    _w_link(
        member.name,
        member.name,
        src_dir_fd=member.parent,
        dst_dir_fd=destination,
        follow_symlinks=False,
    )
    linked = os.stat(member.name, dir_fd=destination, follow_symlinks=False)
    if (
        not _file_ok(linked, ctx.config.uid)
        or _archive_signature(linked) != member.signature
        or _archive_signature(os.fstat(member.fd)) != member.signature
    ):
        raise _OwnerRefusalError("PERMISSIONS")


def _archive_reinitialization(ctx: _OwnerContext, members: tuple[_ArchiveMember, ...]) -> None:
    """Durably retain every old ciphertext name before any primary replacement.

    All archive batches, including partial failures, are retained. No unlink or
    archive pruning is owned by this path. This is cooperative writer isolation,
    not protection against malicious same-UID in-place writes or power loss.
    """
    lost = _recovery_directory(ctx, ctx.parent, "lost")
    archive = _recovery_directory(ctx, lost, f"reinit.{_checked_token()}", exclusive=True)
    backup = _recovery_directory(ctx, archive, "backup", exclusive=True)
    for member in members:
        _link_archive_member(ctx, member, backup if member.parent == ctx.backup else archive)
    _w_fsync(backup)
    _w_fsync(archive)
    _w_fsync(lost)
    _w_fsync(ctx.parent)


def _clear_reinitialized_history(ctx: _OwnerContext, members: tuple[_ArchiveMember, ...]) -> None:
    previous = ctx.old
    for member in members:
        if member.parent == ctx.backup:
            _checked_unlink(ctx, ctx.backup, member.name, member.fd)
        elif member.name == "vault.tv1.prev" and previous is None:
            previous = member.fd
    if previous is not None:
        _checked_unlink(ctx, ctx.parent, "vault.tv1.prev", previous)
    _w_fsync(ctx.backup)
    _w_fsync(ctx.parent)


def _perform_reinitialization(ctx: _OwnerContext) -> None:
    target = ctx.config.keys.current
    if target is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys))
    data = seal_index_file(
        target,
        make_index(ctx.config.namespace, ()),
        1,
        _written_time(ctx.config),
        _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    _validate_rotation_candidate(data, target, ctx.config.namespace, 1)
    parts = _components(ctx.config.directory, ctx.config.uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    ctx.parent = _owner_parent(parts, ctx.config.uid, ctx.fds)
    _lock_owner(ctx)
    members = _capture_reinitialization(ctx)
    _archive_reinitialization(ctx, members)
    _publish(ctx, data, 1)
    if ctx.result.reason != "OK":
        return
    _clear_reinitialized_history(ctx, members)
    ctx.result.backup = _link_current_backup(ctx, 1)


def _authenticate_import(config: _OwnerConfig, data: bytes) -> _Opened:
    """Reconstruct and verify every record; caller bytes are never an approval."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("FORMAT")
    reason, opened = _authenticate(data, _key_candidates(config.keys), config.namespace)
    if opened is None:
        raise _OwnerRefusalError(_intake_reason(config.keys) if reason == "MISSING" else reason)
    for record in opened[1].entries:
        value = open_entry_record(opened[2], config.namespace, record)
        try:
            pass  # Authentication is the operation; no plaintext leaves this owner.
        finally:
            value.wipe()
    return opened


def _owned_image(fd: int, uid: int) -> bytes:
    before = os.fstat(fd)
    if not _file_ok(before, uid) or not 0 < before.st_size <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("PERMISSIONS")
    image = bytearray()
    while len(image) < before.st_size:
        chunk = os.pread(fd, before.st_size - len(image), len(image))
        if not chunk:
            raise _OwnerRefusalError("STORAGE")
        image.extend(chunk)
    data = bytes(image)
    if len(data) != before.st_size or _snapshot(before) != _snapshot(os.fstat(fd)):
        raise _OwnerRefusalError("STORAGE")
    return data


def _perform_import(ctx: _OwnerContext, data: bytes | None) -> None:
    """Explicit ciphertext import only; never restore over a different primary.

    The actual root.sock owner supplies operator custody. This storage primitive
    independently authenticates bytes and holds the original native vault flock.
    No reseal, generation advance, entropy or backup mutation on identical input.
    """
    if data is None:
        raise _OwnerRefusalError("FORMAT")
    incoming = _authenticate_import(ctx.config, data)
    parts = _components(ctx.config.directory, ctx.config.uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    ctx.parent = _owner_parent(parts, ctx.config.uid, ctx.fds)
    try:
        os.stat("vault.tv1", dir_fd=ctx.parent, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        # A foreign/damaged existing vault must not gain even a replacement lock.
        os.stat("vault.lock", dir_fd=ctx.parent, follow_symlinks=False)
    _lock_owner(ctx)
    reason, existing, old = _open_authenticated_at(
        ctx.parent, ctx.config.uid, _key_candidates(ctx.config.keys), ctx.config.namespace, ctx.fds
    )
    ctx.old, ctx.opened = old, existing
    if old is not None:
        if existing is None:
            raise _OwnerRefusalError(reason)
        present = _owned_image(old, ctx.config.uid)
        _authenticate_import(ctx.config, present)
        if present != data:
            raise _OwnerRefusalError("EXISTS")
        ctx.result.reason = "OK"
        ctx.result.generation = existing[0].generation
        return
    if reason != "ABSENT":
        raise _OwnerRefusalError(reason)
    # Reuse the existing exclusive-link publisher and its visibility/cleanup
    # outcome bookkeeping. ctx.old is absent, so _publish cannot replace a file.
    _publish(ctx, data, incoming[0].generation)
    if ctx.result.reason != "OK":
        return
    checked, _ = _read_named(ctx, ctx.parent, "vault.tv1")
    if checked[0].generation != incoming[0].generation:
        raise _OwnerRefusalError("STORAGE")
    observed = _acquire("vault.tv1", _FILE_FLAGS, ctx.fds, dir_fd=ctx.parent)
    final = _owned_image(observed, ctx.config.uid)
    if final != data:
        raise _OwnerRefusalError("STORAGE")
    _authenticate_import(ctx.config, final)


def _perform_owner(ctx: _OwnerContext, operation: _Operation) -> None:
    if operation.kind == "import":
        _perform_import(ctx, operation.import_image)
        return
    if operation.kind == "reinitialize":
        _perform_reinitialization(ctx)
        return
    if operation.kind in ("store", "delete"):
        operation.name = _validate_public_name(operation.name)
    opened = _load_owner_current(ctx, operation.kind)
    _check_batch_generation(operation, opened)
    _open_backup_directory(ctx)
    generations = _scan_managed(ctx)
    prepared: tuple[bytes, int] | None
    if operation.kind == "create":
        prepared = _prepare_create(ctx, generations)
    elif operation.kind == "restore":
        prepared = _prepare_restore(ctx, operation.selector, generations, opened)
    else:
        if opened is None:
            raise _OwnerRefusalError("UNAVAILABLE")
        ctx.result.generation = opened[0].generation
        if operation.kind == "backup":
            ctx.result.backup = _link_current_backup(ctx, opened[0].generation)
            ctx.result.reason = "OK"
            return
        if operation.kind == "export":
            ctx.result.backup = _export_current(ctx, operation)
            ctx.result.reason = "OK"
            return
        prepared = _prepare_update(ctx, operation, opened, generations)
    if prepared is None:
        ctx.result.reason = "OK"
        return
    data, generation = prepared
    _publish(ctx, data, generation)
    if ctx.result.reason != "OK":
        return
    _post_commit_history(ctx, operation.kind, opened)
    ctx.result.backup = _link_current_backup(ctx, generation)


def _run_owner(config: _OwnerConfig, operation: _Operation) -> _OwnerResult:
    result = _OwnerResult()
    context = _OwnerContext(config, result)
    unwinding = False
    try:
        try:
            _perform_owner(context, operation)
        except Exception as error:  # noqa: BLE001 -- No original detail leaves reference-bearing owner.
            if result.primary == "REPLACE_RETURNED" and result.barrier == "PRIMARY_FSYNC_RETURNED":
                result.reason = "COMMITTED_CLEANUP_FAILED"
            elif result.primary != "NOT_ATTEMPTED":
                result.reason = "COMMIT_UNCERTAIN"
            else:
                result.reason = _owner_reason(error)
    except BaseException:
        unwinding = True
        raise
    finally:
        failed = _close_once(context.fds, unwinding=unwinding)
        if failed:
            result.cleanup_failed = True
            if result.primary == "REPLACE_RETURNED" and result.barrier == "PRIMARY_FSYNC_RETURNED":
                result.reason = "COMMITTED_CLEANUP_FAILED"
            elif result.primary != "NOT_ATTEMPTED":
                result.reason = "COMMIT_UNCERTAIN"
            elif result.reason == "OK":
                result.reason = "STORAGE"
        operation.value = None
        operation.batch = None
        operation.import_image = None
        del context, config, operation
    return result


def _finish_owner(result: _OwnerResult) -> _OwnerResult:
    if result.reason != "OK":
        _raise_owner(result.reason)
    return result


class _ReadResult(NamedTuple):
    reason: str
    value: object


def _closed_read(config: _OwnerConfig, kind: str, name: str = "", prefix: str = "") -> _ReadResult:
    reason = "STORAGE"
    value: object = None
    opened = record = secret = None
    try:
        name, prefix = _validated_query(kind, name, prefix)
        opened = _checked_read(config.directory, config.keys, config.uid, config.namespace)
        if kind == "generation":
            value = opened[0].generation
        elif kind == "names":
            value = tuple(
                sorted(item.name for item in opened[1].entries if item.name.startswith(prefix))
            )
        elif kind in ("exists", "fetch"):
            record = next((item for item in opened[1].entries if item.name == name), None)
            if kind == "exists":
                value = record is not None
            elif record is None:
                return _ReadResult("NOT_FOUND", name)
            else:
                value = open_entry_record(opened[2], config.namespace, record)
        elif kind == "check":
            count = 0
            for record in opened[1].entries:
                secret = open_entry_record(opened[2], config.namespace, record)
                try:
                    count += 1
                finally:
                    secret.wipe()
                    secret = None
            value = VaultCheck(count)
        else:
            return _ReadResult("UNAVAILABLE", None)
        reason = "OK"
    except Exception as error:  # noqa: BLE001 -- No key/index/foreign exception in outward frames.
        reason, value = _owner_reason(error), None
    finally:
        del config, kind, name, prefix, opened, record, secret
    return _ReadResult(reason, value)


def _finish_read(result: _ReadResult) -> object:
    if result.reason == "NOT_FOUND" and type(result.value) is str:
        safe_name = printable_name(result.value)
        del result
        raise SecretNotFoundError(f"no entry named {safe_name}")
    if result.reason != "OK":
        _raise_owner(result.reason)
    return result.value


def _validate_public_name(value: str, *, prefix: bool = False) -> str:
    answer = None
    try:
        answer = validate_prefix(value) if prefix else validate_entry_name(value)
    except InvalidNameError:
        answer = None
    finally:
        del value
    if answer is None:
        raise _OwnerRefusalError("PREFIX" if prefix else "ENTRY_NAME")
    return answer


def _validated_query(kind: str, name: str, prefix: str) -> tuple[str, str]:
    if kind == "names":
        prefix = _validate_public_name(prefix, prefix=True)
    elif kind in ("exists", "fetch"):
        name = _validate_public_name(name)
    return name, prefix


def _validate_rotation_candidate(
    data: bytes, target: Subkeys, namespace: str, generation: int
) -> None:
    header, index, selected = open_index_file(data, (target,), expected_namespace=namespace)
    if (
        header.generation != generation
        or selected.index is not target.index
        or selected.entry is not target.entry
    ):
        raise _OwnerRefusalError("CORRUPT")
    for record in index.entries:
        value = open_entry_record(target, namespace, record)
        value.wipe()


def _closed_target_name(config: _OwnerConfig, name: str) -> _ReadResult:
    result = _ReadResult("UNAVAILABLE", None)
    try:
        name = _validate_public_name(name)
        result = _ReadResult("OK", target_name(config.namespace, name))
    except Exception as error:  # noqa: BLE001 -- Ref-bearing validation errors stay inside this boundary.
        result = _ReadResult(_owner_reason(error), None)
    finally:
        del config, name
    return result


class FileVault:
    """Linux-only SafeBox vault. Construction captures inputs; only create initializes."""

    __slots__ = ("_config",)

    def __init__(
        self, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
    ) -> None:
        config = None
        try:
            if _components(directory, expected_uid) is not None and type(keys) is FileKeys:
                config = _OwnerConfig(
                    directory, keys, expected_uid, validate_namespace(namespace), clock
                )
        except Exception:  # noqa: BLE001 -- No caller text retained on constructor refusal.
            config = None
        finally:
            del directory, keys, expected_uid, namespace, clock
        if config is None:
            del self
            raise VaultPermissionError
        self._config = config

    def __repr__(self) -> str:
        return "<FileVault>"

    @classmethod
    def create(
        cls, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
    ) -> Self:
        reason, vault = "PERMISSIONS", None
        try:
            vault = cls(
                directory, keys, expected_uid=expected_uid, namespace=namespace, clock=clock
            )
        except Exception as error:  # noqa: BLE001 -- Raise fixed errors only after constructor refs clear.
            reason = _owner_reason(error)
        finally:
            del cls, directory, keys, expected_uid, namespace, clock
        if vault is None:
            _raise_owner(reason)
        result = _run_owner(vault._config, _Operation("create"))
        if result.reason != "OK":
            del vault
        _finish_owner(result)
        return vault

    @classmethod
    def reinitialize(
        cls, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
    ) -> Self:
        """Explicit lost-key recovery; archive old ciphertext before empty g1."""
        reason, vault = "PERMISSIONS", None
        try:
            vault = cls(
                directory, keys, expected_uid=expected_uid, namespace=namespace, clock=clock
            )
        except Exception as error:  # noqa: BLE001 -- Raise fixed errors only after constructor refs clear.
            reason = _owner_reason(error)
        finally:
            del cls, directory, keys, expected_uid, namespace, clock
        if vault is None:
            _raise_owner(reason)
        result = _run_owner(vault._config, _Operation("reinitialize"))
        if result.reason != "OK":
            del vault
        _finish_owner(result)
        return vault

    @classmethod
    def open(
        cls, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
    ) -> Self:
        reason, vault = "PERMISSIONS", None
        try:
            vault = cls(
                directory, keys, expected_uid=expected_uid, namespace=namespace, clock=clock
            )
        except Exception as error:  # noqa: BLE001 -- Raise fixed errors only after constructor refs clear.
            reason = _owner_reason(error)
        finally:
            del cls, directory, keys, expected_uid, namespace, clock
        if vault is None:
            _raise_owner(reason)
        result = _closed_read(vault._config, "generation")
        if result.reason != "OK":
            del vault
        _finish_read(result)
        return vault

    @property
    def namespace(self) -> str:
        return self._config.namespace

    def target_name(self, name: str) -> str:
        result = _closed_target_name(self._config, name)
        del self, name
        return cast("str", _finish_read(result))

    def status(self) -> VaultHealth:
        config = self._config
        return assess(
            config.directory, config.keys, expected_uid=config.uid, namespace=config.namespace
        )

    def generation(self) -> int:
        result = _closed_read(self._config, "generation")
        del self
        return cast("int", _finish_read(result))

    def _read(self) -> _Opened:
        config = self._config
        return _checked_read(config.directory, config.keys, config.uid, config.namespace)

    def batch(
        self,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> CommitReceipt:
        """Compare the authenticated generation and publish every edit together.

        Caller-owned Secrets are never wiped here. A generation conflict has no
        publication or entropy side effect; callers must re-read their inputs.
        """
        captured, reason = _capture_batch(expected_generation, stores, deletes)
        result = None
        if captured is not None:
            result = _run_owner(self._config, _Operation("batch", batch=captured))
        del self, expected_generation, stores, deletes, captured
        if result is None:
            _raise_batch(reason)
        result = _finish_batch(result)
        return CommitReceipt(result.generation, result.changed)

    def import_image(self, image: bytes) -> CommitReceipt:
        """Explicit authenticated no-overwrite import; no Root approval is minted.

        A same-image retry is read-only under the original flock. A different
        valid primary, corruption or an uncertain publication never gets replaced.
        Native Root intent/transport belongs to the dedicated import owner.
        """
        operation = _Operation("import", import_image=image)
        result = _run_owner(self._config, operation)
        del self, image, operation
        # Import's Root refusal response must not hide an unconfirmed native close
        # behind a pre-publication EXISTS/key/format refusal. Old writer APIs and
        # post-publication committed/uncertain outcome relations remain unchanged.
        if result.cleanup_failed and result.primary == "NOT_ATTEMPTED":
            _raise_owner("STORAGE")
        result = _finish_owner(result)
        return CommitReceipt(result.generation, result.changed)

    def store(self, name: str, secret: Secret) -> None:
        operation = _Operation("store", name=name, value=secret)
        result = _run_owner(self._config, operation)
        del self, name, secret, operation
        _finish_owner(result)

    def fetch(self, name: str) -> Secret:
        result = _closed_read(self._config, "fetch", name=name)
        del self, name
        return cast("Secret", _finish_read(result))

    def exists(self, name: str) -> bool:
        result = _closed_read(self._config, "exists", name=name)
        del self, name
        return cast("bool", _finish_read(result))

    def names(self, prefix: str = "") -> tuple[str, ...]:
        result = _closed_read(self._config, "names", prefix=prefix)
        del self, prefix
        return cast("tuple[str, ...]", _finish_read(result))

    def delete(self, name: str) -> bool:
        result = _run_owner(self._config, _Operation("delete", name=name))
        del self, name
        return _finish_owner(result).changed

    def check(self) -> VaultCheck:
        result = _closed_read(self._config, "check")
        del self
        return cast("VaultCheck", _finish_read(result))

    def rotate(self) -> CommitReceipt:
        result = _run_owner(self._config, _Operation("rotate"))
        del self
        result = _finish_owner(result)
        return CommitReceipt(result.generation, result.changed)

    def backup(self) -> BackupRef:
        result = _run_owner(self._config, _Operation("backup"))
        del self
        result = _finish_owner(result)
        if result.backup is None:
            raise VaultStorageError
        return result.backup

    def restore(self, source: BackupSelector) -> CommitReceipt:
        if type(source) is not BackupSelector:
            del self, source
            raise VaultUnavailableError("invalid backup selector")
        result = _run_owner(self._config, _Operation("restore", selector=source))
        del self, source
        result = _finish_owner(result)
        return CommitReceipt(result.generation, result.changed)

    def export_backup(self, destination_directory: str, *, destination_uid: int) -> BackupRef:
        operation = _Operation(
            "export", destination=destination_directory, destination_uid=destination_uid
        )
        result = _run_owner(self._config, operation)
        del self, destination_directory, destination_uid, operation
        result = _finish_owner(result)
        if result.backup is None:
            raise VaultStorageError
        return result.backup
