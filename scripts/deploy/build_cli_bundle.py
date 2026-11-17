"""Build a deterministic agy CLI bundle from a statically qualified official artifact.

Phase 8 / brain B10 input preparation only. The existing ``qualify`` producer validates an
immutable snapshot of the vendor input. This tool adds no installation, execution, network,
production-tree pin, activation or runtime-readiness authority, and no signature verification
is claimed: the vendor manifest's SHA512 is a checksum, not a release signature.

The bundle uses the common ``trader.cli-bundle.v1`` envelope of the Claude bundle
(build_claude_bundle.py on the Phase 7 lane): ``artifact_path``, ``artifact_format``,
``artifact_bytes``, ``artifact_sha256``, ``candidate_installed_tree_inventory``,
``candidate_installed_tree_sha256`` and the false flags ``installed_tree_measured``,
``signature_verified``, ``executed`` and ``installed``. The agy artifact is the vendor's
gzip tar (``artifact_format`` ``tar-gz``), so the bundle also keeps ``vendor_sha512``,
``source_url`` and ``source_manifest_sha256`` from the qualified vendor manifest.

The tree digest is SHA-256 of canonical compact ASCII JSON, followed by LF, with this shape:
``{"format":"trader.cli-tree.v1","files":[{"bytes":...,"mode":"0555","path":"bin/agy",
"sha256":"..."}]}``. Files are sorted by path. This binds every declared file's path, size,
content hash and mode after unpacking; directory ownership and installation checks remain with
the privileged installer. The mode is the INSTALLED mode: bin/agy 0555 is the only executable
file mode IMAGE ``deploy/router/brain_root_policy.py`` ``tree_sha256`` admits (files 0444/0555
only, nothing writable). The vendor's archive mode 0755 stays the archive check inside
``scripts/qualify_agy_artifact.py``; this builder maps that one qualified row to 0555 and
refuses any other layout.

The separately named ``candidate_installed_tree_*`` fields follow IMAGE's ``brain.cli.tree.v1``
contract for the intended read-only installation: bin/0755 and bin/agy0555. They are not an
observation of actual root ownership or an accepted runtime pin. The installer and original
IMAGE policy must measure the real installed tree before any activation.

Identity: ``tar_sha256`` is the SHA256 of the uncompressed USTAR serialisation and is the
encoder-independent identity of the bundle; ``bundle_sha256`` identifies only this gzip file.
The same tar deflates to different bytes under different zlib builds (Phase 7 measured 101014
bytes under zlib-ng and 100989 under classic zlib for one input), so only the tar digest can
be compared across hosts.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import stat
import sys
import tarfile
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

# Direct isolated CLI execution loads only this repository's sibling qualifier.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.qualify_agy_artifact import (
    EXECUTABLE_MODE,
    MAX_ARCHIVE_BYTES,
    QualificationError,
    qualify,
)

BUNDLE_FORMAT: Final = "trader.cli-bundle.v1"
TREE_FORMAT: Final = "trader.cli-tree.v1"
INSTALLED_TREE_FORMAT: Final = "brain.cli.tree.v1"
PROVIDER: Final = "agy_cli"
ARTIFACT_MEMBER: Final = "artifact/cli_linux_arm64.tar.gz"
ARTIFACT_FORMAT: Final = "tar-gz"
MANIFEST_MEMBER: Final = "manifest.json"
QUALIFIED_STATUS: Final = "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
BINARY_PATH: Final = "bin/agy"
# The vendor archive mode the qualifier checks; it is never the installed mode.
ARCHIVE_FILE_MODE: Final = f"{EXECUTABLE_MODE:04o}"
# Installed mode of bin/agy: read-only executable, as IMAGE tree_sha256 admits it.
INSTALLED_FILE_MODE: Final = 0o555
INSTALLED_DIRECTORY_MODE: Final = 0o755


def _snapshot(path: Path) -> bytes:
    try:
        info = path.lstat()
    except OSError as exc:
        raise QualificationError("ARCHIVE_INPUT") from exc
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


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
        + b"\n"
    )


def _inventory(value: object) -> list[dict[str, object]]:
    if type(value) is not list or not value:
        raise QualificationError("TREE_INVENTORY")
    normalized: list[dict[str, object]] = []
    seen: set[str] = set()
    for row in value:
        if type(row) is not dict or set(row) != {"path", "bytes", "mode", "sha256"}:
            raise QualificationError("TREE_ROW")
        path = row["path"]
        size = row["bytes"]
        mode = row["mode"]
        digest = row["sha256"]
        if (
            type(path) is not str
            or not path
            or path.startswith("/")
            or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))
            or type(size) is not int
            or size <= 0
            or type(mode) is not str
            or re.fullmatch(r"0[0-7]{3}", mode) is None
            or type(digest) is not str
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        ):
            raise QualificationError("TREE_ROW")
        if path in seen:
            raise QualificationError("TREE_DUPLICATE_PATH")
        seen.add(path)
        normalized.append({"path": path, "bytes": size, "mode": mode, "sha256": digest})
    normalized.sort(key=lambda row: str(row["path"]))
    return normalized


def tree_sha256(inventory: object) -> str:
    """Return the documented digest of the validated post-unpack file inventory."""
    files = _inventory(inventory)
    return hashlib.sha256(_canonical({"format": TREE_FORMAT, "files": files})).hexdigest()


def _logical_inventory(candidate: object) -> list[dict[str, object]]:
    """Map the qualifier's one archive row (mode 0755) to its installed row (mode 0555)."""
    files = _inventory(candidate)
    if len(files) != 1 or files[0]["path"] != BINARY_PATH or files[0]["mode"] != ARCHIVE_FILE_MODE:
        raise QualificationError("INSTALLED_TREE_LAYOUT")
    return [{**files[0], "mode": f"{INSTALLED_FILE_MODE:04o}"}]


def _installed_inventory(inventory: object) -> list[list[object]]:
    files = _inventory(inventory)
    if (
        len(files) != 1
        or files[0]["path"] != BINARY_PATH
        or files[0]["mode"] != f"{INSTALLED_FILE_MODE:04o}"
    ):
        raise QualificationError("INSTALLED_TREE_LAYOUT")
    file = files[0]
    return [
        ["bin", "dir", INSTALLED_DIRECTORY_MODE, 0, None],
        [BINARY_PATH, "file", INSTALLED_FILE_MODE, file["bytes"], file["sha256"]],
    ]


def installed_tree_sha256(inventory: object) -> str:
    """Derive a candidate for IMAGE's original hash; actual installation stays unqualified."""
    rows = _installed_inventory(inventory)
    content = json.dumps(
        [INSTALLED_TREE_FORMAT, rows], ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    return hashlib.sha256(content).hexdigest()


def _text(report: dict[str, object], name: str) -> str:
    value = report.get(name)
    if type(value) is not str:
        raise QualificationError("QUALIFICATION_FIELD")
    return value


def _manifest(report: dict[str, object]) -> dict[str, object]:
    if (
        report.get("status") != QUALIFIED_STATUS
        or report.get("executed") is not False
        or report.get("installed") is not False
    ):
        raise QualificationError("QUALIFICATION_STATUS")
    archive_bytes = report.get("archive_bytes")
    if type(archive_bytes) is not int or archive_bytes <= 0:
        raise QualificationError("QUALIFICATION_SIZE")
    for name, length in (
        ("archive_sha256", 64),
        ("source_manifest_sha256", 64),
        ("vendor_sha512", 128),
    ):
        source_name = "manifest_sha256" if name == "source_manifest_sha256" else name
        value = _text(report, source_name)
        if re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is None:
            raise QualificationError("QUALIFICATION_HASH")
    inventory = _logical_inventory(report.get("candidate_inventory"))
    return {
        "format": BUNDLE_FORMAT,
        "provider": PROVIDER,
        "version": _text(report, "declared_version"),
        "platform": _text(report, "platform"),
        "source_url": _text(report, "source_url"),
        "source_manifest_sha256": _text(report, "manifest_sha256"),
        "artifact_path": ARTIFACT_MEMBER,
        "artifact_format": ARTIFACT_FORMAT,
        "artifact_bytes": archive_bytes,
        "artifact_sha256": _text(report, "archive_sha256"),
        "vendor_sha512": _text(report, "vendor_sha512"),
        "tree_format": TREE_FORMAT,
        "tree_inventory": inventory,
        "tree_sha256": tree_sha256(inventory),
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_inventory": _installed_inventory(inventory),
        "candidate_installed_tree_sha256": installed_tree_sha256(inventory),
        "installed_tree_measured": False,
        "qualification": QUALIFIED_STATUS,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def _tar_bytes(manifest: dict[str, object], artifact: bytes) -> bytes:
    """Return the canonical uncompressed USTAR serialisation; the bundle identity."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as bundle:
        members = ((ARTIFACT_MEMBER, artifact), (MANIFEST_MEMBER, _canonical(manifest)))
        for name, content in sorted(members):
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.REGTYPE
            entry.size = len(content)
            entry.mode = 0o644
            entry.mtime = 0
            entry.uid = 0
            entry.gid = 0
            entry.uname = ""
            entry.gname = ""
            bundle.addfile(entry, io.BytesIO(content))
    return output.getvalue()


def _gzip(archive: bytes) -> bytes:
    """One gzip member with the fixed header: no name, MTIME 0, level 9 (XFL 2), OS 255."""
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as zipped:
        zipped.write(archive)
    return output.getvalue()


def _bundle_bytes(manifest: dict[str, object], artifact: bytes) -> bytes:
    return _gzip(_tar_bytes(manifest, artifact))


def _write_new(output: Path, content: bytes) -> None:
    created = False
    try:
        with output.open("xb") as stream:
            created = True
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        if created:
            output.unlink()
        raise


def build_bundle(manifest: Path, artifact: Path, output: Path) -> dict[str, object]:
    """Qualify one fixed artifact snapshot and write a new byte-reproducible bundle."""
    content = _snapshot(artifact)
    with tempfile.TemporaryDirectory(prefix="build-cli-bundle-") as directory:
        snapshot = Path(directory) / "input.tar.gz"
        snapshot.write_bytes(content)
        qualified = qualify(manifest, snapshot)
    if (
        qualified.get("archive_bytes") != len(content)
        or qualified.get("archive_sha256") != hashlib.sha256(content).hexdigest()
    ):
        raise QualificationError("SNAPSHOT_MISMATCH")
    bundle_manifest = _manifest(qualified)
    archive = _tar_bytes(bundle_manifest, content)
    bundle = _gzip(archive)
    _write_new(output, bundle)
    return {
        "status": "BUNDLE_BUILT_RUNTIME_OPEN",
        "format": BUNDLE_FORMAT,
        "provider": bundle_manifest["provider"],
        "version": bundle_manifest["version"],
        "bundle_bytes": len(bundle),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "tar_bytes": len(archive),
        "tar_sha256": hashlib.sha256(archive).hexdigest(),
        "tree_sha256": bundle_manifest["tree_sha256"],
        "installed_tree_format": INSTALLED_TREE_FORMAT,
        "candidate_installed_tree_sha256": bundle_manifest["candidate_installed_tree_sha256"],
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
