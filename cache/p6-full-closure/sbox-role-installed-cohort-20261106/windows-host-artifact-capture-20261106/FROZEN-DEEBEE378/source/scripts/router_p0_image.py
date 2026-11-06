"""Build a TEST-ONLY ARM P0 OCI archive without Docker/downloads/ARM execution.

Only outer OCI JSON and hash-verified compressed blobs are read. No base layer
is decompressed or member extracted: credential/root filesystem members are
never inspected. New configuration/history are fixed, not inherited metadata.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import stat
import sys
import tarfile
from pathlib import Path
from typing import BinaryIO, Final, Never, cast

ROOT: Final = Path(__file__).resolve().parent.parent
BASE: Final = ROOT / ".cache/router/trader-vps-0.1.2-arm64.tar"
OUT: Final = ROOT / ".cache/router/trader-p0-0.1.1-arm64.tar"
PROBE: Final = ROOT / "deploy/router/p0_probe.py"
BASE_MANIFEST: Final = "sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643"
BASE_BYTES: Final = 152_993_280
MAX_METADATA: Final = 1 << 20
DIGEST_LENGTH: Final = 71
DIGEST_PREFIX: Final = "sha256:"
TAG: Final = "trader-p0:0.1.1"
CONFIG_TYPE: Final = "application/vnd.oci.image.config.v1+json"
LAYER_TYPE: Final = "application/vnd.oci.image.layer.v1.tar+gzip"
MANIFEST_TYPE: Final = "application/vnd.oci.image.manifest.v1+json"
SCHEMA_VERSION: Final = 2
INDEX_TYPE: Final = "application/vnd.oci.image.index.v1+json"


class ImageError(ValueError):
    """Unreviewed, ambiguous, malformed or changed source; never a usable artifact."""


def digest(raw: bytes) -> str:
    return DIGEST_PREFIX + hashlib.sha256(raw).hexdigest()


def compact(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def blob_name(value: str) -> str:
    if type(value) is not str or not value.startswith(DIGEST_PREFIX) or len(value) != DIGEST_LENGTH:
        raise ImageError("BLOB_DIGEST")
    if any(c not in "0123456789abcdef" for c in value[len(DIGEST_PREFIX) :]):
        raise ImageError("BLOB_DIGEST")
    return "blobs/sha256/" + value[len(DIGEST_PREFIX) :]


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ImageError("DUPLICATE_JSON")
        result[name] = value
    return result


def _constant(_value: str) -> Never:
    raise ImageError("NONFINITE_JSON")


def _json(raw: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ImageError("INVALID_OCI_JSON") from None
    if type(value) is not dict:
        raise ImageError("OCI_OBJECT_REQUIRED")
    return cast("dict[str, object]", value)


def _read(archive: tarfile.TarFile, name: str, *, limit: int = MAX_METADATA) -> bytes:
    try:
        member = archive.getmember(name)
    except KeyError:
        raise ImageError("MISSING_MEMBER") from None
    if not member.isfile() or not 0 <= member.size <= limit:
        raise ImageError("SMALL_OCI_MEMBER_REQUIRED")
    stream = archive.extractfile(member)
    if stream is None:
        raise ImageError("MISSING_MEMBER")
    with stream:
        raw = stream.read(limit + 1)
    if len(raw) != member.size:
        raise ImageError("OCI_MEMBER_SIZE")
    return raw


def _blob(archive: tarfile.TarFile, value: str, size: int) -> bytes:
    raw = _read(archive, blob_name(value), limit=BASE_BYTES)
    if len(raw) != size or digest(raw) != value:
        raise ImageError("BLOB_CHANGED")
    return raw


def _descriptor(value: object, media: str) -> tuple[str, int]:
    if type(value) is not dict or set(value) != {"mediaType", "digest", "size"}:
        raise ImageError("OCI_DESCRIPTOR")
    if value["mediaType"] != media or type(value["digest"]) is not str:
        raise ImageError("OCI_DESCRIPTOR")
    size = value["size"]
    if type(size) is not int or not 0 < size <= BASE_BYTES:
        raise ImageError("OCI_DESCRIPTOR_SIZE")
    reference = value["digest"]
    blob_name(reference)
    return reference, size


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
    if type(source) is not bytes or not 0 < len(source) <= MAX_METADATA:
        raise ImageError("PROBE_SIZE")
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


def _stamp(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _same_entry(named: os.stat_result, opened: os.stat_result) -> bool:
    # Windows path/handle APIs expose different ctime meanings. Each complete
    # timestamp is still checked within its own API domain before and after IO.
    return _stamp(named)[:-1] == _stamp(opened)[:-1]


def _input(path: Path, limit: int) -> tuple[BinaryIO, tuple[os.stat_result, os.stat_result]]:
    named = path.lstat()
    if not stat.S_ISREG(named.st_mode) or named.st_nlink != 1 or not 0 < named.st_size <= limit:
        raise ImageError("INPUT_FILE")
    stream = path.open("rb")
    opened = os.fstat(stream.fileno())
    if not _same_entry(named, opened):
        stream.close()
        raise ImageError("INPUT_CHANGED")
    return stream, (named, opened)


def _check_input(
    path: Path, stream: BinaryIO, before: tuple[os.stat_result, os.stat_result]
) -> None:
    named, opened = before
    if _stamp(os.fstat(stream.fileno())) != _stamp(opened) or _stamp(path.lstat()) != _stamp(named):
        raise ImageError("INPUT_CHANGED")


def _manifest(original: tarfile.TarFile, expected_manifest: str) -> dict[str, object]:
    layout = _json(_read(original, "oci-layout"))
    if layout != {"imageLayoutVersion": "1.0.0"}:
        raise ImageError("OCI_LAYOUT")
    names = [entry.name for entry in original.getmembers()]
    if len(names) != len(set(names)):
        raise ImageError("DUPLICATE_OCI_MEMBER")
    index = _json(_read(original, "index.json"))
    if (
        type(index.get("schemaVersion")) is not int
        or index["schemaVersion"] != SCHEMA_VERSION
        or index.get("mediaType", INDEX_TYPE) != INDEX_TYPE
    ):
        raise ImageError("OCI_INDEX")
    entries = index.get("manifests")
    if type(entries) is not list or len(entries) != 1 or type(entries[0]) is not dict:
        raise ImageError("UNREVIEWED_BASE")
    entry = entries[0]
    if entry.get("digest") != expected_manifest:
        raise ImageError("UNREVIEWED_BASE")
    descriptor = {name: entry.get(name) for name in ("mediaType", "digest", "size")}
    reference, size = _descriptor(descriptor, MANIFEST_TYPE)
    if size > MAX_METADATA:
        raise ImageError("SMALL_OCI_MEMBER_REQUIRED")
    platform = entry.get("platform")
    if platform is not None and (
        type(platform) is not dict
        or (platform.get("os"), platform.get("architecture")) != ("linux", "arm64")
    ):
        raise ImageError("OCI_PLATFORM")
    manifest = _json(_blob(original, reference, size))
    if (
        type(manifest.get("schemaVersion")) is not int
        or manifest["schemaVersion"] != SCHEMA_VERSION
        or manifest.get("mediaType") != MANIFEST_TYPE
    ):
        raise ImageError("OCI_MANIFEST")
    return manifest


def _base(
    original: tarfile.TarFile, expected_manifest: str
) -> tuple[list[dict[str, object]], list[str], dict[str, bytes]]:
    manifest = _manifest(original, expected_manifest)
    config_ref, config_size = _descriptor(manifest.get("config"), CONFIG_TYPE)
    if config_size > MAX_METADATA:
        raise ImageError("SMALL_OCI_MEMBER_REQUIRED")
    config = _json(_blob(original, config_ref, config_size))
    if (config.get("os"), config.get("architecture")) != ("linux", "arm64"):
        raise ImageError("ARM64_LINUX_BASE_REQUIRED")
    rootfs = config.get("rootfs")
    layers = manifest.get("layers")
    if type(rootfs) is not dict or rootfs.get("type") != "layers" or type(layers) is not list:
        raise ImageError("BASE_LAYER_COUNT")
    diff_ids = rootfs.get("diff_ids")
    if type(diff_ids) is not list or not layers or len(layers) != len(diff_ids):
        raise ImageError("BASE_LAYER_COUNT")
    checked_diff: list[str] = []
    for value in diff_ids:
        if type(value) is not str:
            raise ImageError("BLOB_DIGEST")
        blob_name(value)
        checked_diff.append(value)
    checked_layers: list[dict[str, object]] = []
    blobs: dict[str, bytes] = {}
    total = 0
    for row in layers:
        reference, size = _descriptor(row, LAYER_TYPE)
        total += size
        if total > BASE_BYTES or blob_name(reference) in blobs:
            raise ImageError("BASE_LAYER_COUNT")
        blobs[blob_name(reference)] = _blob(original, reference, size)
        checked_layers.append({"mediaType": LAYER_TYPE, "digest": reference, "size": size})
    return checked_layers, checked_diff, blobs


def _output_digest(path: Path, destination: BinaryIO) -> tuple[str, int]:
    after_write = os.fstat(destination.fileno())
    if not stat.S_ISREG(after_write.st_mode) or after_write.st_nlink != 1:
        raise ImageError("OUTPUT_CHANGED")
    named = path.lstat()
    if not _same_entry(named, after_write):
        raise ImageError("OUTPUT_CHANGED")
    destination.seek(0)
    artifact = hashlib.sha256()
    for chunk in iter(lambda: destination.read(MAX_METADATA), b""):
        artifact.update(chunk)
    if _stamp(os.fstat(destination.fileno())) != _stamp(after_write) or _stamp(
        path.lstat()
    ) != _stamp(named):
        raise ImageError("OUTPUT_CHANGED")
    return artifact.hexdigest(), after_write.st_size


def _build(base: Path, source: bytes, out: Path, *, expected_manifest: str) -> dict[str, object]:
    blob_name(expected_manifest)
    if out.exists() or out.is_symlink():
        raise ImageError("OUTPUT_ALREADY_EXISTS")
    layer, diff_id = probe_layer(source)
    layer_digest = digest(layer)
    base_stream, before = _input(base, BASE_BYTES)
    with base_stream:
        try:
            with tarfile.open(fileobj=base_stream, mode="r:") as original:
                layers, diff_ids, blobs = _base(original, expected_manifest)
        except tarfile.TarError:
            raise ImageError("INVALID_OCI_ARCHIVE") from None
        _check_input(base, base_stream, before)
        created = "2026-10-31T00:00:00Z"
        config = {
            "architecture": "arm64",
            "os": "linux",
            "created": created,
            "config": {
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
            },
            "rootfs": {"type": "layers", "diff_ids": [*diff_ids, diff_id]},
            "history": [
                {"created": created, "created_by": "TEST-ONLY P0: copy probe, no ARM code executed"}
            ],
        }
        config_raw = compact(config)
        config_digest = digest(config_raw)
        manifest = {
            "schemaVersion": 2,
            "mediaType": MANIFEST_TYPE,
            "config": {"mediaType": CONFIG_TYPE, "digest": config_digest, "size": len(config_raw)},
            "layers": [
                *layers,
                {"mediaType": LAYER_TYPE, "digest": layer_digest, "size": len(layer)},
            ],
        }
        manifest_raw = compact(manifest)
        manifest_digest = digest(manifest_raw)
        outer = {
            "index.json": compact(
                {
                    "schemaVersion": 2,
                    "mediaType": INDEX_TYPE,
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
            ),
            "oci-layout": b'{"imageLayoutVersion":"1.0.0"}',
            "manifest.json": compact(
                [
                    {
                        "Config": blob_name(config_digest),
                        "RepoTags": [TAG],
                        "Layers": [
                            *(blob_name(cast("str", row["digest"])) for row in layers),
                            blob_name(layer_digest),
                        ],
                    }
                ]
            ),
        }
        content = {
            **blobs,
            blob_name(layer_digest): layer,
            blob_name(config_digest): config_raw,
            blob_name(manifest_digest): manifest_raw,
            **outer,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x+b") as destination:
            owned = os.fstat(destination.fileno())
            try:
                with tarfile.open(
                    fileobj=destination, mode="w", format=tarfile.PAX_FORMAT
                ) as archive:
                    for name in ("blobs", "blobs/sha256"):
                        archive.addfile(_member(name, directory=True, mode=0o755))
                    for name, raw in sorted(content.items()):
                        archive.addfile(
                            _member(
                                name, len(raw), mode=0o444 if name.startswith("blobs/") else 0o644
                            ),
                            io.BytesIO(raw),
                        )
                destination.flush()
                os.fsync(destination.fileno())
                _check_input(base, base_stream, before)
                artifact_hash, artifact_size = _output_digest(out, destination)
            except BaseException:
                # Delete only this newly created inode on failure; never a replacement/foreign file.
                current = out.lstat()
                if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
                    # Windows requires closing our own descriptor before removing the artifact.
                    destination.close()
                    out.unlink()
                raise
    return {
        "test_only": True,
        "tag": TAG,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "manifest": manifest_digest,
        "config": config_digest,
        "layer": layer_digest,
        "file_sha256": artifact_hash,
        "bytes": artifact_size,
        "ARM_code_executed": False,
    }


def build(base: Path = BASE, out: Path = OUT) -> dict[str, object]:
    stream, before = _input(PROBE, MAX_METADATA)
    with stream:
        source = stream.read(MAX_METADATA + 1)
        _check_input(PROBE, stream, before)
    return _build(base, source, out, expected_manifest=BASE_MANIFEST)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    sys.stdout.write(json.dumps(build(args.base, args.out), sort_keys=True, allow_nan=False) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
