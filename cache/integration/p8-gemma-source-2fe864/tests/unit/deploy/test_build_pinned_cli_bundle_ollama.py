# ruff: noqa: INP001 -- Shared deploy-test namespace; no package marker.
"""Ollama CPU-row controls on miniature GNU tar/Zstd source data, never a real vendor run.

Fixtures port the retired d980d8db2b qualifier's external archive controls into the one
builder. Pins are replaced only inside these synthetic tests. Runtime/native install and
release approval remain separate from source preparation and reproducible byte building.
"""

import dataclasses
import gzip
import hashlib
import io
import json
import os
import struct
import tarfile
from importlib import import_module
from pathlib import Path
from typing import NamedTuple, Protocol, cast

import pytest
from scripts.deploy import build_pinned_cli_bundle as builder


class _ZstdCompressor(Protocol):
    def compress(self, data: bytes | bytearray) -> bytes: ...


def _compressed(data: bytes | bytearray) -> bytes:
    return cast("_ZstdCompressor", import_module("compression.zstd")).compress(data)


ELF_SIZE = 80
BLOCK = 512
CPU_LIBRARY = b"synthetic original cpu library"
LICENSES = {
    "lib/ollama/CPP_HTTPLIB_LICENSE": b"synthetic httplib license",
    "lib/ollama/GO_LICENSE": b"synthetic Go license",
    "lib/ollama/LLAMA_CPP_LICENSE": b"synthetic llama license",
    "lib/ollama/LLAMA_CPP_VENDORS_LICENSE": b"synthetic vendor licenses",
}
LINKS = {
    "lib/ollama/libggml-base.so": "libggml-base.so.0",
    "lib/ollama/libggml-base.so.0": "libggml-base.so.0.25.3",
}


class Fixture(NamedTuple):
    path: Path
    source: bytes
    raw: bytes
    elf: bytes
    rows: tuple[builder._OllamaMember, ...]


def _elf() -> bytes:
    value = bytearray(ELF_SIZE)
    value[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", value, 16, 3, 183, 1)
    struct.pack_into("<H", value, 52, 64)
    return bytes(value)


def _rows() -> tuple[builder._OllamaMember, ...]:
    return (
        builder._OllamaMember("bin/ollama", "0", ELF_SIZE, 0o755, ""),
        *(
            builder._OllamaMember(name, "0", len(data), 0o644, "")
            for name, data in LICENSES.items()
        ),
        builder._OllamaMember("lib/ollama/cuda_v12/", "5", 0, 0o755, ""),
        builder._OllamaMember("lib/ollama/cuda_v12/library.so", "0", 3, 0o755, ""),
        *(builder._OllamaMember(name, "2", 0, 0o777, target) for name, target in LINKS.items()),
        builder._OllamaMember(
            "lib/ollama/libggml-base.so.0.25.3", "0", len(CPU_LIBRARY), 0o644, ""
        ),
    )


def _tar(rows: tuple[builder._OllamaMember, ...], elf: bytes) -> bytes:
    output = io.BytesIO()
    payloads = {
        "bin/ollama": elf,
        **LICENSES,
        "lib/ollama/libggml-base.so.0.25.3": CPU_LIBRARY,
        "lib/ollama/cuda_v12/library.so": b"gpu",
    }
    with tarfile.open(fileobj=output, mode="w", format=tarfile.GNU_FORMAT) as archive:
        for row in rows:
            entry = tarfile.TarInfo(row.name)
            entry.type = row.kind.encode("ascii")
            entry.size, entry.mode, entry.linkname = row.size, row.mode, row.link
            archive.addfile(entry, io.BytesIO(payloads[row.name]) if row.kind == "0" else None)
    return output.getvalue()


def _pin(
    monkeypatch: pytest.MonkeyPatch,
    source: bytes,
    raw: bytes,
    rows: tuple[builder._OllamaMember, ...],
) -> None:
    monkeypatch.setattr(builder, "OLLAMA_ARCHIVE_BYTES", len(source))
    monkeypatch.setattr(builder, "OLLAMA_ARCHIVE_SHA256", hashlib.sha256(source).hexdigest())
    monkeypatch.setattr(builder, "OLLAMA_VENDOR_TAR_BYTES", len(raw))
    monkeypatch.setattr(builder, "OLLAMA_CENSUS", rows)


@pytest.fixture
def artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fixture:
    elf = _elf()
    rows = _rows()
    raw = _tar(rows, elf)
    source = _compressed(raw)
    path = tmp_path / "original-server.tar.zst"
    path.write_bytes(source)
    _pin(monkeypatch, source, raw, rows)
    return Fixture(path, source, raw, elf, rows)


def _manifest_and_cpu(bundle: Path) -> tuple[dict[str, object], bytes]:
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(bundle.read_bytes())), mode="r:") as outer:
        assert outer.getnames() == ["artifact/ollama-linux-arm64-cpu.tar", "manifest.json"]
        manifest = outer.extractfile("manifest.json")
        cpu = outer.extractfile("artifact/ollama-linux-arm64-cpu.tar")
        assert manifest is not None
        assert cpu is not None
        return json.loads(manifest.read()), cpu.read()


def test_real_source_row_is_closed_to_approved_version_and_cpu_layout() -> None:
    assert builder.OLLAMA_PROVIDER == "ollama"
    assert builder.OLLAMA_VERSION == "0.40.3"
    assert builder.OLLAMA_ARCHIVE_BYTES == 1_558_419_074
    assert builder.OLLAMA_ARCHIVE_SHA256 == (
        "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8"
    )
    assert builder.OLLAMA_MAX_BUNDLE_BYTES == 512 * 1024 * 1024
    cpu = builder._ollama_cpu_rows()
    assert len(builder.OLLAMA_CENSUS) == 51
    assert len(cpu) == 35
    assert sum(row.kind == "0" for row in cpu) == 24
    assert sum(row.kind == "2" for row in cpu) == 11
    assert sum(row.size for row in cpu) == 51_084_628
    assert {row.name for row in cpu if row.name.endswith("LICENSE")} == set(LICENSES)
    assert builder.PROVIDERS == ("kimi_cli", "codex_cli", "copilot_cli", "agy_cli")
    assert (*builder.PROVIDERS, "grok_cli", "ollama") == builder.ALL_PROVIDERS


def test_two_builds_preserve_cpu_bytes_links_licenses_and_the_common_envelope(
    artifact: Fixture,
    tmp_path: Path,
) -> None:
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    one = builder.build_bundle("ollama", artifact.path, first)
    two = builder.build_bundle("ollama", artifact.path, second)
    assert first.read_bytes() == second.read_bytes()
    assert one == two
    manifest, cpu = _manifest_and_cpu(first)
    assert set(manifest) == {
        "format",
        "provider",
        "version",
        "platform",
        "source_url",
        "artifact_path",
        "artifact_format",
        "artifact_bytes",
        "artifact_sha256",
        "member_name",
        "binary_bytes",
        "binary_sha256",
        "tree_format",
        "tree_inventory",
        "tree_sha256",
        "installed_tree_format",
        "candidate_installed_tree_inventory",
        "candidate_installed_tree_sha256",
        "installed_tree_measured",
        "qualification",
        "signature_verified",
        "executed",
        "installed",
        "vendor_archive_bytes",
        "vendor_archive_sha256",
    }
    assert manifest["format"] == "trader.cli-bundle.v1"
    assert manifest["artifact_format"] == "ollama-cpu-tar"
    assert manifest["vendor_archive_bytes"] == len(artifact.source)
    assert manifest["vendor_archive_sha256"] == hashlib.sha256(artifact.source).hexdigest()
    assert manifest["binary_bytes"] == ELF_SIZE
    assert manifest["binary_sha256"] == hashlib.sha256(artifact.elf).hexdigest()
    assert manifest["artifact_bytes"] == len(cpu)
    assert manifest["artifact_sha256"] == hashlib.sha256(cpu).hexdigest()
    assert one["installed_tree_measured"] is False
    with tarfile.open(fileobj=io.BytesIO(cpu), mode="r:") as inner:
        members = inner.getmembers()
        names = [m.name for m in members]
        expected = sorted(
            {
                "bin",
                "lib",
                "lib/ollama",
                "bin/ollama",
                "lib/ollama/libggml-base.so.0.25.3",
                *LICENSES,
                *LINKS,
            }
        )
        assert names == expected
        assert not any("cuda" in name for name in names)
        for member in members:
            assert (member.uid, member.gid, member.mtime, member.uname, member.gname) == (
                0,
                0,
                0,
                "",
                "",
            )
            if member.isdir():
                assert member.mode == 0o555
            elif member.issym():
                assert member.mode == 0o777
                assert member.linkname == LINKS[member.name]
            else:
                data = inner.extractfile(member)
                assert data is not None
                expected_data = (
                    artifact.elf
                    if member.name == "bin/ollama"
                    else (CPU_LIBRARY if member.name.endswith(".0.25.3") else LICENSES[member.name])
                )
                assert data.read() == expected_data
                assert member.mode == (0o555 if member.name == "bin/ollama" else 0o444)


def test_v2_inventory_and_both_hashes_use_the_agreed_exact_algorithms(
    artifact: Fixture,
    tmp_path: Path,
) -> None:
    output = tmp_path / "bundle.tar.gz"
    builder.build_bundle("ollama", artifact.path, output)
    manifest, _cpu = _manifest_and_cpu(output)
    inventory = manifest["tree_inventory"]
    assert isinstance(inventory, list)
    assert [entry["path"] for entry in inventory] == sorted(entry["path"] for entry in inventory)
    assert all(
        set(entry) == {"path", "kind", "mode", "bytes", "sha256", "target"} for entry in inventory
    )
    assert manifest["tree_format"] == "trader.cli-tree.v2"
    logical = {"format": "trader.cli-tree.v2", "entries": inventory}
    encoded = (
        json.dumps(logical, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")
    assert manifest["tree_sha256"] == hashlib.sha256(encoded).hexdigest()
    rows = [
        [
            entry["path"],
            entry["kind"],
            int(entry["mode"], 8),
            entry["bytes"],
            entry["sha256"],
            entry["target"],
        ]
        for entry in inventory
    ]
    assert manifest["candidate_installed_tree_inventory"] == rows
    installed = json.dumps(
        ["brain.cli.tree.v2", rows], ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    assert manifest["installed_tree_format"] == "brain.cli.tree.v2"
    assert manifest["candidate_installed_tree_sha256"] == hashlib.sha256(installed).hexdigest()
    assert (
        hashlib.sha256(installed + b"\n").hexdigest() != manifest["candidate_installed_tree_sha256"]
    )
    for entry in inventory:
        if entry["kind"] != "file":
            assert entry["bytes"] == 0
            assert entry["sha256"] is None
        if entry["kind"] != "symlink":
            assert entry["target"] is None


def test_wrong_archive_size_or_sha_never_parses_or_writes_output(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "output.tar.gz"
    artifact.path.write_bytes(artifact.source + b"extra")
    with pytest.raises(builder.QualificationError, match=r"^ARCHIVE_SIZE$"):
        builder.build_bundle("ollama", artifact.path, output)
    artifact.path.write_bytes(artifact.source)
    monkeypatch.setattr(builder, "OLLAMA_ARCHIVE_SHA256", "0" * 64)
    with pytest.raises(builder.QualificationError, match=r"^ARCHIVE_SHA256$"):
        builder.build_bundle("ollama", artifact.path, output)
    assert not output.exists()


@pytest.mark.parametrize(
    "target", ["/etc/escape", "../../../escape", "missing.so", "libggml-base.so"]
)
def test_symlink_escape_missing_target_and_cycle_refuse_before_source_read(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    rows = tuple(
        dataclasses.replace(row, link=target) if row.name == "lib/ollama/libggml-base.so.0" else row
        for row in artifact.rows
    )
    raw = _tar(rows, artifact.elf)
    source = _compressed(raw)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, raw, rows)
    with pytest.raises(builder.QualificationError, match=r"^LINK_(TARGET|MISSING|CYCLE)$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")


def test_modified_gpu_header_is_not_ignored_by_cpu_projection(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = tuple(
        dataclasses.replace(row, mode=0o644) if row.name.endswith("cuda_v12/library.so") else row
        for row in artifact.rows
    )
    raw = _tar(rows, artifact.elf)
    source = _compressed(raw)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, raw, artifact.rows)
    with pytest.raises(builder.QualificationError, match=r"^MEMBER_CENSUS$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")


def test_hardlinks_extra_members_and_nonzero_padding_refuse(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hardlink = tuple(
        dataclasses.replace(row, kind="1") if row.name in LINKS else row for row in artifact.rows
    )
    raw = _tar(hardlink, artifact.elf)
    source = _compressed(raw)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, raw, hardlink)
    with pytest.raises(builder.QualificationError, match=r"^MEMBER_KIND$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")
    _pin(monkeypatch, artifact.source, artifact.raw, artifact.rows)
    changed = bytearray(artifact.raw)
    changed[BLOCK + ELF_SIZE] = 1
    source = _compressed(changed)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, bytes(changed), artifact.rows)
    with pytest.raises(builder.QualificationError, match=r"^TAR_PADDING$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")


def test_truncated_zstd_and_extra_tar_data_refuse(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    truncated = artifact.source[:-1]
    artifact.path.write_bytes(truncated)
    _pin(monkeypatch, truncated, artifact.raw, artifact.rows)
    with pytest.raises(builder.QualificationError, match=r"^ZSTD_TRUNCATED$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")
    extra = artifact.raw + b"x" + bytes(BLOCK - 1)
    source = _compressed(extra)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, extra, artifact.rows)
    with pytest.raises(builder.QualificationError, match=r"^TAR_TRAILER$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")


def test_original_input_must_be_regular_and_optional_npm_arguments_are_refused(
    artifact: Fixture,
    tmp_path: Path,
) -> None:
    with pytest.raises(builder.QualificationError, match=r"^INPUT_LAYOUT$"):
        builder.build_bundle(
            "ollama", artifact.path, tmp_path / "output", npm_wrapper=artifact.path
        )
    link = tmp_path / "source-link"
    link.symlink_to(artifact.path)
    with pytest.raises(builder.QualificationError, match=r"^INPUT_NOT_REGULAR$"):
        builder.build_bundle("ollama", link, tmp_path / "output")


def test_output_is_exclusive_and_global_single_binary_limit_is_unchanged(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "existing"
    output.write_bytes(b"preserve")
    with pytest.raises(builder.QualificationError, match=r"^OUTPUT_EXISTS$"):
        builder.build_bundle("ollama", artifact.path, output)
    assert output.read_bytes() == b"preserve"
    assert builder.MAX_BINARY_BYTES == 256 * 1024 * 1024
    monkeypatch.setattr(builder, "OLLAMA_MAX_BUNDLE_BYTES", 1)
    with pytest.raises(builder.QualificationError, match=r"^(CPU_TREE_SIZE|BUNDLE_SIZE)$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "too-large")


def test_descriptor_is_closed_after_decoder_initialization_failure(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[int] = []
    original_open = os.open

    def opened(path: Path, flags: int) -> int:
        descriptor = original_open(path, flags)
        captured.append(descriptor)
        return descriptor

    def failed_decoder() -> builder._ZstdDecoder:
        raise builder.QualificationError("ZSTD_FORMAT")

    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(builder, "_ollama_new_decoder", failed_decoder)
    with pytest.raises(builder.QualificationError, match=r"^ZSTD_FORMAT$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")
    assert len(captured) == 1
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(captured[0])


def test_source_path_replacement_after_read_is_visible_and_output_is_not_published(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspect = builder._ollama_inspect
    replacement = tmp_path / "replacement-source"
    replacement.write_bytes(artifact.source)

    def replaced(reader: builder._OllamaReader) -> dict[str, bytes]:
        files = inspect(reader)
        replacement.replace(artifact.path)
        return files

    monkeypatch.setattr(builder, "_ollama_inspect", replaced)
    output = tmp_path / "output"
    with pytest.raises(builder.QualificationError, match=r"^ARCHIVE_CHANGED$"):
        builder.build_bundle("ollama", artifact.path, output)
    assert not output.exists()


def test_main_elf_target_is_checked_before_a_bundle_is_published(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    elf = bytearray(artifact.elf)
    struct.pack_into("<H", elf, 18, 62)  # An x86 vendor payload is never an ARM64 server.
    raw = _tar(artifact.rows, bytes(elf))
    source = _compressed(raw)
    artifact.path.write_bytes(source)
    _pin(monkeypatch, source, raw, artifact.rows)
    with pytest.raises(builder.QualificationError, match=r"^BINARY_TARGET$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")


def test_actual_stdlib_zstd_error_is_reported_with_owned_descriptor_closed(
    artifact: Fixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invalid = b"not a zstd frame"
    artifact.path.write_bytes(invalid)
    _pin(monkeypatch, invalid, artifact.raw, artifact.rows)
    captured: list[int] = []
    original_open = os.open

    def opened(path: Path, flags: int) -> int:
        descriptor = original_open(path, flags)
        captured.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "open", opened)
    with pytest.raises(builder.QualificationError, match=r"^ZSTD_FORMAT$"):
        builder.build_bundle("ollama", artifact.path, tmp_path / "output")
    assert len(captured) == 1
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(captured[0])
