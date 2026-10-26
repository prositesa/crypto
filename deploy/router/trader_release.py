"""L10 artifact transactions; activation and native broker composition remain HELD.

The deployed caller must be installed/bound by ROOT. Python ports below are
composition seams, not authentication proofs: synthetic unit observations never
establish a native UID, selfcheck, LIVE posture or runtime readiness. This module
accepts no key, provider, shell, source-path or arbitrary command argument.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import io
import json
import os
import re
import secrets
import select
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path
from typing import BinaryIO, Final, Protocol, cast

from deploy.router import release_manifest as rm

DEPLOY_UID: Final = 1003
CORE_UID: Final = 1001
RELEASE_GROUP: Final = 1004
RELEASES: Final = Path("/data/releases")
BOOTSTRAP: Final = "/etc/trader/bootstrap.toml"
PYTHON: Final = "/usr/local/bin/python3"
PROCESS_SECONDS: Final = 120
INPUT_SECONDS: Final = 120
MAX_RECORDS: Final = rm.MAX_MEMBERS
_RECEIPT: Final = "receipt.json"
_STAGE: Final = re.compile(r"stage-[0-9a-f]{32}")
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_ENV: Final = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
_PREFIX_PROBE: Final = (
    "import pathlib,sys; "
    "raise SystemExit(0 if pathlib.Path(sys.prefix).resolve()=="
    "pathlib.Path(sys.argv[1]).resolve() else 78)"
)


class Refused(ValueError):
    """Closed error codes; never foreign output, argv, file content or paths."""


def _hash(value: object) -> str:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise Refused("DIGEST_REFUSED")
    return value


def _version(value: object) -> str:
    return rm.flat_name(rm.release_version(value))


def command(text: object) -> tuple[str, ...]:
    """Exact SSH original-command grammar, without shlex or a shell."""
    if type(text) is not str or len(text) > 20_000:
        raise Refused("COMMAND_REFUSED")
    words = tuple(text.split(" "))
    if any(not word for word in words) or any(c in text for c in "\r\n\t\x00\\'\";|&$`<>"):
        raise Refused("COMMAND_REFUSED")
    if words in (("status",), ("list",), ("install",), ("rollback",), ("logs",), ("backup",), ("pair",)):
        return words
    if words[0] == "have" and 1 < len(words) <= rm.MAX_MEMBERS + 1:
        for word in words[1:]:
            _hash(word)
        return words
    if len(words) == 2 and words[0] == "activate":
        _version(words[1])
        return words
    if len(words) == 3 and words[:2] == ("prune", "--keep"):
        if re.fullmatch(r"[1-9][0-9]{0,2}", words[2]) and int(words[2]) <= MAX_RECORDS:
            return words
    raise Refused("COMMAND_REFUSED")


def read_bundle(stream: BinaryIO) -> bytes:
    """Bound bytes and native descriptor waiting; BytesIO is the explicit unit input."""
    if type(stream) is io.BytesIO:
        data = stream.read(rm.MAX_BUNDLE + 1)
        if len(data) > rm.MAX_BUNDLE:
            raise Refused("INPUT_LIMIT")
        return data
    descriptor = stream.fileno()
    deadline = time.monotonic() + INPUT_SECONDS
    parts: list[bytes] = []
    count = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([descriptor], [], [], remaining)[0]:
            raise Refused("INPUT_TIMEOUT")
        chunk = os.read(descriptor, min(64 * 1024, rm.MAX_BUNDLE - count + 1))
        if not chunk:
            return b"".join(parts)
        count += len(chunk)
        if count > rm.MAX_BUNDLE:
            raise Refused("INPUT_LIMIT")
        parts.append(chunk)


@dataclass(frozen=True, slots=True)
class PlatformFacts:
    observer_uid: int
    bundle_sha256: str
    image: str
    target: rm.Target
    schemas: tuple[tuple[str, int], ...]
    live_authorized: bool
    python_sha256: str

    def __post_init__(self) -> None:
        if type(self.observer_uid) is not int or self.observer_uid != 0:
            raise Refused("FACT_OWNER_REFUSED")
        _hash(self.bundle_sha256)
        _hash(self.python_sha256)
        rm.image_version(self.image)
        if type(self.target) is not rm.Target:
            raise Refused("FACT_TARGET_REFUSED")
        rm.Target(self.target.python, self.target.platform)
        if type(self.live_authorized) is not bool or type(self.schemas) is not tuple:
            raise Refused("FACT_TYPES_REFUSED")
        if len(self.schemas) != len(rm.SCHEMAS):
            raise Refused("SCHEMA_FACTS_REQUIRED")
        for row in self.schemas:
            if type(row) is not tuple or len(row) != 2 or type(row[0]) is not str:
                raise Refused("SCHEMA_FACTS_REQUIRED")
            rm.integer(row[1], 0, rm.MAX_SCHEMA)
        if {row[0] for row in self.schemas} != rm.SCHEMAS:
            raise Refused("SCHEMA_FACTS_REQUIRED")


@dataclass(frozen=True, slots=True)
class CheckObservation:
    observer_uid: int
    uid: int
    bundle_sha256: str
    argv_sha256: str
    executable_sha256: str
    state: str
    exit_code: int

    def __post_init__(self) -> None:
        if type(self.observer_uid) is not int or self.observer_uid != 0:
            raise Refused("CHECK_OWNER_REFUSED")
        if type(self.uid) is not int or self.uid != CORE_UID:
            raise Refused("CHECK_UID_REFUSED")
        for value in (self.bundle_sha256, self.argv_sha256, self.executable_sha256):
            _hash(value)
        if type(self.state) is not str or self.state not in {"PASS", "REFUSED", "UNKNOWN"}:
            raise Refused("CHECK_STATE_REFUSED")
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= 255:
            raise Refused("CHECK_EXIT_REFUSED")


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int

    def __post_init__(self) -> None:
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= 255:
            raise Refused("COMMAND_RESULT_REFUSED")


class Commands(Protocol):
    def run(self, argv: tuple[str, ...], directory: Path) -> object: ...


class FactPort(Protocol):
    def observe(self, bundle_sha256: str) -> object: ...


class BrokerPort(Protocol):
    def selfcheck(self, argv: tuple[str, ...], bundle_sha256: str) -> object: ...


class NativeCommands:
    """Fixed receiver-created argv only; no captured foreign output or key FD."""

    @staticmethod
    def run(argv: tuple[str, ...], directory: Path) -> object:
        result = subprocess.run(
            argv,
            cwd=directory,
            env=_ENV.copy(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            timeout=PROCESS_SECONDS,
            check=False,
        )
        return CommandResult(result.returncode)


def argv_hash(argv: tuple[str, ...]) -> str:
    return rm.digest(json.dumps(argv, separators=(",", ":")).encode("utf-8"))


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


class Directory:
    """Owned no-follow directory descriptor; callers supply an approved root."""

    def __init__(self, path: Path, owner: int, group: int) -> None:
        self.path, self.owner, self.group = path, owner, group
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            self.identity = _identity(os.fstat(self.fd))
            self.check()
        except BaseException:
            os.close(self.fd)
            raise

    def check(self) -> None:
        held = os.fstat(self.fd)
        current = self.path.lstat()
        if (
            _identity(held) != self.identity
            or _identity(current) != self.identity
            or not stat.S_ISDIR(current.st_mode)
            or held.st_uid != self.owner
            or held.st_gid != self.group
            or held.st_mode & 0o022
        ):
            raise Refused("DIRECTORY_REFUSED")

    def close(self) -> None:
        os.close(self.fd)

    def child(self, name: str) -> Directory:
        rm.flat_name(name)
        self.check()
        return Directory(self.path / name, self.owner, self.group)

    def create(self, name: str) -> Directory:
        rm.flat_name(name)
        self.check()
        os.mkdir(name, 0o750, dir_fd=self.fd)
        os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
        return self.child(name)

    def write(self, name: str, data: bytes, *, mode: int = 0o640) -> None:
        rm.flat_name(name)
        self.check()
        descriptor = os.open(
            name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=self.fd
        )
        try:
            os.fchown(descriptor, self.owner, self.group)
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def read(self, name: str, maximum: int) -> bytes:
        rm.flat_name(name)
        self.check()
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self.owner
                or before.st_nlink != 1
                or before.st_mode & 0o022
                or before.st_size > maximum
            ):
                raise Refused("FILE_REFUSED")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                result = stream.read(maximum + 1)
            after = os.fstat(descriptor)
            if len(result) > maximum or before != after:
                raise Refused("FILE_CHANGED")
            return result
        finally:
            os.close(descriptor)

    def names(self) -> list[str]:
        self.check()
        result = []
        with os.scandir(self.fd) as entries:
            for entry in entries:
                if len(result) >= MAX_RECORDS:
                    raise Refused("RECORD_LIMIT")
                result.append(entry.name)
        return sorted(result)

    @contextmanager
    def lock(self) -> Iterator[None]:
        self.check()
        descriptor = os.open(
            ".transaction", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600, dir_fd=self.fd,
        )
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != self.owner or info.st_nlink != 1:
                raise Refused("LOCK_REFUSED")
            if stat.S_IMODE(info.st_mode) != 0o600:
                raise Refused("LOCK_REFUSED")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Refused("BUSY") from None
            yield
        finally:
            os.close(descriptor)


def _remove(directory: Directory, name: str, identity: tuple[int, int]) -> None:
    directory.check()
    child = directory.child(name)
    try:
        if child.identity != identity:
            raise Refused("CLEANUP_IDENTITY_REFUSED")
        for entry in child.names():
            info = os.stat(entry, dir_fd=child.fd, follow_symlinks=False)
            if info.st_uid != directory.owner:
                raise Refused("CLEANUP_OWNER_REFUSED")
            if stat.S_ISDIR(info.st_mode):
                _remove(child, entry, _identity(info))
            else:
                os.unlink(entry, dir_fd=child.fd)
    finally:
        child.close()
    if _identity(os.stat(name, dir_fd=directory.fd, follow_symlinks=False)) != identity:
        raise Refused("CLEANUP_IDENTITY_REFUSED")
    os.rmdir(name, dir_fd=directory.fd)
    os.fsync(directory.fd)


def _rename_new(directory: Directory, old: str, new: str) -> None:
    """Linux atomic no-replace, never a check-then-overwrite rename fallback."""
    directory.check()
    rm.flat_name(old)
    _version(new)
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise Refused("ATOMIC_PUBLISH_UNAVAILABLE") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(directory.fd, old.encode("ascii"), directory.fd, new.encode("ascii"), 1) != 0:
        code = "VERSION_COLLISION" if ctypes.get_errno() == errno.EEXIST else "PUBLISH_REFUSED"
        raise Refused(code)
    os.fsync(directory.fd)
