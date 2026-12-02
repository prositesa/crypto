# IMAGE is a protected standalone script namespace, never a product import path.
# ruff: noqa: INP001
"""IMAGE root verifier and tree installer of an approved CLI bundle (B10).

verify_bundle(data, provider, version) checks one in-memory trader.cli-bundle.v1 bundle
against the approval table pinned in THIS IMAGE source; nothing inside a bundle selects,
adds or changes a pin. In order: the requested row exists; the bundle is within its bound;
the builder's fixed ten-byte gzip header (deflate, FLG 0, MTIME 0, XFL 2, OS 255); exactly
one gzip member with CRC32 and ISIZE checked by zlib, nothing after it, and a decompression
bounded by the pinned tar size; SHA256 of the uncompressed tar equals the pinned tar_sha256
(the encoder-independent identity scripts/deploy/build_claude_bundle.py reports), so the
canonical serialisation is pinned without importing that laptop builder; a strict USTAR
parse of exactly the two expected members; the artifact size and SHA256 pins; a static
ELF64 little-endian AArch64 header, read and never executed; and the embedded manifest's
binding to the same row. Every refusal is one closed code of REFUSALS; no refusal carries
bundle bytes, member names or JSON.

install_tree(verified) is root-only: euid 0 is checked before any filesystem effect. Under
the fixed root /data/bin (root 0755 parents, held through no-follow descriptors and one
flock) it builds bin 0755 and bin/<binary> 0555, root-owned and fsynced, inside this run's
own uniquely named staging directory with no-follow O_EXCL creation, measures that staged
tree once with the protected sibling brain_root_policy.tree_sha256 (the versioned
brain.cli.tree.v1 algorithm), requires the pinned installed-tree digest and publishes it to
/data/bin/<provider>/<version> with an atomic no-replace rename; the same job never
measures the published tree again. It never overwrites: an existing target is accepted
only when its measured digest equals the pin. On failure it removes only its own staging
directory (temporary name, then rename; no inode ledger); a staging name it cannot remove
is reported as cleanup residue. A provider directory it created and completed stays as an
empty root 0755 parent; one whose creation fails part-way (after mkdir, before it is a
complete 0755 parent) is removed again with rmdir, or reported as cleanup residue.

The fixed Ollama CPU v2 row has private stage/measure/no-replace publication mechanics,
existing-target rechecks and explicit uncertain-publication/completed-result facts. They
grant no admission: public install_tree still raises INSTALL_TRANSITION_HELD for that row
before opening /data/bin. Actual cold IMAGE/exclusive-DATA authority remains with P6.

list_installed() is the read-only cli-list DATA for the B10 cli-list/activate step.

install_from_intake(provider, version) is the root reader of the deploy-side intake that
deploy/router/trader_release.py ``cli-install`` writes (the r4c hunk):
/data/releases/cli-intake/<provider>/<version>/{bundle.tar.gz,record.json}. It checks euid 0
first, then holds every directory through no-follow descriptors (/ and /data root-owned
ancestors, /data/releases deploy 1003:1004 0755, each intake directory 1003:1004 0750),
reads the record and then the bundle only through held no-follow descriptors (regular,
1003:1004 0640, one link, bounded, unchanged while read), parses the closed canonical record
and binds the bundle's size and SHA256 to it. All of it is untrusted deploy-owned DATA and
advisory: only verify_bundle against the IMAGE pin admits the bytes, and install_tree
installs them. The intake is opened read-only and never written, renamed or removed here.

The production caller is the owned Root release child of deploy/router/supervisor_image.py
(``_release_cli_job`` for ``cli-install``): it loads this IMAGE module and calls
install_from_intake. This module has no command line of its own. Activation, the current
link, any ai-uid ownership and execution of the CLI are out of scope and never performed
here.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import secrets
import stat
import struct
import sys
import tarfile
import zlib
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


def _load_image(name: str) -> None:
    """Load only a protected IMAGE sibling by path, without a module search path."""
    path = Path(__file__).absolute().with_name(name + ".py")
    for parent in reversed(path.parents):
        details = parent.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise RuntimeError("unprotected IMAGE installer ancestor")
    details = path.lstat()
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or details.st_mode & 0o022
        or details.st_nlink != 1
    ):
        raise RuntimeError("unprotected IMAGE installer sibling")
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError("IMAGE installer loader unavailable")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)


if TYPE_CHECKING or __package__ == "deploy.router":
    from deploy.router import brain_root_policy as policy
    from deploy.router import brain_spawn_helper as helper
else:
    # The kernel first, so the policy module binds the same helper instance.
    if "brain_spawn_helper" not in sys.modules:
        _load_image("brain_spawn_helper")
    if "brain_root_policy" not in sys.modules:
        _load_image("brain_root_policy")
    policy = sys.modules["brain_root_policy"]
    helper = sys.modules["brain_spawn_helper"]

BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "brain.cli.tree.v1"
LIST_FORMAT: Final = "brain.cli.list.v1"
# Deflate, FLG 0 (no name, comment, extra field or header CRC), MTIME 0, XFL 2, OS 255.
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
MANIFEST_MEMBER: Final = "manifest.json"
REFUSALS: Final = frozenset(
    {
        "BUNDLE_INPUT",
        "BUNDLE_NOT_APPROVED",
        "BUNDLE_SIZE",
        "GZIP_ENVELOPE",
        "GZIP_INVALID",
        "GZIP_TRUNCATED",
        "GZIP_SECOND_MEMBER",
        "GZIP_TRAILING_BYTES",
        "TAR_SIZE",
        "TAR_DIGEST",
        "TAR_TRUNCATED",
        "TAR_HEADER",
        "TAR_NOT_USTAR",
        "TAR_MEMBER_TYPE",
        "TAR_MEMBER_META",
        "TAR_MEMBER_SET",
        "TAR_TRAILING_DATA",
        "ARTIFACT_SIZE",
        "ARTIFACT_DIGEST",
        "ELF_HEADER",
        "ELF_TARGET",
        "MANIFEST_INVALID",
        "MANIFEST_BINDING",
        "INSTALL_NOT_ROOT",
        "INSTALL_TRANSITION_HELD",
        "INSTALL_PARENT",
        "INSTALL_BUSY",
        "INSTALL_TARGET_DIFFERS",
        "INSTALL_TREE_DIGEST",
        "INSTALL_TARGET_RACE",
        "INSTALL_IO",
        "LIST_PARENT",
        "INTAKE_PARENT",
        "INTAKE_FILE",
        "INTAKE_SIZE",
        "INTAKE_CHANGED",
        "INTAKE_IO",
        "INTAKE_RECORD",
        "INTAKE_BYTES",
        "INTAKE_DIGEST",
    }
)
# The deploy intake of deploy/router/trader_release.py (r4c hunk), copied as IMAGE names;
# test_intake_constants_equal_the_deploy_intake_producer binds every copy (lesson 10). The
# intake's gzip lower bound is GZIP_HEADER above (trader_release.CLI_GZIP_HEADER).
CLI_INTAKE: Final = "cli-intake"
CLI_BUNDLE: Final = "bundle.tar.gz"
CLI_RECORD: Final = "record.json"
CLI_PENDING: Final = "ROOT_INSTALL_PENDING"
_CLI_FIELDS: Final = frozenset(
    {"v", "provider", "version", "bundle_sha256", "bundle_bytes", "state"}
)
_RELEASES: Final = Path("/data/releases")
_INTAKE_OWNER: Final = 1003  # trader_release.DEPLOY_UID
_INTAKE_GROUP: Final = 1004  # trader_release.RELEASE_GROUP
_RELEASES_MODE: Final = 0o755  # entrypoint.sh provisions /data/releases:1003:1004:755
_INTAKE_DIRECTORY_MODE: Final = 0o750  # trader_release Directory.create
_INTAKE_FILE_MODE: Final = 0o640  # trader_release Directory.write default
_MAX_RECORD: Final = 4096
_RECORD_VERSION: Final = 1
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
_BIN_ROOT: Final = Path("/data/bin")
_BINARY_DIRECTORY: Final = "bin"
_STAGING_PREFIX: Final = ".staging-"
_STAGING_RANDOM_BYTES: Final = 16
_GZIP_MAGIC: Final = b"\x1f\x8b"
_GZIP_WINDOW: Final = 31
_BUNDLE_MARGIN: Final = 1024 * 1024
_BLOCK: Final = 512
_END_BLOCKS: Final = 2
_MEMBER_MODE: Final = 0o644
_USTAR_MAGIC: Final = b"ustar\x0000"
_REGULAR: Final = b"0"
_OCTAL_DIGITS: Final = b"01234567"
_MAX_MANIFEST: Final = 64 * 1024
_ELF_IDENT: Final = b"\x7fELF\x02\x01\x01"
_ELF_HEADER_BYTES: Final = 64
_ELF_MACHINE_AARCH64: Final = 183
_ELF_TYPES: Final = frozenset({2, 3})
_ELF_VERSION: Final = 1
_DIRECTORY_MODE: Final = 0o755
_FILE_MODE: Final = 0o555
_PRIVATE_MODE: Final = 0o700
_CREATE_MODE: Final = 0o600
_ANCESTOR_MODES: Final = frozenset({0o711, _DIRECTORY_MODE})
_PARENT_MODES: Final = frozenset({_DIRECTORY_MODE})
_RENAME_NOREPLACE: Final = 1
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
# Read-only, no-follow; O_NONBLOCK so a planted FIFO is opened and refused, never waited on.
_INTAKE_FILE_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


class CliInstallError(ValueError):
    """Fixed, data-free refusal: ``str()`` is exactly one code of REFUSALS."""

    def __init__(self, code: str, *, residue: tuple[str, ...] = ()) -> None:
        super().__init__(code)
        self.code = code
        # This run's own staging name it could not remove: physical cleanup debt.
        self.residue = residue


@dataclass(frozen=True, slots=True)
class ApprovedBundle:
    """One IMAGE-pinned approval row; nothing inside a bundle adds or changes one."""

    artifact_member: str
    binary_name: str
    artifact_bytes: int
    artifact_sha256: str
    tar_bytes: int
    tar_sha256: str
    installed_tree_sha256: str


@dataclass(frozen=True, slots=True)
class OllamaApprovedBundle(ApprovedBundle):
    """Ollama IMAGE row adds original-vendor provenance; it grants no approval by itself."""

    vendor_archive_bytes: int
    vendor_archive_sha256: str


@dataclass(frozen=True, slots=True)
class _OllamaEntry:
    path: str
    kind: str
    mode: int
    content: bytes = field(repr=False)
    target: str | None = None
    sha256: str | None = None

    def inventory(self) -> dict[str, object]:
        return {
            "path": self.path,
            "kind": self.kind,
            "mode": f"{self.mode:04o}",
            "bytes": len(self.content) if self.kind == "file" else 0,
            "sha256": self.sha256,
            "target": self.target,
        }

    def installed_row(self) -> list[object]:
        return [
            self.path,
            self.kind,
            self.mode,
            len(self.content) if self.kind == "file" else 0,
            self.sha256,
            self.target,
        ]


@dataclass(frozen=True, slots=True)
class VerifiedBundle:
    """Validated bytes returned by verify_bundle for this job's tree installation."""

    provider: str
    version: str
    tar_sha256: str
    artifact: bytes = field(repr=False)
    ollama_entries: tuple[_OllamaEntry, ...] = ()


# Approved official Claude Linux ARM64 binary 2.1.292 (the vendor pins of
# scripts/deploy/build_claude_bundle.py APPROVED_*) and the bundle identity the lane builder
# reported for it in two byte-identical builds (docs/evidence/phase-7/report.md, round 2).
_APPROVED: Final[Mapping[tuple[str, str], ApprovedBundle]] = MappingProxyType(
    {
        ("claude_cli", "2.1.292"): ApprovedBundle(
            artifact_member="artifact/claude_linux_arm64",
            binary_name="claude",
            artifact_bytes=250_798_072,
            artifact_sha256="24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0",
            tar_bytes=250_808_320,
            tar_sha256="ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576",
            installed_tree_sha256=(
                "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
            ),
        ),
    }
)


_OLLAMA_KEY: Final = ("ollama", "0.40.3")
_OLLAMA_MEMBER: Final = "artifact/ollama-linux-arm64-cpu.tar"
_OLLAMA_SOURCE: Final = (
    "https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst"
)
_OLLAMA_LOGICAL_FORMAT: Final = "trader.cli-tree.v2"
_OLLAMA_ARTIFACT_FORMAT: Final = "ollama-cpu-tar"
_OLLAMA_OUTPUT_CAP: Final = 512 * 1024 * 1024
_OLLAMA_MANIFEST_FIELDS: Final = frozenset(
    {
        "format",
        "provider",
        "version",
        "platform",
        "source_url",
        "artifact_path",
        "artifact_format",
        "artifact_bytes",
        "artifact_sha256",
        "member_name",
        "binary_bytes",
        "binary_sha256",
        "tree_format",
        "tree_inventory",
        "tree_sha256",
        "installed_tree_format",
        "candidate_installed_tree_inventory",
        "candidate_installed_tree_sha256",
        "installed_tree_measured",
        "qualification",
        "signature_verified",
        "executed",
        "installed",
        "vendor_archive_bytes",
        "vendor_archive_sha256",
    }
)


def _approved(provider: object, version: object) -> ApprovedBundle:
    if (
        type(provider) is not str
        or type(version) is not str
        or _TOKEN.fullmatch(provider) is None
        or _TOKEN.fullmatch(version) is None
    ):
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    row = _APPROVED.get((provider, version))
    if row is None:
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    if (provider, version) == _OLLAMA_KEY and (
        row.artifact_member != _OLLAMA_MEMBER
        or row.binary_name != "ollama"
        or not 0 < row.artifact_bytes <= _OLLAMA_OUTPUT_CAP
        or not 0 < row.tar_bytes <= _OLLAMA_OUTPUT_CAP
        or type(getattr(row, "vendor_archive_bytes", None)) is not int
        or getattr(row, "vendor_archive_bytes", 0) <= 0
        or type(getattr(row, "vendor_archive_sha256", None)) is not str
        or _SHA256_HEX.fullmatch(getattr(row, "vendor_archive_sha256", "")) is None
    ):
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    return row


def _bundle_bound(row: ApprovedBundle) -> int:
    """The largest bundle a row admits: its tar, one byte per tar block and a fixed margin."""
    bound = row.tar_bytes + row.tar_bytes // _BLOCK + _BUNDLE_MARGIN
    return min(bound, _OLLAMA_OUTPUT_CAP) if row.artifact_member == _OLLAMA_MEMBER else bound


def _gunzip(data: bytes, row: ApprovedBundle) -> bytes:
    """Return the payload of exactly one fixed-envelope gzip member, bounded by the pin."""
    if len(data) > _bundle_bound(row):
        raise CliInstallError("BUNDLE_SIZE")
    if data[: len(GZIP_HEADER)] != GZIP_HEADER:
        raise CliInstallError("GZIP_ENVELOPE")
    stream = zlib.decompressobj(wbits=_GZIP_WINDOW)
    try:
        payload = stream.decompress(data, row.tar_bytes + 1)
    except zlib.error:
        raise CliInstallError("GZIP_INVALID") from None
    if len(payload) > row.tar_bytes:
        raise CliInstallError("TAR_SIZE")
    if not stream.eof:
        raise CliInstallError("GZIP_TRUNCATED")
    if stream.unused_data.startswith(_GZIP_MAGIC):
        raise CliInstallError("GZIP_SECOND_MEMBER")
    if stream.unused_data:
        raise CliInstallError("GZIP_TRAILING_BYTES")
    return payload


def _octal(value: bytes) -> int:
    digits = value.rstrip(b" \0")
    if not digits or any(byte not in _OCTAL_DIGITS for byte in digits):
        raise CliInstallError("TAR_HEADER")
    return int(digits, 8)


def _header(block: bytes) -> tuple[bytes, int]:
    """Return the name field and size of one strict USTAR regular-file header."""
    if _octal(block[148:156]) != sum(block[:148]) + 8 * 0x20 + sum(block[156:]):
        raise CliInstallError("TAR_HEADER")
    if block[257:265] != _USTAR_MAGIC:
        raise CliInstallError("TAR_NOT_USTAR")
    if block[156:157] != _REGULAR:
        raise CliInstallError("TAR_MEMBER_TYPE")
    # Mode, uid, gid and mtime fixed; linkname, owner names, device numbers, prefix all NUL.
    if (
        _octal(block[100:108]) != _MEMBER_MODE
        or _octal(block[108:116]) != 0
        or _octal(block[116:124]) != 0
        or _octal(block[136:148]) != 0
        or block[157:257].strip(b"\0")
        or block[265:].strip(b"\0")
    ):
        raise CliInstallError("TAR_MEMBER_META")
    return block[:100].rstrip(b"\0"), _octal(block[124:136])


def _members(archive: bytes, row: ApprovedBundle) -> tuple[bytes, bytes]:
    """Parse exactly the two expected members in order; no tar library, no extraction."""
    if len(archive) % _BLOCK:
        raise CliInstallError("TAR_TRUNCATED")
    zero = bytes(_BLOCK)
    payloads: list[bytes] = []
    offset = 0
    for expected in (row.artifact_member.encode("ascii"), MANIFEST_MEMBER.encode("ascii")):
        block = archive[offset : offset + _BLOCK]
        if len(block) != _BLOCK:
            raise CliInstallError("TAR_TRUNCATED")
        if block == zero:
            raise CliInstallError("TAR_MEMBER_SET")
        name, size = _header(block)
        if name != expected:
            raise CliInstallError("TAR_MEMBER_SET")
        end = offset + _BLOCK + size
        if end > len(archive):
            raise CliInstallError("TAR_TRUNCATED")
        payloads.append(archive[offset + _BLOCK : end])
        offset = end + (-size % _BLOCK)
    tail = archive[offset:]
    if len(tail) < _END_BLOCKS * _BLOCK:
        raise CliInstallError("TAR_TRUNCATED")
    if tail[:_BLOCK] != zero:
        raise CliInstallError("TAR_MEMBER_SET")
    if tail.strip(b"\0"):
        raise CliInstallError("TAR_TRAILING_DATA")
    artifact, manifest = payloads
    return artifact, manifest


def _artifact(content: bytes, row: ApprovedBundle) -> None:
    if len(content) != row.artifact_bytes:
        raise CliInstallError("ARTIFACT_SIZE")
    if hashlib.sha256(content).hexdigest() != row.artifact_sha256:
        raise CliInstallError("ARTIFACT_DIGEST")
    if len(content) < _ELF_HEADER_BYTES or content[: len(_ELF_IDENT)] != _ELF_IDENT:
        raise CliInstallError("ELF_HEADER")
    kind, machine, version = struct.unpack_from("<HHI", content, 16)
    (header_size,) = struct.unpack_from("<H", content, 52)
    if (
        kind not in _ELF_TYPES
        or machine != _ELF_MACHINE_AARCH64
        or version != _ELF_VERSION
        or header_size != _ELF_HEADER_BYTES
    ):
        raise CliInstallError("ELF_TARGET")


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise CliInstallError("MANIFEST_INVALID")
    return result


def _no_number(_value: str) -> object:
    raise CliInstallError("MANIFEST_INVALID")


def _binding(raw: bytes, row: ApprovedBundle, provider: str, version: str) -> None:
    """The builder's manifest must name exactly this pinned row; it never selects one."""
    if not 0 < len(raw) <= _MAX_MANIFEST:
        raise CliInstallError("MANIFEST_INVALID")
    try:
        data = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise CliInstallError("MANIFEST_INVALID") from None
    if type(data) is not dict:
        raise CliInstallError("MANIFEST_INVALID")
    expected: dict[str, object] = {
        "format": BUNDLE_FORMAT,
        "provider": provider,
        "version": version,
        "artifact_path": row.artifact_member,
        "artifact_bytes": row.artifact_bytes,
        "artifact_sha256": row.artifact_sha256,
        "installed_tree_format": TREE_FORMAT,
        "candidate_installed_tree_sha256": row.installed_tree_sha256,
    }
    for key, value in expected.items():
        actual = data.get(key)
        if type(actual) is not type(value) or actual != value:
            raise CliInstallError("MANIFEST_BINDING")


def _ollama_header(entry: _OllamaEntry) -> bytes:
    header = tarfile.TarInfo(entry.path)
    header.mode = entry.mode
    header.type = {"dir": tarfile.DIRTYPE, "file": tarfile.REGTYPE, "symlink": tarfile.SYMTYPE}[
        entry.kind
    ]
    header.size = len(entry.content)
    header.linkname = entry.target or ""
    return header.tobuf(format=tarfile.USTAR_FORMAT, encoding="ascii", errors="strict")


def _ollama_entry(content: bytes, offset: int, path: str) -> tuple[_OllamaEntry, int]:
    block = content[offset : offset + _BLOCK]
    if len(block) != _BLOCK:
        raise CliInstallError("TAR_TRUNCATED")
    # Only the closed expected name determines kind/mode/target, never archive flags.
    kind = (
        "dir"
        if path in policy.OLLAMA_CPU_DIRECTORIES
        else "file"
        if path in policy.OLLAMA_CPU_FILES
        else "symlink"
    )
    mode = 0o555 if kind == "dir" else policy.OLLAMA_CPU_FILES[path] if kind == "file" else 0o777
    size = _octal(block[124:136])
    if (kind != "file" and size != 0) or (kind == "file" and size == 0):
        raise CliInstallError("TAR_MEMBER_META")
    end = offset + _BLOCK + size
    if end > len(content):
        raise CliInstallError("TAR_TRUNCATED")
    payload = content[offset + _BLOCK : end]
    target = policy.OLLAMA_CPU_LINKS[path] if kind == "symlink" else None
    digest = hashlib.sha256(payload).hexdigest() if kind == "file" else None
    entry = _OllamaEntry(path, kind, mode, payload, target, digest)
    if block != _ollama_header(entry):
        raise CliInstallError("TAR_MEMBER_META")
    if kind == "symlink":
        try:
            policy.ollama_link_leaf(path, cast("str", target))
        except helper.HelperError:
            raise CliInstallError("TAR_MEMBER_META") from None
    if kind == "file" and not path.endswith("_LICENSE"):
        _elf_cpu(payload)
    padded = end + (-size % _BLOCK)
    if content[end:padded].strip(b"\0"):
        raise CliInstallError("TAR_MEMBER_META")
    return entry, padded


def _ollama_entries(content: bytes, row: ApprovedBundle) -> tuple[_OllamaEntry, ...]:
    if len(content) != row.artifact_bytes:
        raise CliInstallError("ARTIFACT_SIZE")
    if hashlib.sha256(content).hexdigest() != row.artifact_sha256:
        raise CliInstallError("ARTIFACT_DIGEST")
    expected = sorted(
        set(policy.OLLAMA_CPU_DIRECTORIES)
        | set(policy.OLLAMA_CPU_FILES)
        | set(policy.OLLAMA_CPU_LINKS)
    )
    offset = 0
    entries: list[_OllamaEntry] = []
    for path in expected:
        entry, offset = _ollama_entry(content, offset, path)
        entries.append(entry)
    # Exactly the producer's two end blocks and standard USTAR record padding.
    end = offset + _END_BLOCKS * _BLOCK
    archive_size = end + (-end % tarfile.RECORDSIZE)
    if len(content) != archive_size:
        raise CliInstallError("TAR_TRUNCATED")
    if content[offset:].strip(b"\0"):
        raise CliInstallError("TAR_TRAILING_DATA")
    return tuple(entries)


def _elf_cpu(content: bytes) -> None:
    if len(content) < _ELF_HEADER_BYTES or content[: len(_ELF_IDENT)] != _ELF_IDENT:
        raise CliInstallError("ELF_HEADER")
    kind, machine, version = struct.unpack_from("<HHI", content, 16)
    (header_size,) = struct.unpack_from("<H", content, 52)
    if (
        kind not in _ELF_TYPES
        or machine != _ELF_MACHINE_AARCH64
        or version != _ELF_VERSION
        or header_size != _ELF_HEADER_BYTES
    ):
        raise CliInstallError("ELF_TARGET")


def _ollama_binding(raw: bytes, row: ApprovedBundle, entries: tuple[_OllamaEntry, ...]) -> None:
    if not 0 < len(raw) <= _MAX_MANIFEST:
        raise CliInstallError("MANIFEST_INVALID")
    try:
        data = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise CliInstallError("MANIFEST_INVALID") from None
    if type(data) is not dict:
        raise CliInstallError("MANIFEST_INVALID")
    inventory = [entry.inventory() for entry in entries]
    installed = [entry.installed_row() for entry in entries]
    logical = (
        json.dumps(
            {"format": _OLLAMA_LOGICAL_FORMAT, "entries": inventory},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("ascii")
        + b"\n"
    )
    installed_sha = hashlib.sha256(
        json.dumps(
            [policy.OLLAMA_TREE_FORMAT, installed], separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")
    ).hexdigest()
    binary = next(entry for entry in entries if entry.path == "bin/ollama")
    provenance = cast("OllamaApprovedBundle", row)
    expected = {
        "format": BUNDLE_FORMAT,
        "provider": _OLLAMA_KEY[0],
        "version": _OLLAMA_KEY[1],
        "platform": "linux-arm64",
        "source_url": _OLLAMA_SOURCE,
        "artifact_path": row.artifact_member,
        "artifact_format": _OLLAMA_ARTIFACT_FORMAT,
        "artifact_bytes": row.artifact_bytes,
        "artifact_sha256": row.artifact_sha256,
        "member_name": "bin/ollama",
        "binary_bytes": len(binary.content),
        "binary_sha256": binary.sha256,
        "tree_format": _OLLAMA_LOGICAL_FORMAT,
        "tree_inventory": inventory,
        "tree_sha256": hashlib.sha256(logical).hexdigest(),
        "installed_tree_format": policy.OLLAMA_TREE_FORMAT,
        "candidate_installed_tree_inventory": installed,
        "candidate_installed_tree_sha256": row.installed_tree_sha256,
        "installed_tree_measured": False,
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "vendor_archive_bytes": provenance.vendor_archive_bytes,
        "vendor_archive_sha256": provenance.vendor_archive_sha256,
    }
    # JSON type equality distinguishes bool/int in all nested inventory fields.
    if (
        set(data) != _OLLAMA_MANIFEST_FIELDS
        or json.dumps(data, sort_keys=True) != json.dumps(expected, sort_keys=True)
        or installed_sha != row.installed_tree_sha256
    ):
        raise CliInstallError("MANIFEST_BINDING")


def verify_bundle(data: bytes, provider: str, version: str) -> VerifiedBundle:
    """Verify one in-memory bundle against the IMAGE approval table; no filesystem effect."""
    if type(data) is not bytes:
        raise CliInstallError("BUNDLE_INPUT")
    row = _approved(provider, version)
    archive = _gunzip(data, row)
    tar_sha256 = hashlib.sha256(archive).hexdigest()
    if tar_sha256 != row.tar_sha256:
        raise CliInstallError("TAR_DIGEST")
    content, manifest = _members(archive, row)
    if (provider, version) == _OLLAMA_KEY:
        entries = _ollama_entries(content, row)
        _ollama_binding(manifest, row, entries)
        return VerifiedBundle(provider, version, tar_sha256, content, entries)
    _artifact(content, row)
    _binding(manifest, row, provider, version)
    return VerifiedBundle(provider, version, tar_sha256, content)


def _root() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise CliInstallError("INSTALL_NOT_ROOT")


def _cleanup_note(exc: BaseException, residue: tuple[str, ...]) -> None:
    """Keep the original failure and expose only this run's own leftover name."""
    if not residue:
        return
    if isinstance(exc, CliInstallError):
        exc.residue = tuple(dict.fromkeys((*exc.residue, *residue)))
    exc.add_note("CLI_INSTALL_CLEANUP_RESIDUE:" + json.dumps(residue, separators=(",", ":")))


def _mapped_error(code: str, original: BaseException) -> CliInstallError:
    """Retain cleanup notes when the public contract maps a raw I/O failure."""
    error = CliInstallError(code)
    for note in getattr(original, "__notes__", ()):
        error.add_note(note)
    return error


def _close_all(
    descriptors: Sequence[int], *, original: BaseException | None = None, code: str = "INSTALL_IO"
) -> None:
    """Attempt every owned close once; never retry an ambiguously closed numeric fd."""
    first = original
    failed = 0
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except BaseException as exc:  # noqa: BLE001 - retire all FDs, re-raise first after loop.
            if first is None:
                first = _mapped_error(code, exc) if isinstance(exc, OSError) else exc
            failed += 1
    if failed:
        if first is None:
            raise RuntimeError("CLI_INSTALL_RETIREMENT_STATE")
        for _ in range(failed):
            first.add_note("CLI_INSTALL_CLOSE_FAILED")
        if original is None:
            raise first


def _check_directory(descriptor: int, modes: frozenset[int], *, code: str) -> None:
    details = os.fstat(descriptor)
    if (
        not stat.S_ISDIR(details.st_mode)
        or details.st_uid != 0
        or stat.S_IMODE(details.st_mode) not in modes
    ):
        raise CliInstallError(code)


def _walk(path: Path, *, code: str) -> int:
    """Hold path through no-follow descriptors; retire each consumed ancestor once."""
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise CliInstallError(code)
    try:
        current = os.open("/", _DIRECTORY_FLAGS)
    except OSError:
        raise CliInstallError(code) from None
    try:
        for component in path.parts[1:]:
            _check_directory(current, _ANCESTOR_MODES, code=code)
            following = os.open(component, _DIRECTORY_FLAGS, dir_fd=current)
            previous, current = current, following
            _close_all((previous,), code=code)
    except OSError as exc:
        error = _mapped_error(code, exc)
        _close_all((current,), original=error, code=code)
        raise error from None
    except BaseException as exc:
        _close_all((current,), original=exc, code=code)
        raise
    return current


def _directory(path: Path, *, code: str) -> int:
    """Hold a root directory: _walk's ancestors, then the last component exactly root
    0755. The returned descriptor is the caller's to close."""
    current = _walk(path, code=code)
    try:
        _check_directory(current, _PARENT_MODES, code=code)
    except BaseException as exc:
        _close_all((current,), original=exc, code=code)
        raise
    return current


def _lock(descriptor: int) -> None:
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise CliInstallError("INSTALL_BUSY") from None


def _exists(directory: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _new_directory(parent: int, name: str, *, mode: int) -> int:
    """Exclusively create, hold, chmod and fsync one directory; the caller closes it."""
    os.mkdir(name, mode=_PRIVATE_MODE, dir_fd=parent)
    descriptor = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
    try:
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
        os.fsync(parent)
    except BaseException as exc:
        _close_all((descriptor,), original=exc)
        raise
    return descriptor


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(descriptor, view)
        if written <= 0:
            raise CliInstallError("INSTALL_IO")
        view = view[written:]


def _new_file(parent: int, name: str, data: bytes) -> None:
    """One exclusive no-follow file inside the private stage: written, 0555, fsynced."""
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        _CREATE_MODE,
        dir_fd=parent,
    )
    primary: BaseException | None = None
    try:
        _write_all(descriptor, data)
        os.fchmod(descriptor, _FILE_MODE)
        os.fsync(descriptor)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((descriptor,), original=primary)
    os.fsync(parent)


def _create_provider(bin_root: int, provider: str, state: _Run) -> None:
    """Create the durable root 0755 provider parent, or leave no partial one behind.

    The name was absent under the held flock, so a directory standing there after a failed
    creation (mkdir done, then open, fchmod, fsync or close failed, or an asynchronous
    exception arrived) is this run's own: it is removed with rmdir, which never removes a
    non-empty directory. A name it cannot remove is reported as cleanup residue, so a
    private 0700 leftover that refuses every later install is never silent.
    """
    try:
        _close_all((_new_directory(bin_root, provider, mode=_DIRECTORY_MODE),))
    except FileExistsError:
        raise  # Another writer's name, never this run's to remove.
    except BaseException:
        try:
            os.rmdir(provider, dir_fd=bin_root)
        except FileNotFoundError:
            pass  # mkdir itself failed: nothing was created.
        except BaseException:  # noqa: BLE001 - the creation failure stays the raised one.
            state.provider_residue = provider
        raise


def _provider(bin_root: int, provider: str, state: _Run) -> int:
    if not _exists(bin_root, provider):
        # A durable root 0755 parent once complete, never a temporary name.
        _create_provider(bin_root, provider, state)
    try:
        descriptor = os.open(provider, _DIRECTORY_FLAGS, dir_fd=bin_root)
    except OSError:
        raise CliInstallError("INSTALL_PARENT") from None
    try:
        _check_directory(descriptor, _PARENT_MODES, code="INSTALL_PARENT")
    except BaseException as exc:
        _close_all((descriptor,), original=exc)
        raise
    return descriptor


def _measure(path: Path, row: ApprovedBundle, *, code: str) -> str:
    """The protected IMAGE brain.cli.tree.v1 measurement must equal the pinned digest."""
    try:
        measured = policy.tree_sha256(path)
    except helper.HelperError:
        raise CliInstallError(code) from None
    if measured != row.installed_tree_sha256:
        raise CliInstallError(code)
    return measured


def _rename_new(directory: int, source: str, target: str) -> None:
    """Linux atomic no-replace publication; never an overwrite fallback."""
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise CliInstallError("INSTALL_IO") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    result = rename(
        directory, source.encode("ascii"), directory, target.encode("ascii"), _RENAME_NOREPLACE
    )
    if result != 0:
        if ctypes.get_errno() == errno.EEXIST:
            raise CliInstallError("INSTALL_TARGET_RACE")
        raise CliInstallError("INSTALL_IO")


@dataclass(slots=True)
class _Run:
    """Descriptors one install run holds and the staging name it owns until published.

    provider_residue names a provider directory whose creation failed part-way and that
    this run could not remove again (a name under /data/bin, never under the provider).
    """

    held: list[int] = field(default_factory=list)
    provider: int = -1
    stage: str | None = None
    provider_residue: str | None = None
    ollama_stage: bool = False
    ollama_publication: str = "NOT_PUBLISHED"
    ollama_result: dict[str, object] | None = None


def _stage(
    provider: int, stage: str, verified: VerifiedBundle, row: ApprovedBundle, state: _Run
) -> None:
    """Build bin 0755 and bin/<binary> 0555 inside this run's own private staging directory."""
    state.provider = provider
    state.stage = stage  # Uniquely named, so cleanup may remove it from the first syscall on.
    try:
        stage_fd = _new_directory(provider, stage, mode=_PRIVATE_MODE)
    except FileExistsError:
        state.stage = None  # An existing name is never this run's to remove.
        raise
    state.held.append(stage_fd)
    directory = _new_directory(stage_fd, _BINARY_DIRECTORY, mode=_PRIVATE_MODE)
    state.held.append(directory)
    _new_file(directory, row.binary_name, verified.artifact)
    os.fchmod(directory, _DIRECTORY_MODE)
    os.fsync(directory)
    os.fchmod(stage_fd, _DIRECTORY_MODE)
    os.fsync(stage_fd)
    os.fsync(provider)


def _ollama_new_file(parent: int, name: str, entry: _OllamaEntry) -> None:
    """Write one verified CPU file into the private stage with its immutable mode."""
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        _CREATE_MODE,
        dir_fd=parent,
    )
    primary: BaseException | None = None
    try:
        _write_all(descriptor, entry.content)
        os.fchmod(descriptor, entry.mode)
        os.fsync(descriptor)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((descriptor,), original=primary)


def _stage_ollama(provider: int, stage: str, verified: VerifiedBundle, state: _Run) -> None:
    """Prepare only the fixed CPU layout; public v2 publication remains held.

    All names and literal links come from the protected policy. Content and modes were
    already validated once by verify_bundle; staging does not parse or rehash the bundle.
    """
    state.provider = provider
    state.stage = stage
    state.ollama_stage = True
    try:
        stage_fd = _new_directory(provider, stage, mode=_PRIVATE_MODE)
    except FileExistsError:
        state.stage = None
        raise
    state.held.append(stage_fd)
    directories = {"": stage_fd}
    for path in policy.OLLAMA_CPU_DIRECTORIES:
        parent, _, name = path.rpartition("/")
        descriptor = _new_directory(directories[parent], name, mode=_PRIVATE_MODE)
        state.held.append(descriptor)
        directories[path] = descriptor
    entries = {entry.path: entry for entry in verified.ollama_entries}
    for path in policy.OLLAMA_CPU_FILES:
        parent, _, name = path.rpartition("/")
        _ollama_new_file(directories[parent], name, entries[path])
    for path, target in policy.OLLAMA_CPU_LINKS.items():
        parent, _, name = path.rpartition("/")
        os.symlink(target, name, dir_fd=directories[parent])
    for path in reversed(("", *policy.OLLAMA_CPU_DIRECTORIES)):
        descriptor = directories[path]
        os.fchmod(descriptor, _FILE_MODE)
        os.fsync(descriptor)
    os.fsync(provider)


def _report(status: str, verified: VerifiedBundle, measured: str) -> dict[str, object]:
    return {
        "status": status,
        "provider": verified.provider,
        "version": verified.version,
        "target_root": str(_BIN_ROOT / verified.provider / verified.version),
        "tar_sha256": verified.tar_sha256,
        "installed_tree_format": TREE_FORMAT,
        "installed_tree_sha256": measured,
        "installed_tree_measured": True,
        "activated": False,
        "executed": False,
    }


def _measure_ollama(path: Path, row: ApprovedBundle, *, code: str) -> str:
    """The actual protected v2 measurement, selected only by the fixed IMAGE key."""
    try:
        measured = policy.installed_tree_sha256(path, *_OLLAMA_KEY)
    except helper.HelperError as exc:
        raise _mapped_error(code, exc) from None
    if measured != row.installed_tree_sha256:
        raise CliInstallError(code)
    return measured


def _report_ollama(status: str, verified: VerifiedBundle, measured: str) -> dict[str, object]:
    result = _report(status, verified, measured)
    result["installed_tree_format"] = policy.OLLAMA_TREE_FORMAT
    return result


def _publish_ollama(
    bin_root: int, verified: VerifiedBundle, row: ApprovedBundle, state: _Run
) -> tuple[str, str]:
    """Private CPU publication mechanics; this function grants no transition admission.

    The public installer remains held. The future protected caller must already own its
    installation namespace. A failed/ambiguous rename or parent sync never removes a
    target; its publication state stays visible on the owning failure.
    """
    if (verified.provider, verified.version) != _OLLAMA_KEY:
        raise CliInstallError("BUNDLE_INPUT")
    provider = _provider(bin_root, verified.provider, state)
    state.provider = provider
    state.held.append(provider)
    directory = _BIN_ROOT / verified.provider
    if _exists(provider, verified.version):
        measured = _measure_ollama(directory / verified.version, row, code="INSTALL_TARGET_DIFFERS")
        state.ollama_result = _report_ollama("CLI_TREE_ALREADY_INSTALLED", verified, measured)
        state.ollama_publication = "EXISTING_VERIFIED_UNCONFIRMED"
        os.fsync(provider)
        state.ollama_publication = "DURABLE"
        return "CLI_TREE_ALREADY_INSTALLED", measured
    stage = _STAGING_PREFIX + verified.version + "-" + secrets.token_hex(_STAGING_RANDOM_BYTES)
    _stage_ollama(provider, stage, verified, state)
    measured = _measure_ollama(directory / stage, row, code="INSTALL_TREE_DIGEST")
    state.ollama_result = _report_ollama("CLI_TREE_INSTALLED", verified, measured)
    state.ollama_publication = "RENAME_UNCONFIRMED"
    try:
        _rename_new(provider, stage, verified.version)
    except CliInstallError:
        # The original primitive reports a syscall refusal before publication. An
        # asynchronous exception instead leaves RENAME_UNCONFIRMED, even if it moved.
        state.ollama_publication = "NOT_PUBLISHED"
        raise
    state.stage = None
    state.ollama_publication = "PUBLISHED_UNCONFIRMED"
    os.fsync(provider)
    state.ollama_publication = "DURABLE"
    return "CLI_TREE_INSTALLED", measured


def _ollama_failure_facts(error: BaseException, state: _Run) -> None:
    """Retain publication debt and any completed result without replacing the primary."""
    error.add_note("CLI_INSTALL_OLLAMA_PUBLICATION:" + state.ollama_publication)
    if state.ollama_publication == "DURABLE" and state.ollama_result is not None:
        error.add_note(
            "CLI_INSTALL_COMPLETED_RESULT:"
            + json.dumps(state.ollama_result, sort_keys=True, separators=(",", ":"))
        )


def _publish(
    bin_root: int, verified: VerifiedBundle, row: ApprovedBundle, state: _Run
) -> tuple[str, str]:
    """Return the status and measured digest; an existing target is never written."""
    provider = _provider(bin_root, verified.provider, state)
    state.held.append(provider)
    directory = _BIN_ROOT / verified.provider
    if _exists(provider, verified.version):
        measured = _measure(directory / verified.version, row, code="INSTALL_TARGET_DIFFERS")
        return "CLI_TREE_ALREADY_INSTALLED", measured
    stage = _STAGING_PREFIX + verified.version + "-" + secrets.token_hex(_STAGING_RANDOM_BYTES)
    _stage(provider, stage, verified, row, state)
    # The job's one measurement: the complete staged tree, before the atomic rename.
    measured = _measure(directory / stage, row, code="INSTALL_TREE_DIGEST")
    _rename_new(provider, stage, verified.version)
    state.stage = None  # Published: the verified tree is no longer a temporary name.
    os.fsync(provider)
    return "CLI_TREE_INSTALLED", measured


def _remove_name(directory: int, name: str, *, is_directory: bool) -> None:
    """Remove one fixed name this run creates in its stage; an absent name is retired."""
    with suppress(FileNotFoundError):
        if is_directory:
            os.rmdir(name, dir_fd=directory)
        else:
            os.unlink(name, dir_fd=directory)


def _clear_stage(stage_fd: int, binary: str) -> None:
    """Remove bin/<binary> and bin, the only names this run creates inside its stage."""
    try:
        directory = os.open(_BINARY_DIRECTORY, _DIRECTORY_FLAGS, dir_fd=stage_fd)
    except FileNotFoundError:
        return
    primary: BaseException | None = None
    try:
        _remove_name(directory, binary, is_directory=False)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((directory,), original=primary)
    _remove_name(stage_fd, _BINARY_DIRECTORY, is_directory=True)


def _remove_stage(provider: int, stage: str, binary: str) -> bool:
    """Remove this run's own staging tree; False keeps it as visible cleanup debt.

    Any entry this run did not create keeps the staging directory in place.
    """
    try:
        stage_fd = os.open(stage, _DIRECTORY_FLAGS, dir_fd=provider)
    except FileNotFoundError:
        return True  # Never created, or already published by the rename.
    except OSError:
        return False
    primary: BaseException | None = None
    try:
        _clear_stage(stage_fd, binary)
    except OSError as exc:
        primary = exc
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((stage_fd,), original=primary)
    if primary is not None:
        return False
    try:
        os.rmdir(stage, dir_fd=provider)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def _clear_ollama_directory(directory: int, prefix: str) -> None:
    """Retire only fixed names in this run's owned private CPU stage, never unknown names."""
    os.fchmod(directory, _PRIVATE_MODE)
    for path in (*policy.OLLAMA_CPU_FILES, *policy.OLLAMA_CPU_LINKS):
        parent, _, name = path.rpartition("/")
        if parent == prefix:
            _remove_name(directory, name, is_directory=False)
    for path in reversed(policy.OLLAMA_CPU_DIRECTORIES):
        parent, _, name = path.rpartition("/")
        if parent != prefix:
            continue
        try:
            child = os.open(name, _DIRECTORY_FLAGS, dir_fd=directory)
        except FileNotFoundError:
            continue
        primary: BaseException | None = None
        try:
            _clear_ollama_directory(child, path)
        except BaseException as exc:
            primary = exc
            raise
        finally:
            _close_all((child,), original=primary)
        _remove_name(directory, name, is_directory=True)
    os.fsync(directory)


def _remove_ollama_stage(provider: int, stage: str) -> bool:
    """Clean the owned CPU stage; interruption, unknown entries and failed closes stay debt."""
    try:
        descriptor = os.open(stage, _DIRECTORY_FLAGS, dir_fd=provider)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    primary: BaseException | None = None
    try:
        _clear_ollama_directory(descriptor, "")
    except OSError as exc:
        primary = exc
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((descriptor,), original=primary)
    if primary is not None:
        return False
    try:
        os.rmdir(stage, dir_fd=provider)
        os.fsync(provider)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def _cleanup(state: _Run, binary: str, original: BaseException) -> tuple[str, ...]:
    """Best-effort removal of this run's own staging tree; what stays is visible debt.

    A provider whose creation failed part-way and stayed is debt too; it fails before any
    staging name exists, so the two never occur in one run.
    """
    if state.provider_residue is not None:
        return (state.provider_residue,)
    if state.stage is None:
        return ()
    try:
        removed = (
            _remove_ollama_stage(state.provider, state.stage)
            if state.ollama_stage
            else _remove_stage(state.provider, state.stage, binary)
        )
    except BaseException:  # noqa: BLE001 - the original failure stays the raised one.
        original.add_note("CLI_INSTALL_REMOVE_FAILED")
        removed = False
    return () if removed else (state.stage,)


def _tree_transaction(verified: VerifiedBundle, row: ApprovedBundle) -> dict[str, object]:
    """Shared private mechanics, not an admission API or an alternative installer.

    v1 retains its original lock and transaction. The private v2 branch is exercised
    only under synthetic owned custody until the actual P6 admission fact exists.
    """
    bin_root = _directory(_BIN_ROOT, code="INSTALL_PARENT")
    state = _Run()
    ollama = (verified.provider, verified.version) == _OLLAMA_KEY
    primary: BaseException | None = None
    try:
        if ollama:
            status, measured = _publish_ollama(bin_root, verified, row, state)
        else:
            _lock(bin_root)
            status, measured = _publish(bin_root, verified, row, state)
    except CliInstallError as exc:
        primary = exc
        _cleanup_note(exc, _cleanup(state, row.binary_name, exc))
        if ollama:
            _ollama_failure_facts(exc, state)
        raise
    except OSError as exc:
        primary = _mapped_error("INSTALL_IO", exc)
        _cleanup_note(primary, _cleanup(state, row.binary_name, primary))
        if ollama:
            _ollama_failure_facts(primary, state)
        raise primary from None
    except BaseException as exc:
        primary = exc
        _cleanup_note(exc, _cleanup(state, row.binary_name, exc))
        if ollama:
            _ollama_failure_facts(exc, state)
        raise
    finally:
        # A failed close after a successful publish is still a refusal, never success.
        try:
            _close_all((*reversed(state.held), bin_root), original=primary)
        except BaseException as exc:
            if ollama and primary is not None:
                primary.add_note("CLI_INSTALL_RETIREMENT_UNCONFIRMED")
                raise primary from None
            if ollama:
                _ollama_failure_facts(exc, state)
            raise
    return (
        cast("dict[str, object]", state.ollama_result)
        if ollama
        else _report(status, verified, measured)
    )


def install_tree(verified: VerifiedBundle) -> dict[str, object]:
    """Install one immutable root tree; preserve the first failure and any cleanup debt."""
    _root()
    row = _APPROVED[(verified.provider, verified.version)]
    if (verified.provider, verified.version) == policy.OLLAMA_CPU_KEY:
        # No trusted cold-IMAGE/old-generation retirement proof exists on this base yet.
        # Private v2 mechanics cannot authorize the public transition.
        raise CliInstallError("INSTALL_TRANSITION_HELD")
    return _tree_transaction(verified, row)


def _listed(target: Path, row: ApprovedBundle) -> tuple[str, str | None]:
    try:
        target.lstat()
    except FileNotFoundError:
        return "ABSENT", None
    except OSError:
        return "REFUSED", None
    try:
        measured = policy.tree_sha256(target)
    except (helper.HelperError, OSError):
        return "REFUSED", None
    return ("INSTALLED" if measured == row.installed_tree_sha256 else "DIFFERS"), measured


def _listed_ollama(target: Path, row: ApprovedBundle) -> tuple[str, str | None]:
    try:
        target.lstat()
    except FileNotFoundError:
        return "ABSENT", None
    except OSError:
        return "REFUSED", None
    try:
        measured = policy.installed_tree_sha256(target, *_OLLAMA_KEY)
    except (helper.HelperError, OSError):
        return "REFUSED", None
    return ("INSTALLED" if measured == row.installed_tree_sha256 else "DIFFERS"), measured


def list_installed() -> dict[str, object]:
    """Read-only cli-list DATA for every IMAGE-approved row; never repairs or removes."""
    _close_all((_directory(_BIN_ROOT, code="LIST_PARENT"),), code="LIST_PARENT")
    rows: list[dict[str, object]] = []
    for provider, version in sorted(_APPROVED):
        target = _BIN_ROOT / provider / version
        listed = _listed_ollama if (provider, version) == _OLLAMA_KEY else _listed
        state, measured = listed(target, _APPROVED[(provider, version)])
        rows.append(
            {
                "provider": provider,
                "version": version,
                "target_root": str(target),
                "state": state,
                "installed_tree_sha256": measured,
            }
        )
    return {"format": LIST_FORMAT, "rows": rows}


@dataclass(frozen=True, slots=True)
class _IntakeRecord:
    """The bundle identity a deploy record claims: advisory DATA, never an approval."""

    bundle_sha256: str
    bundle_bytes: int


def _canonical_record(data: dict[str, object]) -> bytes:
    """The exact bytes trader_release ``_cli_write`` writes for this record."""
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _intake_record(raw: bytes, provider: str, version: str, row: ApprovedBundle) -> _IntakeRecord:
    """Pure: the closed, canonical ROOT_INSTALL_PENDING record of exactly this request."""
    try:
        data = json.loads(raw.decode("ascii"))
    except (ValueError, RecursionError):  # UnicodeDecodeError and JSONDecodeError included
        raise CliInstallError("INTAKE_RECORD") from None
    if type(data) is not dict or set(data) != _CLI_FIELDS:
        raise CliInstallError("INTAKE_RECORD")
    digest, size = data["bundle_sha256"], data["bundle_bytes"]
    if (
        type(data["v"]) is not int
        or data["v"] != _RECORD_VERSION
        or data["provider"] != provider
        or data["version"] != version
        or data["state"] != CLI_PENDING
        or type(digest) is not str
        or _SHA256_HEX.fullmatch(digest) is None
        or type(size) is not int
        or not len(GZIP_HEADER) < size <= _bundle_bound(row)
    ):
        raise CliInstallError("INTAKE_RECORD")
    if raw != _canonical_record(data):
        raise CliInstallError("INTAKE_RECORD")
    return _IntakeRecord(digest, size)


def _intake_binding(data: bytes, record: _IntakeRecord) -> None:
    """Pure: the bundle bytes read are the ones the record names, by size, then SHA256."""
    if len(data) != record.bundle_bytes:
        raise CliInstallError("INTAKE_BYTES")
    if hashlib.sha256(data).hexdigest() != record.bundle_sha256:
        raise CliInstallError("INTAKE_DIGEST")


def _deploy_owned(details: os.stat_result, kind: int, mode: int, *, code: str) -> None:
    """Exactly what the deploy intake writes: deploy 1003, group 1004, this type and mode,
    and a single link for a file."""
    if (
        stat.S_IFMT(details.st_mode) != kind
        or details.st_uid != _INTAKE_OWNER
        or details.st_gid != _INTAKE_GROUP
        or stat.S_IMODE(details.st_mode) != mode
        or (kind == stat.S_IFREG and details.st_nlink != 1)
    ):
        raise CliInstallError(code)


def _intake_open(parent: int, name: str, flags: int, *, code: str) -> int:
    try:
        return os.open(name, flags, dir_fd=parent)
    except OSError:
        raise CliInstallError(code) from None


def _intake_directory(parent: int, name: str, held: list[int]) -> int:
    descriptor = _intake_open(parent, name, _DIRECTORY_FLAGS, code="INTAKE_PARENT")
    held.append(descriptor)
    _deploy_owned(os.fstat(descriptor), stat.S_IFDIR, _INTAKE_DIRECTORY_MODE, code="INTAKE_PARENT")
    return descriptor


def _stamp(details: os.stat_result) -> tuple[int, ...]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_mode,
        details.st_uid,
        details.st_gid,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _read_held(descriptor: int, size: int) -> bytes:
    """At most size + 1 bytes, read only through the held descriptor."""
    with os.fdopen(descriptor, "rb", closefd=False) as stream:
        return stream.read(size + 1)


def _read_intake_file(descriptor: int, maximum: int) -> bytes:
    before = os.fstat(descriptor)
    _deploy_owned(before, stat.S_IFREG, _INTAKE_FILE_MODE, code="INTAKE_FILE")
    if before.st_size > maximum:
        raise CliInstallError("INTAKE_SIZE")
    data = _read_held(descriptor, before.st_size)
    if _stamp(os.fstat(descriptor)) != _stamp(before):
        raise CliInstallError("INTAKE_CHANGED")
    return data


def _intake_file(directory: int, name: str, maximum: int) -> bytes:
    """One deploy-written intake file, read through its held no-follow descriptor."""
    descriptor = _intake_open(directory, name, _INTAKE_FILE_FLAGS, code="INTAKE_FILE")
    primary: BaseException | None = None
    try:
        data = _read_intake_file(descriptor, maximum)
    except BaseException as exc:
        primary = exc
        raise
    else:
        return data
    finally:
        _close_all((descriptor,), original=primary, code="INTAKE_IO")


def _read_intake(provider: str, version: str, row: ApprovedBundle) -> bytes:
    """The bundle bytes of /data/releases/cli-intake/<provider>/<version>, bound to its
    record; every directory and file held through no-follow descriptors, nothing written."""
    held: list[int] = []
    primary: BaseException | None = None
    try:
        current = _walk(_RELEASES, code="INTAKE_PARENT")
        held.append(current)
        _deploy_owned(os.fstat(current), stat.S_IFDIR, _RELEASES_MODE, code="INTAKE_PARENT")
        for name in (CLI_INTAKE, provider, version):
            current = _intake_directory(current, name, held)
        raw = _intake_file(current, CLI_RECORD, _MAX_RECORD)
        record = _intake_record(raw, provider, version, row)
        data = _intake_file(current, CLI_BUNDLE, _bundle_bound(row))
        _intake_binding(data, record)
    except OSError as exc:
        primary = _mapped_error("INTAKE_IO", exc)
        raise primary from None
    except BaseException as exc:
        primary = exc
        raise
    else:
        return data
    finally:
        _close_all(tuple(reversed(held)), original=primary, code="INTAKE_IO")


def install_from_intake(provider: str, version: str) -> dict[str, object]:
    """Root install of one deploy intake: euid 0 first, then the untrusted intake read,
    then verify_bundle against the IMAGE pin (the only authority) and install_tree."""
    _root()
    row = _approved(provider, version)
    data = _read_intake(provider, version, row)
    return install_tree(verify_bundle(data, provider, version))
