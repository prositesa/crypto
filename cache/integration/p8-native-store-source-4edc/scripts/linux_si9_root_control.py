"""Governed test-only Root controls; no command, path, descriptor or payload API.

The SI9 case proves a native UID transition and FIFO custody. The fixed P8 case
runs nine synthetic model-store transactions. Neither grants production authority.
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
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path, PurePosixPath
from threading import Event
from types import ModuleType
from typing import TYPE_CHECKING, Any, cast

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
GATE_WRITE_CASE = "sbox-installed-gate-write"
GATE_WRITE_FORMAT = "linux-gate.root-control.sbox-installed-gate-write.v1"
GATE_WRITE_PAYLOAD_FORMAT = "linux-gate.sbox-gate-write-payload.v1"
GATE_WRITE_HELPER = "tests/unit/service/paper_gate_native_write_controls.py"
GATE_WRITE_SUPPORT = frozenset(
    {
        "tests/contract/__init__.py",
        "tests/contract/venue/__init__.py",
        "tests/contract/venue/binance_venue.py",
        "tests/contract/venue/faults.py",
        "tests/contract/venue/fixtures.py",
        "tests/contract/venue/wire_facts.py",
        "tests/safebox/__init__.py",
        "tests/safebox/gate/__init__.py",
        "tests/safebox/gate/fakes.py",
        "tests/safebox/gate/loopback.py",
    }
)
GATE_READ_CASE = "sbox-installed-gate-read"
GATE_READ_FORMAT = "linux-gate.root-control.sbox-installed-gate-read.v1"
GATE_READ_PAYLOAD_FORMAT = "linux-gate.sbox-gate-read-payload.v1"
GATE_READ_PREFIX = "/run/trader-sbox"
GATE_READ_HELPER = "tests/unit/service/paper_gate_native_controls.py"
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


def role_payload_document(
    raw: bytes, *, metadata: bool = False, gate_read: bool = False, gate_write: bool = False
) -> dict[str, Any]:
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
    require(sum((metadata, gate_read, gate_write)) <= 1)
    require(
        body["format"]
        == (
            GATE_WRITE_PAYLOAD_FORMAT
            if gate_write
            else GATE_READ_PAYLOAD_FORMAT
            if gate_read
            else (METADATA_PAYLOAD_FORMAT if metadata else ROLE_PAYLOAD_FORMAT)
        )
    )
    require(_role_hex(body["head"], 40) and _role_hex(body["source_archive_sha256"]))
    sources, artifacts = body["source_files"], body["artifacts"]
    require(type(sources) is dict and 0 < len(sources) <= ROLE_FILE_COUNT_LIMIT)
    require(set(sources) >= ROLE_REQUIRED_SOURCE)
    if gate_read or gate_write:
        require(
            {
                GATE_READ_HELPER,
                "scripts/linux_trade_portal_data.py",
                "tests/unit/config/support.py",
                "tests/__init__.py",
                "tests/unit/__init__.py",
                "tests/unit/service/__init__.py",
                "tests/unit/config/__init__.py",
            }
            <= set(sources)
        )
    if gate_write:
        require({GATE_WRITE_HELPER, *GATE_WRITE_SUPPORT} <= set(sources))
    require(all(_role_source_name(name) and _role_hex(pin) for name, pin in sources.items()))
    source_bytes = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode("ascii")
    require(body["source_sha256"] == hashlib.sha256(source_bytes).hexdigest())
    require(
        type(artifacts) is dict
        and set(artifacts)
        == (
            ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT}
            if metadata or gate_read or gate_write
            else ROLE_PAYLOAD_NAMES
        )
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

    def __init__(self, *, metadata: bool = False, gate_read: bool = False) -> None:
        self.metadata = metadata
        self.names = (
            (*ROLE_PREFIXES, METADATA_PREFIX, GATE_READ_PREFIX)
            if gate_read
            else ((*ROLE_PREFIXES, METADATA_PREFIX) if metadata else ROLE_PREFIXES)
        )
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
            elif raw == GATE_READ_PREFIX:
                os.fchown(prefix.fd, ROLE_UID, ROLE_UID)
                os.fchmod(prefix.fd, 0o755)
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


def _role_gate_data() -> ModuleType:
    """Load the existing protected DATA-window implementation, never a second mechanism."""
    path = Path(__file__).with_name("linux_trade_portal_data.py")
    raw = _role_source_data(path)
    name = "_governed_gate_read_data"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None:
        raise ControlError("SBOX_GATE_DATA_LOADER_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec"), module.__dict__)  # noqa: S102 -- Same captured protected stdlib resource module used by CorePortal.
    return module


def _role_gate_cohort(
    source: dict[str, bytes], prefixes: _RolePrefixes, timer: int, *, gate_write: bool = False
) -> None:
    """Readable Root-owned current source, no pip, venv creation or alternate package."""
    root = prefixes.prefixes["/opt/sbox-bootstrap"]
    selected = {
        "core-source/" + name: data
        for name, data in source.items()
        if name.startswith("src/")
        or name
        in {
            GATE_READ_HELPER,
            *({GATE_WRITE_HELPER, *GATE_WRITE_SUPPORT} if gate_write else set()),
            "tests/unit/config/support.py",
            "tests/__init__.py",
            "tests/unit/__init__.py",
            "tests/unit/service/__init__.py",
            "tests/unit/config/__init__.py",
        }
    }
    selected.update(
        {
            "package/" + name.removeprefix("src/"): data
            for name, data in source.items()
            if name.startswith("src/trader_safebox/")
        }
    )
    _role_gate_copy(root, selected, timer)
    os.fchmod(root.fd, 0o555)
    info = os.fstat(root.fd)
    root.root_attributes = (info.st_mode, info.st_uid, info.st_gid)
    root.check_root()


def _role_gate_copy(root: _OwnedPrefix, selected: dict[str, bytes], timer: int) -> None:
    """Copy the fixed selected cohort; own-FD mechanics do not establish a Root profile."""
    for relative, data in sorted(selected.items()):
        _role_active(timer)
        parts = PurePosixPath(relative).parts
        fd = os.dup(root.fd)
        try:
            for component in parts[:-1]:
                with suppress(FileExistsError):
                    os.mkdir(component, 0o755, dir_fd=fd)
                following = os.open(
                    component,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=fd,
                )
                previous, fd = fd, following
                os.close(previous)  # Ownership of following is held before ambiguous close.
                os.fchmod(fd, 0o755)  # Explicit readable cohort, independent of the Root umask.
            _role_write(fd, parts[-1], data, 0o444, timer)
        finally:
            primary = sys.exception()
            closing, fd = fd, -1
            try:
                os.close(closing)
            except OSError as cleanup_error:
                if primary is None:
                    raise
                primary.add_note("SBOX_GATE_COHORT_FD_RETIREMENT_UNCONFIRMED")
                raise primary from cleanup_error


def _gate_read_oracle(
    work: Path, timer: int, prefix: _OwnedPrefix, app_python: Path, *, gate_write: bool = False
) -> dict[str, Any]:
    """Actual original IMAGE/ServiceSpec plus the fixed stdlib native component."""
    _role_active(timer)
    image_path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    image_raw = _role_source_data(image_path)
    require(image_raw == (work / "deploy/router/supervisor_image.py").read_bytes())
    image_name = "_governed_installed_gate_read_image"
    helper_name = "_governed_native_gate_read_control"
    spec = importlib.util.spec_from_file_location(image_name, image_path)
    if spec is None:
        raise ControlError("SBOX_GATE_IMAGE_LOADER_UNAVAILABLE")
    image = importlib.util.module_from_spec(spec)
    sys.modules[image_name] = image
    try:
        exec(compile(image_raw, str(image_path), "exec"), image.__dict__)  # noqa: S102 -- Actual owned installed IMAGE, same original loader contract.
        helper_path = Path("/opt/sbox-bootstrap/core-source") / (
            GATE_WRITE_HELPER if gate_write else GATE_READ_HELPER
        )
        helper_raw = _role_source_data(helper_path)
        helper_spec = importlib.util.spec_from_file_location(helper_name, helper_path)
        if helper_spec is None:
            raise ControlError("SBOX_GATE_HELPER_LOADER_UNAVAILABLE")
        helper = importlib.util.module_from_spec(helper_spec)
        sys.modules[helper_name] = helper
        exec(compile(helper_raw, str(helper_path), "exec"), helper.__dict__)  # noqa: S102 -- Captured protected stdlib shell; App imports only after UID drop.
        result = helper.run_native_gate_controls(image, app_python, timer)
        _role_active(timer)
        prefix.seal(lambda: _role_active(timer))
        _metadata_retirement(prefix, timer)
        require(type(result) is dict)
        return cast("dict[str, Any]", result)
    finally:
        sys.modules.pop(helper_name, None)
        sys.modules.pop(image_name, None)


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


def _role_uid_preabsence(uids: frozenset[int] = frozenset({ROLE_UID})) -> None:
    """No pre-existing process of a fixed UID (default 1010) may act in the handed-off state."""
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            text = (path / "status").read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # A native process exited; no inferred owner or numeric kill.
        # Preserve original ASCII splitlines boundaries; Unicode separators
        # remain process-name DATA or make the whole Uid control row refuse.
        for separator in ("\r", "\v", "\f", "\x1c", "\x1d", "\x1e"):
            text = text.replace(separator, "\n")
        lines = text.split("\n")
        uid_lines = [line for line in lines if line.startswith("Uid:")]
        require(all(line.isascii() for line in uid_lines))
        rows = [line.split()[1:] for line in uid_lines]
        require(len(rows) == 1 and len(rows[0]) == PROC_UID_FIELDS)
        require(all(word.isdecimal() for word in rows[0]))
        require(uids.isdisjoint(int(word) for word in rows[0]))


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


def _role_gate_window_retire(
    window: Any,  # noqa: ANN401 -- Existing dynamically loaded DATA-window resource.
    descriptors: tuple[int, ...],
    timer: int,
    *,
    descendants_retired: bool,
) -> BaseException | None:
    """Attempt independent DATA restoration/FD retirement under the original cleanup timer."""
    failure: BaseException | None = None
    try:
        _role_close(descriptors)
    except (OSError, ControlError) as error:
        failure = error
    # Actual child retirement is required before restoring their DATA search path.
    if descendants_retired and timer >= 0:
        try:
            window.restore(timer=timer)
        except BaseException as error:  # noqa: BLE001 -- Keep restore debt while attempting independent FD retirement.
            failure = failure or error
    try:
        window.close()
    except BaseException as error:  # noqa: BLE001 -- Every DATA descriptor is independently attempted.
        failure = failure or error
    try:
        _role_close((timer,))
    except (OSError, ControlError) as error:
        failure = failure or error
    return failure


def _role_cleanup(
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
    window: Any = None,  # noqa: ANN401 -- Same retained original DATA-window owner.
) -> list[str]:
    cleanup = -1
    failure: BaseException | None = None
    descendants_retired = False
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
                descendants_retired = True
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
        if window is None:
            try:
                _role_close((*descriptors, cleanup))
            except (OSError, ControlError) as error:
                failure = failure or error
        else:
            window_failure = _role_gate_window_retire(
                window, descriptors, cleanup, descendants_retired=descendants_retired
            )
            failure = failure or window_failure
    if failure is not None:
        raise ControlError("SBOX_ROLE_CLEANUP_UNCONFIRMED") from failure
    return removed


def run_installed_role(  # noqa: C901, PLR0912, PLR0915 -- Original single admitted resource lifecycle, independent retirement in finally.
    *,
    metadata: bool = False,
    gate_read: bool = False,
    gate_write: bool = False,
    app_python: Path | None = None,
) -> dict[str, Any]:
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
    require(sum((metadata, gate_read, gate_write)) <= 1)
    gate_subject = gate_read or gate_write
    if gate_subject and (app_python is None or not app_python.is_absolute()):
        raise ControlError("SBOX_GATE_APP_INTERPRETER_REQUIRED")
    gate_facts: dict[str, Any] = {}
    window: Any = None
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
            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT),
            metadata=metadata,
            gate_read=gate_read,
            gate_write=gate_write,
        )
        payload = os.open(
            "payload",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        info = os.fstat(payload)
        require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o700))
        payload_names = (
            ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT}
            if metadata or gate_subject
            else ROLE_PAYLOAD_NAMES
        )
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
        prefixes = _RolePrefixes(metadata=metadata, gate_read=gate_subject)
        if gate_subject:
            data_window_module = _role_gate_data()
            data_window_module.retirement_capabilities()
            # Original P6 required CAP_CHOWN + CAP_KILL; the first is checked above.
            require(int(data_window_module._proc_fields(os.getpid())["CapEff"], 16) & (1 << 5))  # noqa: SLF001 -- Original fixed native CapEff fact, no Root approval from receipt DATA.
            _role_uid_preabsence(
                frozenset({1000, 1001, ROLE_UID, *({1012} if gate_write else set())})
            )
            window = data_window_module.DataWindow.fixed(sys.modules[__name__])
            _role_write(
                directory,
                data_window_module.BEFORE_NAME,
                data_window_module.canonical(window.before_record()),
                0o444,
                timer,
            )
            _role_uid_preabsence(
                frozenset({1000, 1001, ROLE_UID, *({1012} if gate_write else set())})
            )
            window.activate()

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
        if metadata or gate_subject:
            _role_write(
                prefixes.prefixes["/opt/sbox-bootstrap"].fd,
                METADATA_ARTIFACT,
                artifacts[METADATA_ARTIFACT],
                0o444,
                timer,
            )
        if gate_subject:
            _role_gate_cohort(source, prefixes, timer, gate_write=gate_write)
        else:
            _role_install(base, prefixes, timer)
        prefixes.check_parents()
        if gate_subject:
            gate_facts = _gate_read_oracle(
                work,
                timer,
                prefixes.prefixes[METADATA_PREFIX],
                cast("Path", app_python),
                gate_write=gate_write,
            )
        elif metadata:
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
            if gate_subject:
                primary = sys.exception()
                try:
                    removed = _role_cleanup(prefixes, owner, (payload, directory), window)
                except BaseException as cleanup_error:
                    if primary is not None:
                        primary.add_note("SBOX_GATE_RETIREMENT_UNCONFIRMED")
                        raise primary from cleanup_error
                    raise
            else:
                removed = _role_cleanup(prefixes, owner, (payload, directory))
        finally:
            signals.close()
    require(not signals.interrupted)
    _role_active(timer)  # Original operation expiry wins even after known physical cleanup.
    result: dict[str, Any] = {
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
    if gate_subject:
        require(window is not None)
        result.update(
            format=GATE_WRITE_FORMAT if gate_write else GATE_READ_FORMAT,
            case=GATE_WRITE_CASE if gate_write else GATE_READ_CASE,
            **({"gate_write": gate_facts} if gate_write else {"gate_read": gate_facts}),
            data_window=window.report(),
        )
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            result.pop(name)
    return result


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


OLLAMA_MODEL_STORE_CASE = "ollama-model-store"
OLLAMA_MODEL_STORE_FORMAT = "linux-gate.root-control.ollama-model-store.v1"
OLLAMA_MODEL_STORE_MODE = 0o700
OLLAMA_MODEL_STORE_SOURCE = (
    "scripts/linux_ollama_model_store_control.py",
    "scripts/deploy/build_ollama_model_bundle.py",
    "scripts/deploy/verify_ollama_model_bundle.py",
    "scripts/deploy/ollama_model_store.py",
)


class _OllamaModelStoreSignals(_RoleSignals):
    """A second cancellation cannot interrupt this case's owned cleanup."""

    def interrupt(self, _number: int, _frame: object) -> None:
        if self.interrupted:
            return
        self.interrupted = True
        self.retiring = True
        raise ControlError("OLLAMA_MODEL_STORE_CONTROL_INTERRUPTED")


def run_ollama_model_store() -> dict[str, Any]:
    """Nine synthetic transactions only, using captured stdlib source as native Root."""
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and socket.gethostname() == "trader-test3")
    work = Path(__file__).resolve().parent.parent
    base = work.parent.parent
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(work == base / "source/work")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    details = base.lstat()
    require(stat.S_ISDIR(details.st_mode) and (details.st_uid, details.st_gid) == (0, 0))
    require(stat.S_IMODE(details.st_mode) == OLLAMA_MODEL_STORE_MODE)
    require(
        _role_source_data(base / "payload/model-store-case.json")
        == b'{"case":"ollama-model-store","transactions":9}'
    )
    timer = 3  # Original protected bootstrap's immutable operation deadline.
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    _role_active(timer)
    source = {name: _role_source_data(work / name) for name in OLLAMA_MODEL_STORE_SOURCE}
    program = compile(source[OLLAMA_MODEL_STORE_SOURCE[0]], OLLAMA_MODEL_STORE_SOURCE[0], "exec")
    name = "_governed_ollama_model_store_control"
    module = ModuleType(name)
    module.__file__ = str(work / OLLAMA_MODEL_STORE_SOURCE[0])
    previous = sys.modules.get(name)
    signals: _RoleSignals | None = None
    try:
        signals = _OllamaModelStoreSignals()
        sys.modules[name] = module
        exec(program, module.__dict__)  # noqa: S102 -- Fixed Root-owned source captured and compiled above.
        transactions = module.run_transactions(source, lambda: _role_active(timer), scratch=base)
        for source_name, captured in source.items():
            _role_active(timer)
            require(_role_source_data(work / source_name) == captured)
        require(not signals.interrupted)
        _role_active(timer)
    finally:
        if signals is not None:
            signals.retiring = True
        try:
            if signals is not None:
                signals.close()
        finally:
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    return {
        "format": OLLAMA_MODEL_STORE_FORMAT,
        "case": OLLAMA_MODEL_STORE_CASE,
        "source": {name: hashlib.sha256(raw).hexdigest() for name, raw in source.items()},
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "machine": os.uname().machine,
        "python_version": ".".join(str(value) for value in sys.version_info[:3]),
        "transactions": transactions,
        "cleanup": "COMPLETE",
        "operational_approvals": 0,
        "production_installed": False,
        "loaded": False,
        "executed": False,
    }


def main() -> int:
    require(sys.argv[1:] == [CASE])
    report = run()
    print(MARKER + json.dumps({"root_control": report}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# Original C4/E18 only. This is a fixed input/resource capsule, not a Role or Root command API.
E18_PREFIX = Path("/run/si5-e18-tool-fixture")
E18_CODE = E18_PREFIX / "inputs/code"
E18_SITE = E18_PREFIX / "inputs/venv/lib/python3.14/site-packages"
E18_MIN_PREPARATION_SECONDS = 30
E18_COURIER_LIMIT = 512 * 1024 * 1024


def e18_courier(raw: bytes) -> tuple[dict[str, bytes], dict[str, bytes], bytes]:
    """Read the one host-captured DATA package; never extract caller paths."""
    require(0 < len(raw) <= E18_COURIER_LIMIT)
    source: dict[str, bytes] = {}
    wheels: dict[str, bytes] = {}
    job = b""
    seen: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for member in archive:
            name = member.name
            require(name not in seen and member.isfile() and not member.linkname)
            require(not member.issparse() and 0 <= member.size <= ROLE_ARTIFACT_LIMIT)
            require(name.isascii() and "\\" not in name)
            require(all(part not in {"", ".", ".."} for part in name.split("/")))
            seen.add(name)
            stream = archive.extractfile(member)
            if stream is None:
                raise ControlError("SI9_ROOT_CONTROL_REFUSED")
            with stream:
                data = stream.read(member.size + 1)
            require(len(data) == member.size)
            if name.startswith("source/"):
                source[name.removeprefix("source/")] = data
            elif name.startswith("wheels/") and name.count("/") == 1:
                wheels[name.removeprefix("wheels/")] = data
            else:
                require(name == "job.json")
                job = data
    require(source and wheels and job)
    return source, wheels, job


def _e18_execute(argv: tuple[str, ...], timer: int) -> None:
    """Same fixed offline installer execution, with its owned child always retired."""
    _role_active(timer)
    pid = os.fork()
    if pid == 0:
        try:
            os.close(timer)
            null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            os.dup2(null, 0, inheritable=True)
            if null != 0:
                os.close(null)
            os.execve(argv[0], argv, _role_environment(E18_PREFIX))  # noqa: S606 -- Fixed internal offline commands only.
        finally:
            os._exit(1)
    reaped = False
    try:
        status = _wait(pid, timer)
        reaped = True
        require(status == 0)
    finally:
        _retire((), pid, reaped=reaped)


class E18Capsule:
    """Own only this freshly created fixed prefix, its timer and held directory FDs."""

    def __init__(self, prefix: _OwnedPrefix, timer: int) -> None:
        self.prefix = prefix
        self.timer = timer

    def close(self) -> None:
        try:
            self.prefix.remove()  # Installer and endpoint children have already been reaped.
        finally:
            try:
                self.prefix.close()
            finally:
                os.close(self.timer)


def e18_prepare(  # noqa: PLR0912, PLR0915 -- One fixed owned install/retirement, no generic installer API.
    source: dict[str, bytes], wheels: dict[str, bytes], lifetime: int, run: str
) -> E18Capsule:
    """One closed Core input capsule, before any tester starts, under the existing job bound."""
    require(os.getresuid() == os.getresgid() == (0, 0, 0))
    # Native uses the original ROUTER_BUDGETS; Docker is bounded by bootstrap's broker limit.
    # This timer does not extend or renew the already running outer job timeout.
    require(lifetime >= E18_MIN_PREPARATION_SECONDS)
    require(run == "docker" or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}-\d{8}T\d{6}Z", run))
    require(sys.executable == "/usr/local/bin/python3.14")
    manifest = json.loads(source["deps/lock-manifest.json"])
    arch = os.uname().machine
    require(arch in {"x86_64", "aarch64"})
    selected = [
        wheel
        for package in manifest["locks"]["deps/locks/core.lock"]
        for wheel in package["wheels"]
        if wheel["arch"] in {"any", arch}
    ]
    require(len(selected) == len(manifest["locks"]["deps/locks/core.lock"]))
    require(set(wheels) == {row["wheel"] for row in selected})
    lock = source["deps/locks/core.lock"]
    for row in selected:
        require(hashlib.sha256(wheels[row["wheel"]]).hexdigest() == row["sha256"])
        require(("--hash=sha256:" + row["sha256"]).encode("ascii") in lock)
    parent = _role_parent(Path("/run"))
    prefix = _OwnedPrefix(parent, E18_PREFIX.name)
    os.close(parent)
    timer = _timer(lifetime)
    sealed = False
    owner: _RoleChildren | None = None
    try:
        prefix.create()  # Existing or foreign prefixes are refused, never adopted.
        os.fchmod(prefix.fd, 0o711)
        _role_gate_copy(
            prefix,
            {
                **{"inputs/code/" + name: data for name, data in source.items()},
                **{"inputs/wheels/" + name: data for name, data in wheels.items()},
                "owner.json": json.dumps({"format": "si5-e18-inputs.v1", "run": run}).encode(
                    "ascii"
                ),
            },
            timer,
        )
        os.mkdir("tmp", 0o700, dir_fd=prefix.fd)
        tool = str(E18_PREFIX / "tool-venv")
        target = str(E18_PREFIX / "inputs/venv")
        owner = _RoleChildren()  # Existing OS child owner only, not a Role/profile.
        # Original _role_install materialization: trusted stdlib ensurepip, not cached pip.
        _e18_execute((sys.executable, "-I", "-B", "-m", "venv", "--copies", tool), timer)
        Path(tool).chmod(0o700)
        _e18_execute(
            (sys.executable, "-I", "-B", "-m", "venv", "--copies", "--without-pip", target), timer
        )
        _e18_execute(
            (
                tool + "/bin/python",
                "-I",
                "-B",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "--no-input",
                "--python",
                target,
                "install",
                "--no-index",
                "--no-deps",
                "--no-compile",
                "--no-cache-dir",
                "--require-hashes",
                "--only-binary=:all:",
                "--find-links=" + str(E18_PREFIX / "inputs/wheels"),
                "-r",
                str(E18_CODE / "deps/locks/core.lock"),
            ),
            timer,
        )
        owner.retire(timer)
        owner = None
        # The same _role_readonly discipline, for this one fixed prefix only.
        inputs = E18_PREFIX / "inputs"
        for directory, subdirectories, files in inputs.walk(follow_symlinks=False):
            _role_active(timer)
            for name in files:
                path = directory / name
                info = path.lstat()
                require(info.st_uid == 0 and info.st_gid == 0)
                if not path.is_symlink():
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
                    path.chmod(0o555 if path.parent == Path(target) / "bin" else 0o444)
            for name in subdirectories:
                path = directory / name
                require(path.lstat().st_uid == 0)
                if not path.is_symlink():
                    path.chmod(0o555)
        inputs.chmod(0o555)
        prefix.seal(lambda: _role_active(timer))
        sealed = True
        return E18Capsule(prefix, timer)
    except BaseException as primary:
        # Never delete installed inputs while an actual descendant may still hold them.
        try:
            if owner is not None and owner.enabled:
                owner.retire(timer)
            if prefix.created:
                if not sealed:
                    prefix.seal()
                prefix.remove()
        except BaseException as cleanup:  # noqa: BLE001 -- Keep primary and real retirement failures.
            raise BaseExceptionGroup(
                "E18 preparation and owned retirement", [primary, cleanup]
            ) from None
        finally:
            try:
                prefix.close()
            finally:
                os.close(timer)
        raise


def e18_docker_prepare(lifetime: int) -> E18Capsule | None:
    """Only the fixed host readonly mount can supply Docker inputs, before tester exec."""
    incoming = Path("/run/si5-e18-input")
    if not incoming.exists():
        return None
    require(os.statvfs(incoming).f_flag & os.ST_RDONLY)
    raw = (incoming / "payload.tar.gz").read_bytes()
    expected = (incoming / "payload.sha256").read_text(encoding="utf-8").strip()
    require(re.fullmatch(r"[0-9a-f]{64}", expected))
    require(hashlib.sha256(raw).hexdigest() == expected)
    source, wheels, _job = e18_courier(raw)
    return e18_prepare(source, wheels, lifetime, "docker")


def e18_core_endpoints(control: socket.socket, ready: int) -> None:
    """After actual permanent Core drop; only real Core/Tool transports, no backend."""
    require(os.getresuid() == os.getresgid() == (1001, 1001, 1001))
    require(os.getgroups() == [1004])
    import asyncio  # noqa: PLC0415 -- Product imports only after actual Core UID drop.

    from trader.marketdata.events import EventBroker  # noqa: PLC0415
    from trader.marketdata.health import HubHealth, StoreCounters  # noqa: PLC0415
    from trader.sys.service.server import CoreServer, PublicMarketHub, ToolServer  # noqa: PLC0415

    if TYPE_CHECKING:
        from trader.sys.service.tool_intake import ToolIntake  # noqa: PLC0415 -- Static type only after Core drop.
    from trader_domain.health_wire import CoreHealth  # noqa: PLC0415

    class Hub:
        def __init__(self) -> None:
            self.broker = EventBroker()
            self.health_reads = 0
            self.view_reads = 0

        @property
        def view(self) -> object:
            self.view_reads += 1
            raise AssertionError("UID transport fixture must not read market data")

        def health(self) -> HubHealth:
            self.health_reads += 1
            return HubHealth(
                as_of_mono_ns=20,
                connections=(),
                counters=StoreCounters(),
                resyncs=(),
                feeds=self.broker.counters(),
                rest_pool=None,
                lag=None,
                loop_lag=None,
            )

    def health() -> CoreHealth:
        return CoreHealth(
            ts_utc_ns=10,
            ts_mono_ns=20,
            service_state="RUNNING",
            store_state="UNVERIFIED",
            vault_state="KEY_MISSING",
            preflight_state="WARN",
            non_flat=None,
            last_protect_verified_ns=None,
        )

    class UnusedIntake:
        calls = 0
        closed = False

        async def handle(self, _request: object) -> object:
            self.calls += 1
            raise AssertionError("UID/DAC fixture must not reach risk or provider admission")

        def close(self) -> None:
            self.closed = True

    async def case() -> None:
        hub, intake = Hub(), UnusedIntake()
        base = E18_PREFIX / "endpoints"
        core = CoreServer(
            cast("PublicMarketHub", hub), health, path=base / "core/core.sock", socket_gid=1004
        )
        tool = ToolServer(
            cast("PublicMarketHub", hub),
            health,
            path=base / "tool/tool.sock",
            intake=cast("ToolIntake", intake),
        )
        try:
            await core.start()
            await tool.start()
            for path, uid, gid, mode in (
                (core.path.parent, 1001, 1004, 0o750),
                (core.path, 1001, 1004, 0o660),
                (tool.path.parent, 1001, 1001, 0o711),
                (tool.path, 1001, 1001, 0o666),
            ):
                info = path.lstat()
                require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (uid, gid, mode))
            os.write(ready, b"R")
            os.close(ready)
            control.setblocking(False)  # noqa: FBT003 -- Positional-only socket API.
            require(await asyncio.get_running_loop().sock_recv(control, 1) == b"")
        finally:
            try:
                await tool.close()
            finally:
                await core.close()
        require(core.active_clients == tool.active_clients == 0)
        require(not core.path.exists())
        require(not tool.path.exists())
        require(hub.health_reads == 1)
        require(hub.view_reads == 0)
        require(intake.calls == 0)
        require(intake.closed)
        control.setblocking(True)  # noqa: FBT003 -- Positional-only socket API.
        data = json.dumps(
            {
                "case": "e18-native-tool-peer",
                "closed": True,
                "health_reads": hub.health_reads,
                "intake_calls": intake.calls,
                "active_clients": 0,
            }
        ).encode("ascii")
        control.sendall(len(data).to_bytes(4, "big") + data)

    asyncio.run(case())
