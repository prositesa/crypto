# ruff: noqa: INP001 - deployment tests retain their namespace.
"""Independent miniature GNU tar/zstd controls; never read a real artifact or execute Ollama."""

import dataclasses
import hashlib
import io
import json
import os
import struct
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

import pytest
from compression import zstd
from scripts.deploy import qualify_ollama_server_artifact as qualifier

ROWS = (
    ("bin/ollama", "0", 80, 0o755, ""),
    ("lib/ollama/cpu/", "5", 0, 0o755, ""),
    ("lib/ollama/cpu/library.so", "0", 17, 0o644, ""),
    ("lib/ollama/cpu/library-link.so", "2", 0, 0o777, "library.so"),
    ("lib/ollama/cpu/library-chain.so", "2", 0, 0o777, "library-link.so"),
)
TAR_LENGTH = 10_240
PAYLOAD = b"synthetic library"


class Fixture(NamedTuple):
    path: Path
    compressed: bytes
    raw: bytes
    elf: bytes


def _elf() -> bytes:
    value = bytearray(64)
    value[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", value, 16, 3, 183, 1)
    return bytes(value) + b"synthetic binary"


def _tar(rows: tuple[tuple[str, str, int, int, str], ...], elf: bytes) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.GNU_FORMAT) as stream:
        for name, kind, size, mode, link in rows:
            entry = tarfile.TarInfo(name)
            entry.type = kind.encode("ascii")
            entry.size = size
            entry.mode = mode
            entry.linkname = link
            body = elf if name == "bin/ollama" else PAYLOAD
            stream.addfile(entry, io.BytesIO(body) if kind == "0" else None)
    return out.getvalue()


def _pin(monkeypatch: pytest.MonkeyPatch, compressed: bytes, raw: bytes) -> None:
    monkeypatch.setattr(qualifier, "ARCHIVE_BYTES", len(compressed))
    monkeypatch.setattr(qualifier, "ARCHIVE_SHA256", hashlib.sha256(compressed).hexdigest())
    monkeypatch.setattr(qualifier, "TAR_BYTES", len(raw))
    monkeypatch.setattr(qualifier, "CENSUS", tuple(qualifier.Member(*r) for r in ROWS))


@pytest.fixture
def artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fixture:
    elf = _elf()
    assert len(elf) == 80
    raw = _tar(ROWS, elf)
    assert len(raw) == TAR_LENGTH
    compressed = zstd.compress(raw)
    _pin(monkeypatch, compressed, raw)
    path = tmp_path / "server.tar.zst"
    path.write_bytes(compressed)
    return Fixture(path, compressed, raw, elf)


def _write(artifact: Fixture, monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    compressed = zstd.compress(raw)
    _pin(monkeypatch, compressed, raw)
    artifact.path.write_bytes(compressed)


def _refused(path: Path, reason: str) -> None:
    with pytest.raises(qualifier.QualificationError, match=f"^{reason}$"):
        qualifier.qualify(path)


def test_official_pins_and_complete_member_census() -> None:
    """A changed official pin or any census field must disagree with the independent record."""
    assert qualifier.VERSION == "0.40.3"
    assert qualifier.ARCHIVE_BYTES == 1_558_419_074
    assert (
        qualifier.ARCHIVE_SHA256
        == "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8"
    )
    assert (
        qualifier.SOURCE_URL
        == "https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst"
    )
    assert qualifier.TAR_BYTES == 2_248_079_360
    assert qualifier.CHUNK_BYTES == 1024 * 1024
    assert qualifier.WINDOW_LOG_MAX == 23
    assert qualifier.BLOCK_BYTES == 512
    assert qualifier.ELF_HEADER_BYTES == 64
    assert qualifier.ELF_AARCH64 == 183
    assert qualifier.GNU_MAGIC == b"ustar  \0"
    # Full literal rows bind the producer before any census-derived oracle below.
    assert (
        qualifier.Member("bin/ollama", "0", 27537032, 0o755, ""),
        qualifier.Member("lib/ollama/CPP_HTTPLIB_LICENSE", "0", 1075, 0o644, ""),
        qualifier.Member("lib/ollama/GO_LICENSE", "0", 122002, 0o644, ""),
        qualifier.Member("lib/ollama/LLAMA_CPP_LICENSE", "0", 1078, 0o644, ""),
        qualifier.Member("lib/ollama/LLAMA_CPP_VENDORS_LICENSE", "0", 7257, 0o644, ""),
        qualifier.Member("lib/ollama/cuda_v12/", "5", 0, 0o755, ""),
        qualifier.Member(
            "lib/ollama/cuda_v12/libcudart.so.12", "2", 0, 0o777, "libcudart.so.12.8.90"
        ),
        qualifier.Member("lib/ollama/cuda_v12/libcublasLt.so.12.8.5.5", "0", 719833184, 0o755, ""),
        qualifier.Member(
            "lib/ollama/cuda_v12/libcublas.so.12", "2", 0, 0o777, "libcublas.so.12.8.5.5"
        ),
        qualifier.Member(
            "lib/ollama/cuda_v12/libcublasLt.so.12", "2", 0, 0o777, "libcublasLt.so.12.8.5.5"
        ),
        qualifier.Member("lib/ollama/cuda_v12/libggml-cuda.so", "0", 416305680, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v12/libcudart.so.12.8.90", "0", 724096, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v12/libcublas.so.12.8.5.5", "0", 115326664, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v13/", "5", 0, 0o755, ""),
        qualifier.Member(
            "lib/ollama/cuda_v13/libcublasLt.so.13", "2", 0, 0o777, "libcublasLt.so.13.1.1.3"
        ),
        qualifier.Member("lib/ollama/cuda_v13/libcudart.so.13.0.96", "0", 707752, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v13/libggml-cuda.so", "0", 252203552, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v13/libcublasLt.so.13.1.1.3", "0", 629945952, 0o755, ""),
        qualifier.Member("lib/ollama/cuda_v13/libcublas.so.13.1.1.3", "0", 61910216, 0o755, ""),
        qualifier.Member(
            "lib/ollama/cuda_v13/libcublas.so.13", "2", 0, 0o777, "libcublas.so.13.1.1.3"
        ),
        qualifier.Member(
            "lib/ollama/cuda_v13/libcudart.so.13", "2", 0, 0o777, "libcudart.so.13.0.96"
        ),
        qualifier.Member("lib/ollama/libggml-base.so", "2", 0, 0o777, "libggml-base.so.0"),
        qualifier.Member("lib/ollama/libggml-base.so.0", "2", 0, 0o777, "libggml-base.so.0.25.3"),
        qualifier.Member("lib/ollama/libggml-base.so.0.25.3", "0", 858848, 0o755, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.0_1.so", "0", 923952, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.2_1.so", "0", 923624, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.2_2.so", "0", 923624, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.2_3.so", "0", 923616, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.6_1.so", "0", 989104, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv8.6_2.so", "0", 989104, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv9.2_1.so", "0", 989104, 0o644, ""),
        qualifier.Member("lib/ollama/libggml-cpu-armv9.2_2.so", "0", 989104, 0o644, ""),
        qualifier.Member("lib/ollama/libggml.so", "2", 0, 0o777, "libggml.so.0"),
        qualifier.Member("lib/ollama/libggml.so.0", "2", 0, 0o777, "libggml.so.0.25.3"),
        qualifier.Member("lib/ollama/libggml.so.0.25.3", "0", 266216, 0o755, ""),
        qualifier.Member("lib/ollama/libgomp.so.1", "2", 0, 0o777, "libgomp.so.1.0.0"),
        qualifier.Member("lib/ollama/libgomp.so.1.0.0", "0", 271576, 0o755, ""),
        qualifier.Member("lib/ollama/libllama-common.so", "2", 0, 0o777, "libllama-common.so.0"),
        qualifier.Member(
            "lib/ollama/libllama-common.so.0", "2", 0, 0o777, "libllama-common.so.0.5.0"
        ),
        qualifier.Member("lib/ollama/libllama-common.so.0.5.0", "0", 4614416, 0o755, ""),
        qualifier.Member("lib/ollama/libllama-quantize-impl.so", "0", 68560, 0o755, ""),
        qualifier.Member("lib/ollama/libllama-server-impl.so", "0", 3168584, 0o755, ""),
        qualifier.Member("lib/ollama/libllama.so", "2", 0, 0o777, "libllama.so.0"),
        qualifier.Member("lib/ollama/libllama.so.0", "2", 0, 0o777, "libllama.so.0.5.0"),
        qualifier.Member("lib/ollama/libllama.so.0.5.0", "0", 3763160, 0o755, ""),
        qualifier.Member("lib/ollama/libmtmd.so", "2", 0, 0o777, "libmtmd.so.0"),
        qualifier.Member("lib/ollama/libmtmd.so.0", "2", 0, 0o777, "libmtmd.so.0.5.0"),
        qualifier.Member("lib/ollama/libmtmd.so.0.5.0", "0", 1385096, 0o755, ""),
        qualifier.Member("lib/ollama/libomp.so", "0", 1231728, 0o755, ""),
        qualifier.Member("lib/ollama/llama-quantize", "0", 68384, 0o755, ""),
        qualifier.Member("lib/ollama/llama-server", "0", 68384, 0o755, ""),
    ) == qualifier.CENSUS
    rows = [[r.name, r.kind, r.size, r.mode, r.link] for r in qualifier.CENSUS]
    assert len(rows) == 51
    assert (
        hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("ascii")).hexdigest()
        == "83b57c0cf42aa5757021db79411736955c1d8928a589ef41fdd33f945f3ae10b"
    )


def test_streamed_artifact_is_data_only_and_links_are_preserved(artifact: Fixture) -> None:
    """Skipping ELF parsing or dropping link rows changes this independently declared output."""
    before = {p.name: p.read_bytes() for p in artifact.path.parent.iterdir()}
    result = qualifier.qualify(artifact.path)
    assert result["status"] == "STATIC_OLLAMA_SERVER_QUALIFIED_RUNTIME_OPEN"
    assert result["provider"] == "ollama"
    assert result["declared_version"] == "0.40.3"
    assert result["runtime_version_observed"] is None
    assert result["installed_tree_measured"] is result["executed"] is result["installed"] is False
    assert result["signature_verified"] is False
    assert result["archive_bytes"] == len(artifact.compressed)
    assert result["archive_sha256"] == hashlib.sha256(artifact.compressed).hexdigest()
    assert result["tar_bytes"] == TAR_LENGTH
    assert result["tar_sha256"] == hashlib.sha256(artifact.raw).hexdigest()
    members = result["members"]
    assert isinstance(members, list)
    assert members == [
        {
            "path": name.rstrip("/"),
            "type": kind,
            "bytes": size,
            "mode": f"{mode:04o}",
            "link_target": link,
            "sha256": hashlib.sha256(artifact.elf if name == "bin/ollama" else PAYLOAD).hexdigest()
            if kind == "0"
            else None,
        }
        for name, kind, size, mode, link in ROWS
    ]
    assert result["binary"] == {
        "class": "ELF64",
        "byte_order": "little",
        "machine": "AArch64",
        "type": 3,
        "header_hex": artifact.elf[:64].hex(),
    }
    assert {p.name: p.read_bytes() for p in artifact.path.parent.iterdir()} == before


@pytest.mark.parametrize("kind", ["hash", "size", "empty", "link", "directory", "fifo"])
def test_untrusted_input_is_refused_before_decoder(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """The decoder is unreachable until the regular input and its complete pin are accepted."""

    def forbidden(_stream: object) -> None:
        pytest.fail("untrusted bytes reached decoder")

    monkeypatch.setattr(qualifier, "_Reader", forbidden)
    path = artifact.path
    if kind == "hash":
        path.write_bytes(b"x" + artifact.compressed[1:])
        reason = "ARCHIVE_SHA256"
    elif kind == "size":
        path.write_bytes(artifact.compressed + b"x")
        reason = "ARCHIVE_SIZE"
    elif kind == "empty":
        path.write_bytes(b"")
        reason = "ARCHIVE_SIZE"
    else:
        path = path.parent / kind
        if kind == "link":
            path.symlink_to(artifact.path)
        elif kind == "directory":
            path.mkdir()
        else:
            os.mkfifo(path)
        reason = "INPUT_NOT_REGULAR"
    _refused(path, reason)


def _checksum(raw: bytearray, offset: int = 0) -> None:
    raw[offset + 148 : offset + 156] = b"        "
    raw[offset + 148 : offset + 156] = f"{sum(raw[offset : offset + 512]):06o}\0 ".encode("ascii")


@pytest.mark.parametrize(
    ("offset", "value", "reason"),
    [
        (0, b"../escape", "TAR_HEADER"),
        (100, b"0000777\0", "MEMBER_CENSUS"),
        (124, b"00000000121\0", "MEMBER_CENSUS"),
        (156, b"3", "MEMBER_CENSUS"),
        (156, b"x", "MEMBER_CENSUS"),
        (257, b"ustar\x0000", "TAR_HEADER"),
    ],
)
def test_header_census_cannot_be_replaced(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, offset: int, value: bytes, reason: str
) -> None:
    """Alternative paths, special files, extension records, mode and size all fail closed."""
    raw = bytearray(artifact.raw)
    raw[offset : offset + len(value)] = value
    _checksum(raw)
    _write(artifact, monkeypatch, bytes(raw))
    _refused(artifact.path, reason)


@pytest.mark.parametrize("kind", ["padding", "extra-member", "trailer", "truncated"])
def test_tar_framing_has_no_ignored_payload(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    raw = bytearray(artifact.raw)
    if kind == "padding":
        raw[512 + len(artifact.elf)] = 1
        reason = "TAR_PADDING"
    elif kind == "extra-member":
        # Five declared rows end at block 7: replace the first zero block by a header.
        raw[3584:4096] = raw[:512]
        reason = "TAR_TRAILER"
    elif kind == "trailer":
        raw[-1] = 1
        reason = "TAR_TRAILER"
    else:
        raw = raw[:512]
        reason = "TAR_TRUNCATED"
    _write(artifact, monkeypatch, bytes(raw))
    _refused(artifact.path, reason)


@pytest.mark.parametrize(
    ("offset", "value", "reason"),
    [
        (0, b"MZ", "BINARY_ELF"),
        (4, b"\x01", "BINARY_ELF"),
        (5, b"\x02", "BINARY_ELF"),
        (18, struct.pack("<H", 62), "BINARY_ARCH"),
        (16, struct.pack("<H", 1), "BINARY_ARCH"),
    ],
)
def test_main_binary_must_be_elf64_aarch64(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, offset: int, value: bytes, reason: str
) -> None:
    raw = bytearray(artifact.raw)
    raw[512 + offset : 512 + offset + len(value)] = value
    _write(artifact, monkeypatch, bytes(raw))
    _refused(artifact.path, reason)


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("/etc/passwd", "LINK_TARGET"),
        ("../../../../etc/passwd", "LINK_TARGET"),
        ("C:/outside", "LINK_TARGET"),
        ("../missing.so", "LINK_MISSING"),
        ("library-chain.so", "LINK_CYCLE"),
        (".", "LINK_TARGET"),
    ],
)
def test_link_graph_is_bounded_inside_declared_archive(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, target: str, reason: str
) -> None:
    # The active synthetic producer is independently fixed before deriving its mutation.
    assert [
        qualifier.Member("bin/ollama", "0", 80, 0o755, ""),
        qualifier.Member("lib/ollama/cpu/", "5", 0, 0o755, ""),
        qualifier.Member("lib/ollama/cpu/library.so", "0", 17, 0o644, ""),
        qualifier.Member("lib/ollama/cpu/library-link.so", "2", 0, 0o777, "library.so"),
        qualifier.Member("lib/ollama/cpu/library-chain.so", "2", 0, 0o777, "library-link.so"),
    ] == list(qualifier.CENSUS)
    rows = list(qualifier.CENSUS)
    rows[3] = dataclasses.replace(rows[3], link=target)
    monkeypatch.setattr(qualifier, "CENSUS", tuple(rows))
    _refused(artifact.path, reason)


def test_legal_parent_relative_link_resolves_to_a_declared_file(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert artifact.path.exists()
    # The active synthetic producer is independently fixed before deriving its mutation.
    assert [
        qualifier.Member("bin/ollama", "0", 80, 0o755, ""),
        qualifier.Member("lib/ollama/cpu/", "5", 0, 0o755, ""),
        qualifier.Member("lib/ollama/cpu/library.so", "0", 17, 0o644, ""),
        qualifier.Member("lib/ollama/cpu/library-link.so", "2", 0, 0o777, "library.so"),
        qualifier.Member("lib/ollama/cpu/library-chain.so", "2", 0, 0o777, "library-link.so"),
    ] == list(qualifier.CENSUS)
    rows = list(qualifier.CENSUS)
    rows[4] = dataclasses.replace(rows[4], link="../cpu/library.so")
    monkeypatch.setattr(qualifier, "CENSUS", tuple(rows))
    qualifier._validate_census()


@pytest.mark.parametrize("kind", ["truncated", "junk", "second"])
def test_zstd_stream_endings_are_not_silently_ignored(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    if kind == "truncated":
        changed = artifact.compressed[:-3]
        reason = "ZSTD_TRUNCATED"
    elif kind == "junk":
        changed = artifact.compressed + b"not zstd"
        reason = "ZSTD_FORMAT"
    else:
        changed = artifact.compressed + zstd.compress(b"nonzero extra payload")
        reason = "TAR_SIZE"
    _pin(monkeypatch, changed, artifact.raw)
    artifact.path.write_bytes(changed)
    _refused(artifact.path, reason)


def test_concatenated_standard_frames_cover_one_exact_tar(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    compressed = zstd.compress(artifact.raw[:4096]) + zstd.compress(artifact.raw[4096:])
    _pin(monkeypatch, compressed, artifact.raw)
    artifact.path.write_bytes(compressed)
    assert qualifier.qualify(artifact.path)["tar_bytes"] == TAR_LENGTH


def test_decompressed_byte_limit_is_enforced_before_tar_acceptance(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qualifier, "TAR_BYTES", 79)
    _refused(artifact.path, "TAR_SIZE")


def test_chunk_reads_and_source_identity_are_bounded(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qualifier, "CHUNK_BYTES", 512)
    result = qualifier.qualify(artifact.path)
    assert result["tar_bytes"] == TAR_LENGTH
    original = os.fstat
    calls = 0

    def changed(fd: int) -> os.stat_result:
        nonlocal calls
        calls += 1
        if calls == 2:
            with artifact.path.open("ab") as stream:
                stream.write(b"changed")
        return original(fd)

    monkeypatch.setattr(os, "fstat", changed)
    _refused(artifact.path, "ARCHIVE_CHANGED")


def _mutant(monkeypatch: pytest.MonkeyPatch, before: str, after: str) -> ModuleType:
    text = Path(qualifier.__file__).read_text(encoding="utf-8")
    assert text.count(before) == 1
    module = ModuleType("_ollama_server_mutant")
    module.__file__ = qualifier.__file__
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(text.replace(before, after), qualifier.__file__, "exec"), module.__dict__)  # noqa: S102
    return module


@pytest.mark.parametrize("kind", ["elf", "bound"])
def test_real_source_mutants_turn_the_original_control_red(
    artifact: Fixture, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    if kind == "elf":
        raw = bytearray(artifact.raw)
        raw[512:514] = b"MZ"
        _write(artifact, monkeypatch, bytes(raw))
        _refused(artifact.path, "BINARY_ELF")
        module = _mutant(monkeypatch, 'raw[:7] != b"\\x7fELF\\x02\\x01\\x01"', "False")
    else:
        monkeypatch.setattr(qualifier, "TAR_BYTES", 79)
        _refused(artifact.path, "TAR_SIZE")
        module = _mutant(monkeypatch, "if self.tar_bytes > TAR_BYTES:", "if False:")
    for name in ("CENSUS", "ARCHIVE_BYTES", "ARCHIVE_SHA256", "TAR_BYTES"):
        monkeypatch.setattr(module, name, getattr(qualifier, name))
    if kind == "bound":
        # Removing the early read bound reaches the independent final extent check instead.
        with pytest.raises(module.QualificationError, match=r"^TAR_TRAILER$"):
            module.qualify(artifact.path)
    else:
        assert (
            module.qualify(artifact.path)["status"] == "STATIC_OLLAMA_SERVER_QUALIFIED_RUNTIME_OPEN"
        )


@pytest.mark.parametrize("failure_call", [1, 2])
def test_decoder_initialization_failure_is_a_closed_cli_refusal(
    artifact: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure_call: int,
) -> None:
    """The same constructor error is closed on the first and the next zstd frame."""
    compressed = zstd.compress(artifact.raw[:4096]) + zstd.compress(artifact.raw[4096:])
    _pin(monkeypatch, compressed, artifact.raw)
    artifact.path.write_bytes(compressed)
    original = zstd.ZstdDecompressor
    calls = 0

    def controlled(*, options: Mapping[int, int]) -> zstd.ZstdDecompressor:
        nonlocal calls
        calls += 1
        if calls == failure_call:
            raise zstd.ZstdError("private constructor details")
        return original(options=options)

    monkeypatch.setattr(zstd, "ZstdDecompressor", controlled)
    assert qualifier.main(["--artifact", str(artifact.path)]) == 1
    assert calls == failure_call
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "ZSTD_FORMAT"}


def test_cli_refusal_does_not_echo_private_path(
    artifact: Fixture, capsys: pytest.CaptureFixture[str]
) -> None:
    absent = artifact.path.parent / "private-name"
    assert qualifier.main(["--artifact", str(absent)]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "REFUSED", "reason": "INPUT_INVALID"}
