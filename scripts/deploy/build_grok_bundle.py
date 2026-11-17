"""Statically qualify Grok Build 1.0.52 from its two official npm tarballs; build a candidate.

Phase 8 / brain B10 and B13 input preparation only. The inputs are the wrapper package
``@xai-official/grok`` and the platform package ``@xai-official/grok-linux-arm64``, both fixed by
size, SHA256 and the registry's ``sha512-`` integrity (SRI). Each tarball is parsed in memory
under a closed rule set: one gzip member with no optional header fields and no trailing bytes;
USTAR regular files only, no link, pax, GNU or directory entry; the exact measured member
census (names in order, modes, sizes, owner 0/0, mtime 499162500); exactly the two-block end
marker. Nothing is extracted, executed, decoded or installed, and no network call is made.

Vendor installer contract (static facts, bound to marker statements of postinstall.js): the
wrapper's ``postinstall`` script decodes ``package/bin/grok.br`` of the platform package with
Node's ``zlib.brotliDecompressSync`` into ``GROK_HOME/bin/grok-<version>`` with mode 0755. The
decoded ELF is in neither tarball. The wrapper's ``bin/grok`` is a node launcher that the
trader installation never uses.

Python 3.14's standard library and the locked deps/ hold no brotli decoder, so the decoded
binary's bytes, SHA256 and ELF header remain UNMEASURED in the default three-member mode.
An optional --decoded-binary supplies separately prepared bytes pinned to the retained
HOST DATA measurement; that mode carries the binary and candidate tree, never installs it.
The manifest records them as null (``decoded_binary_measured`` false, ``installable`` false,
``open_reason`` DECODED_BINARY_UNPINNED); a guard refuses any record that reports a digest
while that measurement is absent. The DATA-only install plan names the target
``/data/bin/grok_cli/1.0.52/bin/grok`` with mode 0555 and a null sha256; it is no install
authority. Registry signatures are not verified.

The bundle uses the common ``trader.cli-bundle.v1`` envelope keys (``artifact_*`` name the
platform package, which carries the payload) plus the npm fields, and carries both tarballs
verbatim. ``tar_sha256`` (the uncompressed USTAR serialisation) is the encoder-independent
identity; ``bundle_sha256`` identifies only this gzip file. The output is created exclusively.
"""

import argparse
import base64
import gzip
import hashlib
import io
import json
import math
import os
import stat
import struct
import sys
import tarfile
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

# Direct isolated invocation loads the same fixed repository package as the verifier.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ELF_HEADER_BYTES: Final = 64
DECODED_MEMBER: Final = "artifact/grok-linux-arm64.elf"
DECODED_BYTES: Final = 160_670_952
DECODED_SHA256: Final = "fc32410b6883c15a39b9f33ec04a6bfb7d070b383e5dbad7efbc48c787e5050d"
DECODED_HEADER: Final = bytes.fromhex(
    "7f454c460201010000000000000000000200b70001000000006b3a020000000040000000"
    "00000000a89f93090000000000000000400038000a00400015001400"
)
DECODED_STATUS: Final = "BUNDLE_BUILT_RUNTIME_OPEN"
DECODED_OPEN_REASON: Final = "INSTALLATION_AND_RUNTIME_OPEN"
# continuation-20261117/grok-payload/HOST_DATA_MEASUREMENT.json: DATA-only
# .NET Brotli decoding of the exact payload, complete input consumed. Subsequent
# HOST_DATA_MATERIALIZATION.json (011d1c7820d3...) independently rechecked the retained
# 160670952 bytes, digest and header. No installed/native runtime claim.
DECODED_PROVENANCE: Final = "HOST_DATA_ONLY_UNQUALIFIED_FOR_LINUX"

APPROVED_VERSION: Final = "1.0.52"
PROVIDER: Final = "grok_cli"
PLATFORM: Final = "linux-arm64"
BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
MANIFEST_MEMBER: Final = "manifest.json"
ARTIFACT_FORMAT: Final = "npm-tgz"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
REPORT_STATUS: Final = "BUNDLE_CANDIDATE_BUILT_NOT_INSTALLABLE"
OPEN_REASON: Final = "DECODED_BINARY_UNPINNED"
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
INSTALL_BIN_DIR: Final = "/data/bin/grok_cli/1.0.52/bin"
INSTALL_BINARY_NAME: Final = "grok"
INSTALL_TARGET: Final = "/data/bin/grok_cli/1.0.52/bin/grok"
INSTALL_MODE: Final = 0o555

MEMBER_MTIME: Final = 499_162_500
TAR_BLOCK_BYTES: Final = 512
TAR_END_BYTES: Final = 2 * TAR_BLOCK_BYTES
TAR_SLACK_BYTES: Final = 1024 * 1024
GZIP_CHUNK_BYTES: Final = 1024 * 1024
# Magic 1f8b, CM 8 (deflate), FLG 0: no FTEXT, FHCRC, FEXTRA, FNAME or FCOMMENT field.
GZIP_PREFIX: Final = b"\x1f\x8b\x08\x00"
GZIP_MAGIC: Final = b"\x1f\x8b"
GZIP_WBITS: Final = zlib.MAX_WBITS | 16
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


class QualificationError(ValueError):
    """Fixed diagnostic with no untrusted path, JSON, archive or executable data."""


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

# Fields that only a measured decoded binary could fill; null while it is unmeasured.
UNMEASURED_FIELDS: Final = (
    "tree_inventory",
    "tree_sha256",
    "candidate_installed_tree_inventory",
    "candidate_installed_tree_sha256",
    "decoded_binary_bytes",
    "decoded_binary_sha256",
    "decoded_elf_header",
)


@dataclass(frozen=True, slots=True)
class _Qualified:
    content: bytes
    sha256: str
    members: list[dict[str, object]]
    contents: dict[str, bytes]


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
        # ctime is compared only between observations of the same retained descriptor.
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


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


def _gunzip(content: bytes, limit: int) -> bytes:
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


def _header(block: bytes) -> tarfile.TarInfo:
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


def _check_member(block: bytes, member: tarfile.TarInfo, expected: tuple[str, int, int]) -> None:
    name, mode, size = expected
    if block[NAME_FIELD] != name.encode("ascii").ljust(NAME_FIELD_BYTES, b"\0"):
        raise QualificationError("TAR_MEMBER_NAME")
    if member.mode != mode:
        raise QualificationError("TAR_MEMBER_MODE")
    if member.size != size:
        raise QualificationError("TAR_MEMBER_SIZE")
    owner = (member.uid, member.gid, member.mtime, member.uname, member.gname)
    if owner != (0, 0, MEMBER_MTIME, "", ""):
        raise QualificationError("TAR_MEMBER_METADATA")


def _trailer(tail: bytes) -> None:
    first = tail[:TAR_BLOCK_BYTES]
    if first.strip(b"\0"):
        _header(first)  # a link, pax or directory entry keeps its own diagnostic
        raise QualificationError("TAR_MEMBER_EXTRA")
    if tail != bytes(TAR_END_BYTES):
        raise QualificationError("TAR_TRAILER")


def _members(archive: bytes, census: Census) -> tuple[list[dict[str, object]], dict[str, bytes]]:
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
        member = _header(block)
        _check_member(block, member, expected)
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
    _trailer(archive[offset:])
    return rows, contents


def _qualify(pin: NpmPin, path: Path) -> _Qualified:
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
    archive = _gunzip(content, _tar_length(pin.census) + TAR_SLACK_BYTES)
    members, contents = _members(archive, pin.census)
    return _Qualified(content, digest, members, contents)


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
    if data.get("version") != APPROVED_VERSION:
        raise QualificationError("PACKAGE_VERSION")
    if data.get("os") != oses or data.get("cpu") != cpus:
        raise QualificationError("PACKAGE_PLATFORM")


def _wrapper_facts(raw: bytes) -> None:
    data = _package_json(raw)
    _common_facts(data, WRAPPER_PIN, WRAPPER_OS, WRAPPER_CPU)
    if data.get("bin") != WRAPPER_BIN:
        raise QualificationError("PACKAGE_BIN")
    optional = data.get("optionalDependencies")
    if type(optional) is not dict or optional.get(PLATFORM_PIN.package) != APPROVED_VERSION:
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


def _unmeasured_fields() -> dict[str, object]:
    """Every digest that needs the decoded binary; null until a decoder measures it."""
    return dict.fromkeys(UNMEASURED_FIELDS)


def require_unmeasured_nulls(record: Mapping[str, object]) -> None:
    """Refuse any record that reports a tree or binary digest without the decoded measurement."""
    if record.get("decoded_binary_measured") is not False:
        raise QualificationError("DECODED_BINARY_STATE")
    if any(record.get(name) is not None for name in UNMEASURED_FIELDS):
        raise QualificationError("DIGEST_WITHOUT_MEASUREMENT")
    plan = record.get("install_plan")
    if plan is not None and (type(plan) is not dict or plan.get("sha256") is not None):
        raise QualificationError("DIGEST_WITHOUT_MEASUREMENT")
    if record.get("installable") is not False or record.get("installed_tree_measured") is not False:
        raise QualificationError("DECODED_BINARY_STATE")


def _package_row(pin: NpmPin, qualified: _Qualified) -> dict[str, object]:
    return {
        "role": pin.role,
        "package": pin.package,
        "version": APPROVED_VERSION,
        "source_url": pin.source_url,
        "artifact_path": pin.artifact_member,
        "bytes": len(qualified.content),
        "sha256": qualified.sha256,
        "integrity": pin.integrity,
        "integrity_verified": True,
        "members": qualified.members,
    }


def _manifest(wrapper: _Qualified, platform: _Qualified) -> dict[str, object]:
    payload = platform.contents[PAYLOAD_MEMBER]
    record: dict[str, object] = {
        "format": BUNDLE_FORMAT,
        "provider": PROVIDER,
        "version": APPROVED_VERSION,
        "platform": PLATFORM,
        "source_url": PLATFORM_PIN.source_url,
        "source_manifest_sha256": None,
        "artifact_path": PLATFORM_PIN.artifact_member,
        "artifact_format": ARTIFACT_FORMAT,
        "artifact_bytes": len(platform.content),
        "artifact_sha256": platform.sha256,
        "vendor_sha256": None,
        "tree_format": TREE_FORMAT,
        "installed_tree_format": INSTALLED_TREE_FORMAT,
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
            "destination": f"GROK_HOME/bin/grok-{APPROVED_VERSION}",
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
        "decoded_binary_measured": False,
        "installable": False,
        "open_reason": OPEN_REASON,
        "install_plan": {
            "kind": "DATA_ONLY",
            "provider": PROVIDER,
            "binary_name": INSTALL_BINARY_NAME,
            "bin_dir": INSTALL_BIN_DIR,
            "target": INSTALL_TARGET,
            "mode": f"{INSTALL_MODE:04o}",
            "source": f"decoded {PAYLOAD_MEMBER}",
            "sha256": None,
        },
    }
    record.update(_unmeasured_fields())
    require_unmeasured_nulls(record)
    return record


def decoded_facts(content: bytes) -> tuple[int, str, str]:
    """Check supplied decoded bytes only; never invoke a decoder or executable."""
    if len(content) != DECODED_BYTES:
        raise QualificationError("DECODED_SIZE")
    digest = hashlib.sha256(content).hexdigest()
    if digest != DECODED_SHA256:
        raise QualificationError("DECODED_SHA256")
    header = content[:ELF_HEADER_BYTES]
    if len(header) != ELF_HEADER_BYTES or header[:7] != b"\x7fELF\x02\x01\x01":
        raise QualificationError("DECODED_ELF")
    if struct.unpack_from("<HHI", header, 16) != (2, 183, 1) or header != DECODED_HEADER:
        raise QualificationError("DECODED_ELF")
    return len(content), digest, header.hex()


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


def decoded_manifest(
    wrapper: _Qualified, platform: _Qualified, content: bytes
) -> dict[str, object]:
    """Complete the static artifact, keeping every installation/runtime flag false."""
    size, digest, header = decoded_facts(content)
    record = _manifest(wrapper, platform)
    path = "bin/grok"
    inventory = [{"path": path, "bytes": size, "mode": "0555", "sha256": digest}]
    installed = [["bin", "dir", 0o755, 0, None], [path, "file", 0o555, size, digest]]
    record.update(
        {
            "decoded_binary_path": DECODED_MEMBER,
            "decoded_binary_measured": True,
            "decoded_binary_bytes": size,
            "decoded_binary_sha256": digest,
            "decoded_elf_header": header,
            "decoded_provenance": DECODED_PROVENANCE,
            "artifact_preparation_complete": True,
            "tree_inventory": inventory,
            "tree_sha256": hashlib.sha256(
                _canonical({"format": TREE_FORMAT, "files": inventory})
            ).hexdigest(),
            "candidate_installed_tree_inventory": installed,
            "candidate_installed_tree_sha256": hashlib.sha256(
                json.dumps(
                    [INSTALLED_TREE_FORMAT, installed], ensure_ascii=True, separators=(",", ":")
                ).encode("ascii")
            ).hexdigest(),
            "open_reason": DECODED_OPEN_REASON,
            "install_plan": {
                "kind": "DATA_ONLY",
                "provider": PROVIDER,
                "binary_name": INSTALL_BINARY_NAME,
                "bin_dir": INSTALL_BIN_DIR,
                "target": INSTALL_TARGET,
                "mode": "0555",
                "source": DECODED_MEMBER,
                "sha256": digest,
            },
        }
    )
    require_runtime_open(record)
    return record


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _tar_bytes(manifest: dict[str, object], artifacts: Sequence[tuple[str, bytes]]) -> bytes:
    """Return the canonical uncompressed USTAR serialisation; the bundle identity."""
    output = io.BytesIO()
    members = [*artifacts, (MANIFEST_MEMBER, _canonical(manifest))]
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
    """One gzip member with the fixed header: no name, MTIME 0."""
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as zipped:
        zipped.write(archive)
    return output.getvalue()


def build_bundle(
    wrapper: Path, platform: Path, output: Path, *, decoded_binary: Path | None = None
) -> dict[str, object]:
    """Qualify both fixed snapshots, then exclusively create one deterministic candidate."""
    wrapper_qualified = _qualify(WRAPPER_PIN, wrapper)
    platform_qualified = _qualify(PLATFORM_PIN, platform)
    _wrapper_facts(wrapper_qualified.contents[PACKAGE_JSON_MEMBER])
    _platform_facts(platform_qualified.contents[PACKAGE_JSON_MEMBER])
    _vendor_contract(wrapper_qualified.contents, platform_qualified.contents)
    decoded = None if decoded_binary is None else _snapshot(decoded_binary, DECODED_BYTES)
    manifest = (
        _manifest(wrapper_qualified, platform_qualified)
        if decoded is None
        else decoded_manifest(wrapper_qualified, platform_qualified, decoded)
    )
    artifacts = [
        (WRAPPER_PIN.artifact_member, wrapper_qualified.content),
        (PLATFORM_PIN.artifact_member, platform_qualified.content),
    ]
    if decoded is not None:
        artifacts.append((DECODED_MEMBER, decoded))
    archive = _tar_bytes(manifest, artifacts)
    bundle = _gzip(archive)
    report: dict[str, object] = {
        "status": REPORT_STATUS,
        "format": BUNDLE_FORMAT,
        "provider": PROVIDER,
        "version": APPROVED_VERSION,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "tree_sha256": manifest["tree_sha256"],
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": manifest["candidate_installed_tree_sha256"],
        "installed_tree_measured": False,
        "decoded_binary_measured": False,
        "payload_encoding": PAYLOAD_ENCODING,
        "installable": False,
        "open_reason": OPEN_REASON,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }
    if decoded is None:
        require_unmeasured_nulls(report)
    else:
        report.update(
            {
                "status": DECODED_STATUS,
                "decoded_binary_measured": True,
                "decoded_binary_bytes": manifest["decoded_binary_bytes"],
                "decoded_binary_sha256": manifest["decoded_binary_sha256"],
                "decoded_elf_header": manifest["decoded_elf_header"],
                "decoded_provenance": DECODED_PROVENANCE,
                "artifact_preparation_complete": True,
                "open_reason": DECODED_OPEN_REASON,
            }
        )
        require_runtime_open(report)
    # Exclusive creation preserves any existing file, symlink or directory. An interrupted
    # write stays as an incomplete artifact for inspection, never a success or overwrite.
    try:
        with output.open("xb") as stream:
            stream.write(bundle)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise QualificationError("OUTPUT_EXISTS") from exc
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wrapper", type=Path, required=True)
    parser.add_argument("--platform", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--decoded-binary", type=Path)
    args = parser.parse_args(argv)
    try:
        report = build_bundle(
            args.wrapper, args.platform, args.output, decoded_binary=args.decoded_binary
        )
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
