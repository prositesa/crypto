from pathlib import Path
import ast
import subprocess

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-si9-no-inherited-healthcheck')
NAME = 'tests/unit/deploy/test_si9b_no_healthcheck.py'
old = subprocess.check_output(['git', 'show', '79c78ac1:' + NAME], cwd=W).decode('utf-8')
tree = ast.parse(old)
lines = old.splitlines(keepends=True)
def retained(name):
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    first = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return ''.join(lines[first-1:node.end_lineno]).rstrip() + '\n\n\n'

text = '''# ruff: noqa: INP001 - existing tests use namespace packages.
"""Real tiny OCI metadata-transform controls; no Docker, product archive or network."""

from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import os
import shutil
import tarfile
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from scripts import container_checks as checks
from scripts import router_test_image as reader
from scripts.deploy import build_si9b_no_healthcheck as subject

if TYPE_CHECKING:
    from pathlib import Path
    from typing import IO


'''
text += retained('configuration')
text += '''def derivative(parent: dict[str, Any]) -> dict[str, Any]:
    child = copy.deepcopy(parent)
    child["config"]["Healthcheck"] = {"Test": ["NONE"]}
    return child


'''
for name in ['test_onbuild_refuses_before_any_build', 'test_none_is_exact_not_empty_or_noop', 'test_all_other_runtime_configuration_is_held']:
    text += retained(name)
piece = retained('test_metadata_derivative_refuses_non_healthcheck_change')
piece = piece.replace('"extra_field",', '"extra_field",\n        "created",')
piece = piece.replace('child["history"][-1]["empty_layer"] = False', 'child["history"][-1]["empty_layer"] = True')
piece = piece.replace('    else:\n        child["unreviewed"]', '    elif mutation == "created":\n        child["created"] = "2026-11-12T00:01:00Z"\n    else:\n        child["unreviewed"]')
text += piece
for name in ['_blob', 'archive_fixture', 'test_original_closed_graph_readers_refuse_hostile_archive', 'test_original_owned_file_identity_and_unknown_entries_hold', 'test_workspace_never_overwrites_existing_directory', 'test_ordered_compressed_layers_are_exact', 'test_original_five_gib_threshold_is_retained', 'test_dangling_export_link_refuses_before_child_write', 'test_export_registration_cannot_adopt_same_byte_replacement']:
    text += retained(name)

text += '''def expected_source_inputs() -> dict[str, str]:
    return {
        name: hashlib.sha256((subject.ROOT / name).read_bytes()).hexdigest()
        for name in (*subject.READER_PINS, subject.SCRIPT_PATH)
    }


def pin_fixture(parent: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    manifest, config, files = archive_fixture(parent)
    monkeypatch.setattr(subject, "PARENT_MANIFEST", manifest)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    data = parent.read_bytes()
    monkeypatch.setattr(subject, "PARENT_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(subject, "PARENT_SIZE", len(data))
    monkeypatch.setattr(subject, "require_space", lambda _cwd: 5 * 1024**3)
    return files


def test_parent_archive_pin_refuses_before_workspace(tmp_path: Path) -> None:
    parent = tmp_path / "synthetic.tar"
    archive_fixture(parent)
    destination = tmp_path / "si9b-nohc-badparent"
    with pytest.raises(subject.VariantError, match="PINNED_PARENT_ARCHIVE_REQUIRED"):
        subject.build(parent, destination, expected_source_inputs=expected_source_inputs())
    assert not destination.exists()


def test_native_stream_roundtrip_preserves_every_original_layer_and_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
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
    assert "inspection" not in result and "builder" not in result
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
        "index.json", "manifest.json", "oci-layout",
    }
    assert reader.blob_path(subject.PARENT_MANIFEST) not in files
    assert reader.blob_path(subject.PARENT_CONFIG) not in files
    assert files["oci-layout"] == parent_files["oci-layout"]
    index = json.loads(files["index.json"])
    original_index = json.loads(parent_files["index.json"])
    original_index["manifests"][0].update({
        "digest": result["manifest_digest"],
        "size": len(files[reader.blob_path(str(result["manifest_digest"]))]),
    })
    assert index == original_index
    docker = json.loads(files["manifest.json"])
    original_docker = json.loads(parent_files["manifest.json"])
    original_docker[0]["Config"] = reader.blob_path(str(result["config_digest"]))
    assert docker == original_docker
    assert parent.read_bytes() == before


@pytest.mark.parametrize("change", ["missing", "extra", "digest", "reader", "bytes"])
def test_original_source_data_mismatch_refuses_before_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str,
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
    assert subject.source_inputs(actual, subject.Budget.start()) == actual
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
    with pytest.raises(subject.VariantError, match="SOURCE_INPUT_SET|SOURCE_INPUT_CHANGED"):
        subject.build(tmp_path / "absent-parent.tar", out, expected_source_inputs=proposed)
    assert not out.exists()


@pytest.mark.parametrize("change", ["bytes", "same_byte_replacement"])
def test_parent_changed_after_copy_refuses_acceptance_and_retains_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str,
) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def write(source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget) -> dict[str, str]:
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
    with pytest.raises(subject.VariantError, match="PARENT_ARCHIVE_CHANGED|INPUT_CHANGED"):
        subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    assert (out / "variant.tar").is_file()
    assert not (out / "VARIANT.json").exists()


def test_generated_blob_corruption_cannot_reach_acceptance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def write(source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget) -> dict[str, str]:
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
    with pytest.raises(subject.VariantError, match=r"OUTPUT_FILE_SHAPE|OUTPUT_PATH_REPLACED_HOLD"):
        with subject.exclusive_output(owned) as sink:
            destination.rename(owned.root / "retained-original")
            destination.symlink_to(external)
            sink.write(b"owned bytes")
    assert (owned.root / "retained-original").read_bytes() == b"owned bytes"
    assert external.read_bytes() == b"unchanged"


@pytest.mark.parametrize("mode", ["limit", "expired", "short", "success"])
def test_stream_output_bound_deadline_and_physical_short_write(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    class ShortSink(io.BytesIO):
        def write(self, data: bytes) -> int:
            return super().write(data[:2])

    raw = ShortSink() if mode == "short" else io.BytesIO()
    budget = subject.Budget(0) if mode == "expired" else subject.Budget.start()
    monkeypatch.setattr(subject, "MAX_ARCHIVE", 10)
    sink = subject._ArchiveOutput(raw, budget)
    if mode in {"short", "success"}:
        assert sink.write(b"0123456789") == 10
        assert raw.getvalue() == b"0123456789"
    else:
        with pytest.raises(subject.VariantError, match="ARCHIVE_LIMIT|TRANSFORM_DEADLINE_HOLD"):
            sink.write(b"01234567890")
        assert raw.getvalue() == b""


def test_expired_generation_retains_empty_owned_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parent = tmp_path / "synthetic.tar"
    manifest, config, _ = archive_fixture(parent)
    monkeypatch.setattr(subject, "PARENT_CONFIG", config)
    owned = subject.OwnedDirectory.create(tmp_path / "si9b-nohc-expired-copy")
    with subject.held_file(parent) as source:
        base = subject.strict_base(source, manifest)
        with subject.exclusive_output(owned) as output:
            with pytest.raises(subject.VariantError, match="TRANSFORM_DEADLINE_HOLD"):
                subject.write_derivative(source, output, base, subject.Budget(0))
    assert (owned.root / "variant.tar").read_bytes() == b""
    assert not (owned.root / "VARIANT.json").exists()


def test_layer_copy_reader_bounds_before_delivering_extra_bytes() -> None:
    stream = subject._LayerInput(io.BytesIO(b"12345"), subject.Budget.start(), 4)
    assert stream.read(3) == b"123"
    with pytest.raises(subject.VariantError, match="LAYER_COPY_SIZE"):
        stream.read(3)


def test_generated_orphan_parent_config_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parent = tmp_path / "synthetic.tar"
    parent_files = pin_fixture(parent, monkeypatch)
    out = tmp_path / "si9b-nohc-orphan-check"
    result = subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    modified = tmp_path / "orphan.tar"
    with tarfile.open(out / "variant.tar", "r:") as original, tarfile.open(modified, "w") as archive:
        for info in original.getmembers():
            member = original.extractfile(info) if info.isfile() else None
            archive.addfile(info, member)
            if member is not None:
                member.close()
        name = reader.blob_path(subject.PARENT_CONFIG)
        extra = tarfile.TarInfo(name)
        extra.size = len(parent_files[name])
        archive.addfile(extra, io.BytesIO(parent_files[name]))
    with subject.held_file(modified) as stream:
        with pytest.raises(subject.VariantError, match="EXTRA_ARCHIVE_ENTRIES"):
            subject.strict_base(stream, str(result["manifest_digest"]))


def test_output_copy_limit_keeps_failed_artifacts_without_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parent = tmp_path / "synthetic.tar"
    pin_fixture(parent, monkeypatch)
    original = subject.write_derivative

    def limited(source: IO[bytes], sink: IO[bytes], base: reader.Base, budget: subject.Budget) -> dict[str, str]:
        monkeypatch.setattr(subject, "MAX_ARCHIVE", 1024)
        return original(source, sink, base, budget)

    monkeypatch.setattr(subject, "write_derivative", limited)
    out = tmp_path / "si9b-nohc-copy-limit"
    with pytest.raises(subject.VariantError, match="ARCHIVE_LIMIT|INPUT_FILE_SHAPE"):
        subject.build(parent, out, expected_source_inputs=expected_source_inputs())
    assert (out / "variant.tar").stat().st_size <= 1024
    assert not (out / "VARIANT.json").exists()
'''
(W/NAME).write_text(text,encoding='utf-8',newline='\n')
print('native controls authored; runtime UNRUN')
