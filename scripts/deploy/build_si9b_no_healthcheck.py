"""Finite SI9-only metadata derivative of the reviewed c4 image.

This development tool neither runs an image nor changes a router. Its build still
needs an explicit operational release and actual qualification of the local OCI
context on the selected builder. No registry/tag fallback is implemented. Failed
work is retained in its newly owned directory; this tool never removes resources.
The original general image and its 23-control CMD oracle remain unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from typing import BinaryIO

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve(strict=True).parents[2]))

from scripts import container_checks as checks
from scripts import router_test_image as reader
from scripts.deploy import build_image_context as custody

ROOT: Final = Path(__file__).resolve(strict=True).parents[2]
PARENT_MANIFEST: Final = "sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4"
PARENT_CONFIG: Final = "sha256:8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521"
PARENT_SHA256: Final = "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
PARENT_SIZE: Final = 168741376
LAYER_COUNT: Final = 31
RECIPE: Final = b"FROM si9b-parent\nHEALTHCHECK NONE\n"
IGNORE: Final = b"*\n!Dockerfile\n"
RECIPE_PATH: Final = "deploy/router/Dockerfile.si9b-no-healthcheck"
SCRIPT_PATH: Final = "scripts/deploy/build_si9b_no_healthcheck.py"
PARENT_HEALTHCHECK: Final = {
    "Test": ["CMD", "/usr/local/bin/trader-vps-health"],
    "Interval": 10000000000,
    "Timeout": 5000000000,
    "Retries": 3,
}
NONE_HISTORY: Final = (
    "HEALTHCHECK {Test:[NONE] Interval:0s Timeout:0s StartPeriod:0s StartInterval:0s Retries:0}"
)
READER_PINS: Final = {
    "scripts/container_checks.py": (
        "9fce01d814e4c6f200505df4b3811edafb50b3c99891dfc5dc1053decc91111f"
    ),
    "scripts/router_test_image.py": (
        "934e10685d814e5d8c174b879034a1ee08729e2ea508d66b56647f4c83f11b0f"
    ),
    "scripts/deploy/build_image_context.py": (
        "3967bad3784727b6dc6380f3daaa0e7cfc2984dd6ed259c52d0b92bed1571123"
    ),
    "scripts/deploy/build_sbox_bootstrap.py": (
        "2dd0b66cabfdc209d8bb66cc9046b209248c76d24c771c9bde600c5482a6752d"
    ),
    "deploy/router/release_manifest.py": (
        "6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb"
    ),
}
CHUNK: Final = 1024 * 1024
SCAN_SECONDS: Final = 90
BUILD_SECONDS: Final = 600
COMMAND_SECONDS: Final = 120
BUILDER_QUERY_SECONDS: Final = 20
BUILDER: Final = "desktop-linux"
BUILDX_VERSION: Final = "v0.38.1"
BUILDKIT_VERSION: Final = "v0.34.0"
VERSION_FIELD_COUNT: Final = 3
MINIMUM_FREE_BYTES: Final = 5 * 1024**3
MAX_OUTPUT: Final = 4 * CHUNK
MAX_ARCHIVE: Final = PARENT_SIZE * 2
HEAD_RE: Final = re.compile(r"[0-9a-f]{40}")
WORK_RE: Final = re.compile(r"si9b-nohc-[a-z0-9][a-z0-9-]{7,48}")


class VariantError(RuntimeError):
    """Unqualified artifact; existing inputs and partial owned outputs are retained."""


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise VariantError("IMAGE_OBJECT_SHAPE")
    return cast("dict[str, object]", value)


def require_parent(config: object) -> None:
    """Run BEFORE build: FROM must not execute an inherited ONBUILD instruction."""
    value = _object(config)
    if value.get("architecture") != "arm64" or value.get("os") != "linux":
        raise VariantError("PARENT_PLATFORM")
    runtime = _object(value.get("config"))
    if runtime.get("Healthcheck") != PARENT_HEALTHCHECK:
        raise VariantError("PARENT_HEALTHCHECK")
    if "OnBuild" in runtime and runtime["OnBuild"] != []:
        raise VariantError("PARENT_ONBUILD")


def require_variant(parent: object, child: object) -> None:
    """Compare already strictly decoded configurations; disclose no Env values."""
    require_parent(parent)
    old, new = _object(parent), _object(child)
    previous, current = _object(old.get("config")), _object(new.get("config"))
    if current.get("Healthcheck") != {"Test": ["NONE"]}:
        raise VariantError("VARIANT_HEALTHCHECK")
    if {k: v for k, v in previous.items() if k != "Healthcheck"} != {
        k: v for k, v in current.items() if k != "Healthcheck"
    }:
        raise VariantError("RUNTIME_CONFIG_CHANGED")
    if old.get("rootfs") != new.get("rootfs"):
        raise VariantError("ROOTFS_CHANGED")
    if {k: v for k, v in old.items() if k not in {"config", "created", "history"}} != {
        k: v for k, v in new.items() if k not in {"config", "created", "history"}
    }:
        raise VariantError("CONFIG_CHANGED")
    before, after = old.get("history"), new.get("history")
    if type(before) is not list or type(after) is not list or len(after) != len(before) + 1:
        raise VariantError("HISTORY_SHAPE")
    if after[:-1] != before:
        raise VariantError("PARENT_HISTORY_CHANGED")
    tail = _object(after[-1])
    if (
        set(tail) - {"created", "created_by", "comment", "empty_layer"}
        or tail.get("created_by") != NONE_HISTORY
        or tail.get("comment") != "buildkit.dockerfile.v0"
        or tail.get("empty_layer") is not True
    ):
        raise VariantError("HISTORY_NOT_METADATA_ONLY")


def require_layers(parent: reader.Base, child: reader.Base) -> None:
    if len(parent.layers) != LAYER_COUNT or child.layers != parent.layers:
        raise VariantError("LAYER_DESCRIPTORS_CHANGED")
    require_variant(parent.config, child.config)


def _file_id(stream: BinaryIO) -> object:
    if sys.platform == "win32":
        return custody._windows_identity(stream.fileno(), MAX_ARCHIVE)  # noqa: SLF001
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_ARCHIVE:
        raise VariantError("INPUT_FILE_SHAPE")
    return custody._identity(info)  # noqa: SLF001


def _path_id(path: Path) -> object:
    if sys.platform == "win32":
        return custody._windows_path_identity(path, MAX_ARCHIVE)  # noqa: SLF001
    return custody._identity(path.lstat())  # noqa: SLF001


def _hash(stream: BinaryIO) -> tuple[str, int]:
    stream.seek(0)
    digest, size = hashlib.sha256(), 0
    while chunk := stream.read(CHUNK):
        size += len(chunk)
        if size > MAX_ARCHIVE:
            raise VariantError("ARCHIVE_LIMIT")
        digest.update(chunk)
    stream.seek(0)
    return digest.hexdigest(), size


@contextmanager
def held_file(path: Path) -> Iterator[BinaryIO]:
    """Original no-follow, Windows deny-write/delete input handle, joined to path."""
    custody._directory(path.absolute().parent)  # noqa: SLF001
    descriptor = custody._open_read(path.absolute())  # noqa: SLF001
    with os.fdopen(descriptor, "rb") as stream:
        identity = _file_id(stream)
        if _path_id(path) != identity:
            raise VariantError("INPUT_PATH_REPLACED")
        try:
            yield stream
        finally:
            if _file_id(stream) != identity or _path_id(path) != identity:
                raise VariantError("INPUT_CHANGED")


def strict_base(stream: BinaryIO, manifest: str) -> reader.Base:
    """Reuse the original closed graph/descriptor/decoded-layer readers on one FD."""
    deadline = threading.Event()
    timer = threading.Timer(SCAN_SECONDS, deadline.set)
    timer.daemon = True
    timer.start()
    try:
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            names = checks._archive_names(archive)  # noqa: SLF001
            graph = checks._ArchiveGraph(archive, (), deadline)  # noqa: SLF001
            config, layers = checks._docker_manifest(graph.document("manifest.json"))  # noqa: SLF001
            _, runtime = checks._oci_root(graph, manifest)  # noqa: SLF001
            data = checks._oci_layers(graph, runtime, config, layers)  # noqa: SLF001
            if graph.document("oci-layout") != {"imageLayoutVersion": "1.0.0"}:
                raise VariantError("OCI_LAYOUT")
            diff_ids = checks._image_configuration(checks.strict_json(data), layers)  # noqa: SLF001
            graph.seen.update(cast("list[str]", layers))
            if graph.seen != names:
                raise VariantError("EXTRA_ARCHIVE_ENTRIES")
            checks._scan_layers(  # noqa: SLF001
                archive, list(zip(layers, diff_ids, strict=True)), (), deadline
            )
            result = reader.read_base(archive, manifest)
            if deadline.is_set():
                raise VariantError("SCAN_DEADLINE")
            return result
    finally:
        timer.cancel()
        timer.join()


@dataclass
class OwnedDirectory:
    """Fresh finite workspace. Preserve every entry on failure; no recursive cleanup."""

    root: Path
    directories: dict[str, tuple[int, int]] = field(default_factory=dict)
    files: dict[str, tuple[object, str, int]] = field(default_factory=dict)

    @classmethod
    def create(cls, root: Path) -> OwnedDirectory:
        root = root.absolute()
        custody._directory(root.parent)  # noqa: SLF001
        if WORK_RE.fullmatch(root.name) is None:
            raise VariantError("OWNED_NAME_REQUIRED")
        root.mkdir(mode=0o700)
        owned = cls(root)
        owned._remember_directory("")
        return owned

    def _remember_directory(self, name: str) -> None:
        path = custody._directory(self.root / name)  # noqa: SLF001
        info = path.lstat()
        self.directories[name] = (info.st_dev, info.st_ino)

    def check_directories(self) -> None:
        for name, identity in self.directories.items():
            path = custody._directory(self.root / name)  # noqa: SLF001
            info = path.lstat()
            if (info.st_dev, info.st_ino) != identity:
                raise VariantError("OWNED_DIRECTORY_REPLACED")

    def mkdir(self, name: str) -> None:
        self.check_directories()
        (self.root / name).mkdir(mode=0o700)
        self._remember_directory(name)

    def write(self, name: str, data: bytes) -> None:
        self.check_directories()
        target = self.root / name
        with target.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        self.record(name, hashlib.sha256(data).hexdigest(), len(data))

    def record(self, name: str, expected: str, size: int) -> None:
        self.check_directories()
        target = self.root / name
        with held_file(target) as stream:
            if _hash(stream) != (expected, size):
                raise VariantError("OWNED_FILE_CHANGED")
            self.files[name] = (_file_id(stream), expected, size)

    def verify(self) -> None:
        self.check_directories()
        for name, (identity, digest, size) in self.files.items():
            with held_file(self.root / name) as stream:
                if _file_id(stream) != identity or _hash(stream) != (digest, size):
                    raise VariantError("OWNED_FILE_REPLACED")
        expected = set(self.directories) | set(self.files)
        actual = {""}
        for parent, directories, files in os.walk(self.root, followlinks=False):
            for name in (*directories, *files):
                actual.add((Path(parent) / name).relative_to(self.root).as_posix())
        if actual != expected:
            raise VariantError("UNKNOWN_OWNED_ENTRY_HOLD")


def materialize(stream: BinaryIO, base: reader.Base, owned: OwnedDirectory) -> None:
    """Copy descriptor-bound OCI bytes; never extract the image's root filesystem."""
    require_parent(base.config)
    if len(base.layers) != LAYER_COUNT or base.manifest["config"]["digest"] != PARENT_CONFIG:
        raise VariantError("PARENT_GRAPH")
    for name in ("parent", "parent/blobs", "parent/blobs/sha256", "context"):
        owned.mkdir(name)
    stream.seek(0)
    with tarfile.open(fileobj=stream, mode="r:") as archive:
        descriptors = [*base.layers, base.manifest["config"]]
        manifest = archive.getmember(reader.blob_path(PARENT_MANIFEST))
        descriptors.append({"digest": PARENT_MANIFEST, "size": manifest.size})
        for descriptor in descriptors:
            name = reader.blob_path(descriptor["digest"])
            member = archive.extractfile(name)
            if member is None:
                raise VariantError("PARENT_BLOB_MISSING")
            owned.check_directories()
            digest, size = hashlib.sha256(), 0
            with member, (owned.root / "parent" / name).open("xb") as out:
                while chunk := member.read(CHUNK):
                    size += len(chunk)
                    if size > descriptor["size"]:
                        raise VariantError("PARENT_BLOB_SIZE")
                    out.write(chunk)
                    digest.update(chunk)
                out.flush()
                os.fsync(out.fileno())
            if size != descriptor["size"] or "sha256:" + digest.hexdigest() != descriptor["digest"]:
                raise VariantError("PARENT_BLOB_CHANGED")
            owned.record("parent/" + name, digest.hexdigest(), size)
        for name in ("index.json", "oci-layout"):
            member = archive.extractfile(name)
            if member is None:
                raise VariantError("PARENT_DOCUMENT_MISSING")
            with member:
                data = member.read(checks.MAX_REPLY + 1)
            if len(data) > checks.MAX_REPLY:
                raise VariantError("PARENT_DOCUMENT_LIMIT")
            owned.write("parent/" + name, data)
    owned.write("context/Dockerfile", RECIPE)
    owned.write("context/.dockerignore", IGNORE)
    owned.verify()


def _command(argv: Sequence[str], cwd: Path, *, timeout: int = COMMAND_SECONDS) -> bytes:
    """Checked original builder command; a timeout leaves the daemon/resource HOLD."""
    result = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout, check=False)
    if len(result.stdout) + len(result.stderr) > MAX_OUTPUT:
        raise VariantError("COMMAND_OUTPUT_LIMIT_HOLD")
    if result.returncode:
        # Never disclose arbitrary Docker output or config/environment values.
        raise VariantError(f"COMMAND_FAILED_HOLD:{result.returncode}")
    return result.stdout


def source_identity(expected_head: str) -> dict[str, str]:
    if HEAD_RE.fullmatch(expected_head) is None:
        raise VariantError("SOURCE_HEAD")
    head = _command(("git", "rev-parse", "HEAD"), ROOT).decode("ascii").strip()
    dirty = _command(
        ("git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"), ROOT
    )
    if head != expected_head or dirty:
        raise VariantError("FROZEN_SOURCE_REQUIRED")
    tree = _command(("git", "rev-parse", "HEAD^{tree}"), ROOT).decode("ascii").strip()
    index_name = _command(("git", "rev-parse", "--git-path", "index"), ROOT).decode("utf-8").strip()
    index = Path(index_name)
    if not index.is_absolute():
        index = ROOT / index
    with held_file(index) as stream:
        index_digest, _ = _hash(stream)
    result = {"head": head, "tree": tree, "index_sha256": index_digest}
    for name in (*READER_PINS, RECIPE_PATH, SCRIPT_PATH):
        with held_file(ROOT / name) as stream:
            digest, _ = _hash(stream)
        committed = _command(("git", "show", f"{expected_head}:{name}"), ROOT)
        if hashlib.sha256(committed).hexdigest() != digest:
            raise VariantError("RAW_SOURCE_CHANGED")
        if name in READER_PINS and digest != READER_PINS[name]:
            raise VariantError("ORIGINAL_READER_CHANGED")
        result[name] = digest
    if (ROOT / RECIPE_PATH).read_bytes() != RECIPE:
        raise VariantError("RECIPE_CHANGED")
    return result


def build_argv(tag: str) -> tuple[str, ...]:
    return (
        "docker",
        "buildx",
        "build",
        "--builder",
        BUILDER,
        "--platform",
        "linux/arm64",
        "--provenance=false",
        "--sbom=false",
        "--network=none",
        "--load",
        "--build-context",
        f"si9b-parent=oci-layout://./parent@{PARENT_MANIFEST}",
        "--tag",
        tag,
        "context",
    )


def require_space(parent: Path) -> int:
    """Retain the original si9b_build.py 5 GiB precondition before new files."""
    free = shutil.disk_usage(custody._directory(parent)).free  # noqa: SLF001
    if free < MINIMUM_FREE_BYTES:
        raise VariantError("FREE_DISK_BELOW_ORIGINAL_FIVE_GIB")
    return free


def builder_facts(cwd: Path) -> dict[str, str]:
    """Source-defined Buildx 0.38.1 inspect fields, measured afresh, never inferred.

    inspect.go emits an Error field even on exit zero. No --bootstrap or context
    switch is used. Unrecognized/multiple nodes refuse; raw output is not stored.
    This does not prove the Windows OCI named-context transport works.
    """
    version = _command(("docker", "buildx", "version"), cwd, timeout=BUILDER_QUERY_SECONDS)
    parts = version.decode("utf-8", errors="strict").strip().split()
    if len(parts) != VERSION_FIELD_COUNT or parts[:2] != [
        "github.com/docker/buildx",
        BUILDX_VERSION,
    ]:
        raise VariantError("BUILDX_VERSION_UNQUALIFIED")
    inspected = _command(
        ("docker", "buildx", "inspect", BUILDER, "--timeout=20s"),
        cwd,
        timeout=BUILDER_QUERY_SECONDS,
    )
    fields: dict[str, list[str]] = {}
    for line in inspected.decode("utf-8", errors="strict").splitlines():
        if ":" in line and not line[:1].isspace():
            key, value = line.split(":", 1)
            fields.setdefault(key, []).append(value.strip())
    if (
        fields.get("Driver") != ["docker"]
        or fields.get("Status") != ["running"]
        or fields.get("BuildKit version") != [BUILDKIT_VERSION]
        or fields.get("Error")
        or len(fields.get("Name", [])) != 2  # noqa: PLR2004 - builder + its one node.
        or fields["Name"][0] != BUILDER
        or len(fields.get("Platforms", [])) != 1
        or "linux/arm64" not in fields["Platforms"][0].split(", ")
    ):
        raise VariantError("BUILDER_UNQUALIFIED")
    return {
        "builder": BUILDER,
        "driver": "docker",
        "buildx": parts[1],
        "buildx_revision": parts[2],
        "buildkit": BUILDKIT_VERSION,
        "version_output_sha256": hashlib.sha256(version).hexdigest(),
        "inspect_output_sha256": hashlib.sha256(inspected).hexdigest(),
    }


INSPECT_FORMAT: Final = (
    '{"Id":{{json .Id}},"Os":{{json .Os}},"Architecture":{{json .Architecture}},'
    '"RootFS":{{json .RootFS}},"Descriptor":{{json .Descriptor}}}'
)


def inspect_image(tag: str, cwd: Path) -> dict[str, object]:
    value = _object(
        checks.strict_json(
            _command(("docker", "image", "inspect", "--format", INSPECT_FORMAT, tag), cwd)
        )
    )
    if value.get("Os") != "linux" or value.get("Architecture") != "arm64":
        raise VariantError("CHILD_PLATFORM")
    reader.digest_hex(value.get("Id"))
    return value


def _build_child(owned: OwnedDirectory, parent: reader.Base) -> dict[str, object]:
    tag = "trader-si9-nohc:" + owned.root.name
    # A fresh unique tag is required. Querying an exact reference is read-only.
    if _command(
        ("docker", "image", "ls", "--quiet", "--filter", f"reference={tag}"), owned.root
    ).strip():
        raise VariantError("CHILD_TAG_ALREADY_PRESENT")
    owned.verify()
    _command(build_argv(tag), owned.root, timeout=BUILD_SECONDS)
    owned.verify()
    inspection = inspect_image(tag, owned.root)
    image_id = cast("str", inspection["Id"])
    descriptor = _object(inspection.get("Descriptor"))
    manifest = cast("str", descriptor.get("digest"))
    reader.digest_hex(manifest)
    archive = owned.root / "variant.tar"
    if archive.exists():
        raise VariantError("CHILD_ARCHIVE_ALREADY_PRESENT")
    _command(("docker", "image", "save", "--output", str(archive), image_id), owned.root)
    with held_file(archive) as stream:
        digest, size = _hash(stream)
        child = strict_base(stream, manifest)
        checks._inspection_binding(  # noqa: SLF001
            inspection,
            manifest,
            descriptor,
            cast("list[str]", child.config["rootfs"]["diff_ids"]),
        )
        require_layers(parent, child)
        if _hash(stream) != (digest, size):
            raise VariantError("CHILD_ARCHIVE_CHANGED")
    if inspect_image(tag, owned.root) != inspection:
        raise VariantError("CHILD_TAG_REPLACED")
    owned.record("variant.tar", digest, size)
    owned.verify()
    return {"archive_sha256": digest, "archive_bytes": size, "inspection": inspection}


def build(parent_archive: Path, destination: Path, *, source_head: str) -> dict[str, object]:
    before = source_identity(source_head)
    with held_file(parent_archive) as stream:
        if _hash(stream) != (PARENT_SHA256, PARENT_SIZE):
            raise VariantError("PINNED_PARENT_ARCHIVE_REQUIRED")
        parent = strict_base(stream, PARENT_MANIFEST)
        require_parent(parent.config)
        free_bytes = require_space(destination.absolute().parent)
        measured_builder = builder_facts(destination.absolute().parent)
        owned = OwnedDirectory.create(destination)
        materialize(stream, parent, owned)
        if _hash(stream) != (PARENT_SHA256, PARENT_SIZE) or source_identity(source_head) != before:
            raise VariantError("PREBUILD_INPUT_CHANGED")
        result = _build_child(owned, parent)
        if _hash(stream) != (PARENT_SHA256, PARENT_SIZE) or source_identity(source_head) != before:
            raise VariantError("POSTBUILD_INPUT_CHANGED")
    result.update(
        {"source_head": source_head, "source": before, "parent_manifest": PARENT_MANIFEST}
    )
    result["builder"] = measured_builder
    result["free_bytes_before_materialization"] = free_bytes
    owned.write(
        "VARIANT.json", json.dumps(result, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    )
    owned.verify()
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--source-head", required=True)
    args = parser.parse_args(argv)
    build(args.parent, args.destination, source_head=args.source_head)
    print("SI9_NOHC_VARIANT_VERIFIED; router qualification remains separate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
