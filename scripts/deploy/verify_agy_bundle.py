"""Verify an offline B10 trader.cli-bundle.v1 bundle of the official agy Linux ARM64 archive.

This is the read half of the contract written by build_cli_bundle.py, modeled on the Phase 7
verify_claude_bundle.py: the check that a later ``cli-install`` must apply before it unpacks
anything, and the checker of the two-build acceptance. One bounded no-follow snapshot of the
bundle is read; the gzip stream, the USTAR members, the canonical manifest and the artifact are
checked; the manifest and both tree digests are recomputed from the artifact bytes through the
qualifier's bounded single-member parse (``scripts/qualify_agy_artifact.py`` ``_inventory``),
never trusted from the embedded copy; and the builder must reproduce the tar payload exactly.
The whole bundle, its payload and the rebuilt copy are held in memory, a few times the
artifact size.

Canonical form is judged on the DECOMPRESSED tar, never on the compressed bytes: the same
payload deflates to different bytes under different zlib builds (Phase 7 measured 72573 bytes
under zlib 1.3.1.zlib-ng and 72576 under classic zlib 1.3.1 for one payload), so a byte
comparison of the gzip file would make acceptance depend on the verifying host. The gzip
envelope is instead checked explicitly: the builder's fixed ten-byte header (deflate, FLG 0 so
no name, comment, extra field or header CRC, MTIME 0, XFL 2, OS 255), exactly one member,
CRC32 and ISIZE checked by zlib, nothing after it. Any deflate encoding of the canonical tar
inside that envelope is accepted, so ``bundle_sha256`` identifies this file only and
``tar_sha256`` is the encoder-independent identity, the same digest the builder reports. The
header constant is what CPython's gzip module writes itself; it and the decompression have NOT
been measured on the router's Python, which stays an open item before any wiring.

Proven from the artifact bytes: ``artifact_bytes``, ``artifact_sha256``, ``vendor_sha512`` (the
carried value must equal the recomputed SHA512), the one ``bin/agy`` tree row (the qualifier
parse checks the single regular ``antigravity`` member, its vendor mode 0755, the ELF64 AArch64
header and the size), ``tree_sha256`` and ``candidate_installed_tree_sha256``. Carried, NOT
proven: ``source_manifest_sha256`` (the vendor manifest is not in the bundle), ``version`` and
``source_url``. The last two only pass the qualifier's own vendor-manifest rules (version
N.N.N, the official storage.googleapis.com antigravity-cli path); another valid value is a
different, self-consistent bundle with another ``tar_sha256``. A bundle is therefore accepted
for installation only against a separately accepted pin of its identity.

OPEN, not decided here: SPECS (src/trader_domain/brain_specs.py ``AGY_VERSION_PIN``) and the
safe-box deciders.toml ``agy_cli`` profile (binary /data/bin/agy_cli/1.3.5/bin/agy, version
1.3.5, empty tree_sha256) still pin agy 1.3.5, while the qualified official artifact is 1.4.10.
A 1.4.10 bundle verified here plans /data/bin/agy_cli/1.4.10/bin/agy, which no current profile
names. That mismatch is resolved only with the B10 IMAGE/release integration.

Nothing is extracted, written, installed or executed here. The returned install plan is pure
DATA. Installation, ownership, the measured installed-tree pin and activation remain separate
IMAGE/Root obligations, and no signature verification is claimed. Wiring this verifier into
deploy/router/trader_release.py is not part of this tool.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

# Direct isolated CLI execution still loads this repository's fixed sibling builder.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts import qualify_agy_artifact as qualifier
from scripts.deploy import build_cli_bundle as builder
from scripts.qualify_agy_artifact import QualificationError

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
# What qualify() reports as the platform of every archive it accepts.
PLATFORM: Final = "linux_arm64"
# The one vendor archive member the qualifier admits (qualify_agy_artifact._binary).
ARCHIVE_BINARY_MEMBER: Final = "antigravity"
# The qualifier's vendor-manifest rules for the carried version and source URL.
VERSION_PATTERN: Final = r"[0-9]+\.[0-9]+\.[0-9]+"
SOURCE_HOST: Final = "storage.googleapis.com"
SOURCE_PREFIX: Final = "/antigravity-public/antigravity-cli/"
SOURCE_SUFFIX: Final = "/cli_linux_arm64.tar.gz"
_REGULAR: Final = b"0"
_PAX_TYPES: Final = frozenset({b"x", b"g", b"X"})
_LINK_TYPES: Final = frozenset({b"1", b"2"})
_DEVICE_TYPES: Final = frozenset({b"3", b"4", b"6"})
_HEX: Final = frozenset("0123456789abcdef")

_Member = tuple[str, dict[str, int], bytes]


def _tar_limit() -> int:
    # Read at call time: the qualifier's archive bound is the single size bound.
    return int(qualifier.MAX_ARCHIVE_BYTES) + qualifier.MAX_MANIFEST_BYTES + TAR_OVERHEAD_BYTES


def _bundle_limit() -> int:
    limit = _tar_limit()
    return limit + limit // 512 + BUNDLE_MARGIN_BYTES


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns)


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
        # Compare ctime only between observations from the same retained descriptor;
        # inode, size and mtime bind the path.
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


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


def _artifact(content: bytes) -> bytes:
    # The builder only packs an artifact its own bounded snapshot accepted.
    if not 0 < len(content) <= qualifier.MAX_ARCHIVE_BYTES:
        raise QualificationError("ARTIFACT_SIZE")
    return content


def _embedded(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= qualifier.MAX_MANIFEST_BYTES:
        raise QualificationError("MANIFEST_SIZE")
    try:
        data = json.loads(
            raw,
            # The qualifier's own closed parser: duplicate keys and NaN/Infinity refuse.
            object_pairs_hook=qualifier._pairs,  # noqa: SLF001
            parse_constant=qualifier._constant,  # noqa: SLF001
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


def _carried_digest(value: object) -> str:
    if type(value) is not str or len(value) != SHA256_HEX_CHARS or not set(value) <= _HEX:
        raise QualificationError("MANIFEST_SOURCE_DIGEST")
    return value


def _carried_version(value: object) -> str:
    # The version names the install directory: only the qualifier's N.N.N form is a path part.
    if type(value) is not str or re.fullmatch(VERSION_PATTERN, value) is None:
        raise QualificationError("MANIFEST_VERSION")
    return value


def _carried_source_url(value: object) -> str:
    if type(value) is not str:
        raise QualificationError("MANIFEST_URL")
    try:
        url = urlsplit(value)
    except ValueError as exc:
        raise QualificationError("MANIFEST_URL") from exc
    if (
        url.scheme != "https"
        or url.netloc != SOURCE_HOST
        or not url.path.startswith(SOURCE_PREFIX)
        or not url.path.endswith(SOURCE_SUFFIX)
        or url.query
        or url.fragment
    ):
        raise QualificationError("MANIFEST_URL")
    return value


def _compare(data: dict[str, object], expected: dict[str, object]) -> None:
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


def _expected(
    data: dict[str, object], content: bytes
) -> tuple[dict[str, object], dict[str, object]]:
    """Derive the manifest from the artifact bytes and compare field for field.

    Returns the expected manifest and the installed bin/agy row of its tree inventory.
    """
    # The qualifier's bounded single-member parse; refuses ARCHIVE_* / BINARY_* / TAR_SIZE.
    inventory = qualifier._inventory(content)  # noqa: SLF001
    vendor_sha512 = hashlib.sha512(content).hexdigest()
    if data.get("vendor_sha512") != vendor_sha512:
        raise QualificationError("MANIFEST_VENDOR_HASH")
    # The vendor manifest is not in the bundle: its digest, version and URL are carried.
    report: dict[str, object] = {
        "status": builder.QUALIFIED_STATUS,
        "declared_version": _carried_version(data.get("version")),
        "source_url": _carried_source_url(data.get("source_url")),
        "manifest_sha256": _carried_digest(data.get("source_manifest_sha256")),
        "archive_bytes": len(content),
        "archive_sha256": hashlib.sha256(content).hexdigest(),
        "vendor_sha512": vendor_sha512,
        "platform": PLATFORM,
        "candidate_inventory": inventory,
        "executed": False,
        "installed": False,
    }
    # The builder's own envelope producer; refuses any layout but the one bin/agy row.
    expected = builder._manifest(report)  # noqa: SLF001
    _compare(data, expected)
    # The same mapping the builder applied: the installed row is the binary, not the archive.
    return expected, builder._logical_inventory(inventory)[0]  # noqa: SLF001


def _install_plan(expected: dict[str, object], row: dict[str, object]) -> dict[str, object]:
    """Describe the installation as DATA; performs no filesystem effect."""
    root = TARGET_ROOT_TEMPLATE.format(provider=expected["provider"], version=expected["version"])
    return {
        "target_root": root,
        "owner_uid": 0,
        "owner_gid": 0,
        "effects_performed": False,
        "rows": [
            {
                "path": "bin",
                "kind": "dir",
                "mode": f"{builder.INSTALLED_DIRECTORY_MODE:04o}",
                "bytes": 0,
                "sha256": None,
            },
            {
                "path": builder.BINARY_PATH,
                "kind": "file",
                "mode": f"{builder.INSTALLED_FILE_MODE:04o}",
                "bytes": row["bytes"],
                "sha256": row["sha256"],
                "source_member": builder.ARTIFACT_MEMBER,
                "archive_member": ARCHIVE_BINARY_MEMBER,
            },
        ],
    }


def verify_bundle(path: Path) -> dict[str, object]:
    """Verify one bundle snapshot offline; never extract, install or execute it."""
    bundle = _snapshot(path, _bundle_limit())
    archive = _gunzip(bundle)
    content, raw = _member_set(_members(archive))
    expected, row = _expected(_embedded(raw), _artifact(content))
    # Compare the builder's tar, not its compressed bytes: deflate output is not portable
    # across zlib builds, the decompressed serialisation is.
    if builder._tar_bytes(expected, content) != archive:  # noqa: SLF001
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
        "vendor_sha512": expected["vendor_sha512"],
        "source_url": expected["source_url"],
        "source_manifest_sha256": expected["source_manifest_sha256"],
        "tree_sha256": expected["tree_sha256"],
        "installed_tree_format": expected["installed_tree_format"],
        "candidate_installed_tree_sha256": expected["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": _install_plan(expected, row),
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
