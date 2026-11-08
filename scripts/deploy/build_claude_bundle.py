"""Build an offline B10 bundle of the approved official Claude Linux ARM64 binary.

The vendor manifest must agree with the independently approved version, byte size and
SHA256 pin. The native ELF is never executed. The bundle uses the common cli-bundle.v1
envelope and cli-tree.v1 digest, with an explicit raw-elf artifact rather than an archive.
Installation, ownership, activation, runtime compatibility and tree-pin publication remain
separate IMAGE/Root acceptance obligations. No signature verification is claimed here.
The candidate installed-tree digest separately matches IMAGE brain.cli.tree.v1 for an
installation containing only bin/0755 and bin/claude0555; it is not a measured installation.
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
from collections.abc import Sequence
from pathlib import Path
from typing import Final

# Existing approved download pins: .cache/ai-tools/install-ai-tools.sh:68-79.
APPROVED_VERSION: Final = "2.1.292"
APPROVED_BYTES: Final = 250_798_072
APPROVED_SHA256: Final = "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
PLATFORM: Final = "linux-arm64"
SOURCE_URL: Final = "https://downloads.claude.ai/claude-code-releases/2.1.292/linux-arm64/claude"
BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
ARTIFACT_MEMBER: Final = "artifact/claude_linux_arm64"
MANIFEST_MEMBER: Final = "manifest.json"
QUALIFICATION: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
MAX_MANIFEST_BYTES: Final = 64 * 1024
ELF_HEADER_BYTES: Final = 64
ELF_MACHINE_AARCH64: Final = 183
ELF_EXECUTABLE_TYPES: Final = frozenset({2, 3})


class QualificationError(ValueError):
    """Fixed diagnostic with no untrusted path, JSON, executable or account data."""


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
        # Windows lstat/fstat disagree on ctime semantics. Compare ctime only between
        # observations from the same retained descriptor; inode/size/mtime bind the path.
        or after.st_ctime_ns != opened.st_ctime_ns
        or _identity(path.lstat()) != _identity(before)
    ):
        raise QualificationError("INPUT_CHANGED")
    return content


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise QualificationError("MANIFEST_DUPLICATE_KEY")
    return result


def _constant(_value: str) -> object:
    raise QualificationError("MANIFEST_JSON")


def _vendor_manifest(raw: bytes) -> None:
    try:
        data = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    except QualificationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise QualificationError("MANIFEST_JSON") from exc
    if type(data) is not dict or data.get("version") != APPROVED_VERSION:
        raise QualificationError("MANIFEST_VERSION")
    platforms = data.get("platforms")
    if type(platforms) is not dict:
        raise QualificationError("MANIFEST_PLATFORM")
    selected = platforms.get(PLATFORM)
    if type(selected) is not dict:
        raise QualificationError("MANIFEST_PLATFORM")
    if (
        selected.get("binary") != "claude"
        or selected.get("checksum") != APPROVED_SHA256
        or type(selected.get("size")) is not int
        or selected["size"] != APPROVED_BYTES
    ):
        raise QualificationError("MANIFEST_PIN")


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


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _manifest(raw: bytes, content: bytes) -> dict[str, object]:
    digest = hashlib.sha256(content).hexdigest()
    if len(content) != APPROVED_BYTES or digest != APPROVED_SHA256:
        raise QualificationError("ARTIFACT_PIN")
    _elf(content)
    inventory = [{"path": "bin/claude", "bytes": len(content), "mode": "0755", "sha256": digest}]
    tree = hashlib.sha256(_canonical({"format": TREE_FORMAT, "files": inventory})).hexdigest()
    installed_inventory = [
        ["bin", "dir", 0o755, 0, None],
        ["bin/claude", "file", 0o555, len(content), digest],
    ]
    installed_tree = hashlib.sha256(
        json.dumps(
            [INSTALLED_TREE_FORMAT, installed_inventory], ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")
    ).hexdigest()
    return {
        "format": BUNDLE_FORMAT,
        "provider": "claude_cli",
        "version": APPROVED_VERSION,
        "platform": PLATFORM,
        "source_url": SOURCE_URL,
        "source_manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_path": ARTIFACT_MEMBER,
        "artifact_format": "raw-elf",
        "artifact_bytes": len(content),
        "artifact_sha256": digest,
        "vendor_sha256": APPROVED_SHA256,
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


def _bundle_bytes(manifest: dict[str, object], content: bytes) -> bytes:
    output = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for name, payload in sorted(
            ((ARTIFACT_MEMBER, content), (MANIFEST_MEMBER, _canonical(manifest)))
        ):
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


def build_bundle(manifest: Path, artifact: Path, output: Path) -> dict[str, object]:
    """Validate fixed snapshots, then exclusively create one deterministic bundle."""
    raw = _snapshot(manifest, MAX_MANIFEST_BYTES)
    _vendor_manifest(raw)
    content = _snapshot(artifact, APPROVED_BYTES)
    qualified = _manifest(raw, content)
    bundle = _bundle_bytes(qualified, content)
    # Exclusive creation preserves any existing file, symlink or directory. An interrupted
    # write stays as an incomplete artifact for inspection, never a success or overwrite.
    with output.open("xb") as stream:
        stream.write(bundle)
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
        "format": BUNDLE_FORMAT,
        "provider": "claude_cli",
        "version": APPROVED_VERSION,
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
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
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = build_bundle(args.manifest, args.artifact, args.output)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
