"""TEST-ONLY image ``trader-test`` 0.1.3 of the router's throwaway test container, not trader-vps.

User decision of 2026-10-31: the test container ``trader-test`` gets root for the test UID helper
(scripts/linux_uid_peer_fixture.py), so that every test, the UID-peer tests included, runs natively
on the router: scripts/linux_gate.py (``router-pytest``, ``router-gate``) logs in there as root and
runs each leg under that root broker, the tests themselves as uid 1000 without any group. This
writes that image from the product image trader-vps 0.1.2 (deploy/router) WITHOUT running any arm64
code and without Docker: it reads the OCI layout ``docker save`` wrote and puts ONE layer of files
on top of the eight layers of 0.1.2:

* ``etc/shadow``: root's password field ``!*`` (locked: sshd without PAM refuses every login of a
  locked account, a key login included) becomes ``*`` (no password ever matches); every other byte
  of the file stays as it is.
* ``etc/ssh/sshd_config``: deploy/router-test/sshd_config (root by key only, with the one key the
  entrypoint writes for trader from AUTHORIZED_KEY; the session environment per user).
* ``scratch/``: a root-owned directory for the broker's control socket
  (``/scratch/si5-uid-fixture``, the path the UID-peer tests know); uid 1000 cannot write there.

Everything else (the packages, the entrypoint, the accounts, the volumes) is that of 0.1.2, whose
files in deploy/router stay as they are. The base must be exactly the reviewed 0.1.2 image
(``BASE_MANIFEST``); every blob is checked against its sha256 name, every layer against its diff_id,
and the base's sshd_config against deploy/router-test/sshd_config.trader-vps-0.1.2: the bytes of
deploy/router/sshd_config as built into 0.1.2 (f3d76a210), because deploy/router now holds the L9
0.2.x source, which trader-test 0.1.3 does not carry. Times, owners and the gzip header are
fixed, so the same input always gives the same file (and the same sha256). The layers of the base
are copied as they are (never recompressed); one layer at a time is streamed.

usage (from the project root):

    python -I scripts/router_test_image.py [--base BASE.tar] [--out OUT.tar]
"""

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any, Final, NoReturn, cast

ROOT: Final = Path(__file__).resolve().parent.parent
BASE_TAR: Final = ROOT / ".cache" / "router" / "trader-vps-0.1.2-arm64.tar"
OUT_TAR: Final = ROOT / ".cache" / "router" / "trader-test-0.1.3-arm64.tar"
# The sshd_config built into 0.1.2 (deploy/router/sshd_config at f3d76a210, blob e8fba51b5).
PRODUCT_SSHD_CONFIG: Final = ROOT / "deploy" / "router-test" / "sshd_config.trader-vps-0.1.2"
TEST_SSHD_CONFIG: Final = ROOT / "deploy" / "router-test" / "sshd_config"
# The reviewed product image 0.1.2 (deploy/router/README.md, build of 2026-10-15): its manifest.
BASE_MANIFEST: Final = "sha256:72847991816eeef918f2da1360c1bb30bb663494309b28db8d0f0415c5a9c643"
NAME: Final = "trader-test"
VERSION: Final = "0.1.3"
REPO_TAG: Final = f"{NAME}:{VERSION}"
DESCRIPTION: Final = (
    "TEST-ONLY: trader-vps 0.1.2 plus root login by key for the router test runs "
    "(the test container trader-test, never trader-vps)"
)
HISTORY: Final = (
    "scripts/router_test_image.py: etc/shadow (root unlocked for a key login), "
    "etc/ssh/sshd_config (deploy/router-test/sshd_config), scratch/ (the UID broker)"
)
INDEX_TYPE: Final = "application/vnd.oci.image.index.v1+json"
MANIFEST_TYPE: Final = "application/vnd.oci.image.manifest.v1+json"
CONFIG_TYPE: Final = "application/vnd.oci.image.config.v1+json"
LAYER_TYPE: Final = "application/vnd.oci.image.layer.v1.tar+gzip"
ARCHITECTURE: Final = "arm64"

# The paths of the new layer, in tar order (a parent before its children).
ETC: Final = "etc"
SHADOW: Final = "etc/shadow"
SSH_DIRECTORY: Final = "etc/ssh"
SSHD_CONFIG: Final = "etc/ssh/sshd_config"
SCRATCH: Final = "scratch"
LAYER_PATHS: Final = (ETC, SHADOW, SSH_DIRECTORY, SSHD_CONFIG, SCRATCH)
DIRECTORIES: Final = frozenset({ETC, SSH_DIRECTORY, SCRATCH})
WHITEOUT: Final = ".wh."
OPAQUE: Final = ".wh..wh..opq"
SCRATCH_MODE: Final = 0o755
LOCKED_PREFIX: Final = "!"
UNLOCKED: Final = "*"
SHADOW_FIELDS: Final = 9

# The outer tar, as ``docker save`` writes it: directories, the blobs, index.json, manifest.json,
# oci-layout; owner root, time 0.
BLOB_DIRECTORY: Final = "blobs/sha256"
BLOB_MODE: Final = 0o444
DIRECTORY_MODE: Final = 0o755
DOCUMENT_MODE: Final = 0o644
LAYOUT_MODE: Final = 0o444
OCI_LAYOUT: Final = "oci-layout"
CHUNK: Final = 1 << 20
GZIP_LEVEL: Final = 9

_DIGEST_RE: Final = re.compile(r"sha256:([0-9a-f]{64})")


class ImageError(Exception):
    """The base is not the image this tool derives from, or the result could not be written."""


def fail(message: str) -> NoReturn:
    raise ImageError(message)


class HashingReader:
    """Reads from ``raw`` forward only and keeps the sha256 and the count of every byte read."""

    def __init__(self, raw: IO[bytes]) -> None:
        """Wrap ``raw``."""
        self._raw = raw
        self.digest = hashlib.sha256()
        self.size = 0

    def read(self, size: int = -1, /) -> bytes:
        """Read and count."""
        data = self._raw.read(size)
        self.digest.update(data)
        self.size += len(data)
        return data

    def seek(self, offset: int, /) -> int:
        """Never done here (gzip seeks only to rewind)."""
        raise io.UnsupportedOperation(f"forward reading only (seek to {offset})")

    def drain(self) -> str:
        """Read what is left; the sha256 of everything as ``sha256:<hex>``."""
        while self.read(CHUNK):
            pass
        return f"sha256:{self.digest.hexdigest()}"


@dataclass(frozen=True, slots=True)
class Entry:
    """The effective entry of one path in the base: its tar header and, for a file, its bytes."""

    info: tarfile.TarInfo
    data: bytes = b""


@dataclass(frozen=True, slots=True)
class Built:
    """What ``build`` wrote: the file, its size and sha256, and the digests of the new image."""

    path: Path
    size: int
    sha256: str
    manifest: str
    config: str
    layer: str
    diff_id: str


def digest_hex(digest: object) -> str:
    """The hex part of a ``sha256:<hex>`` digest."""
    match = _DIGEST_RE.fullmatch(digest) if isinstance(digest, str) else None
    if match is None:
        fail(f"unexpected digest {digest!r}")
    return match.group(1)


def blob_path(digest: str) -> str:
    """Where a blob lives in the OCI layout."""
    return f"{BLOB_DIRECTORY}/{digest_hex(digest)}"


def sha256_digest(data: bytes) -> str:
    """``sha256:<hex>`` of ``data``."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def compact_json(document: object) -> bytes:
    """JSON as Docker writes its documents: no spaces, the keys in their order."""
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _open_member(tin: tarfile.TarFile, path: str) -> IO[bytes]:
    try:
        member = tin.extractfile(path)
    except KeyError:
        member = None
    if member is None:
        fail(f"{path} is not a file in the base archive")
    return member


def read_blob(tin: tarfile.TarFile, digest: str) -> bytes:
    """A small blob (a manifest or a config), checked against its digest."""
    data = _open_member(tin, blob_path(digest)).read()
    if sha256_digest(data) != digest:
        fail(f"{blob_path(digest)}: content does not match its sha256 name")
    return data


def _json_object(data: bytes, what: str) -> dict[str, Any]:
    try:
        loaded = json.loads(data)
    except ValueError as exc:
        fail(f"{what} is not JSON: {exc}")
    if not isinstance(loaded, dict):
        fail(f"{what} is not a JSON object")
    return loaded


def _normal(name: str) -> str:
    while name.startswith("./"):
        name = name[2:]
    return name.strip("/")


def _below(path: str, directory: str) -> bool:
    return not directory or path.startswith(f"{directory}/")


def scan_layer(stream: IO[bytes], lower: Mapping[str, Entry]) -> tuple[str, dict[str, Entry]]:
    """One uncompressed layer, read forward only: its diff_id and the effective entries of
    ``LAYER_PATHS`` after it (its whiteouts remove what the layers below gave, then its own
    entries apply)."""
    reader = HashingReader(stream)
    removed: set[str] = set()
    added: dict[str, Entry] = {}
    with tarfile.open(fileobj=cast("IO[bytes]", reader), mode="r|") as layer:
        for member in layer:
            name = _normal(member.name)
            directory, _, base = name.rpartition("/")
            if base == OPAQUE:
                removed |= {path for path in LAYER_PATHS if _below(path, directory)}
            elif base.startswith(WHITEOUT):
                target = f"{directory}/{base[len(WHITEOUT) :]}".lstrip("/")
                removed |= {p for p in LAYER_PATHS if p == target or _below(p, target)}
            elif name in LAYER_PATHS:
                data = b""
                if member.isreg():  # the stream's current member: read before the next one
                    content = layer.extractfile(member)
                    data = content.read() if content is not None else b""
                added[name] = Entry(member, data)
    effective = {path: entry for path, entry in lower.items() if path not in removed}
    effective.update(added)
    return reader.drain(), effective


def _layer_stream(tin: tarfile.TarFile, path: str) -> tuple[HashingReader, gzip.GzipFile]:
    blob = HashingReader(_open_member(tin, path))
    return blob, gzip.GzipFile(fileobj=blob, mode="rb")


@dataclass(frozen=True, slots=True)
class Base:
    """The checked base image: its documents and the effective entries of ``LAYER_PATHS``."""

    manifest: dict[str, Any]
    config: dict[str, Any]
    layers: list[dict[str, Any]]
    entries: dict[str, Entry]
    oci_layout: bytes


def read_base(tin: tarfile.TarFile, manifest_digest: str) -> Base:
    """Check the base (the pinned manifest, every blob digest and diff_id, the Docker
    manifest.json) and read the effective entries of ``LAYER_PATHS`` from its layers."""
    index = _json_object(_open_member(tin, "index.json").read(), "index.json")
    descriptors = index.get("manifests")
    if not isinstance(descriptors, list) or len(descriptors) != 1:
        fail("index.json must name exactly one image manifest")
    if descriptors[0].get("digest") != manifest_digest:
        fail(f"the base is not the reviewed image: manifest {descriptors[0].get('digest')}, "
             f"expected {manifest_digest}")  # fmt: skip
    manifest = _json_object(read_blob(tin, manifest_digest), "the image manifest")
    config_digest = manifest.get("config", {}).get("digest")
    config = _json_object(read_blob(tin, config_digest), "the image config")
    if (config.get("architecture"), config.get("os")) != (ARCHITECTURE, "linux"):
        fail(f"the base is {config.get('os')}/{config.get('architecture')}, not linux/arm64")
    layers = manifest.get("layers")
    diff_ids = config.get("rootfs", {}).get("diff_ids")
    if not isinstance(layers, list) or not isinstance(diff_ids, list) or not layers:
        fail("the image manifest or the config lists no layers")
    if len(layers) != len(diff_ids):
        fail("the number of layers differs from the diff_ids of the config")
    docker = json.loads(_open_member(tin, "manifest.json").read())
    paths = [blob_path(layer.get("digest")) for layer in layers]
    if not (isinstance(docker, list) and len(docker) == 1 and docker[0].get("Layers") == paths
            and docker[0].get("Config") == blob_path(config_digest)):  # fmt: skip
        fail("manifest.json does not describe the same image as index.json")
    entries: dict[str, Entry] = {}
    for layer, diff_id in zip(layers, diff_ids, strict=True):
        if layer.get("mediaType") != LAYER_TYPE:
            fail(f"layer {layer.get('digest')} is {layer.get('mediaType')}, not {LAYER_TYPE}")
        blob, unzipped = _layer_stream(tin, blob_path(layer["digest"]))
        with unzipped:
            found, entries = scan_layer(cast("IO[bytes]", unzipped), entries)
        if blob.drain() != layer["digest"] or blob.size != layer.get("size"):
            fail(f"layer {layer['digest']}: content or size does not match the manifest")
        if found != diff_id:
            fail(f"layer {layer['digest']}: uncompressed {found} is not the diff_id {diff_id}")
    oci_layout = _open_member(tin, OCI_LAYOUT).read()
    return Base(manifest, config, layers, entries, oci_layout)


def unlock_root(shadow: bytes) -> bytes:
    """``/etc/shadow`` with root's locked password field (``!...``) replaced by ``*``: no password
    ever matches, and sshd without PAM no longer treats root as a locked account. Every other
    line stays byte for byte; exactly one root line must exist."""
    lines = shadow.decode("ascii").split("\n")
    roots = [i for i, line in enumerate(lines) if line.startswith("root:")]
    if len(roots) != 1:
        fail(f"/etc/shadow has {len(roots)} root lines, expected one")
    fields = lines[roots[0]].split(":")
    if len(fields) != SHADOW_FIELDS or not fields[1].startswith(LOCKED_PREFIX):
        fail("root's /etc/shadow line is not a locked account of 9 fields")
    fields[1] = UNLOCKED
    lines[roots[0]] = ":".join(fields)
    return "\n".join(lines).encode("ascii")


def _epoch(created: object) -> int:
    """The base image's creation time (UTC, whole seconds): the time of every new layer entry, so
    no clock is read."""
    moment = datetime.fromisoformat(created) if isinstance(created, str) else None
    if moment is None or moment.tzinfo is None:
        fail(f"the base config has no creation time with a time zone ({created!r})")
    return int(moment.timestamp())


def _layer_member(
    name: str, like: tarfile.TarInfo | None, *, size: int, mtime: int
) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE if name in DIRECTORIES else tarfile.REGTYPE
    info.mode = like.mode if like is not None else SCRATCH_MODE
    info.uid, info.gid = (like.uid, like.gid) if like is not None else (0, 0)
    info.size, info.mtime = size, mtime
    return info


def overlay_layer(entries: Mapping[str, Entry], test_config: bytes, mtime: int) -> bytes:
    """The uncompressed new layer: the parents with their effective owners and modes, root
    unlocked in /etc/shadow, the test sshd_config, the empty root-owned /scratch."""
    for name in (ETC, SSH_DIRECTORY):
        if name not in entries or not entries[name].info.isdir():
            fail(f"/{name} is not a directory in the base")
    for name in (SHADOW, SSHD_CONFIG):
        if name not in entries or not entries[name].info.isreg():
            fail(f"/{name} is not a regular file in the base")
    if SCRATCH in entries:
        fail("/scratch exists in the base already")
    contents = {SHADOW: unlock_root(entries[SHADOW].data), SSHD_CONFIG: test_config}
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as layer:
        for name in LAYER_PATHS:
            data = contents.get(name, b"")
            existing = entries.get(name)
            info = _layer_member(name, existing.info if existing else None, size=len(data),
                                 mtime=mtime)  # fmt: skip
            layer.addfile(info, io.BytesIO(data) if name not in DIRECTORIES else None)
    return raw.getvalue()


def derived_config(base: Mapping[str, Any], diff_id: str) -> dict[str, Any]:
    """The config of the test image: the base's, with the test labels, one history entry and
    the new layer's diff_id; the entrypoint, environment and volumes stay."""
    config = _json_object(compact_json(base), "the base config")
    labels = config.setdefault("config", {}).setdefault("Labels", {})
    labels.update({
        "org.opencontainers.image.title": NAME,
        "org.opencontainers.image.version": VERSION,
        "org.opencontainers.image.description": DESCRIPTION,
    })  # fmt: skip
    config.setdefault("history", []).append(
        {"created": base.get("created"), "created_by": HISTORY, "comment": "TEST-ONLY"}
    )
    config["rootfs"]["diff_ids"].append(diff_id)
    return config


def _blob_member(digest: str, size: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(blob_path(digest))
    info.size, info.mode = size, BLOB_MODE
    return info


def _file_member(name: str, size: int, mode: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size, info.mode = size, mode
    return info


def _directory_member(name: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type, info.mode = tarfile.DIRTYPE, DIRECTORY_MODE
    return info


def _write_layout(
    tin: tarfile.TarFile,
    out: Path,
    base: Base,
    new_blobs: Mapping[str, bytes],
    documents: Mapping[str, bytes],
    *,
    fileobj: IO[bytes] | None = None,
) -> None:
    """The outer tar: the base's layers (streamed, checked again), the new blobs, the documents."""
    sizes = {layer["digest"]: int(layer["size"]) for layer in base.layers}
    sizes.update({digest: len(data) for digest, data in new_blobs.items()})
    with tarfile.open(
        out if fileobj is None else None, fileobj=fileobj, mode="w", format=tarfile.USTAR_FORMAT
    ) as tout:
        tout.addfile(_directory_member("blobs"))
        tout.addfile(_directory_member(BLOB_DIRECTORY))
        for digest in sorted(sizes, key=digest_hex):
            if digest in new_blobs:
                tout.addfile(_blob_member(digest, sizes[digest]), io.BytesIO(new_blobs[digest]))
                continue
            reader = HashingReader(_open_member(tin, blob_path(digest)))
            tout.addfile(_blob_member(digest, sizes[digest]), cast("IO[bytes]", reader))
            if reader.drain() != digest:
                fail(f"{blob_path(digest)} changed while it was copied")
        for name, data in documents.items():
            mode = LAYOUT_MODE if name == OCI_LAYOUT else DOCUMENT_MODE
            tout.addfile(_file_member(name, len(data), mode), io.BytesIO(data))


def build(base_tar: Path, out: Path, *, manifest_digest: str | None = None) -> Built:
    """Write the test image ``out`` from ``base_tar`` (through ``out.partial``); the base must have
    the manifest ``manifest_digest`` (``BASE_MANIFEST``: the reviewed trader-vps 0.1.2)."""
    product = PRODUCT_SSHD_CONFIG.read_bytes()
    test = TEST_SSHD_CONFIG.read_bytes()
    partial = out.with_name(out.name + ".partial")
    with tarfile.open(base_tar, mode="r:") as tin:
        base = read_base(tin, manifest_digest or BASE_MANIFEST)
        current = base.entries.get(SSHD_CONFIG)
        if current is None or current.data != product:
            fail("the base's /etc/ssh/sshd_config is not that of trader-vps 0.1.2")
        layer_tar = overlay_layer(base.entries, test, _epoch(base.config.get("created")))
        layer_blob = gzip.compress(layer_tar, compresslevel=GZIP_LEVEL, mtime=0)
        diff_id, layer_digest = sha256_digest(layer_tar), sha256_digest(layer_blob)
        config = compact_json(derived_config(base.config, diff_id))
        config_digest = sha256_digest(config)
        manifest = json.loads(compact_json(base.manifest))
        manifest["config"] = {"mediaType": CONFIG_TYPE, "digest": config_digest,
                              "size": len(config)}  # fmt: skip
        manifest["layers"].append(
            {"mediaType": LAYER_TYPE, "digest": layer_digest, "size": len(layer_blob)}
        )
        manifest_bytes = compact_json(manifest)
        manifest_digest_new = sha256_digest(manifest_bytes)
        annotations = {"io.containerd.image.name": f"docker.io/library/{REPO_TAG}",
                       "org.opencontainers.image.ref.name": VERSION}  # fmt: skip
        index = {"schemaVersion": 2, "mediaType": INDEX_TYPE, "manifests": [
            {"mediaType": MANIFEST_TYPE, "digest": manifest_digest_new,
             "size": len(manifest_bytes), "annotations": annotations}]}  # fmt: skip
        layer_paths = [blob_path(layer["digest"]) for layer in manifest["layers"]]
        docker = [{"Config": blob_path(config_digest), "RepoTags": [REPO_TAG],
                   "Layers": layer_paths}]  # fmt: skip
        new_blobs = {layer_digest: layer_blob, config_digest: config,
                     manifest_digest_new: manifest_bytes}  # fmt: skip
        documents = {"index.json": compact_json(index), "manifest.json": compact_json(docker),
                     OCI_LAYOUT: base.oci_layout}  # fmt: skip
        try:
            _write_layout(tin, partial, base, new_blobs, documents)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
    partial.replace(out)
    digest = hashlib.sha256()
    with out.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return Built(out, out.stat().st_size, digest.hexdigest(), manifest_digest_new, config_digest,
                 layer_digest, diff_id)  # fmt: skip


def shown(path: Path) -> str:
    """``path`` from its checkout's ``.cache`` on (as the other .sha256 files of .cache/router
    name their tar), else as given, with forward slashes."""
    parts = path.resolve().parts
    return "/".join(parts[parts.index(".cache") :]) if ".cache" in parts else path.as_posix()


def main(argv: list[str] | None = None) -> int:
    """Build the test image; print its size, sha256 and digests; write ``<out>.sha256``."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--base", type=Path, default=BASE_TAR)
    parser.add_argument("--out", type=Path, default=OUT_TAR)
    args = parser.parse_args(argv)
    try:
        built = build(args.base, args.out)
    except (ImageError, OSError, tarfile.TarError) as exc:
        print(f"router_test_image: {exc}", file=sys.stderr)
        return 1
    checksum = args.out.with_name(args.out.name + ".sha256")
    checksum.write_text(f"{built.sha256} *{shown(args.out)}\n", encoding="utf-8", newline="\n")
    print(f"wrote {shown(built.path)} ({REPO_TAG}, TEST-ONLY): {built.size} bytes")
    print(f"sha256 {built.sha256}")
    print(f"manifest {built.manifest}")
    print(f"config {built.config}")
    print(f"layer {built.layer} (diff_id {built.diff_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
