# ruff: noqa: INP001 - existing tests use namespace packages.
"""Synthetic controls only: no Docker, actual image, protected file or router access."""

from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import container_checks as checks
from scripts import router_test_image as reader
from scripts.deploy import build_si9b_no_healthcheck as subject

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Sequence
    from pathlib import Path
    from typing import BinaryIO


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
    child["created"] = "2026-11-12T00:01:00Z"
    child["history"].append(
        {
            "created_by": subject.NONE_HISTORY,
            "comment": "buildkit.dockerfile.v0",
            "empty_layer": True,
            "created": "2026-11-12T00:01:00Z",
        }
    )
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
        child["history"][-1]["empty_layer"] = False
    elif mutation == "extra_history":
        child["history"].append(copy.deepcopy(child["history"][-1]))
    elif mutation == "wrong_history":
        child["history"][-1]["created_by"] = "RUN true"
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


def test_parent_archive_pin_refuses_before_workspace_or_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "synthetic.tar"
    archive_fixture(source)
    monkeypatch.setattr(subject, "source_identity", lambda _head: {"fixture": "unchanged"})
    destination = tmp_path / "si9b-nohc-synthetic1"
    with pytest.raises(subject.VariantError, match="PINNED_PARENT_ARCHIVE_REQUIRED"):
        subject.build(source, destination, source_head="1" * 40)
    assert not destination.exists()


def test_materialization_copies_exact_graph_not_rootfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "synthetic.tar"
    manifest, config, files = archive_fixture(source)
    monkeypatch.setattr(subject, "PARENT_MANIFEST", manifest)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-synthetic2")
    with subject.held_file(source) as stream:
        parent = subject.strict_base(stream, manifest)
        subject.materialize(stream, parent, owned)
    owned.verify()
    assert (
        owned.root / "context/Dockerfile"
    ).read_bytes() == b"FROM si9b-parent\nHEALTHCHECK NONE\n"
    assert (owned.root / "context/.dockerignore").read_bytes() == b"*\n!Dockerfile\n"
    copied = {
        p.relative_to(owned.root / "parent").as_posix(): p.read_bytes()
        for p in (owned.root / "parent").rglob("*")
        if p.is_file()
    }
    assert copied == {name: data for name, data in files.items() if name != "manifest.json"}
    assert not (owned.root / "fixture").exists()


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


def test_exact_offline_build_has_no_image_execution_or_registry_fallback() -> None:
    assert subject.build_argv("trader-si9-nohc:fixture") == (
        "docker",
        "buildx",
        "build",
        "--builder",
        "desktop-linux",
        "--platform",
        "linux/arm64",
        "--provenance=false",
        "--sbom=false",
        "--network=none",
        "--load",
        "--build-context",
        "si9b-parent=oci-layout://./parent@sha256:64914377bd71727b8593c6aa3ee42f81e2477600fdae20064e45ef163e94fbd4",
        "--tag",
        "trader-si9-nohc:fixture",
        "context",
    )
    assert subject.RECIPE == b"FROM si9b-parent\nHEALTHCHECK NONE\n"


def test_failed_build_never_runs_inspect_save_or_acceptance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-synthetic5")
    calls: list[tuple[str, ...]] = []

    def command(
        argv: Sequence[str], _cwd: Path, *, timeout: int = subject.COMMAND_SECONDS
    ) -> bytes:
        calls.append(tuple(argv))
        if argv[1] == "buildx":
            assert timeout == subject.BUILD_SECONDS
            raise subject.VariantError("ACTUAL_BUILD_FAILURE_FIXTURE")
        return b""

    monkeypatch.setattr(subject, "_command", command)
    base = reader.Base({}, configuration(), [], {}, b"")
    with pytest.raises(subject.VariantError, match="ACTUAL_BUILD_FAILURE_FIXTURE"):
        subject._build_child(owned, base)
    assert len(calls) == 2
    assert calls[-1][1:3] == ("buildx", "build")
    assert not (owned.root / "variant.tar").exists()


def test_command_failure_does_not_expose_output(tmp_path: Path) -> None:
    with pytest.raises(subject.VariantError, match=r"^COMMAND_FAILED_HOLD:17$") as caught:
        subject._command(
            (
                sys.executable,
                "-I",
                "-S",
                "-c",
                "import sys;print('DO_NOT_PRINT');sys.stderr.write('DO_NOT_PRINT');sys.exit(17)",
            ),
            tmp_path,
        )
    assert caught.value.owned_retired
    assert "DO_NOT_PRINT" not in str(caught.value)


@pytest.mark.parametrize("mutation", ["error", "driver", "version", "node", "platform"])
def test_builder_facts_require_actual_supported_single_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    original = (
        b"Name: desktop-linux\nDriver: docker\nNodes:\nName: desktop-linux\n"
        b"Status: running\nBuildKit version: v0.34.0\nPlatforms: linux/amd64, linux/arm64\n"
    )
    text = original
    calls: list[tuple[str, ...]] = []

    def command(argv: Sequence[str], _cwd: Path, *, timeout: int) -> bytes:
        assert timeout == 20
        calls.append(tuple(argv))
        if argv[-1] == "version":
            return b"github.com/docker/buildx v0.38.1 0dbe87f36ed472fe36b6796c3f70b4210a731fc5\n"
        return text

    monkeypatch.setattr(subject, "_command", command)
    assert subject.builder_facts(tmp_path)["driver"] == "docker"
    if mutation == "error":
        text += b"Error: actual failure\n"
    elif mutation == "driver":
        text = text.replace(b"Driver: docker", b"Driver: docker-container")
    elif mutation == "version":
        text = text.replace(b"v0.34.0", b"v0.34.1")
    elif mutation == "node":
        text += b"Name: additional-node\n"
    else:
        text = text.replace(b", linux/arm64", b"")
    with pytest.raises(subject.VariantError, match="BUILDER_UNQUALIFIED"):
        subject.builder_facts(tmp_path)
    assert all("--bootstrap" not in call for call in calls)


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


def test_full_synthetic_build_uses_actual_readers_and_child_oracle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path / "parent.tar"
    manifest, config, _ = archive_fixture(parent)
    child = tmp_path / "child.tar"
    child_manifest, _, _ = archive_fixture(child, child=True)
    parent_bytes, child_bytes = parent.read_bytes(), child.read_bytes()
    monkeypatch.setattr(subject, "PARENT_MANIFEST", manifest)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    monkeypatch.setattr(subject, "PARENT_SHA256", hashlib.sha256(parent_bytes).hexdigest())
    monkeypatch.setattr(subject, "PARENT_SIZE", len(parent_bytes))
    monkeypatch.setattr(subject, "source_identity", lambda _head: {"synthetic_source": "unchanged"})
    monkeypatch.setattr(subject, "builder_facts", lambda _cwd: {"synthetic_builder": "not actual"})
    monkeypatch.setattr(subject, "require_space", lambda _cwd: 5 * 1024**3)
    with subject.held_file(child) as stream:
        child_base = subject.strict_base(stream, child_manifest)
    with tarfile.open(child) as archive:
        member = archive.extractfile("index.json")
        assert member is not None
        with member:
            descriptor = json.loads(member.read())["manifests"][0]
    inspection = {
        "Id": child_manifest,
        "Os": "linux",
        "Architecture": "arm64",
        "RootFS": {"Type": "layers", "Layers": child_base.config["rootfs"]["diff_ids"]},
        "Descriptor": descriptor,
    }
    calls: list[tuple[str, ...]] = []

    def command(argv: Sequence[str], cwd: Path, *, timeout: int = subject.COMMAND_SECONDS) -> bytes:
        calls.append(tuple(argv))
        assert cwd.name == "si9b-nohc-synthetic6"
        assert timeout in {subject.COMMAND_SECONDS, subject.BUILD_SECONDS}
        if argv[1:3] == ("image", "inspect"):
            return json.dumps(inspection).encode()
        return b""

    def stream_command(argv: Sequence[str], cwd: Path, sink: BinaryIO) -> None:
        calls.append(tuple(argv))
        assert tuple(argv) == ("docker", "image", "save", child_manifest)
        assert os.fstat(sink.fileno()).st_ino == (cwd / "variant.tar").stat().st_ino
        assert (cwd / "variant.tar").exists()
        assert sink.write(child_bytes) == len(child_bytes)

    monkeypatch.setattr(subject, "_command", command)
    monkeypatch.setattr(subject, "_stream_command", stream_command)
    destination = tmp_path / "si9b-nohc-synthetic6"
    actual = subject.build(parent, destination, source_head="1" * 40)
    assert actual["archive_sha256"] == hashlib.sha256(child_bytes).hexdigest()
    assert actual["archive_bytes"] == len(child_bytes)
    assert json.loads((destination / "VARIANT.json").read_text(encoding="utf-8")) == actual
    assert sum(call[1:3] == ("buildx", "build") for call in calls) == 1
    assert sum(call[1:3] == ("image", "save") for call in calls) == 1
    assert parent.read_bytes() == parent_bytes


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


SYNTHETIC_TIMEOUT = 10


def test_live_noisy_child_is_refused_before_unbounded_capture(tmp_path: Path) -> None:
    command = (
        sys.executable,
        "-I",
        "-S",
        "-c",
        "import os;block=b'x'*16384\nwhile True: os.write(1,block)",
    )
    with pytest.raises(subject.VariantError, match="COMMAND_OUTPUT_LIMIT_HOLD") as caught:
        subject._run_command(command, tmp_path, timeout=SYNTHETIC_TIMEOUT)
    assert subject.MAX_OUTPUT < caught.value.stdout_bytes <= subject.MAX_OUTPUT + subject.PIPE_CHUNK
    assert caught.value.owned_retired


def test_descendant_retaining_pipes_retires_in_the_original_owner(tmp_path: Path) -> None:
    marker = tmp_path / "descendant-started"
    descendant = (
        "import pathlib,threading;pathlib.Path("
        + repr(str(marker))
        + ").write_text('started',encoding='utf-8');threading.Event().wait(60)"
    )
    direct = (
        "import subprocess,sys;subprocess.Popen([sys.executable,'-I','-S','-c',"
        + repr(descendant)
        + "])"
    )
    outer_expired = threading.Event()
    watchdog = threading.Timer(SYNTHETIC_TIMEOUT + subject.RETIRE_SECONDS + 5, outer_expired.set)
    watchdog.start()
    try:
        with pytest.raises(subject.VariantError, match="COMMAND_TIMEOUT_HOLD") as caught:
            subject._run_command(
                (sys.executable, "-I", "-S", "-c", direct), tmp_path, timeout=SYNTHETIC_TIMEOUT
            )
        assert marker.read_text(encoding="utf-8") == "started"
        assert caught.value.owned_retired
        assert not outer_expired.is_set()
    finally:
        watchdog.cancel()
        watchdog.join()


def test_assignment_refusal_never_releases_original_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "must-not-exist"
    kind = subject._WindowsJob if sys.platform == "win32" else subject._LinuxSession

    def refuse(_self: object, _process: subprocess.Popen[bytes]) -> None:
        raise subject.VariantError("ASSIGNMENT_FIXTURE_REFUSAL")

    monkeypatch.setattr(kind, "assign", refuse)
    with pytest.raises(subject.VariantError, match="ASSIGNMENT_FIXTURE_REFUSAL") as caught:
        subject._run_command(
            (
                sys.executable,
                "-I",
                "-S",
                "-c",
                "from pathlib import Path;Path(" + repr(str(marker)) + ").touch()",
            ),
            tmp_path,
            timeout=SYNTHETIC_TIMEOUT,
        )
    assert not marker.exists()
    assert caught.value.owned_retired


def test_live_capture_returns_exact_stdout_bytes(tmp_path: Path) -> None:
    actual = subject._run_command(
        (
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import os;os.write(1,bytes(range(256)));os.write(2,b'ignored')",
        ),
        tmp_path,
        timeout=SYNTHETIC_TIMEOUT,
    )
    assert actual == bytes(range(256))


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


def test_stream_sink_survives_path_substitution_without_external_write(tmp_path: Path) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-outputswap")
    external = tmp_path / "external-sentinel"
    external.write_bytes(b"unchanged")
    destination = owned.root / "variant.tar"
    if sys.platform == "win32":
        with subject.exclusive_output(owned) as sink:
            with pytest.raises(PermissionError):
                destination.rename(owned.root / "retained-original")
            sink.write(b"owned bytes")
    else:

        def replace_path() -> None:
            with subject.exclusive_output(owned) as sink:
                destination.rename(owned.root / "retained-original")
                destination.symlink_to(external)
                sink.write(b"owned bytes")

        with pytest.raises(
            subject.VariantError, match=r"OUTPUT_FILE_SHAPE|OUTPUT_PATH_REPLACED_HOLD"
        ):
            replace_path()
        assert (owned.root / "retained-original").read_bytes() == b"owned bytes"
    assert external.read_bytes() == b"unchanged"


@pytest.mark.parametrize("mode", ["success", "overflow", "failure"])
def test_live_stream_writes_only_held_sink_and_enforces_limit(tmp_path: Path, mode: str) -> None:
    owned = subject.OwnedDirectory.create(tmp_path / ("si9b-nohc-stream-" + mode))
    count = 100 if mode != "overflow" else 1024
    code = (
        "import os,sys;os.write(1,b'x'*"
        + str(count)
        + ");sys.exit("
        + ("17" if mode == "failure" else "0")
        + ")"
    )
    with subject.exclusive_output(owned) as sink:
        if mode == "success":
            subject._run_command(
                (sys.executable, "-I", "-S", "-c", code),
                tmp_path,
                timeout=SYNTHETIC_TIMEOUT,
                sink=sink,
                stdout_limit=100,
            )
        else:
            expected = (
                "COMMAND_OUTPUT_LIMIT_HOLD" if mode == "overflow" else "COMMAND_FAILED_HOLD:17"
            )
            with pytest.raises(subject.VariantError, match=expected) as caught:
                subject._run_command(
                    (sys.executable, "-I", "-S", "-c", code),
                    tmp_path,
                    timeout=SYNTHETIC_TIMEOUT,
                    sink=sink,
                    stdout_limit=100,
                )
            assert caught.value.owned_retired
    actual = (owned.root / "variant.tar").read_bytes()
    assert len(actual) <= 100
    if mode == "success":
        assert actual == b"x" * 100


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
