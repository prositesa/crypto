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
canonical serialisation is pinned without importing that laptop builder. The IMAGE row
selects one closed layout: the original raw ELF, one vendor tgz containing one ELF, or
Grok's exact four outer members (two pinned vendor archives, decoded ELF and manifest).
No bundle selects a layout or supplies an approval. Each path checks raw size/SHA256 and a static
ELF64 little-endian AArch64 header, read and never executed; and the embedded manifest's
binding to the same row. Every refusal is one closed code of REFUSALS; no refusal carries
bundle bytes, member names or JSON.

install_tree(verified) is root-only: euid 0 is checked before any filesystem effect. Under
the fixed root /data/bin (root 0755 parents, held through no-follow descriptors and one
flock) it builds bin 0755 and bin/<binary> 0555, root-owned and fsynced, in a private
staging directory with no-follow O_EXCL descriptors, measures it with the protected sibling
brain_root_policy.tree_sha256 (the versioned brain.cli.tree.v1 algorithm), requires the
pinned installed-tree digest, publishes it to /data/bin/<provider>/<version> with an atomic
no-replace rename and measures it again. It never overwrites: an existing target is
accepted only when its measured digest equals the pin. On failure it removes only the
names it created and recorded, while they are still the same inodes.

list_installed() is the read-only cli-list DATA.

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

The root invocation point is HELD, a Root decision: install_from_handoff() and the
``install`` command refuse with CLI_INSTALL_HANDOFF_HELD, and nothing here calls
install_from_intake. Activation, the current link, any ai-uid ownership and execution of
the CLI are out of scope and never performed here.
"""

from __future__ import annotations

import argparse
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
import zlib
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, NoReturn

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
HELD_CODE: Final = "CLI_INSTALL_HANDOFF_HELD"
REFUSALS: Final = frozenset(
    {
        "BUNDLE_INPUT",
        "BUNDLE_NOT_APPROVED",
        "APPROVED_ROW",
        "LAYOUT_UNKNOWN",
        "INNER_ARCHIVE",
        "INNER_SIZE",
        "INNER_MEMBER",
        "AUXILIARY_PIN",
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
        "INSTALL_INPUT",
        "INSTALL_NOT_ROOT",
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
        HELD_CODE,
    }
)
# The deploy intake of deploy/router/trader_release.py (r4c hunk), copied as IMAGE names;
# test_intake_constants_equal_the_deploy_intake_producer binds every copy (lesson 10).
CLI_INTAKE: Final = "cli-intake"
CLI_BUNDLE: Final = "bundle.tar.gz"
CLI_RECORD: Final = "record.json"
CLI_PENDING: Final = "ROOT_INSTALL_PENDING"
CLI_GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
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
        # Names this run created and recorded but could not remove: physical cleanup debt.
        self.residue = residue


class CliInstallHeldError(CliInstallError):
    """The Root-owned invocation point or bundle handoff is not released."""


@dataclass(frozen=True, slots=True)
class ArchivePin:
    """An exact auxiliary member pin held only by the protected IMAGE row."""

    member: str
    size: int
    sha256: str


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
    layout: str = "RAW_ELF"
    raw_binary_bytes: int | None = None
    raw_binary_sha256: str | None = None
    inner_member: str | None = None
    auxiliary: tuple[ArchivePin, ...] = ()


@dataclass(frozen=True, slots=True)
class VerifiedBundle:
    """Issued by verify_bundle; install_tree rechecks it against the same pinned row."""

    provider: str
    version: str
    tar_sha256: str
    artifact: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class _Created:
    """One name this run created: removed on failure only while it is still this inode."""

    directory: int
    name: str
    device: int | None
    inode: int | None
    is_directory: bool
    published_name: str | None = None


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
    _validate_row(row, provider, version)
    return row


_SINGLE_LAYOUTS: Final = {
    ("agy_cli", "1.4.10"): ("artifact/cli_linux_arm64.tar.gz", "antigravity", "agy"),
    ("kimi_cli", "2.1.1"): ("artifact/kimi-code-linux-arm64.tar.gz", "kimi", "kimi"),
    ("codex_cli", "0.162.1"): (
        "artifact/codex-aarch64-unknown-linux-musl.tar.gz",
        "codex-aarch64-unknown-linux-musl",
        "codex",
    ),
    ("copilot_cli", "1.0.95"): ("artifact/copilot-linux-arm64.tar.gz", "copilot", "copilot"),
}
_GROK_MEMBERS: Final = ("artifact/grok-1.0.52.tgz", "artifact/grok-linux-arm64-1.0.52.tgz")
_GROK_BINARY: Final = "artifact/grok-linux-arm64.elf"
_INNER_OVERHEAD: Final = 24 * 512


def _valid_pin(size: object, digest: object) -> bool:
    return (
        type(size) is int
        and 0 < size <= 512 * 1024 * 1024
        and type(digest) is str
        and _SHA256_HEX.fullmatch(digest) is not None
    )


def _validate_row(row: object, provider: str, version: str) -> None:
    """Validate IMAGE data before any parsing; a carried manifest cannot select a layout."""
    if type(row) is not ApprovedBundle:
        raise CliInstallError("APPROVED_ROW")
    if (
        type(row.binary_name) is not str
        or _TOKEN.fullmatch(row.binary_name) is None
        or not _valid_pin(row.artifact_bytes, row.artifact_sha256)
        or not _valid_pin(row.tar_bytes, row.tar_sha256)
        or type(row.installed_tree_sha256) is not str
        or _SHA256_HEX.fullmatch(row.installed_tree_sha256) is None
        or type(row.auxiliary) is not tuple
    ):
        raise CliInstallError("APPROVED_ROW")
    if type(row.layout) is not str:
        raise CliInstallError("LAYOUT_UNKNOWN")
    if row.layout == "RAW_ELF":
        if (
            type(row.artifact_member) is not str
            or row.artifact_member != "artifact/" + row.artifact_member.removeprefix("artifact/")
            or _TOKEN.fullmatch(row.artifact_member.removeprefix("artifact/")) is None
            or row.raw_binary_bytes is not None
            or row.raw_binary_sha256 is not None
            or row.inner_member is not None
            or row.auxiliary
        ):
            raise CliInstallError("APPROVED_ROW")
        return
    if (
        not _valid_pin(row.raw_binary_bytes, row.raw_binary_sha256)
        or row.raw_binary_bytes is None
        or row.raw_binary_bytes < _ELF_HEADER_BYTES
        or type(row.artifact_member) is not str
        or type(row.inner_member) is not str
    ):
        raise CliInstallError("APPROVED_ROW")
    if row.layout == "SINGLE_MEMBER_TGZ":
        expected = _SINGLE_LAYOUTS.get((provider, version))
        if (
            expected is None
            or (row.artifact_member, row.inner_member, row.binary_name) != expected
            or row.auxiliary
        ):
            raise CliInstallError("APPROVED_ROW")
        return
    if row.layout != "GROK_DECODED_FOUR_MEMBER":
        raise CliInstallError("LAYOUT_UNKNOWN")
    _validate_grok_row(row, provider, version)


def _validate_grok_row(row: ApprovedBundle, provider: str, version: str) -> None:
    if (
        provider != "grok_cli"
        or version != "1.0.52"
        or row.binary_name != "grok"
        or row.inner_member != _GROK_BINARY
        or row.artifact_member != _GROK_MEMBERS[1]
        or len(row.auxiliary) != len(_GROK_MEMBERS)
    ):
        raise CliInstallError("APPROVED_ROW")
    for pin, name in zip(row.auxiliary, _GROK_MEMBERS, strict=True):
        if (
            type(pin) is not ArchivePin
            or type(pin.member) is not str
            or pin.member != name
            or not _valid_pin(pin.size, pin.sha256)
        ):
            raise CliInstallError("APPROVED_ROW")
    if (row.artifact_bytes, row.artifact_sha256) != (
        row.auxiliary[1].size,
        row.auxiliary[1].sha256,
    ):
        raise CliInstallError("APPROVED_ROW")


def _raw_pin(row: ApprovedBundle) -> tuple[int, str]:
    if row.layout == "RAW_ELF":
        return row.artifact_bytes, row.artifact_sha256
    if row.raw_binary_bytes is None or row.raw_binary_sha256 is None:
        raise CliInstallError("APPROVED_ROW")
    return row.raw_binary_bytes, row.raw_binary_sha256


def _single_binary(content: bytes, row: ApprovedBundle) -> bytes:
    """Decode one trusted vendor tgz in memory, never tarfile.extract or filesystem writes."""
    raw_size, _ = _raw_pin(row)
    limit = raw_size + _INNER_OVERHEAD
    stream = zlib.decompressobj(wbits=_GZIP_WINDOW)
    try:
        archive = stream.decompress(content, limit + 1)
    except zlib.error:
        raise CliInstallError("INNER_ARCHIVE") from None
    if len(archive) > limit:
        raise CliInstallError("INNER_SIZE")
    if not stream.eof or stream.unused_data or len(archive) < _BLOCK:
        raise CliInstallError("INNER_ARCHIVE")
    header = archive[:_BLOCK]
    magic = header[257:265]
    if (
        _octal(header[148:156]) != sum(header[:148]) + 8 * 0x20 + sum(header[156:])
        or magic not in {_USTAR_MAGIC, b"ustar  \0"}
        or header[156:157] not in {_REGULAR, b"\0"}
        or header[:100] != str(row.inner_member).encode("ascii").ljust(100, b"\0")
        or header[157:257].strip(b"\0")
        or (magic == _USTAR_MAGIC and header[345:500].strip(b"\0"))
        or _octal(header[100:108]) != _DIRECTORY_MODE
        or _octal(header[124:136]) != raw_size
    ):
        raise CliInstallError("INNER_MEMBER")
    end = _BLOCK + raw_size
    offset = end + (-raw_size % _BLOCK)
    if len(archive) % _BLOCK or len(archive) < offset + 2 * _BLOCK or archive[end:].strip(b"\0"):
        raise CliInstallError("INNER_ARCHIVE")
    return archive[_BLOCK:end]


def _layout_members(archive: bytes, row: ApprovedBundle) -> tuple[bytes, bytes]:
    """Return verified raw binary plus manifest while keeping the old RAW parser exact."""
    if row.layout == "RAW_ELF":
        return _members(archive, row)
    if row.layout == "SINGLE_MEMBER_TGZ":
        vendor, manifest = _members(archive, row)
        if (
            len(vendor) != row.artifact_bytes
            or hashlib.sha256(vendor).hexdigest() != row.artifact_sha256
        ):
            raise CliInstallError("ARTIFACT_DIGEST")
        return _single_binary(vendor, row), manifest
    names = tuple(sorted((*_GROK_MEMBERS, _GROK_BINARY, MANIFEST_MEMBER)))
    payloads: dict[str, bytes] = {}
    offset = 0
    for name in names:
        header = archive[offset : offset + _BLOCK]
        if len(header) != _BLOCK:
            raise CliInstallError("TAR_TRUNCATED")
        found, size = _header(header)
        if found != name.encode("ascii"):
            raise CliInstallError("TAR_MEMBER_SET")
        end = offset + _BLOCK + size
        padded = end + (-size % _BLOCK)
        if padded > len(archive) or archive[end:padded].strip(b"\0"):
            raise CliInstallError("TAR_TRUNCATED")
        payloads[name] = archive[offset + _BLOCK : end]
        offset = padded
    tail = archive[offset:]
    if len(archive) % _BLOCK or len(tail) < 2 * _BLOCK or tail.strip(b"\0"):
        raise CliInstallError("TAR_TRAILING_DATA")
    for pin in row.auxiliary:
        data = payloads[pin.member]
        if len(data) != pin.size or hashlib.sha256(data).hexdigest() != pin.sha256:
            raise CliInstallError("AUXILIARY_PIN")
    return payloads[_GROK_BINARY], payloads[MANIFEST_MEMBER]


def _bundle_bound(row: ApprovedBundle) -> int:
    """The largest bundle a row admits: its tar, one byte per tar block and a fixed margin."""
    return row.tar_bytes + row.tar_bytes // _BLOCK + _BUNDLE_MARGIN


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
    size, digest = _raw_pin(row)
    if len(content) != size:
        raise CliInstallError("ARTIFACT_SIZE")
    if hashlib.sha256(content).hexdigest() != digest:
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
    if row.layout != "RAW_ELF":
        _layout_binding(data, expected, row, provider)
    for key, value in expected.items():
        actual = data.get(key)
        if type(actual) is not type(value) or actual != value:
            raise CliInstallError("MANIFEST_BINDING")


def _layout_binding(
    data: dict[str, object], expected: dict[str, object], row: ApprovedBundle, provider: str
) -> None:
    size, digest = _raw_pin(row)
    expected.update(
        {
            "installed_tree_measured": False,
            "installed": False,
            "executed": False,
            "signature_verified": False,
        }
    )
    if row.layout == "SINGLE_MEMBER_TGZ":
        if provider == "agy_cli":
            expected["artifact_format"] = "tar-gz"
            inventory = data.get("tree_inventory")
            if (
                type(inventory) is not list
                or len(inventory) != 1
                or type(inventory[0]) is not dict
                or type(inventory[0].get("bytes")) is not int
                or inventory
                != [{"path": "bin/agy", "bytes": size, "mode": "0555", "sha256": digest}]
            ):
                raise CliInstallError("MANIFEST_BINDING")
        else:
            expected.update(
                {
                    "artifact_format": "tar.gz-single-member",
                    "member_name": row.inner_member,
                    "binary_bytes": size,
                    "binary_sha256": digest,
                }
            )
    else:
        expected.update(
            {
                "artifact_format": "npm-tgz",
                "decoded_binary_path": _GROK_BINARY,
                "decoded_binary_bytes": size,
                "decoded_binary_sha256": digest,
                "decoded_binary_measured": True,
                "artifact_preparation_complete": True,
                "installable": False,
                "open_reason": "INSTALLATION_AND_RUNTIME_OPEN",
                "decoded_provenance": "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX",
            }
        )
        packages = data.get("npm_packages")
        if type(packages) is not list or len(packages) != len(_GROK_MEMBERS):
            raise CliInstallError("MANIFEST_BINDING")
        for package, pin in zip(packages, row.auxiliary, strict=True):
            if (
                type(package) is not dict
                or type(package.get("bytes")) is not int
                or package.get("artifact_path") != pin.member
                or package.get("bytes") != pin.size
                or package.get("sha256") != pin.sha256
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
    content, manifest = _layout_members(archive, row)
    _artifact(content, row)
    _binding(manifest, row, provider, version)
    return VerifiedBundle(provider, version, tar_sha256, content)


def _issued(verified: object) -> ApprovedBundle:
    """Recheck a VerifiedBundle against the pinned row; pure, before any filesystem effect."""
    if type(verified) is not VerifiedBundle:
        raise CliInstallError("INSTALL_INPUT")
    try:
        row = _approved(verified.provider, verified.version)
    except CliInstallError:
        raise CliInstallError("INSTALL_INPUT") from None
    size, digest = _raw_pin(row)
    if (
        type(verified.artifact) is not bytes
        or len(verified.artifact) != size
        or verified.tar_sha256 != row.tar_sha256
        or hashlib.sha256(verified.artifact).hexdigest() != digest
    ):
        raise CliInstallError("INSTALL_INPUT")
    return row


def _root() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise CliInstallError("INSTALL_NOT_ROOT")


def _cleanup_note(exc: BaseException, residue: tuple[str, ...]) -> None:
    """Keep the original failure and expose only bounded names from this run's ledger."""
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


def _same_inode(held: os.stat_result, recorded: _Created) -> None:
    if (held.st_dev, held.st_ino) != (recorded.device, recorded.inode) or held.st_uid != 0:
        raise CliInstallError("INSTALL_IO")


def _new_directory(parent: int, name: str, created: list[_Created], *, mode: int) -> int:
    """Ledger the exclusive-create obligation before any fallible metadata lookup."""
    index = len(created)
    created.append(_Created(parent, name, None, None, is_directory=True))
    os.mkdir(name, mode=_PRIVATE_MODE, dir_fd=parent)
    details = os.stat(name, dir_fd=parent, follow_symlinks=False)
    record = _Created(parent, name, details.st_dev, details.st_ino, is_directory=True)
    created[index] = record
    descriptor = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
    try:
        _same_inode(os.fstat(descriptor), record)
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


def _new_file(parent: int, name: str, data: bytes, created: list[_Created]) -> None:
    """Ledger the name first; an unmeasured created inode is debt, never blindly deleted."""
    index = len(created)
    created.append(_Created(parent, name, None, None, is_directory=False))
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        _CREATE_MODE,
        dir_fd=parent,
    )
    primary: BaseException | None = None
    try:
        details = os.fstat(descriptor)
        created[index] = _Created(parent, name, details.st_dev, details.st_ino, is_directory=False)
        _write_all(descriptor, data)
        os.fchmod(descriptor, _FILE_MODE)
        os.fsync(descriptor)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        _close_all((descriptor,), original=primary)
    os.fsync(parent)


def _provider(bin_root: int, provider: str, created: list[_Created]) -> int:
    if not _exists(bin_root, provider):
        _close_all((_new_directory(bin_root, provider, created, mode=_DIRECTORY_MODE),))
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
    """Names created and descriptors held by one install run."""

    created: list[_Created] = field(default_factory=list)
    held: list[int] = field(default_factory=list)


def _stage(
    provider: int, stage: str, verified: VerifiedBundle, row: ApprovedBundle, state: _Run
) -> None:
    """Build bin 0755 and bin/<binary> 0555 inside a staging directory private until full."""
    stage_fd = _new_directory(provider, stage, state.created, mode=_PRIVATE_MODE)
    state.held.append(stage_fd)
    directory = _new_directory(stage_fd, _BINARY_DIRECTORY, state.created, mode=_PRIVATE_MODE)
    state.held.append(directory)
    _new_file(directory, row.binary_name, verified.artifact, state.created)
    os.fchmod(directory, _DIRECTORY_MODE)
    os.fsync(directory)
    os.fchmod(stage_fd, _DIRECTORY_MODE)
    os.fsync(stage_fd)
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


def _publish(
    bin_root: int, verified: VerifiedBundle, row: ApprovedBundle, state: _Run
) -> tuple[str, str]:
    """Return the status and measured digest; an existing target is never written."""
    provider = _provider(bin_root, verified.provider, state.created)
    state.held.append(provider)
    directory = _BIN_ROOT / verified.provider
    if _exists(provider, verified.version):
        measured = _measure(directory / verified.version, row, code="INSTALL_TARGET_DIFFERS")
        return "CLI_TREE_ALREADY_INSTALLED", measured
    stage = _STAGING_PREFIX + verified.version + "-" + secrets.token_hex(_STAGING_RANDOM_BYTES)
    index = len(state.created)
    _stage(provider, stage, verified, row, state)
    _measure(directory / stage, row, code="INSTALL_TREE_DIGEST")
    # Register both names before the syscall: cancellation may follow a completed rename.
    state.created[index] = replace(state.created[index], published_name=verified.version)
    _rename_new(provider, stage, verified.version)
    state.created[index] = replace(state.created[index], name=verified.version, published_name=None)
    os.fsync(provider)
    return "CLI_TREE_INSTALLED", _measure(
        directory / verified.version, row, code="INSTALL_TREE_DIGEST"
    )


def _remove(entry: _Created) -> bool:
    names = (entry.name,) if entry.published_name is None else (entry.name, entry.published_name)
    for name in names:
        try:
            details = os.stat(name, dir_fd=entry.directory, follow_symlinks=False)
        except FileNotFoundError:
            continue
        except OSError:
            return False
        if entry.device is None or entry.inode is None:
            return False
        if (details.st_dev, details.st_ino) != (entry.device, entry.inode):
            return False
        try:
            if entry.is_directory:
                os.rmdir(name, dir_fd=entry.directory)
            else:
                os.unlink(name, dir_fd=entry.directory)
        except OSError:
            return False
        return True
    # A rename was attempted and neither candidate can be identified: keep uncertain debt.
    return entry.published_name is None


def _cleanup(created: list[_Created], *, original: BaseException | None = None) -> tuple[str, ...]:
    """Best-effort reverse retirement; unresolved identities are visible, never removed."""
    residue: list[str] = []
    for entry in reversed(created):
        try:
            removed = _remove(entry)
        except BaseException:
            if original is None:
                raise
            original.add_note("CLI_INSTALL_REMOVE_FAILED")
            removed = False
        if not removed:
            residue.append(entry.published_name or entry.name)
    return tuple(residue)


def install_tree(verified: VerifiedBundle) -> dict[str, object]:
    """Install one immutable root tree; preserve the first failure and all cleanup debt."""
    row = _issued(verified)
    _root()
    bin_root = _directory(_BIN_ROOT, code="INSTALL_PARENT")
    state = _Run()
    primary: BaseException | None = None
    try:
        _lock(bin_root)
        status, measured = _publish(bin_root, verified, row, state)
    except CliInstallError as exc:
        primary = exc
        _cleanup_note(exc, _cleanup(state.created, original=exc))
        raise
    except OSError as exc:
        primary = _mapped_error("INSTALL_IO", exc)
        _cleanup_note(primary, _cleanup(state.created, original=primary))
        raise primary from None
    except BaseException as exc:
        primary = exc
        _cleanup_note(exc, _cleanup(state.created, original=exc))
        raise
    finally:
        try:
            _close_all((*reversed(state.held), bin_root), original=primary)
        except BaseException as exc:
            # Publication may have succeeded. Closed parent FDs cannot authorize removal.
            _cleanup_note(exc, tuple(entry.name for entry in reversed(state.created)))
            raise
    return _report(status, verified, measured)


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


def list_installed() -> dict[str, object]:
    """Read-only cli-list DATA for every IMAGE-approved row; never repairs or removes."""
    _close_all((_directory(_BIN_ROOT, code="LIST_PARENT"),), code="LIST_PARENT")
    rows: list[dict[str, object]] = []
    for provider, version in sorted(_APPROVED):
        target = _BIN_ROOT / provider / version
        state, measured = _listed(target, _APPROVED[(provider, version)])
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
        or not len(CLI_GZIP_HEADER) < size <= _bundle_bound(row)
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


def install_from_handoff() -> NoReturn:
    """HELD seam: how root receives a deployed bundle and who invokes install_tree are a
    Root decision (Root ANSWER 2026-11-12 18:51 UTC, release (c)). No path, mount, socket
    or caller is chosen here; the refusal is fixed and performs no effect."""
    raise CliInstallHeldError(HELD_CODE)


def _emit(value: dict[str, object]) -> None:
    sys.stdout.write(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="IMAGE CLI bundle tree (B10); install is HELD.")
    parser.add_argument("action", choices=("install", "list"))
    action = parser.parse_args(argv).action
    try:
        report = list_installed() if action == "list" else install_from_handoff()
    except CliInstallError as exc:
        _emit({"status": "REFUSED", "reason": exc.code})
        return 1
    _emit(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
