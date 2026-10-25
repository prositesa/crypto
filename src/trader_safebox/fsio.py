"""SF1 verified shared-file READ snapshots (.cache/si-design/PLAN.md 4.1, SI5).

This Linux-only primitive reads one flat entry through owned directory/file FDs.
Its privileged caller supplies the folder policy, real verifier and SECURITY_EVENT
sink. A successful result is the exact immutable copy that verifier accepted,
never a name to reopen. This is not a signed-release loader, approval pin, writer
or production RootPolicy. SF1 WRITE and those composition duties remain separate.
"""

import os
import re
import stat
import sys
from collections.abc import Callable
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
    folder: Path,
    name_pattern: re.Pattern[str],
    max_bytes: int,
    verify: Callable[[bytes], bool],
    security_event: Callable[[str], None],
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


def _close_all(owned: list[int], primary: BaseException | None) -> None:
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
        _close_all(owned, primary)
