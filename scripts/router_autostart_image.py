"""Derive the production recorder autostart image from pinned trader-vps 0.1.2.

Only /usr/local/sbin/trader-vps-entrypoint changes. The existing OCI verifier
checks every base layer and diff_id; no ARM code runs during this build. The
newer repository entrypoint is deliberately not used as this image's base.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

ROOT = Path(__file__).resolve().parent.parent
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import router_test_image as image  # noqa: E402 -- Fixed isolated script bootstrap.

if TYPE_CHECKING:
    from collections.abc import Mapping

BASE_TAR = ROOT / ".cache/router/trader-vps-0.1.2-arm64.tar"
OUT_TAR = ROOT / ".cache/router/trader-vps-0.1.2-autostart.1-arm64.tar"
HOOK = ROOT / "deploy/router/autostart-services.sh"
ENTRYPOINT = "usr/local/sbin/trader-vps-entrypoint"
BASE_MANIFEST = image.BASE_MANIFEST
BASE_ENTRYPOINT_SHA256 = "c1815f73b675632776d717acc49def1beb8b5741077ed2ad005189a3d52d8df9"
VERSION = "0.1.2-autostart.1"
REPO_TAG = f"trader-vps:{VERSION}"
ANCHOR = b"SSHD_PID=$!\n"
EXECUTABLE_MODE = 0o755


def entrypoint_from_base(source: tarfile.TarFile, base: image.Base) -> image.Entry:
    """Read one effective image file after read_base verified all blob contents."""
    found = None
    parent = ENTRYPOINT.rpartition("/")[0]
    removed = f"{parent}/.wh.{ENTRYPOINT.rpartition('/')[2]}"
    opaque = f"{parent}/.wh..wh..opq"
    for layer in base.layers:
        packed = image._open_member(source, image.blob_path(layer["digest"]))  # noqa: SLF001 -- Reuse the shared verified OCI reader.
        with gzip.GzipFile(fileobj=packed) as raw, tarfile.open(fileobj=raw, mode="r|") as entries:
            for entry in entries:
                name = image._normal(entry.name)  # noqa: SLF001 -- Same canonical image path grammar.
                if name in {removed, opaque}:
                    found = None
                if name != ENTRYPOINT:
                    continue
                if (
                    not entry.isreg()
                    or entry.uid != 0
                    or entry.gid != 0
                    or entry.mode != EXECUTABLE_MODE
                ):
                    image.fail("the base entrypoint must be a root-owned regular executable")
                content = entries.extractfile(entry)
                if content is None:
                    image.fail("the base entrypoint has no content")
                found = image.Entry(entry, content.read())
    if found is None:
        image.fail("the base entrypoint is absent")
    return found


def with_autostart(original: bytes, hook: bytes, *, expected_sha256: str) -> bytes:
    """Insert only the reviewed hook after the original sshd child is created."""
    if hashlib.sha256(original).hexdigest() != expected_sha256:
        image.fail("the base entrypoint differs from the pinned production file")
    if original.count(ANCHOR) != 1:
        image.fail("the base entrypoint must have exactly one sshd startup anchor")
    if not hook or b"\r" in hook or not hook.endswith(b"\n"):
        image.fail("the autostart hook must be nonempty LF text with a final newline")
    hook.decode("utf-8", errors="strict")
    return original.replace(ANCHOR, ANCHOR + b"\n" + hook + b"\n", 1)


def overlay_layer(entry: image.Entry, content: bytes, epoch: int) -> bytes:
    """One file, with the base's owner/mode; no account, SSH, mount or package change."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as output:
        member = tarfile.TarInfo(ENTRYPOINT)
        member.uid, member.gid, member.mode = entry.info.uid, entry.info.gid, entry.info.mode
        member.mtime, member.size = epoch, len(content)
        output.addfile(member, io.BytesIO(content))
    return raw.getvalue()


def derived_config(base: Mapping[str, Any], diff_id: str) -> dict[str, Any]:
    """Preserve the full runtime config, adding only image provenance and one layer."""
    result: dict[str, Any] = json.loads(image.compact_json(base))
    result["rootfs"]["diff_ids"].append(diff_id)
    labels = result.setdefault("config", {}).setdefault("Labels", {})
    labels["org.opencontainers.image.version"] = VERSION
    labels["org.opencontainers.image.description"] = (
        "Pinned trader-vps 0.1.2; recorder/history start as trader after sshd"
    )
    result.setdefault("history", []).append(
        {
            "created": base.get("created"),
            "created_by": "scripts/router_autostart_image.py: entrypoint-only autostart",
        }
    )
    return result


def publish_layout(
    source: tarfile.TarFile,
    out: Path,
    base: image.Base,
    blobs: Mapping[str, bytes],
    documents: Mapping[str, bytes],
) -> None:
    """Own one exclusive temporary file and atomically publish without replacement."""
    owned_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w+b", prefix=out.name + ".partial-", dir=out.parent, delete=False
        ) as owned:
            owned_path = Path(owned.name)
            image._write_layout(  # noqa: SLF001 -- Shared writer re-verifies every copied base layer.
                source, owned_path, base, blobs, documents, fileobj=owned
            )
            owned.flush()
            os.fsync(owned.fileno())
        # Same-filesystem atomic create-if-absent preserves any late final file or
        # symlink. Cleanup happens after closing our handle, also on Windows.
        os.link(owned_path, out)
    finally:
        if owned_path is not None:
            owned_path.unlink(missing_ok=True)


def build(
    base_tar: Path,
    out: Path,
    *,
    hook: bytes | None = None,
    manifest_digest: str = BASE_MANIFEST,
    entrypoint_sha256: str = BASE_ENTRYPOINT_SHA256,
) -> image.Built:
    """Write an OCI archive through our own partial path; never execute target code."""
    partial = out.with_name(out.name + ".partial")
    if os.path.lexists(out) or os.path.lexists(partial):
        image.fail("the output or partial file already exists; preserve it before rebuilding")
    hook_bytes = HOOK.read_bytes() if hook is None else hook
    with tarfile.open(base_tar, mode="r:") as source:
        base = image.read_base(source, manifest_digest)
        original = entrypoint_from_base(source, base)
        content = with_autostart(original.data, hook_bytes, expected_sha256=entrypoint_sha256)
        epoch = image._epoch(base.config.get("created"))  # noqa: SLF001 -- Same deterministic OCI timestamp conversion.
        uncompressed = overlay_layer(original, content, epoch)
        layer = gzip.compress(uncompressed, compresslevel=image.GZIP_LEVEL, mtime=0)
        diff_id, layer_digest = image.sha256_digest(uncompressed), image.sha256_digest(layer)
        config = image.compact_json(derived_config(base.config, diff_id))
        config_digest = image.sha256_digest(config)
        manifest = json.loads(image.compact_json(base.manifest))
        manifest["config"] = {
            "mediaType": image.CONFIG_TYPE,
            "digest": config_digest,
            "size": len(config),
        }
        manifest["layers"].append(
            {"mediaType": image.LAYER_TYPE, "digest": layer_digest, "size": len(layer)}
        )
        manifest_bytes = image.compact_json(manifest)
        digest = image.sha256_digest(manifest_bytes)
        index = {
            "schemaVersion": 2,
            "mediaType": image.INDEX_TYPE,
            "manifests": [
                {
                    "mediaType": image.MANIFEST_TYPE,
                    "digest": digest,
                    "size": len(manifest_bytes),
                    "annotations": {
                        "io.containerd.image.name": f"docker.io/library/{REPO_TAG}",
                        "org.opencontainers.image.ref.name": VERSION,
                    },
                }
            ],
        }
        docker = [
            {
                "Config": image.blob_path(config_digest),
                "RepoTags": [REPO_TAG],
                "Layers": [image.blob_path(row["digest"]) for row in manifest["layers"]],
            }
        ]
        blobs = {layer_digest: layer, config_digest: config, digest: manifest_bytes}
        documents = {
            "index.json": image.compact_json(index),
            "manifest.json": image.compact_json(docker),
            image.OCI_LAYOUT: base.oci_layout,
        }
        publish_layout(source, out, base, blobs, documents)
    hasher = hashlib.sha256()
    with out.open("rb") as built:
        while chunk := built.read(image.CHUNK):
            hasher.update(chunk)
    return image.Built(
        out, out.stat().st_size, hasher.hexdigest(), digest, config_digest, layer_digest, diff_id
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE_TAR)
    parser.add_argument("--out", type=Path, default=OUT_TAR)
    args = parser.parse_args(argv)
    try:
        result = build(args.base, args.out)
    except (OSError, image.ImageError, UnicodeError) as error:
        parser.exit(1, f"autostart image: {error}\n")
    print(
        json.dumps(
            {
                "path": image.shown(result.path),
                "size": result.size,
                "sha256": result.sha256,
                "manifest": result.manifest,
                "base_manifest": BASE_MANIFEST,
                "changed_path": ENTRYPOINT,
                "arm64_executed": False,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
