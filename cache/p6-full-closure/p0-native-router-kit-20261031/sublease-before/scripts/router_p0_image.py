"""Build an isolated TEST-ONLY ARM P0 image from the retained 0.1.2 OCI archive.

No Docker, download, ARM execution or credential-file inspection. The reviewed
base's compressed layers remain byte-exact; only a Python probe layer is added.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parent.parent
BASE: Final = ROOT / ".cache/router/trader-vps-0.1.2-arm64.tar"
OUT: Final = ROOT / ".cache/router/trader-p0-0.1.0-arm64.tar"
PROBE: Final = ROOT / "deploy/router/p0_probe.py"
BASE_MANIFEST: Final = "sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643"
TAG: Final = "trader-p0:0.1.0"
CONFIG_TYPE: Final = "application/vnd.oci.image.config.v1+json"
LAYER_TYPE: Final = "application/vnd.oci.image.layer.v1.tar+gzip"
MANIFEST_TYPE: Final = "application/vnd.oci.image.manifest.v1+json"


class ImageError(ValueError):
    """An unreviewed base, modified blob or unexpected OCI structure."""


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def compact(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def blob_name(value: str) -> str:
    if not value.startswith("sha256:") or len(value) != 71:
        raise ImageError("BLOB_DIGEST")
    if any(c not in "0123456789abcdef" for c in value[7:]):
        raise ImageError("BLOB_DIGEST")
    return "blobs/sha256/" + value[7:]


def _read(archive: tarfile.TarFile, name: str, *, limit: int = 1 << 20) -> bytes:
    member = archive.getmember(name)
    if not member.isfile() or not 0 <= member.size <= limit:
        raise ImageError("SMALL_OCI_MEMBER_REQUIRED")
    stream = archive.extractfile(member)
    if stream is None:
        raise ImageError("MISSING_MEMBER")
    return stream.read()


def _blob(archive: tarfile.TarFile, value: str) -> bytes:
    raw = _read(archive, blob_name(value))
    if digest(raw) != value:
        raise ImageError("BLOB_CHANGED")
    return raw


def _member(
    name: str, size: int = 0, *, directory: bool = False, mode: int = 0o644
) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE if directory else tarfile.REGTYPE
    info.mode = mode
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = "root"
    info.size = size
    return info


def probe_layer(source: bytes) -> tuple[bytes, str]:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name in (
            "usr",
            "usr/local",
            "usr/local/lib",
            "usr/local/lib/trader-p0",
            "run",
            "run/p0",
        ):
            archive.addfile(_member(name, directory=True, mode=0o755))
        archive.addfile(
            _member("usr/local/lib/trader-p0/p0_probe.py", len(source), mode=0o444),
            io.BytesIO(source),
        )
    return gzip.compress(raw.getvalue(), mtime=0), digest(raw.getvalue())


def _build(base: Path, source: bytes, out: Path, *, expected_manifest: str) -> dict[str, object]:
    if out.exists():
        raise ImageError("OUTPUT_ALREADY_EXISTS")
    layer, diff_id = probe_layer(source)
    layer_digest = digest(layer)
    with tarfile.open(base, "r") as original:
        index = json.loads(_read(original, "index.json"))
        if (
            len(index.get("manifests", [])) != 1
            or index["manifests"][0].get("digest") != expected_manifest
        ):
            raise ImageError("UNREVIEWED_BASE")
        manifest = json.loads(_blob(original, expected_manifest))
        config = json.loads(_blob(original, manifest["config"]["digest"]))
        if (config.get("os"), config.get("architecture")) != ("linux", "arm64"):
            raise ImageError("ARM64_LINUX_BASE_REQUIRED")
        layers = manifest["layers"]
        diff_ids = config["rootfs"]["diff_ids"]
        if not layers or len(layers) != len(diff_ids):
            raise ImageError("BASE_LAYER_COUNT")
        new_config = copy.deepcopy(config)
        new_config["config"] = {
            "User": "0:0",
            "Env": [
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "LANG=C.UTF-8",
                "PYTHONDONTWRITEBYTECODE=1",
            ],
            "Entrypoint": [
                "/usr/local/bin/python3",
                "-I",
                "-B",
                "/usr/local/lib/trader-p0/p0_probe.py",
            ],
            "Cmd": ["server"],
            "WorkingDir": "/",
            "StopSignal": "SIGTERM",
            "Labels": {
                "trader.test-only": "P0",
                "trader.p0.source-sha256": hashlib.sha256(source).hexdigest(),
            },
        }
        new_config["created"] = "2026-10-31T00:00:00Z"
        new_config["rootfs"] = {"type": "layers", "diff_ids": [*diff_ids, diff_id]}
        new_config["history"] = [
            *config.get("history", []),
            {
                "created": new_config["created"],
                "created_by": "TEST-ONLY P0: copy probe, no ARM code executed",
            },
        ]
        config_raw = compact(new_config)
        config_digest = digest(config_raw)
        new_manifest = {
            **manifest,
            "config": {"mediaType": CONFIG_TYPE, "digest": config_digest, "size": len(config_raw)},
            "layers": [
                *layers,
                {"mediaType": LAYER_TYPE, "digest": layer_digest, "size": len(layer)},
            ],
        }
        manifest_raw = compact(new_manifest)
        manifest_digest = digest(manifest_raw)
        additions = {
            blob_name(layer_digest): layer,
            blob_name(config_digest): config_raw,
            blob_name(manifest_digest): manifest_raw,
        }
        new_index = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                {
                    "mediaType": MANIFEST_TYPE,
                    "digest": manifest_digest,
                    "size": len(manifest_raw),
                    "annotations": {"org.opencontainers.image.ref.name": TAG},
                    "platform": {"os": "linux", "architecture": "arm64"},
                }
            ],
        }
        outer = {
            "index.json": compact(new_index),
            "oci-layout": b'{"imageLayoutVersion":"1.0.0"}',
            "manifest.json": compact(
                [
                    {
                        "Config": blob_name(config_digest),
                        "RepoTags": [TAG],
                        "Layers": [
                            *(blob_name(row["digest"]) for row in layers),
                            blob_name(layer_digest),
                        ],
                    }
                ]
            ),
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with (
            out.open("xb") as destination,
            tarfile.open(fileobj=destination, mode="w", format=tarfile.PAX_FORMAT) as archive,
        ):
            for name in ("blobs", "blobs/sha256"):
                archive.addfile(_member(name, directory=True, mode=0o755))
            for row in layers:
                if row.get("mediaType") != LAYER_TYPE:
                    raise ImageError("BASE_LAYER_MEDIA_TYPE")
                name = blob_name(row["digest"])
                member = original.getmember(name)
                stream = original.extractfile(member)
                if stream is None or not member.isfile() or member.size != row["size"]:
                    raise ImageError("BASE_LAYER_MEMBER")
                raw = stream.read()
                if digest(raw) != row["digest"]:
                    raise ImageError("BASE_LAYER_CHANGED")
                archive.addfile(_member(name, len(raw), mode=0o444), io.BytesIO(raw))
            for name, raw in sorted({**additions, **outer}.items()):
                archive.addfile(
                    _member(name, len(raw), mode=0o444 if name.startswith("blobs/") else 0o644),
                    io.BytesIO(raw),
                )
    return {
        "test_only": True,
        "tag": TAG,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "manifest": manifest_digest,
        "config": config_digest,
        "layer": layer_digest,
        "file_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "bytes": out.stat().st_size,
        "ARM_code_executed": False,
    }


def build(base: Path = BASE, out: Path = OUT) -> dict[str, object]:
    return _build(base, PROBE.read_bytes(), out, expected_manifest=BASE_MANIFEST)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(build(args.base, args.out), sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
