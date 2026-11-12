"""Verify an offline B10 trader.cli-bundle.v1 bundle of a pinned Kimi, Codex or Copilot CLI.

This is the ONE read half of the single producer scripts/deploy/build_pinned_cli_bundle.py
(artifact_format tar.gz-single-member; kimi_cli 2.1.1, codex_cli 0.162.1, copilot_cli 1.0.95):
the check a later ``cli-install`` must apply before it unpacks anything, and the checker of the
B10 acceptance "the bundle builds twice with the same sha256". It covers all three rows of the
builder's closed pin table. Lane 8c's round-2 plan reserved a future
verify_codex_copilot_bundle.py for the retired tar.gz-single-elf producer; that file is not
written. One producer has one verifier, and this file is it. Modeled on verify_agy_bundle.py.

One bounded no-follow snapshot of the bundle is read: lstat regular, O_NOFOLLOW, the descriptor
identity at open and after the read, and the path re-checked. The gzip envelope is the
builder's fixed ten-byte header (deflate, FLG 0 so no name, comment, extra field or header CRC,
MTIME 0, XFL 2, OS 255), exactly one member whose CRC32 and ISIZE zlib checks, and nothing after
it. Canonical form is judged on the DECOMPRESSED tar, never on the compressed bytes: deflate
output depends on the zlib build, so ``bundle_sha256`` identifies this file only and
``tar_sha256`` is the encoder-independent identity, the digest the builder reports. The header
constant is what CPython's gzip module writes; it and the decompression have NOT been measured
on the router's Python, which stays an open item before any wiring.

The tar is parsed by hand and strictly: POSIX ustar magic and header checksum, regular members
only (no pax, link, device or directory), relative names without a prefix field, exactly the
builder's two members artifact/<vendor file name> and manifest.json in that order, each 0644,
owner 0:0 without names, mtime 0, then only zero blocks. manifest.json is strict canonical JSON:
duplicate keys, NaN/Infinity and non-finite numbers are refused. Its provider must be one of
the builder's PROVIDERS, and the closed row is read through the builder's own ``_row`` at call
time, so a changed pin table refuses or changes the expectation. The vendor archive is checked
against the row's archive pin, then the builder's own bounded single-member parse
(``_inspect``) re-derives the binary size and SHA256: Kimi's binary pin is enforced there, while
Codex and Copilot are fixed by their archive pin. The expected manifest is recomputed through
the builder's own envelope producer (``_manifest``) and compared field by field on canonical
bytes (JSON 0/false and 1/1.0 never compare equal), and the builder's ``_tar_bytes`` of the
expected members must equal the decompressed archive. The bundle, its payload and the rebuilt
copy are held in memory, a few times the archive size.

Open bindings, not decided here: the codex_cli row matches brain_specs.CODEX_SPEC and the
packaged deciders.toml codex_cli profile. Kimi and Copilot have no ProviderSpec in
trader_domain/brain_specs.py and no deciders.toml profile on this base, so both bindings stay
OPEN and none is invented: the plan of a verified Kimi or Copilot bundle names a path that no
current profile names.

Nothing is extracted, written, installed or executed here, and no signature is verified. The
returned install plan is pure DATA (/data/bin/<provider>/<version>, bin 0755,
bin/<binary_name> 0555, owner 0:0, effects_performed false). Installation, ownership, the
measured installed-tree pin and activation remain separate IMAGE/Root obligations. Wiring this
verifier into deploy/router/trader_release.py is not part of this tool.
"""

import argparse
import hashlib
import json
import math
import os
import stat
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final, NoReturn

# Direct isolated CLI execution still loads this repository's fixed sibling builder.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.deploy import build_pinned_cli_bundle as builder
from scripts.deploy.build_pinned_cli_bundle import QualificationError

STATUS: Final = "BUNDLE_VERIFIED_RUNTIME_OPEN"
BLOCK: Final = 512
MEMBER_MODE: Final = 0o644
GZIP_WINDOW: Final = 31
GZIP_MAGIC: Final = b"\x1f\x8b"
# magic, CM=8 deflate, FLG=0, MTIME=0 (4 bytes), XFL=2 (level 9), OS=255 (unknown).
GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
# The builder's canonical manifest is under 2 KiB; this bound only stops unbounded parsing.
MAX_MANIFEST_BYTES: Final = 64 * 1024
# Two headers, both payloads padded to a block, and one full tar record of end padding.
TAR_OVERHEAD_BYTES: Final = 4 * 10_240
# Stored (incompressible) deflate plus the gzip envelope stays far below this margin.
BUNDLE_MARGIN_BYTES: Final = 1024 * 1024
FALSE_FLAGS: Final = ("installed_tree_measured", "signature_verified", "executed", "installed")
TARGET_ROOT_TEMPLATE: Final = "/data/bin/{provider}/{version}"
_REGULAR: Final = b"0"
_PAX_TYPES: Final = frozenset({b"x", b"g", b"X"})
_LINK_TYPES: Final = frozenset({b"1", b"2"})
_DEVICE_TYPES: Final = frozenset({b"3", b"4", b"6"})

_Member = tuple[str, dict[str, int], bytes]


def _tar_limit() -> int:
    # Read at call time through the builder's closed rows: the largest archive pin is the bound.
    largest = max(builder._row(provider).archive_bytes for provider in builder.PROVIDERS)  # noqa: SLF001
    return largest + MAX_MANIFEST_BYTES + TAR_OVERHEAD_BYTES


def _bundle_limit() -> int:
    limit = _tar_limit()
    return limit + limit // BLOCK + BUNDLE_MARGIN_BYTES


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


def _layout(members: list[_Member]) -> bytes:
    """Check each member's builder metadata; return the manifest payload."""
    names = [name for name, _fields, _payload in members]
    if len(set(names)) != len(names):
        raise QualificationError("TAR_DUPLICATE_MEMBER")
    if builder.MANIFEST_MEMBER not in names:
        raise QualificationError("TAR_MEMBER_SET")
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
    return members[names.index(builder.MANIFEST_MEMBER)][2]


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data: dict[str, object] = {}
    for key, value in pairs:
        if key in data:
            raise QualificationError("MANIFEST_DUPLICATE_KEY")
        data[key] = value
    return data


def _constant(_name: str) -> NoReturn:
    # json calls this only for the NaN, Infinity and -Infinity literals.
    raise QualificationError("MANIFEST_NONFINITE")


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise QualificationError("MANIFEST_NONFINITE")
    return value


def _embedded(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= MAX_MANIFEST_BYTES:
        raise QualificationError("MANIFEST_SIZE")
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=_number,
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


def _provider(data: dict[str, object]) -> builder.PinRow:
    provider = data.get("provider")
    if type(provider) is not str or provider not in builder.PROVIDERS:
        raise QualificationError("MANIFEST_PROVIDER")
    # The closed row, read through the builder at call time; PIN_TABLE if the table changed.
    return builder._row(provider)  # noqa: SLF001


def _artifact_member(members: list[_Member], row: builder.PinRow) -> bytes:
    expected = (builder._artifact_path(row), builder.MANIFEST_MEMBER)  # noqa: SLF001
    names = tuple(name for name, _fields, _payload in members)
    if set(names) != set(expected):
        raise QualificationError("TAR_MEMBER_SET")
    if names != expected:
        raise QualificationError("TAR_MEMBER_ORDER")
    return members[0][2]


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


def _install_plan(row: builder.PinRow, size: int, digest: str) -> dict[str, object]:
    """Describe the installation as DATA; performs no filesystem effect."""
    return {
        "target_root": TARGET_ROOT_TEMPLATE.format(provider=row.provider, version=row.version),
        "owner_uid": 0,
        "owner_gid": 0,
        "effects_performed": False,
        "rows": [
            {
                "path": "bin",
                "kind": "dir",
                "mode": f"{builder.INSTALLED_DIR_MODE:04o}",
                "bytes": 0,
                "sha256": None,
            },
            {
                "path": f"bin/{row.binary_name}",
                "kind": "file",
                "mode": f"{builder.INSTALLED_FILE_MODE:04o}",
                "bytes": size,
                "sha256": digest,
                "source_member": builder._artifact_path(row),  # noqa: SLF001
                "archive_member": row.member_name,
            },
        ],
    }


def verify_bundle(path: Path) -> dict[str, object]:
    """Verify one bundle snapshot offline; never extract, install or execute it."""
    bundle = _snapshot(path, _bundle_limit())
    archive = _gunzip(bundle)
    members = _members(archive)
    data = _embedded(_layout(members))
    row = _provider(data)
    content = _artifact_member(members, row)
    # The row's archive pin first, then the builder's bounded single-member parse: it enforces
    # the Kimi binary pin and refuses every TAR_*, GZIP_* and BINARY_* case itself.
    archive_sha256 = builder._archive_pin(content, row)  # noqa: SLF001
    binary_bytes, binary_sha256 = builder._inspect(content, row)  # noqa: SLF001
    expected = builder._manifest(row, len(content), archive_sha256, binary_bytes, binary_sha256)  # noqa: SLF001
    _compare(data, expected)
    # Compare the builder's tar, not its compressed bytes: deflate output is not portable
    # across zlib builds, the decompressed serialisation is.
    rebuilt = builder._tar_bytes(  # noqa: SLF001
        (
            (builder._artifact_path(row), content),  # noqa: SLF001
            (builder.MANIFEST_MEMBER, builder._canonical(expected)),  # noqa: SLF001
        )
    )
    if rebuilt != archive:
        raise QualificationError("BUNDLE_NOT_CANONICAL")
    return {
        "status": STATUS,
        "format": expected["format"],
        "provider": row.provider,
        "version": row.version,
        "source_url": row.source_url,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "artifact_path": expected["artifact_path"],
        "artifact_format": expected["artifact_format"],
        "artifact_bytes": len(content),
        "artifact_sha256": archive_sha256,
        "member_name": row.member_name,
        "binary_name": row.binary_name,
        "binary_bytes": binary_bytes,
        "binary_sha256": binary_sha256,
        "tree_sha256": expected["tree_sha256"],
        "installed_tree_format": expected["installed_tree_format"],
        "candidate_installed_tree_sha256": expected["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "install_plan": _install_plan(row, binary_bytes, binary_sha256),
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
