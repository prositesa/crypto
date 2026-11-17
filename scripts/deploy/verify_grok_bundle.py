"""Verify the pinned Grok 1.0.52 npm bundle candidate without installing it.

The default mode retains the original candidate bounds and three-member contract.
Explicit --with-decoded-binary selects the fixed four-member layout, with the independently
pinned decoded ELF carried as DATA and a larger fixed bound. Neither mode trusts a manifest
to choose its layout or its resource limits.

One nofollow regular-file snapshot is bounded before reading. Its single fixed-header gzip
member must contain precisely the producer's canonical USTAR serialisation: the two original
npm tarballs followed by manifest.json, regular files only, fixed metadata, zero padding and
one 10240-byte record boundary. No archive is extracted to a filesystem.

Both embedded vendor archives are requalified against build_grok_bundle's trusted size,
SHA256, SHA512 SRI, member census, package facts and installer markers. The candidate
manifest is recomputed from those bytes, not trusted as a source of pins. Every field and JSON
type must match. The default report is BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE; the
explicit decoded mode measures only the carried bytes and reports BUNDLE_VERIFIED_RUNTIME_OPEN.
Both modes keep installable=false and installed_tree_measured=false. No install, execution,
signatures, runtime tree measurement or permission to activate a provider is implied.
"""

import argparse
import hashlib
import json
import os
import stat
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final

# Isolated direct CLI execution loads only this repository's sibling producer.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.deploy import build_grok_bundle as builder
from scripts.deploy.build_grok_bundle import QualificationError

STATUS: Final = "BUNDLE_CANDIDATE_VERIFIED_NOT_INSTALLABLE"
DECODED_STATUS: Final = "BUNDLE_VERIFIED_RUNTIME_OPEN"
MANIFEST_BYTES: Final = 64 * 1024
BLOCK: Final = 512
RECORD: Final = 10_240
BUNDLE_MARGIN: Final = 1024 * 1024
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
MANIFEST_NAME: Final = "manifest.json"
NAME_BYTES: Final = 100


def _tar_limit(*, with_decoded_binary: bool = False) -> int:
    # Each member adds a header and at most 511 padding bytes; the final record adds at
    # most 1023 + 10239 zero bytes. Trusted producer pins, never carried manifest sizes.
    base = builder.WRAPPER_PIN.size + builder.PLATFORM_PIN.size + MANIFEST_BYTES + 2 * RECORD
    return base + builder.DECODED_BYTES if with_decoded_binary else base


def _bundle_limit(*, with_decoded_binary: bool = False) -> int:
    limit = _tar_limit(with_decoded_binary=with_decoded_binary)
    return limit + limit // BLOCK + BUNDLE_MARGIN


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns


def _snapshot(path: Path, *, with_decoded_binary: bool = False) -> bytes:
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError("INPUT_NOT_REGULAR")
    maximum = _bundle_limit(with_decoded_binary=with_decoded_binary)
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
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


def _gunzip(bundle: bytes, *, with_decoded_binary: bool = False) -> bytes:
    if bundle[:10] != GZIP_HEADER:
        raise QualificationError("GZIP_ENVELOPE")
    limit = _tar_limit(with_decoded_binary=with_decoded_binary)
    decoder = zlib.decompressobj(wbits=31)
    try:
        archive = decoder.decompress(bundle, limit + 1)
    except zlib.error as exc:
        raise QualificationError("GZIP_INVALID") from exc
    if len(archive) > limit:
        raise QualificationError("TAR_SIZE")
    if not decoder.eof:
        raise QualificationError("GZIP_TRUNCATED")
    if decoder.unused_data:
        raise QualificationError("GZIP_TRAILING_BYTES")
    return archive


def _octal(field: bytes) -> int:
    digits = field[:-1]
    if not digits or field[-1:] != b"\0" or any(c not in b"01234567" for c in digits):
        raise QualificationError("TAR_HEADER")
    return int(digits, 8)


def _canonical_header(name: str, size: int) -> bytes:
    # Independently encode the short-name regular-file USTAR contract. Do not call the
    # producer's tar encoder: its own metadata bug must not become the reader's oracle.
    header = bytearray(BLOCK)
    encoded = name.encode("ascii")
    if len(encoded) > NAME_BYTES or not 0 <= size < 8**11:
        raise QualificationError("TAR_HEADER")
    header[: len(encoded)] = encoded
    header[100:108] = b"0000644\0"
    header[108:116] = b"0000000\0"
    header[116:124] = b"0000000\0"
    header[124:136] = f"{size:011o}\0".encode("ascii")
    header[136:148] = b"00000000000\0"
    header[148:156] = b"        "
    header[156] = ord("0")
    header[257:265] = b"ustar\x0000"
    checksum = sum(header)
    header[148:156] = f"{checksum:06o}\0 ".encode("ascii")
    return bytes(header)


def _members(
    archive: bytes, *, with_decoded_binary: bool = False
) -> tuple[bytes, bytes, bytes, bytes | None]:
    if not archive or len(archive) % RECORD:
        raise QualificationError("TAR_RECORD")
    expected: tuple[tuple[str, int | None], ...] = (
        (builder.WRAPPER_PIN.artifact_member, builder.WRAPPER_PIN.size),
        (builder.PLATFORM_PIN.artifact_member, builder.PLATFORM_PIN.size),
        (MANIFEST_NAME, None),
    )
    if with_decoded_binary:
        expected += ((builder.DECODED_MEMBER, builder.DECODED_BYTES),)
    # The producer sorts names; layouts are explicit, never selected by carried metadata.
    expected = tuple(sorted(expected))
    payloads: dict[str, bytes] = {}
    offset = 0
    for name, pinned_size in expected:
        block = archive[offset : offset + BLOCK]
        if len(block) != BLOCK:
            raise QualificationError("TAR_TRUNCATED")
        size = _octal(block[124:136])
        if (pinned_size is not None and size != pinned_size) or (
            pinned_size is None and not 0 < size <= MANIFEST_BYTES
        ):
            raise QualificationError("TAR_MEMBER_SIZE")
        if block != _canonical_header(name, size):
            raise QualificationError("TAR_CANONICAL_HEADER")
        start = offset + BLOCK
        end = start + size
        offset = end + (-size % BLOCK)
        if offset > len(archive):
            raise QualificationError("TAR_TRUNCATED")
        if archive[end:offset].strip(b"\0"):
            raise QualificationError("TAR_PADDING")
        payloads[name] = archive[start:end]
    canonical_size = offset + 2 * BLOCK
    canonical_size += -canonical_size % RECORD
    if len(archive) != canonical_size or archive[offset:].strip(b"\0"):
        raise QualificationError("TAR_TRAILER")
    return (
        payloads[builder.WRAPPER_PIN.artifact_member],
        payloads[builder.PLATFORM_PIN.artifact_member],
        payloads[MANIFEST_NAME],
        payloads.get(builder.DECODED_MEMBER),
    )


def _qualify(content: bytes, pin: builder.NpmPin) -> builder._Qualified:
    if len(content) != pin.size:
        raise QualificationError("ARTIFACT_SIZE")
    digest = hashlib.sha256(content).hexdigest()
    if digest != pin.sha256:
        raise QualificationError("ARTIFACT_SHA256")
    if hashlib.sha512(content).digest() != builder._sri(pin.integrity):  # noqa: SLF001
        raise QualificationError("SRI_MISMATCH")
    archive = builder._gunzip(  # noqa: SLF001
        content,
        builder._tar_length(pin.census) + builder.TAR_SLACK_BYTES,  # noqa: SLF001
    )
    rows, contents = builder._members(archive, pin.census)  # noqa: SLF001
    return builder._Qualified(content, digest, rows, contents)  # noqa: SLF001


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise QualificationError("MANIFEST_DUPLICATE_KEY")
    return data


def _nonfinite(_value: str) -> object:
    raise QualificationError("MANIFEST_NONFINITE")


def _manifest(
    raw: bytes, expected: dict[str, object], *, with_decoded_binary: bool = False
) -> None:
    try:
        data = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
    except QualificationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if type(data) is not dict:
        raise QualificationError("MANIFEST_SHAPE")
    try:
        canonical = _canonical(data)
    except (ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if canonical != raw:
        raise QualificationError("MANIFEST_NOT_CANONICAL")
    if set(data) != set(expected):
        raise QualificationError("MANIFEST_FIELDS")
    if with_decoded_binary:
        builder.require_runtime_open(data)
    else:
        builder.require_unmeasured_nulls(data)
    if raw != _canonical(expected):
        # Serialized equality distinguishes false/0 and 1/1.0, including nested rows.
        raise QualificationError("MANIFEST_MISMATCH")


def verify_bundle(path: Path, *, with_decoded_binary: bool = False) -> dict[str, object]:
    """Requalify one immutable candidate snapshot; all effects are reads of that file."""
    bundle = _snapshot(path, with_decoded_binary=with_decoded_binary)
    archive = _gunzip(bundle, with_decoded_binary=with_decoded_binary)
    wrapper_bytes, platform_bytes, raw_manifest, decoded = _members(
        archive, with_decoded_binary=with_decoded_binary
    )
    wrapper = _qualify(wrapper_bytes, builder.WRAPPER_PIN)
    platform = _qualify(platform_bytes, builder.PLATFORM_PIN)
    builder._wrapper_facts(wrapper.contents[builder.PACKAGE_JSON_MEMBER])  # noqa: SLF001
    builder._platform_facts(platform.contents[builder.PACKAGE_JSON_MEMBER])  # noqa: SLF001
    builder._vendor_contract(wrapper.contents, platform.contents)  # noqa: SLF001
    expected = (
        builder._manifest(wrapper, platform)  # noqa: SLF001
        if decoded is None
        else builder.decoded_manifest(wrapper, platform, decoded)
    )
    _manifest(raw_manifest, expected, with_decoded_binary=with_decoded_binary)
    report: dict[str, object] = {
        "status": STATUS,
        "format": expected["format"],
        "provider": expected["provider"],
        "version": expected["version"],
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "artifact_bytes": expected["artifact_bytes"],
        "artifact_sha256": expected["artifact_sha256"],
        "payload_bytes": expected["payload_bytes"],
        "payload_sha256": expected["payload_sha256"],
        "payload_encoding": expected["payload_encoding"],
        "tree_sha256": None,
        "candidate_installed_tree_sha256": None,
        "installed_tree_format": expected["installed_tree_format"],
        "installed_tree_measured": False,
        "decoded_binary_measured": False,
        "installable": False,
        "open_reason": "DECODED_BINARY_UNPINNED",
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": expected["install_plan"],
    }
    if decoded is None:
        builder.require_unmeasured_nulls(report)
    else:
        report.update(
            {
                "status": DECODED_STATUS,
                "tree_sha256": expected["tree_sha256"],
                "candidate_installed_tree_sha256": expected["candidate_installed_tree_sha256"],
                "decoded_binary_measured": True,
                "decoded_binary_bytes": expected["decoded_binary_bytes"],
                "decoded_binary_sha256": expected["decoded_binary_sha256"],
                "decoded_elf_header": expected["decoded_elf_header"],
                "decoded_provenance": expected["decoded_provenance"],
                "artifact_preparation_complete": True,
                "open_reason": expected["open_reason"],
            }
        )
        builder.require_runtime_open(report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--with-decoded-binary", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = verify_bundle(args.bundle, with_decoded_binary=args.with_decoded_binary)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
