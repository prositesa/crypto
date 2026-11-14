"""One governed test-only Root control; no command, path, descriptor or payload API.

This public KAT proves a native UID transition and FIFO custody only. It does not
initialize a vault or establish any production Role, installation or key authority.
"""

import __future__

import ast
import ctypes
import errno
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
import re
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import tarfile
import time
import tomllib
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path, PurePosixPath
from threading import Event
from types import ModuleType
from typing import Any, Protocol, cast

FORMAT = "linux-gate.root-control.si9-fd3.v1"
CASE = "si9-fd3"
KAT = b"SI9 public FIFO known-answer fixture v1\n"
MARKER = "LINUX-GATE-RESULT "
SECONDS = 10
REPORT_FD = 4


class ControlError(Exception):
    """A native observation or owned-resource retirement failed."""


def require(condition: object) -> None:
    if not condition:
        raise ControlError("SI9_ROOT_CONTROL_REFUSED")


def protected_hash(path: Path) -> str:
    """Read only the fixed Root-owned snapshot entry, without following a leaf link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == 0)
        require(before.st_nlink == 1 and before.st_mode & 0o022 == 0)
        with os.fdopen(os.dup(fd), "rb") as source:
            data = source.read()
        fields = (
            "st_dev",
            "st_ino",
            "st_uid",
            "st_gid",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        identity = tuple(getattr(before, name) for name in fields)
        require(
            all(
                tuple(getattr(state, name) for name in fields) == identity
                for state in (os.fstat(fd), path.lstat())
            )
        )
        return hashlib.sha256(data).hexdigest()
    finally:
        os.close(fd)


# This second purpose uses DATA identity, never a provider/account/approval declaration.
ROLE_CASE = "sbox-installed-role"
METADATA_CASE = "sbox-installed-metadata"
METADATA_PAYLOAD_FORMAT = "linux-gate.sbox-metadata-payload.v1"
METADATA_FORMAT = "linux-gate.root-control.sbox-installed-metadata.v1"
METADATA_ARTIFACT = "core-builder-subsets.json"
METADATA_PREFIX = "/run/trader-sbox-channel"
METADATA_RECEIPT_LIMIT = 4096
METADATA_IDENTITY_FIELDS = 9
METADATA_ORACLE_AST_SHA256 = "c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538"
METADATA_NATIVE_ASSERTIONS = 15
ROLE_PAYLOAD_FORMAT = "linux-gate.sbox-role-payload.v1"
ROLE_FORMAT = "linux-gate.root-control.sbox-installed-role.v1"
ROLE_SECONDS = 180
ROLE_NATIVE_ASSERTIONS = 18
ROLE_UID = 1010
PROC_UID_FIELDS = 4
ROLE_ORACLE_AST_SHA256 = "07a7a861a418065e879f5a7c1c8f50dcc9a96dff03025d51a324c12ea3911de3"
ROLE_PAYLOAD_NAMES = frozenset(
    {
        "safebox.lock",
        "source.json",
        "trader_safebox_bootstrap-0-py3-none-any.whl",
        "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
        "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",
        "pycparser-3.0-py3-none-any.whl",
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl",
    }
)
ROLE_LIBRARY_MODES = {
    "supervisor.py": 0o644,
    "supervisor_image.py": 0o644,
    "brain_spawn_helper.py": 0o644,
    "brain_root_policy.py": 0o644,
    "brain_release.py": 0o644,
    "brain_account_operations.py": 0o644,
    "brain_account_homes.py": 0o555,
    "brain_clock_probe.py": 0o555,
    "brain_startup.py": 0o644,
    "brain_runtime_policy.py": 0o644,
    "brain_startup_coordinator.py": 0o644,
}
ROLE_REQUIRED_SOURCE = frozenset(
    {
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
        "deploy/router/Dockerfile",
        "tests/fixtures/vault/linux_vault_v1.json",
        "tests/unit/deploy/test_safebox_role.py",
        "src/trader_safebox/__init__.py",
        "src/trader_safebox/bootstrap.py",
        "src/trader_safebox/sbx.py",
        "src/trader_safebox/data/MANIFEST.toml",
        *("deploy/router/" + name for name in ROLE_LIBRARY_MODES),
    }
)

# Finite test-courier bounds, not product SOURCE/SIZE or financial limits.
ROLE_MANIFEST_LIMIT = 2 * 1024 * 1024
ROLE_ARTIFACT_LIMIT = 32 * 1024 * 1024
ROLE_FILE_COUNT_LIMIT = 20_000
ROLE_FILE_MODE = 0o444


def _role_hex(value: object, size: int = 64) -> bool:
    return type(value) is str and len(value) == size and all(c in "0123456789abcdef" for c in value)


def _role_source_name(value: object) -> bool:
    if (
        type(value) is not str
        or not value
        or not value.isprintable()
        or "\\" in value
        or "\x00" in value
    ):
        return False
    parts = value.split("/")
    if any(part in {"", ".", "..", ".cache", ".git", "__pycache__"} for part in parts):
        return False
    if PurePosixPath(value).is_absolute():
        return False
    # These names never enter the original governed source snapshot either.
    return not any(
        fnmatch.fnmatchcase(parts[-1].lower(), pattern)
        for pattern in (
            ".env",
            ".env.*",
            "*.pem",
            "*.key",
            "bootstrap.toml",
            "tokens.[jtyic]*",
        )
    )


def _role_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def role_payload_document(raw: bytes, *, metadata: bool = False) -> dict[str, Any]:
    """Strict finite DATA codec; no positive Root/runtime authority is accepted here."""
    require(type(raw) is bytes and 0 < len(raw) <= ROLE_MANIFEST_LIMIT)
    try:
        body = json.loads(raw, object_pairs_hook=_role_pairs)
    except (ValueError, UnicodeError) as error:
        raise ControlError("SBOX_ROLE_PAYLOAD_INVALID") from error
    require(
        type(body) is dict
        and set(body)
        == {
            "format",
            "head",
            "source_archive_sha256",
            "source_files",
            "source_sha256",
            "artifacts",
        }
    )
    require(body["format"] == (METADATA_PAYLOAD_FORMAT if metadata else ROLE_PAYLOAD_FORMAT))
    require(_role_hex(body["head"], 40) and _role_hex(body["source_archive_sha256"]))
    sources, artifacts = body["source_files"], body["artifacts"]
    require(type(sources) is dict and 0 < len(sources) <= ROLE_FILE_COUNT_LIMIT)
    require(set(sources) >= ROLE_REQUIRED_SOURCE)
    require(all(_role_source_name(name) and _role_hex(pin) for name, pin in sources.items()))
    source_bytes = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode("ascii")
    require(body["source_sha256"] == hashlib.sha256(source_bytes).hexdigest())
    require(
        type(artifacts) is dict
        and set(artifacts)
        == (ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata else ROLE_PAYLOAD_NAMES)
    )
    for row in artifacts.values():
        require(type(row) is dict and set(row) == {"sha256", "size"})
        require(_role_hex(row["sha256"]))
        require(type(row["size"]) is int and 0 < row["size"] <= ROLE_ARTIFACT_LIMIT)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    require(raw == canonical)
    return cast("dict[str, Any]", body)


def _role_file_bytes(directory_fd: int, name: str, limit: int) -> bytes:
    """Capture a fixed Root-owned single-link file once, with held-FD/path checks."""
    require(name and "/" not in name and "\\" not in name and name not in {".", ".."})
    fd = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory_fd
    )
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == 0 and before.st_gid == 0)
        require(before.st_nlink == 1 and stat.S_IMODE(before.st_mode) == ROLE_FILE_MODE)
        require(0 <= before.st_size <= limit)
        chunks: list[bytes] = []
        count = 0
        while True:
            block = os.read(fd, min(65536, limit + 1 - count))
            if not block:
                break
            chunks.append(block)
            count += len(block)
            require(count <= limit)
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        identity = tuple(getattr(before, key) for key in fields)
        require(
            all(
                tuple(getattr(info, key) for key in fields) == identity
                for info in (
                    os.fstat(fd),
                    os.stat(name, dir_fd=directory_fd, follow_symlinks=False),
                )
            )
        )
        require(count == before.st_size)
        return b"".join(chunks)
    finally:
        os.close(fd)


class _OwnedPrefix:
    """One freshly created directory, never adoption of an existing global prefix.

    The closed Root entry verifies its native ancestors first. Same-UID tests may
    exercise this private resource primitive; that is not a Root authority fact.
    """

    def __init__(self, parent_fd: int, name: str) -> None:
        require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name)
        self.parent_fd = os.dup(parent_fd)
        self.name = name
        self.fd = -1
        self.created = False
        self.root_attributes: tuple[int, int, int] | None = None
        self.identity: tuple[int, int] | None = None
        self.entries: dict[str, tuple[tuple[int, ...], str | None]] | None = None

    def create(self) -> None:
        require(not self.created and self.fd < 0)
        os.mkdir(self.name, mode=0o700, dir_fd=self.parent_fd)
        self.created = True
        info = os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False)
        self.identity = (info.st_dev, info.st_ino)
        self.fd = os.open(
            self.name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=self.parent_fd,
        )
        self.check_root()

    def check_root(self) -> None:
        require(self.created and self.fd >= 0 and self.identity is not None)
        actual = os.fstat(self.fd)
        current = os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False)
        require(stat.S_ISDIR(actual.st_mode) and stat.S_ISDIR(current.st_mode))
        require((actual.st_dev, actual.st_ino) == self.identity)
        require((current.st_dev, current.st_ino) == self.identity)
        if self.root_attributes is not None:
            require((actual.st_mode, actual.st_uid, actual.st_gid) == self.root_attributes)
            require((current.st_mode, current.st_uid, current.st_gid) == self.root_attributes)

    @staticmethod
    def identity_of(info: os.stat_result) -> tuple[int, ...]:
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

    def _walk(
        self, directory: int, prefix: str = "", check: Callable[[], None] | None = None
    ) -> dict[str, tuple[tuple[int, ...], str | None]]:
        result: dict[str, tuple[tuple[int, ...], str | None]] = {}
        for name in sorted(os.listdir(directory)):
            if check is not None:
                check()
            require(name not in {"", ".", ".."} and "/" not in name)
            relative = prefix + name
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            identity = self.identity_of(before)
            digest: str | None = None
            if stat.S_ISDIR(before.st_mode):
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self.identity_of(os.fstat(fd)) == identity)
                    result.update(self._walk(fd, relative + "/", check))
                finally:
                    os.close(fd)
            elif stat.S_ISREG(before.st_mode):
                require(before.st_nlink == 1 and before.st_size <= ROLE_ARTIFACT_LIMIT)
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self.identity_of(os.fstat(fd)) == identity)
                    checksum = hashlib.sha256()
                    while block := os.read(fd, 65536):
                        if check is not None:
                            check()
                        checksum.update(block)
                    require(self.identity_of(os.fstat(fd)) == identity)
                    digest = checksum.hexdigest()
                finally:
                    os.close(fd)
            elif stat.S_ISLNK(before.st_mode):
                require(before.st_nlink == 1)
                digest = os.readlink(name, dir_fd=directory)
            else:
                raise ControlError("SBOX_ROLE_UNEXPECTED_PREFIX_ENTRY")
            require(
                self.identity_of(os.stat(name, dir_fd=directory, follow_symlinks=False)) == identity
            )
            result[relative] = (identity, digest)
            require(len(result) <= ROLE_FILE_COUNT_LIMIT)
        return result

    def seal(self, check: Callable[[], None] | None = None) -> None:
        """Only after the closed, trusted owning installer/Role child has been reaped."""
        self.check_root()
        require(self.entries is None)
        self.entries = self._walk(self.fd, check=check)
        info = os.fstat(self.fd)
        self.root_attributes = (info.st_mode, info.st_uid, info.st_gid)

    def remove(self, check: Callable[[], None] | None = None) -> None:
        """Precheck the whole census; a foreign replacement/entry is left untouched."""
        self.check_root()
        entries = self.entries
        if entries is None:
            raise ControlError("SBOX_ROLE_PREFIX_NOT_SEALED")
        require(self._walk(self.fd, check=check) == entries)
        for relative in sorted(entries, key=lambda value: (-value.count("/"), value)):
            if check is not None:
                check()
            parts = relative.split("/")
            parent = os.dup(self.fd)
            try:
                for part in parts[:-1]:
                    child = os.open(
                        part,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                        dir_fd=parent,
                    )
                    os.close(parent)
                    parent = child
                expected = entries[relative][0]
                actual = self.identity_of(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False))
                # Removing our children changes directory timestamps/link counts.
                if stat.S_ISDIR(expected[2]):
                    require(actual[:5] == expected[:5])
                    os.rmdir(parts[-1], dir_fd=parent)
                else:
                    require(actual == expected)
                    os.unlink(parts[-1], dir_fd=parent)
                os.fsync(parent)
            finally:
                os.close(parent)
        self.check_root()
        os.rmdir(self.name, dir_fd=self.parent_fd)
        os.fsync(self.parent_fd)
        self.created = False

    def close(self) -> None:
        failure: OSError | None = None
        for field in ("fd", "parent_fd"):
            fd = getattr(self, field)
            setattr(self, field, -1)  # Never retry an ambiguous numeric close.
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError as error:
                    failure = failure or error
        if failure is not None:
            raise ControlError("SBOX_ROLE_PREFIX_FD_RETIREMENT_UNCONFIRMED") from failure


ROLE_PREFIXES = (
    "/usr/local/lib/trader-vps",
    "/opt/wheels",
    "/opt/bootstrap",
    "/opt/sbox-bootstrap",
    "/run/sbox-local",
    "/run/trader-image-control",
)


def _role_close(fds: tuple[int, ...]) -> None:
    failure: OSError | None = None
    for fd in fds:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
    if failure is not None:
        raise ControlError("SBOX_ROLE_FD_RETIREMENT_UNCONFIRMED") from failure


def _role_parent(path: Path) -> int:
    """Only fixed native Root parents; never create or follow an ancestor."""
    require(str(path) in {"/usr/local/lib", "/opt", "/run"})
    fds: list[int] = []
    result = -1
    try:
        current = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        fds.append(current)
        for part in (None, *path.parts[1:]):
            if part is not None:
                child = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=current,
                )
                fds.append(child)
                opened = os.fstat(child)
                named = os.stat(part, dir_fd=current, follow_symlinks=False)
                require((opened.st_dev, opened.st_ino) == (named.st_dev, named.st_ino))
                current = child
            meta = os.fstat(current)
            require(stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0))
            require(meta.st_mode & 0o022 == 0)
        result = fds.pop()
    finally:
        try:
            _role_close(tuple(reversed(fds)))
        except ControlError:
            if result >= 0:
                _role_close((result,))
            raise
    return result


def _role_write(parent: int, name: str, data: bytes, mode: int, timer: int) -> None:
    """Closed caller-owned fresh destinations, full writes and native leaf identity."""
    require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name)
    _role_active(timer)
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        mode,
        dir_fd=parent,
    )
    try:
        remaining = memoryview(data)
        while remaining:
            _role_active(timer)
            written = os.write(fd, remaining)
            require(written > 0)
            remaining = remaining[written:]
        os.fchmod(fd, mode)
        os.fsync(fd)
        actual = os.fstat(fd)
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
        require(_OwnedPrefix.identity_of(actual) == _OwnedPrefix.identity_of(named))
        require(stat.S_ISREG(actual.st_mode) and actual.st_nlink == 1)
        require((actual.st_uid, actual.st_gid, stat.S_IMODE(actual.st_mode)) == (0, 0, mode))
        require(actual.st_size == len(data))
    finally:
        os.close(fd)


class _RolePrefixes:
    """Fresh fixed prefixes, with native parent/created identities held before children."""

    def __init__(self, *, metadata: bool = False) -> None:
        self.metadata = metadata
        self.names = (*ROLE_PREFIXES, METADATA_PREFIX) if metadata else ROLE_PREFIXES
        self.parents: dict[Path, int] = {}
        self.prefixes: dict[str, _OwnedPrefix] = {}
        try:
            for raw in self.names:
                path = Path(raw)
                if path.parent not in self.parents:
                    self.parents[path.parent] = _role_parent(path.parent)
                fd = self.parents[path.parent]
                try:
                    os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise ControlError("SBOX_ROLE_FIXED_PREFIX_ALREADY_EXISTS")
            # No prefix is created until ALL fixed destinations have passed preabsence.
            for raw in self.names:
                path = Path(raw)
                self.prefixes[raw] = _OwnedPrefix(self.parents[path.parent], path.name)
        except BaseException:
            self.close()
            raise

    def check_parents(self) -> None:
        for path, fd in self.parents.items():
            actual = os.fstat(fd)
            named = path.lstat()
            require(stat.S_ISDIR(named.st_mode))
            require((actual.st_dev, actual.st_ino) == (named.st_dev, named.st_ino))
            require((actual.st_uid, actual.st_gid) == (0, 0) and actual.st_mode & 0o022 == 0)

    def create(self, timer: int, created: Callable[[str, _OwnedPrefix], None]) -> None:
        self.check_parents()
        for raw, prefix in self.prefixes.items():
            _role_active(timer)
            prefix.create()
            created(raw, prefix)
            if raw == METADATA_PREFIX:
                # Governed fixture custody only; no product mkdir acceptance.
                os.fchown(prefix.fd, 0, 1001)
                os.fchmod(prefix.fd, 0o750)
            elif raw == "/run/sbox-local":
                # Actual fixture preparation; product mkdir/chown branch is NOT ARM-qualified.
                os.fchown(prefix.fd, 1010, 1010)
                os.fchmod(prefix.fd, 0o700)
            else:
                os.fchmod(prefix.fd, 0o700 if raw.startswith("/run/") else 0o755)
            actual = os.fstat(prefix.fd)
            prefix.root_attributes = (actual.st_mode, actual.st_uid, actual.st_gid)
            prefix.check_root()

    def close(self) -> None:
        failure: OSError | ControlError | None = None
        for prefix in self.prefixes.values():
            try:
                prefix.close()
            except (OSError, ControlError) as error:
                failure = failure or error
        closing = tuple(self.parents.values())
        self.parents.clear()  # Never retry numeric FDs after ambiguous close failure.
        try:
            _role_close(closing)
        except ControlError as error:
            failure = failure or error
        if failure is not None:
            raise ControlError("SBOX_ROLE_PREFIX_FD_RETIREMENT_UNCONFIRMED") from failure


_ROLE_PROC_LIMIT = 65536
_ROLE_PROC_BIRTH_INDEX = 19
_ROLE_NATIVE_LONG_BYTES = 8
_ROLE_PROCFS_MAGIC = 0x9FA0


class _RoleChildren:
    """Exclusive single-thread control process, owning only descendants it starts.

    Native waitpid proves every signalled PID is still this process's unreaped
    child. Subreaping exposes escaped descendant sessions without group guesses.
    Unavailable census or unfinished retirement is an explicit refusal.
    """

    def __init__(self) -> None:
        require(sys.platform == "linux")
        self.pid = os.getpid()
        self.previous = ctypes.c_int()
        self.enabled = False
        self.libc = ctypes.CDLL(None, use_errno=True)
        require(self.libc.prctl(37, ctypes.byref(self.previous), 0, 0, 0) == 0)
        require({path.name for path in Path("/proc/self/task").iterdir()} == {str(self.pid)})
        self._empty_wait()
        self.birth: int | None = None
        self.namespace: tuple[int, int, int, int, int] | None = None
        require(not self.children())
        require(self.libc.prctl(36, 1, 0, 0, 0) == 0)
        self.enabled = True

    @staticmethod
    def _empty_wait() -> None:
        """Only native ECHILD proves there is no pre-existing or hidden child."""
        try:
            os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            return
        raise ControlError("SBOX_ROLE_EXISTING_OR_HIDDEN_CHILD")

    @staticmethod
    def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
        # Directory link counts change with the live process population.
        return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid

    @classmethod
    def _record(cls, root: int, pid: int) -> tuple[int, int]:
        directory = os.open(
            str(pid),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=root,
        )
        try:
            before = cls._identity(os.fstat(directory))
            fd = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            try:
                meta = cls._identity(os.fstat(fd))
                data = os.read(fd, _ROLE_PROC_LIMIT + 1)
                require(len(data) <= _ROLE_PROC_LIMIT and not os.read(fd, 1))
                require(cls._identity(os.fstat(fd)) == meta)
                require(
                    cls._identity(os.stat("stat", dir_fd=directory, follow_symlinks=False)) == meta
                )
            finally:
                os.close(fd)
            require(cls._identity(os.fstat(directory)) == before)
            require(cls._identity(os.stat(str(pid), dir_fd=root, follow_symlinks=False)) == before)
            require(data.startswith(str(pid).encode("ascii") + b" (") and data.endswith(b"\n"))
            require(b") " in data)
            fields = data.rsplit(b") ", 1)[1].split()
            require(
                len(fields) > _ROLE_PROC_BIRTH_INDEX
                and fields[1].isdigit()
                and fields[_ROLE_PROC_BIRTH_INDEX].isdigit()
            )
            parent, birth = int(fields[1]), int(fields[_ROLE_PROC_BIRTH_INDEX])
            require(parent >= 0 and birth > 0)
            return parent, birth
        finally:
            os.close(directory)

    @staticmethod
    def _gone_unowned(pid: int) -> None:
        """A racing foreign entry is ignorable only after two native refusals."""
        try:
            os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            pass
        else:
            raise ControlError("SBOX_ROLE_CHILD_CENSUS_CHANGED")
        try:
            fd = os.pidfd_open(pid)
        except ProcessLookupError:
            return
        else:
            os.close(fd)
            raise ControlError("SBOX_ROLE_PROCESS_CENSUS_CHANGED")

    def children(self) -> set[int]:
        """Complete native proc PPID census; PPID never grants signal authority."""
        require(os.getpid() == self.pid)
        root = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            before = self._identity(os.fstat(root))
            storage = ctypes.create_string_buffer(256)
            require(ctypes.sizeof(ctypes.c_long) == _ROLE_NATIVE_LONG_BYTES)
            require(self.libc.fstatfs(root, ctypes.byref(storage)) == 0)
            require(ctypes.c_long.from_buffer(storage).value == _ROLE_PROCFS_MAGIC)
            require(os.readlink("self", dir_fd=root) == str(self.pid))
            namespace = self._identity(Path("/proc/self/ns/pid").stat())
            require(self.namespace is None or self.namespace == namespace)
            self.namespace = namespace
            parent, birth = self._record(root, self.pid)
            require(parent == os.getppid())
            require(self.birth is None or self.birth == birth)
            self.birth = birth
            status = Path(f"/proc/{self.pid}/status").read_bytes()
            required = {b"Pid", b"Tgid", b"NSpid", b"NStgid"}
            observed: dict[bytes, bytes] = {}
            for line in status.splitlines():
                key, separator, value = line.partition(b":")
                if key in required:
                    require(bool(separator) and key not in observed)
                    observed[key] = value.strip()
            require(observed == dict.fromkeys(required, str(self.pid).encode("ascii")))
            found: dict[int, int] = {}
            with os.scandir(root) as entries:
                for entry in entries:
                    if not entry.name.isascii() or not entry.name.isdecimal():
                        continue
                    pid = int(entry.name)
                    require(0 < pid <= (1 << 31) - 1 and str(pid) == entry.name)
                    try:
                        owner, ticks = self._record(root, pid)
                    except FileNotFoundError:
                        self._gone_unowned(pid)
                        continue
                    if owner == self.pid:
                        require(pid not in found)
                        found[pid] = ticks
            for pid, ticks in found.items():
                require(self._record(root, pid) == (self.pid, ticks))
            require(self._record(root, self.pid) == (parent, birth))
            require(os.readlink("self", dir_fd=root) == str(self.pid))
            require(self._identity(Path("/proc/self/ns/pid").stat()) == namespace)
            require(self._identity(os.fstat(root)) == before)
            require(self._identity(os.lstat("/proc")) == before)
            if not found:
                self._empty_wait()
            return set(found)
        finally:
            os.close(root)

    def _signal_children(self) -> tuple[bool, OSError | ControlError | None]:
        live = False
        failure: OSError | ControlError | None = None
        for pid in self.children():
            try:
                found, _ = os.waitpid(pid, os.WNOHANG)
                if found == 0:
                    # The unreaped child PID cannot be reused between these calls.
                    os.kill(pid, signal.SIGKILL)
                    live = True
                else:
                    require(found == pid)
            except ProcessLookupError:
                live = True  # Still-owned exited children must be reaped next turn.
            except (OSError, ControlError) as error:
                failure = failure or error
        return live, failure

    def retire(self, timer: int) -> None:
        """Always reap direct children; killing their parents adopts deeper descendants."""
        require(self.enabled and os.getpid() == self.pid)
        failure: OSError | ControlError | None = None
        while True:
            live, observed_failure = self._signal_children()
            failure = failure or observed_failure
            try:
                result = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                require(not self.children())
                break
            if result is not None:
                found, _ = os.waitpid(result.si_pid, os.WNOHANG)
                require(found == result.si_pid)
                continue
            # Never consume expiration, renew the operation, or wait without a bound.
            if timer < 0 or select.select([timer], [], [], 0)[0]:
                raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED") from failure
            if not live:
                require(bool(self.children()))
        if failure is not None:
            raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED") from failure
        require(self.libc.prctl(36, self.previous.value, 0, 0, 0) == 0)
        self.enabled = False


def _role_active(timer: int) -> None:
    if select.select([timer], [], [], 0)[0]:
        raise ControlError("SBOX_ROLE_DEADLINE_EXPIRED")


def _role_source_data(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and (before.st_uid, before.st_gid) == (0, 0))
        require(before.st_nlink == 1 and before.st_mode & 0o022 == 0)
        require(before.st_size <= ROLE_ARTIFACT_LIMIT)
        chunks: list[bytes] = []
        size = 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            require(size <= before.st_size)
            chunks.append(chunk)
        require(size == before.st_size)
        require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(os.fstat(fd)))
        require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(path.lstat()))
        return b"".join(chunks)
    finally:
        os.close(fd)


def _role_source_census(work: Path, document: dict[str, Any], timer: int) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    expected = document["source_files"]
    for directory, subdirectories, files in work.walk(follow_symlinks=False):
        _role_active(timer)
        meta = directory.lstat()
        require(stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0))
        require(meta.st_mode & 0o022 == 0)
        for name in subdirectories:
            require(not (directory / name).is_symlink())
        for name in files:
            _role_active(timer)
            path = directory / name
            relative = path.relative_to(work).as_posix()
            require(relative in expected)
            data = _role_source_data(path)
            require(hashlib.sha256(data).hexdigest() == expected[relative])
            found[relative] = data
    require(set(found) == set(expected))
    return found


def _role_package_census(source: dict[str, bytes], artifacts: dict[str, bytes]) -> int:
    census = json.loads(artifacts["source.json"])
    require(
        type(census) is dict and set(census) == {"format", "files", "source_files", "source_bytes"}
    )
    require(census["format"] == "trader.sbox-bootstrap-source.v1")
    actual = {
        name.removeprefix("src/"): {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for name, data in source.items()
        if name.startswith("src/trader_safebox/")
    }
    require(type(census["files"]) is dict)
    for name, row in census["files"].items():
        require(type(name) is str and type(row) is dict and set(row) == {"sha256", "size"})
        require(type(row["size"]) is int and row["size"] >= 0 and _role_hex(row["sha256"]))
    require(census["files"] == actual and type(census["source_files"]) is int)
    require(census["source_files"] == len(actual) and type(census["source_bytes"]) is int)
    require(
        census["source_bytes"]
        == sum(len(data) for name, data in source.items() if name.startswith("src/trader_safebox/"))
    )
    require(artifacts["safebox.lock"] == source["deps/locks/safebox.lock"])
    for name, data in artifacts.items():
        if name.endswith(".whl") and not name.startswith("trader_safebox_bootstrap-"):
            require(hashlib.sha256(data).hexdigest().encode("ascii") in artifacts["safebox.lock"])
    return len(actual)


def _role_directory_entries(fd: int) -> list[str]:
    """Enumerate the held native directory, without resolving its possibly replaced path."""
    require(stat.S_ISDIR(os.fstat(fd).st_mode))
    return sorted(os.listdir(fd))


def _role_retire_prefixes(prefixes: _RolePrefixes, owner: _RoleChildren, timer: int) -> list[str]:
    require(not owner.enabled and not owner.children())
    try:
        os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError:
        pass
    else:
        raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED")
    prefixes.check_parents()
    failure: OSError | ControlError | None = None
    removed: list[str] = []
    for raw, prefix in reversed(list(prefixes.prefixes.items())):
        if not prefix.created:
            continue
        try:
            # Runtime is writable only by the owned 1010 Role child. Unexpected entries
            # are retained, never adopted into a broad recursive cleanup.
            if raw == "/run/sbox-local":
                names = _role_directory_entries(prefix.fd)
                require(set(names) <= {".root-maintenance.lock", "status.json"})
                if prefix.root_attributes is None:
                    require(not names)
                    native = os.fstat(prefix.fd)
                    require(
                        (native.st_uid, native.st_gid, stat.S_IMODE(native.st_mode))
                        in {(0, 0, 0o700), (ROLE_UID, ROLE_UID, 0o700)}
                    )
                for name in names:
                    meta = os.stat(name, dir_fd=prefix.fd, follow_symlinks=False)
                    require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1)
                    require((meta.st_uid, meta.st_gid) == (1010, 1010))
                    require(
                        stat.S_IMODE(meta.st_mode) == (0o600 if name.startswith(".") else 0o644)
                    )
            if raw == METADATA_PREFIX:
                _metadata_retirement(prefix, timer)
            else:
                prefix.seal(lambda: _role_active(timer))
            prefix.remove(lambda: _role_active(timer))
            removed.append(raw)
        except (OSError, ControlError) as error:
            failure = failure or error
    if failure is not None:
        raise ControlError("SBOX_ROLE_PREFIX_RETIREMENT_UNCONFIRMED") from failure
    return removed


def _role_environment(base: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/",
        "LANG": "C.UTF-8",
        "TMPDIR": str(base / "tmp"),
    }


def _role_execute(argv: tuple[str, ...], base: Path, timer: int) -> int:
    """Only fixed internal installers/probe use this, under the exclusive native owner."""
    require(not select.select([timer], [], [], 0)[0])
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            os.close(timer)
            null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            os.dup2(null, 0, inheritable=True)
            os.set_inheritable(0, True)  # noqa: FBT003 - native positional-only flag
            if null != 0:
                os.close(null)
            os.execve(argv[0], argv, _role_environment(base))  # noqa: S606 - fixed internal installer/probe
        finally:
            os._exit(code)
    status = _wait(pid, timer)
    require(status == 0)
    return status


def _role_copy_cohort(
    source: dict[str, bytes], prefixes: _RolePrefixes, artifacts: dict[str, bytes], timer: int
) -> None:
    prefixes.check_parents()
    library = prefixes.prefixes["/usr/local/lib/trader-vps"]
    for name, mode in ROLE_LIBRARY_MODES.items():
        _role_write(library.fd, name, source["deploy/router/" + name], mode, timer)
    wheels = prefixes.prefixes["/opt/wheels"]
    os.mkdir("safebox", mode=0o755, dir_fd=wheels.fd)
    fd = os.open(
        "safebox",
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=wheels.fd,
    )
    try:
        for name in sorted(ROLE_PAYLOAD_NAMES):
            if name.endswith(".whl") and not name.startswith("trader_safebox_bootstrap-"):
                _role_write(fd, name, artifacts[name], 0o444, timer)
    finally:
        os.close(fd)
    _role_write(wheels.fd, "safebox.lock", artifacts["safebox.lock"], 0o444, timer)
    _role_write(
        prefixes.prefixes["/opt/bootstrap"].fd,
        "trader_safebox_bootstrap-0-py3-none-any.whl",
        artifacts["trader_safebox_bootstrap-0-py3-none-any.whl"],
        0o444,
        timer,
    )
    _role_write(
        prefixes.prefixes["/opt/sbox-bootstrap"].fd,
        "source.json",
        artifacts["source.json"],
        0o444,
        timer,
    )


def _role_readonly(prefix: _OwnedPrefix, timer: int) -> None:
    prefix.check_root()
    # The installer is reaped before this fixed, fresh tree is traversed.
    root = Path("/opt/sbox-bootstrap")
    for directory, subdirectories, files in root.walk(follow_symlinks=False):
        for name in files:
            _role_active(timer)
            path = directory / name
            if not path.is_symlink():
                require(stat.S_ISREG(path.lstat().st_mode))
                path.chmod(0o444)
        for name in subdirectories:
            _role_active(timer)
            path = directory / name
            if not path.is_symlink():
                require(stat.S_ISDIR(path.lstat().st_mode))
                path.chmod(0o555)
    for program in (root / "venv/bin").glob("python*"):
        _role_active(timer)
        actual = program.lstat()
        require(stat.S_ISREG(actual.st_mode) and actual.st_nlink == 1)
        program.chmod(0o555)  # Same executable cohort as the actual Docker RUN instruction.
    os.fchmod(prefix.fd, 0o555)
    actual = os.fstat(prefix.fd)
    prefix.root_attributes = (actual.st_mode, actual.st_uid, actual.st_gid)
    prefix.check_root()


def _role_install(base: Path, prefixes: _RolePrefixes, timer: int) -> None:
    """Trusted stdlib ensurepip tool; fixed offline target commands, no account mutation."""
    tool = base / "tool-venv"
    require(not tool.exists() and not tool.is_symlink())
    _role_execute((sys.executable, "-I", "-B", "-m", "venv", "--copies", str(tool)), base, timer)
    target = "/opt/sbox-bootstrap/venv"
    _role_execute(
        (sys.executable, "-I", "-B", "-m", "venv", "--copies", "--without-pip", target),
        base,
        timer,
    )
    pip = (
        str(tool / "bin/python"),
        "-I",
        "-B",
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "--no-input",
        "--python",
        target,
    )
    _role_execute(
        (
            *pip,
            "install",
            "--no-index",
            "--no-deps",
            "--no-compile",
            "--no-cache-dir",
            "--require-hashes",
            "--find-links=/opt/wheels/safebox",
            "-r",
            "/opt/wheels/safebox.lock",
        ),
        base,
        timer,
    )
    _role_execute(
        (
            *pip,
            "install",
            "--no-index",
            "--no-deps",
            "--no-compile",
            "--no-cache-dir",
            "/opt/bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl",
        ),
        base,
        timer,
    )
    _role_readonly(prefixes.prefixes["/opt/sbox-bootstrap"], timer)
    probe = (
        "import importlib,pathlib; "
        "root=pathlib.Path('/opt/sbox-bootstrap/venv/lib/python3.14/site-packages'); "
        "names=('cffi','_cffi_backend','cryptography.hazmat.bindings._rust',"
        "'pycparser','websockets'); "
        "modules=[importlib.import_module(name) for name in names]; "
        "assert all(pathlib.Path(module.__file__).resolve().is_relative_to(root) "
        "for module in modules)"
    )
    _role_execute((target + "/bin/python", "-I", "-B", "-c", probe), base, timer)


def _metadata_read(prefix: _OwnedPrefix, name: str) -> bytes:
    prefix.check_root()
    before = os.stat(name, dir_fd=prefix.fd, follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
    require((before.st_uid, before.st_gid, stat.S_IMODE(before.st_mode)) == (0, 1001, 0o440))
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=prefix.fd)
    try:
        identity = _OwnedPrefix.identity_of(before)
        require(_OwnedPrefix.identity_of(os.fstat(fd)) == identity)
        raw = os.read(fd, 65537)
        require(len(raw) <= 64 * 1024 and os.read(fd, 1) == b"")
        require(_OwnedPrefix.identity_of(os.fstat(fd)) == identity)
        require(
            _OwnedPrefix.identity_of(os.stat(name, dir_fd=prefix.fd, follow_symlinks=False))
            == identity
        )
        return raw
    finally:
        os.close(fd)


def _metadata_retirement(prefix: _OwnedPrefix, timer: int) -> None:
    # Only the lock inode captured by the real producer oracle can be retired.
    prefix.check_root()
    require(_role_directory_entries(prefix.fd) == ["policy.lock"])
    if prefix.entries is None or set(prefix.entries) != {"policy.lock"}:
        raise ControlError("SBOX_METADATA_LOCK_OWNERSHIP_REQUIRED")
    meta = os.stat("policy.lock", dir_fd=prefix.fd, follow_symlinks=False)
    require(_OwnedPrefix.identity_of(meta) == prefix.entries["policy.lock"][0])
    require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1 and meta.st_size == 0)
    require((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (0, 0, 0o600))
    _role_active(timer)


def _metadata_oracle_case(work: Path, timer: int, prefix: _OwnedPrefix) -> tuple[int, ...]:  # noqa: PLR0912, PLR0915 -- One fixed installed resource lifecycle.
    """Actual installed IMAGE publisher/parser, never a key/slot/initialization oracle."""
    _role_active(timer)
    path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    raw = _role_source_data(path)
    require(raw == (work / "deploy/router/supervisor_image.py").read_bytes())
    name = "_governed_installed_metadata_image"
    require(name not in sys.modules)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None:
        raise ControlError("SBOX_METADATA_IMAGE_SPEC_REQUIRED")
    image = importlib.util.module_from_spec(spec)
    sys.modules[name] = image
    lease = publisher = None
    try:
        exec(compile(raw, str(path), "exec"), image.__dict__)  # noqa: S102 -- Exact owned installed IMAGE, no later source/pyc read.
        image._prepare_role("vps")  # noqa: SLF001 -- Actual fixed IMAGE Role transition.
        lease = image._role_live("vps")  # noqa: SLF001
        kernel = image.load_kernel()
        publisher = image._ImageChannelPolicy(kernel)  # noqa: SLF001
        publisher.publish()
        policy = _metadata_read(prefix, "policy.json")
        assert policy == image._CHANNEL_BYTES  # noqa: S101, SLF001 -- Fixed actual DATA body.
        publisher.publish_registry()
        registry = _metadata_read(prefix, "registry.json")
        parsed = image._registry_rows(registry, build=False)  # noqa: SLF001
        assert parsed["format"] == "trader.sbox-registry-metadata.v1"  # noqa: S101 -- Closed supplemental native oracle.
        assert [row["venue"] for row in parsed["registries"]] == ["BINANCE", "BYBIT", "OKX"]  # noqa: S101 -- Closed supplemental native oracle.
        assert [len(row["rows"]) for row in parsed["registries"]] == [14, 7, 5]  # noqa: S101 -- Closed supplemental native oracle.
        expected = image._registry_rows(  # noqa: SLF001
            Path("/opt/sbox-bootstrap/core-builder-subsets.json").read_bytes(), build=True
        )
        for observed, original in zip(parsed["registries"], expected["registries"], strict=True):
            assert observed["rows"] == original["rows"]  # noqa: S101 -- Closed supplemental native oracle.
            table = Path(
                "/opt/sbox-bootstrap/venv/lib/python3.14/site-packages/trader_safebox/data/allowlist"
            ) / (observed["venue"].lower() + ".json")
            assert observed["source_sha256"] == hashlib.sha256(table.read_bytes()).hexdigest()  # noqa: S101 -- Closed supplemental native oracle.
        assert policy == _metadata_read(prefix, "policy.json")  # noqa: S101 -- Closed supplemental native oracle.
        assert registry == _metadata_read(prefix, "registry.json")  # noqa: S101 -- Closed supplemental native oracle.
        lock = os.stat("policy.lock", dir_fd=prefix.fd, follow_symlinks=False)
        assert stat.S_ISREG(lock.st_mode) and lock.st_nlink == 1 and lock.st_size == 0  # noqa: S101, PT018 -- Closed supplemental native oracle.
        assert (lock.st_uid, lock.st_gid, stat.S_IMODE(lock.st_mode)) == (0, 0, 0o600)  # noqa: S101 -- Closed supplemental native oracle.
        publisher.close()
        publisher = None
        assert _role_directory_entries(prefix.fd) == ["policy.lock"]  # noqa: S101 -- Closed supplemental native oracle.
        # Capture only the original lock while the closed publisher and exact Role are known.
        prefix.seal(lambda: _role_active(timer))
        assert prefix.entries is not None and set(prefix.entries) == {"policy.lock"}  # noqa: S101, PT018 -- Closed supplemental native oracle.
        # Both fixed publications must preserve an explicitly oracle-owned replacement inode.
        for target in ("policy.json", "registry.json"):
            publisher = image._ImageChannelPolicy(kernel)  # noqa: SLF001
            publisher.publish()
            if target == "registry.json":
                publisher.publish_registry()
            os.unlink(target, dir_fd=prefix.fd)
            foreign = b"PUBLIC FOREIGN POLICY DATA\n"
            _role_write(prefix.fd, target, foreign, 0o440, timer)
            fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=prefix.fd)
            try:
                os.fchown(fd, 0, 1001)
                os.fchmod(fd, 0o440)
                os.fsync(fd)
                identity = _OwnedPrefix.identity_of(os.fstat(fd))
                try:
                    publisher.close()
                except image.ImageError:
                    pass
                else:
                    raise ControlError("SBOX_METADATA_FOREIGN_POLICY_WAS_ACCEPTED")
                publisher = None
                assert os.read(fd, len(foreign) + 1) == foreign  # noqa: S101 -- Closed supplemental native oracle.
                assert (  # noqa: S101 -- Exact oracle-owned replacement.
                    _OwnedPrefix.identity_of(
                        os.stat(target, dir_fd=prefix.fd, follow_symlinks=False)
                    )
                    == identity
                )
                os.unlink(target, dir_fd=prefix.fd)
                os.fsync(prefix.fd)
            finally:
                os.close(fd)
            assert _role_directory_entries(prefix.fd) == ["policy.lock"]  # noqa: S101 -- Closed supplemental native oracle.
        _metadata_retirement(prefix, timer)
    finally:
        failures: list[BaseException] = []
        if publisher is not None:
            try:
                publisher.close()
            except BaseException as error:  # noqa: BLE001 -- Independent owned lifetime retirement.
                failures.append(error)
        if lease is not None:
            try:
                lease.close()
            except BaseException as error:  # noqa: BLE001 -- Role lifetime cannot borrow publisher success.
                failures.append(error)
        sys.modules.pop(name, None)
        if failures:
            raise ControlError(
                "SBOX_METADATA_ORACLE_RETIREMENT_UNCONFIRMED"
            ) from BaseExceptionGroup("metadata retirement", failures)
    _role_active(timer)
    require(prefix.entries is not None)
    return prefix.entries["policy.lock"][0]


def _metadata_oracle(work: Path, timer: int, prefix: _OwnedPrefix) -> None:
    """Original operation-timer containment owns the complete fixed oracle child."""
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    pid = -1
    try:
        pid = os.fork()
        if pid == 0:
            status = 1
            try:
                os.close(reader)
                identity = _metadata_oracle_case(work, timer, prefix)
                raw = json.dumps(list(identity), separators=(",", ":")).encode("ascii")
                require(len(raw) < METADATA_RECEIPT_LIMIT and os.write(writer, raw) == len(raw))
                status = 0
            finally:
                os._exit(status)
        closing, writer = writer, -1
        os.close(closing)
        status = _wait(pid, timer)
        require(status == 0)
        raw = os.read(reader, METADATA_RECEIPT_LIMIT + 1)
        require(0 < len(raw) <= METADATA_RECEIPT_LIMIT and os.read(reader, 1) == b"")
        identity = json.loads(raw)
        require(type(identity) is list and len(identity) == METADATA_IDENTITY_FIELDS)
        require(all(type(value) is int for value in identity))
        require(raw == json.dumps(identity, separators=(",", ":")).encode("ascii"))
        require(prefix.entries is None)
        prefix.entries = {"policy.lock": (tuple(identity), hashlib.sha256(b"").hexdigest())}
        _metadata_retirement(prefix, timer)
    finally:
        # The existing outer _RoleChildren owns failure signalling/reap under its ONE
        # shared two-second cleanup timer. No additional containment budget is minted.
        _role_close((reader, writer))


def _role_oracle(work: Path, timer: int) -> None:
    """Execute exactly the two source-pinned original stdlib native oracle functions."""
    _role_active(timer)
    path = work / "tests/unit/deploy/test_safebox_role.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {"kernel", "_root_sbox_role"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    require(len(nodes) == len(names) and all(not node.decorator_list for node in nodes))
    native = next(node for node in nodes if node.name == "_root_sbox_role")
    require(
        len([node for node in ast.walk(native) if isinstance(node, ast.Assert)])
        == ROLE_NATIVE_ASSERTIONS
    )
    module = ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    require(
        hashlib.sha256(ast.dump(module, include_attributes=False).encode("utf-8")).hexdigest()
        == ROLE_ORACLE_AST_SHA256
    )
    code = compile(module, str(path), "exec", flags=__future__.annotations.compiler_flag)
    namespace: dict[str, Any] = {
        "__builtins__": __builtins__,
        "ROOT": work,
        "Path": Path,
        "sys": sys,
        "os": os,
        "signal": signal,
        "socket": socket,
        "struct": struct,
        "json": json,
        "importlib": importlib,
        "Event": Event,
        "subprocess": subprocess,
    }
    # Fixed captured code only; neither a caller source/module nor a Root pytest entry.
    exec(code, namespace)  # noqa: S102 - exact two original source-pinned oracle functions
    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            os.close(timer)
            namespace["_root_sbox_role"]()
            sys.stdout.flush()
            sys.stderr.flush()
            status = 0
        finally:
            os._exit(status)
    require(_wait(pid, timer) == 0)


class _RoleSignals:
    """Only this closed control owns these handlers; cancellation cannot interrupt retirement."""

    def __init__(self) -> None:
        self.interrupted = False
        self.retiring = False
        self.previous = {
            number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)
        }
        try:
            for number in self.previous:
                signal.signal(number, self.interrupt)
        except BaseException:
            self.close()
            raise

    def interrupt(self, _number: int, _frame: object) -> None:
        self.interrupted = True
        if not self.retiring:
            raise ControlError("SBOX_ROLE_CONTROL_INTERRUPTED")

    def close(self) -> None:
        failure: OSError | ValueError | None = None
        for number in tuple(self.previous):
            previous = self.previous.pop(number)
            try:
                signal.signal(number, previous)
            except (OSError, ValueError) as error:
                failure = failure or error
        if failure is not None:
            raise ControlError("SBOX_ROLE_HANDLER_RETIREMENT_UNCONFIRMED") from failure


def _role_uid_preabsence() -> None:
    """No pre-existing UID1010 process may write into the newly handed-off runtime."""
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            lines = (path / "status").read_bytes().decode("ascii").splitlines()
        except FileNotFoundError:
            continue  # A native process exited; no inferred owner or numeric kill.
        rows = [line.split()[1:] for line in lines if line.startswith("Uid:")]
        require(len(rows) == 1 and len(rows[0]) == PROC_UID_FIELDS)
        require(all(word.isdecimal() for word in rows[0]))
        require(ROLE_UID not in {int(word) for word in rows[0]})


def _role_retirement_record(
    prefixes: _RolePrefixes | None,
    directory: int,
    timer: int,
) -> OSError | ControlError | None:
    if prefixes is None or directory < 0 or timer < 0:
        return None
    facts = {
        raw: {"created": prefix.created, "identity": prefix.identity}
        for raw, prefix in prefixes.prefixes.items()
    }
    try:
        raw = json.dumps(
            {"format": "linux-gate.role-retirement.v1", "prefixes": facts},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        _role_write(directory, "retirement.json", raw, 0o444, timer)
    except (OSError, ControlError) as error:
        return error  # Never bypass descendant/FD retirement because evidence writing failed.
    return None


def _role_cleanup(
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
) -> list[str]:
    cleanup = -1
    failure: OSError | ControlError | None = None
    removed: list[str] = []
    try:
        try:
            cleanup = _timer(2)  # ONE containment timer, shared across all owned retirement.
        except OSError as error:
            failure = error
        evidence_error = _role_retirement_record(prefixes, descriptors[-1], cleanup)
        failure = failure or evidence_error
        if owner is not None:
            try:
                owner.retire(cleanup)
            except (OSError, ControlError) as error:
                failure = failure or error
        if prefixes is not None and owner is not None and not owner.enabled and cleanup >= 0:
            try:
                removed = _role_retire_prefixes(prefixes, owner, cleanup)
            except (OSError, ControlError) as error:
                failure = failure or error
    finally:
        if prefixes is not None:
            try:
                prefixes.close()
            except (OSError, ControlError) as error:
                failure = failure or error
        try:
            _role_close((*descriptors, cleanup))
        except (OSError, ControlError) as error:
            failure = failure or error
    if failure is not None:
        raise ControlError("SBOX_ROLE_CLEANUP_UNCONFIRMED") from failure
    return removed


def run_installed_role(*, metadata: bool = False) -> dict[str, Any]:  # noqa: PLR0915 - one admitted resource lifecycle, independent retirement in finally
    """Governed installed ARM maintenance component; activation/final IMAGE stay OPEN."""
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and os.getpid() > 0)
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    timer = 3  # Only the protected initial system-Python bootstrap hands this fixed FD over.
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    _role_active(timer)
    work = Path(__file__).resolve().parent.parent
    base = work.parent.parent
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(work == base / "source/work")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    directory = payload = -1
    prefixes: _RolePrefixes | None = None
    owner: _RoleChildren | None = None
    source: dict[str, bytes] = {}
    document: dict[str, Any] = {}
    package_files = 0
    signals = _RoleSignals()
    try:
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        meta = os.fstat(directory)
        require((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (0, 0, 0o700))
        require((meta.st_dev, meta.st_ino) == (base.lstat().st_dev, base.lstat().st_ino))
        document = role_payload_document(
            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT), metadata=metadata
        )
        payload = os.open(
            "payload",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        info = os.fstat(payload)
        require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o700))
        payload_names = ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata else ROLE_PAYLOAD_NAMES
        require(set(_role_directory_entries(payload)) == payload_names)
        artifacts = {
            name: _role_file_bytes(payload, name, ROLE_ARTIFACT_LIMIT)
            for name in sorted(payload_names)
        }
        for name, data in artifacts.items():
            row = document["artifacts"][name]
            require(len(data) == row["size"] and hashlib.sha256(data).hexdigest() == row["sha256"])
        source = _role_source_census(work, document, timer)
        package_files = _role_package_census(source, artifacts)
        _role_uid_preabsence()
        owner = _RoleChildren()
        prefixes = _RolePrefixes(metadata=metadata)

        def record_created(raw: str, prefix: _OwnedPrefix) -> None:
            facts = json.dumps(
                {
                    "format": "linux-gate.role-created-prefix.v1",
                    "path": raw,
                    "identity": prefix.identity,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("ascii")
            _role_write(directory, f"prefix-{prefixes.names.index(raw)}.json", facts, 0o444, timer)

        prefixes.create(timer, record_created)
        # Every prefix inode is owned before any installer or Role child is started.
        identities = {
            raw: {"dev": prefix.identity[0], "ino": prefix.identity[1]}
            for raw, prefix in prefixes.prefixes.items()
            if prefix.identity is not None
        }
        require(len(identities) == len(prefixes.names))
        encoded = json.dumps(
            {"format": "linux-gate.role-prefix-ownership.v1", "prefixes": identities},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        _role_write(directory, "prefixes.json", encoded, 0o444, timer)
        os.mkdir("tmp", mode=0o700, dir_fd=directory)
        _role_copy_cohort(source, prefixes, artifacts, timer)
        if metadata:
            _role_write(
                prefixes.prefixes["/opt/sbox-bootstrap"].fd,
                METADATA_ARTIFACT,
                artifacts[METADATA_ARTIFACT],
                0o444,
                timer,
            )
        _role_install(base, prefixes, timer)
        prefixes.check_parents()
        if metadata:
            _metadata_oracle(work, timer, prefixes.prefixes[METADATA_PREFIX])
        else:
            _role_oracle(work, timer)
        require(_role_source_census(work, document, timer) == source)
        for name, data in artifacts.items():
            _role_active(timer)
            require(_role_file_bytes(payload, name, ROLE_ARTIFACT_LIMIT) == data)
        canonical = json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("ascii")
        require(_role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT) == canonical)
        require(_OwnedPrefix.identity_of(os.fstat(payload)) == _OwnedPrefix.identity_of(info))
        require(
            _OwnedPrefix.identity_of(os.stat("payload", dir_fd=directory, follow_symlinks=False))
            == _OwnedPrefix.identity_of(info)
        )
    finally:
        signals.retiring = True
        try:
            removed = _role_cleanup(prefixes, owner, (payload, directory))
        finally:
            signals.close()
    require(not signals.interrupted)
    _role_active(timer)  # Original operation expiry wins even after known physical cleanup.
    return {
        "format": METADATA_FORMAT if metadata else ROLE_FORMAT,
        "case": METADATA_CASE if metadata else ROLE_CASE,
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "root_pid": os.getpid(),
        "machine": os.uname().machine,
        "python_version": ".".join(str(value) for value in sys.version_info[:3]),
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "package_files": package_files,
        "payload_files": len(payload_names),
        "oracle_ast_sha256": METADATA_ORACLE_AST_SHA256 if metadata else ROLE_ORACLE_AST_SHA256,
        "oracle_assertions": METADATA_NATIVE_ASSERTIONS if metadata else ROLE_NATIVE_ASSERTIONS,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": removed,
        "runtime_fixture_precreated": True,
        "product_runtime_creation_accepted": False,
        "slot_or_initialization_accepted": False,
        "final_arm_image_accepted": False,
    }


RELEASE_CASE = "release-native-observe-hold"
RELEASE_FORMAT = "linux-gate.root-control.release-native-observe-hold.v1"
RELEASE_LIBRARY = (
    "supervisor.py",
    "supervisor_image.py",
    "trader_release.py",
    "release_manifest.py",
)
RELEASE_PREFIXES = (
    "/usr/local/lib/trader-vps",
    "/usr/local/lib/python3.14/site-packages/deploy",
    "/opt/trader",
    "/run/trader-vps",
    "/data/releases",
)
RELEASE_BACKEND = "setuptools==84.0.0"
RELEASE_BACKEND_SHA = "51a52592b3b99e102b609654876bd65f19f999935166d1352678931132b0c670"
RELEASE_SOURCE_FD = 5
RELEASE_PACK_FD = 6
RELEASE_STAGE_LIMIT = 256 * 1024 * 1024
RELEASE_BUNDLE_LIMIT = 512 * 1024 * 1024  # Original release_manifest.MAX_BUNDLE.
RELEASE_MEMBER_LIMIT = 128 * 1024 * 1024  # Original release_manifest.MAX_MEMBER.
RELEASE_METADATA_ROW_FIELDS = 3
RELEASE_MIN_EPOCH = 315532800
RELEASE_MAX_EPOCH = 4102444800
RELEASE_PARENT_MODE = 0o755
RELEASE_BUILD_UID = 1000
RELEASE_FIRST_NONSTDIO_FD = 3
RELEASE_ARTIFACT_COUNT_LIMIT = 256


class _ReleaseClock(Protocol):
    def mono_ns(self) -> int: ...


class _ReleaseSupervisor(Protocol):
    clock: _ReleaseClock
    control: socket.socket | None
    _release_run: Any
    _release_result: dict[str, object] | None

    def _control_request(self, now: int) -> None: ...
    def _release_tick(self, now: int) -> None: ...


class _ReleasePrefix(_OwnedPrefix):
    """Original custody/census, with only exact source-qualified native artifact leaves."""

    def __init__(self, parent: int, name: str, purpose: str) -> None:
        super().__init__(parent, name)
        self.purpose = purpose
        self.artifacts: dict[str, tuple[int, str]] = {}

    def admit(self, relative: str, content: bytes, *, bundle: bool = False) -> None:
        if self.purpose == "build":
            allowed = (
                relative == "spot/bundle.tar"
                if bundle
                else (
                    re.fullmatch(
                        r"spot/(?:runtime-wheels|backend-wheels|project-wheel)/[^/]+\.whl", relative
                    )
                    is not None
                )
            )
        elif self.purpose == "releases":
            allowed = (
                re.fullmatch(r"stage-[0-9a-f]{32}/bundle\.tar", relative) is not None
                if bundle
                else (re.fullmatch(r"stage-[0-9a-f]{32}/packages/[^/]+", relative) is not None)
            )
        else:
            allowed = False
        require(allowed and _role_source_name(relative))
        limit = RELEASE_BUNDLE_LIMIT if bundle else RELEASE_MEMBER_LIMIT
        require(0 < len(content) <= limit)
        self.artifacts[relative] = limit, hashlib.sha256(content).hexdigest()

    def file_limit(self, relative: str) -> int:
        return self.artifacts.get(relative, (ROLE_ARTIFACT_LIMIT, ""))[0]

    def check_size(self, relative: str, size: int) -> None:
        require(type(size) is int and 0 <= size <= self.file_limit(relative))

    def _walk(
        self, directory: int, prefix: str = "", check: Callable[[], None] | None = None
    ) -> dict[str, tuple[tuple[int, ...], str | None]]:
        result: dict[str, tuple[tuple[int, ...], str | None]] = {}
        for name in sorted(os.listdir(directory)):
            if check is not None:
                check()
            require(name not in {"", ".", ".."} and "/" not in name)
            relative = prefix + name
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            identity = self.identity_of(before)
            digest: str | None = None
            if stat.S_ISDIR(before.st_mode):
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self.identity_of(os.fstat(fd)) == identity)
                    result.update(self._walk(fd, relative + "/", check))
                finally:
                    os.close(fd)
            elif stat.S_ISREG(before.st_mode):
                require(before.st_nlink == 1)
                self.check_size(relative, before.st_size)
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self.identity_of(os.fstat(fd)) == identity)
                    checksum = hashlib.sha256()
                    while block := os.read(fd, 65536):
                        if check is not None:
                            check()
                        checksum.update(block)
                    require(self.identity_of(os.fstat(fd)) == identity)
                    digest = checksum.hexdigest()
                    if relative in self.artifacts:
                        require(digest == self.artifacts[relative][1])
                finally:
                    os.close(fd)
            elif stat.S_ISLNK(before.st_mode):
                require(before.st_nlink == 1 and relative not in self.artifacts)
                digest = os.readlink(name, dir_fd=directory)
            else:
                raise ControlError("RELEASE_NATIVE_UNEXPECTED_PREFIX_ENTRY")
            require(
                self.identity_of(os.stat(name, dir_fd=directory, follow_symlinks=False)) == identity
            )
            result[relative] = identity, digest
            require(len(result) <= ROLE_FILE_COUNT_LIMIT)
        return result


class _ReleaseAnchor:
    """Held native ancestry, including the Root-owned, nonwritable native build base."""

    def __init__(self, path: Path) -> None:
        require(path.is_absolute())
        self.fds: list[int] = []
        self.edges: list[tuple[int, str, int, tuple[int, ...]]] = []
        try:
            root = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            self.fds.append(root)
            self.root = self.identity(os.fstat(root))
            require(self.root[3:5] == (0, 0))
            current = root
            for i, name in enumerate(path.parts[1:]):
                child = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=current,
                )
                self.fds.append(child)
                identity = self.identity(os.fstat(child))
                allowed = {(0, 0), (1000, 1000)} if i == 0 and name == "data" else {(0, 0)}
                require(identity[3:5] in allowed and not identity[2] & 0o022)
                self.edges.append((current, name, child, identity))
                current = child
            self.fd = current
            self.check()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def identity(info: os.stat_result) -> tuple[int, ...]:
        require(stat.S_ISDIR(info.st_mode))
        return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid

    def check(self) -> None:
        require(self.fds and self.identity(os.fstat(self.fds[0])) == self.root)
        for parent, name, child, identity in self.edges:
            require(self.identity(os.fstat(child)) == identity)
            require(self.identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) == identity)

    def close(self) -> None:
        closing, self.fds = tuple(reversed(self.fds)), []
        _role_close(closing)


class _ReleaseTrees:
    """Only pre-absent finite test prefixes; never adopt/remove the shared /scratch base."""

    def __init__(self, nonce: str) -> None:
        require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None)
        self.build = "/scratch/" + RELEASE_CASE + "-" + nonce
        self.names = (*RELEASE_PREFIXES, self.build)
        self.anchors: dict[Path, _ReleaseAnchor] = {}
        self.prefixes: dict[str, _ReleasePrefix] = {}
        try:
            for raw in self.names:
                path = Path(raw)
                if path.parent not in self.anchors:
                    self.anchors[path.parent] = _ReleaseAnchor(path.parent)
                parent = self.anchors[path.parent]
                parent.check()
                try:
                    os.stat(path.name, dir_fd=parent.fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise ControlError("RELEASE_NATIVE_PREFIX_ALREADY_EXISTS")
                purpose = (
                    "build"
                    if raw == self.build
                    else "releases"
                    if raw == "/data/releases"
                    else "other"
                )
                self.prefixes[raw] = _ReleasePrefix(parent.fd, path.name, purpose)
        except BaseException:
            self.close()
            raise

    def check_parents(self) -> None:
        for anchor in self.anchors.values():
            anchor.check()

    def create(self, timer: int, directory: int) -> None:
        self.check_parents()
        for i, (raw, prefix) in enumerate(self.prefixes.items()):
            _role_active(timer)
            prefix.create()
            record = json.dumps({"path": raw, "identity": prefix.identity}, sort_keys=True).encode()
            _role_write(directory, f"release-prefix-{i}.json", record, 0o444, timer)
            uid, gid, mode = (1003, 1004, 0o750) if raw == "/data/releases" else (0, 0, 0o755)
            if raw == "/run/trader-vps":
                uid, gid, mode = 0, 1004, 0o750
            os.fchown(prefix.fd, uid, gid)
            os.fchmod(prefix.fd, mode)
            actual = os.fstat(prefix.fd)
            prefix.root_attributes = actual.st_mode, actual.st_uid, actual.st_gid
            prefix.check_root()
            self.check_parents()
        # Equivalent original make_private FD primitive: unchanged parent0755, spot1000:0700.
        build = self.prefixes[self.build]
        os.mkdir("spot", mode=0o700, dir_fd=build.fd)
        os.chown("spot", 1000, 1000, dir_fd=build.fd, follow_symlinks=False)
        self.check_parents()

    def close(self) -> None:
        failures: list[BaseException] = []
        for item in self.prefixes.values():
            try:
                item.close()
            except (OSError, ControlError) as failure:
                failures.append(failure)
        for anchor in self.anchors.values():
            try:
                anchor.close()
            except (OSError, ControlError) as failure:
                failures.append(failure)
        if failures:
            raise BaseExceptionGroup("RELEASE_NATIVE_TREE_FD_RETIREMENT_UNCONFIRMED", failures)


def _release_gate(source: bytes, filename: str) -> ModuleType:
    module = ModuleType("_release_governed_gate")
    module.__file__ = filename
    previous = sys.modules.get(module.__name__)
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, filename, "exec", dont_inherit=True), vars(module))  # noqa: S102 -- Current verified public Root source, or UID1000 public DATA only.
    finally:
        if previous is None:
            sys.modules.pop(module.__name__, None)
        else:
            sys.modules[module.__name__] = previous
    return module


def _release_modules(gate: ModuleType, source: dict[str, bytes]) -> tuple[ModuleType, ...]:
    verifier = gate._role_captured_helper(  # noqa: SLF001 -- Original closed captured-source loader.
        "deploy/router/release_manifest.py", source["deploy/router/release_manifest.py"]
    )
    bundle = gate._role_captured_helper(  # noqa: SLF001
        "scripts/deploy/build_bundle.py",
        source["scripts/deploy/build_bundle.py"],
        dependencies={"deploy.router.release_manifest": verifier},
    )
    safebox = gate._role_captured_helper(  # noqa: SLF001
        "scripts/deploy/build_sbox_bootstrap.py", source["scripts/deploy/build_sbox_bootstrap.py"]
    )
    context = gate._role_captured_helper(  # noqa: SLF001
        "scripts/deploy/build_image_context.py",
        source["scripts/deploy/build_image_context.py"],
        dependencies={
            "deploy.router.release_manifest": verifier,
            "scripts.deploy.build_sbox_bootstrap": safebox,
        },
    )
    return verifier, bundle, context


def _release_payload(raw: bytes) -> dict[str, Any]:
    require(type(raw) is bytes and 0 < len(raw) <= ROLE_MANIFEST_LIMIT)
    body = json.loads(raw, object_pairs_hook=_role_pairs)
    require(
        type(body) is dict
        and set(body)
        == {
            "format",
            "case",
            "head",
            "source_archive_sha256",
            "source_files",
            "source_sha256",
            "artifacts",
        }
    )
    require(
        body["format"] == "linux-gate.release-native-payload.v1" and body["case"] == RELEASE_CASE
    )
    require(_role_hex(body["head"], 40) and _role_hex(body["source_archive_sha256"]))
    pins = body["source_files"]
    require(type(pins) is dict and 0 < len(pins) <= ROLE_FILE_COUNT_LIMIT)
    require(all(_role_source_name(name) and _role_hex(pin) for name, pin in pins.items()))
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode("ascii")
    require(body["source_sha256"] == hashlib.sha256(canonical).hexdigest())
    require(type(body["artifacts"]) is dict and set(body["artifacts"]) == {"release-inputs.json"})
    for row in body["artifacts"].values():
        require(type(row) is dict and set(row) == {"sha256", "size"} and _role_hex(row["sha256"]))
        require(type(row["size"]) is int and 0 < row["size"] <= ROLE_MANIFEST_LIMIT)
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    require(encoded == raw)
    return cast("dict[str, Any]", body)


def _release_recipe(raw: bytes, document: dict[str, Any], gate: ModuleType) -> dict[str, Any]:
    body = json.loads(raw, object_pairs_hook=_role_pairs)
    require(
        type(body) is dict
        and set(body)
        == {
            "format",
            "case",
            "head",
            "tree",
            "metadata",
            "ignored",
            "source_files",
            "source_date_epoch",
        }
    )
    require(
        body["format"] == "linux-gate.release-native-inputs.v1" and body["case"] == RELEASE_CASE
    )
    require(body["head"] == document["head"] and _role_hex(body["tree"], 40))
    require(type(body["metadata"]) is list and type(body["ignored"]) is list)
    require(
        all(
            type(row) is list
            and len(row) == RELEASE_METADATA_ROW_FIELDS
            and all(type(x) is str for x in row)
            for row in body["metadata"]
        )
    )
    encoded = b"".join(
        f"{mode} blob {oid}\t{name}\0".encode("ascii") for name, mode, oid in body["metadata"]
    )
    rows = gate._public_metadata_rows(encoded)  # noqa: SLF001 -- Complete metadata before source census.
    require(all(type(name) is str for name in body["ignored"]))
    ignored = ("\0".join(body["ignored"]) + "\0").encode("ascii") if body["ignored"] else b""
    public = gate._public_metadata_filter(rows, ignored, denied_oids=gate._PUBLIC_DENIED_OIDS)  # noqa: SLF001
    require({row[0] for row in public} == set(document["source_files"]))
    require(body["source_files"] == document["source_files"])
    require(
        type(body["source_date_epoch"]) is int
        and RELEASE_MIN_EPOCH <= body["source_date_epoch"] <= RELEASE_MAX_EPOCH
    )
    return cast("dict[str, Any]", body)


def _release_pack_source() -> dict[str, bytes]:
    require(os.getresuid() == (1000, 1000, 1000) and os.getresgid() == (1000, 1000, 1000))
    size = os.fstat(RELEASE_PACK_FD).st_size
    require(0 < size <= RELEASE_STAGE_LIMIT)
    packed = os.pread(RELEASE_PACK_FD, size + 1, 0)
    require(len(packed) == size)
    source: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        for member in archive:
            if member.isdir() or member.name == "job.json":
                continue
            require(member.isfile() and member.name.startswith("work/") and not member.linkname)
            name = member.name.removeprefix("work/")
            require(_role_source_name(name) and name not in source)
            stream = archive.extractfile(member)
            require(stream is not None)
            with cast("io.BufferedReader", stream) as reader:
                source[name] = reader.read(member.size + 1)
            require(len(source[name]) == member.size)
    return source


def _release_build_command(argv: tuple[str, ...], directory: Path) -> None:
    subprocess.run(
        argv,
        cwd=directory,
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(directory),
            "TMPDIR": str(directory),
            "LANG": "C.UTF-8",
            "PIP_NO_INPUT": "1",
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=ROLE_SECONDS,
        check=True,
    )


def _release_backend(verifier: ModuleType, source: dict[str, bytes]) -> None:
    dev = {row.name: row for row in verifier.parse_lock(source["requirements-dev.lock"])}
    require("setuptools" in dev)
    require(
        dev["setuptools"].version == "84.0.0" and dev["setuptools"].hashes == {RELEASE_BACKEND_SHA}
    )


def _release_native_build() -> int:
    """Fixed internal UID1000 entry; fixed public FDs confer no Root authority."""
    require(sys.platform == "linux" and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and os.getgroups() == [])
    source = _release_pack_source()
    stage = Path.cwd()
    require(stage.name == "spot" and stage.parent.parent == Path("/scratch"))
    require(re.fullmatch(RELEASE_CASE + r"-[0-9a-f]{32}", stage.parent.name))
    parent = stage.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and (parent.st_uid, parent.st_gid) == (0, 0))
    require(stat.S_IMODE(parent.st_mode) == RELEASE_PARENT_MODE)
    for descriptor in (RELEASE_SOURCE_FD, RELEASE_PACK_FD):
        actual = os.fstat(descriptor)
        require(stat.S_ISREG(actual.st_mode) and actual.st_uid == 0 and actual.st_nlink == 1)
        require(not actual.st_mode & 0o022)
    body = os.pread(RELEASE_SOURCE_FD, ROLE_ARTIFACT_LIMIT + 1, 0)
    require(body == source["scripts/linux_si9_root_control.py"])
    tool = stage / "tool"
    if Path(sys.prefix) != tool:
        _release_build_command(
            (sys.executable, "-I", "-B", "-m", "venv", "--copies", str(tool)), stage
        )
        os.lseek(RELEASE_SOURCE_FD, 0, os.SEEK_SET)
        program = str(tool / "bin/python")
        os.execve(  # noqa: S606 -- Fixed UID1000 tool and immutable public source FD; no Root authority.
            program,
            (program, "-I", "-B", "/proc/self/fd/5", "--release-native-build"),
            {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(stage), "LANG": "C.UTF-8"},
        )
    gate = _release_gate(
        source["scripts/linux_gate.py"], str(stage / "public/scripts/linux_gate.py")
    )
    verifier, builder, _context = _release_modules(gate, source)
    _release_backend(verifier, source)
    backend = (RELEASE_BACKEND + " --hash=sha256:" + RELEASE_BACKEND_SHA + "\n").encode("ascii")
    (stage / "backend.lock").write_bytes(backend)
    (stage / "requirements.lock").write_bytes(source["requirements.lock"])
    for name in ("runtime-wheels", "backend-wheels"):
        (stage / name).mkdir(mode=0o700)
    pip = (sys.executable, "-I", "-B", "-m", "pip", "--isolated")
    for lock, destination in (
        ("requirements.lock", "runtime-wheels"),
        ("backend.lock", "backend-wheels"),
    ):
        _release_build_command(
            (
                *pip,
                "download",
                "--no-cache-dir",
                "--require-hashes",
                "--only-binary=:all:",
                "--no-deps",
                "--dest",
                str(stage / destination),
                "-r",
                str(stage / lock),
            ),
            stage,
        )
    _release_build_command(
        (
            *pip,
            "install",
            "--no-index",
            "--require-hashes",
            "--no-deps",
            "--no-cache-dir",
            "--find-links",
            str(stage / "backend-wheels"),
            "-r",
            str(stage / "backend.lock"),
        ),
        stage,
    )
    recipe = json.loads((stage / "release-inputs.json").read_bytes(), object_pairs_hook=_role_pairs)
    snapshot = builder.snapshot_of(source, recipe["head"], dirty=False)
    target = verifier.Target("cp314", "manylinux_2_41_aarch64")
    epoch = recipe["source_date_epoch"]
    project = builder.offline_project_wheel(snapshot, target, stage / "project-wheel", epoch)
    wheel = project.read_bytes()
    builder.qualify_project(snapshot, project.name, wheel, target)
    metadata = builder.project_of(snapshot)
    spec = verifier.ReleaseSpec(
        metadata.name,
        metadata.version,
        snapshot.identity,
        epoch,
        target,
        "0.2.1",
        (verifier.SchemaRange("core.db", 0, 0), verifier.SchemaRange("market.db", 0, 0)),
    )
    wheels = {path.name: path.read_bytes() for path in (stage / "runtime-wheels").iterdir()}
    packed = builder.pack_bundle(
        spec, snapshot, (project.name, wheel), source["requirements.lock"], wheels
    )
    (stage / "bundle.tar").write_bytes(packed)
    return 0


def _release_stage_bytes(parent: int, name: str, limit: int) -> bytes:
    """Untrusted UID1000 DATA only; no execution/import from this mutable stage."""
    require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name)
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    try:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1
            and before.st_uid == RELEASE_BUILD_UID
        )
        require(0 < before.st_size <= limit)
        data = os.pread(fd, before.st_size + 1, 0)
        require(len(data) == before.st_size)
        require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(os.fstat(fd)))
        require(
            _OwnedPrefix.identity_of(before)
            == _OwnedPrefix.identity_of(os.stat(name, dir_fd=parent, follow_symlinks=False))
        )
        return data
    finally:
        os.close(fd)


def _release_stage_directory(parent: int, name: str) -> int:
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    try:
        meta = os.fstat(fd)
        require(stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (1000, 1000))
        require(
            _ReleaseAnchor.identity(meta)
            == _ReleaseAnchor.identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
        )
    except BaseException:
        os.close(fd)
        raise
    return fd


def _release_drop(purpose: str) -> None:
    """Only the two literal unprivileged roles inside this closed test purpose."""
    require(purpose in {"build", "observe"})
    uid, gid = (1000, 1000) if purpose == "build" else (1003, 1004)
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):
        require(libc.prctl(24, capability, 0, 0, 0) == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    os.setgroups([])
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    require(os.getresuid() == (uid, uid, uid) and os.getresgid() == (gid, gid, gid))
    require(os.getgroups() == [])


def _release_native_child(pid: int, descriptor: int, purpose: str) -> dict[str, Any]:
    uid, gid = (1000, 1000) if purpose == "build" else (1003, 1004)
    require(not select.select([descriptor], [], [], 0)[0])
    proc = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parent, birth = _RoleChildren._record(proc, pid)  # noqa: SLF001 -- Native held-child birth only.
        require(parent == os.getpid() and birth > 0)
        child = os.open(
            str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=proc
        )
        try:
            fd = os.open("status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=child)
            try:
                raw = os.read(fd, _ROLE_PROC_LIMIT + 1)
                require(len(raw) <= _ROLE_PROC_LIMIT and not os.read(fd, 1))
            finally:
                os.close(fd)
        finally:
            os.close(child)
        fields = dict(
            line.split(":", 1) for line in raw.decode("ascii").splitlines() if ":" in line
        )
        require([int(x) for x in fields["Uid"].split()] == [uid] * PROC_UID_FIELDS)
        require([int(x) for x in fields["Gid"].split()] == [gid] * PROC_UID_FIELDS)
        require(not fields["Groups"].split() and fields["NoNewPrivs"].strip() == "1")
        caps = {
            name: int(fields[name], 16)
            for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        }
        require(not any(caps.values()))
        require(_RoleChildren._record(proc, pid) == (parent, birth))  # noqa: SLF001
        require(not select.select([descriptor], [], [], 0)[0])
        return {
            "pid": pid,
            "start_ticks": birth,
            "uid": [uid] * PROC_UID_FIELDS,
            "gid": [gid] * PROC_UID_FIELDS,
            "groups": [],
            "caps": caps,
            "no_new_privs": True,
        }
    finally:
        os.close(proc)


def _release_build_child(script: int, pack: int, ready: int, proceed: int, stage: int) -> None:
    """Parent-owned immutable public FDs only; original timer/Root descriptors never survive."""
    import fcntl  # noqa: PLC0415 -- Only this native Linux fixed child.

    copies = [
        fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 64) for fd in (script, pack, ready, proceed, stage)
    ]
    os.close(3)  # No unprivileged child can reset the controller timer.
    for path in Path("/proc/self/fd").iterdir():
        fd = int(path.name)
        if fd >= RELEASE_FIRST_NONSTDIO_FD and fd not in copies:
            with suppress(OSError):
                os.close(fd)
    os.dup2(copies[0], RELEASE_SOURCE_FD, inheritable=True)
    os.dup2(copies[1], RELEASE_PACK_FD, inheritable=True)
    os.fchdir(copies[4])
    os.close(copies[4])
    os.setsid()
    _release_drop("build")
    require(os.write(copies[2], b"R") == 1 and os.read(copies[3], 1) == b"G")
    _role_close(tuple(copies[:4]))
    program = "/usr/local/bin/python3"
    os.execve(  # noqa: S606 -- Fixed UID1000 interpreter and protected read-only public FDs only.
        program,
        (program, "-I", "-B", "/proc/self/fd/5", "--release-native-build"),
        {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/"},
    )


def _release_build_start(
    work: Path, base: Path, trees: _ReleaseTrees, recipe: bytes, timer: int
) -> dict[str, Any]:
    trees.check_parents()
    build = trees.prefixes[trees.build]
    spot = _release_stage_directory(build.fd, "spot")
    script = pack = reader = writer = go_reader = go_writer = descriptor = -1
    try:
        _role_write(spot, "release-inputs.json", recipe, 0o444, timer)
        script = os.open(
            work / "scripts/linux_si9_root_control.py", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        pack = os.open(base / "snapshot.tar.gz", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        for fd in (script, pack):
            meta = os.fstat(fd)
            require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and meta.st_nlink == 1)
            require(not meta.st_mode & 0o022)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                _release_build_child(script, pack, writer, go_reader, spot)
            finally:
                os._exit(1)
        descriptor = os.pidfd_open(pid, 0)
        os.close(writer)
        writer = -1
        os.close(go_reader)
        go_reader = -1
        ready = select.select([reader, descriptor, timer], [], [], None)[0]
        _role_active(timer)
        require(reader in ready and os.read(reader, 1) == b"R")
        witness = _release_native_child(pid, descriptor, "build")
        trees.check_parents()
        require(os.write(go_writer, b"G") == 1)
        require(_wait(pid, timer) == 0)
        trees.check_parents()
        witness["wait_status"] = 0
        return witness
    finally:
        _role_close((spot, script, pack, reader, writer, go_reader, go_writer, descriptor))


def _release_artifact_names(
    source: dict[str, bytes], verifier: ModuleType, purpose: str, names: list[str]
) -> None:
    if purpose == "runtime-wheels":
        expected = {
            row.name: row.version for row in verifier.parse_lock(source["requirements.lock"])
        }
    elif purpose == "backend-wheels":
        _release_backend(verifier, source)
        expected = {"setuptools": "84.0.0"}
    else:
        require(purpose == "project-wheel")
        project = tomllib.loads(source["pyproject.toml"].decode("utf-8"))["project"]
        expected = {
            verifier.canonical_name(project["name"]): verifier.release_version(project["version"])
        }
    selected: dict[str, str] = {}
    for name in names:
        info = verifier.wheel_name(name)
        require(info.distribution not in selected)
        selected[info.distribution] = info.version
    require(selected == expected)


def _release_copy_artifacts(
    trees: _ReleaseTrees, directory: int, timer: int, source: dict[str, bytes], verifier: ModuleType
) -> dict[str, bytes]:
    """Copy first; all subsequent Root qualification uses only protected immutable copies."""
    trees.check_parents()
    spot = _release_stage_directory(trees.prefixes[trees.build].fd, "spot")
    found: dict[str, bytes] = {}
    inventory: dict[str, tuple[int, list[str]]] = {}
    try:
        for subdirectory in ("runtime-wheels", "backend-wheels", "project-wheel"):
            child = _release_stage_directory(spot, subdirectory)
            inventory[subdirectory] = child, []
            inventory[subdirectory] = child, _role_directory_entries(child)
            _release_artifact_names(source, verifier, subdirectory, inventory[subdirectory][1])
        require(
            1 + sum(len(names) for _fd, names in inventory.values()) <= RELEASE_ARTIFACT_COUNT_LIMIT
        )
        remaining = RELEASE_STAGE_LIMIT
        for subdirectory, (child, names) in inventory.items():
            for name in sorted(names):
                trees.check_parents()
                blob = _release_stage_bytes(child, name, min(RELEASE_MEMBER_LIMIT, remaining))
                remaining -= len(blob)
                found[subdirectory + "/" + name] = blob
        found["bundle.tar"] = _release_stage_bytes(
            spot, "bundle.tar", min(RELEASE_BUNDLE_LIMIT, remaining)
        )
        copied: dict[str, bytes] = {}
        for i, (name, data) in enumerate(sorted(found.items())):
            _role_write(directory, f"native-artifact-{i}.bin", data, 0o444, timer)
            copied[name] = _role_file_bytes(
                directory, f"native-artifact-{i}.bin", RELEASE_STAGE_LIMIT
            )
        require(copied == found)
        trees.check_parents()
        return copied
    finally:
        _role_close((spot, *(fd for fd, _names in inventory.values())))


def _release_qualify(
    modules: tuple[ModuleType, ...],
    source: dict[str, bytes],
    recipe: dict[str, Any],
    artifacts: dict[str, bytes],
) -> tuple[dict[str, bytes], bytes]:
    verifier, builder, context = modules
    _release_backend(verifier, source)
    require(
        verifier.MAX_BUNDLE == RELEASE_BUNDLE_LIMIT and verifier.MAX_MEMBER == RELEASE_MEMBER_LIMIT
    )
    target = verifier.Target("cp314", "manylinux_2_41_aarch64")
    snapshot = builder.snapshot_of(source, recipe["head"], dirty=False)
    metadata = builder.project_of(snapshot)
    require(metadata.backend_pin == RELEASE_BACKEND)
    backend = {name: data for name, data in artifacts.items() if name.startswith("backend-wheels/")}
    require(
        len(backend) == 1
        and hashlib.sha256(next(iter(backend.values()))).hexdigest() == RELEASE_BACKEND_SHA
    )
    backend_name, backend_data = next(iter(backend.items()))
    installed_backend = verifier.inspect_wheel(
        backend_name.removeprefix("backend-wheels/"), backend_data, target
    )
    require((installed_backend.distribution, installed_backend.version) == ("setuptools", "84.0.0"))
    projects = {
        name.removeprefix("project-wheel/"): data
        for name, data in artifacts.items()
        if name.startswith("project-wheel/")
    }
    require(len(projects) == 1)
    project = next(iter(projects.items()))
    builder.qualify_project(snapshot, *project, target)
    wheels = {
        name.removeprefix("runtime-wheels/"): data
        for name, data in artifacts.items()
        if name.startswith("runtime-wheels/")
    }
    spec = verifier.ReleaseSpec(
        metadata.name,
        metadata.version,
        snapshot.identity,
        recipe["source_date_epoch"],
        target,
        "0.2.1",
        (verifier.SchemaRange("core.db", 0, 0), verifier.SchemaRange("market.db", 0, 0)),
    )
    packed = builder.pack_bundle(spec, snapshot, project, source["requirements.lock"], wheels)
    require(packed == artifacts["bundle.tar"])
    manifest = verifier.validate_bundle(packed)
    require(
        {row.name: (row.minimum, row.maximum) for row in manifest.spec.schemas}
        == {"core.db": (0, 0), "market.db": (0, 0)}
    )  # Declarations only, never observed facts.
    safebox = {
        name: data
        for name, data in wheels.items()
        if hashlib.sha256(data).hexdigest().encode("ascii") in source["deps/locks/safebox.lock"]
    }
    return context.context_files(source, safebox, target, source_head=recipe["head"]), packed


def _release_register_build(trees: _ReleaseTrees, artifacts: dict[str, bytes]) -> None:
    build = trees.prefixes[trees.build]
    for name, data in artifacts.items():
        build.admit("spot/" + name, data, bundle=name == "bundle.tar")


def _release_install_context(
    trees: _ReleaseTrees, source: dict[str, bytes], context: dict[str, bytes], timer: int
) -> None:
    trees.check_parents()
    library = trees.prefixes["/usr/local/lib/trader-vps"]
    for name in RELEASE_LIBRARY:
        require(context[name] == source["deploy/router/" + name])
        _role_write(library.fd, name, context[name], 0o644, timer)
    namespace = trees.prefixes["/usr/local/lib/python3.14/site-packages/deploy"]
    os.mkdir("router", mode=0o755, dir_fd=namespace.fd)
    router = os.open(
        "router", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=namespace.fd
    )
    try:
        for name in ("release_manifest.py", "trader_release.py"):
            _role_write(router, name, context[name], 0o644, timer)
    finally:
        os.close(router)
    _role_write(
        trees.prefixes["/opt/trader"].fd,
        "context-manifest.json",
        context["context-manifest.json"],
        0o444,
        timer,
    )
    trees.check_parents()


def _release_image() -> tuple[ModuleType, Any, ModuleType]:
    path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    data = _role_source_data(path)
    spec = importlib.util.spec_from_file_location("_native_release_fixture_image", path)
    require(spec is not None and spec.loader is not None)
    module = importlib.util.module_from_spec(cast("Any", spec))
    sys.modules[module.__name__] = module
    exec(compile(data, str(path), "exec", dont_inherit=True), vars(module))  # noqa: S102 -- Actual pinned Root-owned installed source only.
    module._release_image_identity()  # noqa: SLF001 -- Original native IMAGE/context/interpreter guard.
    native = __import__("deploy.router.trader_release", fromlist=("NativeReleasePorts",))
    require(type(native.__file__) is str)
    require(
        _role_source_data(Path(cast("str", native.__file__)))
        == _role_source_data(Path("/usr/local/lib/trader-vps/trader_release.py"))
    )
    return module, module.load_kernel(), native


def _release_consumer_child(
    native: ModuleType, digest: str, ready: int, proceed: int, report: int
) -> None:
    keep = {ready, proceed, report}
    for path in Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        if descriptor >= RELEASE_FIRST_NONSTDIO_FD and descriptor not in keep:
            with suppress(OSError):
                os.close(descriptor)
    os.setsid()
    _release_drop("observe")
    require(os.write(ready, b"R") == 1 and os.read(proceed, 1) == b"G")
    _role_close((ready, proceed))
    directory = native.Directory(Path("/data/releases"), 1003, 1004)
    try:
        port = native.NativeReleasePorts(directory)
        observed = port.observe(digest)
        require(type(observed) is native.NativeFactsUnavailable)
        require(
            observed.bundle_sha256 == digest and observed.reason == "SCHEMA_EXPORTS_UNAVAILABLE"
        )
        require(port.last_reason == "SCHEMA_EXPORTS_UNAVAILABLE")
        encoded = json.dumps(
            {
                "bundle_sha256": digest,
                "reason": observed.reason,
                "schemas": None,
                "platform_facts_constructed": False,
            }
        ).encode("ascii")
        require(os.write(report, encoded) == len(encoded))
    finally:
        directory.close()
        os.close(report)


def _release_consumer_start(
    native: ModuleType, digest: str, timer: int
) -> tuple[int, int, int, dict[str, Any]]:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC)
    go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
    descriptor = -1
    try:
        pid = os.fork()
        if pid == 0:
            try:
                _release_consumer_child(native, digest, ready_writer, go_reader, writer)
            finally:
                os._exit(0 if sys.exc_info()[0] is None else 1)
        descriptor = os.pidfd_open(pid, 0)
        os.close(writer)
        writer = -1
        ready = select.select([ready_reader, descriptor, timer], [], [], None)[0]
        _role_active(timer)
        require(ready_reader in ready and os.read(ready_reader, 1) == b"R")
        witness = _release_native_child(pid, descriptor, "observe")
        require(os.write(go_writer, b"G") == 1)
        result = pid, descriptor, reader, witness
        reader = descriptor = -1
        return result
    finally:
        _role_close((reader, writer, ready_reader, ready_writer, go_reader, go_writer, descriptor))


def _release_poll_observe(
    supervisor: _ReleaseSupervisor,
    native: ModuleType,
    digest: str,
    trees: _ReleaseTrees,
    timer: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    pid, descriptor, reader, witness = _release_consumer_start(native, digest, timer)
    image_run: Any = None
    server = supervisor.control
    require(server is not None)
    server = cast("socket.socket", server)
    server_fd = server.fileno()
    try:
        while True:
            _role_active(timer)
            trees.check_parents()
            ready = select.select([timer, server_fd, descriptor], [], [], 0.25)[0]
            _role_active(timer)
            now = supervisor.clock.mono_ns()
            if server_fd in ready:
                supervisor._control_request(now)  # noqa: SLF001 -- Actual original closed native control dispatch.
            if supervisor._release_run is not None:  # noqa: SLF001 -- Actual original owned release state.
                image_run = supervisor._release_run  # noqa: SLF001
            supervisor._release_tick(now)  # noqa: SLF001 -- Original deadlines/ownership/retirement, unchanged.
            if descriptor in ready:
                break
        require(_wait(pid, timer) == 0)
        response = os.read(reader, METADATA_RECEIPT_LIMIT + 1)
        require(len(response) <= METADATA_RECEIPT_LIMIT and not os.read(reader, 1))
        consumer = json.loads(response, object_pairs_hook=_role_pairs)
        require(
            consumer
            == {
                "bundle_sha256": digest,
                "reason": "SCHEMA_EXPORTS_UNAVAILABLE",
                "schemas": None,
                "platform_facts_constructed": False,
            }
        )
        require(image_run is not None and image_run.reaped and image_run.wait_status == 0)
        require(image_run.uids == (0, 0, 0, 0) and image_run.eof and not image_run.failed)
        require(supervisor._release_run is None)  # noqa: SLF001
        reply_data = supervisor._release_result  # noqa: SLF001
        require(type(reply_data) is dict)
        reply = cast("dict[str, Any]", reply_data)
        require(reply["state"] == "HOLD")
        require(
            reply["reason"] == "SCHEMA_EXPORTS_UNAVAILABLE" and reply["bundle_sha256"] == digest
        )
        require(reply["observation"]["schemas"] is None)
        witness["wait_status"] = 0
        image = {
            "pid": image_run.child.pid,
            "start_ticks": image_run.group.start,
            "uid": list(image_run.uids),
            "wait_status": image_run.wait_status,
            "eof": image_run.eof,
            "reaped": image_run.reaped,
        }
        return reply, witness, image
    finally:
        _role_close((reader, descriptor))


def _release_observe(
    packed: bytes, trees: _ReleaseTrees, timer: int
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    _image, kernel, native = _release_image()
    directory = native.Directory(Path("/data/releases"), 1003, 1004)
    control = keys = supervisor = None
    try:
        manifest = native.rm.validate_bundle(packed)
        digest = hashlib.sha256(packed).hexdigest()
        receiver = native.Receiver(directory, native.NativeCommands(), None, None)
        candidate, _record = receiver._stage(packed, manifest, digest)  # noqa: SLF001 -- Original validated staging only; no install/activation.
        prefix = trees.prefixes["/data/releases"]
        prefix.admit(candidate + "/bundle.tar", packed, bundle=True)
        files, _mtimes = native.rm._tar_files(packed)  # noqa: SLF001 -- Original accepted parser, not a second unpacker.
        for artifact in (manifest.lock, manifest.project, *manifest.wheels):
            prefix.admit(candidate + "/packages/" + artifact.name, files[artifact.name])
        trees.check_parents()
        control = kernel.SafeDirectory(Path("/run/trader-vps"), 0)
        keys = kernel.KeyPayload(bytearray())
        sink = kernel.LogSink.for_unpersisted_output(control, keys, io.StringIO())
        supervisor = kernel.Supervisor.for_maintenance(
            kernel.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")),
            clock=kernel.NativeClock(),
            keys=keys,
            run=control,
            logs=sink,
        )
        supervisor.bind_release_channel()
        supervisor.listen(1004)
        return _release_poll_observe(supervisor, native, digest, trees, timer)
    finally:
        errors: list[BaseException] = []
        for resource in (supervisor, keys, control, directory):
            if resource is not None:
                try:
                    resource.close()
                except BaseException as error:  # noqa: BLE001 -- Every original owner closes independently, including interruption.
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup("RELEASE_NATIVE_OBSERVE_CLEANUP_UNCONFIRMED", errors)


def _release_cleanup(
    trees: _ReleaseTrees | None, owner: _RoleChildren | None, descriptors: tuple[int, ...]
) -> list[str]:
    cleanup = -1
    failures: list[BaseException] = []
    removed: list[str] = []
    try:
        try:
            cleanup = _timer(2)  # Original single containment budget, never renewed.
            if owner is not None:
                owner.retire(cleanup)
            if trees is not None:
                require(owner is not None and not owner.enabled and not owner.children())
                trees.check_parents()
                for raw, prefix in reversed(list(trees.prefixes.items())):
                    if prefix.created:
                        prefix.seal(lambda: _role_active(cleanup))
                        trees.check_parents()
                        prefix.remove(lambda: _role_active(cleanup))
                        removed.append(raw)
                trees.check_parents()
        except BaseException as error:  # noqa: BLE001 -- Preserve native retirement debt through independent FD closes.
            failures.append(error)
    finally:
        if trees is not None:
            try:
                trees.close()
            except BaseException as error:  # noqa: BLE001 -- Independent owned FD retirement.
                failures.append(error)
        try:
            _role_close((*descriptors, cleanup))
        except BaseException as error:  # noqa: BLE001 -- Ambiguous close is never retried or promoted to GREEN.
            failures.append(error)
    if failures:
        raise BaseExceptionGroup("RELEASE_NATIVE_CLEANUP_UNCONFIRMED", failures)
    return removed


def _release_entry() -> tuple[Path, Path, int]:
    require(sys.platform == "linux" and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and os.confstr("CS_GNU_LIBC_VERSION") == "glibc 2.41")
    timer = 3
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    _role_active(timer)
    work = Path(__file__).resolve().parent.parent
    base = work.parent.parent
    require(
        base.parent == Path("/scratch/linux-gate-installed-role") and work == base / "source/work"
    )
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    return work, base, timer


def run_native_release() -> dict[str, Any]:
    """Only genuine native first observe/HOLD; no Core exec, schema facts or activation."""
    work, base, timer = _release_entry()
    directory = payload = -1
    trees: _ReleaseTrees | None = None
    owner: _RoleChildren | None = None
    signals = _RoleSignals()
    try:
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        document = _release_payload(
            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT)
        )
        gate_data = _role_source_data(work / "scripts/linux_gate.py")
        require(
            hashlib.sha256(gate_data).hexdigest()
            == document["source_files"]["scripts/linux_gate.py"]
        )
        gate = _release_gate(gate_data, str(work / "scripts/linux_gate.py"))
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        require(set(_role_directory_entries(payload)) == {"release-inputs.json"})
        raw = _role_file_bytes(payload, "release-inputs.json", ROLE_MANIFEST_LIMIT)
        require(
            document["artifacts"]["release-inputs.json"]
            == {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
        )
        recipe = _release_recipe(raw, document, gate)
        source = _role_source_census(work, document, timer)
        require(
            hashlib.sha256(_role_source_data(base / "snapshot.tar.gz")).hexdigest()
            == document["source_archive_sha256"]
        )
        modules = _release_modules(gate, source)
        owner = _RoleChildren()
        trees = _ReleaseTrees(base.name[-32:])
        trees.create(timer, directory)
        build_witness = _release_build_start(work, base, trees, raw, timer)
        artifacts = _release_copy_artifacts(trees, directory, timer, source, modules[0])
        context, packed = _release_qualify(modules, source, recipe, artifacts)
        _release_register_build(trees, artifacts)
        _release_install_context(trees, source, context, timer)
        reply, consumer_witness, image_witness = _release_observe(packed, trees, timer)
        require(_role_source_census(work, document, timer) == source)
        require(_role_file_bytes(payload, "release-inputs.json", ROLE_MANIFEST_LIMIT) == raw)
        trees.check_parents()
    finally:
        signals.retiring = True
        try:
            removed = _release_cleanup(trees, owner, (payload, directory))
        finally:
            signals.close()
    require(not signals.interrupted)
    _role_active(timer)
    return {
        "format": RELEASE_FORMAT,
        "case": RELEASE_CASE,
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "root_pid": os.getpid(),
        "machine": os.uname().machine,
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "source_before_after_held": True,
        "declared_candidate_schemas": {"core.db": [0, 0], "market.db": [0, 0]},
        "observed_schemas": None,
        "root_reply": reply,
        "build_child": build_witness,
        "consumer_child": consumer_witness,
        "image_child": image_witness,
        "bundle_sha256": hashlib.sha256(packed).hexdigest(),
        "context_sha256": hashlib.sha256(context["context-manifest.json"]).hexdigest(),
        "cleanup": "COMPLETE",
        "removed_prefixes": removed,
        "platform_facts_constructed": False,
        "selfcheck_accepted": False,
        "activation_accepted": False,
        "full_native_image_accepted": False,
        "phase_accepted": False,
    }


def _child(read_fd: int, report_fd: int) -> None:
    """Only a fork of this fixed control enters here; neither FD comes from a caller."""
    fifo = os.dup(read_fd)
    report = os.dup(report_fd)
    os.dup2(fifo, 3)
    os.dup2(report, 4)
    for item in Path("/proc/self/fd").iterdir():
        fd = int(item.name)
        if fd > REPORT_FD:
            with suppress(OSError):  # The directory enumerator may have closed its own FD.
                os.close(fd)
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):
        result = libc.prctl(24, capability, 0, 0, 0)  # PR_CAPBSET_DROP, before UID drop.
        require(result == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)  # PR_CAP_AMBIENT_CLEAR_ALL.
    os.setgroups([])
    os.setresgid(1010, 1010, 1010)
    os.setresuid(1010, 1010, 1010)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)  # PR_SET_NO_NEW_PRIVS.
    status = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    caps = {
        key: int(status[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    }
    payload = os.read(3, len(KAT) + 1)
    fifo_stat = os.fstat(3)
    public = KAT.rstrip(b"\n").decode("ascii")
    observed = {
        "pid": os.getpid(),
        "uid": list(os.getresuid()),
        "gid": list(os.getresgid()),
        "groups": os.getgroups(),
        "caps": caps,
        "nnp": int(status["NoNewPrivs"].strip()),
        "fd3_fifo": stat.S_ISFIFO(fifo_stat.st_mode),
        "fd3_uid": fifo_stat.st_uid,
        "fd3_gid": fifo_stat.st_gid,
        "fd3_mode": stat.S_IMODE(fifo_stat.st_mode),
        "fd3_nlink": fifo_stat.st_nlink,
        "kat_in_environment": any(public in value for value in os.environ.values()),
        "vault_key_environment_present": any(
            name.startswith("TRADER_VAULT_KEY") for name in os.environ
        ),
        "kat_in_argv": any(public in value for value in sys.argv),
        "kat_sha256": hashlib.sha256(payload).hexdigest(),
    }
    require(os.write(4, json.dumps(observed).encode("ascii")) > 0)
    os.close(4)
    require(os.read(3, 1) == b"")  # The owning parent must close its FIFO writer.
    os.close(3)


def _timer(seconds: int) -> int:
    """Arm once: the kernel owns expiration; no host-clock read or deadline renewal."""
    fd = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(fd, initial=seconds * 1_000_000_000, interval=0)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _ready(fd: int, timer: int) -> None:
    ready, _, _ = select.select([fd, timer], [], [])
    # Never consume expiration: it stays latched across every operation wait.
    require(timer not in ready and fd in ready)


def _wait(pid: int, timer: int) -> int:
    pid_fd = os.pidfd_open(pid)
    try:
        _ready(pid_fd, timer)
        found, status = os.waitpid(pid, os.WNOHANG)
        require(found == pid)
        return status
    finally:
        os.close(pid_fd)


def _contain(pid: int) -> None:
    timer = -1
    try:
        timer = _timer(2)  # Separate existing failure-containment allowance.
        _wait(pid, timer)
    finally:
        try:
            if timer >= 0:
                os.close(timer)
        finally:
            # Even timer/pidfd/close failure cannot bypass a final owned reap attempt.
            # Nonblocking: missing timer support never permits an unbounded wait.
            with suppress(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)


def _retire(fds: tuple[int, ...], pid: int, *, reaped: bool) -> None:
    """Always try all owned retirements; never retry an ambiguous numeric FD close."""
    failure: OSError | ControlError | None = None
    for fd in fds:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
    if pid > 0 and not reaped:
        try:
            found, _ = os.waitpid(pid, os.WNOHANG)
        except OSError as error:
            failure = failure or error  # No ownership proof: do not kill a possibly reused PID.
        else:
            if found == 0:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass  # Still try to reap the owned child that may have just exited.
                except OSError as error:
                    failure = failure or error
                try:
                    _contain(pid)
                except (OSError, ControlError) as error:
                    failure = failure or error

    if failure is not None:
        raise ControlError("SI9_ROOT_RETIREMENT_UNCONFIRMED") from failure


def run() -> dict[str, Any]:
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8))
    root = Path(__file__).resolve().parent
    pins = {
        name: protected_hash(root / name) for name in ("linux_si9_root_control.py", "linux_gate.py")
    }
    read_fd = write_fd = report_read = report_write = timer = -1
    pid = 0
    reaped = False
    try:
        require(
            all(
                hasattr(os, name)
                for name in (
                    "timerfd_create",
                    "timerfd_settime_ns",
                    "TFD_CLOEXEC",
                    "TFD_NONBLOCK",
                    "pidfd_open",
                )
            )
        )
        timer = _timer(SECONDS)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        os.fchown(read_fd, 1010, 1010)
        os.fchmod(read_fd, 0o600)
        report_read, report_write = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.close(timer)
                _child(read_fd, report_write)
                code = 0
            finally:
                os._exit(code)
        closing, read_fd = read_fd, -1
        os.close(closing)
        closing, report_write = report_write, -1
        os.close(closing)
        require(os.write(write_fd, KAT) == len(KAT))
        _ready(report_read, timer)
        observed = json.loads(os.read(report_read, 4097))
        closing, write_fd = write_fd, -1
        os.close(closing)
        status = _wait(pid, timer)
        reaped = True
        require(status == 0 and isinstance(observed, dict) and observed.get("pid") == pid)
        require(pins == {name: protected_hash(root / name) for name in pins})
        return {
            "format": FORMAT,
            "case": CASE,
            "source": pins,
            "root_uid": list(os.getresuid()),
            "python_version": ".".join(str(value) for value in sys.version_info[:3]),
            "child": observed,
            "child_pid": pid,
            "wait_status": status,
            "reaped": True,
            "fifo_writer_closed": True,
        }
    finally:
        _retire((read_fd, write_fd, report_read, report_write, timer), pid, reaped=reaped)


def main() -> int:
    if sys.argv[1:] == ["--release-native-build"]:
        return _release_native_build()
    require(sys.argv[1:] == [CASE])
    report = run()
    print(MARKER + json.dumps({"root_control": report}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
