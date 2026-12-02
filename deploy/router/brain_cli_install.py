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


@dataclass(frozen=True, slots=True)
class _VendorHeader:
    uid: int
    gid: int
    mtime: int
    uname: str
    gname: str


@dataclass(frozen=True, slots=True)
class _LayoutMember:
    name: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class _PreparedLayout:
    """Pinned build DATA; only membership in _APPROVED can authorize a public verification."""

    provider: str
    version: str
    bundle: ApprovedBundle
    artifact_format: str
    binary_member: str
    binary_bytes: int
    binary_sha256: str
    vendor_header: _VendorHeader | None = None
    wrapper: _LayoutMember | None = None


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


# build_pinned_cli_bundle.py: 7254d3fb0f98277821878d8c26e3f4a7766a2160,
# builder blob 8c3183e5142792d41f9390a8fa9f9728adc52d84. The agy row uses
# cc194cf5b89f8e2093f8a5f479636b47ae272ea5 / blob 7f916490cdacdcf73554e6011afc870f7e6e8a86.
# These rows describe retained artifact layouts. They are NOT added to _APPROVED.
_PREPARED_LAYOUTS: Final[Mapping[tuple[str, str], _PreparedLayout]] = MappingProxyType(
    {
        ("kimi_cli", "2.1.1"): _PreparedLayout(
            "kimi_cli",
            "2.1.1",
            ApprovedBundle(
                "artifact/kimi-code-linux-arm64.tar.gz",
                "kimi",
                65_342_666,
                "5c68d74b139b47fb3457f3805a159cdfa942a6a98a159ab158a1baf93b024bbd",
                65_351_680,
                "26f625f3fd49ff4ddd38723e7a2fac3c3bbc925a531342779fe36e6fa5316d9f",
                "5812ea6b3890237f3d232e00f13b22c45a86c20dc62af181e97ec8ef3fa3ea72",
            ),
            "tar.gz-single-member",
            "kimi",
            188_484_736,
            "8bcc0a2267a0ecb1ff48cad284f7e364528a01598f38d696ec1baa6b069a88c8",
            _VendorHeader(1001, 1001, 1_790_234_692, "runner", "runner"),
        ),
        ("codex_cli", "0.162.1"): _PreparedLayout(
            "codex_cli",
            "0.162.1",
            ApprovedBundle(
                "artifact/codex-aarch64-unknown-linux-musl.tar.gz",
                "codex",
                103_595_962,
                "bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1",
                103_608_320,
                "4c9e0e2349151eb5d2feaea78f9e8ac3eada4e1f6051495f9eda94a2470c5d21",
                "d4d39ada3d0246f98b94baaa5d33b40270ea18980c46c5923c1fd84e0a3dccbd",
            ),
            "tar.gz-single-member",
            "codex-aarch64-unknown-linux-musl",
            254_866_040,
            "071cbe8d821cf1b02b6d8ba6c8b7991b228fcb8519dcb68a37d31222bb8cabe5",
            _VendorHeader(1001, 1001, 1_791_568_917, "runner", "runner"),
        ),
        ("copilot_cli", "1.0.95"): _PreparedLayout(
            "copilot_cli",
            "1.0.95",
            ApprovedBundle(
                "artifact/copilot-linux-arm64.tar.gz",
                "copilot",
                115_973_697,
                "4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44",
                115_978_240,
                "751af23e2d3e52ae48f5b3330e5475b856ef2b5a10f8e4d704a9ca7474e5b647",
                "f7c9a5488f04c9587c25f23edf45de94857c9744cd18c88862b0db6b499a7981",
            ),
            "tar.gz-single-member",
            "copilot",
            180_095_744,
            "6403d0ba6c55f888dc7c745597373da690f041c94e4691b3894ce70fa27cde7a",
            _VendorHeader(1001, 1001, 1_791_558_336, "runner", "runner"),
        ),
        ("agy_cli", "1.4.10"): _PreparedLayout(
            "agy_cli",
            "1.4.10",
            ApprovedBundle(
                "artifact/cli_linux_arm64.tar.gz",
                "agy",
                63_116_831,
                "107b7499ca90018ab2b6c1b636cdec4251dfd836656526845e354be1bfe05eba",
                63_129_600,
                "56b60a53dd683a5bd092cfb9b3756f9abf12ef6ce7632f3c2cfefa65fbe8430f",
                "710c2fff2df647cd993aec74182fc783aa1ef9c83459f3e01e57b37e8ba12042",
            ),
            "tar.gz-single-member",
            "antigravity",
            221_204_856,
            "e0d816ae609bc24ee0f24e3753bb0c869d1e380333e21ed719d3477fed002dbc",
            _VendorHeader(0, 0, 1_793_238_718, "root", "root"),
        ),
        ("grok_cli", "1.0.52"): _PreparedLayout(
            "grok_cli",
            "1.0.52",
            ApprovedBundle(
                "artifact/grok-linux-arm64-1.0.52.tgz",
                "grok",
                48_810_712,
                "8b8c85cf7439c35e3271ce927e2b92a8d19ca8a24eedde1b834636aefd630a06",
                209_500_160,
                "7dc2d5cd2921d4c1c92e4b6cd18fe28952ce58e89aa4ea388fcf9a43a8f0d2d0",
                "fa75d4060c1a184579518583df244445716711f4f63ca1908de203b6266d3712",
            ),
            "npm-tgz",
            "artifact/grok-linux-arm64.elf",
            160_670_952,
            "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d",
            wrapper=_LayoutMember(
                "artifact/grok-1.0.52.tgz",
                5_507,
                "6f257a462ee318e6beadaf337873c2245f997d491509324afcf327b08770af98",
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


# Static provenance of the two byte-identical CPU builds at 22787e650fd6.
# This private codec input is deliberately absent from _APPROVED.
_PRIVATE_OLLAMA_BUNDLE_BYTES: Final = 18_631_274
_PRIVATE_OLLAMA_BUNDLE_SHA256: Final = (
    "2c745dec4cd7f325c838023d439f2037a5fe74bd008e510cbca0fc68e362d8ce"
)
_PRIVATE_OLLAMA_ROW: Final = OllamaApprovedBundle(
    artifact_member="artifact/ollama-linux-arm64-cpu.tar",
    binary_name="ollama",
    artifact_bytes=51_118_080,
    artifact_sha256="3582e4861c827cdf39815ed4f7b917f68a4dd2ed81c28c5e9e4284e088d37f2a",
    tar_bytes=51_138_560,
    tar_sha256="bee5b1475bf3e136600444a54dc5fc52c3422fd5fa45eb65317ddf612a1796ef",
    installed_tree_sha256="7ca8fb9c124681eaa3f44aefe5bec647e63b32682c619f40179bc22c5a81f5bb",
    vendor_archive_bytes=1_558_419_074,
    vendor_archive_sha256="5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8",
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


def _member_payloads(archive: bytes, names: tuple[str, ...]) -> tuple[bytes, ...]:
    """One strict outer parser; expected names come only from the closed IMAGE row."""
    if len(archive) % _BLOCK:
        raise CliInstallError("TAR_TRUNCATED")
    zero = bytes(_BLOCK)
    payloads: list[bytes] = []
    offset = 0
    for member in names:
        expected = member.encode("ascii")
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
    return tuple(payloads)


def _members(archive: bytes, row: ApprovedBundle) -> tuple[bytes, bytes]:
    """Preserve the legacy exact two-member layout."""
    artifact, manifest = _member_payloads(archive, (row.artifact_member, MANIFEST_MEMBER))
    return artifact, manifest


def _pinned_binary(content: bytes, size: int, digest: str) -> None:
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


def _artifact(content: bytes, row: ApprovedBundle) -> None:
    _pinned_binary(content, row.artifact_bytes, row.artifact_sha256)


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


def _payload_pin(content: bytes, size: int, digest: str) -> None:
    if len(content) != size:
        raise CliInstallError("ARTIFACT_SIZE")
    if hashlib.sha256(content).hexdigest() != digest:
        raise CliInstallError("ARTIFACT_DIGEST")


def _vendor_binary(content: bytes, layout: _PreparedLayout) -> bytes:
    """Decode exactly the pinned vendor's one GNU member; never extract a filesystem path."""
    metadata = layout.vendor_header
    if metadata is None:
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    maximum = layout.binary_bytes + 24 * _BLOCK
    stream = zlib.decompressobj(wbits=_GZIP_WINDOW)
    try:
        archive = stream.decompress(content, maximum + 1)
    except zlib.error:
        raise CliInstallError("GZIP_INVALID") from None
    if len(archive) > maximum:
        raise CliInstallError("TAR_SIZE")
    if not stream.eof:
        raise CliInstallError("GZIP_TRUNCATED")
    if stream.unused_data.startswith(_GZIP_MAGIC):
        raise CliInstallError("GZIP_SECOND_MEMBER")
    if stream.unused_data:
        raise CliInstallError("GZIP_TRAILING_BYTES")
    if len(archive) % _BLOCK or len(archive) < _BLOCK:
        raise CliInstallError("TAR_TRUNCATED")
    header = tarfile.TarInfo(layout.binary_member)
    header.type = tarfile.REGTYPE
    header.mode = 0o755
    header.size = layout.binary_bytes
    header.uid = metadata.uid
    header.gid = metadata.gid
    header.mtime = metadata.mtime
    header.uname = metadata.uname
    header.gname = metadata.gname
    # Full closed-header equality also binds name/type/checksum/UID/link/device/prefix fields.
    if archive[:_BLOCK] != header.tobuf(
        format=tarfile.GNU_FORMAT, encoding="ascii", errors="strict"
    ):
        raise CliInstallError("TAR_MEMBER_META")
    end = _BLOCK + layout.binary_bytes
    padded = end + (-layout.binary_bytes % _BLOCK)
    if padded + _END_BLOCKS * _BLOCK > len(archive):
        raise CliInstallError("TAR_TRUNCATED")
    if archive[end:padded].strip(b"\0"):
        raise CliInstallError("TAR_MEMBER_META")
    if archive[padded:].strip(b"\0"):
        raise CliInstallError("TAR_TRAILING_DATA")
    return archive[_BLOCK:end]


def _layout_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def _prepared_binding(raw: bytes, layout: _PreparedLayout) -> None:
    """Reuse the common row binding and bind the prepared binary/trees without any approval."""
    _binding(raw, layout.bundle, layout.provider, layout.version)
    data = cast(
        "dict[str, object]",
        json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        ),
    )
    path = f"bin/{layout.bundle.binary_name}"
    inventory = [
        {
            "path": path,
            "bytes": layout.binary_bytes,
            "mode": "0555",
            "sha256": layout.binary_sha256,
        }
    ]
    rows: list[list[object]] = [
        ["bin", "dir", 0o755, 0, None],
        [path, "file", 0o555, layout.binary_bytes, layout.binary_sha256],
    ]
    expected: dict[str, object] = {
        "platform": "linux-arm64",
        "artifact_format": layout.artifact_format,
        "tree_format": "trader.cli-tree.v1",
        "tree_inventory": inventory,
        "tree_sha256": hashlib.sha256(
            _layout_json({"format": "trader.cli-tree.v1", "files": inventory}) + b"\n"
        ).hexdigest(),
        "candidate_installed_tree_inventory": rows,
        "candidate_installed_tree_sha256": hashlib.sha256(
            _layout_json([TREE_FORMAT, rows])
        ).hexdigest(),
        "qualification": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    if layout.artifact_format == "tar.gz-single-member":
        expected.update(
            member_name=layout.binary_member,
            binary_bytes=layout.binary_bytes,
            binary_sha256=layout.binary_sha256,
        )
        if data.get("installable", False) is not False:
            raise CliInstallError("MANIFEST_BINDING")
    else:
        expected.update(
            decoded_binary_path=layout.binary_member,
            decoded_binary_bytes=layout.binary_bytes,
            decoded_binary_sha256=layout.binary_sha256,
            decoded_binary_measured=True,
            artifact_preparation_complete=True,
            decoded_provenance="HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX",
            payload_encoding="brotli",
            installable=False,
            open_reason="INSTALLATION_AND_RUNTIME_OPEN",
        )
    for key, value in expected.items():
        # JSON-byte equality preserves nested bool/int distinctions as well as values.
        if key not in data or _layout_json(data[key]) != _layout_json(value):
            raise CliInstallError("MANIFEST_BINDING")
    if layout.artifact_format == "npm-tgz":
        wrapper = layout.wrapper
        if wrapper is None:
            raise CliInstallError("BUNDLE_NOT_APPROVED")
        pins = {
            wrapper.name: ("wrapper", wrapper.size, wrapper.sha256),
            layout.bundle.artifact_member: (
                "platform",
                layout.bundle.artifact_bytes,
                layout.bundle.artifact_sha256,
            ),
        }
        packages = data.get("npm_packages")
        if type(packages) is not list or len(packages) != len(pins):
            raise CliInstallError("MANIFEST_BINDING")
        seen: set[str] = set()
        for package in packages:
            if type(package) is not dict:
                raise CliInstallError("MANIFEST_BINDING")
            name = package.get("artifact_path")
            if type(name) is not str or name not in pins or name in seen:
                raise CliInstallError("MANIFEST_BINDING")
            role, size, digest = pins[name]
            if (
                package.get("role") != role
                or type(package.get("bytes")) is not int
                or package.get("bytes") != size
                or package.get("sha256") != digest
                or package.get("integrity_verified") is not True
            ):
                raise CliInstallError("MANIFEST_BINDING")
            seen.add(name)


def _private_layout_data(data: bytes, provider: str, version: str) -> tuple[str, bytes]:
    """Shared codec DATA only. It neither returns VerifiedBundle nor authorizes installation."""
    if type(data) is not bytes:
        raise CliInstallError("BUNDLE_INPUT")
    if type(provider) is not str or type(version) is not str:
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    layout = _PREPARED_LAYOUTS.get((provider, version))
    if layout is None:
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    archive = _gunzip(data, layout.bundle)
    tar_sha256 = hashlib.sha256(archive).hexdigest()
    if tar_sha256 != layout.bundle.tar_sha256:
        raise CliInstallError("TAR_DIGEST")
    if layout.artifact_format == "tar.gz-single-member":
        artifact, manifest = _members(archive, layout.bundle)
        _payload_pin(artifact, layout.bundle.artifact_bytes, layout.bundle.artifact_sha256)
        binary = _vendor_binary(artifact, layout)
    elif layout.artifact_format == "npm-tgz" and layout.wrapper is not None:
        names = tuple(
            sorted(
                (
                    layout.wrapper.name,
                    layout.bundle.artifact_member,
                    layout.binary_member,
                    MANIFEST_MEMBER,
                )
            )
        )
        payloads = dict(zip(names, _member_payloads(archive, names), strict=True))
        _payload_pin(payloads[layout.wrapper.name], layout.wrapper.size, layout.wrapper.sha256)
        _payload_pin(
            payloads[layout.bundle.artifact_member],
            layout.bundle.artifact_bytes,
            layout.bundle.artifact_sha256,
        )
        binary, manifest = payloads[layout.binary_member], payloads[MANIFEST_MEMBER]
    else:
        raise CliInstallError("BUNDLE_NOT_APPROVED")
    _pinned_binary(binary, layout.binary_bytes, layout.binary_sha256)
    _prepared_binding(manifest, layout)
    return tar_sha256, binary


def verify_bundle(data: bytes, provider: str, version: str) -> VerifiedBundle:
    """Verify one in-memory bundle against the IMAGE approval table; no filesystem effect."""
    if type(data) is not bytes:
        raise CliInstallError("BUNDLE_INPUT")
    row = _approved(provider, version)
    return _verified_bundle_payload(data, provider, version, row)


def _verified_bundle_payload(
    data: bytes, provider: str, version: str, row: ApprovedBundle
) -> VerifiedBundle:
    prepared = _PREPARED_LAYOUTS.get((provider, version))
    if prepared is not None:
        if row != prepared.bundle:
            raise CliInstallError("BUNDLE_NOT_APPROVED")
        if prepared.artifact_format == "npm-tgz":
            raise CliInstallError("BUNDLE_NOT_APPROVED")
        digest, binary = _private_layout_data(data, provider, version)
        return VerifiedBundle(provider, version, digest, binary)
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


def _private_ollama_bundle(data: bytes) -> VerifiedBundle:
    """Fixed retained CPU bytes through the original codec, never public approval."""
    if (
        type(data) is not bytes
        or len(data) != _PRIVATE_OLLAMA_BUNDLE_BYTES
        or hashlib.sha256(data).hexdigest() != _PRIVATE_OLLAMA_BUNDLE_SHA256
    ):
        raise CliInstallError("BUNDLE_INPUT")
    return _verified_bundle_payload(data, *_OLLAMA_KEY, _PRIVATE_OLLAMA_ROW)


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
    retained_ollama_stage_fd: int | None = None
    ollama_fd_identities: dict[int, tuple[int, int]] = field(default_factory=dict, repr=False)
    ollama_retirement_attempted: bool = False
    ollama_retirement_error: BaseException | None = field(default=None, repr=False)
    ollama_descriptor: _PrivateOllamaDescriptor | None = field(default=None, repr=False)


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
    state.retained_ollama_stage_fd = stage_fd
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


def _private_fd_identity(descriptor: int) -> tuple[int, int]:
    info = os.fstat(descriptor)
    return info.st_dev, info.st_ino


def _private_capture(state: _Run) -> BaseException | None:
    errors: list[BaseException] = []
    descriptors = dict.fromkeys(state.held)
    if state.retained_ollama_stage_fd is not None:
        descriptors[state.retained_ollama_stage_fd] = None
    for descriptor in descriptors:
        try:
            state.ollama_fd_identities[descriptor] = _private_fd_identity(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Preserve every owned capture failure.
            errors.append(error)
    return BaseExceptionGroup("Ollama private FD capture", errors) if errors else None


def _private_ollama_publish(verified: VerifiedBundle, state: _Run) -> tuple[str, str]:
    """Original fixed publication inside the separately proved caller mount namespace.

    Neither this Run nor a successful publication proves mount isolation, cold DATA,
    execution admission or public installation. Only the closed caller owns that proof.
    """
    _root()
    if (
        (verified.provider, verified.version) != _OLLAMA_KEY
        or verified.tar_sha256 != _PRIVATE_OLLAMA_ROW.tar_sha256
        or state.held
        or state.provider != -1
        or state.stage is not None
        or state.ollama_retirement_attempted
        or state.retained_ollama_stage_fd is not None
        or state.ollama_fd_identities
        or state.ollama_descriptor is not None
    ):
        raise CliInstallError("BUNDLE_INPUT")
    primary: BaseException | None = None
    try:
        bin_root = _directory(_BIN_ROOT, code="INSTALL_PARENT")
        state.held.append(bin_root)
        result = _publish_ollama(bin_root, verified, _PRIVATE_OLLAMA_ROW, state)
    except BaseException as error:
        primary = error
        raise
    else:
        return result
    finally:
        captured = _private_capture(state)
        if captured is not None:
            state.ollama_retirement_error = captured
            if primary is not None:
                raise BaseExceptionGroup(
                    "Ollama private publication", [primary, captured]
                ) from primary
            raise captured


def _private_retire_fd(state: _Run, descriptor: int, identity: tuple[int, int]) -> None:
    if _private_fd_identity(descriptor) != identity:
        error = CliInstallError("INSTALL_IO")
        error.add_note("OLLAMA_PRIVATE_FOREIGN_DESCRIPTOR_PRESERVED")
        raise error
    # None forces the original closer to report failure. It never retries a numeric FD.
    _close_all((descriptor,), original=None)
    state.ollama_fd_identities.pop(descriptor)
    if descriptor in state.held:
        state.held.remove(descriptor)
    if state.retained_ollama_stage_fd == descriptor:
        state.retained_ollama_stage_fd = None


def _private_run_close(state: _Run) -> None:
    if state.ollama_retirement_attempted:
        if state.ollama_retirement_error is not None:
            raise state.ollama_retirement_error
        return
    state.ollama_retirement_attempted = True
    errors = [] if state.ollama_retirement_error is None else [state.ollama_retirement_error]
    for descriptor, identity in reversed(tuple(state.ollama_fd_identities.items())):
        try:
            _private_retire_fd(state, descriptor, identity)
        except BaseException as error:  # noqa: BLE001 -- Attempt every independently owned close.
            errors.append(error)
    if state.held:
        unconfirmed = CliInstallError("INSTALL_IO")
        unconfirmed.add_note("OLLAMA_PRIVATE_RUN_DESCRIPTORS_UNCONFIRMED")
        errors.append(unconfirmed)
    if errors:
        state.ollama_retirement_error = (
            errors[0]
            if len(errors) == 1
            else BaseExceptionGroup("Ollama private Run retirement", errors)
        )
        raise state.ollama_retirement_error


def _private_ollama_retire(state: _Run, original: BaseException | None = None) -> None:
    """Only Run resources; the caller owns process/group retirement and mount teardown."""
    try:
        if state.ollama_descriptor is None:
            _private_run_close(state)
        else:
            state.ollama_descriptor.close()
    except BaseException as cleanup:
        if original is not None:
            raise BaseExceptionGroup("Ollama private operation", [original, cleanup]) from original
        raise


def _private_binary_identity(info: os.stat_result) -> tuple[int, ...]:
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


def _private_stage_binding(state: _Run, verified: VerifiedBundle) -> tuple[Path, str]:
    stage_fd = state.retained_ollama_stage_fd
    if (
        (verified.provider, verified.version) != _OLLAMA_KEY
        or verified.tar_sha256 != _PRIVATE_OLLAMA_ROW.tar_sha256
        or stage_fd is None
        or stage_fd not in state.ollama_fd_identities
        or state.ollama_retirement_attempted
        or state.stage is not None
        or state.ollama_publication != "DURABLE"
    ):
        raise CliInstallError("INSTALL_TREE_DIGEST")
    target = _BIN_ROOT / _OLLAMA_KEY[0] / _OLLAMA_KEY[1]
    before = _private_fd_identity(stage_fd)
    info = target.lstat()
    if before != state.ollama_fd_identities[stage_fd] or before != (info.st_dev, info.st_ino):
        raise CliInstallError("INSTALL_TARGET_DIFFERS")
    measured = _measure_ollama(target, _PRIVATE_OLLAMA_ROW, code="INSTALL_TREE_DIGEST")
    after = target.lstat()
    if _private_fd_identity(stage_fd) != before or (after.st_dev, after.st_ino) != before:
        raise CliInstallError("INSTALL_TARGET_DIFFERS")
    return target, measured


class _PrivateOllamaDescriptor:
    """Retained original staging inode, never an alternative public approval API."""

    def __init__(self, state: _Run, verified: VerifiedBundle) -> None:
        target, measured = _private_stage_binding(state, verified)
        stage_fd = state.retained_ollama_stage_fd
        if stage_fd is None:
            raise CliInstallError("INSTALL_TREE_DIGEST")
        self._state, self._verified = state, verified
        self.binary, self.version, self.tree_sha256 = (
            target / "bin/ollama",
            _OLLAMA_KEY[1],
            measured,
        )
        self.uid = helper._UIDS[_OLLAMA_KEY[0]]  # noqa: SLF001 -- Original fixed IMAGE identity.
        self._owned: list[int] = []
        self._attempted = False
        self._error: BaseException | None = None
        self._closed = False
        namespace = Path("/proc/self/ns/mnt").stat()
        self.namespace_identity = namespace.st_dev, namespace.st_ino
        try:
            self._directory = os.dup(stage_fd)
            self._owned.append(self._directory)
            self._directory_identity = _private_fd_identity(self._directory)
            self._binary = os.open(self.binary, _INTAKE_FILE_FLAGS)
            self._owned.append(self._binary)
            self._binary_identity = _private_binary_identity(os.fstat(self._binary))
            self.check()
        except BaseException as primary:
            try:
                _close_all(tuple(reversed(self._owned)), original=None)
            except BaseException as cleanup:  # noqa: BLE001 -- Keep construction and cleanup failures.
                vars(cleanup)["retained_descriptors"] = tuple(self._owned)
                raise BaseExceptionGroup(
                    "Ollama private descriptor construction", [primary, cleanup]
                ) from primary
            raise

    @property
    def binary_identity(self) -> tuple[int, ...]:
        return self._binary_identity

    def check(self) -> None:
        if self._error is not None:
            raise self._error
        if self._closed:
            raise CliInstallError("INSTALL_TREE_DIGEST")
        target, measured = _private_stage_binding(self._state, self._verified)
        namespace = Path("/proc/self/ns/mnt").stat()
        if (
            (namespace.st_dev, namespace.st_ino) != self.namespace_identity
            or measured != self.tree_sha256
            or _private_fd_identity(self._directory) != self._directory_identity
            or self._directory_identity != (target.lstat().st_dev, target.lstat().st_ino)
            or _private_binary_identity(os.fstat(self._binary)) != self._binary_identity
            or _private_binary_identity(self.binary.lstat()) != self._binary_identity
        ):
            raise CliInstallError("INSTALL_TARGET_DIFFERS")

    def command(self) -> tuple[str, str]:
        self.check()
        return str(self.binary), "serve"

    def close(self) -> None:
        if self._attempted:
            if self._error is not None:
                raise self._error
            return
        self._attempted = True
        errors: list[BaseException] = []
        try:
            _close_all(tuple(reversed(self._owned)), original=None)
        except BaseException as error:  # noqa: BLE001 -- Still retire the original Run.
            vars(error)["retained_descriptors"] = tuple(self._owned)
            errors.append(error)
        else:
            self._owned.clear()
        try:
            _private_run_close(self._state)
        except BaseException as error:  # noqa: BLE001 -- Preserve both independent retirements.
            errors.append(error)
        if errors:
            self._error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("Ollama private descriptor retirement", errors)
            )
            raise self._error
        self._closed = True


def _private_ollama_descriptor(state: _Run, verified: VerifiedBundle) -> _PrivateOllamaDescriptor:
    _root()
    if state.ollama_descriptor is not None:
        raise CliInstallError("INSTALL_BUSY")
    descriptor = _PrivateOllamaDescriptor(state, verified)
    state.ollama_descriptor = descriptor
    return descriptor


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
