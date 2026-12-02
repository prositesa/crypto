"""The one offline B10 builder of trader.cli-bundle.v1 bundles for every approved CLI provider.

AMENDMENT SIMPLIFY-P6-P7-P8-20261126, row P6-BRAIN/B10/CLI-BUNDLES: ONE bundle format, ONE
laptop builder and ONE root verifier/installer (deploy/router/brain_cli_install.verify_bundle
and install_tree, with one approval row per provider in the IMAGE table). Every provider
difference lives here as a row of a CLOSED table, read at call time; there are no caller pins
and no laptop verifier. The earlier per-provider builders, verifiers and qualifiers of this
lane (build_cli_bundle.py and scripts/qualify_agy_artifact.py for agy, build_grok_bundle.py,
verify_agy_bundle.py, verify_pinned_cli_bundle.py and verify_grok_bundle.py) were retired into
this file. Their history remains in Git. B14 model weights use trader.ollama-model-bundle.v1.
The model builder streams the registry blobs and verify_ollama_model_bundle.py verifies them.

Rows (provider: layout):
- agy_cli 1.4.10, kimi_cli 2.1.1, codex_cli 0.162.1, copilot_cli 1.0.95: the approved vendor
  tar.gz holding one executable member, artifact_format tar.gz-single-member (PINS).
- grok_cli 1.0.52: the two official npm tarballs plus the separately decoded ELF,
  artifact_format npm-tgz (WRAPPER_PIN, PLATFORM_PIN, DECODED_*).
- ollama 0.40.3: the exact pinned vendor Zstd archive, projected to its original CPU
  files, literal library symlinks and licenses; artifact_format ollama-cpu-tar. Its
  two v2 tree inventories bind these entries; old provider rows remain v1.

Single-member rows. The archive size and SHA256 of every row are the approved download pins
(.cache/ai-tools/install-ai-tools.sh CODEX/COPILOT/KIMI rows; the agy row is the official
1.4.10 archive qualified on 2026-10-30, docs/evidence/phase-8/report.md "Official Linux-arm64
artifact prerequisite"). Kimi and agy also pin their binary; the Codex and Copilot member is
fixed transitively by the archive pin and the bundle records the measured binary size and
SHA256. The archive is inspected from one immutable snapshot, never extracted or executed:
exactly one gzip member and nothing after it; one USTAR/GNU header naming the pinned member as a
regular 0755 file; ELF64 little-endian AArch64 content of exactly the declared size; zero
padding; at least two zero end blocks and nothing but zero blocks after them. Every
decompressed byte is bounded by the binary bound plus TAR_OVERHEAD_BYTES. The bundle carries the
vendor archive verbatim.

Grok row. Both npm tarballs are fixed by size, SHA256 and the registry's sha512- integrity
(SRI) and parsed in memory under a closed rule set: one gzip member with no optional header
field and no trailing byte; USTAR regular files only, no link, pax, GNU or directory entry; the
exact measured member census (names in order, modes, sizes, owner 0/0, mtime 499162500);
exactly the two-block end marker. The vendor installer contract is bound to marker statements
of postinstall.js: it decodes package/bin/grok.br with Node's zlib.brotliDecompressSync into
GROK_HOME/bin/grok-<version> mode 0755; the wrapper's node launcher is never used. Python's
standard library has no brotli decoder, so the decoded ELF is a separately prepared input pinned
to the retained HOST DATA measurement (DECODED_BYTES, DECODED_SHA256, DECODED_HEADER). The
bundle carries both tarballs and the decoded ELF verbatim (four members with the manifest),
the only Grok layout an installer row can admit.
Optional --grok-linux-decode checks that same payload with the existing Linux Brotli library
before publication and adds only stdout facts. Manifest provenance and runtime flags stay open.

Every manifest uses the common trader.cli-bundle.v1 envelope with the trader.cli-tree.v1
digest of the logical inventory (bin/<name> 0555, the read-only executable mode IMAGE
brain_root_policy.tree_sha256 admits) and the candidate brain.cli.tree.v1 installed-tree digest
for bin 0755 and bin/<name> 0555; that candidate is not a measured installation.
Installation, ownership, activation, runtime compatibility and tree-pin publication stay
separate IMAGE/Root acceptance obligations. No signature verification is claimed.

Identity: ``tar_sha256`` is the SHA256 of the uncompressed USTAR serialisation and is the
encoder-independent identity of the bundle; ``bundle_sha256`` identifies only this gzip file,
whose deflate bytes depend on the host zlib build.

Open bindings: the codex_cli row matches brain_specs.CODEX_SPEC and the packaged deciders.toml
codex_cli profile, and the grok_cli row matches GROK_SPEC and its profile. SPECS and the
deciders.toml agy_cli profile still pin agy 1.3.5 while the approved archive is 1.4.10; Kimi and
Copilot have prepared metadata but no admitted decider profile on this base. Those bindings
stay OPEN and none
is invented here; the controls in tests/unit/deploy/test_build_pinned_cli_bundle.py fail when
they change, so each binding is reviewed against its row then.
"""

import argparse
import base64
import ctypes
import gzip
import hashlib
import io
import json
import math
import os
import re
import stat
import struct
import sys
import tarfile
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO, Final, Protocol, cast

PLATFORM: Final = "linux-arm64"
BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
ARTIFACT_FORMAT: Final = "tar.gz-single-member"
ARTIFACT_DIRECTORY: Final = "artifact"
MANIFEST_MEMBER: Final = "manifest.json"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
STATUS_BUILT: Final = "BUNDLE_BUILT_RUNTIME_OPEN"
PROVIDERS: Final = ("kimi_cli", "codex_cli", "copilot_cli", "agy_cli")
GROK_PROVIDER: Final = "grok_cli"
ALL_PROVIDERS: Final = (*PROVIDERS, GROK_PROVIDER, "ollama")
# Mode of the vendor archive member; the installed file is read-only (IMAGE admits 0444/0555).
ARCHIVE_MEMBER_MODE: Final = 0o755
INSTALLED_DIR_MODE: Final = 0o755
INSTALLED_FILE_MODE: Final = 0o555
# Bound of a binary without an approved size pin (Codex 254866040 and Copilot 180095744 bytes,
# measured from the pinned archives on 2026-11-12, fit below it).
MAX_BINARY_BYTES: Final = 256 * 1024 * 1024
CHUNK_BYTES: Final = 64 * 1024
TAR_BLOCK_BYTES: Final = 512
TAR_END_BLOCKS: Final = 2
# Header, member padding, end blocks and GNU tar's fill to its 10240-byte record stay below 24
# blocks; the pinned archives measured 2944 (Kimi), 7560 (Codex), 5376 (Copilot) and 9864 (agy)
# bytes.
TAR_OVERHEAD_BYTES: Final = 24 * TAR_BLOCK_BYTES
GZIP_WBITS: Final = 16 + zlib.MAX_WBITS
GZIP_MAGIC: Final = b"\x1f\x8b"
ELF_HEADER_BYTES: Final = 64
ELF_IDENT: Final = b"\x7fELF\x02\x01\x01"
ELF_MACHINE_AARCH64: Final = 183
ELF_EXECUTABLE_TYPES: Final = frozenset({2, 3})
ELF_VERSION: Final = 1
_SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
_VERSION_TEXT: Final = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
_NAME_TEXT: Final = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")
_URL_TEXT: Final = re.compile(r"https://[a-z0-9.-]+/[A-Za-z0-9._/-]+/[a-z0-9._-]+\.tar\.gz")


class QualificationError(ValueError):
    """Fixed diagnostic with no untrusted path, archive, JSON, executable or account data."""


@dataclass(frozen=True, slots=True)
class PinRow:
    """One approved vendor archive and the single executable member it must hold."""

    provider: str
    version: str
    source_url: str
    archive_bytes: int
    archive_sha256: str
    member_name: str
    binary_name: str
    binary_bytes: int | None
    binary_sha256: str | None


PINS: Final[Mapping[str, PinRow]] = MappingProxyType(
    {
        # install-ai-tools.sh KIMI_V/KIMI_URL/KIMI_TGZ_SIZE/KIMI_BIN_SHA256/KIMI_BIN_SIZE; the
        # archive SHA256 is the value measured at download (p8-cli-artifacts/PROVENANCE.json).
        "kimi_cli": PinRow(
            provider="kimi_cli",
            version="2.1.1",
            source_url=(
                "https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64.tar.gz"
            ),
            archive_bytes=65_342_666,
            archive_sha256="5c68d74b139b47fb3457f3805a159cdfa942a6a98a159ab158a1baf93b024bbd",
            member_name="kimi",
            binary_name="kimi",
            binary_bytes=188_484_736,
            binary_sha256="8bcc0a2267a0ecb1ff48cad284f7e364528a01598f38d696ec1baa6b069a88c8",
        ),
        # install-ai-tools.sh CODEX_V/CODEX_URL/CODEX_SHA256/CODEX_SIZE; bin/codex is
        # brain_specs.CODEX_SPEC.binary_name.
        "codex_cli": PinRow(
            provider="codex_cli",
            version="0.162.1",
            source_url=(
                "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
                "codex-aarch64-unknown-linux-musl.tar.gz"
            ),
            archive_bytes=103_595_962,
            archive_sha256="bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1",
            member_name="codex-aarch64-unknown-linux-musl",
            binary_name="codex",
            binary_bytes=None,
            binary_sha256=None,
        ),
        # install-ai-tools.sh COPILOT_V/COPILOT_BASE/COPILOT_SHA256/COPILOT_SIZE.
        "copilot_cli": PinRow(
            provider="copilot_cli",
            version="1.0.95",
            source_url=(
                "https://github.com/github/copilot-cli/releases/download/v1.0.95/"
                "copilot-linux-arm64.tar.gz"
            ),
            archive_bytes=115_973_697,
            archive_sha256="4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44",
            member_name="copilot",
            binary_name="copilot",
            binary_bytes=None,
            binary_sha256=None,
        ),
        # The official agy 1.4.10 archive whose vendor-manifest SHA512 matched at download
        # (phase8-gemini-continuation/artifact-20261030, artifact-qualified.json): one regular
        # "antigravity" member, mode 0755, GNU header, an ELF64 AArch64 ET_DYN binary.
        "agy_cli": PinRow(
            provider="agy_cli",
            version="1.4.10",
            source_url=(
                "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
                "1.4.10-5501573669978112/linux-arm/cli_linux_arm64.tar.gz"
            ),
            archive_bytes=63_116_831,
            archive_sha256="107b7499ca90018ab2b6c1b636cdec4251dfd836656526845e354be1bfe05eba",
            member_name="antigravity",
            binary_name="agy",
            binary_bytes=221_204_856,
            binary_sha256="e0d816ae609bc24ee0f24e3753bb0c869d1e380333e21ed719d3477fed002dbc",
        ),
    }
)


def _row(provider: str) -> PinRow:
    """Return the fixed row of one provider, read from the closed table at call time."""
    if provider not in PROVIDERS:
        raise QualificationError("PROVIDER_UNKNOWN")
    table = PINS
    if set(table) != set(PROVIDERS):
        raise QualificationError("PIN_TABLE")
    row = table[provider]
    if (
        type(row) is not PinRow
        or row.provider != provider
        or _VERSION_TEXT.fullmatch(row.version) is None
        or _URL_TEXT.fullmatch(row.source_url) is None
        or type(row.archive_bytes) is not int
        or row.archive_bytes <= 0
        or _SHA256_HEX.fullmatch(row.archive_sha256) is None
        or _NAME_TEXT.fullmatch(row.member_name) is None
        or _NAME_TEXT.fullmatch(row.binary_name) is None
    ):
        raise QualificationError("PIN_TABLE")
    if row.binary_bytes is None and row.binary_sha256 is None:
        return row
    if (
        type(row.binary_bytes) is not int
        or not ELF_HEADER_BYTES <= row.binary_bytes <= MAX_BINARY_BYTES
        or row.binary_sha256 is None
        or _SHA256_HEX.fullmatch(row.binary_sha256) is None
    ):
        raise QualificationError("PIN_TABLE")
    return row


def _artifact_path(row: PinRow) -> str:
    """The fixed bundle path of the verbatim vendor archive: artifact/<vendor file name>."""
    return f"{ARTIFACT_DIRECTORY}/{row.source_url.rsplit('/', 1)[1]}"


def _binary_limit(row: PinRow) -> int:
    return MAX_BINARY_BYTES if row.binary_bytes is None else row.binary_bytes


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
    )


def _snapshot(path: Path, maximum: int) -> bytes:
    """Read one regular-file snapshot without following a substituted symlink."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError("INPUT_NOT_REGULAR")
    if not 0 < before.st_size <= maximum:
        raise QualificationError("INPUT_SIZE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):
            raise QualificationError("INPUT_CHANGED")
        content = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    if (
        len(content) != before.st_size
        or _identity(after) != _identity(before)
        # Compare ctime only between observations of the same retained descriptor;
        # inode, size and mtime bind the path.
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


def _archive_pin(content: bytes, row: PinRow) -> str:
    digest = hashlib.sha256(content).hexdigest()
    if len(content) != row.archive_bytes or digest != row.archive_sha256:
        raise QualificationError("ARTIFACT_PIN")
    return digest


class _GzipMember:
    """Inflate exactly one gzip member of immutable bytes, bounding every decompressed byte."""

    def __init__(self, content: bytes, limit: int) -> None:
        self._view = memoryview(content)
        self._offset = 0
        self._engine = zlib.decompressobj(wbits=GZIP_WBITS)
        self._buffer = bytearray()
        self._limit = limit
        self._total = 0

    def _fill(self, wanted: int) -> None:
        engine = self._engine
        while len(self._buffer) < wanted and not engine.eof:
            source: bytes | memoryview = engine.unconsumed_tail
            if not source and self._offset < len(self._view):
                source = self._view[self._offset : self._offset + CHUNK_BYTES]
                self._offset += len(source)
            produced = engine.decompress(source, min(CHUNK_BYTES, self._limit - self._total + 1))
            if not produced and not source and not engine.eof:
                raise QualificationError("GZIP_TRUNCATED")
            self._total += len(produced)
            if self._total > self._limit:
                raise QualificationError("TAR_SIZE")
            self._buffer += produced

    def read(self, size: int) -> bytes:
        """Return ``size`` bytes, or fewer only at the end of the gzip member."""
        self._fill(size)
        value = bytes(self._buffer[:size])
        del self._buffer[:size]
        return value

    def finish(self) -> None:
        """Require the end of the one member, with no second member or trailing byte."""
        if self.read(1):
            raise QualificationError("TAR_FORMAT")
        rest = self._engine.unused_data + self._view[self._offset :].tobytes()
        if rest.startswith(GZIP_MAGIC):
            raise QualificationError("GZIP_SECOND_MEMBER")
        if rest:
            raise QualificationError("GZIP_TRAILING_BYTES")


def _member(member: tarfile.TarInfo, row: PinRow, limit: int) -> None:
    if member.type != tarfile.REGTYPE or member.linkname:
        raise QualificationError("TAR_MEMBER_TYPE")
    if member.name != row.member_name:
        raise QualificationError("TAR_MEMBER_NAME")
    if member.mode != ARCHIVE_MEMBER_MODE:
        raise QualificationError("TAR_MEMBER_MODE")
    if row.binary_bytes is not None and member.size != row.binary_bytes:
        raise QualificationError("BINARY_PIN")
    if not ELF_HEADER_BYTES <= member.size <= limit:
        raise QualificationError("BINARY_SIZE")


def _elf(header: bytes) -> None:
    if header[: len(ELF_IDENT)] != ELF_IDENT:
        raise QualificationError("BINARY_ELF")
    kind, machine, version = struct.unpack_from("<HHI", header, 16)
    header_size = struct.unpack_from("<H", header, 52)[0]
    if (
        kind not in ELF_EXECUTABLE_TYPES
        or machine != ELF_MACHINE_AARCH64
        or version != ELF_VERSION
        or header_size != ELF_HEADER_BYTES
    ):
        raise QualificationError("BINARY_TARGET")


def _binary(stream: _GzipMember, size: int) -> str:
    """Hash exactly ``size`` member bytes after checking their ELF header."""
    header = stream.read(ELF_HEADER_BYTES)
    if len(header) != ELF_HEADER_BYTES:
        raise QualificationError("TAR_MEMBER_TRUNCATED")
    _elf(header)
    digest = hashlib.sha256(header)
    remaining = size - ELF_HEADER_BYTES
    while remaining:
        chunk = stream.read(min(CHUNK_BYTES, remaining))
        if not chunk:
            raise QualificationError("TAR_MEMBER_TRUNCATED")
        remaining -= len(chunk)
        digest.update(chunk)
    return digest.hexdigest()


def _tail(stream: _GzipMember) -> None:
    """Accept only zero blocks after the member: at least two, and no data after them."""
    zero_blocks = 0
    while block := stream.read(TAR_BLOCK_BYTES):
        if len(block) != TAR_BLOCK_BYTES:
            raise QualificationError("TAR_FORMAT")
        if block.strip(b"\0"):
            if zero_blocks >= TAR_END_BLOCKS:
                raise QualificationError("TAR_DATA_AFTER_END")
            # Parse it, so an invalid block stays a format error rather than a second member.
            tarfile.TarInfo.frombuf(block, "utf-8", "strict")
            raise QualificationError("TAR_EXTRA_MEMBER")
        zero_blocks += 1
    if zero_blocks < TAR_END_BLOCKS:
        raise QualificationError("TAR_END_MISSING")


def _inspect(content: bytes, row: PinRow) -> tuple[int, str]:
    """Return the size and SHA256 of the single pinned member of the archive snapshot."""
    limit = _binary_limit(row)
    stream = _GzipMember(content, limit + TAR_OVERHEAD_BYTES)
    try:
        header = stream.read(TAR_BLOCK_BYTES)
        if len(header) != TAR_BLOCK_BYTES:
            raise QualificationError("TAR_FORMAT")
        if not header.strip(b"\0"):
            raise QualificationError("TAR_EMPTY")
        member = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
        _member(member, row, limit)
        digest = _binary(stream, member.size)
        if row.binary_sha256 is not None and digest != row.binary_sha256:
            raise QualificationError("BINARY_PIN")
        padding_size = -member.size % TAR_BLOCK_BYTES
        padding = stream.read(padding_size)
        if len(padding) != padding_size or padding.strip(b"\0"):
            raise QualificationError("TAR_PADDING")
        _tail(stream)
        stream.finish()
    except (tarfile.TarError, UnicodeError) as exc:
        raise QualificationError("TAR_FORMAT") from exc
    except zlib.error as exc:
        raise QualificationError("GZIP_FORMAT") from exc
    else:
        return member.size, digest


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _trees(path: str, size: int, digest: str) -> dict[str, object]:
    """The logical trader.cli-tree.v1 and candidate brain.cli.tree.v1 rows of one binary."""
    inventory = [
        {"path": path, "bytes": size, "mode": f"{INSTALLED_FILE_MODE:04o}", "sha256": digest}
    ]
    installed_inventory = [
        ["bin", "dir", INSTALLED_DIR_MODE, 0, None],
        [path, "file", INSTALLED_FILE_MODE, size, digest],
    ]
    # Exact IMAGE brain_root_policy.tree_sha256 shape: no trailing LF, integer modes.
    installed_tree = hashlib.sha256(
        json.dumps(
            [INSTALLED_TREE_FORMAT, installed_inventory], ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")
    ).hexdigest()
    return {
        "tree_format": TREE_FORMAT,
        "tree_inventory": inventory,
        "tree_sha256": hashlib.sha256(
            _canonical({"format": TREE_FORMAT, "files": inventory})
        ).hexdigest(),
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_inventory": installed_inventory,
        "candidate_installed_tree_sha256": installed_tree,
    }


def _manifest(
    row: PinRow, archive_bytes: int, archive_sha256: str, size: int, digest: str
) -> dict[str, object]:
    return {
        "format": BUNDLE_FORMAT,
        "provider": row.provider,
        "version": row.version,
        "platform": PLATFORM,
        "source_url": row.source_url,
        "artifact_path": _artifact_path(row),
        "artifact_format": ARTIFACT_FORMAT,
        "artifact_bytes": archive_bytes,
        "artifact_sha256": archive_sha256,
        "member_name": row.member_name,
        "binary_bytes": size,
        "binary_sha256": digest,
        **_trees(f"bin/{row.binary_name}", size, digest),
        "installed_tree_measured": False,
        "qualification": QUALIFICATION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


# --- Grok Build 1.0.52: two official npm tarballs plus the separately decoded ELF ------------

GROK_VERSION: Final = "1.0.52"
GROK_ARTIFACT_FORMAT: Final = "npm-tgz"
DECODED_MEMBER: Final = "artifact/grok-linux-arm64.elf"
DECODED_BYTES: Final = 160_670_952
DECODED_SHA256: Final = "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d"
DECODED_HEADER: Final = bytes.fromhex(
    "7f454c460201010000000000000000000200b70001000000006b3a020000000040000000"
    "00000000a89f93090000000000000000400038000a00400015001400"
)
DECODED_OPEN_REASON: Final = "INSTALLATION_AND_RUNTIME_OPEN"
# continuation-20261117/grok-payload/HOST_DATA_MEASUREMENT.json: DATA-only
# .NET Brotli decoding of the exact payload, complete input consumed. Subsequent
# HOST_DATA_MATERIALIZATION.json (011d1c7820d3...) independently rechecked the retained
# 160670952 bytes, digest and header. No installed/native runtime claim.
DECODED_PROVENANCE: Final = "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX"
PAYLOAD_ENCODING: Final = "brotli"

WRAPPER_LAUNCHER: Final = "package/bin/grok"
POSTINSTALL_MEMBER: Final = "package/bin/postinstall.js"
PACKAGE_JSON_MEMBER: Final = "package/package.json"
PAYLOAD_MEMBER: Final = "package/bin/grok.br"
# Measured 2026-11-12 by a stdlib header read of the pinned platform tarball (no extraction).
PAYLOAD_SHA256: Final = "727735de8615b3f96b0499c37d2b4ad9f0b803ff1bc8da71e856955570ec4f1c"
POSTINSTALL_COMMAND: Final = "node bin/postinstall.js"
LAUNCHER_SHEBANG: Final = b"#!/usr/bin/env node\n"
# Statements of the pinned postinstall.js (lines 27, 72, 78, 92 and 196), each present once.
VENDOR_CONTRACT_MARKERS: Final = (
    b"const CANONICAL_DIR = path.join(GROK_HOME, 'bin');",
    b"zlib.brotliDecompressSync(fs.readFileSync(brotliPath))",
    b"fs.chmodSync(tmp, 0o755)",
    b"const versionedName = `${binName}-${version}${EXE}`;",
    b"`grok${EXE}.br`",
)

# The DATA-only plan; tests bind it to GROK_SPEC and the packaged grok_cli decider profile.
GROK_INSTALL_BIN_DIR: Final = "/data/bin/grok_cli/1.0.52/bin"
GROK_INSTALL_BINARY_NAME: Final = "grok"
GROK_INSTALL_TARGET: Final = "/data/bin/grok_cli/1.0.52/bin/grok"

NPM_MEMBER_MTIME: Final = 499_162_500
TAR_END_BYTES: Final = 2 * TAR_BLOCK_BYTES
TAR_SLACK_BYTES: Final = 1024 * 1024
GZIP_CHUNK_BYTES: Final = 1024 * 1024
# Magic 1f8b, CM 8 (deflate), FLG 0: no FTEXT, FHCRC, FEXTRA, FNAME or FCOMMENT field.
GZIP_PREFIX: Final = b"\x1f\x8b\x08\x00"
USTAR_MAGIC: Final = b"ustar\x0000"
NAME_FIELD: Final = slice(0, 100)
NAME_FIELD_BYTES: Final = 100
MAGIC_FIELD: Final = slice(257, 265)
PREFIX_FIELD: Final = slice(345, 500)
SRI_PREFIX: Final = "sha512-"
SHA512_BYTES: Final = 64
LINK_TYPES: Final = frozenset({tarfile.LNKTYPE, tarfile.SYMTYPE})
PAX_TYPES: Final = frozenset({tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE})

Census = tuple[tuple[str, int, int], ...]


@dataclass(frozen=True, slots=True)
class NpmPin:
    """One approved registry tarball: identity, SRI and its exact (path, mode, bytes) census."""

    role: str
    package: str
    source_url: str
    artifact_member: str
    size: int
    sha256: str
    integrity: str
    census: Census


# Pins: .cache/p8-cli-artifacts/PROVENANCE.json (VERIFIED 2026-11-12) and its registry metadata
# grok-1.0.52/meta/{grok,grok-linux-arm64}.json (dist.integrity, fileCount 5/4, unpackedSize
# 18250/48847015). Census measured by the planner on 2026-11-12 and re-read before this tool.
WRAPPER_PIN: Final = NpmPin(
    role="wrapper",
    package="@xai-official/grok",
    source_url="https://registry.npmjs.org/@xai-official/grok/-/grok-1.0.52.tgz",
    artifact_member="artifact/grok-1.0.52.tgz",
    size=5507,
    sha256="6f257a462ee318e6beadaf337873c2245f997d491509324afcf327b08770af98",
    integrity=(
        "sha512-mWNiJL++3cUoD9QVDWHZmhLdpmRNAu1nHQs1sMT10UNQMczBZflqdtr09XRyuKEKEle61L/1/YWDtxip840b8g=="
    ),
    census=(
        ("package/bin/grok", 0o755, 208),
        ("package/bin/grok-bootstrap.js", 0o644, 5245),
        ("package/bin/postinstall.js", 0o644, 10799),
        ("package/package.json", 0o644, 817),
        ("package/README.md", 0o644, 1181),
    ),
)
PLATFORM_PIN: Final = NpmPin(
    role="platform",
    package="@xai-official/grok-linux-arm64",
    source_url=(
        "https://registry.npmjs.org/@xai-official/grok-linux-arm64/-/grok-linux-arm64-1.0.52.tgz"
    ),
    artifact_member="artifact/grok-linux-arm64-1.0.52.tgz",
    size=48_810_712,
    sha256="8b8c85cf7439c35e3271ce927e2b92a8d19ca8a24eedde1b834636aefd630a06",
    integrity=(
        "sha512-aweQyHPi5r+qMG0BUp1XH22R7RGeQNYhqQMpePlsjyGesd5/v79HQPs9PIkKLjrcX4uz5cFFe8RcnkKu5J5zCA=="
    ),
    census=(
        ("package/bin/grok.br", 0o644, 48_838_260),
        ("package/package.json", 0o644, 383),
        ("package/README.md", 0o644, 377),
        ("package/THIRD_PARTY_NOTICES.md", 0o644, 7995),
    ),
)

WRAPPER_OS: Final = ["darwin", "linux", "win32"]
WRAPPER_CPU: Final = ["arm64", "x64"]
PLATFORM_OS: Final = ["linux"]
PLATFORM_CPU: Final = ["arm64"]
WRAPPER_BIN: Final = {"grok": "bin/grok"}


@dataclass(frozen=True, slots=True)
class _NpmQualified:
    content: bytes
    sha256: str
    members: list[dict[str, object]]
    contents: dict[str, bytes]


def _sri(text: object) -> bytes:
    """Decode one strict canonical ``sha512-<base64>`` SRI into its 64-byte digest."""
    if type(text) is not str or not text.startswith(SRI_PREFIX):
        raise QualificationError("SRI_FORMAT")
    encoded = text.removeprefix(SRI_PREFIX)
    try:
        digest = base64.b64decode(encoded.encode("ascii"), validate=True)
    except ValueError as exc:
        raise QualificationError("SRI_FORMAT") from exc
    if len(digest) != SHA512_BYTES or base64.b64encode(digest).decode("ascii") != encoded:
        raise QualificationError("SRI_FORMAT")
    return digest


def _npm_gunzip(content: bytes, limit: int) -> bytes:
    """Inflate exactly one gzip member, bounded by ``limit`` output bytes."""
    if content[: len(GZIP_PREFIX)] != GZIP_PREFIX:
        raise QualificationError("GZIP_HEADER")
    decoder = zlib.decompressobj(wbits=GZIP_WBITS)
    output = bytearray()
    pending = content
    while True:
        try:
            chunk = decoder.decompress(pending, GZIP_CHUNK_BYTES)
        except zlib.error as exc:
            raise QualificationError("GZIP_FORMAT") from exc
        output += chunk
        if len(output) > limit:
            raise QualificationError("TAR_SIZE")
        if decoder.eof:
            break
        pending = decoder.unconsumed_tail
        if not pending and not chunk:
            raise QualificationError("GZIP_TRUNCATED")
    if decoder.unused_data[: len(GZIP_MAGIC)] == GZIP_MAGIC:
        raise QualificationError("GZIP_MULTIPLE_MEMBERS")
    if decoder.unused_data:
        raise QualificationError("GZIP_TRAILING")
    return bytes(output)


def _padded(size: int) -> int:
    return size + (-size % TAR_BLOCK_BYTES)


def _tar_length(census: Census) -> int:
    return sum(TAR_BLOCK_BYTES + _padded(size) for _, _, size in census) + TAR_END_BYTES


def _npm_header(block: bytes) -> tarfile.TarInfo:
    """One strict USTAR regular-file header; every other entry kind has its own refusal."""
    try:
        member = tarfile.TarInfo.frombuf(block, "utf-8", "strict")
    except (tarfile.TarError, ValueError) as exc:
        raise QualificationError("TAR_HEADER") from exc
    if member.type in LINK_TYPES or member.linkname:
        raise QualificationError("TAR_LINK")
    if member.type in PAX_TYPES:
        raise QualificationError("TAR_PAX")
    if member.type == tarfile.DIRTYPE:
        raise QualificationError("TAR_DIRECTORY")
    if member.type != tarfile.REGTYPE:
        raise QualificationError("TAR_ENTRY_TYPE")
    if block[MAGIC_FIELD] != USTAR_MAGIC:
        raise QualificationError("TAR_NOT_USTAR")
    if block[PREFIX_FIELD].strip(b"\0"):
        raise QualificationError("TAR_PREFIX")
    return member


def _npm_check_member(
    block: bytes, member: tarfile.TarInfo, expected: tuple[str, int, int]
) -> None:
    name, mode, size = expected
    if block[NAME_FIELD] != name.encode("ascii").ljust(NAME_FIELD_BYTES, b"\0"):
        raise QualificationError("TAR_MEMBER_NAME")
    if member.mode != mode:
        raise QualificationError("TAR_MEMBER_MODE")
    if member.size != size:
        raise QualificationError("TAR_MEMBER_SIZE")
    owner = (member.uid, member.gid, member.mtime, member.uname, member.gname)
    if owner != (0, 0, NPM_MEMBER_MTIME, "", ""):
        raise QualificationError("TAR_MEMBER_METADATA")


def _npm_trailer(tail: bytes) -> None:
    first = tail[:TAR_BLOCK_BYTES]
    if first.strip(b"\0"):
        _npm_header(first)  # a link, pax or directory entry keeps its own diagnostic
        raise QualificationError("TAR_MEMBER_EXTRA")
    if tail != bytes(TAR_END_BYTES):
        raise QualificationError("TAR_TRAILER")


def _npm_members(
    archive: bytes, census: Census
) -> tuple[list[dict[str, object]], dict[str, bytes]]:
    """Walk the exact census in order; nothing is written to the filesystem."""
    rows: list[dict[str, object]] = []
    contents: dict[str, bytes] = {}
    offset = 0
    for expected in census:
        block = archive[offset : offset + TAR_BLOCK_BYTES]
        if len(block) != TAR_BLOCK_BYTES:
            raise QualificationError("TAR_TRUNCATED")
        if not block.strip(b"\0"):
            raise QualificationError("TAR_MEMBER_MISSING")
        member = _npm_header(block)
        _npm_check_member(block, member, expected)
        start = offset + TAR_BLOCK_BYTES
        end = start + member.size
        offset = start + _padded(member.size)
        if offset > len(archive):
            raise QualificationError("TAR_TRUNCATED")
        if archive[end:offset].strip(b"\0"):
            raise QualificationError("TAR_PADDING")
        data = archive[start:end]
        rows.append(
            {
                "path": member.name,
                "mode": f"{member.mode:04o}",
                "bytes": member.size,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        contents[member.name] = data
    _npm_trailer(archive[offset:])
    return rows, contents


def _npm_qualify(pin: NpmPin, path: Path) -> _NpmQualified:
    """Size, SHA256 and SRI of one snapshot, then its strict in-memory census."""
    expected_sri = _sri(pin.integrity)
    content = _snapshot(path, pin.size)
    if len(content) != pin.size:
        raise QualificationError("ARTIFACT_SIZE")
    digest = hashlib.sha256(content).hexdigest()
    if digest != pin.sha256:
        raise QualificationError("ARTIFACT_SHA256")
    if hashlib.sha512(content).digest() != expected_sri:
        raise QualificationError("SRI_MISMATCH")
    archive = _npm_gunzip(content, _tar_length(pin.census) + TAR_SLACK_BYTES)
    members, contents = _npm_members(archive, pin.census)
    return _NpmQualified(content, digest, members, contents)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise QualificationError("PACKAGE_DUPLICATE_KEY")
    return result


def _constant(_value: str) -> object:
    raise QualificationError("PACKAGE_NONFINITE")


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise QualificationError("PACKAGE_NONFINITE")
    return value


def _package_json(raw: bytes) -> dict[str, object]:
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=_finite,
        )
    except QualificationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise QualificationError("PACKAGE_JSON") from exc
    if type(data) is not dict:
        raise QualificationError("PACKAGE_JSON")
    return data


def _common_facts(
    data: Mapping[str, object], pin: NpmPin, oses: list[str], cpus: list[str]
) -> None:
    if data.get("name") != pin.package:
        raise QualificationError("PACKAGE_NAME")
    if data.get("version") != GROK_VERSION:
        raise QualificationError("PACKAGE_VERSION")
    if data.get("os") != oses or data.get("cpu") != cpus:
        raise QualificationError("PACKAGE_PLATFORM")


def _wrapper_facts(raw: bytes) -> None:
    data = _package_json(raw)
    _common_facts(data, WRAPPER_PIN, WRAPPER_OS, WRAPPER_CPU)
    if data.get("bin") != WRAPPER_BIN:
        raise QualificationError("PACKAGE_BIN")
    optional = data.get("optionalDependencies")
    if type(optional) is not dict or optional.get(PLATFORM_PIN.package) != GROK_VERSION:
        raise QualificationError("PACKAGE_OPTIONAL_DEPENDENCY")
    if data.get("scripts") != {"postinstall": POSTINSTALL_COMMAND}:
        raise QualificationError("PACKAGE_SCRIPTS")


def _platform_facts(raw: bytes) -> None:
    data = _package_json(raw)
    _common_facts(data, PLATFORM_PIN, PLATFORM_OS, PLATFORM_CPU)
    if "bin" in data:
        raise QualificationError("PACKAGE_BIN")
    if "scripts" in data:
        raise QualificationError("PACKAGE_SCRIPTS")


def _vendor_contract(wrapper: Mapping[str, bytes], platform: Mapping[str, bytes]) -> None:
    script = wrapper[POSTINSTALL_MEMBER]
    if not wrapper[WRAPPER_LAUNCHER].startswith(LAUNCHER_SHEBANG) or any(
        script.count(marker) != 1 for marker in VENDOR_CONTRACT_MARKERS
    ):
        raise QualificationError("VENDOR_CONTRACT")
    if hashlib.sha256(platform[PAYLOAD_MEMBER]).hexdigest() != PAYLOAD_SHA256:
        raise QualificationError("PAYLOAD_PIN")


def _decoded_identity(size: int, digest: str, header: bytes) -> tuple[int, str, str]:
    """The same fixed decoded identity for supplied bytes and a measured stream."""
    if size != DECODED_BYTES:
        raise QualificationError("DECODED_SIZE")
    if digest != DECODED_SHA256:
        raise QualificationError("DECODED_SHA256")
    if len(header) != ELF_HEADER_BYTES or header[:7] != b"\x7fELF\x02\x01\x01":
        raise QualificationError("DECODED_ELF")
    if struct.unpack_from("<HHI", header, 16) != (2, 183, 1) or header != DECODED_HEADER:
        raise QualificationError("DECODED_ELF")
    return size, digest, header.hex()


def decoded_facts(content: bytes) -> tuple[int, str, str]:
    """Check supplied decoded bytes only; never invoke a decoder or executable."""
    if len(content) != DECODED_BYTES:
        raise QualificationError("DECODED_SIZE")
    return _decoded_identity(
        len(content), hashlib.sha256(content).hexdigest(), content[:ELF_HEADER_BYTES]
    )


_BROTLI_SONAME: Final = "libbrotlidec.so.1"
_BROTLI_ERROR: Final = 0
_BROTLI_SUCCESS: Final = 1
_BROTLI_NEEDS_INPUT: Final = 2
_BROTLI_NEEDS_OUTPUT: Final = 3
_BROTLI_CLEANUP_NOTE: Final = "Grok Brotli decoder cleanup failed"


class _GrokDecodeStream(Protocol):
    @property
    def remaining(self) -> int: ...

    @property
    def version(self) -> int: ...

    def read(self, capacity: int) -> tuple[int, bytes, int]: ...

    def finished(self) -> bool: ...

    def close(self) -> None: ...


def _bind_grok_brotli(library: ctypes.CDLL) -> None:
    """Brotli v1.1 decode.h/types.h: streaming counters, opaque state, default allocator."""
    # ABI: https://raw.githubusercontent.com/google/brotli/v1.1.0/c/include/brotli/decode.h
    pointer = ctypes.POINTER(ctypes.c_uint8)
    counter = ctypes.POINTER(ctypes.c_size_t)
    library.BrotliDecoderCreateInstance.argtypes = [ctypes.c_void_p] * 3
    library.BrotliDecoderCreateInstance.restype = ctypes.c_void_p
    library.BrotliDecoderDestroyInstance.argtypes = [ctypes.c_void_p]
    library.BrotliDecoderDestroyInstance.restype = None
    library.BrotliDecoderDecompressStream.argtypes = [
        ctypes.c_void_p,
        counter,
        ctypes.POINTER(pointer),
        counter,
        ctypes.POINTER(pointer),
        counter,
    ]
    library.BrotliDecoderDecompressStream.restype = ctypes.c_int
    library.BrotliDecoderIsFinished.argtypes = [ctypes.c_void_p]
    library.BrotliDecoderIsFinished.restype = ctypes.c_int
    library.BrotliDecoderVersion.argtypes = []
    library.BrotliDecoderVersion.restype = ctypes.c_uint32


class _NativeGrokDecodeStream:
    def __init__(self, content: bytes) -> None:
        library = ctypes.CDLL(_BROTLI_SONAME)
        _bind_grok_brotli(library)
        self._library = library
        self._version = cast("int", library.BrotliDecoderVersion())
        self._input = (ctypes.c_uint8 * len(content)).from_buffer_copy(content)
        self._next_input = ctypes.cast(self._input, ctypes.POINTER(ctypes.c_uint8))
        self._remaining = ctypes.c_size_t(len(content))
        self._output = (ctypes.c_uint8 * CHUNK_BYTES)()
        self._state = cast("int | None", library.BrotliDecoderCreateInstance(None, None, None))
        if not self._state:
            raise QualificationError("BROTLI_STATE")

    @property
    def remaining(self) -> int:
        return self._remaining.value

    @property
    def version(self) -> int:
        return self._version

    def read(self, capacity: int) -> tuple[int, bytes, int]:
        if self._state is None:
            raise QualificationError("BROTLI_STATE")
        if not 0 < capacity <= CHUNK_BYTES:
            raise QualificationError("BROTLI_OUTPUT_BOUND")
        available = ctypes.c_size_t(capacity)
        cursor = ctypes.cast(self._output, ctypes.POINTER(ctypes.c_uint8))
        total = ctypes.c_size_t()
        result = cast(
            "int",
            self._library.BrotliDecoderDecompressStream(
                self._state,
                ctypes.byref(self._remaining),
                ctypes.byref(self._next_input),
                ctypes.byref(available),
                ctypes.byref(cursor),
                ctypes.byref(total),
            ),
        )
        if available.value > capacity:
            raise QualificationError("BROTLI_COUNTS")
        return result, ctypes.string_at(self._output, capacity - available.value), total.value

    def finished(self) -> bool:
        if self._state is None:
            raise QualificationError("BROTLI_STATE")
        return bool(self._library.BrotliDecoderIsFinished(self._state))

    def close(self) -> None:
        state, self._state = self._state, None
        if state is not None:
            self._library.BrotliDecoderDestroyInstance(state)


def _new_grok_decode_stream(content: bytes) -> _GrokDecodeStream:
    if sys.platform != "linux":
        raise QualificationError("GROK_LINUX_REQUIRED")
    try:
        return _NativeGrokDecodeStream(content)
    except (OSError, AttributeError):
        raise QualificationError("BROTLI_UNAVAILABLE") from None


def _grok_decode_step(stream: _GrokDecodeStream, written: int) -> tuple[int, bytes, int, int, int]:
    before = stream.remaining
    room = min(CHUNK_BYTES, DECODED_BYTES - written + 1)
    status, piece, total = stream.read(room)
    remaining = stream.remaining
    if not 0 <= remaining <= before or len(piece) > room or total != written + len(piece):
        raise QualificationError("BROTLI_COUNTS")
    written += len(piece)
    if written > DECODED_BYTES:
        raise QualificationError("BROTLI_OUTPUT_BOUND")
    return status, piece, written, before, remaining


def _grok_decode_pending(status: int, before: int, remaining: int, piece: bytes) -> None:
    if status == _BROTLI_ERROR:
        raise QualificationError("BROTLI_INVALID")
    if status not in {_BROTLI_NEEDS_INPUT, _BROTLI_NEEDS_OUTPUT}:
        raise QualificationError("BROTLI_STATUS")
    if status == _BROTLI_NEEDS_INPUT and not remaining:
        raise QualificationError("BROTLI_TRUNCATED")
    if remaining == before and not piece:
        raise QualificationError("BROTLI_NO_PROGRESS")


def _grok_decode_result(
    stream: _GrokDecodeStream, payload: bytes, written: int, digest: str, header: bytes
) -> dict[str, object]:
    if stream.remaining or not stream.finished():
        raise QualificationError("BROTLI_TRAILING")
    size, sha256, first = _decoded_identity(written, digest, header)
    return {
        "decoder": _BROTLI_SONAME,
        "decoder_version": stream.version,
        "platform": "linux",
        "payload_bytes": len(payload),
        "input_consumed": len(payload),
        "decoder_finished": True,
        "decoded_bytes": size,
        "decoded_sha256": sha256,
        "decoded_header64": first,
    }


def _close_grok_decode(stream: _GrokDecodeStream, primary: BaseException | None) -> None:
    try:
        stream.close()
    except BaseException as cleanup:
        cleanup.add_note(_BROTLI_CLEANUP_NOTE)
        if primary is not None:
            primary.add_note(_BROTLI_CLEANUP_NOTE)
            raise primary from cleanup
        raise


def _decode_grok_linux_payload(payload: bytes) -> dict[str, object]:
    """Measure one fixed payload with bounded streaming output; never save or execute it."""
    stream = _new_grok_decode_stream(payload)
    primary: BaseException | None = None
    try:
        digest = hashlib.sha256()
        header = bytearray()
        written = 0
        while True:
            status, piece, written, before, remaining = _grok_decode_step(stream, written)
            digest.update(piece)
            header.extend(piece[: ELF_HEADER_BYTES - len(header)])
            if status == _BROTLI_SUCCESS:
                return _grok_decode_result(
                    stream, payload, written, digest.hexdigest(), bytes(header)
                )
            _grok_decode_pending(status, before, remaining, piece)
    except BaseException as error:
        primary = error
        raise
    finally:
        _close_grok_decode(stream, primary)


def grok_linux_decode_facts(
    npm_wrapper: Path, npm_platform: Path, decoded_binary: Path
) -> dict[str, object]:
    """Independent Linux DATA facts using the same qualified inputs; no admission or output."""
    wrapper = _npm_qualify(WRAPPER_PIN, npm_wrapper)
    platform = _npm_qualify(PLATFORM_PIN, npm_platform)
    _wrapper_facts(wrapper.contents[PACKAGE_JSON_MEMBER])
    _platform_facts(platform.contents[PACKAGE_JSON_MEMBER])
    _vendor_contract(wrapper.contents, platform.contents)
    decoded_facts(_snapshot(decoded_binary, DECODED_BYTES))
    facts = _decode_grok_linux_payload(platform.contents[PAYLOAD_MEMBER])
    return {
        **facts,
        "provider": GROK_PROVIDER,
        "version": GROK_VERSION,
        "wrapper_sha256": wrapper.sha256,
        "platform_sha256": platform.sha256,
        "payload_sha256": PAYLOAD_SHA256,
        "installable": False,
        "installed_tree_measured": False,
        "installed": False,
        "executed": False,
        "signature_verified": False,
    }


def _cli_grok_linux_decode(
    provider: str, wrapper: Path | None, platform: Path | None, artifact: Path
) -> dict[str, object]:
    if provider != GROK_PROVIDER or wrapper is None or platform is None:
        raise QualificationError("INPUT_LAYOUT")
    return grok_linux_decode_facts(wrapper, platform, artifact)


def require_runtime_open(record: Mapping[str, object]) -> None:
    """A measured artifact is never an installed tree or a runtime acceptance result."""
    if any(
        record.get(name) is not False
        for name in (
            "installable",
            "installed_tree_measured",
            "installed",
            "executed",
            "signature_verified",
        )
    ):
        raise QualificationError("RUNTIME_STATE")
    if (
        record.get("decoded_binary_measured") is not True
        or record.get("artifact_preparation_complete") is not True
        or record.get("open_reason") != DECODED_OPEN_REASON
        or record.get("decoded_provenance") != DECODED_PROVENANCE
    ):
        raise QualificationError("DECODED_BINARY_STATE")


def _package_row(pin: NpmPin, qualified: _NpmQualified) -> dict[str, object]:
    return {
        "role": pin.role,
        "package": pin.package,
        "version": GROK_VERSION,
        "source_url": pin.source_url,
        "artifact_path": pin.artifact_member,
        "bytes": len(qualified.content),
        "sha256": qualified.sha256,
        "integrity": pin.integrity,
        "integrity_verified": True,
        "members": qualified.members,
    }


def _grok_manifest(
    wrapper: _NpmQualified, platform: _NpmQualified, decoded: bytes
) -> dict[str, object]:
    """The Grok row's manifest: both tarballs, the vendor contract and the decoded binary."""
    size, digest, header = decoded_facts(decoded)
    payload = platform.contents[PAYLOAD_MEMBER]
    record: dict[str, object] = {
        "format": BUNDLE_FORMAT,
        "provider": GROK_PROVIDER,
        "version": GROK_VERSION,
        "platform": PLATFORM,
        "source_url": PLATFORM_PIN.source_url,
        "source_manifest_sha256": None,
        "artifact_path": PLATFORM_PIN.artifact_member,
        "artifact_format": GROK_ARTIFACT_FORMAT,
        "artifact_bytes": len(platform.content),
        "artifact_sha256": platform.sha256,
        "vendor_sha256": None,
        **_trees(f"bin/{GROK_INSTALL_BINARY_NAME}", size, digest),
        "installed_tree_measured": False,
        "qualification": QUALIFICATION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "npm_packages": [_package_row(WRAPPER_PIN, wrapper), _package_row(PLATFORM_PIN, platform)],
        "vendor_install_contract": {
            "lifecycle_script": "postinstall",
            "command": POSTINSTALL_COMMAND,
            "script_member": POSTINSTALL_MEMBER,
            "payload_member": PAYLOAD_MEMBER,
            "payload_encoding": PAYLOAD_ENCODING,
            "decoder": "node zlib.brotliDecompressSync",
            "destination": f"GROK_HOME/bin/grok-{GROK_VERSION}",
            "destination_mode": "0755",
            "decoded_binary_in_tarballs": False,
            "wrapper_launcher": WRAPPER_LAUNCHER,
            "wrapper_launcher_kind": "node",
            "wrapper_launcher_used": False,
        },
        "payload_member": PAYLOAD_MEMBER,
        "payload_encoding": PAYLOAD_ENCODING,
        "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "decoded_binary_path": DECODED_MEMBER,
        "decoded_binary_measured": True,
        "decoded_binary_bytes": size,
        "decoded_binary_sha256": digest,
        "decoded_elf_header": header,
        "decoded_provenance": DECODED_PROVENANCE,
        "artifact_preparation_complete": True,
        "installable": False,
        "open_reason": DECODED_OPEN_REASON,
        "install_plan": {
            "kind": "DATA_ONLY",
            "provider": GROK_PROVIDER,
            "binary_name": GROK_INSTALL_BINARY_NAME,
            "bin_dir": GROK_INSTALL_BIN_DIR,
            "target": GROK_INSTALL_TARGET,
            "mode": f"{INSTALLED_FILE_MODE:04o}",
            "source": DECODED_MEMBER,
            "sha256": digest,
        },
    }
    require_runtime_open(record)
    return record


# --- Ollama 0.40.3 CPU server: the same bundle envelope, a closed multi-file row -------------

OLLAMA_PROVIDER: Final = "ollama"
OLLAMA_ARTIFACT_FORMAT: Final = "ollama-cpu-tar"
OLLAMA_ARTIFACT_PATH: Final = "artifact/ollama-linux-arm64-cpu.tar"
OLLAMA_TREE_FORMAT: Final = "trader.cli-tree.v2"
OLLAMA_INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v2"
OLLAMA_MAX_BUNDLE_BYTES: Final = 512 * 1024 * 1024
OLLAMA_GPU_DIRECTORIES: Final = ("lib/ollama/cuda_v12/", "lib/ollama/cuda_v13/")

OLLAMA_VERSION: Final = "0.40.3"


OLLAMA_SOURCE_URL: Final = (
    "https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst"
)


OLLAMA_ARCHIVE_BYTES: Final = 1_558_419_074


OLLAMA_ARCHIVE_SHA256: Final = "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8"


OLLAMA_VENDOR_TAR_BYTES: Final = 2_248_079_360


OLLAMA_CHUNK_BYTES: Final = 1024 * 1024


OLLAMA_WINDOW_LOG_MAX: Final = 23


OLLAMA_GNU_MAGIC: Final = b"ustar  \0"


@dataclass(frozen=True, slots=True)
class _OllamaMember:
    name: str
    kind: str
    size: int
    mode: int
    link: str


OLLAMA_CENSUS: Final = (
    _OllamaMember("bin/ollama", "0", 27537032, 0o755, ""),
    _OllamaMember("lib/ollama/CPP_HTTPLIB_LICENSE", "0", 1075, 0o644, ""),
    _OllamaMember("lib/ollama/GO_LICENSE", "0", 122002, 0o644, ""),
    _OllamaMember("lib/ollama/LLAMA_CPP_LICENSE", "0", 1078, 0o644, ""),
    _OllamaMember("lib/ollama/LLAMA_CPP_VENDORS_LICENSE", "0", 7257, 0o644, ""),
    _OllamaMember("lib/ollama/cuda_v12/", "5", 0, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v12/libcudart.so.12", "2", 0, 0o777, "libcudart.so.12.8.90"),
    _OllamaMember("lib/ollama/cuda_v12/libcublasLt.so.12.8.5.5", "0", 719833184, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v12/libcublas.so.12", "2", 0, 0o777, "libcublas.so.12.8.5.5"),
    _OllamaMember(
        "lib/ollama/cuda_v12/libcublasLt.so.12", "2", 0, 0o777, "libcublasLt.so.12.8.5.5"
    ),
    _OllamaMember("lib/ollama/cuda_v12/libggml-cuda.so", "0", 416305680, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v12/libcudart.so.12.8.90", "0", 724096, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v12/libcublas.so.12.8.5.5", "0", 115326664, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v13/", "5", 0, 0o755, ""),
    _OllamaMember(
        "lib/ollama/cuda_v13/libcublasLt.so.13", "2", 0, 0o777, "libcublasLt.so.13.1.1.3"
    ),
    _OllamaMember("lib/ollama/cuda_v13/libcudart.so.13.0.96", "0", 707752, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v13/libggml-cuda.so", "0", 252203552, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v13/libcublasLt.so.13.1.1.3", "0", 629945952, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v13/libcublas.so.13.1.1.3", "0", 61910216, 0o755, ""),
    _OllamaMember("lib/ollama/cuda_v13/libcublas.so.13", "2", 0, 0o777, "libcublas.so.13.1.1.3"),
    _OllamaMember("lib/ollama/cuda_v13/libcudart.so.13", "2", 0, 0o777, "libcudart.so.13.0.96"),
    _OllamaMember("lib/ollama/libggml-base.so", "2", 0, 0o777, "libggml-base.so.0"),
    _OllamaMember("lib/ollama/libggml-base.so.0", "2", 0, 0o777, "libggml-base.so.0.25.3"),
    _OllamaMember("lib/ollama/libggml-base.so.0.25.3", "0", 858848, 0o755, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.0_1.so", "0", 923952, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.2_1.so", "0", 923624, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.2_2.so", "0", 923624, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.2_3.so", "0", 923616, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.6_1.so", "0", 989104, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv8.6_2.so", "0", 989104, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv9.2_1.so", "0", 989104, 0o644, ""),
    _OllamaMember("lib/ollama/libggml-cpu-armv9.2_2.so", "0", 989104, 0o644, ""),
    _OllamaMember("lib/ollama/libggml.so", "2", 0, 0o777, "libggml.so.0"),
    _OllamaMember("lib/ollama/libggml.so.0", "2", 0, 0o777, "libggml.so.0.25.3"),
    _OllamaMember("lib/ollama/libggml.so.0.25.3", "0", 266216, 0o755, ""),
    _OllamaMember("lib/ollama/libgomp.so.1", "2", 0, 0o777, "libgomp.so.1.0.0"),
    _OllamaMember("lib/ollama/libgomp.so.1.0.0", "0", 271576, 0o755, ""),
    _OllamaMember("lib/ollama/libllama-common.so", "2", 0, 0o777, "libllama-common.so.0"),
    _OllamaMember("lib/ollama/libllama-common.so.0", "2", 0, 0o777, "libllama-common.so.0.5.0"),
    _OllamaMember("lib/ollama/libllama-common.so.0.5.0", "0", 4614416, 0o755, ""),
    _OllamaMember("lib/ollama/libllama-quantize-impl.so", "0", 68560, 0o755, ""),
    _OllamaMember("lib/ollama/libllama-server-impl.so", "0", 3168584, 0o755, ""),
    _OllamaMember("lib/ollama/libllama.so", "2", 0, 0o777, "libllama.so.0"),
    _OllamaMember("lib/ollama/libllama.so.0", "2", 0, 0o777, "libllama.so.0.5.0"),
    _OllamaMember("lib/ollama/libllama.so.0.5.0", "0", 3763160, 0o755, ""),
    _OllamaMember("lib/ollama/libmtmd.so", "2", 0, 0o777, "libmtmd.so.0"),
    _OllamaMember("lib/ollama/libmtmd.so.0", "2", 0, 0o777, "libmtmd.so.0.5.0"),
    _OllamaMember("lib/ollama/libmtmd.so.0.5.0", "0", 1385096, 0o755, ""),
    _OllamaMember("lib/ollama/libomp.so", "0", 1231728, 0o755, ""),
    _OllamaMember("lib/ollama/llama-quantize", "0", 68384, 0o755, ""),
    _OllamaMember("lib/ollama/llama-server", "0", 68384, 0o755, ""),
)


def _ollama_identity(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _ollama_path(name: str) -> tuple[str, ...]:
    if not name or "\\" in name or "\0" in name or ":" in name or not name.isascii():
        raise QualificationError("MEMBER_PATH")
    parts = tuple(name.split("/"))
    if any(part in {"", ".", ".."} for part in parts):
        raise QualificationError("MEMBER_PATH")
    if parts != ("bin", "ollama") and parts[:2] != ("lib", "ollama"):
        raise QualificationError("MEMBER_PATH")
    return parts


def _ollama_link_target(name: str, target: str) -> str:
    if (
        not target
        or target.startswith("/")
        or "\\" in target
        or "\0" in target
        or ":" in target
        or not target.isascii()
    ):
        raise QualificationError("LINK_TARGET")
    parts = list(_ollama_path(name)[:-1])
    for part in target.split("/"):
        if part in {"", "."}:
            raise QualificationError("LINK_TARGET")
        if part == "..":
            if not parts:
                raise QualificationError("LINK_TARGET")
            parts.pop()
        else:
            parts.append(part)
    resolved = "/".join(parts)
    _ollama_path(resolved)
    return resolved


def _ollama_member_name(row: _OllamaMember) -> str:
    name = row.name[:-1] if row.kind == "5" and row.name.endswith("/") else row.name
    _ollama_path(name)
    if row.kind not in {"0", "2", "5"} or row.size < 0:
        raise QualificationError("MEMBER_KIND")
    if row.kind != "0" and row.size != 0:
        raise QualificationError("MEMBER_SIZE")
    allowed = {"0": {0o644, 0o755}, "2": {0o777}, "5": {0o755}}
    if row.mode not in allowed[row.kind]:
        raise QualificationError("MEMBER_MODE")
    if (row.kind == "2") != bool(row.link):
        raise QualificationError("LINK_TARGET")
    return name


def _ollama_link_resolves(name: str, row: _OllamaMember, by_name: dict[str, _OllamaMember]) -> None:
    target = _ollama_link_target(name, row.link)
    seen = {name}
    while True:
        if target in seen:
            raise QualificationError("LINK_CYCLE")
        seen.add(target)
        item = by_name.get(target)
        if item is None:
            raise QualificationError("LINK_MISSING")
        if item.kind == "0":
            return
        if item.kind != "2":
            raise QualificationError("LINK_TARGET")
        target = _ollama_link_target(target, item.link)


def _ollama_validate_members(members: Sequence[_OllamaMember]) -> None:
    """Validate actual parsed archive metadata, never a census of our own code."""
    by_name: dict[str, _OllamaMember] = {}
    for row in members:
        name = _ollama_member_name(row)
        if name in by_name:
            raise QualificationError("CENSUS_DUPLICATE")
        by_name[name] = row
    for name, row in by_name.items():
        parents = _ollama_path(name)[:-1]
        for count in range(1, len(parents) + 1):
            parent = by_name.get("/".join(parents[:count]))
            if parent is not None and parent.kind != "5":
                raise QualificationError("MEMBER_PARENT")
        if row.kind == "2":
            _ollama_link_resolves(name, row, by_name)


class _ZstdDecoder(Protocol):
    @property
    def eof(self) -> bool: ...

    @property
    def needs_input(self) -> bool: ...

    @property
    def unused_data(self) -> bytes: ...

    def decompress(self, data: bytes, max_length: int) -> bytes: ...


class _ZstdParameters(Protocol):
    @property
    def window_log_max(self) -> int: ...


class _ZstdAPI(Protocol):
    @property
    def ZstdError(self) -> type[Exception]: ...  # noqa: N802 -- Actual stdlib API name.

    @property
    def DecompressionParameter(self) -> _ZstdParameters: ...  # noqa: N802 -- Stdlib API name.

    def ZstdDecompressor(  # noqa: N802 -- Actual stdlib constructor name.
        self, *, options: Mapping[int, int]
    ) -> _ZstdDecoder: ...


def _ollama_zstd() -> _ZstdAPI:
    """Load the actual Python3.14 stdlib only for this row; no fallback implementation."""
    return cast("_ZstdAPI", import_module("compression.zstd"))


def _ollama_new_decoder() -> _ZstdDecoder:
    api = _ollama_zstd()
    try:
        return api.ZstdDecompressor(
            options={api.DecompressionParameter.window_log_max: OLLAMA_WINDOW_LOG_MAX}
        )
    except api.ZstdError as exc:
        raise QualificationError("ZSTD_FORMAT") from exc


class _OllamaReader:
    """Bounded zstd frames; exact archive hash binds all compressed frames and bytes."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self._api = _ollama_zstd()
        self.decoder = _ollama_new_decoder()
        self.compressed_hash = hashlib.sha256()
        self.compressed_bytes = 0
        self.tar_bytes = 0
        self.tar_hash = hashlib.sha256()
        self.ended = False
        self.pending = b""

    def _compressed(self) -> bytes:
        raw = self.stream.read(
            min(OLLAMA_CHUNK_BYTES, OLLAMA_ARCHIVE_BYTES - self.compressed_bytes + 1)
        )
        self.compressed_bytes += len(raw)
        self.compressed_hash.update(raw)
        if self.compressed_bytes > OLLAMA_ARCHIVE_BYTES:
            raise QualificationError("ARCHIVE_CHANGED")
        return raw

    def read(self, size: int) -> bytes:
        if not 0 < size <= OLLAMA_CHUNK_BYTES:
            raise QualificationError("READ_BOUND")
        if self.ended:
            return b""
        while True:
            if self.decoder.eof:
                # Standard zstd concatenated/skippable frames are legal containers; the
                # exact trusted compressed identity and final tar extent bind all of them.
                self.pending = self.decoder.unused_data or self._compressed()
                if not self.pending:
                    self.ended = True
                    return b""
                self.decoder = _ollama_new_decoder()
            if self.decoder.needs_input:
                raw = self.pending or self._compressed()
                self.pending = b""
                if not raw:
                    raise QualificationError("ZSTD_TRUNCATED")
            else:
                raw = b""
            try:
                data = self.decoder.decompress(raw, size)
            except self._api.ZstdError as exc:
                raise QualificationError("ZSTD_FORMAT") from exc
            self.tar_bytes += len(data)
            self.tar_hash.update(data)
            if self.tar_bytes > OLLAMA_VENDOR_TAR_BYTES:
                raise QualificationError("TAR_SIZE")
            if data:
                return data

    def exact(self, size: int) -> bytes:
        if not 0 <= size <= OLLAMA_CHUNK_BYTES:
            raise QualificationError("READ_BOUND")
        result = bytearray()
        while len(result) < size:
            chunk = self.read(size - len(result))
            if not chunk:
                raise QualificationError("TAR_TRUNCATED")
            result.extend(chunk)
        return bytes(result)


def _ollama_header(raw: bytes, expected: _OllamaMember) -> _OllamaMember:
    if raw[257:265] != OLLAMA_GNU_MAGIC or raw[:100].split(b"\0", 1)[0] != expected.name.encode(
        "ascii"
    ):
        raise QualificationError("TAR_HEADER")
    try:
        member = tarfile.TarInfo.frombuf(raw, "ascii", "strict")
    except (tarfile.TarError, ValueError, UnicodeError) as exc:
        raise QualificationError("TAR_HEADER") from exc
    name = expected.name.rstrip("/") if expected.kind == "5" else expected.name
    if member.name != name or member.type != expected.kind.encode("ascii"):
        raise QualificationError("MEMBER_CENSUS")
    if (
        member.size != expected.size
        or member.mode != expected.mode
        or member.linkname != expected.link
    ):
        raise QualificationError("MEMBER_CENSUS")
    return _OllamaMember(
        raw[:100].split(b"\0", 1)[0].decode("ascii"),
        member.type.decode("ascii"),
        member.size,
        member.mode,
        member.linkname,
    )


@dataclass(frozen=True, slots=True)
class _OllamaEntry:
    path: str
    kind: str
    mode: int
    size: int
    sha256: str | None
    target: str | None


def _ollama_cpu_rows() -> tuple[_OllamaMember, ...]:
    rows = tuple(row for row in OLLAMA_CENSUS if not row.name.startswith(OLLAMA_GPU_DIRECTORIES))
    if sum(row.size for row in rows) > OLLAMA_MAX_BUNDLE_BYTES:
        raise QualificationError("CPU_TREE_SIZE")
    return rows


def _ollama_inspect(reader: _OllamaReader) -> dict[str, bytes]:
    """Check all original headers/data/trailer; retain only the closed CPU file bytes."""
    retained = {row.name for row in _ollama_cpu_rows() if row.kind == "0"}
    files: dict[str, bytes] = {}
    parsed: list[_OllamaMember] = []
    for row in OLLAMA_CENSUS:
        actual = _ollama_header(reader.exact(TAR_BLOCK_BYTES), row)
        _ollama_member_name(actual)
        parsed.append(actual)
        content = bytearray()
        remaining = row.size
        while remaining:
            chunk = reader.exact(min(remaining, OLLAMA_CHUNK_BYTES))
            if row.name in retained:
                content.extend(chunk)
            remaining -= len(chunk)
        if reader.exact(-row.size % TAR_BLOCK_BYTES).strip(b"\0"):
            raise QualificationError("TAR_PADDING")
        if row.name in retained:
            files[row.name] = bytes(content)
            if row.name == "bin/ollama":
                _elf(files[row.name][:ELF_HEADER_BYTES])
    _ollama_validate_members(parsed)
    trailer = 0
    while chunk := reader.read(OLLAMA_CHUNK_BYTES):
        if chunk.strip(b"\0"):
            raise QualificationError("TAR_TRAILER")
        trailer += len(chunk)
    if (
        trailer < TAR_END_BYTES
        or trailer % TAR_BLOCK_BYTES
        or reader.tar_bytes != OLLAMA_VENDOR_TAR_BYTES
    ):
        raise QualificationError("TAR_TRAILER")
    if "bin/ollama" not in files:
        raise QualificationError("BINARY_MISSING")
    return files


def _ollama_qualify(path: Path) -> dict[str, bytes]:
    """Original pinned archive, two bounded hashes of one held descriptor, no extraction."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError("INPUT_NOT_REGULAR")
    if before.st_size != OLLAMA_ARCHIVE_BYTES:
        raise QualificationError("ARCHIVE_SIZE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if _ollama_identity(opened) != _ollama_identity(before):
            raise QualificationError("ARCHIVE_CHANGED")
        digest = hashlib.sha256()
        count = 0
        while chunk := stream.read(OLLAMA_CHUNK_BYTES):
            count += len(chunk)
            if count > OLLAMA_ARCHIVE_BYTES:
                raise QualificationError("ARCHIVE_CHANGED")
            digest.update(chunk)
        if count != OLLAMA_ARCHIVE_BYTES or digest.hexdigest() != OLLAMA_ARCHIVE_SHA256:
            raise QualificationError("ARCHIVE_SHA256")
        stream.seek(0)
        reader = _OllamaReader(stream)
        files = _ollama_inspect(reader)
        if (
            reader.compressed_bytes != OLLAMA_ARCHIVE_BYTES
            or reader.compressed_hash.hexdigest() != OLLAMA_ARCHIVE_SHA256
            or _ollama_identity(os.fstat(stream.fileno())) != _ollama_identity(opened)
            or _ollama_identity(path.lstat()) != _ollama_identity(before)
        ):
            raise QualificationError("ARCHIVE_CHANGED")
    return files


def _ollama_entries(files: Mapping[str, bytes]) -> tuple[_OllamaEntry, ...]:
    cpu = _ollama_cpu_rows()
    if set(files) != {row.name for row in cpu if row.kind == "0"}:
        raise QualificationError("CPU_FILE_SET")
    directories = {"bin", "lib", "lib/ollama"}
    for row in cpu:
        parts = row.name.rstrip("/").split("/")
        directories.update("/".join(parts[:count]) for count in range(1, len(parts)))
        if row.kind == "5":
            directories.add(row.name.rstrip("/"))
    entries = [_OllamaEntry(name, "dir", 0o555, 0, None, None) for name in directories]
    for row in cpu:
        if row.kind == "0":
            content = files[row.name]
            entries.append(
                _OllamaEntry(
                    row.name,
                    "file",
                    row.mode & 0o555,
                    len(content),
                    hashlib.sha256(content).hexdigest(),
                    None,
                )
            )
        elif row.kind == "2":
            entries.append(_OllamaEntry(row.name, "symlink", 0o777, 0, None, row.link))
    return tuple(sorted(entries, key=lambda entry: entry.path))


def _ollama_trees(entries: Sequence[_OllamaEntry]) -> dict[str, object]:
    inventory = [
        {
            "path": row.path,
            "kind": row.kind,
            "mode": f"{row.mode:04o}",
            "bytes": row.size,
            "sha256": row.sha256,
            "target": row.target,
        }
        for row in entries
    ]
    installed = [
        [row.path, row.kind, row.mode, row.size, row.sha256, row.target] for row in entries
    ]
    return {
        "tree_format": OLLAMA_TREE_FORMAT,
        "tree_inventory": inventory,
        "tree_sha256": hashlib.sha256(
            _canonical({"format": OLLAMA_TREE_FORMAT, "entries": inventory})
        ).hexdigest(),
        "installed_tree_format": OLLAMA_INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_inventory": installed,
        "candidate_installed_tree_sha256": hashlib.sha256(
            json.dumps(
                [OLLAMA_INSTALLED_TREE_FORMAT, installed], ensure_ascii=True, separators=(",", ":")
            ).encode("ascii")
        ).hexdigest(),
    }


def _ollama_cpu_tar(entries: Sequence[_OllamaEntry], files: Mapping[str, bytes]) -> bytes:
    """Canonical CPU artifact: unchanged vendor data/links, closed immutable installed modes."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for row in entries:
            entry = tarfile.TarInfo(row.path)
            entry.type = {
                "dir": tarfile.DIRTYPE,
                "file": tarfile.REGTYPE,
                "symlink": tarfile.SYMTYPE,
            }[row.kind]
            entry.size = row.size
            entry.mode = row.mode
            entry.linkname = row.target or ""
            entry.mtime = entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            archive.addfile(entry, io.BytesIO(files[row.path]) if row.kind == "file" else None)
    return output.getvalue()


def _ollama_manifest(
    files: Mapping[str, bytes],
    entries: Sequence[_OllamaEntry],
    artifact: bytes,
) -> dict[str, object]:
    binary = files["bin/ollama"]
    return {
        "format": BUNDLE_FORMAT,
        "provider": OLLAMA_PROVIDER,
        "version": OLLAMA_VERSION,
        "platform": PLATFORM,
        "source_url": OLLAMA_SOURCE_URL,
        "artifact_path": OLLAMA_ARTIFACT_PATH,
        "artifact_format": OLLAMA_ARTIFACT_FORMAT,
        "artifact_bytes": len(artifact),
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "vendor_archive_bytes": OLLAMA_ARCHIVE_BYTES,
        "vendor_archive_sha256": OLLAMA_ARCHIVE_SHA256,
        "member_name": "bin/ollama",
        "binary_bytes": len(binary),
        "binary_sha256": hashlib.sha256(binary).hexdigest(),
        **_ollama_trees(entries),
        "installed_tree_measured": False,
        "qualification": QUALIFICATION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def _build_ollama(artifact: Path, output: Path) -> dict[str, object]:
    files = _ollama_qualify(artifact)
    entries = _ollama_entries(files)
    cpu_tar = _ollama_cpu_tar(entries, files)
    manifest = _ollama_manifest(files, entries, cpu_tar)
    archive = _tar_bytes(((OLLAMA_ARTIFACT_PATH, cpu_tar), (MANIFEST_MEMBER, _canonical(manifest))))
    bundle = _gzip(archive)
    if len(bundle) > OLLAMA_MAX_BUNDLE_BYTES:
        raise QualificationError("BUNDLE_SIZE")
    _write_new(output, bundle)
    return {
        "status": STATUS_BUILT,
        "format": BUNDLE_FORMAT,
        "provider": OLLAMA_PROVIDER,
        "version": OLLAMA_VERSION,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "artifact_bytes": len(cpu_tar),
        "artifact_sha256": manifest["artifact_sha256"],
        "vendor_archive_bytes": OLLAMA_ARCHIVE_BYTES,
        "vendor_archive_sha256": OLLAMA_ARCHIVE_SHA256,
        "tree_sha256": manifest["tree_sha256"],
        "installed_tree_format": OLLAMA_INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": manifest["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


# --- the one producer: canonical tar, fixed gzip envelope, exclusive output -----------------


def _tar_bytes(members: Sequence[tuple[str, bytes]]) -> bytes:
    """Return the canonical uncompressed USTAR serialisation; the bundle identity."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, payload in sorted(members):
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.REGTYPE
            entry.size = len(payload)
            entry.mode = 0o644
            entry.mtime = 0
            entry.uid = 0
            entry.gid = 0
            entry.uname = ""
            entry.gname = ""
            archive.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


def _gzip(archive: bytes) -> bytes:
    """One gzip member with the fixed header: no name, MTIME 0, level 9 (XFL 2), OS 255."""
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as zipped:
        zipped.write(archive)
    return output.getvalue()


def _write_new(output: Path, bundle: bytes) -> None:
    # Exclusive creation preserves any existing file, symlink or directory. An interrupted
    # write stays as an incomplete artifact for inspection, never a success or overwrite.
    try:
        with output.open("xb") as stream:
            stream.write(bundle)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise QualificationError("OUTPUT_EXISTS") from exc


def _build_grok(
    decoded_binary: Path, npm_wrapper: Path, npm_platform: Path, output: Path
) -> dict[str, object]:
    """Qualify both npm snapshots and the decoded ELF, then create the four-member bundle."""
    wrapper = _npm_qualify(WRAPPER_PIN, npm_wrapper)
    platform = _npm_qualify(PLATFORM_PIN, npm_platform)
    _wrapper_facts(wrapper.contents[PACKAGE_JSON_MEMBER])
    _platform_facts(platform.contents[PACKAGE_JSON_MEMBER])
    _vendor_contract(wrapper.contents, platform.contents)
    decoded = _snapshot(decoded_binary, DECODED_BYTES)
    manifest = _grok_manifest(wrapper, platform, decoded)
    members = (
        (WRAPPER_PIN.artifact_member, wrapper.content),
        (PLATFORM_PIN.artifact_member, platform.content),
        (DECODED_MEMBER, decoded),
        (MANIFEST_MEMBER, _canonical(manifest)),
    )
    archive = _tar_bytes(members)
    bundle = _gzip(archive)
    report: dict[str, object] = {
        "status": STATUS_BUILT,
        "format": BUNDLE_FORMAT,
        "provider": GROK_PROVIDER,
        "version": GROK_VERSION,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "tree_sha256": manifest["tree_sha256"],
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": manifest["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "decoded_binary_measured": True,
        "decoded_binary_bytes": manifest["decoded_binary_bytes"],
        "decoded_binary_sha256": manifest["decoded_binary_sha256"],
        "decoded_elf_header": manifest["decoded_elf_header"],
        "decoded_provenance": DECODED_PROVENANCE,
        "artifact_preparation_complete": True,
        "payload_encoding": PAYLOAD_ENCODING,
        "installable": False,
        "open_reason": DECODED_OPEN_REASON,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    require_runtime_open(report)
    _write_new(output, bundle)
    return report


def build_bundle(
    provider: str,
    artifact: Path,
    output: Path,
    *,
    npm_wrapper: Path | None = None,
    npm_platform: Path | None = None,
) -> dict[str, object]:
    """Qualify the fixed inputs of one provider row, then exclusively create its bundle.

    ``artifact`` is the vendor archive of a single-member row, or the decoded ELF of grok_cli,
    whose two npm tarballs are ``npm_wrapper`` and ``npm_platform``. For ollama it is the
    original pinned vendor Zstd archive; no other row takes npm arguments.
    """
    if provider == OLLAMA_PROVIDER:
        if npm_wrapper is not None or npm_platform is not None:
            raise QualificationError("INPUT_LAYOUT")
        return _build_ollama(artifact, output)
    if provider == GROK_PROVIDER:
        if npm_wrapper is None or npm_platform is None:
            raise QualificationError("INPUT_LAYOUT")
        return _build_grok(artifact, npm_wrapper, npm_platform, output)
    row = _row(provider)
    if npm_wrapper is not None or npm_platform is not None:
        raise QualificationError("INPUT_LAYOUT")
    content = _snapshot(artifact, row.archive_bytes)
    archive_sha256 = _archive_pin(content, row)
    size, digest = _inspect(content, row)
    qualified = _manifest(row, len(content), archive_sha256, size, digest)
    members = ((_artifact_path(row), content), (MANIFEST_MEMBER, _canonical(qualified)))
    archive = _tar_bytes(members)
    bundle = _gzip(archive)
    _write_new(output, bundle)
    return {
        "status": STATUS_BUILT,
        "format": BUNDLE_FORMAT,
        "provider": row.provider,
        "version": row.version,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "artifact_sha256": archive_sha256,
        "binary_sha256": digest,
        "tree_sha256": qualified["tree_sha256"],
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": qualified["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, help="one of: " + ", ".join(ALL_PROVIDERS))
    parser.add_argument(
        "--artifact",
        type=Path,
        required=True,
        help="the vendor archive; for grok_cli the separately decoded ELF",
    )
    parser.add_argument("--npm-wrapper", type=Path, help="grok_cli only: the wrapper tarball")
    parser.add_argument("--npm-platform", type=Path, help="grok_cli only: the platform tarball")
    parser.add_argument(
        "--grok-linux-decode",
        action="store_true",
        help="grok_cli only: measure Linux payload decoding as DATA before publishing the bundle",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        measured: dict[str, object] | None = None
        if args.grok_linux_decode:
            measured = _cli_grok_linux_decode(
                args.provider, args.npm_wrapper, args.npm_platform, args.artifact
            )
        report = build_bundle(
            args.provider,
            args.artifact,
            args.output,
            npm_wrapper=args.npm_wrapper,
            npm_platform=args.npm_platform,
        )
        if measured is not None:
            report["linux_decode"] = measured
    except (QualificationError, ValueError, OSError) as exc:
        if _BROTLI_CLEANUP_NOTE in getattr(exc, "__notes__", ()):
            raise  # Preserve the actual cleanup cause/debt, including the successful-decode path.
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
