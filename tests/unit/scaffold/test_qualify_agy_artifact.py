"""Phase 8 vendor input qualification: invented ELF bytes, no download or execution."""

import gzip
import hashlib
import io
import json
import struct
import tarfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from scripts import qualify_agy_artifact as agy

if TYPE_CHECKING:
    from collections.abc import Callable

URL = (
    "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
    "1.4.10-example/linux-arm/cli_linux_arm64.tar.gz"
)


def _elf() -> bytes:
    value = bytearray(64)
    value[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", value, 16, 3, 183, 1)
    return bytes(value) + b"invented non-executable payload"


def _tar(
    payload: bytes,
    *,
    name: str = "antigravity",
    kind: bytes = tarfile.REGTYPE,
    mode: int = 0o755,
    extra: bool = False,
) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        member = tarfile.TarInfo(name)
        member.type = kind
        member.mode = mode
        member.size = len(payload) if member.isreg() else 0
        if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
            member.linkname = "elsewhere"
        archive.addfile(member, io.BytesIO(payload) if member.isreg() else None)
        if extra:
            archive.addfile(tarfile.TarInfo("unlisted"))
    return gzip.compress(stream.getvalue(), mtime=0)


def _inputs(tmp_path: Path, artifact: bytes) -> tuple[Path, Path]:
    manifest = tmp_path / "manifest.json"
    archive = tmp_path / "vendor.tar.gz"
    archive.write_bytes(artifact)
    manifest.write_text(
        json.dumps(
            {"version": "1.4.10", "url": URL, "sha512": hashlib.sha512(artifact).hexdigest()}
        ),
        encoding="utf-8",
    )
    return manifest, archive


def test_complete_inventory_deterministic_without_extraction_or_runtime_claim(
    tmp_path: Path,
) -> None:
    payload = _elf()
    manifest, artifact = _inputs(tmp_path, _tar(payload))
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    result = agy.qualify(manifest, artifact)
    assert result == agy.qualify(manifest, artifact)
    assert result["status"] == "STATIC_ARTIFACT_QUALIFIED_RUNTIME_OPEN"
    assert result["declared_version"] == "1.4.10"
    assert result["candidate_inventory"] == [
        {
            "path": "bin/agy",
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "mode": "0755",
        }
    ]
    assert result["archive_bytes"] == len(artifact.read_bytes())
    assert result["archive_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert result["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert result["runtime_version_observed"] is None
    assert result["production_tree_sha256"] is None
    assert result["executed"] is result["installed"] is False
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_vendor_hash_mismatch_refuses_before_archive_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["sha512"] = "0" * 128
    manifest.write_text(json.dumps(data), encoding="utf-8")

    def forbidden(_content: bytes) -> list[dict[str, object]]:
        pytest.fail("untrusted vendor bytes reached archive parsing")

    monkeypatch.setattr(agy, "_inventory", forbidden)
    with pytest.raises(agy.QualificationError, match=r"^VENDOR_HASH_MISMATCH$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize(
    ("name", "kind", "mode", "extra", "reason"),
    [
        ("../antigravity", tarfile.REGTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("/antigravity", tarfile.REGTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("agy", tarfile.REGTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("antigravity", tarfile.SYMTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("antigravity", tarfile.LNKTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("antigravity", tarfile.DIRTYPE, 0o755, False, "ARCHIVE_ENTRY"),
        ("antigravity", tarfile.REGTYPE, 0o644, False, "BINARY_MODE"),
        ("antigravity", tarfile.REGTYPE, 0o4755, False, "BINARY_MODE"),
        ("antigravity", tarfile.REGTYPE, 0o777, False, "BINARY_MODE"),
        ("antigravity", tarfile.REGTYPE, 0o755, True, "ARCHIVE_MULTIPLE_ENTRIES"),
    ],
)
def test_archive_paths_types_permissions_and_extra_payload_refused(
    tmp_path: Path, name: str, kind: bytes, mode: int, extra: bool, reason: str
) -> None:
    manifest, artifact = _inputs(
        tmp_path, _tar(_elf(), name=name, kind=kind, mode=mode, extra=extra)
    )
    with pytest.raises(agy.QualificationError, match=f"^{reason}$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize(
    ("offset", "replacement", "reason"),
    [
        (0, b"MZ", "BINARY_ELF"),
        (4, b"\x01", "BINARY_ELF"),
        (5, b"\x02", "BINARY_ELF"),
        (6, b"\x02", "BINARY_ELF"),
        (16, struct.pack("<H", 1), "BINARY_ARCH"),
        (18, struct.pack("<H", 62), "BINARY_ARCH"),
        (20, struct.pack("<I", 2), "BINARY_ARCH"),
    ],
)
def test_wrong_executable_header_refused(
    tmp_path: Path, offset: int, replacement: bytes, reason: str
) -> None:
    payload = bytearray(_elf())
    payload[offset : offset + len(replacement)] = replacement
    manifest, artifact = _inputs(tmp_path, _tar(bytes(payload)))
    with pytest.raises(agy.QualificationError, match=f"^{reason}$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize("payload", [b"", b"\x7fELF" + b"x" * 59])
def test_short_binary_refused(tmp_path: Path, payload: bytes) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(payload))
    with pytest.raises(agy.QualificationError, match=r"^BINARY_SIZE$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize(
    "url",
    [
        URL.replace("https:", "http:"),
        URL.replace("storage.googleapis.com", "storage.googleapis.com.evil.example"),
        URL.replace("storage.googleapis.com", "storage.googleapis.com@evil.example"),
        URL.replace("storage.googleapis.com", "storage.googleapis.com:8443"),
        URL.replace("linux_arm64.tar.gz", "linux_amd64.tar.gz"),
        URL + "?redirect=other",
        URL + "#other",
        "https://[invalid",
    ],
)
def test_manifest_source_and_target_platform_are_explicit(tmp_path: Path, url: str) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["url"] = url
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(agy.QualificationError, match=r"^MANIFEST_URL$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b"[]", "MANIFEST_OBJECT"),
        (b"{", "MANIFEST_JSON"),
        (b"\xff", "MANIFEST_JSON"),
        (b'{"version":"1.4.10","version":"1.4.9"}', "MANIFEST_DUPLICATE_KEY"),
        (b'{"bad":NaN}', "MANIFEST_NONFINITE"),
        (b'{"version":true}', "MANIFEST_FIELD"),
        pytest.param(
            b'{"extra":' + b"1" * 5000 + b"}",
            "MANIFEST_JSON",
            id="oversized-json-int",
        ),
    ],
)
def test_manifest_ambiguous_or_malformed_json_refused(
    tmp_path: Path, raw: bytes, reason: str
) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    manifest.write_bytes(raw)
    with pytest.raises(agy.QualificationError, match=f"^{reason}$"):
        agy.qualify(manifest, artifact)


def test_approved_size_bounds_are_fixed_literals() -> None:
    # A mutation of any real bound must fail independently of the smaller monkeypatched
    # refusal fixtures below; those fixtures replace, rather than verify, the production limit.
    assert agy.MAX_BINARY_BYTES == 256 * 1024 * 1024
    assert agy.MAX_TAR_BYTES == 512 * 1024 * 1024
    assert agy.MAX_MANIFEST_BYTES == 64 * 1024
    assert agy.MAX_ARCHIVE_BYTES == 256 * 1024 * 1024


@pytest.mark.parametrize(
    ("bound", "size", "reason"),
    [
        ("MAX_ARCHIVE_BYTES", 8, "ARCHIVE_SIZE"),
        ("MAX_BINARY_BYTES", 65, "BINARY_SIZE"),
        ("MAX_MANIFEST_BYTES", 8, "MANIFEST_SIZE"),
        ("MAX_TAR_BYTES", 2048, "TAR_SIZE"),
    ],
)
def test_sizes_bound_compressed_binary_manifest_and_zero_padding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bound: str, size: int, reason: str
) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    monkeypatch.setattr(agy, bound, size)
    with pytest.raises(agy.QualificationError, match=f"^{reason}$"):
        agy.qualify(manifest, artifact)


@pytest.mark.parametrize(
    "artifact_bytes", [b"invalid", gzip.compress(b"bad tar"), _tar(_elf())[:-8]]
)
def test_truncated_or_malformed_archive_refused(tmp_path: Path, artifact_bytes: bytes) -> None:
    manifest, artifact = _inputs(tmp_path, artifact_bytes)
    with pytest.raises(agy.QualificationError, match=r"^ARCHIVE_FORMAT$"):
        agy.qualify(manifest, artifact)


def test_replacement_after_vendor_hash_is_not_qualified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    original = agy._inventory

    def inspect_then_replace(contents: bytes) -> list[dict[str, object]]:
        result = original(contents)
        artifact.write_bytes(_tar(_elf() + b"changed"))
        return result

    monkeypatch.setattr(agy, "_inventory", inspect_then_replace)
    with pytest.raises(agy.QualificationError, match=r"^ARCHIVE_CHANGED$"):
        agy.qualify(manifest, artifact)


def test_cli_failure_has_nonzero_exit_and_no_content_echo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, artifact = _inputs(tmp_path, b"invalid")
    assert agy.main(["--manifest", str(manifest), "--artifact", str(artifact)]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "ARCHIVE_FORMAT"}


def test_cli_success_is_static_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    manifest, artifact = _inputs(tmp_path, _tar(_elf()))
    assert agy.main(["--manifest", str(manifest), "--artifact", str(artifact)]) == 0
    assert json.loads(capsys.readouterr().out) == agy.qualify(manifest, artifact)


def test_temporary_aba_swap_cannot_mix_vendor_hash_and_binary_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_payload = _elf()
    manifest, artifact = _inputs(tmp_path, _tar(original_payload))
    trusted_archive = artifact.read_bytes()
    original = cast("Callable[[object], list[dict[str, object]]]", agy._inventory)

    def swap_during_inspection(contents: object) -> list[dict[str, object]]:
        artifact.write_bytes(_tar(original_payload + b"different executable"))
        try:
            return original(contents)
        finally:
            artifact.write_bytes(trusted_archive)

    monkeypatch.setattr(agy, "_inventory", swap_during_inspection)
    result = agy.qualify(manifest, artifact)
    inventory = result["candidate_inventory"]
    assert isinstance(inventory, list)
    assert inventory[0]["sha256"] == hashlib.sha256(original_payload).hexdigest()


@pytest.mark.parametrize("tail", [b"invalid short tail", b"not a tar header".ljust(512, b"!")])
def test_invalid_tar_tail_is_not_skipped(tmp_path: Path, tail: bytes) -> None:
    artifact_bytes = gzip.compress(gzip.decompress(_tar(_elf())) + tail, mtime=0)
    manifest, artifact = _inputs(tmp_path, artifact_bytes)
    with pytest.raises(agy.QualificationError, match=r"^ARCHIVE_FORMAT$"):
        agy.qualify(manifest, artifact)


def test_second_member_after_zero_terminators_is_refused(tmp_path: Path) -> None:
    raw = gzip.decompress(_tar(_elf())) + gzip.decompress(_tar(_elf(), name="unlisted"))
    manifest, artifact = _inputs(tmp_path, gzip.compress(raw, mtime=0))
    with pytest.raises(agy.QualificationError, match=r"^ARCHIVE_MULTIPLE_ENTRIES$"):
        agy.qualify(manifest, artifact)


def test_corrupt_deflate_is_a_closed_archive_refusal(tmp_path: Path) -> None:
    prefix = gzip.decompress(_tar(_elf()))[:576]
    compressor = zlib.compressobj(level=0, wbits=-zlib.MAX_WBITS)
    compressed = compressor.compress(prefix) + compressor.flush(zlib.Z_SYNC_FLUSH)
    # Invalid deflate BTYPE=3 after a valid header and a prefix of member data.
    broken = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff" + compressed + b"\x07"
    manifest, artifact = _inputs(tmp_path, broken)
    with pytest.raises(agy.QualificationError, match=r"^ARCHIVE_FORMAT$"):
        agy.qualify(manifest, artifact)
