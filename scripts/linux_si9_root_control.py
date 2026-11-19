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
import time
import types
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path, PurePosixPath
from threading import Event
from typing import Any, Never, cast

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
    # The already-loaded SI9 IMAGE modules (Dockerfile COPY --chmod=0644): the sbox start's
    # sbgk owner and init step 0 load them from this library (ROOT_BENCH_LEAF_ACK Q-B11).
    "safebox_state.py": 0o644,
    "adv12_keyowner.py": 0o644,
    "adv12_pins.py": 0o644,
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
        "tests/unit/deploy/test_si9_native_controls.py",
        "src/trader_safebox/__init__.py",
        "src/trader_safebox/bootstrap.py",
        "src/trader_safebox/sbx.py",
        "src/trader_safebox/data/MANIFEST.toml",
        *("deploy/router/" + name for name in ROLE_LIBRARY_MODES),
    }
)

# Third closed installed purpose (ROOT_ROUTE_A_DESIGN_ACK): route A ADV-12 component controls in
# one owned plain layout of the protected run; never route B, a mount, slot or initialization.
ADV12_CASE = "sbox-installed-adv12"
ADV12_FORMAT = "linux-gate.root-control.sbox-installed-adv12.v1"
ADV12_RECEIPT_FORMAT = "linux-gate.adv12-observations.v1"
ADV12_SOURCE = "tests/unit/deploy/test_si9_native_controls.py"
ADV12_ORACLE_NAMES = frozenset(
    {
        "_adv12_absent",
        "_adv12_bench",
        "_adv12_bytes",
        "_adv12_caps",
        "_adv12_custody",
        "_adv12_dac_bits",
        "_adv12_descriptors",
        "_adv12_drain",
        "_adv12_drop_dac",
        "_adv12_entries",
        "_adv12_exec",
        "_adv12_failed",
        "_adv12_fd7",
        "_adv12_image",
        "_adv12_mkdir",
        "_adv12_mounts",
        "_adv12_observe",
        "_adv12_open",
        "_adv12_owner",
        "_adv12_parent",
        "_adv12_paths",
        "_adv12_public",
        "_adv12_recorder",
        "_adv12_retire",
        "_adv12_sbgk",
        "_adv12_stat",
        "_adv12_step",
        "_adv12_unwind",
        "_root_adv12_controls",
    }
)
ADV12_ORACLE_AST_SHA256 = "5ffba11f61fba8d0727480fdf39aa2572836665598b3418df3cf070e5ec051a0"
ADV12_NATIVE_ASSERTIONS = 53
# One canonical receipt write; F_GETPIPE_SZ is checked against it before the child is awaited.
ADV12_RECEIPT_LIMIT = 4096
ADV12_LAYOUT = "adv12"
ADV12_LAYOUT_FORMAT = "linux-gate.role-adv12-layout.v1"
# The literal production paths the oracle redirects; the uncapped harness proves them absent.
ADV12_PRODUCTION = ("/data/sb", "/data/si", "/data/si-out")
# Live-UID preabsence (Q12): the sbox/sbgk/bench rows and the SI uids, never the runner 1000.
ADV12_UIDS = frozenset({1010, 1011, 1012, 1013, 1210, *range(1201, 1207), *range(1221, 1227)})
ADV12_CONTROLS = (
    "C-SB-ADV12-1",
    "C-SB-ADV12-2",
    "C-SB-ADV12-3",
    "C-SB-ADV12-4",
    "C-WS-ADV12-1",
    "C-WS-ADV12-3",
    "C-WS-ADV12-5",
)
ADV12_DAC_WORDS = frozenset({"PRESENT", "ABSENT"})
ADV12_NAMESPACE = frozenset(
    {
        "__builtins__",
        "ROOT",
        "LAYOUT",
        "LAYOUT_IDENTITY",
        "Path",
        "sys",
        "os",
        "ctypes",
        "errno",
        "json",
        "stat",
        "select",
        "signal",
        "types",
        "importlib",
    }
)
# Environmental preconditions each governed case relies on (AGENTS.md lesson 75). linux_gate
# reads this table from the PACKED bytes by AST literals before the remote mkrun (so the keys are
# string literals, equal to ROLE_CASE/METADATA_CASE/ADV12_CASE by a static test) and from this
# loaded module before the fence; a field whose word is not MEASURED (EACCES, REFUSED, ...)
# refuses. Pure DATA: run_installed_role and its post-fence checks are unchanged.
ROLE_PRECONDITIONS = types.MappingProxyType(
    {
        "sbox-installed-role": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "sbox-installed-metadata": (
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_metadata", ("ABSENT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "sbox-installed-adv12": (
            ("adv12_mounts", ("ABSENT",)),
            ("adv12_production", ("ABSENT",)),
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("data_acl", ("ABSENT", "UNSUPPORTED")),
            ("data_search_capped", ("DENIED",)),
            ("groups", ("ROOT_ONLY",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_adv12", ("ABSENT",)),
        ),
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


def _adv12_receipt(raw: bytes) -> dict[str, Any]:
    """Closed canonical bounded DATA codec of the oracle child's receipt; never an acceptance."""
    require(type(raw) is bytes and 0 < len(raw) <= ADV12_RECEIPT_LIMIT)
    try:
        receipt = json.loads(raw, object_pairs_hook=_role_pairs)
    except (ValueError, UnicodeError) as error:
        raise ControlError("SBOX_ADV12_RECEIPT_INVALID") from error
    require(
        type(receipt) is dict
        and set(receipt) == {"format", "root_initial_dac_caps", "observations"}
    )
    require(receipt["format"] == ADV12_RECEIPT_FORMAT)
    measured = receipt["root_initial_dac_caps"]
    require(type(measured) is str and measured in ADV12_DAC_WORDS)
    observations = receipt["observations"]
    require(type(observations) is dict and set(observations) == set(ADV12_CONTROLS))
    require(all(type(value) is dict for value in observations.values()))
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(raw == canonical.encode("ascii"))
    return cast("dict[str, Any]", receipt)


def _adv12_oracle(work: Path, timer: int, layout: _OwnedPrefix) -> dict[str, Any]:
    """Execute exactly the source-pinned ADV-12 oracle functions in one forked Root child."""
    _role_active(timer)
    path = work / ADV12_SOURCE
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in ADV12_ORACLE_NAMES
    ]
    require(
        len(nodes) == len(ADV12_ORACLE_NAMES) and all(not node.decorator_list for node in nodes)
    )
    require(
        sum(isinstance(node, ast.Assert) for function in nodes for node in ast.walk(function))
        == ADV12_NATIVE_ASSERTIONS
    )
    module = ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    require(
        hashlib.sha256(ast.dump(module, include_attributes=False).encode("utf-8")).hexdigest()
        == ADV12_ORACLE_AST_SHA256
    )
    code = compile(module, str(path), "exec", flags=__future__.annotations.compiler_flag)
    layout.check_root()
    require(layout.identity is not None and _role_directory_entries(layout.fd) == [])
    target = work.parent.parent / layout.name
    named = target.lstat()
    require(stat.S_ISDIR(named.st_mode) and (named.st_dev, named.st_ino) == layout.identity)
    namespace: dict[str, Any] = {
        "__builtins__": __builtins__,
        "ROOT": work,
        "LAYOUT": target,
        "LAYOUT_IDENTITY": layout.identity,
        "Path": Path,
        "sys": sys,
        "os": os,
        "ctypes": ctypes,
        "errno": errno,
        "json": json,
        "stat": stat,
        "select": select,
        "signal": signal,
        "types": types,
        "importlib": importlib,
    }
    require(set(namespace) == ADV12_NAMESPACE)
    # Fixed captured code only; neither a caller source/module nor a Root pytest entry.
    exec(code, namespace)  # noqa: S102 - exact source-pinned ADV-12 oracle functions
    fcntl = importlib.import_module("fcntl")  # Linux only; this module stays importable elsewhere.
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        # A single receipt write of at most ADV12_RECEIPT_LIMIT bytes fits the measured pipe
        # capacity, so awaiting the child before the read can never hold its exit.
        require(fcntl.fcntl(reader, fcntl.F_GETPIPE_SZ) >= ADV12_RECEIPT_LIMIT)
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            status = 1
            try:
                os.close(timer)
                os.close(reader)
                namespace["_root_adv12_controls"](writer)
                sys.stdout.flush()
                sys.stderr.flush()
                status = 0
            finally:
                os._exit(status)
        closing, writer = writer, -1
        os.close(closing)
        require(_wait(pid, timer) == 0)
        raw = os.read(reader, ADV12_RECEIPT_LIMIT + 1)
        require(os.read(reader, 1) == b"")
        receipt = _adv12_receipt(raw)
        layout.check_root()
        require(_role_directory_entries(layout.fd) == [])
        return receipt
    finally:
        # The existing outer _RoleChildren owns failure signalling/reap under its ONE
        # shared two-second cleanup timer. No additional containment budget is minted.
        _role_close((reader, writer))


def _adv12_production_words() -> list[str]:
    """Uncapped Root lstat of the literal production paths; an errno word is never absence."""
    words: list[str] = []
    for raw in ADV12_PRODUCTION:
        try:
            Path(raw).lstat()
        except FileNotFoundError:
            words.append("ABSENT")
        except OSError as error:
            words.append(errno.errorcode.get(error.errno or 0, "UNKNOWN"))
        else:
            words.append("PRESENT")
    return words


def _adv12_layout_record(layout: _OwnedPrefix) -> bytes:
    """The layout's creation identity, canonical DATA, recorded in the run before the child."""
    if not layout.created or layout.identity is None:
        raise ControlError("SI9_ROOT_CONTROL_REFUSED")
    dev, ino = layout.identity
    return json.dumps(
        {"format": ADV12_LAYOUT_FORMAT, "dev": dev, "ino": ino},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")


def _adv12_layout_retire(layout: _OwnedPrefix, timer: int) -> None:
    """Remove only the empty owned layout; a non-empty one is never walked, read or adopted."""
    layout.check_root()
    require(_role_directory_entries(layout.fd) == [])
    layout.seal(lambda: _role_active(timer))
    layout.remove(lambda: _role_active(timer))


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
            lines = (path / "status").read_bytes().decode("ascii").splitlines()
        except FileNotFoundError:
            continue  # A native process exited; no inferred owner or numeric kill.
        rows = [line.split()[1:] for line in lines if line.startswith("Uid:")]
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


def _adv12_layout_cleanup(
    layout: _OwnedPrefix, owner: _RoleChildren | None, cleanup: int
) -> OSError | ControlError | None:
    """After descendant retirement only: remove an empty layout, else keep it as uncertainty."""
    failure: OSError | ControlError | None = None
    if layout.created and owner is not None and not owner.enabled and cleanup >= 0:
        try:
            _adv12_layout_retire(layout, cleanup)
        except (OSError, ControlError) as error:
            failure = error
    if layout.created:  # A retained, possibly foreign layout is never adopted or recovered.
        failure = failure or ControlError("SBOX_ADV12_LAYOUT_RETAINED")
    try:
        layout.close()
    except (OSError, ControlError) as error:
        failure = failure or error
    return failure


def _role_cleanup(
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
    layout: _OwnedPrefix | None = None,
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
        if layout is not None:  # Still after owner.retire, under the same cleanup timer.
            failure = failure or _adv12_layout_cleanup(layout, owner, cleanup)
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


def run_installed_role(*, metadata: bool = False, adv12: bool = False) -> dict[str, Any]:  # noqa: PLR0915 - one admitted resource lifecycle, independent retirement in finally
    """Governed installed ARM maintenance component; activation/final IMAGE stay OPEN."""
    require(not (metadata and adv12))  # One closed purpose per run, refused before any effect.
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
    layout: _OwnedPrefix | None = None
    receipt: dict[str, Any] = {}
    after_oracle: list[str] = []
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
        if adv12:
            _role_uid_preabsence(ADV12_UIDS)
        else:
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
        elif adv12:
            layout = _OwnedPrefix(directory, ADV12_LAYOUT)
            layout.create()
            os.fchmod(layout.fd, 0o700)
            made = os.fstat(layout.fd)
            require((made.st_uid, made.st_gid, stat.S_IMODE(made.st_mode)) == (0, 0, 0o700))
            require((made.st_dev, made.st_ino) == layout.identity)
            # The creation identity is recorded in the run BEFORE the child: a retained layout
            # is always bound to a recorded birth, never adopted from a later observation.
            _role_write(directory, "adv12-layout.json", _adv12_layout_record(layout), 0o444, timer)
            receipt = _adv12_oracle(work, timer, layout)
            # Uncapped Root after the capped child exited: genuine absence, never a capped EACCES.
            after_oracle = _adv12_production_words()
            require(after_oracle == ["ABSENT", "ABSENT", "ABSENT"])
            _adv12_layout_retire(layout, timer)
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
            removed = _role_cleanup(prefixes, owner, (payload, directory), layout)
        finally:
            signals.close()
    require(not signals.interrupted)
    _role_active(timer)  # Original operation expiry wins even after known physical cleanup.
    report: dict[str, Any] = {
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
    if adv12:
        require(layout is not None and not layout.created)
        report.update(
            format=ADV12_FORMAT,
            case=ADV12_CASE,
            oracle_ast_sha256=ADV12_ORACLE_AST_SHA256,
            oracle_assertions=ADV12_NATIVE_ASSERTIONS,
            layout_removed=True,
            route="A",
            route_b_claimed=False,
            controls=list(ADV12_CONTROLS),
            root_init_end_to_end="ROUTE_B_ONLY",
            root_initial_dac_caps=receipt["root_initial_dac_caps"],
            observations=receipt["observations"],
            literal_data_uncapped_after_oracle=after_oracle,
        )
    return report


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


# Fourth closed purpose (ROOT_ROUTE_B_Q1_Q15_DISPOSITION Q6): route B native observation only, over
# trader-test's fixed TEST-ONLY layout (Q3); never a RouterOS act, role start, mount, private read,
# READY, native or phase acceptance. The laptop judge decides every state word from the receipts.
ROUTE_B_CASES = ("si9b-prepare", "si9b-observe", "si9b-retire")
ROUTE_B_FORMAT = "linux-gate.root-control.si9b.v1"
ROUTE_B_RECEIPT_FORMAT = "linux-gate.si9b-receipt.v1"
ROUTE_B_QUALIFICATION = "ROUTE_B_NATIVE_OBSERVATION_ONLY"
ROUTE_B_SOURCE = "tests/unit/deploy/test_si9_route_b_controls.py"
ROUTE_B_ORACLE_NAMES = frozenset(
    {
        "_si9b_tables",
        "_si9b_opaque_census",
        "_si9b_capture_ids",
        "_si9b_accepted_capture",
        "_si9b_acceptance_document",
        "_si9b_accepted_kits",
        "_si9b_cleanup_binding",
        "_si9b_acceptance",
        "_si9b_transfer_foreign",
        "_si9b_pre_u2_foreign",
        "_si9b_o6_foreign",
        "_si9b_stat",
        "_si9b_entries",
        "_si9b_dir",
        "_si9b_public",
        "_si9b_hash",
        "_si9b_gather",
        "_si9b_classify",
        "_si9b_owned",
        "_si9b_remove",
        "_si9b_failure",
        "_si9b_emit",
        "_si9b_prepare",
        "_si9b_retire",
        "_root_si9b_prepare",
        "_root_si9b_observe",
        "_root_si9b_retire",
    }
)
ROUTE_B_ORACLE_AST_SHA256 = "70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257"
ROUTE_B_NATIVE_ASSERTIONS = 135
ROUTE_B_LAYOUT = ("/data/si9b", "/data/si9b-xfer")
# Each case its own literal timer (ROOT Q6), never enlarged without a measurement.
ROUTE_B_SECONDS = {"si9b-prepare": 600, "si9b-observe": 90, "si9b-retire": 180}
# One canonical receipt, drained concurrently while the oracle child writes it (Route A ACK Q4).
ROUTE_B_RECEIPT_LIMIT = 262144
ROUTE_B_KAT = (
    "tests/fixtures/vault/linux_vault_v1.json",
    "e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447",
)
ROUTE_B_TOOL_SHA256 = {
    "census.sh": "87c6eabcd9e0528c2532abc065febb7adad69ad82677774faa77eb6ddc591ce5",
    "hc.sh": "c9f8011cb803cdd17617b4c38c8375323e88ec8109ffa9d56a4be9dee5a09824",
    "probe.sh": "0d9974cdb6d02127161a631f887f86fab353895fea27ad21787538372fbf462a",
    "ready.sh": "4d8be7a6603c8144a6d10da81660eac23c4a5685b17ffd0fe6cc610873b8b71a",
}
# Step-4 DATA pins (ROOT Q11), never READY; None is UNMEASURED and refuses every state needing it.
ROUTE_B_DATA_PINS = {
    "w_bound": "KEY_MISSING",
    "import_line": "entries: 0",
    "sockets": {"link-attest": "attest.sock", "link-sbox": "sbox.sock"},
    "post_init_state": ["backup", "sbox.db", "vault.lock", "vault.tv1", "vault.tv1.prev"],
    "post_serve_state": [
        "backup",
        "journal",
        "sbox.db",
        "stars.db",
        "stars.db-shm",
        "stars.db-wal",
        "vault.lock",
        "vault.tv1",
        "vault.tv1.prev",
    ],
}
ROUTE_B_NAMESPACE = frozenset(
    {"__builtins__", "ROOT", "Path", "os", "stat", "json", "hashlib", "sys", "time", "re"}
)
ROUTE_B_OUTCOMES = {
    "si9b-prepare": frozenset({"PREPARED", "SI9B_PREPARE_REFUSED"}),
    "si9b-observe": frozenset({"OBSERVED", "SI9B_STATE_UNCLASSIFIED"}),
    # SI9B_RETIRE_REFUSED: the census did not join prepare's creation record; no effect at all.
    "si9b-retire": frozenset({"RETIRED", "SI9B_RETIRE_RETAINED", "SI9B_RETIRE_REFUSED"}),
}
ROUTE_B_RECEIPT_KEYS = {
    "si9b-prepare": frozenset(
        {
            "format",
            "case",
            "outcome",
            "stage",
            "infra",
            "free_bytes",
            "tar",
            "kit",
            "failure",
            "retained",
            "observation",
        }
    ),
    "si9b-observe": frozenset({"format", "case", "outcome", "observation"}),
    "si9b-retire": frozenset(
        {"format", "case", "outcome", "before", "removed", "retained", "foreign", "absent"}
    ),
}


def _route_b_tables_pinned(tables: object) -> bool:
    """The native tables equal every pin of this harness (tools, KAT, layout, receipt, step 4)."""
    if type(tables) is not dict:
        return False
    tools = tables.get("tools")
    if type(tools) is not dict or not all(type(text) is str for text in tools.values()):
        return False
    if not set(ROUTE_B_DATA_PINS) <= set(tables):
        return False  # an absent UNMEASURED pin is never the pinned None
    layout = tuple(
        str(tables.get("data")) + "/" + str(tables.get(name)) for name in ("layout", "xfer")
    )
    return (
        {name: hashlib.sha256(text.encode("ascii")).hexdigest() for name, text in tools.items()}
        == ROUTE_B_TOOL_SHA256
        and tables.get("tool_sha256") == ROUTE_B_TOOL_SHA256
        and tables.get("kat") == list(ROUTE_B_KAT)
        and layout == ROUTE_B_LAYOUT
        and tables.get("receipt_limit") == ROUTE_B_RECEIPT_LIMIT
        and tables.get("receipt_format") == ROUTE_B_RECEIPT_FORMAT
        and {name: tables.get(name) for name in ROUTE_B_DATA_PINS} == ROUTE_B_DATA_PINS
    )


def _route_b_oracle(work: Path) -> tuple[dict[str, Any], str, str]:
    """Execute exactly the source-pinned Route B functions in their closed namespace."""
    raw = _role_source_data(work / ROUTE_B_SOURCE)
    tree = ast.parse(raw.decode("utf-8"))
    nodes = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in ROUTE_B_ORACLE_NAMES
    ]
    require(
        len(nodes) == len(ROUTE_B_ORACLE_NAMES) and all(not node.decorator_list for node in nodes)
    )
    require(
        sum(isinstance(node, ast.Assert) for function in nodes for node in ast.walk(function))
        == ROUTE_B_NATIVE_ASSERTIONS
    )
    module = ast.Module(body=list[ast.stmt](nodes), type_ignores=[])
    require(
        hashlib.sha256(ast.dump(module, include_attributes=False).encode("utf-8")).hexdigest()
        == ROUTE_B_ORACLE_AST_SHA256
    )
    code = compile(
        module, str(work / ROUTE_B_SOURCE), "exec", flags=__future__.annotations.compiler_flag
    )
    kat = _role_source_data(work / ROUTE_B_KAT[0])
    require(hashlib.sha256(kat).hexdigest() == ROUTE_B_KAT[1])
    namespace: dict[str, Any] = {
        "__builtins__": __builtins__,
        "ROOT": work,
        "Path": Path,
        "os": os,
        "stat": stat,
        "json": json,
        "hashlib": hashlib,
        "sys": sys,
        "time": time,
        "re": re,
    }
    require(set(namespace) == ROUTE_B_NAMESPACE)
    # Fixed captured code only; neither a caller source/module nor a Root pytest entry.
    exec(code, namespace)  # noqa: S102 - exact source-pinned Route B oracle functions
    require(_route_b_tables_pinned(namespace["_si9b_tables"]()))
    return namespace, hashlib.sha256(raw).hexdigest(), hashlib.sha256(kat).hexdigest()


def _route_b_receipt(raw: bytes, case: str) -> dict[str, Any]:
    """Closed canonical bounded DATA codec of one Route B receipt; never an acceptance."""
    require(case in ROUTE_B_CASES)
    require(type(raw) is bytes and 0 < len(raw) <= ROUTE_B_RECEIPT_LIMIT)
    try:
        receipt = json.loads(raw, object_pairs_hook=_role_pairs)
    except (ValueError, UnicodeError) as error:
        raise ControlError("SI9B_RECEIPT_INVALID") from error
    require(type(receipt) is dict and set(receipt) == ROUTE_B_RECEIPT_KEYS[case])
    require(receipt["format"] == ROUTE_B_RECEIPT_FORMAT and receipt["case"] == case)
    require(type(receipt["outcome"]) is str and receipt["outcome"] in ROUTE_B_OUTCOMES[case])
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(raw == canonical.encode("ascii"))
    return cast("dict[str, Any]", receipt)


def _route_b_drain(reader: int, timer: int) -> bytes:
    """Drain the oracle child's receipt concurrently, bounded, under the one case timer."""
    output = bytearray()
    while True:
        _ready(reader, timer)
        block = os.read(reader, ROUTE_B_RECEIPT_LIMIT + 1 - len(output))
        if not block:
            return bytes(output)
        output.extend(block)
        require(len(output) <= ROUTE_B_RECEIPT_LIMIT)


def run_route_b(case: str) -> dict[str, Any]:
    """One closed Route B case on the existing simple skeleton: timer, fork, report pipe."""
    require(case in ROUTE_B_CASES)
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and sys.version_info[:3] == (3, 14, 8))
    root = Path(__file__).resolve().parent
    work = root.parent
    names = ("linux_si9_root_control.py", "linux_gate.py")
    pins = {name: protected_hash(root / name) for name in names}
    namespace, source, kat = _route_b_oracle(work)
    entry = namespace["_root_" + case.replace("-", "_")]
    acceptance_raw = os.environ.get("SI9B_ACCEPTANCE_JSON", "")
    acceptance = namespace["_si9b_acceptance"](
        acceptance_raw,
        case,
        {
            ROUTE_B_SOURCE: source,
            "scripts/linux_si9_root_control.py": pins["linux_si9_root_control.py"],
            "scripts/linux_gate.py": pins["linux_gate.py"],
        },
    )
    reader = writer = timer = -1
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
        timer = _timer(ROUTE_B_SECONDS[case])
        reader, writer = os.pipe2(os.O_CLOEXEC)
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            status = 1
            try:
                os.close(timer)
                os.close(reader)
                entry(writer, *(() if acceptance is None else (acceptance,)))
                sys.stdout.flush()
                sys.stderr.flush()
                status = 0
            finally:
                os._exit(status)
        closing, writer = writer, -1
        os.close(closing)
        raw = _route_b_drain(reader, timer)
        status = _wait(pid, timer)
        reaped = True
        # The elapsed time is the kernel's own case timer (never a host clock read).
        remaining, _interval = os.timerfd_gettime_ns(timer)
        elapsed = ROUTE_B_SECONDS[case] * 1_000_000_000 - remaining
        require(status == 0)
        receipt = _route_b_receipt(raw, case)
        require(pins == {name: protected_hash(root / name) for name in names})
        require(hashlib.sha256(_role_source_data(work / ROUTE_B_SOURCE)).hexdigest() == source)
        require(hashlib.sha256(_role_source_data(work / ROUTE_B_KAT[0])).hexdigest() == kat)
        return {
            "format": ROUTE_B_FORMAT,
            "case": case,
            "qualification": ROUTE_B_QUALIFICATION,
            "acceptance_sha256": hashlib.sha256(acceptance_raw.encode("ascii")).hexdigest()
            if acceptance_raw
            else None,
            "source": pins,
            "oracle_source_sha256": source,
            "kat_sha256": kat,
            "root_uid": list(os.getresuid()),
            "python_version": ".".join(str(value) for value in sys.version_info[:3]),
            "machine": os.uname().machine,
            "oracle_ast_sha256": ROUTE_B_ORACLE_AST_SHA256,
            "oracle_assertions": ROUTE_B_NATIVE_ASSERTIONS,
            "seconds": ROUTE_B_SECONDS[case],
            "elapsed_ns": elapsed,
            "child_pid": pid,
            "wait_status": status,
            "reaped": True,
            "receipt": receipt,
        }
    finally:
        _retire((reader, writer, timer), pid, reaped=reaped)


DERIVATIVE_CASE = "si9b-nohc-build"
DERIVATIVE_FORMAT = "linux-gate.root-control.si9b-nohc-build.v1"
DERIVATIVE_INPUT_FORMAT = "linux-gate.si9b-image-derivative-inputs.v1"
DERIVATIVE_QUALIFICATION = "NATIVE_IMAGE_DERIVATIVE_DATA_ONLY"
DERIVATIVE_SECONDS = 600
DERIVATIVE_INPUT_LIMIT = 65536
DERIVATIVE_DIRECTORY_MODE = 0o700
DERIVATIVE_FILE_MODE = 0o600
DERIVATIVE_DIRECTORY_LINKS = 2
DERIVATIVE_OUTPUT_NODES = 3
DERIVATIVE_PARENT = "/data/si9b-xfer/trader-vps-si9b-arm64.tar"
DERIVATIVE_PARENT_SHA256 = "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
DERIVATIVE_PARENT_BYTES = 168741376
DERIVATIVE_SOURCE_NAMES = (
    "scripts/deploy/build_si9b_no_healthcheck.py",
    "scripts/container_checks.py",
    "scripts/router_test_image.py",
    "scripts/deploy/build_image_context.py",
    "scripts/deploy/build_sbox_bootstrap.py",
    "deploy/router/release_manifest.py",
)
DERIVATIVE_BUILDER_KEYS = frozenset(
    {
        "format",
        "source_inputs",
        "parent_archive_sha256",
        "parent_archive_bytes",
        "parent_manifest_digest",
        "parent_config_digest",
        "config_digest",
        "manifest_digest",
        "index_sha256",
        "docker_manifest_sha256",
        "archive_sha256",
        "archive_bytes",
        "archive_file",
        "output_identity",
        "layer_count",
        "layers_sha256",
        "diff_ids_sha256",
        "free_bytes_before_generation",
    }
)


def _derivative_canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _derivative_id(value: os.stat_result, count: int = 9) -> list[int]:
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
    return [getattr(value, name) for name in fields[:count]]


def _derivative_identity(value: object, count: int) -> bool:
    return (
        type(value) is list
        and len(value) == count
        and all(type(item) is int and item >= 0 for item in value)
    )


def derivative_inputs(raw: str) -> dict[str, Any]:
    """Closed public DATA only; the original transport supplies source and ownership."""
    require(type(raw) is str and 0 < len(raw) <= DERIVATIVE_INPUT_LIMIT)
    try:
        body = json.loads(raw, object_pairs_hook=_role_pairs)
        require(type(body) is dict and _derivative_canonical(body).decode("ascii") == raw)
        require(
            set(body)
            == {
                "format",
                "observation_sha256",
                "source_inputs",
                "data_id5",
                "xfer_id9",
                "parent_id9",
            }
        )
        require(body["format"] == DERIVATIVE_INPUT_FORMAT)
        require(_role_hex(body["observation_sha256"]))
        sources = body["source_inputs"]
        require(type(sources) is dict and set(sources) == set(DERIVATIVE_SOURCE_NAMES))
        require(all(_role_hex(value) for value in sources.values()))
        for name, count in (("data_id5", 5), ("xfer_id9", 9), ("parent_id9", 9)):
            require(_derivative_identity(body[name], count))
        require(stat.S_ISDIR(body["data_id5"][2]) and stat.S_ISDIR(body["xfer_id9"][2]))
        require(stat.S_ISREG(body["parent_id9"][2]))
        require(body["parent_id9"][5:7] == [1, DERIVATIVE_PARENT_BYTES])
    except (ValueError, UnicodeError, TypeError) as error:
        raise ControlError("SI9B_DERIVATIVE_INPUTS_REFUSED") from error
    return cast("dict[str, Any]", body)


def derivative_context(run: str, identity: list[int], raw: str) -> dict[str, Any]:
    """Derive a fresh sibling name from the original runner directory, never a supplied path."""
    derivative_inputs(raw)
    require(type(run) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", run) is not None)
    require(_derivative_identity(identity, 5) and stat.S_ISDIR(identity[2]))
    source = {
        "run": run,
        "run_id5": identity,
        "inputs_sha256": hashlib.sha256(raw.encode("ascii")).hexdigest(),
    }
    token = hashlib.sha256(_derivative_canonical(source)).hexdigest()[:32]
    return {**source, "destination": "/data/si9b-nohc-" + token}


def _derivative_live(timer: int) -> None:
    require(timer not in select.select([timer], [], [], 0)[0])


def _derivative_hash(fd: int, timer: int, limit: int) -> tuple[str, int]:
    """Every chunk and EOF stay under the SAME still-armed physical case timer."""
    _derivative_live(timer)
    os.lseek(fd, 0, os.SEEK_SET)
    digest, size = hashlib.sha256(), 0
    while True:
        _derivative_live(timer)
        block = os.read(fd, min(1024 * 1024, limit + 1 - size))
        _derivative_live(timer)
        if not block:
            return digest.hexdigest(), size
        size += len(block)
        require(size <= limit)
        digest.update(block)


class _DerivativeFiles:
    """Original live descriptors; all closes belong to the existing outer retirement."""

    def __init__(self, timer: int) -> None:
        self.timer = timer
        self.fds: list[int] = []
        self.rows: list[tuple[int, int | None, str, list[int]]] = []

    def open(
        self, name: str, parent: int | None = None, *, directory: bool = False, count: int = 9
    ) -> int:
        _derivative_live(self.timer)
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        fd = os.open(name, flags | (os.O_DIRECTORY if directory else 0), dir_fd=parent)
        self.fds.append(fd)
        info = os.fstat(fd)
        require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
        identity = _derivative_id(info, count)
        self.rows.append((fd, parent, name, identity))
        require(
            _derivative_id(os.stat(name, dir_fd=parent, follow_symlinks=False), count) == identity
        )
        _derivative_live(self.timer)
        return fd

    def verify(self) -> None:
        for fd, parent, name, identity in self.rows:
            _derivative_live(self.timer)
            require(_derivative_id(os.fstat(fd), len(identity)) == identity)
            require(
                _derivative_id(os.stat(name, dir_fd=parent, follow_symlinks=False), len(identity))
                == identity
            )
        _derivative_live(self.timer)


def _derivative_sources(work: Path, held: _DerivativeFiles) -> dict[str, int]:
    directory = held.open(str(work), directory=True, count=5)
    names = (*DERIVATIVE_SOURCE_NAMES, "scripts/linux_gate.py", "scripts/linux_si9_root_control.py")
    sources: dict[str, int] = {}
    for name in names:
        parent = directory
        parts = PurePosixPath(name).parts
        for part in parts[:-1]:
            parent = held.open(part, parent, directory=True)
        fd = held.open(parts[-1], parent)
        info = os.fstat(fd)
        require(info.st_uid == 0 and info.st_nlink == 1 and info.st_mode & 0o022 == 0)
        sources[name] = fd
    return sources


def _derivative_source_hashes(sources: dict[str, int], timer: int) -> dict[str, str]:
    return {
        name: _derivative_hash(fd, timer, ROLE_ARTIFACT_LIMIT)[0] for name, fd in sources.items()
    }


def _derivative_child(work: Path, destination: Path, expected: dict[str, str], writer: int) -> None:
    # New native child only: importing the public library must not modify the frozen snapshot.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(work))
    from scripts.deploy import build_si9b_no_healthcheck as builder  # noqa: PLC0415 -- pinned native child only

    result = builder.build(Path(DERIVATIVE_PARENT), destination, expected_source_inputs=expected)
    encoded = _derivative_canonical(result)
    require(0 < len(encoded) <= ROUTE_B_RECEIPT_LIMIT)
    offset = 0
    while offset < len(encoded):
        written = os.write(writer, encoded[offset:])
        require(written > 0)
        offset += written


def _derivative_data(raw: bytes) -> dict[str, Any]:
    require(type(raw) is bytes and 0 < len(raw) <= ROUTE_B_RECEIPT_LIMIT)
    try:
        body = json.loads(raw, object_pairs_hook=_role_pairs)
        require(type(body) is dict and set(body) == DERIVATIVE_BUILDER_KEYS)
        require(_derivative_canonical(body) == raw)
    except (ValueError, UnicodeError, TypeError) as error:
        raise ControlError("SI9B_DERIVATIVE_DATA_REFUSED") from error
    return cast("dict[str, Any]", body)


def _derivative_output_data(
    held: _DerivativeFiles, descriptors: tuple[int, int, int], result: dict[str, Any]
) -> dict[str, Any]:
    """Observe real held output bytes; the native wrapper separately admits root ownership."""
    directory, archive, receipt = descriptors
    _derivative_live(held.timer)
    directory_info = os.fstat(directory)
    require(stat.S_IMODE(directory_info.st_mode) == DERIVATIVE_DIRECTORY_MODE)
    remaining = {"VARIANT.json", "variant.tar"}
    with os.scandir(directory) as entries:
        for entry in entries:
            _derivative_live(held.timer)
            require(entry.name in remaining)
            remaining.remove(entry.name)
    require(not remaining)
    _derivative_live(held.timer)
    for fd in (archive, receipt):
        info = os.fstat(fd)
        require(info.st_nlink == 1)
        require(stat.S_IMODE(info.st_mode) == DERIVATIVE_FILE_MODE)
    archive_info = _derivative_id(os.fstat(archive))
    require(result["output_identity"] == [archive_info[i] for i in (0, 1, 2, 5)])
    digest, size = _derivative_hash(archive, held.timer, 2 * DERIVATIVE_PARENT_BYTES)
    require((digest, size) == (result["archive_sha256"], result["archive_bytes"]))
    expected_receipt = json.dumps(result, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    receipt_hash, receipt_size = _derivative_hash(receipt, held.timer, DERIVATIVE_INPUT_LIMIT)
    require(
        (receipt_hash, receipt_size)
        == (hashlib.sha256(expected_receipt).hexdigest(), len(expected_receipt))
    )
    held.verify()
    return {
        "directory_id9": _derivative_id(os.fstat(directory)),
        "archive_id9": archive_info,
        "receipt_id9": _derivative_id(os.fstat(receipt)),
        "archive_sha256": digest,
        "archive_bytes": size,
        "receipt_sha256": receipt_hash,
        "receipt_bytes": receipt_size,
    }


def _derivative_output(
    held: _DerivativeFiles, data_fd: int, context: dict[str, Any], result: dict[str, Any]
) -> dict[str, Any]:
    leaf = PurePosixPath(context["destination"]).name
    directory = held.open(leaf, data_fd, directory=True)
    archive = held.open("variant.tar", directory)
    receipt = held.open("VARIANT.json", directory)
    descriptors = (directory, archive, receipt)
    for fd in descriptors:
        info = os.fstat(fd)
        require(info.st_uid == 0 and info.st_gid == 0)
    return _derivative_output_data(held, descriptors, result)


def _derivative_builder_valid(result: dict[str, Any], inputs: dict[str, Any]) -> None:
    require(set(result) == DERIVATIVE_BUILDER_KEYS)
    fixed = {
        "format": "si9b.native-metadata-derivative.v1",
        "source_inputs": inputs["source_inputs"],
        "parent_archive_sha256": DERIVATIVE_PARENT_SHA256,
        "parent_archive_bytes": DERIVATIVE_PARENT_BYTES,
        "parent_manifest_digest": (
            "sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4"
        ),
        "parent_config_digest": (
            "sha256:8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521"
        ),
        "archive_file": "variant.tar",
        "layer_count": 31,
    }
    require(
        all(
            _derivative_canonical(result[name]) == _derivative_canonical(value)
            for name, value in fixed.items()
        )
    )
    for name in ("config_digest", "manifest_digest"):
        value = result[name]
        require(type(value) is str and re.fullmatch(r"sha256:[0-9a-f]{64}", value) is not None)
        require(value != result["parent_" + name])
    for name in (
        "index_sha256",
        "docker_manifest_sha256",
        "archive_sha256",
        "layers_sha256",
        "diff_ids_sha256",
    ):
        require(_role_hex(result[name]))
    require(
        type(result["archive_bytes"]) is int
        and 0 < result["archive_bytes"] <= 2 * DERIVATIVE_PARENT_BYTES
    )
    require(
        type(result["free_bytes_before_generation"]) is int
        and result["free_bytes_before_generation"] >= 5 * 1024**3
    )
    require(_derivative_identity(result["output_identity"], 4))


def _derivative_output_valid(
    output: dict[str, Any], builder: dict[str, Any], inputs: dict[str, Any]
) -> None:
    require(
        set(output)
        == {
            "directory_id9",
            "archive_id9",
            "receipt_id9",
            "archive_sha256",
            "archive_bytes",
            "receipt_sha256",
            "receipt_bytes",
        }
    )
    for name in ("directory_id9", "archive_id9", "receipt_id9"):
        require(_derivative_identity(output[name], 9))
        require(output[name][0] == inputs["data_id5"][0] and output[name][1] > 0)
        require(output[name][3:5] == [0, 0])
    directory, archive, receipt = (
        output[name] for name in ("directory_id9", "archive_id9", "receipt_id9")
    )
    require(
        directory[2] == stat.S_IFDIR | DERIVATIVE_DIRECTORY_MODE
        and directory[5] == DERIVATIVE_DIRECTORY_LINKS
    )
    require(
        all(
            row[2] == stat.S_IFREG | DERIVATIVE_FILE_MODE and row[5] == 1
            for row in (archive, receipt)
        )
    )
    require(len({directory[1], archive[1], receipt[1]}) == DERIVATIVE_OUTPUT_NODES)
    require(builder["output_identity"] == [archive[i] for i in (0, 1, 2, 5)])
    require(
        type(output["archive_bytes"]) is int
        and output["archive_bytes"] == builder["archive_bytes"] == archive[6]
    )
    require(output["archive_sha256"] == builder["archive_sha256"])
    encoded = json.dumps(builder, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    require(
        type(output["receipt_bytes"]) is int
        and output["receipt_bytes"] == len(encoded) == receipt[6]
    )
    require(output["receipt_sha256"] == hashlib.sha256(encoded).hexdigest())


def derivative_findings(
    report: object,
    raw: str,
    context: object,
    source: Mapping[str, str],
    source_inputs: Mapping[str, str],
) -> list[str]:
    """A separate exact DATA join; it grants no RouteB acceptance or image release."""
    failure = ["the native image derivative did not provide exact owned DATA"]
    try:
        inputs = derivative_inputs(raw)
        require(type(context) is dict)
        context = cast("dict[str, Any]", context)
        wanted_context = derivative_context(context["run"], context["run_id5"], raw)
        require(_derivative_canonical(context) == _derivative_canonical(wanted_context))
        require(
            type(report) is dict
            and set(report)
            == {
                "format",
                "case",
                "qualification",
                "source",
                "source_inputs",
                "context",
                "root_uid",
                "root_gid",
                "python_version",
                "machine",
                "seconds",
                "elapsed_ns",
                "child_pid",
                "wait_status",
                "reaped",
                "before",
                "after",
                "builder",
                "output",
            }
        )
        report = cast("dict[str, Any]", report)
        require(set(source) == {"linux_gate.py", "linux_si9_root_control.py"})
        require(all(_role_hex(value) for value in source.values()))
        require(dict(source_inputs) == inputs["source_inputs"])
        identities = {name: inputs[name] for name in ("data_id5", "xfer_id9", "parent_id9")}
        fixed = {
            "format": DERIVATIVE_FORMAT,
            "case": DERIVATIVE_CASE,
            "qualification": DERIVATIVE_QUALIFICATION,
            "source": dict(source),
            "source_inputs": dict(source_inputs),
            "context": wanted_context,
            "root_uid": [0, 0, 0],
            "root_gid": [0, 0, 0],
            "python_version": "3.14.8",
            "machine": "aarch64",
            "seconds": DERIVATIVE_SECONDS,
            "wait_status": 0,
            "reaped": True,
            "before": identities,
            "after": identities,
        }
        require(
            all(
                _derivative_canonical(report[name]) == _derivative_canonical(value)
                for name, value in fixed.items()
            )
        )
        require(
            type(report["elapsed_ns"]) is int
            and 0 <= report["elapsed_ns"] < DERIVATIVE_SECONDS * 1_000_000_000
        )
        require(type(report["child_pid"]) is int and report["child_pid"] > 0)
        require(type(report["builder"]) is dict and type(report["output"]) is dict)
        _derivative_builder_valid(report["builder"], inputs)
        _derivative_output_valid(report["output"], report["builder"], inputs)
    except (ControlError, KeyError, IndexError, TypeError, ValueError):
        return failure
    return []


def _derivative_parent(
    held: _DerivativeFiles, inputs: dict[str, Any], context: dict[str, Any]
) -> tuple[int, int, int, dict[str, Any]]:
    timer = held.timer
    data_fd = held.open("/data", directory=True, count=5)
    xfer_fd = held.open("si9b-xfer", data_fd, directory=True)
    parent_fd = held.open("trader-vps-si9b-arm64.tar", xfer_fd)
    before = {
        "data_id5": _derivative_id(os.fstat(data_fd), 5),
        "xfer_id9": _derivative_id(os.fstat(xfer_fd)),
        "parent_id9": _derivative_id(os.fstat(parent_fd)),
    }
    require(all(before[name] == inputs[name] for name in before))
    require(
        _derivative_hash(parent_fd, timer, DERIVATIVE_PARENT_BYTES)
        == (DERIVATIVE_PARENT_SHA256, DERIVATIVE_PARENT_BYTES)
    )
    try:
        os.stat(PurePosixPath(context["destination"]).name, dir_fd=data_fd, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        raise ControlError("SI9B_DERIVATIVE_DESTINATION_EXISTS")
    held.verify()
    return data_fd, xfer_fd, parent_fd, before


def _derivative_fork_entry(
    closing: tuple[int, int],
    work: Path,
    context: dict[str, Any],
    inputs: dict[str, Any],
    writer: int,
) -> Never:
    status = 1
    try:
        for descriptor in closing:
            os.close(descriptor)
        _derivative_child(work, Path(context["destination"]), inputs["source_inputs"], writer)
        status = 0
    finally:
        os._exit(status)


def _derivative_retire(fds: tuple[int, ...], pid: int, *, reaped: bool, timer: int) -> int:
    """Retire owned resources under the same timer without replacing an active failure."""
    primary = sys.exception()
    failures: list[OSError | ControlError] = []
    remaining = 0
    try:
        _retire(fds, pid, reaped=reaped)
    except (OSError, ControlError) as error:
        failures.append(error)
    if timer >= 0:
        try:
            _derivative_live(timer)
            remaining, _interval = os.timerfd_gettime_ns(timer)
            require(remaining > 0)
        except (OSError, ControlError) as error:
            failures.append(error)
        try:
            os.close(timer)
        except (OSError, ControlError) as error:
            failures.append(error)
    elif primary is None:
        failures.append(ControlError("SI9B_DERIVATIVE_TIMER_NOT_OWNED"))
    if failures:
        failure = (
            primary
            if primary is not None
            else ControlError("SI9B_DERIVATIVE_RETIREMENT_UNCONFIRMED")
        )
        for cleanup_error in failures:
            failure.add_note("SI9B_DERIVATIVE_CLEANUP_DEBT: " + type(cleanup_error).__name__)
        raise failure from failures[0]
    return DERIVATIVE_SECONDS * 1_000_000_000 - remaining


def run_derivative() -> dict[str, Any]:
    """One original physical timer, fork/drain/reap and retained output; DATA only."""
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0) and os.getresgid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8) and os.uname().machine == "aarch64")
    reader = writer = timer = -1
    pid = 0
    reaped = False
    held: _DerivativeFiles | None = None
    try:
        timer = _timer(DERIVATIVE_SECONDS)
        held = _DerivativeFiles(timer)
        raw = os.environ.get("SI9B_DERIVATIVE_INPUTS", "")
        inputs = derivative_inputs(raw)
        work = Path(__file__).resolve().parent.parent
        run_fd = held.open(str(work.parent), directory=True, count=5)
        context = derivative_context(work.parent.name, _derivative_id(os.fstat(run_fd), 5), raw)
        require(
            os.environ.get("SI9B_DERIVATIVE_CONTEXT", "")
            == _derivative_canonical(context).decode("ascii")
        )
        sources = _derivative_sources(work, held)
        source_before = _derivative_source_hashes(sources, timer)
        require(
            {name: source_before[name] for name in DERIVATIVE_SOURCE_NAMES}
            == inputs["source_inputs"]
        )
        data_fd, xfer_fd, parent_fd, before = _derivative_parent(held, inputs, context)
        reader, writer = os.pipe2(os.O_CLOEXEC)
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            _derivative_fork_entry((timer, reader), work, context, inputs, writer)
        closing, writer = writer, -1
        os.close(closing)
        response = _route_b_drain(reader, timer)
        status = _wait(pid, timer)
        reaped = True
        require(status == 0)
        result = _derivative_data(response)
        output = _derivative_output(held, data_fd, context, result)
        require(
            _derivative_hash(parent_fd, timer, DERIVATIVE_PARENT_BYTES)
            == (DERIVATIVE_PARENT_SHA256, DERIVATIVE_PARENT_BYTES)
        )
        require(_derivative_source_hashes(sources, timer) == source_before)
        held.verify()
        after = {
            "data_id5": _derivative_id(os.fstat(data_fd), 5),
            "xfer_id9": _derivative_id(os.fstat(xfer_fd)),
            "parent_id9": _derivative_id(os.fstat(parent_fd)),
        }
        require(after == before)
        _derivative_live(timer)
        remaining, _interval = os.timerfd_gettime_ns(timer)
        require(remaining > 0)
        report = {
            "format": DERIVATIVE_FORMAT,
            "case": DERIVATIVE_CASE,
            "qualification": DERIVATIVE_QUALIFICATION,
            "source": {
                PurePosixPath(name).name: source_before[name]
                for name in ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py")
            },
            "source_inputs": inputs["source_inputs"],
            "context": context,
            "root_uid": list(os.getresuid()),
            "root_gid": list(os.getresgid()),
            "python_version": ".".join(str(value) for value in sys.version_info[:3]),
            "machine": os.uname().machine,
            "seconds": DERIVATIVE_SECONDS,
            "elapsed_ns": DERIVATIVE_SECONDS * 1_000_000_000 - remaining,
            "child_pid": pid,
            "wait_status": status,
            "reaped": True,
            "before": before,
            "after": after,
            "builder": result,
            "output": output,
        }
        require(
            not derivative_findings(report, raw, context, report["source"], inputs["source_inputs"])
        )
    finally:
        elapsed_ns = _derivative_retire(
            (*(held.fds if held is not None else ()), reader, writer),
            pid,
            reaped=reaped,
            timer=timer,
        )
    report["elapsed_ns"] = elapsed_ns
    return report


def main() -> int:
    arguments = sys.argv[1:]
    require(
        arguments == [CASE]
        or (len(arguments) == 1 and arguments[0] in (*ROUTE_B_CASES, DERIVATIVE_CASE))
    )
    if arguments == [DERIVATIVE_CASE]:
        report = run_derivative()
    else:
        report = run() if arguments == [CASE] else run_route_b(arguments[0])
    print(MARKER + json.dumps({"root_control": report}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
