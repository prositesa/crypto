"""Qualify and bundle the approved Codex and Copilot CLI archives for offline B10 delivery.

Phase 8 (P8-CODEX-COPILOT-LLAMA-20261112, brain B13 providers through the B10 bundle path).
Each provider is one pinned official linux-arm64 vendor archive (``tar.gz``) that must hold
exactly one regular member, the native AArch64 ELF CLI. The pins are the approved download
pins of .cache/ai-tools/install-ai-tools.sh:87-103 (2026-10-15), which PROVENANCE.json of
.cache/p8-cli-artifacts confirms as ``pin_match`` for the archives fetched on 2026-11-12. The
member size and SHA256 pins are the planner's stated stdlib tarfile reading of 2026-11-12 (the
member was never executed); PROVENANCE.json holds no member census for these two archives yet,
so the pins stay unproven until a recorded census or a first qualify() report equals them.
Nothing here runs, installs or unpacks a file to disk.

Qualification order: one bounded no-follow snapshot of the archive with stat identity checks;
archive size and SHA256 equal to the approved pin BEFORE any parsing; a bounded streaming
gunzip of exactly one gzip member; exactly one tar header, a regular file with the exact
member name (links, directories, devices, PAX or GNU extension headers and any second member,
also one hidden after the end-of-archive blocks, are refused); member size and SHA256 equal
to the measured pins; the ELF header is 64-bit little-endian AArch64 (e_machine 183) of type
EXEC or DYN. A vendor archive written with PAX or GNU long-name headers is refused fail-closed;
the header form of the real archives is measured only when this qualifier runs on them.

No signature is verified. Codex publishes no checked manifest here, and Copilot's vendor
SHA256SUMS.txt (cross-checked by install-ai-tools.sh at download time) is not on disk and is
NOT checked by this tool: the approved pin is the only authority. The qualification is
STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN.

The bundle uses the common trader.cli-bundle.v1 envelope. Its artifact member is the ORIGINAL
pinned vendor archive (``artifact/<archive name>``, artifact_format ``tar.gz-single-elf``), as
the agy builder keeps its archive, so the vendor pin stays re-checkable on the bundle itself.
The trader.cli-tree.v1 inventory lists the installed file bin/<binary> with mode 0555, the
only executable file mode IMAGE brain_root_policy.tree_sha256 admits (files 0444/0555). The
candidate installed-tree digest follows IMAGE brain.cli.tree.v1 for an installation holding
only bin/0755 and bin/<binary>0555; it is not a measured installation.

Identity: ``tar_sha256`` is the SHA256 of the canonical uncompressed USTAR serialisation, the
encoder-independent identity of the bundle; ``bundle_sha256`` identifies only this gzip file
(deflate output differs between zlib builds). Installation, ownership, activation, runtime
compatibility, the Copilot provider spec and decider profile, and tree-pin publication remain
separate IMAGE/Root acceptance obligations.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import stat
import struct
import tarfile
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final


@dataclass(frozen=True, slots=True)
class ProviderPin:
    """One approved vendor archive and the single native member it must hold."""

    version: str
    archive_name: str
    archive_bytes: int
    archive_sha256: str
    source_url: str
    member_name: str
    member_bytes: int
    member_sha256: str
    binary_name: str


# Closed provider table, read at call time. Archive pins: install-ai-tools.sh:87-103 (CODEX_*,
# COPILOT_*), PROVENANCE.json pin_match. Member pins: the planner's stated stdlib tarfile reading
# of 2026-11-12, not yet recorded on disk (no PROVENANCE.json members row for codex or copilot).
# The one-exact-name-regular-header layout is the spec, not a measurement; install-ai-tools.sh
# also tolerates a "./" name prefix (codex) and a "./" directory entry (copilot). A real archive
# laid out otherwise is refused fail-closed; the recorded census decides pins and spec.
PROVIDERS: Final[dict[str, ProviderPin]] = {
    "codex_cli": ProviderPin(
        version="0.162.1",
        archive_name="codex-aarch64-unknown-linux-musl.tar.gz",
        archive_bytes=103_595_962,
        archive_sha256="bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1",
        source_url=(
            "https://github.com/openai/codex/releases/download/rust-v0.162.1/"
            "codex-aarch64-unknown-linux-musl.tar.gz"
        ),
        member_name="codex-aarch64-unknown-linux-musl",
        member_bytes=254_866_040,
        member_sha256="071cbe8d821cf1b02b6d8ba6c8b7991b228fcb8519dcb68a37d31222bb8cabe5",
        binary_name="codex",
    ),
    "copilot_cli": ProviderPin(
        version="1.0.95",
        archive_name="copilot-linux-arm64.tar.gz",
        archive_bytes=115_973_697,
        archive_sha256="4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44",
        source_url=(
            "https://github.com/github/copilot-cli/releases/download/v1.0.95/"
            "copilot-linux-arm64.tar.gz"
        ),
        member_name="copilot",
        member_bytes=180_095_744,
        member_sha256="6403d0ba6c55f888dc7c745597373da690f041c94e4691b3894ce70fa27cde7a",
        binary_name="copilot",
    ),
}

PLATFORM: Final = "linux-arm64"
BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
ARTIFACT_DIRECTORY: Final = "artifact"
ARTIFACT_FORMAT: Final = "tar.gz-single-elf"
MANIFEST_MEMBER: Final = "manifest.json"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
BUILT: Final = "BUNDLE_BUILT_RUNTIME_OPEN"
ELF_DESCRIPTION: Final = "ELF64 little-endian AArch64"
ELF_HEADER_BYTES: Final = 64
ELF_MACHINE_AARCH64: Final = 183
ELF_EXECUTABLE_TYPES: Final = frozenset({2, 3})
# Installed modes: read-only executable file, as IMAGE tree_sha256 admits it, in bin/0755.
INSTALLED_FILE_MODE: Final = 0o555
INSTALLED_DIRECTORY_MODE: Final = 0o755
BUNDLE_MEMBER_MODE: Final = 0o644
TAR_BLOCK_BYTES: Final = 512
TAR_END_BLOCKS: Final = 2
# Header, padding and end-of-archive record padding of any common blocking factor fit here.
TAR_SLACK_BYTES: Final = 1024 * 1024
GZIP_WBITS: Final = 31
CHUNK_BYTES: Final = 1024 * 1024
INPUT_CHUNK_BYTES: Final = 64 * 1024
_REGULAR_TYPES: Final = frozenset({tarfile.REGTYPE, tarfile.AREGTYPE})
_LINK_TYPES: Final = frozenset({tarfile.LNKTYPE, tarfile.SYMTYPE})
_DEVICE_TYPES: Final = frozenset({tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE})


class QualificationError(ValueError):
    """Fixed diagnostic with no untrusted path, archive, executable or account data."""


@dataclass(frozen=True, slots=True)
class _Qualified:
    provider: str
    pin: ProviderPin
    archive: bytes
    archive_sha256: str
    member_bytes: int
    member_sha256: str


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
        # ctime is compared only between observations of the same retained descriptor.
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


class _Inflater:
    """Bounded streaming gunzip of one in-memory gzip member; nothing is written anywhere.

    Compressed input is fed in INPUT_CHUNK_BYTES slices and the decompressed total never
    exceeds ``limit`` (a gzip bomb stops at ``limit + 1`` bytes).
    """

    def __init__(self, compressed: bytes, limit: int) -> None:
        self._engine = zlib.decompressobj(wbits=GZIP_WBITS)
        self._compressed = compressed
        self._offset = 0
        self._limit = limit
        self._total = 0

    def _input(self) -> bytes:
        tail = self._engine.unconsumed_tail
        if tail:
            return tail
        piece = self._compressed[self._offset : self._offset + INPUT_CHUNK_BYTES]
        self._offset += len(piece)
        return piece

    def read(self, size: int) -> bytes:
        """Return ``size`` bytes, or fewer only where the gzip member or the input ends."""
        parts: list[bytes] = []
        wanted = size
        while wanted > 0 and not self._engine.eof:
            data = self._input()
            if not data:
                break
            try:
                chunk = self._engine.decompress(data, min(wanted, self._limit - self._total + 1))
            except zlib.error as exc:
                raise QualificationError("ARCHIVE_GZIP") from exc
            self._total += len(chunk)
            if self._total > self._limit:
                raise QualificationError("ARCHIVE_TAR_SIZE")
            if chunk:
                parts.append(chunk)
                wanted -= len(chunk)
        return b"".join(parts)

    def finish(self) -> None:
        """Require one complete gzip member (CRC32 and ISIZE checked) and nothing after it."""
        if not self._engine.eof:
            raise QualificationError("ARCHIVE_GZIP")
        if (
            self._engine.unused_data
            or self._engine.unconsumed_tail
            or self._offset != len(self._compressed)
        ):
            raise QualificationError("ARCHIVE_GZIP_TRAILING")


def _entry(header: bytes, pin: ProviderPin) -> int:
    """Check the single tar header and return the member size it declares."""
    if not header.strip(b"\0"):
        raise QualificationError("ARCHIVE_EMPTY")
    try:
        info = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
    except (tarfile.TarError, UnicodeError) as exc:
        raise QualificationError("ARCHIVE_HEADER") from exc
    if info.type in _LINK_TYPES or info.linkname:
        raise QualificationError("ARCHIVE_LINK")
    if info.type == tarfile.DIRTYPE:
        raise QualificationError("ARCHIVE_DIRECTORY")
    if info.type in _DEVICE_TYPES:
        raise QualificationError("ARCHIVE_DEVICE")
    if info.type not in _REGULAR_TYPES:
        raise QualificationError("ARCHIVE_MEMBER_TYPE")
    if info.name != pin.member_name:
        raise QualificationError("ARCHIVE_MEMBER_NAME")
    if info.size != pin.member_bytes:
        raise QualificationError("MEMBER_SIZE")
    return info.size


def _content(stream: _Inflater, size: int) -> tuple[str, bytes]:
    """Hash the member in bounded chunks; keep only its ELF header bytes."""
    digest = hashlib.sha256()
    head = b""
    remaining = size
    while remaining:
        wanted = min(CHUNK_BYTES, remaining)
        chunk = stream.read(wanted)
        if len(chunk) != wanted:
            raise QualificationError("MEMBER_TRUNCATED")
        if len(head) < ELF_HEADER_BYTES:
            head += chunk[: ELF_HEADER_BYTES - len(head)]
        digest.update(chunk)
        remaining -= wanted
    return digest.hexdigest(), head


def _end(stream: _Inflater) -> None:
    """Only zero blocks may follow the member: no second or hidden member, no trailing data."""
    zero_blocks = 0
    while block := stream.read(TAR_BLOCK_BYTES):
        if len(block) != TAR_BLOCK_BYTES:
            raise QualificationError("ARCHIVE_TRUNCATED")
        if block.strip(b"\0"):
            raise QualificationError("ARCHIVE_SECOND_MEMBER")
        zero_blocks += 1
    if zero_blocks < TAR_END_BLOCKS:
        raise QualificationError("ARCHIVE_TRUNCATED")
    stream.finish()


def _member(archive: bytes, pin: ProviderPin) -> tuple[int, str, bytes]:
    """Stream the archive's one member; return its size, SHA256 and ELF header bytes."""
    stream = _Inflater(archive, pin.member_bytes + TAR_SLACK_BYTES)
    header = stream.read(TAR_BLOCK_BYTES)
    if len(header) != TAR_BLOCK_BYTES:
        raise QualificationError("ARCHIVE_HEADER_TRUNCATED")
    size = _entry(header, pin)
    digest, head = _content(stream, size)
    padding_bytes = -size % TAR_BLOCK_BYTES
    padding = stream.read(padding_bytes)
    if len(padding) != padding_bytes:
        raise QualificationError("ARCHIVE_PADDING_TRUNCATED")
    if padding.strip(b"\0"):
        raise QualificationError("ARCHIVE_PADDING")
    _end(stream)
    return size, digest, head


def _elf(content: bytes) -> None:
    if len(content) < ELF_HEADER_BYTES or content[:7] != b"\x7fELF\x02\x01\x01":
        raise QualificationError("ELF_HEADER")
    kind, machine, version = struct.unpack_from("<HHI", content, 16)
    header_size = struct.unpack_from("<H", content, 52)[0]
    if (
        kind not in ELF_EXECUTABLE_TYPES
        or machine != ELF_MACHINE_AARCH64
        or version != 1
        or header_size != ELF_HEADER_BYTES
    ):
        raise QualificationError("ELF_TARGET")


def _provider_pin(provider: str) -> ProviderPin:
    pin = PROVIDERS.get(provider)
    if pin is None:
        raise QualificationError("UNKNOWN_PROVIDER")
    return pin


def _qualify(provider: str, artifact: Path) -> _Qualified:
    pin = _provider_pin(provider)
    archive = _snapshot(artifact, pin.archive_bytes)
    if len(archive) != pin.archive_bytes:
        raise QualificationError("ARCHIVE_SIZE")
    archive_sha256 = hashlib.sha256(archive).hexdigest()
    if archive_sha256 != pin.archive_sha256:
        raise QualificationError("ARCHIVE_SHA256")
    size, digest, head = _member(archive, pin)
    if digest != pin.member_sha256:
        raise QualificationError("MEMBER_SHA256")
    _elf(head)
    return _Qualified(provider, pin, archive, archive_sha256, size, digest)


def qualify(provider: str, artifact: Path) -> dict[str, object]:
    """Statically qualify one pinned vendor archive; never extract, install or execute it."""
    qualified = _qualify(provider, artifact)
    pin = qualified.pin
    return {
        "status": QUALIFICATION,
        "provider": qualified.provider,
        "version": pin.version,
        "platform": PLATFORM,
        "source_url": pin.source_url,
        "archive_name": pin.archive_name,
        "archive_bytes": len(qualified.archive),
        "archive_sha256": qualified.archive_sha256,
        "member_name": pin.member_name,
        "member_bytes": qualified.member_bytes,
        "member_sha256": qualified.member_sha256,
        "elf": ELF_DESCRIPTION,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _artifact_path(pin: ProviderPin) -> str:
    return f"{ARTIFACT_DIRECTORY}/{pin.archive_name}"


def _manifest(qualified: _Qualified) -> dict[str, object]:
    pin = qualified.pin
    binary = f"bin/{pin.binary_name}"
    inventory = [
        {
            "path": binary,
            "bytes": qualified.member_bytes,
            "mode": f"{INSTALLED_FILE_MODE:04o}",
            "sha256": qualified.member_sha256,
        }
    ]
    tree = hashlib.sha256(_canonical({"format": TREE_FORMAT, "files": inventory})).hexdigest()
    installed_inventory: list[list[object]] = [
        ["bin", "dir", INSTALLED_DIRECTORY_MODE, 0, None],
        [binary, "file", INSTALLED_FILE_MODE, qualified.member_bytes, qualified.member_sha256],
    ]
    installed_tree = hashlib.sha256(
        json.dumps(
            [INSTALLED_TREE_FORMAT, installed_inventory], ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")
    ).hexdigest()
    return {
        "format": BUNDLE_FORMAT,
        "provider": qualified.provider,
        "version": pin.version,
        "platform": PLATFORM,
        "source_url": pin.source_url,
        "artifact_path": _artifact_path(pin),
        "artifact_format": ARTIFACT_FORMAT,
        "artifact_bytes": len(qualified.archive),
        "artifact_sha256": qualified.archive_sha256,
        "member_name": pin.member_name,
        "member_bytes": qualified.member_bytes,
        "member_sha256": qualified.member_sha256,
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


def _tar_bytes(artifact_path: str, archive: bytes, manifest: dict[str, object]) -> bytes:
    """Return the canonical uncompressed USTAR serialisation; the bundle identity."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as bundle:
        for name, payload in sorted(
            ((artifact_path, archive), (MANIFEST_MEMBER, _canonical(manifest)))
        ):
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.REGTYPE
            entry.size = len(payload)
            entry.mode = BUNDLE_MEMBER_MODE
            entry.mtime = 0
            entry.uid = 0
            entry.gid = 0
            entry.uname = ""
            entry.gname = ""
            bundle.addfile(entry, io.BytesIO(payload))
    return output.getvalue()


def _gzip(serialised: bytes) -> bytes:
    """One gzip member with the fixed header: no name, MTIME 0, level 9 (XFL 2), OS 255."""
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0, compresslevel=9) as zipped:
        zipped.write(serialised)
    return output.getvalue()


def build_bundle(provider: str, artifact: Path, output: Path) -> dict[str, object]:
    """Qualify one fixed archive snapshot, then exclusively create one deterministic bundle."""
    qualified = _qualify(provider, artifact)
    manifest = _manifest(qualified)
    serialised = _tar_bytes(_artifact_path(qualified.pin), qualified.archive, manifest)
    bundle = _gzip(serialised)
    # Exclusive creation preserves any existing file, symlink or directory. An interrupted
    # write stays as an incomplete artifact for inspection, never a success or overwrite.
    try:
        stream = output.open("xb")
    except FileExistsError as exc:
        raise QualificationError("OUTPUT_EXISTS") from exc
    with stream:
        stream.write(bundle)
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "status": BUILT,
        "format": BUNDLE_FORMAT,
        "provider": qualified.provider,
        "version": qualified.pin.version,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(serialised),
        "tar_sha256": hashlib.sha256(serialised).hexdigest(),
        "artifact_sha256": qualified.archive_sha256,
        "member_sha256": qualified.member_sha256,
        "tree_sha256": manifest["tree_sha256"],
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": manifest["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    # No argparse choices: an unknown value is refused below without echoing it.
    parser.add_argument("--provider", required=True, metavar="{codex_cli,copilot_cli}")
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
