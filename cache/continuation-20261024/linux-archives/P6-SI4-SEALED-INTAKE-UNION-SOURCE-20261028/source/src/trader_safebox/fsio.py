"""SF1 verified shared-file READ and atomic WRITE (.cache/si-design/PLAN.md 4.1, SI5).

This Linux-only primitive reads one flat entry through owned directory/file FDs.
Its privileged caller supplies the folder policy, real verifier and SECURITY_EVENT
sink. A successful result is the exact immutable copy that verifier accepted,
never a name to reopen. WRITE records native publication/durability truth.
Neither primitive supplies a signed-release loader, approval pin or production
RootPolicy. Those composition duties remain separate.
"""

import os
import re
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

_READ_CHUNK_BYTES: Final = 64 * 1024
INVALID_CONFIG: Final = "SF1_INVALID_CONFIG"
INVALID_NAME: Final = "SF1_INVALID_NAME"
READ_REFUSED: Final = "SF1_READ_REFUSED"
FILE_REFUSED: Final = "SF1_FILE_REFUSED"
SIZE_REFUSED: Final = "SF1_SIZE_REFUSED"
VERIFY_REFUSED: Final = "SF1_VERIFY_REFUSED"
EVENT_REFUSED: Final = "SF1_EVENT_REFUSED"
CLOSE_REFUSED: Final = "SF1_CLOSE_REFUSED"


class FsioRefusedError(ValueError):
    """A fixed code only: no shared name, content or native error text."""


def _configuration(
    folder: object,
    name_pattern: object,
    max_bytes: object,
    verify: object,
    security_event: object,
) -> None:
    if (
        sys.platform != "linux"
        or any(
            type(getattr(os, flag, None)) is not int
            for flag in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC")
        )
        or not isinstance(folder, Path)
        or not folder.is_absolute()
        or ".." in folder.parts
        or "\x00" in str(folder)
        or type(max_bytes) is not int
        or max_bytes <= 0
        or not isinstance(name_pattern, re.Pattern)
        or type(name_pattern.pattern) is not str
        or not callable(verify)
        or not callable(security_event)
    ):
        raise FsioRefusedError(INVALID_CONFIG)


def _entry_name(name: str, name_pattern: re.Pattern[str]) -> bool:
    return (
        type(name) is str
        and name not in {"", ".", ".."}
        and not any(character in name for character in ("\x00", "/", "\\"))
        and name_pattern.fullmatch(name) is not None
    )


def _event(security_event: Callable[[str], None]) -> None:
    try:
        security_event(INVALID_NAME)
    except BaseException:  # noqa: BLE001 - a faulty event sink must refuse without data leakage.
        raise FsioRefusedError(EVENT_REFUSED) from None


def _verify_copy(data: bytes, verify: Callable[[bytes], bool]) -> None:
    try:
        accepted = verify(data)
    except BaseException:  # noqa: BLE001 - verifier failures are data-free refusals, never success.
        raise FsioRefusedError(VERIFY_REFUSED) from None
    if accepted is not True:
        raise FsioRefusedError(VERIFY_REFUSED)


def _close_one(descriptor: int, owned: list[int]) -> None:
    # Linux close releases the FD even on a later reported error. Never retry a
    # descriptor number that another thread could have reused after that close.
    owned.remove(descriptor)
    try:
        os.close(descriptor)
    except OSError:
        raise FsioRefusedError(CLOSE_REFUSED) from None


def _close_owned_descriptors(owned: list[int], primary: BaseException | None) -> None:
    failures: list[Exception] = []
    while owned:
        try:
            _close_one(owned[-1], owned)
        except FsioRefusedError as error:
            failures.append(error)
    if failures:
        if primary is not None:
            raise BaseExceptionGroup("SF1 read and cleanup refused", [primary, *failures]) from None
        raise ExceptionGroup("SF1 cleanup refused", failures) from None


def _directory(folder: Path, owned: list[int]) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    current = os.open("/", flags)
    owned.append(current)
    for component in folder.parts[1:]:
        following = os.open(component, flags, dir_fd=current)
        owned.append(following)
        _close_one(current, owned)
        current = following
    return current


def _checked_file(descriptor: int, max_bytes: int) -> None:
    details = os.fstat(descriptor)
    if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
        raise FsioRefusedError(FILE_REFUSED)
    if not 0 <= details.st_size <= max_bytes:
        raise FsioRefusedError(SIZE_REFUSED)


def _copy(descriptor: int, max_bytes: int) -> bytes:
    _checked_file(descriptor, max_bytes)
    chunks: list[bytes] = []
    size = 0
    while True:
        block = os.read(descriptor, min(_READ_CHUNK_BYTES, max_bytes + 1 - size))
        size += len(block)
        if size > max_bytes:
            raise FsioRefusedError(SIZE_REFUSED)
        if not block:
            break
        chunks.append(block)
    _checked_file(descriptor, max_bytes)
    return b"".join(chunks)


def _snapshot(folder: Path, name: str, max_bytes: int, owned: list[int]) -> bytes:
    directory = _directory(folder, owned)
    descriptor = os.open(
        name,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        dir_fd=directory,
    )
    owned.append(descriptor)
    return _copy(descriptor, max_bytes)


def read_verified(
    folder: Path,
    name: str,
    *,
    name_pattern: re.Pattern[str],
    max_bytes: int,
    verify: Callable[[bytes], bool],
    security_event: Callable[[str], None],
) -> bytes | None:
    """Read once, verify that copy once, and return only that exact accepted copy.

    The caller owns trusted per-folder regex/caps and actual signature/hash
    verification. A supplied callback is not proof of release trust by itself.
    Invalid entry names are ignored after a fixed SECURITY_EVENT; no filesystem
    access occurs for them. All other refusals raise a data-free fixed code.

    Every directory component rejects symlinks. Holding dirfd/filefd pins the
    opened object across namespace changes. No owner/mode is assumed for shared
    folders, and this function does not prove a RouterOS read-only mount.
    """
    _configuration(folder, name_pattern, max_bytes, verify, security_event)
    if not _entry_name(name, name_pattern):
        _event(security_event)
        return None
    owned: list[int] = []
    primary: BaseException | None = None
    try:
        try:
            data = _snapshot(folder, name, max_bytes, owned)
        except OSError:
            raise FsioRefusedError(READ_REFUSED) from None
        _verify_copy(data, verify)
    except BaseException as error:
        primary = error
        raise
    else:
        return data
    finally:
        _close_owned_descriptors(owned, primary)


# SF1 WRITE is a primitive only. The caller owns the actual shared-folder policy;
# a completed rename is not a signature, immutable pathname or approval statement.
_TEMP_MODE: Final = 0o600
_FINAL_MODES: Final = frozenset({0o600, 0o640, 0o644})
WRITE_REFUSED: Final = "SF1_WRITE_REFUSED"
TEMP_COLLISION: Final = "SF1_TEMP_COLLISION"
TEMP_REPLACED: Final = "SF1_TEMP_REPLACED"
PUBLICATION_CHANGED: Final = "SF1_PUBLICATION_CHANGED"


@dataclass(frozen=True, slots=True)
class WritePolicy:
    """Explicit root-owned folder rules, never fields of an IPC request.

    The documented owner/group/other-readable file modes are the only choices.
    Directory ownership, writer GID/inheritance and reader access remain the
    consumer's responsibility; this primitive neither chowns nor verifies trust.
    """

    name_pattern: re.Pattern[str]
    temp_pattern: re.Pattern[str]
    max_bytes: int
    final_mode: int


@dataclass(frozen=True, slots=True)
class WriteOutcome:
    """Native publication truth, including a retained pre-publication temporary.

    published=True means our same-directory rename returned success; None means
    attempted but unconfirmed, while False means not attempted. It never means a
    hostile writer cannot replace the name later, or that readers may skip SF1
    copy verification. directory_synced means the following directory fsync
    returned success (False means unconfirmed). Failed cleanup erases neither fact.
    """

    published: bool | None
    directory_synced: bool
    temporary_may_remain: bool


class FsioWriteError(FsioRefusedError):
    """A fixed refusal plus the exact publication stage reached by this call."""

    def __init__(self, code: str, outcome: WriteOutcome) -> None:
        super().__init__(code)
        self.outcome = outcome


@dataclass(slots=True)
class _WriteState:
    published: bool | None = False
    directory_synced: bool = False
    temporary_may_remain: bool = False

    def outcome(self) -> WriteOutcome:
        return WriteOutcome(self.published, self.directory_synced, self.temporary_may_remain)


def _write_pattern(value: object) -> bool:
    return isinstance(value, re.Pattern) and type(value.pattern) is str


def _write_configuration(
    folder: object, policy: object, data: object, security_event: object
) -> None:
    if (
        sys.platform != "linux"
        or any(
            type(getattr(os, flag, None)) is not int
            for flag in ("O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC", "O_CREAT", "O_EXCL", "O_WRONLY")
        )
        or not isinstance(folder, Path)
        or not folder.is_absolute()
        or ".." in folder.parts
        or "\x00" in str(folder)
        or type(policy) is not WritePolicy
        or type(data) is not bytes
        or not callable(security_event)
    ):
        raise FsioRefusedError(INVALID_CONFIG)
    if (
        type(policy.max_bytes) is not int
        or policy.max_bytes <= 0
        or type(policy.final_mode) is not int
        or policy.final_mode not in _FINAL_MODES
        or not _write_pattern(policy.name_pattern)
        or not _write_pattern(policy.temp_pattern)
    ):
        raise FsioRefusedError(INVALID_CONFIG)
    if len(data) > policy.max_bytes:
        raise FsioRefusedError(SIZE_REFUSED)


def _write_all(descriptor: int, data: bytes) -> None:
    remaining = memoryview(data)
    while remaining:
        try:
            count = os.write(descriptor, remaining)
        except InterruptedError:
            # A failed write with EINTR reported no bytes; this is distinct from
            # close, whose descriptor number must never be retried after error.
            continue
        if count <= 0 or count > len(remaining):
            raise FsioRefusedError(WRITE_REFUSED)
        remaining = remaining[count:]


def _same_written_file(
    directory: int,
    name: str,
    descriptor: int,
    size: int,
    mode: int,
    code: str,
    *,
    post_state: _WriteState | None = None,
) -> None:
    actual = os.fstat(descriptor)
    if post_state is not None and actual.st_nlink == 0:
        # No name still links our held inode, even if the final name was replaced.
        post_state.temporary_may_remain = False
    named = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if (
        not stat.S_ISREG(actual.st_mode)
        or actual.st_nlink != 1
        or actual.st_size != size
        or stat.S_IMODE(actual.st_mode) != mode
        or not stat.S_ISREG(named.st_mode)
        or named.st_nlink != 1
        or (actual.st_dev, actual.st_ino) != (named.st_dev, named.st_ino)
    ):
        raise FsioRefusedError(code)


def _publish(
    folder: Path,
    name: str,
    data: bytes,
    policy: WritePolicy,
    temp_name: str,
    owned: list[int],
    state: _WriteState,
) -> None:
    if name == temp_name:
        raise FsioRefusedError(INVALID_CONFIG)
    directory = _directory(folder, owned)
    try:
        descriptor = os.open(
            temp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            _TEMP_MODE,
            dir_fd=directory,
        )
    except FileExistsError:
        raise FsioRefusedError(TEMP_COLLISION) from None
    owned.append(descriptor)
    state.temporary_may_remain = True
    os.fchmod(descriptor, _TEMP_MODE)
    _write_all(descriptor, data)
    os.fchmod(descriptor, policy.final_mode)
    os.fsync(descriptor)
    _same_written_file(
        directory, temp_name, descriptor, len(data), policy.final_mode, TEMP_REPLACED
    )
    # A failing/interrupted rename cannot prove that publication never happened.
    state.published = None
    os.replace(temp_name, name, src_dir_fd=directory, dst_dir_fd=directory)
    state.published = True
    # A same-inode hardlink rename can succeed without removing the temp name.
    # Keep temporary uncertainty until the postcheck justifies clearing it.
    # A competing writer may replace even this name. Detect observed changes,
    # retain publication truth on refusal, and never imply path immutability.
    _same_written_file(
        directory,
        name,
        descriptor,
        len(data),
        policy.final_mode,
        PUBLICATION_CHANGED,
        post_state=state,
    )
    state.temporary_may_remain = False
    os.fsync(directory)
    state.directory_synced = True


def _write_error(error: BaseException, state: _WriteState) -> FsioWriteError:
    known = frozenset(
        {
            INVALID_CONFIG,
            INVALID_NAME,
            FILE_REFUSED,
            SIZE_REFUSED,
            EVENT_REFUSED,
            CLOSE_REFUSED,
            WRITE_REFUSED,
            TEMP_COLLISION,
            TEMP_REPLACED,
            PUBLICATION_CHANGED,
        }
    )
    code = WRITE_REFUSED
    if (
        isinstance(error, FsioRefusedError)
        and len(error.args) == 1
        and type(error.args[0]) is str
        and error.args[0] in known
    ):
        code = error.args[0]
    return FsioWriteError(code, state.outcome())


def _close_write(owned: list[int], state: _WriteState) -> list[FsioWriteError]:
    failures: list[FsioWriteError] = []
    while owned:
        try:
            _close_one(owned[-1], owned)
        except BaseException:  # noqa: BLE001 - still close every other owned FD without retry.
            failures.append(FsioWriteError(CLOSE_REFUSED, state.outcome()))
    return failures


def write_atomic(
    folder: Path,
    name: str,
    data: bytes,
    *,
    policy: WritePolicy,
    temp_name: str,
    security_event: Callable[[str], None],
) -> WriteOutcome | None:
    """Write one bounded copy, fsync, replace by same-dir rename, then fsync dir.

    The explicit temporary name is attempted once: a collision refuses, never
    chooses another name or retries. Invalid flat names emit a fixed event and
    are ignored. A failed write closes FDs but leaves its temporary name alone:
    stat-then-unlink could delete an attacker replacement in this shared folder.
    temporary_may_remain records that cleanup limitation without claiming that
    the current name is still ours. Consumer-owned cleanup needs its own safe
    policy; it must not add a racy unlink to this function.

    FsioWriteError.outcome also reports errors after rename/directory fsync.
    No such failure is rolled back or misreported as never published. All reads
    must still authenticate their own immutable copy against real trusted data.
    """
    state = _WriteState()
    owned: list[int] = []
    primary: FsioWriteError | None = None
    ignored = False
    try:
        try:
            _write_configuration(folder, policy, data, security_event)
            if not _entry_name(name, policy.name_pattern) or not _entry_name(
                temp_name, policy.temp_pattern
            ):
                _event(security_event)
                ignored = True
            else:
                _publish(folder, name, data, policy, temp_name, owned, state)
        except BaseException as error:  # noqa: BLE001 - preserve fixed codes and publication truth.
            primary = _write_error(error, state)
    finally:
        failures = _close_write(owned, state)
        if primary is not None:
            if failures:
                raise ExceptionGroup(
                    "SF1 write and cleanup refused", [primary, *failures]
                ) from None
            raise primary from None
        if failures:
            raise ExceptionGroup("SF1 write cleanup refused", failures) from None
    return None if ignored else state.outcome()
