"""Qualify a downloaded official agy Linux-arm64 archive without installing or running it.

Phase 8 / brain B10 input preparation only. The caller obtains the manifest through Google's
official installer. Matching its checksum is not a release signature, an observed CLI version,
a production tree pin, or proof of account custody. No network or provider call is made here.
"""

import argparse
import gzip
import hashlib
import io
import json
import re
import stat
import struct
import tarfile
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO, Final, cast
from urllib.parse import urlsplit

MAX_ARCHIVE_BYTES: Final = 256 * 1024 * 1024
MAX_BINARY_BYTES: Final = 256 * 1024 * 1024
MAX_TAR_BYTES: Final = 512 * 1024 * 1024
MAX_MANIFEST_BYTES: Final = 64 * 1024
CHUNK_BYTES: Final = 64 * 1024
EXECUTABLE_MODE: Final = 0o755
ELF_HEADER_BYTES: Final = 64
ELF_AARCH64: Final = 183
TAR_BLOCK_BYTES: Final = 512
TAR_END_BLOCKS: Final = 2


class QualificationError(ValueError):
    """A closed diagnostic, without printing archive or manifest contents."""


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise QualificationError("MANIFEST_DUPLICATE_KEY")
        result[key] = value
    return result


def _constant(_value: str) -> object:
    raise QualificationError("MANIFEST_NONFINITE")


def _manifest(path: Path) -> tuple[dict[str, str], str]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise QualificationError("MANIFEST_SIZE")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except QualificationError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if not isinstance(value, dict):
        raise QualificationError("MANIFEST_OBJECT")
    fields: dict[str, str] = {}
    for name in ("version", "url", "sha512"):
        field = value.get(name)
        if type(field) is not str:
            raise QualificationError("MANIFEST_FIELD")
        fields[name] = field
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", fields["version"]) is None:
        raise QualificationError("MANIFEST_VERSION")
    if re.fullmatch(r"[0-9a-f]{128}", fields["sha512"]) is None:
        raise QualificationError("MANIFEST_HASH")
    try:
        url = urlsplit(fields["url"])
    except ValueError as exc:
        raise QualificationError("MANIFEST_URL") from exc
    if (
        url.scheme != "https"
        or url.netloc != "storage.googleapis.com"
        or not url.path.startswith("/antigravity-public/antigravity-cli/")
        or not url.path.endswith("/cli_linux_arm64.tar.gz")
        or url.query
        or url.fragment
    ):
        raise QualificationError("MANIFEST_URL")
    return fields, hashlib.sha256(raw).hexdigest()


def _hashes(path: Path) -> tuple[int, str, str]:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise QualificationError("ARCHIVE_NOT_REGULAR")
    if not 0 < info.st_size <= MAX_ARCHIVE_BYTES:
        raise QualificationError("ARCHIVE_SIZE")
    sha256, sha512 = hashlib.sha256(), hashlib.sha512()
    total = 0
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise QualificationError("ARCHIVE_SIZE")
            sha256.update(chunk)
            sha512.update(chunk)
    if total != info.st_size:
        raise QualificationError("ARCHIVE_CHANGED")
    return total, sha256.hexdigest(), sha512.hexdigest()


def _snapshot(path: Path) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise QualificationError("ARCHIVE_NOT_REGULAR")
    if not 0 < info.st_size <= MAX_ARCHIVE_BYTES:
        raise QualificationError("ARCHIVE_SIZE")
    with path.open("rb") as stream:
        content = stream.read(MAX_ARCHIVE_BYTES + 1)
    if len(content) > MAX_ARCHIVE_BYTES:
        raise QualificationError("ARCHIVE_SIZE")
    if len(content) != info.st_size:
        raise QualificationError("ARCHIVE_CHANGED")
    return content


class _BoundedReader:
    """Bound decompressed tar headers, padding and content, including gzip bombs."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.total = 0

    def read(self, size: int) -> bytes:
        value = self.stream.read(min(size, MAX_TAR_BYTES - self.total + 1))
        self.total += len(value)
        if self.total > MAX_TAR_BYTES:
            raise QualificationError("TAR_SIZE")
        return value


def _binary(member: tarfile.TarInfo, stream: BinaryIO) -> dict[str, object]:
    if (
        member.name != "antigravity"
        or member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE)
        or member.linkname
        or member.sparse is not None
    ):
        raise QualificationError("ARCHIVE_ENTRY")
    if member.mode != EXECUTABLE_MODE:
        raise QualificationError("BINARY_MODE")
    if not ELF_HEADER_BYTES <= member.size <= MAX_BINARY_BYTES:
        raise QualificationError("BINARY_SIZE")
    header = stream.read(ELF_HEADER_BYTES)
    if len(header) != ELF_HEADER_BYTES or header[:7] != b"\x7fELF\x02\x01\x01":
        raise QualificationError("BINARY_ELF")
    kind, machine, version = struct.unpack_from("<HHI", header, 16)
    if machine != ELF_AARCH64 or kind not in (2, 3) or version != 1:
        raise QualificationError("BINARY_ARCH")
    digest = hashlib.sha256(header)
    size = len(header)
    while size < member.size:
        chunk = stream.read(min(CHUNK_BYTES, member.size - size))
        if not chunk:
            raise QualificationError("BINARY_TRUNCATED")
        size += len(chunk)
        digest.update(chunk)
    return {"path": "bin/agy", "bytes": size, "sha256": digest.hexdigest(), "mode": "0755"}


def _tail(stream: _BoundedReader) -> None:
    zero_blocks = 0
    while block := stream.read(TAR_BLOCK_BYTES):
        if len(block) != TAR_BLOCK_BYTES:
            raise QualificationError("ARCHIVE_FORMAT")
        if block.strip(b"\0"):
            # Do not let tarfile's ignore_zeros option hide an invalid header.
            tarfile.TarInfo.frombuf(block, "utf-8", "strict")
            raise QualificationError("ARCHIVE_MULTIPLE_ENTRIES")
        zero_blocks += 1
    if zero_blocks < TAR_END_BLOCKS:
        raise QualificationError("ARCHIVE_FORMAT")


def _inventory(content: bytes) -> list[dict[str, object]]:
    """Inspect the same immutable compressed bytes whose vendor hash was checked."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(content), mode="rb") as compressed:
            bounded = _BoundedReader(cast("BinaryIO", compressed))
            header = bounded.read(TAR_BLOCK_BYTES)
            if len(header) != TAR_BLOCK_BYTES:
                raise QualificationError("ARCHIVE_FORMAT")
            if not header.strip(b"\0"):
                _tail(bounded)
                raise QualificationError("ARCHIVE_EMPTY")
            member = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
            result = _binary(member, cast("BinaryIO", bounded))
            padding_size = -member.size % TAR_BLOCK_BYTES
            padding = bounded.read(padding_size)
            if len(padding) != padding_size or padding.strip(b"\0"):
                raise QualificationError("ARCHIVE_FORMAT")
            _tail(bounded)
    except (OSError, EOFError, tarfile.TarError, UnicodeError, zlib.error) as exc:
        raise QualificationError("ARCHIVE_FORMAT") from exc
    return [result]


def qualify(manifest: Path, artifact: Path) -> dict[str, object]:
    """Hash before and after bounded inspection; never extract a filesystem entry."""
    fields, manifest_sha256 = _manifest(manifest)
    content = _snapshot(artifact)
    before = len(content), hashlib.sha256(content).hexdigest(), hashlib.sha512(content).hexdigest()
    if before[2] != fields["sha512"]:
        raise QualificationError("VENDOR_HASH_MISMATCH")
    inventory = _inventory(content)
    if _hashes(artifact) != before:
        raise QualificationError("ARCHIVE_CHANGED")
    return {
        "status": "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN",
        "declared_version": fields["version"],
        "source_url": fields["url"],
        "manifest_sha256": manifest_sha256,
        "archive_bytes": before[0],
        "archive_sha256": before[1],
        "vendor_sha512": before[2],
        "platform": "linux_arm64",
        "elf_header": "ELF64 little-endian AArch64",
        "candidate_inventory": inventory,
        "runtime_version_observed": None,
        "production_tree_sha256": None,
        "executed": False,
        "installed": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = qualify(args.manifest, args.artifact)
    except (QualificationError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_IO"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
