# ruff: noqa: INP001  (a stand-alone tool of the deploy folder, not part of a package)
"""Fallback archive for RouterOS: the SAME image in the classic docker-archive layout.

``docker save`` of Docker Desktop with the containerd image store writes an OCI layout
(oci-layout, index.json, blobs/sha256/...) plus a Docker manifest.json, with gzip layers.
RouterOS 7.16-7.20 users reported that such archives failed to import, and that an archive
rewritten by ``skopeo copy ... docker-archive:...`` worked. This tool writes the layout that
skopeo writes, offline, with the Python standard library only:

    <diff-id-hex>.tar             one UNCOMPRESSED tar per layer
    <config-hex>.json             the image config, byte for byte
    <legacy-id>/VERSION, json     the legacy entries skopeo also writes, and
    <legacy-id>/layer.tar         a symbolic link to ../<diff-id-hex>.tar
    manifest.json, repositories

Every blob is checked against its sha256 name and every layer against the diff_id of the
config, so the result holds exactly the tested image. Times and owners are fixed, so the same
input always gives the same output (and the same sha256). Nothing is extracted: one layer at a
time goes through a temporary file next to OUT.

usage (from the project root):  python -I deploy/router/to_docker_archive.py IN.tar OUT.tar NAME:TAG
"""

import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import IO, Any, NoReturn

BLOB_RE = re.compile(r"blobs/sha256/([0-9a-f]{64})")
DIGEST_RE = re.compile(r"sha256:([0-9a-f]{64})")
NAME_TAG_RE = re.compile(r"([a-z0-9][a-z0-9._/-]{0,127}):([A-Za-z0-9_][A-Za-z0-9_.-]{0,127})")
GZIP_MAGIC = b"\x1f\x8b"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
CHUNK = 1 << 20
ARGUMENT_COUNT = 3
# Attributes of the image config that skopeo copies into the json of the top legacy layer.
LEGACY_TOP_ATTRIBUTES = (
    "architecture", "config", "container", "container_config", "created", "docker_version", "os",
)  # fmt: skip


class HashingReader:
    """Reads from ``raw`` and keeps the sha256 of every byte read."""

    def __init__(self, raw: IO[bytes]) -> None:
        self._raw = raw
        self.digest = hashlib.sha256()

    def read(self, size: int = -1, /) -> bytes:
        data = self._raw.read(size)
        self.digest.update(data)
        return data

    def seek(self, offset: int, /) -> int:  # gzip only seeks to rewind, which is never done here
        raise io.UnsupportedOperation(f"forward reading only (seek to {offset})")


def fail(message: str) -> NoReturn:
    raise SystemExit(f"to_docker_archive: {message}")


def blob_hex(path: str) -> str:
    match = BLOB_RE.fullmatch(path)
    if match is None:
        fail(f"unexpected blob path in manifest.json: {path!r}")
    return match.group(1)


def open_member(tin: tarfile.TarFile, path: str) -> IO[bytes]:
    member = tin.extractfile(path)
    if member is None:
        fail(f"{path} is not a file in the archive")
    return member


def read_blob(tin: tarfile.TarFile, path: str) -> bytes:
    data = open_member(tin, path).read()
    if hashlib.sha256(data).hexdigest() != blob_hex(path):
        fail(f"{path}: content does not match its sha256 name")
    return data


def copy_layer(tin: tarfile.TarFile, path: str, diff_hex: str, out: IO[bytes]) -> int:
    """Writes the uncompressed layer at ``path`` to ``out``; checks both digests; returns size."""
    member = open_member(tin, path)
    reader = HashingReader(member)
    head = member.peek(4)[:4] if isinstance(member, io.BufferedReader) else b""
    if head.startswith(ZSTD_MAGIC):
        fail(f"{path}: zstd layers are not supported (build with gzip layers)")
    source: Any = gzip.GzipFile(fileobj=reader) if head.startswith(GZIP_MAGIC) else reader
    diff = hashlib.sha256()
    size = 0
    while chunk := source.read(CHUNK):
        diff.update(chunk)
        out.write(chunk)
        size += len(chunk)
    while reader.read(CHUNK):  # anything after the gzip stream still counts for the blob digest
        pass
    if reader.digest.hexdigest() != blob_hex(path):
        fail(f"{path}: content does not match its sha256 name")
    if diff.hexdigest() != diff_hex:
        fail(f"{path}: uncompressed sha256 {diff.hexdigest()} is not the diff_id {diff_hex}")
    return size


def add_bytes(tout: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    tout.addfile(info, io.BytesIO(data))


def add_legacy_layers(tout: tarfile.TarFile, config: dict[str, Any], diff_hexes: list[str]) -> str:
    """Writes the legacy <id>/ entries as skopeo does; returns the id of the top layer."""
    chain = ""
    parent = ""
    for index, diff_hex in enumerate(diff_hexes):
        digest = f"sha256:{diff_hex}"
        chain = digest if not chain else "sha256:" + sha256_text(f"{chain} {digest}")
        layer: dict[str, Any] = {"parent": parent} if parent else {}
        if index == len(diff_hexes) - 1:
            layer.update({name: config.get(name) for name in LEGACY_TOP_ATTRIBUTES})
        layer["layer_id"] = chain
        legacy_id = sha256_text(canonical_json(layer))
        del layer["layer_id"]
        layer["id"] = legacy_id
        add_bytes(tout, f"{legacy_id}/VERSION", b"1.0")
        link = tarfile.TarInfo(f"{legacy_id}/layer.tar")
        link.type = tarfile.SYMTYPE
        link.linkname = f"../{diff_hex}.tar"
        tout.addfile(link)
        add_bytes(tout, f"{legacy_id}/json", canonical_json(layer).encode())
        parent = legacy_id
    return parent


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def convert(src: Path, dst: Path, name_tag: str) -> None:
    match = NAME_TAG_RE.fullmatch(name_tag)
    if match is None:
        fail(f"NAME:TAG {name_tag!r} is not like trader-vps:0.1.1")
    name, tag = match.group(1), match.group(2)
    partial = dst.with_name(dst.name + ".partial")
    with tarfile.open(src, "r:") as tin:
        manifest = json.loads(open_member(tin, "manifest.json").read())
        if not isinstance(manifest, list) or len(manifest) != 1:
            fail("manifest.json must describe exactly one image")
        entry = manifest[0]
        config_bytes = read_blob(tin, entry["Config"])
        config = json.loads(config_bytes)
        diff_ids = config["rootfs"]["diff_ids"]
        if len(diff_ids) != len(entry["Layers"]):
            fail("the number of layers differs from the diff_ids of the config")
        diff_hexes = []
        for diff_id in diff_ids:
            digest = DIGEST_RE.fullmatch(diff_id)
            if digest is None:
                fail(f"unexpected diff_id {diff_id!r}")
            diff_hexes.append(digest.group(1))
        with tarfile.open(partial, "w:", format=tarfile.USTAR_FORMAT) as tout:
            for path, diff_hex in zip(entry["Layers"], diff_hexes, strict=True):
                with tempfile.TemporaryFile(dir=dst.parent) as tmp:
                    size = copy_layer(tin, path, diff_hex, tmp)
                    info = tarfile.TarInfo(f"{diff_hex}.tar")
                    info.size = size
                    info.mode = 0o644
                    tmp.seek(0)
                    tout.addfile(info, tmp)
                sys.stdout.write(f"layer {diff_hex[:12]} ok, {size} bytes uncompressed\n")
            config_hex = hashlib.sha256(config_bytes).hexdigest()
            add_bytes(tout, f"{config_hex}.json", config_bytes)
            top = add_legacy_layers(tout, config, diff_hexes)
            layers = [f"{diff_hex}.tar" for diff_hex in diff_hexes]
            item = {"Config": f"{config_hex}.json", "RepoTags": [name_tag], "Layers": layers}
            add_bytes(tout, "manifest.json", json.dumps([item]).encode())
            add_bytes(tout, "repositories", json.dumps({name: {tag: top}}).encode())
    partial.replace(dst)
    sys.stdout.write(
        f"wrote {dst}: {config['os']}/{config['architecture']}, {len(layers)} layers, "
        f"config sha256:{config_hex}\n"
    )


if __name__ == "__main__":
    if len(sys.argv) != ARGUMENT_COUNT + 1:
        raise SystemExit(__doc__)
    convert(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
