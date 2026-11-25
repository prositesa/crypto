# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""L10 synthetic bytes and real temporary files; no install, Docker, Git or provider calls."""

from __future__ import annotations

import base64
import copy
import csv
import hashlib
import importlib.metadata
import io
import json
import os
import stat
import struct
import subprocess
import sys
import tarfile
import zipfile
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from deploy.router import release_manifest as rm
from scripts.deploy import build_bundle as build
from tests.conftest import PROJECT_ROOT

EPOCH = 1767225600
PROJECT_NAME = "trader_desktop-0.0.0.dev0-py3-none-any.whl"
TARGET = rm.Target("cp314", "manylinux_2_41_aarch64")
SOURCE = b'VALUE = "synthetic-package-byte"\n'
PYPROJECT = b"""[build-system]
requires = ["setuptools==84.0.0"]
build-backend = "setuptools.build_meta"
[project]
name = "trader-desktop"
version = "0.0.0.dev0"
requires-python = ">=3.14,<3.15"
dependencies = ["dep-a==1.0", "dep-b==1.0"]
"""

type Inputs = tuple[rm.ReleaseSpec, build.Snapshot, tuple[str, bytes], bytes, dict[str, bytes]]


def wheel(name: str, *, payload: dict[str, bytes] | None = None, project: bool = False) -> bytes:
    parts = name.removesuffix(".whl").split("-")
    directory = parts[0] + "-" + parts[1] + ".dist-info"
    metadata = (
        "Metadata-Version: 2.4\nName: "
        + parts[0].replace("_", "-")
        + "\nVersion: "
        + parts[1]
        + "\n"
    )
    if project:
        metadata += (
            "Requires-Python: <3.15,>=3.14\nRequires-Dist: dep-a==1.0\nRequires-Dist: dep-b==1.0\n"
        )
    metadata += "\n"
    wheel_metadata = (
        "Wheel-Version: 1.0\nGenerator: synthetic-unit-fixture\nRoot-Is-Purelib: true\n"
    )
    for python in parts[-3].split("."):
        for abi in parts[-2].split("."):
            for platform in parts[-1].split("."):
                wheel_metadata += f"Tag: {python}-{abi}-{platform}\n"
    files = dict(payload or {})
    files[directory + "/METADATA"] = metadata.encode()
    files[directory + "/WHEEL"] = wheel_metadata.encode()
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for path, content in sorted(files.items()):
        hashed = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
        writer.writerow((path, "sha256=" + hashed, str(len(content))))
    writer.writerow((directory + "/RECORD", "", ""))
    files[directory + "/RECORD"] = record.getvalue().encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path, content in sorted(files.items()):
            info = zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, content)
    return stream.getvalue()


def inputs() -> Inputs:
    files = {"pyproject.toml": PYPROJECT, "src/trader/example.py": SOURCE}
    project = wheel(PROJECT_NAME, payload={"trader/example.py": SOURCE}, project=True)
    dependencies = {
        name + "-1.0-py3-none-any.whl": wheel(name + "-1.0-py3-none-any.whl")
        for name in ("dep_a", "dep_b")
    }
    lines = ["--only-binary=:all:", "--require-hashes"]
    for name, content in dependencies.items():
        lines.append(
            name.split("-")[0].replace("_", "-") + "==1.0 --hash=sha256:" + rm.digest(content)
        )
    lock = ("\n".join(lines) + "\n").encode()
    files[rm.LOCK_NAME] = lock
    snapshot = build.snapshot_of(files, "a" * 40, dirty=False)
    spec = rm.ReleaseSpec(
        "trader-desktop",
        "0.0.0.dev0",
        snapshot.identity,
        EPOCH,
        TARGET,
        "0.2.0",
        (rm.SchemaRange("core.db", 0, 2), rm.SchemaRange("market.db", 0, 3)),
    )
    return spec, snapshot, (PROJECT_NAME, project), lock, dependencies


def bundle() -> bytes:
    return build.pack_bundle(*inputs())


def members(data: bytes) -> list[tuple[tarfile.TarInfo, bytes]]:
    result = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for info in archive.getmembers():
            handle = archive.extractfile(info)
            assert handle is not None
            result.append((copy.copy(info), handle.read()))
    return result


def tar(rows: list[tuple[tarfile.TarInfo, bytes]]) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for info, content in rows:
            archive.addfile(info, io.BytesIO(content))
    return stream.getvalue()


def document_rows(data: bytes) -> tuple[list[tuple[tarfile.TarInfo, bytes]], dict[str, Any]]:
    rows = members(data)
    document = json.loads(next(content for info, content in rows if info.name == "manifest.json"))
    return rows, cast("dict[str, Any]", document)


def replace_document(rows: list[tuple[tarfile.TarInfo, bytes]], document: dict[str, Any]) -> bytes:
    data = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    updated = []
    for info, content in rows:
        replacement = content
        if info.name == "manifest.json":
            info.size = len(data)
            replacement = data
        updated.append((info, replacement))
    return tar(updated)


def test_two_packs_are_identical_with_reordered_snapshot_and_wheelhouse() -> None:
    spec, snapshot, project, lock, dependencies = inputs()
    second_snapshot = build.snapshot_of(dict(reversed(snapshot.files)), "a" * 40, dirty=False)
    first = build.pack_bundle(spec, snapshot, project, lock, dependencies)
    second = build.pack_bundle(
        spec, second_snapshot, project, lock, dict(reversed(tuple(dependencies.items())))
    )
    assert first == second
    assert hashlib.sha256(first).digest() == hashlib.sha256(second).digest()
    checked = rm.validate_bundle(first)
    assert checked.spec.source.tree_sha256 == snapshot.identity.tree_sha256
    assert checked.spec.built_utc == "2026-01-01T00:00:00Z"
    rows = members(first)
    assert [info.name for info, _ in rows] == sorted(info.name for info, _ in rows)
    assert all(
        (info.uid, info.gid, info.mode, info.mtime) == (0, 0, 0o644, EPOCH) for info, _ in rows
    )
    assert not any(
        word in checked.document() for word in ("READY", "services", "activate", "attestation")
    )


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "nested/file", "back\\slash", ".", "..", "bad\nname"]
)
def test_archive_refuses_nonflat_names_without_extracting(name: str) -> None:
    rows = members(bundle())
    rows[0][0].name = name
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(tar(rows))


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE]
)
def test_archive_refuses_links_and_special_members(kind: bytes) -> None:
    rows = members(bundle())
    info = rows[0][0]
    info.type, info.linkname, info.size = kind, "manifest.json", 0
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(tar(rows))


def test_duplicate_extra_truncated_compressed_and_bad_checksum_archives_are_refused() -> None:
    original = bundle()
    rows = members(original)
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(tar([*rows, rows[0]]))
    extra = tarfile.TarInfo("unexpected.txt")
    extra.mode, extra.mtime, extra.size = 0o644, EPOCH, 1
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(tar([*rows, (extra, b"x")]))
    for broken in (original[:-1], original[:512], b"\x1f\x8b" + original):
        with pytest.raises(rm.BundleError):
            rm.validate_bundle(broken)
    corrupt = bytearray(original)
    corrupt[0] ^= 1
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(bytes(corrupt))


def test_declared_member_and_whole_archive_caps_fail_before_large_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    info = tarfile.TarInfo("oversized.whl")
    info.size, info.mode, info.mtime = rm.MAX_MEMBER + 1, 0o644, EPOCH
    forged = info.tobuf(format=tarfile.USTAR_FORMAT) + bytes(1024)
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(forged)
    data = bundle()
    monkeypatch.setattr(rm, "MAX_BUNDLE", len(data) - 1)
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(data)


@pytest.mark.parametrize(
    "fault",
    [
        "format-bool",
        "extra",
        "bad-time",
        "missing-schema",
        "reverse-schema",
        "dirty-commit",
        "ABI",
        "target-arch",
        "wheel-hash",
    ],
)
def test_manifest_refuses_inconsistent_required_fields(fault: str) -> None:
    rows, document = document_rows(bundle())
    if fault == "format-bool":
        document["format"] = True
    elif fault == "extra":
        document["READY"] = True
    elif fault == "bad-time":
        document["built_utc"] = "2025-01-01T00:00:00Z"
    elif fault == "missing-schema":
        del document["schemas"]["core.db"]
    elif fault == "reverse-schema":
        document["schemas"]["core.db"] = {"min": 3, "max": 2}
    elif fault == "dirty-commit":
        document["source"]["dirty"] = True
    elif fault == "ABI":
        document["target"]["python"] = "cp315"
    elif fault == "target-arch":
        document["target"]["platform"] = "manylinux_2_41_x86_64"
    else:
        document["wheels"][0]["sha256"] = "0" * 64
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(replace_document(rows, document))


def test_json_duplicates_nonfinite_and_oversize_are_refused() -> None:
    manifest = rm.validate_bundle(bundle()).to_bytes()
    duplicate = manifest.replace(b'{"', b'{"format":1,"', 1)
    for data in (duplicate, b'{"format":NaN}', b" " * (rm.MAX_MANIFEST + 1)):
        with pytest.raises(rm.BundleError):
            rm.parse_manifest(data)


def test_receiver_image_and_schema_compatibility_require_actual_explicit_inputs() -> None:
    checked = rm.validate_bundle(bundle())
    rm.check_compatibility(checked, "0.2.0", TARGET, {"core.db": 2, "market.db": 3})
    for image, target, schemas in (
        ("0.1.2", TARGET, {"core.db": 1, "market.db": 1}),
        ("0.2.0", rm.Target("cp314", "manylinux_2_17_aarch64"), {"core.db": 1, "market.db": 1}),
        ("0.2.0", TARGET, {"core.db": 3, "market.db": 1}),
        ("0.2.0", TARGET, {"core.db": True, "market.db": 1}),
        ("0.2.0", TARGET, {}),
    ):
        with pytest.raises(rm.BundleError):
            rm.check_compatibility(checked, image, target, schemas)


@pytest.mark.parametrize(
    "tags",
    [
        "cp315-cp315-manylinux_2_17_aarch64",
        "cp314-cp314t-manylinux_2_17_aarch64",
        "cp314-cp314-manylinux_2_17_x86_64",
        "cp314-cp314-linux_aarch64",
        "cp314-cp314-musllinux_1_2_aarch64",
        "cp314-cp314-manylinux_2_42_aarch64",
    ],
)
def test_foreign_or_unsupported_wheel_abi_is_refused(tags: str) -> None:
    name = "dep-1.0-" + tags + ".whl"
    with pytest.raises(rm.BundleError):
        rm.inspect_wheel(name, wheel(name), TARGET)


def test_lock_to_wheel_exact_membership_and_hash_cannot_be_bypassed_by_manifest_hash() -> None:
    spec, snapshot, project, lock, dependencies = inputs()
    for modified in (
        {},
        {next(iter(dependencies)): next(iter(dependencies.values()))},
        {**dependencies, "extra-1.0-py3-none-any.whl": wheel("extra-1.0-py3-none-any.whl")},
    ):
        with pytest.raises(rm.BundleError):
            build.pack_bundle(spec, snapshot, project, lock, modified)
    rows, document = document_rows(bundle())
    target = document["wheels"][0]
    updated = []
    for info, content in rows:
        replacement = content
        if info.name == target["name"]:
            replacement = wheel(info.name, payload={"additional.txt": b"different locked bytes"})
            target["sha256"], target["size"], info.size = (
                rm.digest(replacement),
                len(replacement),
                len(replacement),
            )
        updated.append((info, replacement))
    with pytest.raises(rm.BundleError):
        rm.validate_bundle(replace_document(updated, document))


@pytest.mark.parametrize(
    "bad",
    [
        b"--require-hashes\n-e .\n",
        b"--only-binary=:all:\n--require-hashes\n-r other.lock\n",
        b"--only-binary=:all:\n--require-hashes\ndep>=1\n",
        b"--only-binary=:all:\n--require-hashes\ndep==1 --hash=sha256:bad\n",
    ],
)
def test_lock_refuses_unpinned_includes_urls_or_bad_hashes(bad: bytes) -> None:
    with pytest.raises(rm.BundleError):
        rm.parse_lock(bad)


def test_wheel_record_and_unsafe_inner_entries_are_checked_without_extraction() -> None:
    name = "dep-1.0-py3-none-any.whl"
    for path in ("../escape.py", "/absolute.py", "bad\\path.py"):
        with pytest.raises(rm.BundleError):
            rm.inspect_wheel(name, wheel(name, payload={path: b"synthetic"}), TARGET)
    data = wheel(name, payload={"dep.py": b"safe"})
    stream = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as original, zipfile.ZipFile(stream, "w") as changed:
        for info in original.infolist():
            content = original.read(info)
            changed.writestr(info, b"tampered" if info.filename == "dep.py" else content)
    with pytest.raises(rm.BundleError):
        rm.inspect_wheel(name, stream.getvalue(), TARGET)
    bomb = bytearray(data)
    offset = bomb.index(b"PK\x01\x02")
    struct.pack_into("<I", bomb, offset + 24, rm.MAX_WHEEL_UNPACKED + 1)
    with pytest.raises(rm.BundleError):
        rm.inspect_wheel(name, bytes(bomb), TARGET)


def test_prebuilt_project_wheel_needs_real_source_package_bytes_metadata_and_entries() -> None:
    spec, snapshot, project, lock, dependencies = inputs()
    with pytest.raises(rm.BundleError):
        build.pack_bundle(
            spec,
            snapshot,
            (
                PROJECT_NAME,
                wheel(PROJECT_NAME, payload={"trader/example.py": b"wrong source"}, project=True),
            ),
            lock,
            dependencies,
        )
    resource_snapshot = build.snapshot_of(
        {**dict(snapshot.files), "src/trader/data/settings.toml": b"enabled = false\n"},
        "a" * 40,
        dirty=False,
    )
    with pytest.raises(rm.BundleError):
        build.qualify_project(resource_snapshot, *project, TARGET)
    injected = wheel(
        PROJECT_NAME,
        payload={
            "trader/example.py": SOURCE,
            "trader_desktop-0.0.0.dev0.dist-info/entry_points.txt": b"[console_scripts]\n"
            b"made_up = trader.fake:main\n",
        },
        project=True,
    )
    with pytest.raises(rm.BundleError):
        build.qualify_project(snapshot, PROJECT_NAME, injected, TARGET)
    with pytest.raises(rm.BundleError):
        build.pack_bundle(
            replace(
                spec,
                source=rm.SourceIdentity(
                    commit="b" * 40, dirty=False, tree_sha256=snapshot.identity.tree_sha256
                ),
            ),
            snapshot,
            project,
            lock,
            dependencies,
        )


def test_snapshot_inputs_refuse_symlink_hardlink_and_changed_pin(tmp_path: Path) -> None:
    source = tmp_path / "snapshot"
    source.mkdir()
    payload = source / "pyproject.toml"
    payload.write_bytes(PYPROJECT)
    inventory = tmp_path / "inventory.json"
    inventory.write_text(
        json.dumps({"head": "a" * 40, "files": {"pyproject.toml": rm.digest(PYPROJECT)}}),
        encoding="utf-8",
    )
    held = build.snapshot_from_directory(source, inventory, dirty=False)
    assert dict(held.files)["pyproject.toml"] == PYPROJECT
    payload.write_bytes(b"changed")
    with pytest.raises(rm.BundleError):
        build.snapshot_from_directory(source, inventory, dirty=False)
    payload.unlink()
    outside = tmp_path / "other"
    outside.write_bytes(PYPROJECT)
    payload.symlink_to(outside)
    with pytest.raises((rm.BundleError, OSError)):
        build.snapshot_from_directory(source, inventory, dirty=False)
    payload.unlink()
    payload.hardlink_to(outside)
    with pytest.raises(rm.BundleError):
        build.snapshot_from_directory(source, inventory, dirty=False)


def test_actual_metadata_and_locked_arm_names_have_no_invented_entrypoints() -> None:
    project = build.project_of(
        build.snapshot_of(
            {"pyproject.toml": (PROJECT_ROOT / "pyproject.toml").read_bytes()},
            "a" * 40,
            dirty=False,
        )
    )
    assert project.name == "trader-desktop"
    assert project.version == "0.0.0.dev0"
    assert project.entry_points == ()
    manifest = json.loads((PROJECT_ROOT / "deps/lock-manifest.json").read_text(encoding="utf-8"))
    baseline = manifest["targets"]["aarch64"]["glibc"].split(".")
    target = rm.Target("cp314", "manylinux_2_" + baseline[1] + "_aarch64")
    actual_lock = rm.parse_lock((PROJECT_ROOT / "requirements.lock").read_bytes())
    assert {pin.name for pin in actual_lock} == {
        row["name"] for row in manifest["locks"]["requirements.lock"]
    }
    for row in manifest["locks"]["requirements.lock"]:
        for item in row["wheels"]:
            if item["arch"] in {"any", "aarch64"}:
                rm._compatible_wheel(rm.wheel_name(item["wheel"]), target)


def test_offline_build_boundary_passes_only_verified_snapshot_and_clean_fixed_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, snapshot, project, _, _ = inputs()
    captured: dict[str, Any] = {}
    monkeypatch.setenv("TRADER_VAULT_KEY", "synthetic-not-a-key")
    monkeypatch.setattr(importlib.metadata, "version", lambda _name: "84.0.0")

    def run(command: tuple[str, ...], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        captured.update(kwargs)
        captured["command"] = command
        stage = cast("Path", kwargs["cwd"])
        assert (stage / "src/trader/example.py").read_bytes() == SOURCE
        assert int((stage / "src/trader/example.py").stat().st_mtime) == EPOCH
        output = Path(command[command.index("--wheel-dir") + 1])
        (output / project[0]).write_bytes(project[1])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)
    result = build.offline_project_wheel(snapshot, TARGET, tmp_path / "wheel-output", EPOCH)
    assert result.read_bytes() == project[1]
    command = captured["command"]
    assert command[:5] == (sys.executable, "-I", "-m", "pip", "wheel")
    assert all(
        flag in command
        for flag in ("--no-index", "--no-deps", "--no-build-isolation", "--no-cache-dir")
    )
    environment = captured["env"]
    assert "TRADER_VAULT_KEY" not in environment
    assert "PYTHONPATH" not in environment
    assert environment["SOURCE_DATE_EPOCH"] == str(EPOCH)
    assert environment["PIP_CONFIG_FILE"] == os.devnull
    assert captured["stdin"] == captured["stdout"] == captured["stderr"] == subprocess.DEVNULL


def test_source_and_wheelhouse_budgets_are_enforced_before_payload_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bounded-snapshot"
    source.mkdir()
    (source / "a.py").write_bytes(b"123")
    (source / "b.py").write_bytes(b"456")
    inventory = tmp_path / "inventory.json"
    inventory.write_text(
        json.dumps(
            {"head": "a" * 40, "files": {"a.py": rm.digest(b"123"), "b.py": rm.digest(b"456")}}
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(build, "MAX_SOURCE_BYTES", 5)
    with pytest.raises(rm.BundleError, match="input file refused"):
        build.snapshot_from_directory(source, inventory, dirty=False)
    monkeypatch.setattr(build, "MAX_SOURCE_FILES", 1)
    with pytest.raises(rm.BundleError, match="member count"):
        build.snapshot_from_directory(source, inventory, dirty=False)
    house = tmp_path / "bounded-wheelhouse"
    house.mkdir()
    (house / "a-1.0-py3-none-any.whl").write_bytes(b"123")
    (house / "b-1.0-py3-none-any.whl").write_bytes(b"456")
    monkeypatch.setattr(rm, "MAX_BUNDLE", 5)
    with pytest.raises(rm.BundleError, match="input file refused"):
        build._wheelhouse(house)
    monkeypatch.setattr(rm, "MAX_MEMBERS", 4)
    with pytest.raises(rm.BundleError, match="wheelhouse count"):
        build._wheelhouse(house)


def test_packer_binds_snapshot_lock_and_checks_output_budget_before_tar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, snapshot, project, lock, dependencies = inputs()
    with pytest.raises(rm.BundleError, match="lock differs"):
        build.pack_bundle(spec, snapshot, project, lock + b"# changed\n", dependencies)
    monkeypatch.setattr(rm, "MAX_BUNDLE", 1024)
    with pytest.raises(rm.BundleError, match="before packing"):
        build.pack_bundle(spec, snapshot, project, lock, dependencies)


def _small_zip_payload(payload: bytes, compression: int) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        info = zipfile.ZipInfo("payload.bin", (2026, 1, 1, 0, 0, 0))
        info.external_attr = (stat.S_IFREG | 0o644) << 16
        info.compress_type = compression
        archive.writestr(info, payload)
    return stream.getvalue()


@pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_zip_member_payload_reads_must_have_an_actual_bound(
    compression: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b"small ordinary ZIP control" * 2
    data = _small_zip_payload(payload, compression)
    original = zipfile.ZipExtFile.read
    requests: list[int] = []

    def guarded_read(member: zipfile.ZipExtFile, size: int = -1) -> bytes:
        requests.append(size)
        assert 0 <= size <= rm.MAX_MEMBER + 1, "unbounded ZIP member payload read"
        return original(member, size)

    monkeypatch.setattr(zipfile.ZipExtFile, "read", guarded_read)
    assert rm.wheel_contents(data) == {"payload.bin": payload}
    # A direct bounded decoder may avoid ZipExtFile completely; every observed
    # request must still be bounded. No particular replacement API is required.
    assert all(0 <= size <= rm.MAX_MEMBER + 1 for size in requests)


def test_small_deflate_cannot_hide_actual_payload_behind_a_one_byte_declaration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = bytearray(_small_zip_payload(b"A" * 4096, zipfile.ZIP_DEFLATED))
    prefix = _small_zip_payload(b"A", zipfile.ZIP_STORED)
    central = data.find(b"PK\x01\x02")
    prefix_central = prefix.find(b"PK\x01\x02")
    assert data[:4] == b"PK\x03\x04"
    assert central > 0
    assert prefix_central > 0
    prefix_crc = struct.unpack_from("<I", prefix, prefix_central + 16)[0]
    # Local and central CRC/declared length describe just the prefix. The actual
    # compressed stream and compressed lengths still encode all 4096 bytes.
    struct.pack_into("<I", data, 14, prefix_crc)
    struct.pack_into("<I", data, 22, 1)
    struct.pack_into("<I", data, central + 16, prefix_crc)
    struct.pack_into("<I", data, central + 24, 1)
    assert len(data) < 256
    monkeypatch.setattr(rm, "MAX_MEMBER", 256)
    monkeypatch.setattr(rm, "MAX_WHEEL_UNPACKED", 512)
    with pytest.raises(rm.BundleError):
        rm.wheel_contents(bytes(data))


def test_project_backend_path_override_is_refused_before_any_backend_execution() -> None:
    _, snapshot, _, _, _ = inputs()
    assert build.project_of(snapshot).backend_pin == "setuptools==84.0.0"
    replacement = PYPROJECT.replace(
        b'build-backend = "setuptools.build_meta"\n',
        b'build-backend = "setuptools.build_meta"\nbackend-path = ["custom_backend"]\n',
    )
    assert replacement != PYPROJECT
    files = {
        **dict(snapshot.files),
        "pyproject.toml": replacement,
        "custom_backend/setuptools/__init__.py": b"",
        "custom_backend/setuptools/build_meta.py": b'raise RuntimeError("must never execute")\n',
    }
    changed = build.snapshot_of(files, "a" * 40, dirty=False)
    # project_of parses supplied data only; this test never invokes pip/imports
    # a backend, even when the producer incorrectly accepts its declaration.
    with pytest.raises(rm.BundleError):
        build.project_of(changed)


@pytest.mark.parametrize("fault", ["missing", "wrong-version"])
def test_project_direct_requirement_must_be_present_at_its_version_in_lock(fault: str) -> None:
    spec, snapshot, project, lock, dependencies = inputs()
    assert build.project_of(snapshot).requirements == frozenset(
        {("dep-a", "1.0", None), ("dep-b", "1.0", None)}
    )
    reduced = (
        b"\n".join(line for line in lock.splitlines() if not line.startswith(b"dep-b==")) + b"\n"
    )
    wheels = {
        name: content for name, content in dependencies.items() if not name.startswith("dep_b-")
    }
    if fault == "wrong-version":
        name = "dep_b-2.0-py3-none-any.whl"
        content = wheel(name)
        wheels[name] = content
        reduced += b"dep-b==2.0 --hash=sha256:" + rm.digest(content).encode("ascii") + b"\n"
    changed = build.snapshot_of(
        {**dict(snapshot.files), rm.LOCK_NAME: reduced},
        "a" * 40,
        dirty=False,
    )
    assert (
        build.qualify_project(changed, *project, TARGET).requirements
        == build.project_of(snapshot).requirements
    )
    assert dict(changed.files)[rm.LOCK_NAME] == reduced
    with pytest.raises(rm.BundleError):
        build.pack_bundle(replace(spec, source=changed.identity), changed, project, reduced, wheels)
