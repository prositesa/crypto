"""Build offline B10 bundles of the approved single-member tar.gz CLIs: Kimi, Codex and Copilot.

One deterministic builder for Kimi Code 2.1.1, Codex 0.162.1 and Copilot CLI 1.0.95. A CLOSED
pin table, read at call time, selects everything: there are no caller pins and no vendor
manifest. The archive size and SHA256 of every row, and the Kimi binary size and SHA256, are the
approved download pins (.cache/ai-tools/install-ai-tools.sh, CODEX/COPILOT/KIMI rows). Codex and
Copilot have no approved binary pin: their single member is fixed transitively by the archive
pin, and the bundle records the measured binary size and SHA256.

Single producer: this is the one B10 producer for kimi_cli, codex_cli and copilot_cli, with
artifact_format tar.gz-single-member. A second producer of the same Codex and Copilot bundles
(scripts/deploy/build_codex_copilot_bundle.py, artifact_format tar.gz-single-elf) was retired:
the same pinned input gave two different manifests and two tar_sha256 identities, which breaks
the B10 acceptance "the bundle builds twice with the same sha256" and would hand the held
cli-install consumer two formats. Its controls that had no equivalent here were ported to
tests/unit/deploy/test_build_pinned_cli_bundle.py; its bytes stay in the Git history and on the
branch claude/p08-codex-copilot-bundle-r5a. Its member pins, Codex 254866040 bytes, sha256
071cbe8d821cf1b02b6d8ba6c8b7991b228fcb8519dcb68a37d31222bb8cabe5, and Copilot 180095744 bytes,
sha256 6403d0ba6c55f888dc7c745597373da690f041c94e4691b3894ce70fa27cde7a, equal the binaries
measured in the pinned archives for this builder (commit ad4c6d189). The archive pins fix those
bytes already and no control needs a second pin, so the rows keep no binary pin.

The archive is inspected from one immutable snapshot, never extracted or executed: exactly one
gzip member and nothing after it; one USTAR/GNU header naming the pinned member as a regular
0755 file; ELF64 little-endian AArch64 content of exactly the declared size; zero padding; at
least two zero end blocks and nothing but zero blocks after them. Every decompressed byte is
bounded by the binary bound plus TAR_OVERHEAD_BYTES. The bundle carries the vendor archive
verbatim and a manifest in the common trader.cli-bundle.v1 envelope with the trader.cli-tree.v1
digest. Installation, ownership, activation, runtime compatibility and tree-pin publication stay
separate IMAGE/Root acceptance obligations. No signature verification is claimed here.

The logical trader.cli-tree.v1 inventory lists the installed FILE with the mode it has after
installation (bin/<name> 0555): the read-only executable mode IMAGE brain_root_policy.tree_sha256
admits. The candidate installed-tree digest follows IMAGE brain.cli.tree.v1 for an installation
holding only bin/0755 and bin/<name>0555; it is not a measured installation.

Identity: ``tar_sha256`` is the SHA256 of the uncompressed USTAR serialisation and is the
encoder-independent identity of the bundle; ``bundle_sha256`` identifies only this gzip file,
whose deflate bytes depend on the host zlib build.

Open bindings: the codex_cli row matches brain_specs.CODEX_SPEC and the packaged deciders.toml
codex_cli profile. Kimi and Copilot have no ProviderSpec in trader_domain/brain_specs.py and no
deciders.toml profile on this base; those files change on open codex/p5-* branches, so both
bindings stay OPEN here and none is invented. The Copilot control ported with the retired
producer (test_copilot_binding_stays_open_until_reviewed) fails when a Copilot spec or decider
profile appears, so that binding is reviewed against the copilot_cli row then.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import stat
import struct
import tarfile
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

PLATFORM: Final = "linux-arm64"
BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
ARTIFACT_FORMAT: Final = "tar.gz-single-member"
ARTIFACT_DIRECTORY: Final = "artifact"
MANIFEST_MEMBER: Final = "manifest.json"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
PROVIDERS: Final = ("kimi_cli", "codex_cli", "copilot_cli")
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
# blocks; the pinned archives measured 2944 (Kimi), 7560 (Codex) and 5376 (Copilot) bytes.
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
    """Fixed diagnostic with no untrusted path, archive, executable or account data."""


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


def _manifest(
    row: PinRow, archive_bytes: int, archive_sha256: str, size: int, digest: str
) -> dict[str, object]:
    path = f"bin/{row.binary_name}"
    inventory = [
        {"path": path, "bytes": size, "mode": f"{INSTALLED_FILE_MODE:04o}", "sha256": digest}
    ]
    tree = hashlib.sha256(_canonical({"format": TREE_FORMAT, "files": inventory})).hexdigest()
    installed_inventory = [
        ["bin", "dir", INSTALLED_DIR_MODE, 0, None],
        [path, "file", INSTALLED_FILE_MODE, size, digest],
    ]
    installed_tree = hashlib.sha256(
        json.dumps(
            [INSTALLED_TREE_FORMAT, installed_inventory], ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")
    ).hexdigest()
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
        "tree_format": TREE_FORMAT,
        "tree_inventory": inventory,
        "tree_sha256": tree,
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_inventory": installed_inventory,
        "candidate_installed_tree_sha256": installed_tree,
        "installed_tree_measured": False,
        "qualification": QUALIFICATION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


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


def build_bundle(provider: str, artifact: Path, output: Path) -> dict[str, object]:
    """Qualify one fixed archive snapshot, then exclusively create one deterministic bundle."""
    row = _row(provider)
    content = _snapshot(artifact, row.archive_bytes)
    archive_sha256 = _archive_pin(content, row)
    size, digest = _inspect(content, row)
    qualified = _manifest(row, len(content), archive_sha256, size, digest)
    members = ((_artifact_path(row), content), (MANIFEST_MEMBER, _canonical(qualified)))
    archive = _tar_bytes(members)
    bundle = _gzip(archive)
    _write_new(output, bundle)
    return {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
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
    parser.add_argument("--provider", required=True, help="one of: " + ", ".join(PROVIDERS))
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = build_bundle(args.provider, args.artifact, args.output)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
