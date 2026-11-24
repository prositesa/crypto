"""Finite native Linux SI9 metadata transform; never executes an image or subprocess.

The original c4 archive and all compressed layers remain unchanged. Only the
derived config Healthcheck changes. Source hashes and the result are public DATA;
the official native transport owns permission, source provenance and release.
Failures retain the fresh owned output. This module never deletes anything.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from typing import IO

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve(strict=True).parents[2]))

from scripts import container_checks as checks
from scripts import router_test_image as reader
from scripts.deploy import build_image_context as custody

ROOT: Final = Path(__file__).resolve(strict=True).parents[2]
SCRIPT_PATH: Final = "scripts/deploy/build_si9b_no_healthcheck.py"
PARENT_MANIFEST: Final = "sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4"
PARENT_CONFIG: Final = "sha256:8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521"
PARENT_SHA256: Final = "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
PARENT_SIZE: Final = 168741376
LAYER_COUNT: Final = 31
PARENT_HEALTHCHECK: Final = {
    "Test": ["CMD", "/usr/local/bin/trader-vps-health"],
    "Interval": 10000000000,
    "Timeout": 5000000000,
    "Retries": 3,
}
READER_PINS: Final = {
    "scripts/container_checks.py": (
        "b971a451d041970f469243b2a8a851cc84ecd648e501ac85e8cbf26ccc540d33"
    ),
    "scripts/router_test_image.py": (
        "c59f724005ffc32374ff5da3ebea2792d19a105749cb84ea628797b0157c2525"
    ),
    "scripts/deploy/build_image_context.py": (
        "15a4e2e0b994434c31a40fd6c1c18df6a747ae106f9b530b88ad9cbafe98ee00"
    ),
    "scripts/deploy/build_sbox_bootstrap.py": (
        "9a540000757c914623cb0e55022f30c524186c27ff6efda1d69d5b6d05b06cc3"
    ),
    "deploy/router/release_manifest.py": (
        "6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb"
    ),
}
CHUNK: Final = 1024 * 1024
SCAN_SECONDS: Final = 90
BUILD_SECONDS: Final = 600
MINIMUM_FREE_BYTES: Final = 5 * 1024**3
MAX_ARCHIVE: Final = PARENT_SIZE * 2
WORK_RE: Final = re.compile(r"si9b-nohc-[a-z0-9][a-z0-9-]{7,48}")
SHA_RE: Final = re.compile(r"[0-9a-f]{64}")


class VariantError(RuntimeError):
    """Bounded public refusal, with artifacts retained for the original owner."""


@dataclass(frozen=True)
class Budget:
    expired: threading.Event

    @classmethod
    @contextmanager
    def start(cls) -> Iterator[Budget]:
        expired = threading.Event()
        timer = threading.Timer(BUILD_SECONDS, expired.set)
        timer.start()
        budget = cls(expired)
        try:
            yield budget
        finally:
            timer.cancel()
            timer.join()
        budget.check()

    def check(self) -> None:
        if self.expired.is_set():
            raise VariantError("TRANSFORM_DEADLINE_HOLD")


def _linux() -> None:
    if sys.platform != "linux":
        raise VariantError("NATIVE_LINUX_REQUIRED")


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
    """Only Healthcheck changes: no new filesystem, timestamp or build history."""
    require_parent(parent)
    old, new = _object(parent), _object(child)
    previous, current = _object(old.get("config")), _object(new.get("config"))
    if current.get("Healthcheck") != {"Test": ["NONE"]}:
        raise VariantError("VARIANT_HEALTHCHECK")
    if {k: v for k, v in previous.items() if k != "Healthcheck"} != {
        k: v for k, v in current.items() if k != "Healthcheck"
    }:
        raise VariantError("RUNTIME_CONFIG_CHANGED")
    if {k: v for k, v in old.items() if k != "config"} != {
        k: v for k, v in new.items() if k != "config"
    }:
        raise VariantError("CONFIG_CHANGED")


def _file_id(stream: IO[bytes]) -> object:
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_ARCHIVE:
        raise VariantError("INPUT_FILE_SHAPE")
    return custody._identity(info)  # noqa: SLF001


def _path_id(path: Path) -> object:
    return custody._identity(path.lstat())  # noqa: SLF001


def _hash(stream: IO[bytes], budget: Budget | None = None) -> tuple[str, int]:
    if budget is None:
        with Budget.start() as own_budget:
            return _hash(stream, own_budget)
    stream.seek(0)
    digest, size = hashlib.sha256(), 0
    while True:
        budget.check()
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_ARCHIVE:
            raise VariantError("ARCHIVE_LIMIT")
        digest.update(chunk)
    stream.seek(0)
    return digest.hexdigest(), size


@contextmanager
def held_file(path: Path) -> Iterator[IO[bytes]]:
    """One original nofollow Linux file descriptor, joined to the same path."""
    _linux()
    custody._directory(path.absolute().parent)  # noqa: SLF001
    descriptor = os.open(
        path.absolute(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        identity = _file_id(stream)
        if _path_id(path) != identity:
            raise VariantError("INPUT_PATH_REPLACED")
        try:
            yield stream
        finally:
            if _file_id(stream) != identity or _path_id(path) != identity:
                raise VariantError("INPUT_CHANGED")


def require_layers(parent: reader.Base, child: reader.Base) -> None:
    if len(parent.layers) != LAYER_COUNT or child.layers != parent.layers:
        raise VariantError("LAYER_DESCRIPTORS_CHANGED")
    require_variant(parent.config, child.config)


def strict_base(stream: IO[bytes], manifest: str) -> reader.Base:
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


def require_space(parent: Path) -> int:
    """Retain the original si9b_build.py 5 GiB precondition before new files."""
    free = shutil.disk_usage(custody._directory(parent)).free  # noqa: SLF001
    if free < MINIMUM_FREE_BYTES:
        raise VariantError("FREE_DISK_BELOW_ORIGINAL_FIVE_GIB")
    return free


def _output_identity(info: os.stat_result) -> tuple[int, int, int, int]:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise VariantError("OUTPUT_FILE_SHAPE")
    return info.st_dev, info.st_ino, info.st_mode, info.st_nlink


@contextmanager
def _exclusive_file(owned: OwnedDirectory, name: str) -> Iterator[IO[bytes]]:
    _linux()
    if name not in {"variant.tar", "VARIANT.json"}:
        raise VariantError("OUTPUT_NAME")
    owned.check_directories()
    parent = os.open(owned.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(parent)
        if (info.st_dev, info.st_ino) != owned.directories[""]:
            raise VariantError("OUTPUT_PARENT_REPLACED")
        descriptor = os.open(
            name,
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent,
        )
        with os.fdopen(descriptor, "w+b", buffering=0) as stream:
            identity = _output_identity(os.fstat(descriptor))
            if _output_identity((owned.root / name).lstat()) != identity:
                raise VariantError("OUTPUT_PATH_REPLACED_BEFORE_WRITE")
            yield stream
            stream.flush()
            os.fsync(descriptor)
            owned.check_directories()
            if (
                _output_identity(os.fstat(descriptor)) != identity
                or _output_identity((owned.root / name).lstat()) != identity
            ):
                raise VariantError("OUTPUT_PATH_REPLACED_HOLD")
    finally:
        os.close(parent)


@contextmanager
def exclusive_output(owned: OwnedDirectory) -> Iterator[IO[bytes]]:
    owned.verify()
    with _exclusive_file(owned, "variant.tar") as stream:
        yield stream


def _register_export(
    owned: OwnedDirectory, original: tuple[int, int, int, int], digest: str, size: int
) -> None:
    # This final read-only join may never adopt a replacement with identical bytes.
    with held_file(owned.root / "variant.tar") as stream:
        if _output_identity(os.fstat(stream.fileno())) != original or _hash(stream) != (
            digest,
            size,
        ):
            raise VariantError("ORIGINAL_EXPORT_REPLACED_HOLD")
        owned.files["variant.tar"] = (_file_id(stream), digest, size)


def source_inputs(expected: Mapping[str, str], budget: Budget) -> dict[str, str]:
    """Verify exact public input DATA; the caller's transport proves provenance."""
    if set(expected) != {*READER_PINS, SCRIPT_PATH} or any(
        type(value) is not str or SHA_RE.fullmatch(value) is None for value in expected.values()
    ):
        raise VariantError("SOURCE_INPUT_SET")
    actual: dict[str, str] = {}
    for name in (*READER_PINS, SCRIPT_PATH):
        with held_file(ROOT / name) as stream:
            digest, _ = _hash(stream, budget)
        if digest != expected[name] or (name in READER_PINS and digest != READER_PINS[name]):
            raise VariantError("SOURCE_INPUT_CHANGED")
        actual[name] = digest
    return actual


@dataclass
class _LayerInput:
    stream: IO[bytes]
    budget: Budget
    expected_size: int
    count: int = 0

    def read(self, size: int = -1) -> bytes:
        self.budget.check()
        data = self.stream.read(CHUNK if size < 0 else min(size, CHUNK))
        self.count += len(data)
        if self.count > self.expected_size:
            raise VariantError("LAYER_COPY_SIZE")
        return data


@dataclass
class _ArchiveOutput:
    stream: IO[bytes]
    budget: Budget
    count: int = 0

    def tell(self) -> int:
        return self.count

    def write(self, data: bytes) -> int:
        self.budget.check()
        if self.count + len(data) > MAX_ARCHIVE:
            raise VariantError("ARCHIVE_LIMIT")
        offset = 0
        while offset < len(data):
            self.budget.check()
            written = self.stream.write(data[offset:])
            if written <= 0:
                raise VariantError("OUTPUT_SHORT_WRITE")
            offset += written
        self.count += offset
        return offset


def _copy_object(value: object) -> dict[str, Any]:
    return cast("dict[str, Any]", _object(checks.strict_json(reader.compact_json(value))))


def _document(archive: tarfile.TarFile, name: str) -> object:
    member = archive.extractfile(name)
    if member is None:
        raise VariantError("PARENT_DOCUMENT_MISSING")
    with member:
        data = member.read(checks.MAX_REPLY + 1)
    if len(data) > checks.MAX_REPLY:
        raise VariantError("PARENT_DOCUMENT_LIMIT")
    return checks.strict_json(data)


def _metadata(
    archive: tarfile.TarFile,
    parent: reader.Base,
) -> tuple[dict[str, bytes], dict[str, bytes], dict[str, str]]:
    child = _copy_object(parent.config)
    child["config"]["Healthcheck"] = {"Test": ["NONE"]}
    require_variant(parent.config, child)
    config = reader.compact_json(child)
    config_id = reader.sha256_digest(config)
    manifest = _copy_object(parent.manifest)
    if "data" in manifest["config"]:
        raise VariantError("PARENT_INLINE_DESCRIPTOR")
    manifest["config"].update({"digest": config_id, "size": len(config)})
    manifest_data = reader.compact_json(manifest)
    manifest_id = reader.sha256_digest(manifest_data)
    index = _copy_object(_document(archive, "index.json"))
    descriptor = index["manifests"][0]
    if "data" in descriptor:
        raise VariantError("PARENT_INLINE_DESCRIPTOR")
    descriptor.update({"digest": manifest_id, "size": len(manifest_data)})
    docker = _document(archive, "manifest.json")
    if type(docker) is not list or len(docker) != 1:
        raise VariantError("PARENT_DOCKER_MANIFEST")
    row = _copy_object(docker[0])
    row["Config"] = reader.blob_path(config_id)
    documents = {
        "index.json": reader.compact_json(index),
        "manifest.json": reader.compact_json([row]),
        "oci-layout": parent.oci_layout,
    }
    blobs = {config_id: config, manifest_id: manifest_data}
    identities = {
        "config_digest": config_id,
        "manifest_digest": manifest_id,
        "index_sha256": hashlib.sha256(documents["index.json"]).hexdigest(),
        "docker_manifest_sha256": hashlib.sha256(documents["manifest.json"]).hexdigest(),
    }
    return blobs, documents, identities


def write_derivative(
    source: IO[bytes],
    sink: IO[bytes],
    parent: reader.Base,
    budget: Budget,
) -> dict[str, str]:
    """Stream the validated graph to the original output FD, without extracting it."""
    budget.check()
    require_parent(parent.config)
    if len(parent.layers) != LAYER_COUNT or parent.manifest["config"]["digest"] != PARENT_CONFIG:
        raise VariantError("PARENT_GRAPH")
    source.seek(0)
    with tarfile.open(fileobj=source, mode="r:") as archive:
        blobs, documents, identities = _metadata(archive, parent)
        sizes = {layer["digest"]: int(layer["size"]) for layer in parent.layers}
        sizes.update({digest: len(data) for digest, data in blobs.items()})
        output = _ArchiveOutput(sink, budget)
        with tarfile.open(
            fileobj=cast("IO[bytes]", output),
            mode="w",
            format=tarfile.USTAR_FORMAT,
        ) as out:
            out.addfile(reader._directory_member("blobs"))  # noqa: SLF001
            out.addfile(reader._directory_member(reader.BLOB_DIRECTORY))  # noqa: SLF001
            for digest in sorted(sizes, key=reader.digest_hex):
                budget.check()
                info = reader._blob_member(digest, sizes[digest])  # noqa: SLF001
                if digest in blobs:
                    out.addfile(info, io.BytesIO(blobs[digest]))
                    continue
                member = archive.extractfile(reader.blob_path(digest))
                if member is None:
                    raise VariantError("PARENT_BLOB_MISSING")
                with member:
                    limited = _LayerInput(member, budget, sizes[digest])
                    hashed = reader.HashingReader(cast("IO[bytes]", limited))
                    out.addfile(info, cast("IO[bytes]", hashed))
                    if hashed.drain() != digest or hashed.size != sizes[digest]:
                        raise VariantError("LAYER_COPY_CHANGED")
            for name, data in documents.items():
                budget.check()
                mode = reader.LAYOUT_MODE if name == reader.OCI_LAYOUT else reader.DOCUMENT_MODE
                out.addfile(reader._file_member(name, len(data), mode), io.BytesIO(data))  # noqa: SLF001
    budget.check()
    return identities


def build(
    parent_archive: Path,
    destination: Path,
    *,
    expected_source_inputs: Mapping[str, str],
) -> dict[str, object]:
    """Native operation API. Hashes are DATA, never permission or a source receipt."""
    _linux()
    with Budget.start() as budget:
        return _build(parent_archive, destination, expected_source_inputs, budget)


def _build(
    parent_archive: Path,
    destination: Path,
    expected_source_inputs: Mapping[str, str],
    budget: Budget,
) -> dict[str, object]:
    before = source_inputs(expected_source_inputs, budget)
    with held_file(parent_archive) as source:
        if _hash(source, budget) != (PARENT_SHA256, PARENT_SIZE):
            raise VariantError("PINNED_PARENT_ARCHIVE_REQUIRED")
        parent = strict_base(source, PARENT_MANIFEST)
        budget.check()
        require_parent(parent.config)
        free = require_space(destination.absolute().parent)
        owned = OwnedDirectory.create(destination)
        with exclusive_output(owned) as sink:
            identities = write_derivative(source, sink, parent, budget)
            sink.flush()
            os.fsync(sink.fileno())
            digest, size = _hash(sink, budget)
            child = strict_base(sink, identities["manifest_digest"])
            budget.check()
            require_layers(parent, child)
            if _hash(source, budget) != (PARENT_SHA256, PARENT_SIZE):
                raise VariantError("PARENT_ARCHIVE_CHANGED")
            if source_inputs(expected_source_inputs, budget) != before:
                raise VariantError("SOURCE_INPUT_CHANGED")
            if _hash(sink, budget) != (digest, size):
                raise VariantError("CHILD_ARCHIVE_CHANGED")
            original = _output_identity(os.fstat(sink.fileno()))
        _register_export(owned, original, digest, size)
    owned.verify()
    result: dict[str, object] = {
        "format": "si9b.native-metadata-derivative.v1",
        "source_inputs": before,
        "parent_archive_sha256": PARENT_SHA256,
        "parent_archive_bytes": PARENT_SIZE,
        "parent_manifest_digest": PARENT_MANIFEST,
        "parent_config_digest": PARENT_CONFIG,
        **identities,
        "archive_sha256": digest,
        "archive_bytes": size,
        "archive_file": "variant.tar",
        "output_identity": original,
        "layer_count": LAYER_COUNT,
        "layers_sha256": hashlib.sha256(reader.compact_json(parent.layers)).hexdigest(),
        "diff_ids_sha256": hashlib.sha256(
            reader.compact_json(parent.config["rootfs"]["diff_ids"])
        ).hexdigest(),
        "free_bytes_before_generation": free,
    }
    budget.check()
    encoded = json.dumps(result, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    with _exclusive_file(owned, "VARIANT.json") as receipt:
        _ArchiveOutput(receipt, budget).write(encoded)
        receipt.flush()
        os.fsync(receipt.fileno())
        owned.files["VARIANT.json"] = (
            _file_id(receipt),
            hashlib.sha256(encoded).hexdigest(),
            len(encoded),
        )
    owned.verify()
    budget.check()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--source-inputs", required=True, type=Path)
    args = parser.parse_args()
    with held_file(args.source_inputs) as stream:
        data = stream.read(checks.MAX_REPLY + 1)
    if len(data) > checks.MAX_REPLY:
        raise VariantError("SOURCE_INPUT_SET")
    values = checks.strict_json(data)
    if type(values) is not dict or any(
        type(k) is not str or type(v) is not str for k, v in values.items()
    ):
        raise VariantError("SOURCE_INPUT_SET")
    result = build(args.parent, args.out, expected_source_inputs=values)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
