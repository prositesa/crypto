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
import types
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path, PurePosixPath
from threading import Event, Thread
from types import ModuleType
from typing import TYPE_CHECKING, Any, NamedTuple, Never, Protocol, cast

if TYPE_CHECKING:
    from deploy.router import sbox_release as release_types
    from deploy.router import supervisor as kernel_types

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
CALIBRATION_CASE = "p6-native-activation-calibration"
CALIBRATION_FORMAT = "linux-gate.root-control.p6-native-activation-calibration.v1"
CALIBRATION_RECORD_LIMIT = 64
CALIBRATION_PREFIX_COUNT = 2
CALIBRATION_STAGE_MODE = 0o700
MOUNTINFO_MIN_FIELDS = 7
CALIBRATION_CAPABILITY_BITS = (0, 5, 21)  # CHOWN, KILL, SYS_ADMIN for this private mount case only.
CALIBRATION_FINALIZED_EXIT = 78  # Original run_init's validated existing INIT_RESULT outcome.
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
ROLE_ORACLE_AST_SHA256 = "47d167bf0bb6e7627a649dddf55a26d61a64c9144e4915cc2d128e6b016256fd"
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
    "brain_cli_install.py": 0o644,
    "brain_account_operations.py": 0o644,
    "brain_account_homes.py": 0o555,
    "brain_clock_probe.py": 0o555,
    "brain_startup.py": 0o644,
    "brain_runtime_policy.py": 0o644,
    "brain_startup_coordinator.py": 0o644,
    # The explicit SafeBox init state module is part of the current IMAGE.
    "safebox_state.py": 0o644,
    # PR201's release receiver library (Dockerfile COPY --chown=0:0 --chmod=0644 into this
    # library): the installed-role courier lays out every IMAGE library file (Q-B11).
    "trader_release.py": 0o644,
    "release_manifest.py": 0o644,
    # The original default Portal/SafeBox libraries copied by the current IMAGE.
    "portal_tls.py": 0o644,
    "safebox_tls.py": 0o644,
    "safebox_web.py": 0o644,
    "sbox_release.py": 0o644,
    "sbox_tls_control.py": 0o644,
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
        "p6-native-capabilities": (
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
        ),
        "p6-native-engine-prerequisite": (
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
        ),
        "p6-native-image-build": (
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
        ),
        "core-trade-portal": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        # Core Trade owns only its protected nonce subtree, not global role prefixes.
        "core-trade": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        # The installer owns only its random /run fixture, not the global role prefixes.
        "brain-b6-composed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "brain-b6-signin-ttl": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "brain-cli-approved-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),
        "brain-cli-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),
        "cli-installed": (
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "sbox-installed-role": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "p6-native-activation-calibration": (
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
        "sbox-installed-gate-read": (
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_metadata", ("ABSENT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "sbox-installed-gate-write": (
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

    def _wait_retirement(self, timer: int) -> None:
        """Wait on actual unreaped children or the existing immutable containment timer."""
        descriptors: list[int] = []
        primary: BaseException | None = None
        try:
            for pid in self.children():
                if select.select([timer], [], [], 0)[0]:
                    raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED")  # noqa: TRY301 -- Use the same fixed timer throughout the census.
                # WNOWAIT retains the native parent/child ownership that keeps this
                # numeric PID from being reused before its pidfd is acquired.
                result = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if result is not None:
                    return  # The outer owner reaps this already-terminal child.
                descriptors.append(os.pidfd_open(pid))
            require(bool(descriptors))
            ready, _, _ = select.select([timer, *descriptors], [], [])
            if timer in ready:
                raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED")  # noqa: TRY301 -- The original timer is never renewed.
        except BaseException as error:
            primary = error
            raise
        finally:
            failures: list[BaseException] = []
            for fd in descriptors:
                try:
                    os.close(fd)
                except BaseException as error:  # noqa: BLE001 -- Attempt every owned pidfd once.
                    failures.append(error)
            if failures:
                raise BaseExceptionGroup(
                    "SBOX_ROLE_PIDFD_RETIREMENT_UNCONFIRMED",
                    ([primary] if primary is not None else []) + failures,
                ) from None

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
            try:
                self._wait_retirement(timer)
            except BaseException as error:
                if failure is not None:
                    raise BaseExceptionGroup(
                        "SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED", [failure, error]
                    ) from None
                raise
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


def _role_oracle(work: Path, timer: int) -> None:  # noqa: PLR0915 -- One original oracle lifetime with bounded failure-only observation.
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

    def diagnostic(event: str, error: BaseException, wait_status: int | None) -> None:
        diagnostic_limit = 1024
        # Failure-only public metadata; never error text, arguments, locals or an admission.
        try:
            line = None
            trace = error.__traceback__
            for _ in range(64):
                if trace is None:
                    break
                if trace.tb_frame.f_code.co_filename == str(path):
                    line = trace.tb_lineno
                trace = trace.tb_next
            kind = type(error).__name__
            if kind not in {
                "AssertionError",
                "ControlError",
                "OSError",
                "TimeoutError",
                "RuntimeError",
                "TypeError",
                "ValueError",
                "EOFError",
                "CalledProcessError",
                "PermissionError",
                "FileNotFoundError",
                "ProcessLookupError",
                "ChildProcessError",
                "ImportError",
                "ModuleNotFoundError",
                "KeyError",
            }:
                kind = "UNRECORDED"
            number = error.errno if isinstance(error, OSError) else None
            record = {
                "event": event,
                "error_class": kind,
                "source": "tests/unit/deploy/test_safebox_role.py" if line is not None else None,
                "line": line,
                "errno": number if type(number) is int else None,
                "wait_status": wait_status,
            }
            raw = (
                "SBOX_ROLE_ORACLE_DIAGNOSTIC " + json.dumps(record, sort_keys=True) + "\n"
            ).encode("ascii")
            if len(raw) <= diagnostic_limit:
                os.write(2, raw)
        except BaseException:  # noqa: BLE001, S110 -- Observation failure must preserve the original operation failure.
            pass

    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            os.close(timer)
            namespace["_root_sbox_role"]()
            sys.stdout.flush()
            sys.stderr.flush()
            status = 0
        except BaseException as error:
            diagnostic("child_failure", error, None)
            raise
        finally:
            os._exit(status)
    wait_status = None
    try:
        wait_status = _wait(pid, timer)
        require(wait_status == 0)
    except BaseException as error:
        diagnostic("parent_failure", error, wait_status)
        raise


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


def _role_containment_timer() -> int:
    """The original single bounded native retirement allowance."""
    return _timer(2)


def _activation_storage_retire(
    retained: list[_OwnedPrefix], timer: int, *, descendants_retired: bool
) -> BaseException | None:
    """Metadata-only retirement, never a protected vault payload census/hash."""
    failure: BaseException | None = None
    module = None
    if retained and descendants_retired and timer >= 0:
        try:
            module = _role_gate_data()
        except BaseException as error:  # noqa: BLE001 -- Still close every independent held FD.
            failure = error
    for prefix in reversed(retained):
        try:
            if prefix.created:
                if module is None:
                    raise ControlError("CALIBRATION_STORAGE_RETIREMENT_UNCONFIRMED")  # noqa: TRY301 -- Refuse unretired descendants while still closing all independent held FDs.
                module.retire_fresh_prefix(prefix, sys.modules[__name__], timer, ROLE_UID)
            require(not prefix.created)
        except BaseException as error:  # noqa: BLE001 -- Uncertainty retains the name; later resources still retire.
            failure = failure or error
        finally:
            try:
                prefix.close()
            except BaseException as error:  # noqa: BLE001 -- Every independent FD is attempted once.
                failure = failure or error
    return failure


def _role_cleanup(  # noqa: C901, PLR0912 -- Original independent resources plus fixed DATA-window/calibration retirement.
    prefixes: _RolePrefixes | None,
    owner: _RoleChildren | None,
    descriptors: tuple[int, ...],
    layout: _OwnedPrefix | None = None,
    window: Any = None,  # noqa: ANN401 -- Existing dynamically loaded DATA-window owner.
    calibration_prefixes: list[_OwnedPrefix] | None = None,
) -> list[str]:
    cleanup = -1
    failure: BaseException | None = None
    descendants_retired = False
    removed: list[str] = []
    try:
        try:
            cleanup = _role_containment_timer()  # One timer shared across all owned retirement.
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
        if calibration_prefixes is not None:
            storage_failure = _activation_storage_retire(
                calibration_prefixes, cleanup, descendants_retired=descendants_retired
            )
            failure = failure or storage_failure
        if layout is not None:  # Still after owner.retire, under the same cleanup timer.
            failure = failure or _adv12_layout_cleanup(layout, owner, cleanup)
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


P6_CAPABILITY_MODE = 0o700


def run_p6_native_capabilities() -> dict[str, Any]:
    """Fixed native diagnostic inside the existing protected nonce and timer."""
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and socket.gethostname() == "trader-test")
    work = Path(__file__).resolve().parent.parent
    base = work.parent.parent
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(work == base / "source/work")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    details = base.lstat()
    require(stat.S_ISDIR(details.st_mode) and (details.st_uid, details.st_gid) == (0, 0))
    require(stat.S_IMODE(details.st_mode) == P6_CAPABILITY_MODE)
    require(
        _role_source_data(base / "payload/p6-capabilities-case.json")
        == b'{"case":"p6-native-capabilities"}'
    )
    timer = 3
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    _role_active(timer)
    path = work / "scripts/linux_p6_capabilities.py"
    source = _role_source_data(path)
    program = compile(source, str(path), "exec", dont_inherit=True)
    namespace = ModuleType("_governed_p6_native_capabilities")
    namespace.__file__ = str(path)
    exec(program, namespace.__dict__)  # noqa: S102 -- Exact captured fixed helper, compiled first.
    status = Path("/proc/self/status").read_bytes()
    rows = [
        line.partition(b":")[2].strip()
        for line in status.splitlines()
        if line.startswith(b"CapEff:")
    ]
    require(len(rows) == 1 and re.fullmatch(rb"[0-9a-fA-F]{1,16}", rows[0]))
    pid_ns = Path("/proc/self/ns/pid").stat()
    mount_ns = Path("/proc/self/ns/mnt").stat()
    signals = _RoleSignals()
    try:
        observations = namespace.run(sys.modules[__name__], timer, signals)
        require(not signals.interrupted)
    except BaseException as primary:
        signals.retiring = True
        try:
            signals.close()
        except BaseException as cleanup:  # noqa: BLE001 -- Both failures remain visible.
            raise BaseExceptionGroup(
                "P6 capability signal cleanup failed", [primary, cleanup]
            ) from None
        raise
    else:
        signals.retiring = True
        signals.close()
    require(_role_source_data(path) == source)
    _role_active(timer)
    return {
        "format": "linux-gate.root-control.p6-native-capabilities.v1",
        "case": "p6-native-capabilities",
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "machine": os.uname().machine,
        "python_version": ".".join(str(value) for value in sys.version_info[:3]),
        "pid_namespace": [pid_ns.st_dev, pid_ns.st_ino],
        "mount_namespace": [mount_ns.st_dev, mount_ns.st_ino],
        "cap_eff": rows[0].decode("ascii").lower(),
        "observations": observations,
    }


def _run_p6_native_engine(case: str) -> dict[str, Any]:  # noqa: PLR0915 -- One owned role lifecycle.
    """Run one closed engine purpose within the existing Root role lifetime."""
    require(case in {"p6-native-engine-prerequisite", "p6-native-image-build"})
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(os.getresgid() == (0, 0, 0) and os.uname().machine == "aarch64")
    require(sys.version_info[:3] == (3, 14, 8) and socket.gethostname() == "trader-test")
    work = Path(__file__).resolve().parent.parent
    base = work.parent.parent
    require(base.parent == Path("/scratch/linux-gate-installed-role"))
    require(work == base / "source/work")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", base.name))
    info = base.lstat()
    require(stat.S_ISDIR(info.st_mode) and (info.st_uid, info.st_gid) == (0, 0))
    require(stat.S_IMODE(info.st_mode) == P6_CAPABILITY_MODE)
    marker = "p6-image-case.json" if case == "p6-native-image-build" else "p6-engine-case.json"
    expected_marker = json.dumps({"case": case}, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    require(_role_source_data(base / "payload" / marker) == expected_marker)
    timer = 3
    require(str(Path("/proc/self/fd/3").readlink()) == "anon_inode:[timerfd]")
    paths: tuple[Path, ...] = (
        work / "scripts/linux_p6_capabilities.py",
        work / "scripts/linux_p6_engine_probe.py",
        work / "scripts/linux_p6_engine_artifacts.py",
    )
    if case == "p6-native-image-build":
        paths += (work / "scripts/linux_p6_image_subject.py",)
    sources = [_role_source_data(path) for path in paths]
    program = compile(sources[0], str(paths[0]), "exec", dont_inherit=True)
    namespace = ModuleType("_governed_p6_engine_owner")
    namespace.__file__ = str(paths[0])
    exec(program, namespace.__dict__)  # noqa: S102 -- Fixed protected source, compiled first.
    descriptors: list[int] = []
    signals = _RoleSignals()
    try:
        for name in ("docker-29.10.1.tgz", "buildx-v0.39.1.linux-arm64"):
            fd = os.open(base / "payload" / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            descriptors.append(fd)
            meta = os.fstat(fd)
            require(stat.S_ISREG(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0))
            require(meta.st_nlink == 1 and meta.st_mode & 0o022 == 0)
        observations = namespace.run_engine(
            sys.modules[__name__], timer, signals, descriptors[0], descriptors[1], case=case
        )
        require(not signals.interrupted)
        require([_role_source_data(path) for path in paths] == sources)
        _role_active(timer)
    finally:
        primary = sys.exception()
        signals.retiring = True
        failures: list[BaseException] = []
        try:
            signals.close()
        except BaseException as error:  # noqa: BLE001 -- Also retire all held public descriptors.
            failures.append(error)
        for fd in descriptors:
            try:
                os.close(fd)
            except BaseException as error:  # noqa: BLE001 -- Attempt every held descriptor once.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "P6 engine prerequisite cleanup", ([primary] if primary else []) + failures
            ) from None
    return {
        "format": "linux-gate.root-control." + case + ".v1",
        "case": case,
        "source_sha256": {
            path.name: hashlib.sha256(raw).hexdigest()
            for path, raw in zip(paths, sources, strict=True)
        },
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "machine": os.uname().machine,
        "python_version": ".".join(str(value) for value in sys.version_info[:3]),
        "observations": observations,
    }


def run_p6_native_engine_prerequisite() -> dict[str, Any]:
    """Fixed native prerequisite, preserving the original case."""
    return _run_p6_native_engine("p6-native-engine-prerequisite")


def run_p6_native_image_build() -> dict[str, Any]:
    """Fixed IMAGE build diagnostic; never an activation or phase verdict."""
    return _run_p6_native_engine("p6-native-image-build")


class _ActivationContext(NamedTuple):
    head: str
    run: str
    data: _OwnedPrefix
    runtime: _OwnedPrefix
    storage_context: dict[str, object]


def _activation_required_capabilities() -> None:
    rows = [
        line.partition(b":")[2].strip()
        for line in Path("/proc/self/status").read_bytes().splitlines()
        if line.startswith(b"CapEff:")
    ]
    require(len(rows) == 1 and re.fullmatch(rb"[0-9a-fA-F]{1,16}", rows[0]))
    actual = int(rows[0], 16)
    require(all(actual & (1 << bit) for bit in CALIBRATION_CAPABILITY_BITS))


def _activation_filesystem(descriptor: int, path: Path, timer: int) -> dict[str, object]:
    """Kernel filesystem metadata only; no directory entries or payload bytes."""
    info, filesystem = os.fstat(descriptor), os.fstatvfs(descriptor)
    reader = os.open("/proc/self/mountinfo", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        raw = bytearray()
        while len(raw) <= ROLE_MANIFEST_LIMIT:
            _role_active(timer)
            part = os.read(reader, min(65536, ROLE_MANIFEST_LIMIT + 1 - len(raw)))
            if not part:
                break
            raw.extend(part)
        require(len(raw) <= ROLE_MANIFEST_LIMIT)
    finally:
        os.close(reader)
    rows = []
    for line in raw.decode("utf-8").splitlines():
        fields = line.split()
        if len(fields) < MOUNTINFO_MIN_FIELDS or "-" not in fields:
            continue
        mount = Path(fields[4])
        if path == mount or mount in path.parents:
            rows.append((len(mount.parts), fields))
    require(rows)
    fields = max(rows, key=lambda item: item[0])[1]
    separator = fields.index("-")
    require(len(fields) > separator + 3)
    return {
        "dev": info.st_dev,
        "fsid": filesystem.f_fsid,
        "filesystem": fields[separator + 1],
        "backing_source": fields[separator + 2],
        "super_options": fields[separator + 3],
        "mount_id": fields[0],
        "mount_device": fields[2],
        "mount_options": fields[5],
        "statvfs_flags": filesystem.f_flag,
    }


def _activation_birth(parent: int, name: str, retained: list[_OwnedPrefix]) -> _OwnedPrefix:
    prefix = _OwnedPrefix(parent, name)
    retained.append(prefix)  # Retain allocation/creation failure before the next effect.
    prefix.create()
    os.fchmod(prefix.fd, 0o755)
    details = os.fstat(prefix.fd)
    prefix.root_attributes = details.st_mode, details.st_uid, details.st_gid
    prefix.check_root()
    return prefix


def _activation_storage(
    work: Path, timer: int, head: str, run: str, retained: list[_OwnedPrefix]
) -> _ActivationContext:
    """Birth only nonce-owned prefixes on the actual original DATA/runtime filesystems."""
    descriptors: list[int] = []
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        data = os.open("/data", flags)
        descriptors.append(data)
        runtime = os.open("/run", flags)
        descriptors.append(runtime)
        for descriptor in (data, runtime):
            original = os.fstat(descriptor)
            require((original.st_uid, original.st_gid) == (0, 0))
            require(not stat.S_IMODE(original.st_mode) & 0o022)
        scratch_path = work.parent.parent / "tmp"
        scratch = os.open(scratch_path, flags)
        descriptors.append(scratch)
        original_data = _activation_filesystem(data, Path("/data"), timer)
        original_runtime = _activation_filesystem(runtime, Path("/run"), timer)
        scratch_context = _activation_filesystem(scratch, scratch_path, timer)
        parent_records = ((data, Path("/data")), (runtime, Path("/run")), (scratch, scratch_path))
        for descriptor, parent_path in parent_records:
            held = os.fstat(descriptor)
            named = parent_path.lstat()
            require((held.st_dev, held.st_ino) == (named.st_dev, named.st_ino))
        same_fields = (
            "dev",
            "fsid",
            "filesystem",
            "backing_source",
            "super_options",
            "statvfs_flags",
        )
        scratch_matches = all(scratch_context[name] == original_data[name] for name in same_fields)
        token = run.rsplit("--role-", 1)[1]
        data_parent = scratch if scratch_matches else data
        data_path = scratch_path if scratch_matches else Path("/data")
        owned_data = _activation_birth(data_parent, ".p6-calibration-data-" + token, retained)
        owned_runtime = _activation_birth(runtime, ".p6-calibration-run-" + token, retained)
        measured_data = _activation_filesystem(owned_data.fd, data_path / owned_data.name, timer)
        measured_runtime = _activation_filesystem(
            owned_runtime.fd, Path("/run") / owned_runtime.name, timer
        )
        require(all(measured_data[name] == original_data[name] for name in same_fields))
        require(all(measured_runtime[name] == original_runtime[name] for name in same_fields))
        for descriptor, parent_path in parent_records:
            held = os.fstat(descriptor)
            named = parent_path.lstat()
            require((held.st_dev, held.st_ino) == (named.st_dev, named.st_ino))
        context: dict[str, object] = {
            "original_data": original_data,
            "owned_data": measured_data,
            "original_runtime": original_runtime,
            "owned_runtime": measured_runtime,
            "data_parent": "ROLE_TMP" if scratch_matches else "ORIGINAL_DATA",
            "data_identity": list(cast("tuple[int, int]", owned_data.identity)),
            "runtime_identity": list(cast("tuple[int, int]", owned_runtime.identity)),
            "matching_filesystem": True,
            "nvme_equivalence_claimed": False,
            "foreign_payload_accessed": False,
        }
        return _ActivationContext(head, run, owned_data, owned_runtime, context)
    finally:
        _role_close(tuple(descriptors))


def _activation_private_mounts(
    capabilities: ModuleType, context: _ActivationContext
) -> dict[str, object]:
    """Only this owned child hides DATA/runtime paths in its private mount namespace."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.unshare.argtypes, libc.unshare.restype = [ctypes.c_int], ctypes.c_int
    libc.mount.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_char_p,
    ]
    libc.mount.restype = ctypes.c_int
    before = Path("/proc/self/ns/mnt").stat()
    require(capabilities._unshare(libc, capabilities._CLONE_NEWNS) == {"status": "OK"})  # noqa: SLF001 -- Same captured native private primitives.
    capabilities._mount(  # noqa: SLF001 -- Same existing native mount error/capability handling.
        libc,
        None,
        b"/",
        None,
        capabilities._MS_REC | capabilities._MS_PRIVATE,  # noqa: SLF001 -- Original Linux namespace flags.
        None,
    )
    after = Path("/proc/self/ns/mnt").stat()
    require((before.st_dev, before.st_ino) != (after.st_dev, after.st_ino))
    context.data.check_root()
    context.runtime.check_root()
    bind = 4096  # Linux MS_BIND; the held source inode, never a caller path string.
    for prefix, target in ((context.data, b"/data"), (context.runtime, b"/run")):
        capabilities._mount(  # noqa: SLF001 -- Bind this held born inode in this private namespace only.
            libc, f"/proc/self/fd/{prefix.fd}".encode("ascii"), target, None, bind, None
        )
    Path("/data/sb").mkdir(mode=0o755)
    descriptor = os.open(
        "sb",
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=context.data.fd,
    )
    try:
        capabilities._mount(  # noqa: SLF001 -- Same captured native mount implementation.
            libc, f"/proc/self/fd/{descriptor}".encode("ascii"), b"/data/sb", None, bind, None
        )
    finally:
        os.close(descriptor)
    # The two IMAGE socket-volume parents are fixture-owned, never production
    # runtime-creation evidence. _serve_sbox creates its own absent sbox-local.
    for target_path in ("/data/sb/state", "/run/trader-sbox", "/run/trader-attest"):
        Path(target_path).mkdir(mode=0o700)
        Path(target_path).chmod(0o700)
        os.chown(target_path, ROLE_UID, ROLE_UID)
    Path("/data/sb/trust").mkdir(mode=0o700)
    Path("/data/sb/trust").chmod(0o700)
    return {
        "before": [before.st_dev, before.st_ino],
        "after": [after.st_dev, after.st_ino],
        "private_mounts": ["/data", "/data/sb", "/run"],
        "storage_context": context.storage_context,
        "tmp_filesystem_unchanged": True,
        "foreign_payload_accessed": False,
    }


class _ActivationModules(NamedTuple):
    image: ModuleType
    kernel: ModuleType
    release: ModuleType
    tls: ModuleType


def _activation_init_outcome(cycle: str, result: int) -> str:
    """Only direct original run_init results, never an IMAGE CLI refusal exit."""
    if cycle == "COLD" and result == 0:
        return "INIT"
    if cycle == "WARM" and result == CALIBRATION_FINALIZED_EXIT:
        return "FINALIZED_WARM"
    raise ControlError("CALIBRATION_INIT_OUTCOME_REFUSED")


def _activation_controller_retire(
    controller: Thread, deadline_ns: int, clock: Callable[[], int], *, attempted: bool
) -> list[BaseException]:
    errors: list[BaseException] = []
    if not attempted:
        return errors
    remaining = 0
    try:
        remaining = max(0, deadline_ns - clock())
    except BaseException as error:  # noqa: BLE001 -- Clock failure cannot skip the nonblocking join or independent owners.
        errors.append(error)
    try:
        controller.join(remaining / 1_000_000_000)
    except BaseException as error:  # noqa: BLE001 -- Includes the original Role cancellation/interruption; no renewed wait.
        errors.append(error)
    try:
        if controller.is_alive():
            errors.append(ControlError("CALIBRATION_CONTROLLER_NOT_RETIRED"))
    except BaseException as error:  # noqa: BLE001 -- Interrupted observation never means thread retirement.
        errors.append(error)
    return errors


def _activation_cycle(  # noqa: C901, PLR0915 -- One actual activation and joined explicit Root controller.
    modules: _ActivationModules,
    request: "release_types.CalibrationRequest",
    intake: "kernel_types.KeyPayload",
    cycle: str,
) -> dict[str, Any]:
    image, kernel, release, tls = modules
    head, run, boot = request.source_head, request.run_reference, request.boot_id
    request.require_current(kernel.NativeClock.mono_ns(), boot)
    require(cycle in {"COLD", "WARM"})
    init_label = "INIT" if cycle == "COLD" else "FINALIZED_WARM"
    observer = release.TimingObserver(
        head, run, run + ":" + cycle + ":activation-load", boot, CALIBRATION_RECORD_LIMIT
    )
    setup_observer = release.TimingObserver(
        head, run, run + ":" + cycle + ":setup-load", boot, CALIBRATION_RECORD_LIMIT
    )
    keys = kernel.KeyPayload.take_fifo(intake.pipe(uid=0))
    port = image.CalibrationKeyPort(keys, observer)
    stop = Event()
    completed: list[str] = []
    controller_errors: list[BaseException] = []
    setup_loads: list[dict[str, object]] = []
    lease = None

    def drive_explicit_setup() -> None:
        try:
            while not stop.is_set():
                port.changed.clear()
                now = kernel.NativeClock.mono_ns()
                request.require_current(now, boot)
                activation = port.activation
                if activation is not None:
                    address = Path("/run/sbox-local/root.sock")
                    setup_available = (
                        cycle == "COLD" and activation.setup_only and address.is_socket()
                    ) or (
                        cycle == "WARM"
                        and activation.confirmed
                        and activation.charter_state == "READY"
                    )
                    if not completed and setup_available:
                        result = image._sbox_init(("init",))  # noqa: SLF001 -- Direct original producer: refusals raise, only validated finalized metadata returns78.
                        completed.append(_activation_init_outcome(cycle, result))
                        before = list(os.getloadavg())
                        release._timing_call(  # noqa: SLF001 -- Same original optional observer around the actual TLS operation and its descriptor cleanup.
                            kernel,
                            activation.operation,
                            setup_observer,
                            "TLS_INIT",
                            lambda: tls.initialize(deadline_ns=request.deadline_ns),
                        )
                        setup_loads.append(
                            {
                                "operation": "TLS_INIT",
                                "before": before,
                                "after": list(os.getloadavg()),
                            }
                        )
                        completed.append("TLS")
                    if (
                        completed == [init_label, "TLS"]
                        and activation.confirmed
                        and activation.charter_state == "READY"
                    ):
                        before = list(os.getloadavg())
                        release.approval_key_init(
                            kernel,
                            image._sbox_live_role(kernel)(),  # noqa: SLF001 -- Original live role/child owner producer.
                            timing_observer=setup_observer,
                            calibration=request,
                        )
                        setup_loads.append(
                            {
                                "operation": "EXPORT_APPROVAL_INITIALIZE",
                                "before": before,
                                "after": list(os.getloadavg()),
                            }
                        )
                        completed.append("APPROVAL")
                        port.explicit_setup_completed.set()
                        return
                if port.finished.is_set():
                    return
                now = kernel.NativeClock.mono_ns()
                request.require_current(now, boot)
                port.changed.wait((request.deadline_ns - now) / 1_000_000_000)
        except BaseException as error:  # noqa: BLE001 -- The main owner joins and re-raises this exact controller failure.
            controller_errors.append(error)
            if not stop.is_set():
                try:
                    os.kill(os.getpid(), signal.SIGTERM)
                except BaseException as cancellation:  # noqa: BLE001 -- No unowned thread traceback or dropped signal debt.
                    controller_errors.append(cancellation)

    controller = Thread(target=drive_explicit_setup, name="p6-explicit-init-controller")
    port.controller = controller
    keys.retain_until_retired(port)
    try:
        image._prepare_role("sbox")  # noqa: SLF001 -- Actual original PENDING role producer.
        lease = image._role_live("sbox", borrower=port)  # noqa: SLF001 -- Actual same-owned LIVE role producer, retained through this actual controller.
        port.controller_start_attempted = True
        controller.start()
        require(image._serve_sbox(calibration=request, calibration_key_port=port) == 0)  # noqa: SLF001 -- Original activation entry, same retained key owner.
    finally:
        primary = sys.exception()
        stop.set()
        port.changed.set()
        cleanup_errors: list[BaseException] = []
        try:
            cleanup_errors.extend(
                _activation_controller_retire(
                    controller,
                    request.deadline_ns,
                    kernel.NativeClock.mono_ns,
                    attempted=port.controller_start_attempted,
                )
            )
        except BaseException as error:  # noqa: BLE001 -- Still attempt both independent guarded closes if teardown itself is interrupted.
            cleanup_errors.append(error)
        for close in (keys.close, *(() if lease is None else (lease.close,))):
            try:
                close()
            except BaseException as error:  # noqa: BLE001 -- Each independent original owner still gets retirement.
                cleanup_errors.append(error)
        errors = [error for error in (*controller_errors, *cleanup_errors) if error is not primary]
        if errors:
            if primary is not None:
                if primary.__cause__ is not None and all(
                    primary.__cause__ is not error for error in errors
                ):
                    errors.insert(0, primary.__cause__)
                raise primary from BaseExceptionGroup("calibration controller retirement", errors)
            raise BaseExceptionGroup("calibration controller retirement", errors)
    require(completed == [init_label, "TLS", "APPROVAL"])
    require(port.report is not None and port.capture_fault is None and not controller.is_alive())
    require(
        port.report["activation_resources_retired"] is True and port.report["keys_closed"] is True
    )
    return {
        "cycle": cycle,
        "activation": port.report,
        "setup_timing": setup_observer.public_report(),
        "setup_loads": setup_loads,
        "completed_operations": completed,
        "controller_retired": True,
    }


def _activation_calibration_child(
    timer: int,
    path: Path,
    identity: tuple[int, int],
    context: _ActivationContext,
    capabilities: ModuleType,
) -> dict[str, Any]:
    require(os.getresuid() == (0,) * 3 and os.getresgid() == (0,) * 3)
    require(os.uname().machine == "aarch64" and socket.gethostname() == "trader-test")
    require(sys.version_info[:3] == (3, 14, 8))
    head, run = context.head, context.run
    require(path.name == "tmp" and path.parent.name == run)
    require(path.parent.parent == Path("/scratch/linux-gate-installed-role"))
    held = path.lstat()
    require(stat.S_ISDIR(held.st_mode) and stat.S_IMODE(held.st_mode) == CALIBRATION_STAGE_MODE)
    require((held.st_dev, held.st_ino) == identity and (held.st_uid, held.st_gid) == (0, 0))
    _role_active(timer)
    mounts = _activation_private_mounts(capabilities, context)
    work = path.parent / "source/work"
    image_path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    image = _role_native_module(image_path, "_governed_calibration_image")
    kernel = image.load_kernel()
    release = image._image_module(image.LIB / "sbox_release.py", "_trader_sbox_release")  # noqa: SLF001 -- Original exact IMAGE module loader, not a replacement owner.
    tls = image._image_module(image.LIB / "sbox_tls_control.py", "_governed_calibration_tls")  # noqa: SLF001 -- Same actual TLS producer.
    began = kernel.NativeClock.mono_ns()
    remaining, interval = os.timerfd_gettime_ns(timer)
    require(remaining > 0 and interval == 0)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    request = release.CalibrationRequest(head, run, boot, began, began + remaining)
    vector = json.loads(_role_source_data(work / "tests/fixtures/vault/linux_vault_v1.json"))
    intake = kernel.KeyPayload(
        bytearray(("current=" + vector["tvk1"]["text"] + "\nnext=\n").encode("ascii"))
    )
    del vector
    try:
        modules = _ActivationModules(image, kernel, release, tls)
        cycles = [_activation_cycle(modules, request, intake, cycle) for cycle in ("COLD", "WARM")]
    finally:
        intake.close()
    require(cycles[0]["activation"]["ended_ns"] <= cycles[1]["activation"]["started_ns"])
    return {
        "format": "trader.sbox.activation-calibration.v1",
        "cycles": cycles,
        "namespace": mounts,
        "namespace_cleanup": "PENDING_OWNED_DESCENDANT_RETIREMENT",
        "production_timing_accepted": False,
        "key_intake_closed": True,
    }


def _role_native_module(path: Path, name: str) -> ModuleType:
    raw = _role_source_data(path)
    module = ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)  # noqa: S102 -- Fixed captured owned IMAGE source only.
    return module


def _activation_calibration_oracle(
    work: Path, timer: int, signals: _RoleSignals, context: _ActivationContext
) -> dict[str, Any]:
    path = work / "scripts/linux_p6_capabilities.py"
    capabilities = _role_native_module(path, "_governed_activation_capabilities")
    stage = work.parent.parent / "tmp"
    info = stage.lstat()
    value: dict[str, Any] = capabilities._run_owned(  # noqa: SLF001 -- Same fork/pipe/pidfd/subreaper lifetime.
        sys.modules[__name__],
        timer,
        signals,
        stage,
        (info.st_dev, info.st_ino),
        activation_context=context,
    )
    return value


def run_installed_role(  # noqa: C901, PLR0912, PLR0915 -- One admitted resource lifecycle with distinct fixed purposes.
    *,
    metadata: bool = False,
    adv12: bool = False,
    gate_read: bool = False,
    gate_write: bool = False,
    calibration: bool = False,
    app_python: Path | None = None,
) -> dict[str, Any]:
    """Governed installed ARM maintenance component; activation/final IMAGE stay OPEN."""
    require(sum((metadata, adv12, gate_read, gate_write, calibration)) <= 1)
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
    if calibration:
        require(socket.gethostname() == "trader-test")
        _activation_required_capabilities()
    gate_subject = gate_read or gate_write
    if gate_subject and (app_python is None or not app_python.is_absolute()):
        raise ControlError("SBOX_GATE_APP_INTERPRETER_REQUIRED")
    gate_facts: dict[str, Any] = {}
    window: Any = None
    directory = payload = -1
    prefixes: _RolePrefixes | None = None
    owner: _RoleChildren | None = None
    layout: _OwnedPrefix | None = None
    calibration_prefixes: list[_OwnedPrefix] = []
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
        if adv12:
            _role_uid_preabsence(ADV12_UIDS)
        elif calibration:
            _role_uid_preabsence(frozenset({ROLE_UID, 1012}))
        else:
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
        elif calibration:
            context = _activation_storage(
                work, timer, document["head"], base.name, calibration_prefixes
            )
            _role_write(
                directory,
                "activation-storage.json",
                json.dumps(context.storage_context, sort_keys=True, separators=(",", ":")).encode(
                    "ascii"
                ),
                0o444,
                timer,
            )
            receipt = _activation_calibration_oracle(work, timer, signals, context)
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
                    removed = _role_cleanup(prefixes, owner, (payload, directory), layout, window)
                except BaseException as cleanup_error:
                    if primary is not None:
                        primary.add_note("SBOX_GATE_RETIREMENT_UNCONFIRMED")
                        raise primary from cleanup_error
                    raise
            else:
                removed = _role_cleanup(
                    prefixes,
                    owner,
                    (payload, directory),
                    layout,
                    calibration_prefixes=calibration_prefixes if calibration else None,
                )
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
    if gate_subject:
        require(window is not None)
        report.update(
            format=GATE_WRITE_FORMAT if gate_write else GATE_READ_FORMAT,
            case=GATE_WRITE_CASE if gate_write else GATE_READ_CASE,
            **({"gate_write": gate_facts} if gate_write else {"gate_read": gate_facts}),
            data_window=window.report(),
        )
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            report.pop(name)
    if calibration:
        require(
            len(calibration_prefixes) == CALIBRATION_PREFIX_COUNT
            and all(not value.created for value in calibration_prefixes)
        )
        report.update(
            format=CALIBRATION_FORMAT,
            case=CALIBRATION_CASE,
            calibration=receipt,
            calibration_storage_retired=True,
        )
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            report.pop(name)
    return report


def run_p6_native_activation_calibration() -> dict[str, Any]:
    """One closed test-only operation through the original installed Root role."""
    return run_installed_role(calibration=True)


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
RELEASE_CORE_PREFIXES = ("/run/trader-core", "/data/state")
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

    def __init__(
        self, parent: int, name: str, purpose: str, *, approved_vendor: bool = False
    ) -> None:
        super().__init__(parent, name)
        self.purpose = purpose
        self.artifacts: dict[str, tuple[int, str]] = {}
        if approved_vendor and purpose == "releases":
            self.artifacts["cli-intake/claude_cli/2.1.292/bundle.tar.gz"] = (
                BRAIN_APPROVED_BUNDLE_BYTES,
                BRAIN_APPROVED_BUNDLE_SHA256,
            )
        elif approved_vendor and name == "bin":
            self.artifacts["claude_cli/2.1.292/bin/claude"] = (
                BRAIN_APPROVED_ARTIFACT_BYTES,
                BRAIN_APPROVED_ARTIFACT_SHA256,
            )

    def admit(self, relative: str, content: bytes, *, bundle: bool = False) -> None:
        if self.purpose == "build":
            allowed = (
                relative == "spot/bundle.tar"
                if bundle
                else (
                    re.fullmatch(
                        r"(?:spot/(?:runtime-wheels|backend-wheels|project-wheel)|core/packages)/[^/]+\.whl",
                        relative,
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

    def __init__(self, nonce: str, *, case: str = RELEASE_CASE) -> None:
        require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None)
        require(case in {RELEASE_CASE, BRAIN_CLI_CASE, BRAIN_APPROVED_CASE})
        self.case = case
        self.build = "/scratch/" + case + "-" + nonce
        self.names = (
            *RELEASE_PREFIXES,
            *(RELEASE_CORE_PREFIXES if case == RELEASE_CASE else ()),
            *(("/data/bin",) if case in {BRAIN_CLI_CASE, BRAIN_APPROVED_CASE} else ()),
            self.build,
        )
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
                self.prefixes[raw] = _ReleasePrefix(
                    parent.fd, path.name, purpose, approved_vendor=case == BRAIN_APPROVED_CASE
                )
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
            uid, gid, mode = (
                (1003, 1004, 0o755 if self.case in {BRAIN_CLI_CASE, BRAIN_APPROVED_CASE} else 0o750)
                if raw == "/data/releases"
                else (0, 0, 0o755)
            )
            if raw == "/run/trader-vps":
                uid, gid, mode = 0, 1004, 0o750
            elif raw == "/run/trader-core":
                uid, gid, mode = 1001, 1004, 0o750
            elif raw == "/data/state":
                uid, gid, mode = 1001, 1001, 0o700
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


def _release_payload(raw: bytes, *, case: str = RELEASE_CASE) -> dict[str, Any]:
    require(case in {RELEASE_CASE, BRAIN_CLI_CASE, BRAIN_APPROVED_CASE, B6_CASE, B6_TTL_CASE})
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
    require(body["format"] == "linux-gate.release-native-payload.v1" and body["case"] == case)
    require(_role_hex(body["head"], 40) and _role_hex(body["source_archive_sha256"]))
    pins = body["source_files"]
    require(type(pins) is dict and 0 < len(pins) <= ROLE_FILE_COUNT_LIMIT)
    require(all(_role_source_name(name) and _role_hex(pin) for name, pin in pins.items()))
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode("ascii")
    require(body["source_sha256"] == hashlib.sha256(canonical).hexdigest())
    expected = {"release-inputs.json"}
    if case in {B6_CASE, B6_TTL_CASE}:
        expected.update(B6_WHEELS)
    if case == BRAIN_APPROVED_CASE:
        expected.add(BRAIN_APPROVED_BUNDLE_NAME)
    require(type(body["artifacts"]) is dict and set(body["artifacts"]) == expected)
    for name, row in body["artifacts"].items():
        require(type(row) is dict and set(row) == {"sha256", "size"} and _role_hex(row["sha256"]))
        if case in {B6_CASE, B6_TTL_CASE} and name in B6_WHEELS:
            require(row["sha256"] == B6_WHEELS[name])
            require(type(row["size"]) is int and 0 < row["size"] <= 32 * 1024 * 1024)
        elif name == BRAIN_APPROVED_BUNDLE_NAME:
            require(
                row == {"sha256": BRAIN_APPROVED_BUNDLE_SHA256, "size": BRAIN_APPROVED_BUNDLE_BYTES}
            )
        else:
            require(type(row["size"]) is int and 0 < row["size"] <= ROLE_MANIFEST_LIMIT)
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    require(encoded == raw)
    return cast("dict[str, Any]", body)


def _release_recipe(
    raw: bytes, document: dict[str, Any], gate: ModuleType, *, case: str = RELEASE_CASE
) -> dict[str, Any]:
    require(case in {RELEASE_CASE, BRAIN_CLI_CASE, BRAIN_APPROVED_CASE, B6_CASE, B6_TTL_CASE})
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
    require(body["format"] == "linux-gate.release-native-inputs.v1" and body["case"] == case)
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
    require(
        purpose
        in {
            "build",
            "observe",
            "release-core",
            "brain-attestd",
            "brain-runner",
            "brain-core-cancel",
        }
    )
    uid, gid = {
        "build": (1000, 1000),
        "observe": (1003, 1004),
        "release-core": (1001, 1001),
        "brain-attestd": (1120, 1120),
        "brain-runner": (1131, 1131),
        "brain-core-cancel": (1001, 1001),
    }[purpose]
    groups = [1110] if purpose.startswith("brain-") else [1004] if purpose == "release-core" else []
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):
        require(libc.prctl(24, capability, 0, 0, 0) == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    os.setgroups(groups)
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    require(os.getresuid() == (uid, uid, uid) and os.getresgid() == (gid, gid, gid))
    require(os.getgroups() == groups)


def _release_native_child(pid: int, descriptor: int, purpose: str) -> dict[str, Any]:
    uid, gid = {
        "build": (1000, 1000),
        "observe": (1003, 1004),
        "release-core": (1001, 1001),
        "brain-attestd": (1120, 1120),
        "brain-runner": (1131, 1131),
        "brain-core-cancel": (1001, 1001),
    }[purpose]
    groups = [1110] if purpose.startswith("brain-") else [1004] if purpose == "release-core" else []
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
        require([int(x) for x in fields["Groups"].split()] == groups)
        require(fields["NoNewPrivs"].strip() == "1")
        caps = {
            name: int(fields[name], 16)
            for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        }
        require(not any(caps.values()))
        require(_RoleChildren._record(proc, pid) == (parent, birth))  # noqa: SLF001
        require(not select.select([descriptor], [], [], 0)[0])
        if purpose.startswith("brain-"):
            require(os.getpgid(pid) == pid and os.getsid(pid) == pid)
        return {
            "pid": pid,
            "start_ticks": birth,
            "uid": [uid] * PROC_UID_FIELDS,
            "gid": [gid] * PROC_UID_FIELDS,
            "groups": groups,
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


def _release_close_preserving(descriptors: tuple[int, ...], primary: BaseException | None) -> None:
    try:
        _role_close(descriptors)
    except BaseException as close_error:
        if primary is not None:
            raise BaseExceptionGroup(
                "RELEASE_NATIVE_FD_RETIREMENT_UNCONFIRMED", [primary, close_error]
            ) from None
        raise


def _release_finish_core_packages(parent: int, packages: int) -> None:
    """Publish this freshly populated directory through its held, checked descriptor."""
    before = os.fstat(packages)
    named = os.stat("packages", dir_fd=parent, follow_symlinks=False)
    require(stat.S_ISDIR(before.st_mode))
    require((before.st_uid, before.st_gid) == (os.geteuid(), os.getegid()))
    require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(named))
    os.fchmod(packages, 0o755)
    after = os.fstat(packages)
    named = os.stat("packages", dir_fd=parent, follow_symlinks=False)
    require((after.st_dev, after.st_ino) == (before.st_dev, before.st_ino))
    require(
        (after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode))
        == (os.geteuid(), os.getegid(), 0o755)
    )
    require(_OwnedPrefix.identity_of(after) == _OwnedPrefix.identity_of(named))


def _release_prepare_core(
    trees: _ReleaseTrees, source: dict[str, bytes], packed: bytes, native: ModuleType, timer: int
) -> Path:
    """Place only the qualified bundle's public wheels in the new Core-owned test tree."""
    manifest = native.rm.validate_bundle(packed)
    files, _mtimes = native.rm._tar_files(packed)  # noqa: SLF001 -- Same validated bundle parser.
    build = trees.prefixes[trees.build]
    trees.check_parents()
    os.mkdir("core", mode=0o700, dir_fd=build.fd)
    os.chown("core", 1001, 1001, dir_fd=build.fd, follow_symlinks=False)
    core = os.open(
        "core", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=build.fd
    )
    packages = -1
    try:
        meta = os.fstat(core)
        require((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (1001, 1001, 0o700))
        os.mkdir("packages", mode=0o755, dir_fd=core)
        packages = os.open(
            "packages", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=core
        )
        for artifact in (manifest.project, *manifest.wheels):
            data = files[artifact.name]
            require(hashlib.sha256(data).hexdigest() == artifact.sha256)
            _role_write(packages, artifact.name, data, 0o444, timer)
            build.admit("core/packages/" + artifact.name, data)
        lock = files[manifest.lock.name]
        require(hashlib.sha256(lock).hexdigest() == manifest.lock.sha256)
        line = (
            manifest.spec.project_name
            + "=="
            + manifest.spec.version
            + " --hash=sha256:"
            + manifest.project.sha256
            + "\n"
        ).encode("ascii")
        _role_write(
            core,
            "install.requirements",
            lock + (b"" if lock.endswith(b"\n") else b"\n") + line,
            0o444,
            timer,
        )
        _role_write(
            core,
            "bootstrap.example.toml",
            source["deploy/router/bootstrap.example.toml"],
            0o444,
            timer,
        )
        _release_finish_core_packages(core, packages)
        require(
            _OwnedPrefix.identity_of(os.fstat(core))
            == _OwnedPrefix.identity_of(os.stat("core", dir_fd=build.fd, follow_symlinks=False))
        )
        trees.check_parents()
        return Path(trees.build) / "core"
    finally:
        _release_close_preserving((packages, core), sys.exception())


_RELEASE_CORE_PROGRAM = r"""
import asyncio
import json
import os
import sys
import threading
from pathlib import Path

from trader.config.settings import load_settings
from trader.store import core_database_settings, market_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.admin_reads import SchemaReads
from trader.sys.service.app import _journal_timeout_ms
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CoreServer
from trader_domain.clock import SystemClock


async def command(fd):
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    def ready():
        if not future.done():
            future.set_result(os.read(fd, 1))
    loop.add_reader(fd, ready)
    try:
        return await future
    finally:
        loop.remove_reader(fd)


def emit(fd, value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
    if os.write(fd, data) != len(data):
        raise RuntimeError("CORE_WITNESS_PIPE_WRITE")


async def main():
    control, report = int(sys.argv[1]), int(sys.argv[2])
    settings = load_settings(Path(sys.argv[3]), ())
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=_journal_timeout_ms(settings))
    safety = schemas = server = None
    held, release = threading.Event(), threading.Event()
    thread = None
    failures = []
    try:
        core = store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        market = store.open_market_schema(
            market_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        (settings.bootstrap.data_path() / "emergency").mkdir(mode=0o700)
        safety = SafetyRuntime.provision_fresh(
            settings, store, settings.bootstrap.data_path() / "emergency"
        )
        authority = safety.control.authority
        schemas = SchemaReads(store)
        api = compose_admin(store, authority=authority, schemas=schemas)
        def unused_health():
            raise RuntimeError("RELEASE_CORE_HEALTH_NOT_IN_SCOPE")
        server = CoreServer(
            None, unused_health, path=Path("/run/trader-core/core.sock"), socket_gid=1004, admin=api
        )
        def hold_original_authority():
            with authority._lifetime_lock:
                held.set()
                release.wait()
        thread = threading.Thread(target=hold_original_authority)
        thread.start()
        held.wait()
        await server.start()
        emit(report, {"core.db": core.version, "market.db": market.version})
        if await command(control) != b"U":
            raise RuntimeError("CORE_WITNESS_COMMAND")
        release.set()
        thread.join()
        thread = None
        emit(report, {"authority_lock_released": True})
        if await command(control) != b"Q":
            raise RuntimeError("CORE_WITNESS_COMMAND")
    finally:
        primary = sys.exception()
        release.set()
        if thread is not None:
            thread.join()
        for operation in (
            server.close if server is not None else None,
            schemas.reap if schemas is not None else None,
        ):
            if operation is not None:
                try:
                    await operation()
                except BaseException as error:
                    failures.append(error)
        for resource in (safety, store):
            if resource is not None:
                try:
                    resource.close()
                except BaseException as error:
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "CORE_WITNESS_RETIREMENT_UNCONFIRMED",
                ([primary] if primary is not None else []) + failures,
            )


asyncio.run(main())
"""


def _release_core_start(
    core: Path, timer: int
) -> tuple[int, int, int, int, dict[str, Any], dict[str, int]]:
    """Run the installed project in the original UID 1001, with held role ownership."""
    compile(_RELEASE_CORE_PROGRAM, "<release-core-owned>", "exec", dont_inherit=True)
    ready_reader = ready_writer = go_reader = go_writer = -1
    report_reader = report_writer = command_reader = command_writer = descriptor = -1
    try:
        ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC)
        go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
        report_reader, report_writer = os.pipe2(os.O_CLOEXEC)
        command_reader, command_writer = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                keep = {ready_writer, go_reader, report_writer, command_reader}
                for path in Path("/proc/self/fd").iterdir():
                    fd = int(path.name)
                    if fd >= RELEASE_FIRST_NONSTDIO_FD and fd not in keep:
                        with suppress(OSError):
                            os.close(fd)
                os.setsid()
                _release_drop("release-core")
                require(os.write(ready_writer, b"R") == 1 and os.read(go_reader, 1) == b"G")
                _role_close((ready_writer, go_reader))
                for path, flags in (
                    (core, os.R_OK | os.W_OK | os.X_OK),
                    (core / "packages", os.R_OK | os.X_OK),
                    (core / "install.requirements", os.R_OK),
                    (core / "bootstrap.example.toml", os.R_OK),
                    (Path("/data/state"), os.R_OK | os.W_OK | os.X_OK),
                    (Path("/run/trader-core"), os.R_OK | os.W_OK | os.X_OK),
                ):
                    require(os.access(path, flags))
                _release_build_command(
                    (sys.executable, "-I", "-B", "-m", "venv", "--copies", str(core / "venv")), core
                )
                python = str(core / "venv/bin/python")
                _release_build_command(
                    (
                        python,
                        "-I",
                        "-B",
                        "-m",
                        "pip",
                        "--isolated",
                        "--disable-pip-version-check",
                        "install",
                        "--no-index",
                        "--only-binary=:all:",
                        "--require-hashes",
                        "--no-deps",
                        "--no-cache-dir",
                        "--find-links",
                        str(core / "packages"),
                        "-r",
                        str(core / "install.requirements"),
                    ),
                    core,
                )
                os.set_inheritable(command_reader, True)  # noqa: FBT003 -- Fixed child pipe.
                os.set_inheritable(report_writer, True)  # noqa: FBT003 -- Fixed child pipe.
                os.execve(  # noqa: S606 -- Fixed owned interpreter and source-qualified wheels.
                    python,
                    (
                        python,
                        "-I",
                        "-B",
                        "-c",
                        _RELEASE_CORE_PROGRAM,
                        str(command_reader),
                        str(report_writer),
                        str(core / "bootstrap.example.toml"),
                    ),
                    {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(core), "LANG": "C.UTF-8"},
                )
            finally:
                os._exit(1)
        descriptor = os.pidfd_open(pid, 0)
        ready = select.select([ready_reader, descriptor, timer], [], [], None)[0]
        _role_active(timer)
        require(ready_reader in ready and os.read(ready_reader, 1) == b"R")
        witness = _release_native_child(pid, descriptor, "release-core")
        require(os.write(go_writer, b"G") == 1)
        facts = _release_core_report(report_reader, descriptor, timer)
        require(set(facts) == {"core.db", "market.db"})
        require(all(type(value) is int and value > 0 for value in facts.values()))
        require(_release_native_child(pid, descriptor, "release-core") == witness)
        result = pid, descriptor, command_writer, report_reader, witness, facts
        descriptor = command_writer = report_reader = -1
        return result
    finally:
        _release_close_preserving(
            (
                ready_reader,
                ready_writer,
                go_reader,
                go_writer,
                report_reader,
                report_writer,
                command_reader,
                command_writer,
                descriptor,
            ),
            sys.exception(),
        )


def _release_core_report(reader: int, descriptor: int, timer: int) -> dict[str, Any]:
    ready = select.select([reader, descriptor, timer], [], [], None)[0]
    _role_active(timer)
    require(reader in ready and descriptor not in ready)
    body = os.read(reader, METADATA_RECEIPT_LIMIT + 1)
    require(0 < len(body) <= METADATA_RECEIPT_LIMIT and body.endswith(b"\n"))
    result = json.loads(body, object_pairs_hook=_role_pairs)
    require(type(result) is dict)
    return cast("dict[str, Any]", result)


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
    native: ModuleType, digest: str, ready: int, proceed: int, report: int, expected: str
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
        if expected == "NATIVE_FACTS_OBSERVED":
            require(type(observed) is native.PlatformFacts and observed.bundle_sha256 == digest)
            require(type(observed.live_authorized) is bool)
            schemas = dict(observed.schemas)
            live = observed.live_authorized
        else:
            require(expected in {"SCHEMA_EXPORTS_UNAVAILABLE", "ROOT_OBSERVATION_UNAVAILABLE"})
            require(type(observed) is native.NativeFactsUnavailable)
            require(observed.bundle_sha256 == digest and observed.reason == expected)
            require(port.last_reason == expected)
            schemas, live = None, None
        encoded = json.dumps(
            {
                "bundle_sha256": digest,
                "reason": expected,
                "schemas": schemas,
                "platform_facts_constructed": schemas is not None,
                **({"live_authorized": live} if schemas is not None else {}),
            }
        ).encode("ascii")
        require(os.write(report, encoded) == len(encoded))
    finally:
        directory.close()
        os.close(report)


def _release_consumer_start(
    native: ModuleType, digest: str, timer: int, expected: str
) -> tuple[int, int, int, dict[str, Any]]:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC)
    go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
    descriptor = -1
    try:
        pid = os.fork()
        if pid == 0:
            try:
                _release_consumer_child(native, digest, ready_writer, go_reader, writer, expected)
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
    expected: str = "SCHEMA_EXPORTS_UNAVAILABLE",
    versions: dict[str, int] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    pid, descriptor, reader, witness = _release_consumer_start(native, digest, timer, expected)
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
        positive = expected == "NATIVE_FACTS_OBSERVED"
        require(
            consumer
            == {
                "bundle_sha256": digest,
                "reason": expected,
                "schemas": versions if positive else None,
                "platform_facts_constructed": positive,
                **({"live_authorized": False} if positive else {}),
            }
        )
        require(image_run is not None and image_run.reaped and image_run.wait_status == 0)
        require(image_run.uids == (0, 0, 0, 0) and image_run.eof and not image_run.failed)
        require(supervisor._release_run is None)  # noqa: SLF001
        reply_data = supervisor._release_result  # noqa: SLF001
        require(type(reply_data) is dict)
        reply = cast("dict[str, Any]", reply_data)
        require(reply["state"] == ("PASS" if positive else "HOLD"))
        require(reply["reason"] == expected and reply["bundle_sha256"] == digest)
        require(reply["observation"]["schemas"] == (versions if positive else None))
        require(reply["observation"]["live_authorized"] is (False if positive else None))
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
    packed: bytes, trees: _ReleaseTrees, timer: int, core: Path
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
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
        absent = _release_poll_observe(supervisor, native, digest, trees, timer)
        pid, descriptor, command, report, owner, versions = _release_core_start(core, timer)
        try:
            unavailable = _release_poll_observe(
                supervisor, native, digest, trees, timer, "ROOT_OBSERVATION_UNAVAILABLE"
            )
            require(_release_native_child(pid, descriptor, "release-core") == owner)
            require(os.write(command, b"U") == 1)
            require(
                _release_core_report(report, descriptor, timer) == {"authority_lock_released": True}
            )
            positive = _release_poll_observe(
                supervisor, native, digest, trees, timer, "NATIVE_FACTS_OBSERVED", versions
            )
            require(_release_native_child(pid, descriptor, "release-core") == owner)
            require(os.write(command, b"Q") == 1)
            require(_wait(pid, timer) == 0)
            require(os.read(report, 1) == b"")
            owner["wait_status"] = 0
            witness = {
                "core_child": owner,
                "schema_versions": versions,
                "unavailable_reply": unavailable[0],
                "unavailable_consumer": unavailable[1],
                "unavailable_image": unavailable[2],
                "positive_reply": positive[0],
                "positive_consumer": positive[1],
                "positive_image": positive[2],
                "positive_platform_facts_constructed": True,
            }
        finally:
            _release_close_preserving((descriptor, command, report), sys.exception())
        return *absent, witness
    finally:
        primary = sys.exception()
        errors: list[BaseException] = []
        for resource in (supervisor, keys, control, directory):
            if resource is not None:
                try:
                    resource.close()
                except BaseException as error:  # noqa: BLE001 -- Every original owner closes independently, including interruption.
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup(
                "RELEASE_NATIVE_OBSERVE_CLEANUP_UNCONFIRMED",
                ([primary] if primary is not None else []) + errors,
            )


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
    """Observe absent and real same-lifetime Core; never activate the candidate."""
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
        _role_uid_preabsence(frozenset({1001}))
        trees = _ReleaseTrees(base.name[-32:])
        trees.create(timer, directory)
        build_witness = _release_build_start(work, base, trees, raw, timer)
        artifacts = _release_copy_artifacts(trees, directory, timer, source, modules[0])
        context, packed = _release_qualify(modules, source, recipe, artifacts)
        _release_register_build(trees, artifacts)
        _release_install_context(trees, source, context, timer)
        _image, _kernel, native = _release_image()
        core = _release_prepare_core(trees, source, packed, native, timer)
        reply, consumer_witness, image_witness, core_witness = _release_observe(
            packed, trees, timer, core
        )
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
        "core_observations": core_witness,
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
    if sys.argv[1:] == ["--release-native-build"]:
        return _release_native_build()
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


def run_cli_install() -> dict[str, Any]:
    """Fixed source-bound test-only installer case; no Root pytest entry point."""
    path = Path(__file__).absolute().with_name("linux_cli_install_control.py")
    require(path.parent.parent == Path.cwd() / "work")
    _role_source_data(path)
    spec = importlib.util.spec_from_file_location("_closed_cli_install_control", path)
    if spec is None or spec.loader is None:
        raise ControlError("SI9_ROOT_CONTROL_REFUSED")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast("dict[str, Any]", module.run())


BRAIN_CLI_CASE = "brain-cli-installed"
BRAIN_CLI_FORMAT = "linux-gate.root-control.brain-cli-installed.v1"
BRAIN_APPROVED_CASE = "brain-cli-approved-installed"
BRAIN_APPROVED_FORMAT = "linux-gate.root-control.brain-cli-approved-installed.v1"
BRAIN_APPROVED_BUNDLE_NAME = "claude-cli-2.1.292-approved.tar.gz"
BRAIN_APPROVED_BUNDLE_BYTES = 110_318_926
BRAIN_APPROVED_BUNDLE_SHA256 = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
BRAIN_APPROVED_TAR_BYTES = 250_808_320
BRAIN_APPROVED_TAR_SHA256 = "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
BRAIN_APPROVED_ARTIFACT_BYTES = 250_798_072
BRAIN_APPROVED_BINARY_MODE = 0o555
BRAIN_APPROVED_ARTIFACT_SHA256 = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
BRAIN_APPROVED_TREE_SHA256 = "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
BRAIN_CLI_LIBRARY_MODES = {
    "supervisor.py": 0o644,
    "supervisor_image.py": 0o644,
    "trader_release.py": 0o644,
    "release_manifest.py": 0o644,
    "brain_cli_install.py": 0o644,
    "brain_root_policy.py": 0o644,
    "brain_spawn_helper.py": 0o644,
    "brain_account_homes.py": 0o555,
}


class _BrainCliWallClock(Protocol):
    def wall_ns(self) -> int: ...


def _brain_cli_resources(clock: _BrainCliWallClock | None) -> dict[str, Any]:
    """Optional public metadata at this actual native boundary; never admission."""
    from datetime import UTC, datetime  # noqa: PLC0415 -- Diagnostic observation only.

    result: dict[str, Any] = {
        "utc_before": None,
        "loadavg": None,
        "mem_available_kib": None,
        "error_kind": None,
    }
    try:
        if clock is not None:
            result["utc_before"] = datetime.fromtimestamp(
                clock.wall_ns() / 1_000_000_000, UTC
            ).isoformat()
        result["loadavg"] = Path("/proc/loadavg").read_text(encoding="ascii").strip()
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                result["mem_available_kib"] = int(line.split()[1])
                break
        result["utc_after"] = (
            None
            if clock is None
            else datetime.fromtimestamp(clock.wall_ns() / 1_000_000_000, UTC).isoformat()
        )
    except (OSError, ValueError, OverflowError) as error:
        result["error_kind"] = type(error).__name__
        result["utc_after"] = None
    return result


def _brain_cli_installer_data(original: bytes, report: dict[str, Any], digest: str) -> bytes:
    """Derive one explicitly synthetic test approval value, never product authority."""
    parsed = ast.parse(original)
    rows = [
        node
        for node in parsed.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_APPROVED"
    ]
    require(len(rows) == 1 and rows[0].value is not None)
    value = cast("ast.expr", rows[0].value)
    text = original.decode("utf-8")
    lines = text.splitlines(keepends=True)
    start = sum(len(line) for line in lines[: value.lineno - 1]) + value.col_offset
    end = sum(len(line) for line in lines[: cast("int", value.end_lineno) - 1]) + cast(
        "int", value.end_col_offset
    )
    replacement = (
        "MappingProxyType({('claude_cli', '2.1.292'): ApprovedBundle("
        "artifact_member='artifact/claude_linux_arm64',binary_name='claude',"
        f"artifact_bytes=128,artifact_sha256={digest!r},tar_bytes={report['tar_bytes']!r},"
        f"tar_sha256={report['tar_sha256']!r},installed_tree_sha256={report['candidate_installed_tree_sha256']!r})}})"
    )
    derived = (text[:start] + replacement + text[end:]).encode("utf-8")
    ast.parse(derived)
    return derived


def _brain_cli_fixture(
    gate: ModuleType, source: dict[str, bytes], trees: _ReleaseTrees, timer: int
) -> tuple[bytes, dict[str, Any]]:
    """Synthetic approval DATA only; exactly one approval-row value is derived."""
    builder = gate._role_captured_helper(  # noqa: SLF001
        "scripts/deploy/build_claude_bundle.py",
        source["scripts/deploy/build_claude_bundle.py"],
    )
    verifier = gate._role_captured_helper(  # noqa: SLF001
        "scripts/deploy/verify_claude_bundle.py",
        source["scripts/deploy/verify_claude_bundle.py"],
        dependencies={"scripts.deploy.build_claude_bundle": builder},
    )
    content = bytearray(128)
    content[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", content, 16, 3, 183, 1)
    struct.pack_into("<H", content, 52, 64)
    artifact = bytes(content)
    digest = hashlib.sha256(artifact).hexdigest()
    builder.APPROVED_BYTES, builder.APPROVED_SHA256 = len(artifact), digest
    build = trees.prefixes[trees.build]
    vendor = json.dumps(
        {
            "version": "2.1.292",
            "platforms": {
                "linux-arm64": {"binary": "claude", "checksum": digest, "size": len(artifact)}
            },
        },
        sort_keys=True,
    ).encode("ascii")
    _role_write(build.fd, "fixture-vendor.json", vendor, 0o644, timer)
    _role_write(build.fd, "fixture-claude", artifact, 0o644, timer)
    path = Path(trees.build)
    report = builder.build_bundle(
        path / "fixture-vendor.json", path / "fixture-claude", path / "fixture-bundle.tar.gz"
    )
    checked = verifier.verify_bundle(path / "fixture-bundle.tar.gz")
    require(checked["tar_sha256"] == report["tar_sha256"])
    bundle = _role_source_data(path / "fixture-bundle.tar.gz")
    # This is fixture preparation, not runtime origin/counterfeit authentication.
    original = source["deploy/router/brain_cli_install.py"]
    derived = _brain_cli_installer_data(original, report, digest)
    files = {name: source["deploy/router/" + name] for name in BRAIN_CLI_LIBRARY_MODES}
    files["brain_cli_install.py"] = derived
    context = {
        "format": "trader.image-context.v1",
        "image": {"version": "0.2.1"},
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "source": {"head": "SYNTHETIC_COMPONENT_APPROVAL_ONLY", "files": len(files)},
        "lock_sha256": hashlib.sha256(source["deps/locks/safebox.lock"]).hexdigest(),
        "files": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in files.items()
        },
    }
    files["context-manifest.json"] = json.dumps(
        context, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    _release_install_context(trees, source, files, timer)
    library = trees.prefixes["/usr/local/lib/trader-vps"]
    for name, mode in BRAIN_CLI_LIBRARY_MODES.items():
        if name not in RELEASE_LIBRARY:
            _role_write(library.fd, name, files[name], mode, timer)
    return bundle, {
        "artifact_sha256": digest,
        "artifact_bytes": len(artifact),
        "original_installer_sha256": hashlib.sha256(original).hexdigest(),
        "derived_installer_sha256": hashlib.sha256(derived).hexdigest(),
        "tar_sha256": report["tar_sha256"],
        "installed_tree_sha256": report["candidate_installed_tree_sha256"],
        "context_sha256": hashlib.sha256(files["context-manifest.json"]).hexdigest(),
        "approval_row_replacements": 1,
    }


def _brain_cli_consumer(  # noqa: C901, PLR0912, PLR0915 -- One original physical deploy request/poll and finite owned cleanup.
    native: ModuleType, bundle: bytes, stage: str, ready: int, proceed: int, report: int
) -> None:
    keep = {ready, proceed, report}
    for entry in Path("/proc/self/fd").iterdir():
        descriptor = int(entry.name)
        if descriptor >= RELEASE_FIRST_NONSTDIO_FD and descriptor not in keep:
            with suppress(OSError):
                os.close(descriptor)
    os.setsid()
    _release_drop("observe")  # Original exact deploy1003:1004/no-caps consumer role.
    require(os.write(ready, b"R") == 1 and os.read(proceed, 1) == b"G")
    _role_close((ready, proceed))
    directory = native.Directory(Path("/data/releases"), 1003, 1004)
    timer = -1
    try:
        receiver = native.Receiver(directory, native.NativeCommands(), None, None)
        intake = receiver.cli_install("claude_cli", "2.1.292", bundle)
        require(intake["state"] == "ROOT_INSTALL_PENDING")
        port = native.NativeReleasePorts(directory)
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        os.timerfd_settime_ns(timer, initial=native.PROCESS_SECONDS * 1_000_000_000)
        key = ("a" if stage == "install" else "b") * 32
        fields = {
            "verb": "release.cli-install",
            "request_id": key,
            "operation": "cli-install",
            "provider": "claude_cli",
            "version": "2.1.292",
        }
        stale = None
        foreign: list[dict[str, Any]] = []
        if stage != "unbound":
            for operation in ("observe", "selfcheck"):
                response = json.loads(
                    port._frame(  # noqa: SLF001
                        {
                            "verb": "release." + operation,
                            "request_id": "c" * 32,
                            "operation": operation,
                            "candidate": "1.0.0",
                            "bundle_sha256": "0" * 64,
                        },
                        timer,
                    )
                )
                require(response == {"accepted": False})
                foreign.append(response)
        if stage == "restart":
            stale = json.loads(
                port._frame({**fields, "verb": "release.poll", "request_id": "a" * 32}, timer)  # noqa: SLF001
            )
            require(stale == {"accepted": False})
        first = json.loads(port._frame(fields, timer))  # noqa: SLF001
        if stage == "unbound":
            require(first == {"accepted": False})
            payload = {"stage": stage, "first": first}
        else:
            require(
                native._native_reply(  # noqa: SLF001
                    json.dumps(first).encode("ascii"), (key, "cli-install", "claude_cli", "2.1.292")
                )["state"]
                == "PENDING"
            )
            duplicate = json.loads(port._frame(fields, timer))  # noqa: SLF001
            require(duplicate == first)
            fields["verb"] = "release.poll"
            while True:
                result = native._native_reply(  # noqa: SLF001
                    port._frame(fields, timer),  # noqa: SLF001
                    (key, "cli-install", "claude_cli", "2.1.292"),
                )
                if result["state"] != "PENDING":
                    break
                select.select([timer], [], [], 0.25)
                require(os.timerfd_gettime_ns(timer)[0] > 0)
            payload = {
                "stage": stage,
                "first": first,
                "duplicate": duplicate,
                "stale": stale,
                "foreign": foreign,
                "reply": result,
            }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
        require(len(raw) <= METADATA_RECEIPT_LIMIT and os.write(report, raw) == len(raw))
    finally:
        primary = sys.exception()
        failures = []
        for descriptor in (timer, report):
            try:
                _role_close((descriptor,))
            except BaseException as error:  # noqa: BLE001 -- Each descriptor is attempted once.
                failures.append(error)
        try:
            directory.close()
        except BaseException as error:  # noqa: BLE001 -- Directory retirement is independent.
            failures.append(error)
        if failures:
            if primary is None:
                raise BaseExceptionGroup("BRAIN_CLI_CONSUMER_RETIREMENT", failures)
            raise primary from BaseExceptionGroup("brain CLI consumer cleanup", failures)


def _brain_cli_consumer_start(
    native: ModuleType, bundle: bytes, stage: str, timer: int
) -> tuple[int, int, int, dict[str, Any]]:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC)
    go_reader, go_writer = os.pipe2(os.O_CLOEXEC)
    descriptor = -1
    try:
        pid = os.fork()
        if pid == 0:
            try:
                _brain_cli_consumer(native, bundle, stage, ready_writer, go_reader, writer)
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
        primary = sys.exception()
        try:
            _role_close(
                (reader, writer, ready_reader, ready_writer, go_reader, go_writer, descriptor)
            )
        except BaseException as failure:
            if primary is not None:
                raise primary from failure
            raise


def _brain_cli_poll(  # noqa: PLR0915 -- One original native operation/pipe/reap proof, with no alternate controller.
    supervisor: _ReleaseSupervisor,
    native: ModuleType,
    bundle: bytes,
    stage: str,
    trees: _ReleaseTrees,
    timer: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    pid, descriptor, reader, witness = _brain_cli_consumer_start(native, bundle, stage, timer)
    image_run: Any = None
    image_pid = None
    served = 0
    server = supervisor.control
    require(server is not None)
    server = cast("socket.socket", server)
    prefix_frames = 3 if stage == "restart" else 2
    threshold = prefix_frames + 2
    try:
        while True:
            _role_active(timer)
            trees.check_parents()
            ready = select.select([timer, server.fileno(), descriptor], [], [], 0.25)[0]
            _role_active(timer)
            now = supervisor.clock.mono_ns()
            if server.fileno() in ready:
                supervisor._control_request(now)  # noqa: SLF001
                served += 1
                current = supervisor._release_run  # noqa: SLF001
                if stage == "unbound" or served <= prefix_frames:
                    require(current is None)
                elif current is not None:
                    if image_pid is None:
                        image_run, image_pid = current, current.child.pid
                    require(current is image_run and current.child.pid == image_pid)
            # Retain the original operation until the actual duplicate request is observed.
            if stage != "unbound" and served >= threshold:
                supervisor._release_tick(now)  # noqa: SLF001
            if descriptor in ready:
                break
        require(_wait(pid, timer) == 0)
        raw = os.read(reader, METADATA_RECEIPT_LIMIT + 1)
        require(len(raw) <= METADATA_RECEIPT_LIMIT and not os.read(reader, 1))
        payload = json.loads(raw, object_pairs_hook=_role_pairs)
        require(payload["stage"] == stage)
        witness["wait_status"] = 0
        if stage == "unbound":
            require(
                image_run is None
                and supervisor._release_run is None  # noqa: SLF001
                and payload["first"] == {"accepted": False}
            )
            return payload, witness, None
        require(image_run is not None)
        reply = payload["reply"]
        # Preserve the actual closed Root refusal as the causal baseline, never fake success.
        if reply["state"] != "PASS":
            raise ControlError(
                "BRAIN_CLI_ROOT_REFUSED:"
                + json.dumps(reply, sort_keys=True)
                + " IMAGE_CHILD_OUTPUT:"
                + bytes(image_run.pending[-8192:]).decode("utf-8", errors="replace")
            )
        require(image_run.reaped and image_run.wait_status == 0)
        require(image_run.uids == (0, 0, 0, 0) and image_run.eof and not image_run.failed)
        require(supervisor._release_run is None)  # noqa: SLF001
        require(payload["foreign"] == [{"accepted": False}, {"accepted": False}])
        require(reply == supervisor._release_result and served >= threshold)  # noqa: SLF001
        image = {
            "pid": image_run.child.pid,
            "start_ticks": image_run.group.start,
            "uid": list(image_run.uids),
            "wait_status": image_run.wait_status,
            "eof": image_run.eof,
            "reaped": image_run.reaped,
        }
        return payload, witness, image
    finally:
        primary = sys.exception()
        try:
            _role_close((reader, descriptor))
        except BaseException as failure:
            if primary is not None:
                raise primary from failure
            raise


def _brain_cli_supervisor(kernel: ModuleType, *, bound: bool) -> tuple[Any, Any, Any]:
    control = kernel.SafeDirectory(Path("/run/trader-vps"), 0)
    keys = kernel.KeyPayload(bytearray())
    supervisor = None
    try:
        sink = kernel.LogSink.for_unpersisted_output(control, keys, io.StringIO())
        supervisor = kernel.Supervisor.for_maintenance(
            kernel.ServiceSpec(
                "sshd", ("/usr/sbin/sshd", "-D", "-e", "-o", "AllowUsers=deploy"), Path("/")
            ),
            clock=kernel.NativeClock(),
            keys=keys,
            run=control,
            logs=sink,
        )
        if bound:
            supervisor.bind_release_channel(cli_only=True)
        supervisor.listen(1004)
    except BaseException:
        _brain_cli_close((supervisor, keys, control))
        raise
    else:
        return supervisor, keys, control


def _brain_cli_close(resources: tuple[Any, ...]) -> None:
    failures = []
    primary = sys.exception()
    for resource in resources:
        if resource is not None:
            try:
                resource.close()
            except BaseException as error:  # noqa: BLE001 -- Every owned resource retires.
                failures.append(error)
    if failures:
        if primary is None:
            raise BaseExceptionGroup("BRAIN_CLI_RESOURCE_RETIREMENT_UNCONFIRMED", failures)
        primary.add_note("BRAIN_CLI_RESOURCE_RETIREMENT_UNCONFIRMED")
        raise primary from BaseExceptionGroup("brain CLI cleanup", failures)


def _run_brain_cli(case: str) -> dict[str, Any]:  # noqa: PLR0915 -- One native component lifetime with independently retired original resources.
    """Native component only: original deploy/Root channel, no provider execution."""
    work, base, timer = _release_entry()
    resource_observations: list[dict[str, Any]] = []
    removed: list[str] = []
    diagnostic_clock: _BrainCliWallClock | None = None
    directory = payload = -1
    trees = owner = None
    signals = _RoleSignals()
    try:
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        document = _release_payload(
            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT),
            case=case,
        )
        source = _role_source_census(work, document, timer)
        gate = _release_gate(source["scripts/linux_gate.py"], str(work / "scripts/linux_gate.py"))
        clock_source = gate._role_captured_helper(  # noqa: SLF001
            "deploy/router/supervisor.py", source["deploy/router/supervisor.py"]
        )
        diagnostic_clock = cast("_BrainCliWallClock", clock_source.NativeClock())
        resource_observations.append(_brain_cli_resources(diagnostic_clock))
        with suppress(OSError):
            print(
                "BRAIN_CLI_RESOURCE " + json.dumps(resource_observations[-1], sort_keys=True),
                flush=True,
            )
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        expected = {"release-inputs.json"}
        if case == BRAIN_APPROVED_CASE:
            expected.add(BRAIN_APPROVED_BUNDLE_NAME)
        require(set(_role_directory_entries(payload)) == expected)
        raw = _role_file_bytes(payload, "release-inputs.json", ROLE_MANIFEST_LIMIT)
        require(
            document["artifacts"]["release-inputs.json"]
            == {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
        )
        _release_recipe(raw, document, gate, case=case)
        require(
            hashlib.sha256(_role_source_data(base / "snapshot.tar.gz")).hexdigest()
            == document["source_archive_sha256"]
        )
        owner = _RoleChildren()
        trees = _ReleaseTrees(base.name[-32:], case=case)
        trees.create(timer, directory)
        bundle, fixture = (
            _brain_cli_approved_fixture(source, trees, payload, document["head"], timer)
            if case == BRAIN_APPROVED_CASE
            else _brain_cli_fixture(gate, source, trees, timer)
        )
        image_module, kernel, native = _release_image()
        resources = _brain_cli_supervisor(kernel, bound=False)
        try:
            baseline, baseline_consumer, image = _brain_cli_poll(
                resources[0], native, bundle, "unbound", trees, timer
            )
            require(image is None and not Path("/data/bin/claude_cli").exists())
        finally:
            _brain_cli_close(resources)
        resources = _brain_cli_supervisor(kernel, bound=True)
        try:
            first, first_consumer, first_image = _brain_cli_poll(
                resources[0], native, bundle, "install", trees, timer
            )
        finally:
            _brain_cli_close(resources)
        target = Path("/data/bin/claude_cli/2.1.292")
        physical = [
            (p.lstat().st_dev, p.lstat().st_ino)
            for p in (target, target / "bin", target / "bin/claude")
        ]
        tree_policy = image_module._image_module(  # noqa: SLF001
            Path("/usr/local/lib/trader-vps/brain_root_policy.py"),
            "_native_brain_cli_physical_tree",
        )
        measured_tree = tree_policy.tree_sha256(target)
        require(measured_tree == fixture["installed_tree_sha256"])
        require(
            (
                _brain_cli_approved_binary_hash(target / "bin/claude", timer)
                if case == BRAIN_APPROVED_CASE
                else hashlib.sha256(_role_source_data(target / "bin/claude")).hexdigest()
            )
            == fixture["artifact_sha256"]
        )
        require(first["reply"]["observation"]["installed_tree_sha256"] == measured_tree)
        resources = _brain_cli_supervisor(kernel, bound=True)
        try:
            require(resources[0]._release_run is None and resources[0]._release_result is None)  # noqa: SLF001
            second, second_consumer, second_image = _brain_cli_poll(
                resources[0], native, bundle, "restart", trees, timer
            )
        finally:
            _brain_cli_close(resources)
        require(
            physical
            == [
                (p.lstat().st_dev, p.lstat().st_ino)
                for p in (target, target / "bin", target / "bin/claude")
            ]
        )
        require(
            first["reply"]["reason"] == "CLI_TREE_INSTALLED"
            and second["reply"]["reason"] == "CLI_TREE_ALREADY_INSTALLED"
        )
        require(second["reply"]["observation"]["installed_tree_sha256"] == measured_tree)
        require(first_image is not None and second_image is not None)
        first_image = cast("dict[str, Any]", first_image)
        second_image = cast("dict[str, Any]", second_image)
        require(
            first_image["pid"] != second_image["pid"]
            or first_image["start_ticks"] != second_image["start_ticks"]
        )
        require(_role_source_census(work, document, timer) == source)
        require(_role_file_bytes(payload, "release-inputs.json", ROLE_MANIFEST_LIMIT) == raw)
        trees.check_parents()
    finally:
        signals.retiring = True
        primary = sys.exception()
        retirement: list[BaseException] = []
        try:
            removed = _release_cleanup(trees, owner, (payload, directory))
        except BaseException as failure:  # noqa: BLE001 -- The original cleanup is still attempted once.
            retirement.append(failure)
        finally:
            try:
                signals.close()
            except BaseException as failure:  # noqa: BLE001 -- Signal retirement is independent.
                retirement.append(failure)
            finally:
                resource_observations.append(_brain_cli_resources(diagnostic_clock))
                with suppress(OSError):
                    print(
                        "BRAIN_CLI_RESOURCE "
                        + json.dumps(resource_observations[-1], sort_keys=True),
                        flush=True,
                    )
        if retirement:
            debt = BaseExceptionGroup("BRAIN_CLI_NATIVE_RETIREMENT_UNCONFIRMED", retirement)
            if primary is not None:
                raise primary from debt
            raise debt
    require(not signals.interrupted)
    _role_active(timer)
    return {
        "format": BRAIN_APPROVED_FORMAT if case == BRAIN_APPROVED_CASE else BRAIN_CLI_FORMAT,
        "case": case,
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "root_pid": os.getpid(),
        "machine": os.uname().machine,
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "source_before_after_held": True,
        **(
            _brain_cli_approved_proof(fixture)
            if case == BRAIN_APPROVED_CASE
            else {
                "fixture_approval_only": True,
                "fixture_artifact_bytes": fixture["artifact_bytes"],
                "original_installer_sha256": fixture["original_installer_sha256"],
                "derived_installer_sha256": fixture["derived_installer_sha256"],
                "fixture_tar_sha256": fixture["tar_sha256"],
                "fixture_context_sha256": fixture["context_sha256"],
                "approval_row_replacements": fixture["approval_row_replacements"],
            }
        ),
        "artifact_sha256": fixture["artifact_sha256"],
        "installed_tree_sha256": measured_tree,
        "root_replies": [first["reply"], second["reply"]],
        "consumer_children": [first_consumer, second_consumer],
        "image_children": [first_image, second_image],
        "baseline_unbound": baseline,
        "baseline_consumer": baseline_consumer,
        "duplicate_same_job": True,
        "restart_without_install": second["stale"] == {"accepted": False},
        "physical_tree_unchanged": True,
        "foreign_operations_refused": True,
        "resource_observations": resource_observations,
        "cleanup": "COMPLETE",
        "removed_prefixes": removed,
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
        "phase_accepted": False,
    }


def _brain_cli_approved_context(source: dict[str, bytes], head: str) -> dict[str, bytes]:
    """Prepare original installed IMAGE bytes only; no approval DATA is edited or invented."""
    files = {name: source["deploy/router/" + name] for name in BRAIN_CLI_LIBRARY_MODES}
    context = {
        "format": "trader.image-context.v1",
        "image": {"version": "0.2.1"},
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "source": {"head": head, "files": len(files)},
        "lock_sha256": hashlib.sha256(source["deps/locks/safebox.lock"]).hexdigest(),
        "files": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in files.items()
        },
    }
    files["context-manifest.json"] = json.dumps(
        context, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    return files


def _brain_cli_approved_fixture(
    source: dict[str, bytes], trees: _ReleaseTrees, payload: int, head: str, timer: int
) -> tuple[bytes, dict[str, Any]]:
    """Actual approved vendor bytes; the original production approval table is never changed."""
    _role_active(timer)
    bundle = _role_file_bytes(payload, BRAIN_APPROVED_BUNDLE_NAME, BRAIN_APPROVED_BUNDLE_BYTES)
    require(len(bundle) == BRAIN_APPROVED_BUNDLE_BYTES)
    require(hashlib.sha256(bundle).hexdigest() == BRAIN_APPROVED_BUNDLE_SHA256)
    _role_active(timer)
    files = _brain_cli_approved_context(source, head)
    _release_install_context(trees, source, files, timer)
    library = trees.prefixes["/usr/local/lib/trader-vps"]
    for name, mode in BRAIN_CLI_LIBRARY_MODES.items():
        if name not in RELEASE_LIBRARY:
            _role_write(library.fd, name, files[name], mode, timer)
    digest = hashlib.sha256(files["brain_cli_install.py"]).hexdigest()
    return bundle, {
        "artifact_sha256": BRAIN_APPROVED_ARTIFACT_SHA256,
        "artifact_bytes": BRAIN_APPROVED_ARTIFACT_BYTES,
        "original_installer_sha256": digest,
        "installed_installer_sha256": digest,
        "tar_sha256": BRAIN_APPROVED_TAR_SHA256,
        "installed_tree_sha256": BRAIN_APPROVED_TREE_SHA256,
        "context_sha256": hashlib.sha256(files["context-manifest.json"]).hexdigest(),
    }


def _brain_cli_approved_binary_hash(path: Path, timer: int) -> str:
    """Stream the one actual approved large ELF with the original custody/race/timer checks."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        require(stat.S_ISREG(before.st_mode) and (before.st_uid, before.st_gid) == (0, 0))
        require(before.st_nlink == 1 and stat.S_IMODE(before.st_mode) == BRAIN_APPROVED_BINARY_MODE)
        require(before.st_size == BRAIN_APPROVED_ARTIFACT_BYTES)
        checksum = hashlib.sha256()
        size = 0
        while block := os.read(descriptor, 65536):
            _role_active(timer)
            size += len(block)
            require(size <= BRAIN_APPROVED_ARTIFACT_BYTES)
            checksum.update(block)
        require(size == BRAIN_APPROVED_ARTIFACT_BYTES)
        require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(os.fstat(descriptor)))
        require(_OwnedPrefix.identity_of(before) == _OwnedPrefix.identity_of(path.lstat()))
        return checksum.hexdigest()
    finally:
        primary = sys.exception()
        try:
            os.close(descriptor)
        except BaseException as failure:
            if primary is not None:
                raise primary from failure
            raise


def _brain_cli_approved_proof(fixture: dict[str, Any]) -> dict[str, Any]:
    return {
        "actual_approved_vendor": True,
        "approval_data_overridden": False,
        "namespace_test_only": True,
        "original_installer_sha256": fixture["original_installer_sha256"],
        "installed_installer_sha256": fixture["installed_installer_sha256"],
        "bundle_bytes": BRAIN_APPROVED_BUNDLE_BYTES,
        "bundle_sha256": BRAIN_APPROVED_BUNDLE_SHA256,
        "tar_bytes": BRAIN_APPROVED_TAR_BYTES,
        "tar_sha256": BRAIN_APPROVED_TAR_SHA256,
        "artifact_bytes": BRAIN_APPROVED_ARTIFACT_BYTES,
        "context_sha256": fixture["context_sha256"],
    }


def run_brain_cli_install() -> dict[str, Any]:
    """The original synthetic channel component retains its own explicit scope."""
    return _run_brain_cli(BRAIN_CLI_CASE)


def run_brain_cli_approved_install() -> dict[str, Any]:
    """Actual original-approved vendor install/reconcile only; never provider execution."""
    return _run_brain_cli(BRAIN_APPROVED_CASE)


B6_CASE = "brain-b6-composed"
B6_TTL_CASE = "brain-b6-signin-ttl"
B6_TTL_FORMAT = "linux-gate.root-control.brain-b6-signin-ttl.v1"
B6_TTL_ROOT_SECONDS = 1200
B6_FORMAT = "linux-gate.root-control.brain-b6-composed.v5"

B6_SIGNIN_SCENARIOS = ("SIGNIN_SUCCESS", "SIGNIN_DEVICE", "SIGNIN_PHISH", "SIGNIN_PASSWORD")
B6_PROCESS_CONTROLS = ("CONTROL_GRANDCHILD_SURVIVOR", "CONTROL_STDERR_10MIB")
B6_SCENARIOS = (
    "S01",
    "S02",
    "S03",
    "S04",
    "S05",
    "S06",
    "S07",
    "S08",
    "S09",
    "S10",
    "S11",
    "S12",
    "S13",
    "S14",
    "S15",
    "S16",
    "S17",
    "S18",
    "S19",
    "S20",
    "S21",
    "S22",
    "S23",
    "S24",
    "S25",
    "S26",
)
B6_PREFIXES = ("/run/brain", "/data/bin", "/home/ai")
B6_UIDS = frozenset({1000, 1001, 1101, 1120, 1131})
B6_FIXTURE = "tests/unit/deploy/test_brain_spawn_helper.py"
B6_FIXTURE_SHA256 = "cd14514e396145e8da323666e0fc15489ab783cd0629baef3a5f73cc6861f409"
B6_WHEELS = {
    "annotated_types-0.8.0-py3-none-any.whl": (
        "f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0"
    ),
    "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl": (
        "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"
    ),
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": (
        "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    ),
    "iniconfig-2.3.0-py3-none-any.whl": (
        "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12"
    ),
    "packaging-26.3-py3-none-any.whl": (
        "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
    ),
    "pluggy-1.6.0-py3-none-any.whl": (
        "e920276dd6813095e9377c0bc5566d94c932c33b27a3e3945d8389c374dd4746"
    ),
    "pycparser-3.0-py3-none-any.whl": (
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"
    ),
    "pydantic-2.13.5-py3-none-any.whl": (
        "346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73"
    ),
    "pydantic_core-2.46.5-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": (
        "5086029a57366b8cf81b130a43908738095c270c21a8d7f0e8bdfdb89718e2f3"
    ),
    "pygments-2.21.0-py3-none-any.whl": (
        "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
    ),
    "pytest-9.1.1-py3-none-any.whl": (
        "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
    ),
    "typing_extensions-4.16.0-py3-none-any.whl": (
        "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"
    ),
    "typing_inspection-0.4.4-py3-none-any.whl": (
        "65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147"
    ),
}


def _b6_module(source: dict[str, bytes], work: Path) -> ModuleType:
    """Reuse only the original wheel validator and directory-window primitives."""
    name = "scripts/linux_trade_portal_control.py"
    module = ModuleType("_b6_original_wheel_validation")
    module.__file__ = str(work / name)
    exec(compile(source[name], module.__file__, "exec", dont_inherit=True), vars(module))  # noqa: S102 -- Original initial-census bytes, never caller code.
    require(all(module.WHEELS.get(name) == pin for name, pin in B6_WHEELS.items()))
    return module


def _b6_export(source: dict[str, bytes], packages: dict[str, bytes], timer: int) -> None:
    root = Path("/run/brain/fixture")
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    tests = {
        B6_FIXTURE,
        "tests/unit/deploy/brain_credential_audit.py",
        "tests/unit/deploy/brain_process_controls.py",
        "tests/unit/deploy/brain_signin_controls.py",
        "tests/unit/brain/fakecli/fake_signin.py",
        "tests/fixtures/brain/claude_cli/login/l01-paste-code-screen.json",
        "tests/fixtures/brain/claude_cli/login/l02-look-alike-host.json",
        "tests/fixtures/brain/claude_cli/login/l11-english-pw-prompt.json",
        "tests/fixtures/brain/claude_cli/login/l20-success-line.json",
        "deploy/router/brain_account_homes.py",
        "deploy/router/brain_root_policy.py",
        "deploy/router/brain_spawn_helper.py",
        "tests/__init__.py",
        "tests/fixtures/brain/claude_cli/s01-schema-valid.json",
        "tests/fixtures/brain/claude_cli/s02-schema-unsatisfiable.json",
        "tests/fixtures/brain/claude_cli/s03-empty-stdout.json",
        "tests/fixtures/brain/claude_cli/s04-exit-zero-failure.json",
        "tests/fixtures/brain/claude_cli/s05-nonzero-exit-with-answer.json",
        "tests/fixtures/brain/claude_cli/s06-answer-only-in-text.json",
        "tests/fixtures/brain/claude_cli/s07-truncated-stream.json",
        "tests/fixtures/brain/claude_cli/s08-two-results.json",
        "tests/fixtures/brain/claude_cli/s09-tool-enabled.json",
        "tests/fixtures/brain/claude_cli/s10-signed-out-call.json",
        "tests/fixtures/brain/claude_cli/s11-signed-out-status.json",
        "tests/fixtures/brain/claude_cli/s12-version-mismatch.json",
        "tests/fixtures/brain/claude_cli/s13-quota-with-reset.json",
        "tests/fixtures/brain/claude_cli/s14-quota-no-reset.json",
        "tests/fixtures/brain/claude_cli/s15-server-throttle.json",
        "tests/fixtures/brain/claude_cli/s16-model-refused.json",
        "tests/fixtures/brain/claude_cli/s17-overloaded.json",
        "tests/fixtures/brain/claude_cli/s18-deadline-stop.json",
        "tests/fixtures/brain/claude_cli/s19-cancelled.json",
        "tests/fixtures/brain/claude_cli/s20-memory-cap.json",
        "tests/fixtures/brain/claude_cli/s21-output-cap.json",
        "tests/fixtures/brain/claude_cli/s22-not-executable.json",
        "tests/fixtures/brain/claude_cli/s23-crash-signal.json",
        "tests/fixtures/brain/claude_cli/s24-invalid-flag.json",
        "tests/fixtures/brain/claude_cli/s25-auth-method-refused.json",
        "tests/fixtures/brain/claude_cli/s26-unknown-error.json",
        "tests/support/__init__.py",
        "tests/support/journal_wait.py",
        "tests/unit/__init__.py",
        "tests/unit/brain/__init__.py",
        "tests/unit/brain/cli_fixtures.py",
        "tests/unit/brain/fakecli/__init__.py",
        "tests/unit/brain/fakecli/behaviours.json",
        "tests/unit/brain/fakecli/fake_cli.py",
        "tests/unit/brain/owned_fault_fixture.py",
        "tests/unit/brain/test_wire.py",
        "tests/unit/deploy/brain_call_scenarios.py",
        "tests/unit/deploy/brain_security_controls.py",
        "tests/unit/deploy/brain_special_process.py",
        "tests/unit/deploy/brain_special_status.py",
    }
    require(tests <= source.keys())
    selected = {
        name: data
        for name, data in source.items()
        if name in tests
        or name.startswith(("src/trader_domain/", "src/trader_harness/", "src/trader_safebox/"))
    }
    total = 0
    for label, files in (("source", selected), ("packages", packages)):
        for name, data in files.items():
            _role_active(timer)
            require(_role_source_name(name))
            target = root / label / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
            target.chmod(0o444)
            total += len(data)
            require(total <= 128 * 1024 * 1024)
        for directory, _children, _files in (root / label).walk(top_down=False):
            directory.chmod(0o755)


def _b6_worker_drop(role: str, parent: int) -> None:
    """Two fixed native identities; no generic role, argv or UID authority."""
    require(role in {"attestd", "runner", "core-cancel"})
    libc = ctypes.CDLL(None, use_errno=True)
    os.setsid()
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)
    _release_drop("brain-" + role)
    # Linux clears pdeathsig on UID transition: bind it again to this actual parent.
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)
    require(os.getpid() == os.getpgrp() == os.getsid(0))


def _run_brain_composed_fixture(case: str) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One finite original Root namespace/worker/cleanup lifetime.
    """All26 fixed cells with actual per-cell security observations; no B6 or account acceptance."""
    require(case in {B6_CASE, B6_TTL_CASE})
    scenarios = B6_SCENARIOS if case == B6_CASE else ()
    signin_scenarios = B6_SIGNIN_SCENARIOS if case == B6_CASE else ("SIGNIN_TTL",)
    work, base, timer = _release_entry()
    directory = payload = -1
    parents: dict[str, int] = {}
    anchors: list[_ReleaseAnchor] = []
    prefixes: list[_OwnedPrefix] = []
    owner = None
    data = window = None
    window_report = None
    cases: list[dict[str, object]] = []
    process_rows: list[dict[str, object]] = []
    signin_cases: list[dict[str, object]] = []
    module = None
    source: dict[str, bytes] = {}
    document: dict[str, Any] = {}
    removed: list[str] = []
    signals = _RoleSignals()
    saved_path = sys.path[:]
    try:
        directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        document = _release_payload(
            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT), case=case
        )
        source = _role_source_census(work, document, timer)
        require(hashlib.sha256(source[B6_FIXTURE]).hexdigest() == B6_FIXTURE_SHA256)
        gate = _release_gate(source["scripts/linux_gate.py"], str(work / "scripts/linux_gate.py"))
        payload = os.open(
            "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        require(set(_role_directory_entries(payload)) == {"release-inputs.json", *B6_WHEELS})
        raw = _role_file_bytes(payload, "release-inputs.json", ROLE_MANIFEST_LIMIT)
        require(
            document["artifacts"]["release-inputs.json"]
            == {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
        )
        _release_recipe(raw, document, gate, case=case)
        require(
            hashlib.sha256(_role_source_data(base / "snapshot.tar.gz")).hexdigest()
            == document["source_archive_sha256"]
        )
        utility = _b6_module(source, work)
        packages: dict[str, bytes] = {}
        for name, pin in B6_WHEELS.items():
            packed = _role_file_bytes(payload, name, utility.MAX_WHEEL)
            require(document["artifacts"][name] == {"sha256": pin, "size": len(packed)})
            members = utility.wheel_files(name, packed)
            require(not packages.keys() & members.keys())
            packages.update(members)
        data = utility._data_module()  # noqa: SLF001 -- Original protected metadata-only directory owner.
        data.retirement_capabilities()
        _role_uid_preabsence(B6_UIDS)
        owner = _RoleChildren()
        # Check preabsence before the original /data metadata window is activated.
        for raw_prefix in B6_PREFIXES:
            path = Path(raw_prefix)
            if path.parent != Path("/data"):
                anchor = _ReleaseAnchor(path.parent)
                anchors.append(anchor)
                parents[str(path.parent)] = os.dup(anchor.fd)
                try:
                    os.stat(path.name, dir_fd=parents[str(path.parent)], follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise ControlError("B6_FIXED_PREFIX_ALREADY_EXISTS")
        window = data.DataWindow.fixed(sys.modules["_governed_installed_role_control"])
        _role_write(
            directory, data.BEFORE_NAME, utility.canonical(window.before_record()), 0o444, timer
        )
        _role_uid_preabsence(B6_UIDS)
        window.activate()
        parents["/data"] = window.active_parent()
        for anchor in anchors:
            anchor.check()
        for index, raw_prefix in enumerate(B6_PREFIXES):
            path = Path(raw_prefix)
            prefix = _OwnedPrefix(parents[str(path.parent)], path.name)
            prefixes.append(prefix)
            prefix.create()
            _role_write(
                directory,
                f"b6-prefix-{index}.json",
                utility.canonical({"path": raw_prefix, "identity": prefix.identity}),
                0o444,
                timer,
            )
            os.fchmod(prefix.fd, 0o711 if raw_prefix == "/run/brain" else 0o755)
            meta = os.fstat(prefix.fd)
            prefix.root_attributes = meta.st_mode, meta.st_uid, meta.st_gid
            prefix.check_root()
        _b6_export(source, packages, timer)
        sys.path[:0] = [
            "/run/brain/fixture/source",
            "/run/brain/fixture/source/src",
            "/run/brain/fixture/packages",
        ]
        module = importlib.import_module("tests.unit.deploy.test_brain_spawn_helper")
        fixture = module._root_fixture(composed=True)  # noqa: SLF001 -- Reuse the original protected IMAGE fixture.
        for scenario in scenarios:
            _role_active(timer)
            cases.append(module.native_composed_case(fixture, scenario))
            _role_uid_preabsence(frozenset({1001, 1101, 1120, 1131}))
        for control_id in B6_PROCESS_CONTROLS if case == B6_CASE else ():
            _role_active(timer)
            process_rows.append(module.native_composed_case(fixture, control_id))
            _role_uid_preabsence(frozenset({1001, 1101, 1120, 1131}))
        for scenario in signin_scenarios:
            _role_active(timer)
            signin_cases.append(module.native_composed_case(fixture, scenario))
            _role_uid_preabsence(frozenset({1001, 1101, 1120, 1131}))
            if case == B6_TTL_CASE:
                signin_cases[-1]["uid_group_absent_after"] = True
        require(_role_source_census(work, document, timer) == source)
    finally:
        signals.retiring = True
        primary = sys.exception()
        failures: list[BaseException] = []
        cleanup = -1
        try:
            cleanup = _timer(2)  # The original single containment budget, never renewed.
            if owner is not None:
                owner.retire(cleanup)
            if (
                owner is not None
                and not owner.enabled
                and not owner.children()
                and data is not None
            ):
                if module is not None:
                    module.retire_special_public()
                for prefix, raw_prefix in reversed(list(zip(prefixes, B6_PREFIXES, strict=False))):
                    if prefix.created:
                        data.retire_fresh_prefix(
                            prefix,
                            sys.modules["_governed_installed_role_control"],
                            cleanup,
                            0 if raw_prefix == "/data/bin" else 1101,
                        )
                        removed.append(raw_prefix)
            if window is not None:
                window.restore(timer=cleanup)
                window_report = window.report()
        except BaseException as failure:  # noqa: BLE001 -- Preserve the original failure and uncertainty fence.
            failures.append(failure)
        finally:
            for prefix in prefixes:
                try:
                    prefix.close()
                except BaseException as failure:  # noqa: BLE001 -- Every owned descriptor is attempted once.
                    failures.append(failure)
            if window is not None:
                try:
                    window.close()
                except BaseException as failure:  # noqa: BLE001 -- Held /data descriptor retires independently.
                    failures.append(failure)
            try:
                _role_close((payload, directory, cleanup, *parents.values()))
            except BaseException as failure:  # noqa: BLE001 -- Never retry an ambiguous close.
                failures.append(failure)
            for anchor in anchors:
                try:
                    anchor.close()
                except BaseException as failure:  # noqa: BLE001 -- Each held native ancestor retires independently.
                    failures.append(failure)
            sys.path[:] = saved_path
            try:
                signals.close()
            except BaseException as failure:  # noqa: BLE001 -- Signal ownership restores independently.
                failures.append(failure)
        if failures:
            if primary is not None:
                raise primary from BaseExceptionGroup("B6 retirement", failures)
            raise BaseExceptionGroup("B6 retirement", failures)
    _role_active(timer)
    require(not signals.interrupted and window_report is not None)
    report = {
        "format": B6_FORMAT if case == B6_CASE else B6_TTL_FORMAT,
        "case": case,
        "root_uid": list(os.getresuid()),
        "root_gid": list(os.getresgid()),
        "root_pid": os.getpid(),
        "machine": os.uname().machine,
        "python_version": ".".join(str(x) for x in sys.version_info[:3]),
        "source_head": document["head"],
        "source_sha256": document["source_sha256"],
        "source_files": len(source),
        "source_before_after_held": True,
        "scenarios": list(scenarios),
        "cases": cases,
        "signin_scenarios": list(signin_scenarios),
        "signin_cases": signin_cases,
        "cleanup": "COMPLETE",
        "removed_prefixes": removed,
        "data_window": window_report,
        "fake_cli_only": True,
        "vendor_executed": False,
        "attestation_submissions": 0,
        "phase_accepted": False,
    }

    if case == B6_CASE:
        report["process_control_ids"] = list(B6_PROCESS_CONTROLS)
        report["process_controls"] = process_rows
    if case == B6_TTL_CASE:
        report["ttl_contract"] = {
            "ttl_ms": 900000,
            "idle_ms": 600000,
            "root_seconds": B6_TTL_ROOT_SECONDS,
            "default_root_seconds": 180,
            "functional_wait_ms": 30000,
            "clock": "REAL_MONOTONIC",
            "separate_closed_subject": True,
        }
    return report


def run_brain_composed_fixture() -> dict[str, Any]:
    return _run_brain_composed_fixture(B6_CASE)


def run_brain_signin_ttl_fixture() -> dict[str, Any]:
    return _run_brain_composed_fixture(B6_TTL_CASE)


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
