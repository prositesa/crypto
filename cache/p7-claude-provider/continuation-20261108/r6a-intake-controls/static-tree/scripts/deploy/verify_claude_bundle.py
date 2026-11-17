"""Verify an offline B10 trader.cli-bundle.v1 bundle of the approved Claude binary.

This is the read half of the contract written by build_claude_bundle.py: the check that
a later ``cli-install`` must apply before it unpacks anything, and the checker of the
two-build acceptance. One bounded no-follow snapshot of the bundle is read; the gzip
stream, the USTAR members, the canonical manifest and the artifact are checked; the
manifest and both tree digests are recomputed from the artifact bytes (the embedded ones
are never trusted); and the builder must reproduce the tar payload exactly. The whole
bundle, its payload and the rebuilt copy are held in memory, a few times the artifact size.

Canonical form is judged on the DECOMPRESSED tar, never on the compressed bytes: the same
payload deflates to different bytes under different zlib builds (measured on 201139 input
bytes at level 9, mtime 0: 72573 bytes under zlib 1.3.1.zlib-ng, 72576 under classic zlib
1.3.1), so a byte comparison of the gzip file would make acceptance depend on the verifying
host. The gzip envelope is instead checked explicitly: the builder's fixed ten-byte header
(deflate, FLG 0 so no name, comment, extra field or header CRC, MTIME 0, XFL 2, OS 255),
exactly one member, CRC32 and ISIZE checked by zlib, nothing after it. Any deflate encoding
of the canonical tar inside that envelope is accepted, so ``bundle_sha256`` identifies this
file only and ``tar_sha256`` is the encoder-independent identity, the same digest the
builder reports for the tar it serialised (``build_bundle`` ``tar_sha256``). The header constant is
what CPython's gzip module writes itself; it and the decompression have NOT been measured
on the router's Python, which stays an open item before any wiring.

Nothing is extracted, written, installed or executed here. The returned install plan is
pure DATA. Installation, ownership, the measured installed-tree pin and activation remain
separate IMAGE/Root obligations, and no signature verification is claimed. Wiring this
verifier into deploy/router/trader_release.py is blocked for this lane.
"""

import argparse
import hashlib
import json
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final

# Direct isolated CLI execution still loads this repository's fixed sibling builder.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.deploy import build_claude_bundle as builder
from scripts.deploy.build_claude_bundle import QualificationError

STATUS: Final = "BUNDLE_VERIFIED_RUNTIME_OPEN"
BLOCK: Final = 512
MEMBER_MODE: Final = 0o644
SHA256_HEX_CHARS: Final = 64
GZIP_WINDOW: Final = 31
GZIP_MAGIC: Final = b"\x1f\x8b"
# magic, CM=8 deflate, FLG=0, MTIME=0 (4 bytes), XFL=2 (level 9), OS=255 (unknown).
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
# Two headers, both payloads padded to a block, and one full tar record of end padding.
TAR_OVERHEAD_BYTES: Final = 4 * 10_240
# Stored (incompressible) deflate plus the gzip envelope stays far below this margin.
BUNDLE_MARGIN_BYTES: Final = 1024 * 1024
EXPECTED_MEMBERS: Final = (builder.ARTIFACT_MEMBER, builder.MANIFEST_MEMBER)
FALSE_FLAGS: Final = ("installed_tree_measured", "signature_verified", "executed", "installed")
TARGET_ROOT_TEMPLATE: Final = "/data/bin/{provider}/{version}"
_REGULAR: Final = b"0"
_PAX_TYPES: Final = frozenset({b"x", b"g", b"X"})
_LINK_TYPES: Final = frozenset({b"1", b"2"})
_DEVICE_TYPES: Final = frozenset({b"3", b"4", b"6"})
_HEX: Final = frozenset("0123456789abcdef")

_Member = tuple[str, dict[str, int], bytes]


def _tar_limit() -> int:
    # Read at call time: the approved size is the builder's single pin.
    return int(builder.APPROVED_BYTES) + builder.MAX_MANIFEST_BYTES + TAR_OVERHEAD_BYTES


def _bundle_limit() -> int:
    limit = _tar_limit()
    return limit + limit // 512 + BUNDLE_MARGIN_BYTES


def _gunzip(bundle: bytes) -> bytes:
    """Return the payload of exactly one gzip member; refuse anything after it."""
    limit = _tar_limit()
    stream = zlib.decompressobj(wbits=GZIP_WINDOW)
    try:
        payload = stream.decompress(bundle, limit + 1)
    except zlib.error as exc:
        raise QualificationError("GZIP_INVALID") from exc
    if len(payload) > limit:
        raise QualificationError("TAR_SIZE")
    if not stream.eof:
        raise QualificationError("GZIP_TRUNCATED")
    if stream.unused_data:
        if stream.unused_data.startswith(GZIP_MAGIC):
            raise QualificationError("GZIP_SECOND_MEMBER")
        raise QualificationError("GZIP_TRAILING_BYTES")
    # zlib accepted one whole member (CRC32 and ISIZE included). With FLG=0 the fixed
    # header is the entire envelope before the deflate stream: no optional field remains.
    if bundle[: len(GZIP_HEADER)] != GZIP_HEADER:
        raise QualificationError("GZIP_ENVELOPE")
    return payload


def _text(field: bytes) -> str:
    try:
        return field.split(b"\0", 1)[0].decode("ascii")
    except UnicodeDecodeError as exc:
        raise QualificationError("TAR_HEADER") from exc


def _octal(field: bytes) -> int:
    digits = field.rstrip(b" \0")
    if not digits or any(byte not in b"01234567" for byte in digits):
        raise QualificationError("TAR_HEADER")
    return int(digits, 8)


def _header(block: bytes) -> tuple[str, dict[str, int]]:
    checksum = sum(block[:148]) + 8 * 0x20 + sum(block[156:])
    if _octal(block[148:156]) != checksum:
        raise QualificationError("TAR_HEADER")
    if block[257:265] != b"ustar\x0000":
        raise QualificationError("TAR_NOT_USTAR")
    kind = block[156:157]
    if kind in _PAX_TYPES:
        raise QualificationError("TAR_PAX_HEADER")
    if kind in _LINK_TYPES:
        raise QualificationError("TAR_LINK")
    if kind in _DEVICE_TYPES:
        raise QualificationError("TAR_DEVICE")
    if kind != _REGULAR:
        raise QualificationError("TAR_MEMBER_TYPE")
    name = _text(block[0:100])
    if block[345:500].strip(b"\0") or not name or name.startswith("/") or "\\" in name:
        raise QualificationError("TAR_MEMBER_NAME")
    if any(part in {"", ".", ".."} for part in name.split("/")):
        raise QualificationError("TAR_MEMBER_NAME")
    return name, {
        "mode": _octal(block[100:108]),
        "uid": _octal(block[108:116]),
        "gid": _octal(block[116:124]),
        "size": _octal(block[124:136]),
        "mtime": _octal(block[136:148]),
        "linkname_bytes": len(block[157:257].strip(b"\0")),
        "owner_name_bytes": len(block[265:329].strip(b"\0")),
    }


def _members(archive: bytes) -> list[_Member]:
    """Parse every header strictly; no tar library leniency, no extraction."""
    if not archive or len(archive) % BLOCK:
        raise QualificationError("TAR_TRUNCATED")
    members: list[_Member] = []
    offset = 0
    zero = bytes(BLOCK)
    while True:
        block = archive[offset : offset + BLOCK]
        if len(block) != BLOCK:
            raise QualificationError("TAR_TRUNCATED")
        if block == zero:
            break
        name, fields = _header(block)
        size = fields["size"]
        end = offset + BLOCK + size
        if end > len(archive):
            raise QualificationError("TAR_TRUNCATED")
        members.append((name, fields, archive[offset + BLOCK : end]))
        offset = end + (-size % BLOCK)
    tail = archive[offset:]
    if len(tail) < 2 * BLOCK:
        raise QualificationError("TAR_TRUNCATED")
    if tail.strip(b"\0"):
        raise QualificationError("TAR_TRAILING_DATA")
    return members


def _member_set(members: list[_Member]) -> tuple[bytes, bytes]:
    names = [name for name, _fields, _payload in members]
    if len(set(names)) != len(names):
        raise QualificationError("TAR_DUPLICATE_MEMBER")
    if set(names) != set(EXPECTED_MEMBERS):
        raise QualificationError("TAR_MEMBER_SET")
    if tuple(names) != EXPECTED_MEMBERS:
        raise QualificationError("TAR_MEMBER_ORDER")
    for _name, fields, _payload in members:
        if fields["mode"] != MEMBER_MODE:
            raise QualificationError("TAR_MEMBER_MODE")
        if fields["uid"] != 0 or fields["gid"] != 0:
            raise QualificationError("TAR_MEMBER_OWNER")
        if fields["owner_name_bytes"]:
            raise QualificationError("TAR_MEMBER_OWNER_NAME")
        if fields["mtime"] != 0:
            raise QualificationError("TAR_MEMBER_MTIME")
        if fields["linkname_bytes"]:
            raise QualificationError("TAR_LINK")
    return members[0][2], members[1][2]


def _embedded(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= builder.MAX_MANIFEST_BYTES:
        raise QualificationError("MANIFEST_SIZE")
    try:
        data = json.loads(
            raw,
            object_pairs_hook=builder._pairs,  # noqa: SLF001 - the builder's own closed parser.
            parse_constant=builder._constant,  # noqa: SLF001
        )
    except QualificationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if type(data) is not dict:
        raise QualificationError("MANIFEST_SHAPE")
    try:
        canonical = builder._canonical(data)  # noqa: SLF001
    except (ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if canonical != raw:
        raise QualificationError("MANIFEST_NOT_CANONICAL")
    return data


def _expected(data: dict[str, object], content: bytes) -> dict[str, object]:
    """Derive the manifest from the artifact bytes and compare field for field."""
    # Refuses ARTIFACT_PIN / ELF_HEADER / ELF_TARGET; recomputes both tree digests.
    expected = builder._manifest(b"", content)  # noqa: SLF001
    source = data.get("source_manifest_sha256")
    if type(source) is not str or len(source) != SHA256_HEX_CHARS or not set(source) <= _HEX:
        raise QualificationError("MANIFEST_SOURCE_DIGEST")
    # The vendor manifest is not in the bundle: its recorded digest is carried, not proven.
    expected["source_manifest_sha256"] = source
    if set(data) != set(expected):
        raise QualificationError("MANIFEST_FIELDS")
    for flag in FALSE_FLAGS:
        if data[flag] is not False:
            raise QualificationError("MANIFEST_FLAG")
    if data["tree_sha256"] != expected["tree_sha256"]:
        raise QualificationError("MANIFEST_TREE_DIGEST")
    if data["candidate_installed_tree_sha256"] != expected["candidate_installed_tree_sha256"]:
        raise QualificationError("MANIFEST_INSTALLED_TREE_DIGEST")
    for key, value in expected.items():
        # Canonical bytes, not ==: JSON 0/false and 1/1.0 must never compare equal.
        if builder._canonical(data[key]) != builder._canonical(value):  # noqa: SLF001
            raise QualificationError("MANIFEST_MISMATCH")
    return expected


def _install_plan(expected: dict[str, object]) -> dict[str, object]:
    """Describe the installation as DATA; performs no filesystem effect."""
    root = TARGET_ROOT_TEMPLATE.format(provider=expected["provider"], version=expected["version"])
    return {
        "target_root": root,
        "owner_uid": 0,
        "owner_gid": 0,
        "effects_performed": False,
        "rows": [
            {"path": "bin", "kind": "dir", "mode": "0755", "bytes": 0, "sha256": None},
            {
                "path": "bin/claude",
                "kind": "file",
                "mode": "0555",
                "bytes": expected["artifact_bytes"],
                "sha256": expected["artifact_sha256"],
                "source_member": builder.ARTIFACT_MEMBER,
            },
        ],
    }


def verify_bundle(path: Path) -> dict[str, object]:
    """Verify one bundle snapshot offline; never extract, install or execute it."""
    bundle = builder._snapshot(path, _bundle_limit())  # noqa: SLF001 - same input custody.
    archive = _gunzip(bundle)
    content, raw = _member_set(_members(archive))
    expected = _expected(_embedded(raw), content)
    # Compare the builder's tar, not its compressed bytes: deflate output is not portable
    # across zlib builds, the decompressed serialisation is.
    if _gunzip(builder._bundle_bytes(expected, content)) != archive:  # noqa: SLF001
        raise QualificationError("BUNDLE_NOT_CANONICAL")
    return {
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
        "source_manifest_sha256": expected["source_manifest_sha256"],
        "tree_sha256": expected["tree_sha256"],
        "installed_tree_format": expected["installed_tree_format"],
        "candidate_installed_tree_sha256": expected["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": _install_plan(expected),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = verify_bundle(args.bundle)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
