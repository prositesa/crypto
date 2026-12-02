# ruff: noqa: INP001 - existing tests use namespace packages.
"""Real tiny OCI metadata-transform controls; no Docker, product archive or network."""

from __future__ import annotations

import copy
import errno
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import container_checks as checks
from scripts import router_test_image as reader
from scripts.deploy import build_si9b_no_healthcheck as subject

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable
    from pathlib import Path
    from typing import IO


def configuration() -> dict[str, Any]:
    return {
        "architecture": "arm64",
        "os": "linux",
        "config": {
            "Healthcheck": copy.deepcopy(subject.PARENT_HEALTHCHECK),
            "Env": ["FIXTURE=public"],
            "Entrypoint": ["/fixture/entry"],
            "Cmd": None,
            "User": "fixture",
            "WorkingDir": "/fixture",
            "Volumes": {"/fixture-data": {}},
            "StopSignal": "SIGTERM",
            "Labels": {"fixture": "unchanged"},
        },
        "rootfs": {"type": "layers", "diff_ids": ["sha256:" + "1" * 64]},
        "history": [{"created_by": "original fixture", "empty_layer": False}],
        "created": "2026-11-12T00:00:00Z",
    }


def derivative(parent: dict[str, Any]) -> dict[str, Any]:
    child = copy.deepcopy(parent)
    child["config"]["Healthcheck"] = {"Test": ["NONE"]}
    return child


@pytest.mark.parametrize("inherited", [None, ["RUN false"], "", False])
def test_onbuild_refuses_before_any_build(inherited: object) -> None:
    parent = configuration()
    subject.require_parent(parent)
    parent["config"]["OnBuild"] = inherited
    with pytest.raises(subject.VariantError, match="PARENT_ONBUILD"):
        subject.require_parent(parent)
    parent["config"]["OnBuild"] = []
    subject.require_parent(parent)


@pytest.mark.parametrize(
    "healthcheck",
    [
        None,
        {},
        {"Test": []},
        {"Test": ["CMD", "true"]},
        {"Test": ["NONE"], "Interval": 1},
        {"Test": "NONE"},
    ],
)
def test_none_is_exact_not_empty_or_noop(healthcheck: object) -> None:
    parent = configuration()
    child = derivative(parent)
    subject.require_variant(parent, child)
    child["config"]["Healthcheck"] = healthcheck
    with pytest.raises(subject.VariantError, match="VARIANT_HEALTHCHECK"):
        subject.require_variant(parent, child)


@pytest.mark.parametrize(
    "key",
    [
        "Env",
        "Entrypoint",
        "Cmd",
        "User",
        "WorkingDir",
        "Volumes",
        "StopSignal",
        "Labels",
        "OnBuild",
    ],
)
def test_all_other_runtime_configuration_is_held(key: str) -> None:
    parent = configuration()
    child = derivative(parent)
    subject.require_variant(parent, child)
    child["config"][key] = ["changed"]
    with pytest.raises(subject.VariantError, match="RUNTIME_CONFIG_CHANGED"):
        subject.require_variant(parent, child)


@pytest.mark.parametrize(
    "mutation",
    [
        "platform",
        "rootfs",
        "history_prefix",
        "layer_history",
        "extra_history",
        "wrong_history",
        "extra_field",
        "created",
    ],
)
def test_metadata_derivative_refuses_non_healthcheck_change(mutation: str) -> None:
    parent = configuration()
    child = derivative(parent)
    subject.require_variant(parent, child)
    if mutation == "platform":
        child["architecture"] = "amd64"
    elif mutation == "rootfs":
        child["rootfs"]["diff_ids"].append("sha256:" + "2" * 64)
    elif mutation == "history_prefix":
        child["history"][0]["created_by"] = "different"
    elif mutation == "layer_history":
        child["history"][-1]["empty_layer"] = True
    elif mutation == "extra_history":
        child["history"].append(copy.deepcopy(child["history"][-1]))
    elif mutation == "wrong_history":
        child["history"][-1]["created_by"] = "RUN true"
    elif mutation == "created":
        child["created"] = "2026-11-12T00:01:00Z"
    else:
        child["unreviewed"] = True
    with pytest.raises(subject.VariantError):
        subject.require_variant(parent, child)


def _blob(blobs: dict[str, bytes], data: bytes, media: str) -> dict[str, Any]:
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    blobs[reader.blob_path(digest)] = data
    return {"mediaType": media, "digest": digest, "size": len(data)}


def archive_fixture(
    path: Path, *, mutation: str = "none", child: bool = False
) -> tuple[str, str, dict[str, bytes]]:
    """Actual original-reader input: 31 different tiny compressed layers, no product bytes."""
    blobs: dict[str, bytes] = {}
    layers, diff_ids = [], []
    for ordinal in range(subject.LAYER_COUNT):
        raw = io.BytesIO()
        payload = f"synthetic layer {ordinal}".encode("ascii")
        with tarfile.open(fileobj=raw, mode="w") as archive:
            member = tarfile.TarInfo(f"fixture/{ordinal}")
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
        diff_ids.append("sha256:" + hashlib.sha256(raw.getvalue()).hexdigest())
        layers.append(_blob(blobs, gzip.compress(raw.getvalue(), mtime=0), reader.LAYER_TYPE))
    config = configuration()
    config["rootfs"]["diff_ids"] = diff_ids
    if child:
        config = derivative(config)
    config_descriptor = _blob(blobs, json.dumps(config).encode(), checks.OCI_CONFIG)
    manifest = {
        "schemaVersion": 2,
        "mediaType": checks.OCI_MANIFEST,
        "config": config_descriptor,
        "layers": layers,
    }
    manifest_descriptor = _blob(blobs, json.dumps(manifest).encode(), checks.OCI_MANIFEST)
    files = {
        **blobs,
        "index.json": json.dumps(
            {"schemaVersion": 2, "mediaType": checks.OCI_INDEX, "manifests": [manifest_descriptor]}
        ).encode(),
        "oci-layout": b'{"imageLayoutVersion":"1.0.0"}',
        "manifest.json": json.dumps(
            [
                {
                    "Config": reader.blob_path(config_descriptor["digest"]),
                    "Layers": [reader.blob_path(x["digest"]) for x in layers],
                    "RepoTags": None,
                }
            ]
        ).encode(),
    }
    if mutation == "extra":
        files["unexpected"] = b"unknown"
    elif mutation == "blob":
        files[reader.blob_path(layers[0]["digest"])] += b"changed"
    elif mutation == "duplicate_json":
        files["oci-layout"] = b'{"imageLayoutVersion":"1.0.0","imageLayoutVersion":"1.0.0"}'
    with tarfile.open(path, "w") as archive:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
        if mutation == "duplicate":
            member = tarfile.TarInfo("oci-layout")
            member.size = len(files["oci-layout"])
            archive.addfile(member, io.BytesIO(files["oci-layout"]))
        elif mutation == "link":
            member = tarfile.TarInfo("outside")
            member.type, member.linkname = tarfile.SYMTYPE, "../outside"
            archive.addfile(member)
    return manifest_descriptor["digest"], config_descriptor["digest"], files


@pytest.mark.parametrize("mutation", ["extra", "blob", "duplicate_json", "duplicate", "link"])
def test_original_closed_graph_readers_refuse_hostile_archive(
    tmp_path: Path, mutation: str
) -> None:
    good = tmp_path / "good.tar"
    manifest, _, _ = archive_fixture(good)
    with subject.held_file(good) as stream:
        assert len(subject.strict_base(stream, manifest).layers) == 31
    bad = tmp_path / "bad.tar"
    manifest, _, _ = archive_fixture(bad, mutation=mutation)
    with (
        subject.held_file(bad) as stream,
        pytest.raises((checks.ControlError, subject.VariantError)),
    ):
        subject.strict_base(stream, manifest)


@pytest.mark.parametrize("change", ["replace", "unknown", "bytes"])
def test_original_owned_file_identity_and_unknown_entries_hold(tmp_path: Path, change: str) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-synthetic3")
    owned.write("kept", b"original")
    owned.verify()
    if change == "replace":
        (owned.root / "kept").rename(owned.root / "retained-old")
        (owned.root / "kept").write_bytes(b"original")
    elif change == "unknown":
        (owned.root / "unknown").write_bytes(b"keep me")
    else:
        (owned.root / "kept").write_bytes(b"changed")
    with pytest.raises(subject.VariantError):
        owned.verify()
    assert (owned.root / "kept").exists()


def test_workspace_never_overwrites_existing_directory(tmp_path: Path) -> None:
    root = tmp_path / "si9b-nohc-synthetic4"
    root.mkdir()
    sentinel = root / "keep"
    sentinel.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        subject.OwnedDirectory.create(root)
    assert sentinel.read_bytes() == b"existing"


@pytest.mark.parametrize("mutation", ["remove", "reorder", "size", "digest"])
def test_ordered_compressed_layers_are_exact(tmp_path: Path, mutation: str) -> None:
    archive = tmp_path / "synthetic.tar"
    manifest, _, _ = archive_fixture(archive)
    with subject.held_file(archive) as stream:
        parent = subject.strict_base(stream, manifest)
    child = reader.Base(
        copy.deepcopy(parent.manifest),
        derivative(parent.config),
        copy.deepcopy(parent.layers),
        {},
        parent.oci_layout,
    )
    subject.require_layers(parent, child)
    if mutation == "remove":
        child.layers.pop()
    elif mutation == "reorder":
        child.layers.reverse()
    elif mutation == "size":
        child.layers[0]["size"] += 1
    else:
        child.layers[0]["digest"] = "sha256:" + "0" * 64
    with pytest.raises(subject.VariantError, match="LAYER_DESCRIPTORS_CHANGED"):
        subject.require_layers(parent, child)


@pytest.mark.parametrize("free", [5 * 1024**3 - 1, 5 * 1024**3])
def test_original_five_gib_threshold_is_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, free: int
) -> None:
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: SimpleNamespace(free=free))
    if free < 5 * 1024**3:
        with pytest.raises(subject.VariantError, match="FREE_DISK_BELOW_ORIGINAL_FIVE_GIB"):
            subject.require_space(tmp_path)
    else:
        assert subject.require_space(tmp_path) == free
    assert list(tmp_path.iterdir()) == []


def test_dangling_export_link_refuses_before_child_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-outputlink")
    external = tmp_path / "must-not-be-created"
    original_admission = owned.verify

    def admit_then_substitute() -> None:
        original_admission()
        (owned.root / "variant.tar").symlink_to(external)

    monkeypatch.setattr(owned, "verify", admit_then_substitute)
    with pytest.raises((subject.VariantError, FileExistsError)), subject.exclusive_output(owned):
        pytest.fail("must refuse at exclusive creation before child/sink write")
    assert (owned.root / "variant.tar").is_symlink()
    assert not external.exists()


def test_export_registration_cannot_adopt_same_byte_replacement(tmp_path: Path) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-finaljoin")
    with subject.exclusive_output(owned) as sink:
        sink.write(b"original bytes")
        original = subject._output_identity(os.fstat(sink.fileno()))
    path = owned.root / "variant.tar"
    path.rename(owned.root / "retained-original")
    path.write_bytes(b"original bytes")
    digest = hashlib.sha256(b"original bytes").hexdigest()
    with pytest.raises(subject.VariantError, match="ORIGINAL_EXPORT_REPLACED_HOLD"):
        subject._register_export(owned, original, digest, len(b"original bytes"))
    assert "variant.tar" not in owned.files
    assert path.read_bytes() == (owned.root / "retained-original").read_bytes() == b"original bytes"


def _synthetic_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Project synthetic public-source DATA; retain the real builder/archive primitives."""
    root = tmp_path / "public-source"
    root.mkdir()
    names = [*subject.READER_PINS, subject.SCRIPT_PATH]
    actual = {}
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
        actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(subject, "ROOT", root)
    monkeypatch.setattr(subject, "READER_PINS", {name: actual[name] for name in names[:-1]})


def expected_source_inputs() -> dict[str, str]:
    return {
        name: hashlib.sha256((subject.ROOT / name).read_bytes()).hexdigest()
        for name in (*subject.READER_PINS, subject.SCRIPT_PATH)
    }


def pin_fixture(parent: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    _synthetic_source(parent.parent, monkeypatch)
    manifest, config, files = archive_fixture(parent)
    monkeypatch.setattr(subject, "PARENT_MANIFEST", manifest)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    data = parent.read_bytes()
    monkeypatch.setattr(subject, "PARENT_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(subject, "PARENT_SIZE", len(data))
    monkeypatch.setattr(subject, "require_space", lambda _cwd: 5 * 1024**3)
    return files


def test_parent_archive_pin_refuses_before_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _synthetic_source(tmp_path, monkeypatch)
    parent = tmp_path / "synthetic.tar"
    archive_fixture(parent)
    destination = tmp_path / "si9b-nohc-badparent"
    with pytest.raises(subject.VariantError, match="PINNED_PARENT_ARCHIVE_REQUIRED"):
        subject.build(parent, destination, expected_source_inputs=expected_source_inputs())
    assert not destination.exists()


def test_native_stream_roundtrip_preserves_every_original_layer_and_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = tmp_path / "synthetic.tar"
    parent_files = pin_fixture(parent, monkeypatch)
    before = parent.read_bytes()
    destination = tmp_path / "si9b-nohc-native-roundtrip"
    inputs = expected_source_inputs()
    result = subject.build(parent, destination, expected_source_inputs=inputs)
    output = destination / "variant.tar"
    actual = output.read_bytes()
    assert result["archive_sha256"] == hashlib.sha256(actual).hexdigest()
    assert result["archive_bytes"] == len(actual)
    assert result["source_inputs"] == inputs
    assert result["format"] == "si9b.native-metadata-derivative.v1"
    assert "inspection" not in result
    assert "builder" not in result
    assert json.loads((destination / "VARIANT.json").read_text(encoding="utf-8")) == json.loads(
        json.dumps(result)
    )
    with subject.held_file(parent) as source, subject.held_file(output) as sink:
        original = subject.strict_base(source, subject.PARENT_MANIFEST)
        child = subject.strict_base(sink, str(result["manifest_digest"]))
    subject.require_layers(original, child)
    assert child.config == derivative(original.config)
    assert child.config["created"] == original.config["created"]
    assert child.config["history"] == original.config["history"]
    with tarfile.open(output, "r:") as archive:
        files = {}
        for info in archive.getmembers():
            if info.isfile():
                member = archive.extractfile(info)
                assert member is not None
                with member:
                    files[info.name] = member.read()
    layer_paths = {reader.blob_path(row["digest"]) for row in original.layers}
    assert {name: files[name] for name in layer_paths} == {
        name: parent_files[name] for name in layer_paths
    }
    assert set(files) == layer_paths | {
        reader.blob_path(str(result["manifest_digest"])),
        reader.blob_path(str(result["config_digest"])),
        "index.json",
        "manifest.json",
        "oci-layout",
    }
    assert reader.blob_path(subject.PARENT_MANIFEST) not in files
    assert reader.blob_path(subject.PARENT_CONFIG) not in files
    assert files["oci-layout"] == parent_files["oci-layout"]
    index = json.loads(files["index.json"])
    original_index = json.loads(parent_files["index.json"])
    original_index["manifests"][0].update(
        {
            "digest": result["manifest_digest"],
            "size": len(files[reader.blob_path(str(result["manifest_digest"]))]),
        }
    )
    assert index == original_index
    docker = json.loads(files["manifest.json"])
    original_docker = json.loads(parent_files["manifest.json"])
    original_docker[0]["Config"] = reader.blob_path(str(result["config_digest"]))
    assert docker == original_docker
    assert parent.read_bytes() == before


@pytest.mark.parametrize("change", ["missing", "extra", "digest", "reader", "bytes"])
def test_original_source_data_mismatch_refuses_before_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    root = tmp_path / "public-source"
    root.mkdir()
    names = [*subject.READER_PINS, subject.SCRIPT_PATH]
    actual = {}
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
        actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(subject, "ROOT", root)
    monkeypatch.setattr(subject, "READER_PINS", {name: actual[name] for name in names[:-1]})
    with subject.Budget.start() as budget:
        assert subject.source_inputs(actual, budget) == actual
    proposed = dict(actual)
    if change == "missing":
        proposed.pop(names[0])
    elif change == "extra":
        proposed["unknown"] = "1" * 64
    elif change == "digest":
        proposed[names[-1]] = "invalid"
    elif change == "reader":
        proposed[names[0]] = "1" * 64
    else:
        (root / names[-1]).write_bytes(b"changed source")
    out = tmp_path / "si9b-nohc-source-refusal"
    with pytest.raises(subject.VariantError, match=r"SOURCE_INPUT_SET|SOURCE_INPUT_CHANGED"):
        subject.build(tmp_path / "absent-parent.tar", out, expected_source_inputs=proposed)
    assert not out.exists()


@pytest.mark.parametrize("change", ["bytes", "same_byte_replacement"])
def test_parent_changed_after_copy_refuses_acceptance_and_retains_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def write(
        source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget
    ) -> dict[str, str]:
        result = original(source, sink, base, budget)
        if change == "bytes":
            with parent.open("r+b") as changed:
                changed.write(b"X")
        else:
            data = parent.read_bytes()
            parent.rename(tmp_path / "retained-original.tar")
            parent.write_bytes(data)
        return result

    monkeypatch.setattr(subject, "write_derivative", write)
    out = tmp_path / "si9b-nohc-parent-changed"
    with pytest.raises(subject.VariantError, match=r"PARENT_ARCHIVE_CHANGED|INPUT_CHANGED"):
        subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    assert (out / "variant.tar").is_file()
    assert not (out / "VARIANT.json").exists()


def test_generated_blob_corruption_cannot_reach_acceptance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def write(
        source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget
    ) -> dict[str, str]:
        result = original(source, sink, base, budget)
        sink.seek(0)
        with tarfile.open(fileobj=sink, mode="r:") as archive:
            info = archive.getmember(reader.blob_path(base.layers[0]["digest"]))
            offset = info.offset_data
        sink.seek(offset)
        original_byte = sink.read(1)
        sink.seek(offset)
        sink.write(bytes([original_byte[0] ^ 1]))
        return result

    monkeypatch.setattr(subject, "write_derivative", write)
    out = tmp_path / "si9b-nohc-corrupt-child"
    with pytest.raises(checks.ControlError, match="IMAGE_DESCRIPTOR_BINDING"):
        subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    assert (out / "variant.tar").is_file()
    assert not (out / "VARIANT.json").exists()


def test_stream_sink_survives_path_substitution_without_external_write(tmp_path: Path) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-outputswap")
    external = tmp_path / "external-sentinel"
    external.write_bytes(b"unchanged")
    destination = owned.root / "variant.tar"

    def substitute() -> None:
        with subject.exclusive_output(owned) as sink:
            destination.rename(owned.root / "retained-original")
            destination.symlink_to(external)
            sink.write(b"owned bytes")

    with pytest.raises(subject.VariantError, match=r"OUTPUT_FILE_SHAPE|OUTPUT_PATH_REPLACED_HOLD"):
        substitute()
    assert (owned.root / "retained-original").read_bytes() == b"owned bytes"
    assert external.read_bytes() == b"unchanged"


@pytest.mark.parametrize("mode", ["limit", "expired", "short", "success"])
def test_stream_output_bound_deadline_and_physical_short_write(
    mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    class ShortSink(io.BytesIO):
        def write(self, data: Buffer) -> int:
            return super().write(memoryview(data)[:2])

    raw = ShortSink() if mode == "short" else io.BytesIO()
    budget = expired_budget() if mode == "expired" else subject.Budget(threading.Event())
    monkeypatch.setattr(subject, "MAX_ARCHIVE", 10)
    sink = subject._ArchiveOutput(raw, budget)
    if mode in {"short", "success"}:
        assert sink.write(b"0123456789") == 10
        assert raw.getvalue() == b"0123456789"
    else:
        with pytest.raises(subject.VariantError, match=r"ARCHIVE_LIMIT|TRANSFORM_DEADLINE_HOLD"):
            sink.write(b"01234567890")
        assert raw.getvalue() == b""


def test_expired_generation_retains_empty_owned_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path / "synthetic.tar"
    manifest, config, _ = archive_fixture(parent)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-expired-copy")
    with subject.held_file(parent) as source:
        base = subject.strict_base(source, manifest)
        with (
            subject.exclusive_output(owned) as output,
            pytest.raises(subject.VariantError, match="TRANSFORM_DEADLINE_HOLD"),
        ):
            subject.write_derivative(source, output, base, expired_budget())
    assert (owned.root / "variant.tar").read_bytes() == b""
    assert not (owned.root / "VARIANT.json").exists()


def test_layer_copy_reader_bounds_before_delivering_extra_bytes() -> None:
    stream = subject._LayerInput(io.BytesIO(b"12345"), subject.Budget(threading.Event()), 4)
    assert stream.read(3) == b"123"
    with pytest.raises(subject.VariantError, match="LAYER_COPY_SIZE"):
        stream.read(3)


def test_generated_orphan_parent_config_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path / "synthetic.tar"
    parent_files = pin_fixture(parent, monkeypatch)
    out = tmp_path / "si9b-nohc-orphan-check"
    result = subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    modified = tmp_path / "orphan.tar"
    with (
        tarfile.open(out / "variant.tar", "r:") as original,
        tarfile.open(modified, "w") as archive,
    ):
        for info in original.getmembers():
            member = original.extractfile(info) if info.isfile() else None
            archive.addfile(info, member)
            if member is not None:
                member.close()
        name = reader.blob_path(subject.PARENT_CONFIG)
        extra = tarfile.TarInfo(name)
        extra.size = len(parent_files[name])
        archive.addfile(extra, io.BytesIO(parent_files[name]))
    with (
        subject.held_file(modified) as stream,
        pytest.raises(subject.VariantError, match="EXTRA_ARCHIVE_ENTRIES"),
    ):
        subject.strict_base(stream, str(result["manifest_digest"]))


def test_output_copy_limit_keeps_failed_artifacts_without_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def limited(
        source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget
    ) -> dict[str, str]:
        with monkeypatch.context() as local:
            local.setattr(subject, "MAX_ARCHIVE", 1024)
            return original(source, sink, base, budget)

    monkeypatch.setattr(subject, "write_derivative", limited)
    out = tmp_path / "si9b-nohc-copy-limit"
    with pytest.raises(subject.VariantError, match="ARCHIVE_LIMIT"):
        subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    assert (out / "variant.tar").stat().st_size <= 1024
    assert not (out / "VARIANT.json").exists()


def expired_budget() -> subject.Budget:
    expired = threading.Event()
    expired.set()
    return subject.Budget(expired)


def test_real_fifo_refuses_at_nonblocking_open_shape_and_closes_original_fd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "actual-input-fifo"
    os.mkfifo(target, 0o600)
    original_open = os.open
    observed: list[int] = []

    def guarded_original_open(
        path: str | Path,
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        # Refuse an unsafe test launch before it could hang. Successful calls use
        # the actual FIFO and original syscall, with no substituted file result.
        assert path == target
        assert flags & os.O_NONBLOCK
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        observed.append(descriptor)
        return descriptor

    assert vars(subject)["os"] is os
    monkeypatch.setattr(os, "open", guarded_original_open)
    with pytest.raises(subject.VariantError, match="INPUT_FILE_SHAPE"), subject.held_file(target):
        pytest.fail("FIFO must be refused before caller access")
    assert len(observed) == 1
    with pytest.raises(OSError, match=re.escape(os.strerror(errno.EBADF))) as closed:
        os.fstat(observed[0])
    assert closed.value.errno == errno.EBADF
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("outcome", ["success", "body_failure"])
def test_real_timer_expiry_after_body_check_refuses_success_after_retirement(
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    release = threading.Event()
    original_timer = threading.Timer
    timers: list[threading.Timer] = []
    original_failure = LookupError("original body failure")

    def timer(interval: int, function: Callable[[], None]) -> threading.Timer:
        assert interval == subject.BUILD_SECONDS

        def fire_after_body_check() -> None:
            if release.wait(30):
                function()

        actual = original_timer(0, fire_after_body_check)
        timers.append(actual)
        return actual

    def operation() -> None:
        with subject.Budget.start() as budget:
            budget.check()
            release.set()
            assert budget.expired.wait(30)
            # No caller recheck: the context must refuse this late expiry after
            # retiring the original actual Timer, before returning success.
            if outcome == "body_failure":
                raise original_failure

    assert vars(subject)["threading"] is threading
    monkeypatch.setattr(threading, "Timer", timer)
    if outcome == "body_failure":
        with pytest.raises(LookupError) as caught:
            operation()
        assert caught.value is original_failure
    else:
        with pytest.raises(subject.VariantError, match="TRANSFORM_DEADLINE_HOLD"):
            operation()
    assert len(timers) == 1
    assert not timers[0].is_alive()


def test_si9b_no_healthcheck_pins_its_subject_constants() -> None:
    assert checks.OCI_MANIFEST == "application/vnd.oci.image.manifest.v1+json"
    assert subject.BUILD_SECONDS == 600
    assert subject.LAYER_COUNT == 31
    assert subject.READER_PINS == {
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
    assert subject.SCRIPT_PATH == "scripts/deploy/build_si9b_no_healthcheck.py"
