"""Read-only qualification of the pinned Ollama 0.40.3 Linux ARM64 server archive.

The complete compressed file is hashed before parsing. A second hash covers the streaming
read of the same retained descriptor while a bounded stdlib Zstandard decoder inspects the
exact GNU tar member census. Regular bytes are hashed in chunks; nothing is extracted,
loaded, installed or executed. Safe relative library symlinks are retained as archive DATA.
Only bin/ollama's ELF header is interpreted. CUDA/Jetpack availability, runtime version,
ownership, installed-tree identity and activation remain unqualified.
"""

import argparse
import hashlib
import json
import os
import stat
import struct
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Final

from compression import zstd

VERSION: Final = "0.40.3"
SOURCE_URL: Final = (
    "https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst"
)
ARCHIVE_BYTES: Final = 1_558_419_074
ARCHIVE_SHA256: Final = "5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8"
TAR_BYTES: Final = 2_248_079_360
CHUNK_BYTES: Final = 1024 * 1024
BLOCK_BYTES: Final = 512
ELF_HEADER_BYTES: Final = 64
ELF_AARCH64: Final = 183
# Static RFC8878 header of the pinned artifact: window descriptor 0x68 -> 8 MiB.
WINDOW_LOG_MAX: Final = 23
GNU_MAGIC: Final = b"ustar  \0"
STATUS: Final = "STATIC_OLLAMA_SERVER_QUALIFIED_RUNTIME_OPEN"


class QualificationError(ValueError):
    """Closed diagnostic without echoing file contents or private paths."""


@dataclass(frozen=True, slots=True)
class Member:
    name: str
    kind: str
    size: int
    mode: int
    link: str


# Literal official member census, including original directory slashes and relative links.
# Recorded from the checksum-verified archive; this table is never read from user input.
CENSUS: Final = (
    Member("bin/ollama", "0", 27537032, 0o755, ""),
    Member("lib/ollama/CPP_HTTPLIB_LICENSE", "0", 1075, 0o644, ""),
    Member("lib/ollama/GO_LICENSE", "0", 122002, 0o644, ""),
    Member("lib/ollama/LLAMA_CPP_LICENSE", "0", 1078, 0o644, ""),
    Member("lib/ollama/LLAMA_CPP_VENDORS_LICENSE", "0", 7257, 0o644, ""),
    Member("lib/ollama/cuda_v12/", "5", 0, 0o755, ""),
    Member("lib/ollama/cuda_v12/libcudart.so.12", "2", 0, 0o777, "libcudart.so.12.8.90"),
    Member("lib/ollama/cuda_v12/libcublasLt.so.12.8.5.5", "0", 719833184, 0o755, ""),
    Member("lib/ollama/cuda_v12/libcublas.so.12", "2", 0, 0o777, "libcublas.so.12.8.5.5"),
    Member("lib/ollama/cuda_v12/libcublasLt.so.12", "2", 0, 0o777, "libcublasLt.so.12.8.5.5"),
    Member("lib/ollama/cuda_v12/libggml-cuda.so", "0", 416305680, 0o755, ""),
    Member("lib/ollama/cuda_v12/libcudart.so.12.8.90", "0", 724096, 0o755, ""),
    Member("lib/ollama/cuda_v12/libcublas.so.12.8.5.5", "0", 115326664, 0o755, ""),
    Member("lib/ollama/cuda_v13/", "5", 0, 0o755, ""),
    Member("lib/ollama/cuda_v13/libcublasLt.so.13", "2", 0, 0o777, "libcublasLt.so.13.1.1.3"),
    Member("lib/ollama/cuda_v13/libcudart.so.13.0.96", "0", 707752, 0o755, ""),
    Member("lib/ollama/cuda_v13/libggml-cuda.so", "0", 252203552, 0o755, ""),
    Member("lib/ollama/cuda_v13/libcublasLt.so.13.1.1.3", "0", 629945952, 0o755, ""),
    Member("lib/ollama/cuda_v13/libcublas.so.13.1.1.3", "0", 61910216, 0o755, ""),
    Member("lib/ollama/cuda_v13/libcublas.so.13", "2", 0, 0o777, "libcublas.so.13.1.1.3"),
    Member("lib/ollama/cuda_v13/libcudart.so.13", "2", 0, 0o777, "libcudart.so.13.0.96"),
    Member("lib/ollama/libggml-base.so", "2", 0, 0o777, "libggml-base.so.0"),
    Member("lib/ollama/libggml-base.so.0", "2", 0, 0o777, "libggml-base.so.0.25.3"),
    Member("lib/ollama/libggml-base.so.0.25.3", "0", 858848, 0o755, ""),
    Member("lib/ollama/libggml-cpu-armv8.0_1.so", "0", 923952, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv8.2_1.so", "0", 923624, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv8.2_2.so", "0", 923624, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv8.2_3.so", "0", 923616, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv8.6_1.so", "0", 989104, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv8.6_2.so", "0", 989104, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv9.2_1.so", "0", 989104, 0o644, ""),
    Member("lib/ollama/libggml-cpu-armv9.2_2.so", "0", 989104, 0o644, ""),
    Member("lib/ollama/libggml.so", "2", 0, 0o777, "libggml.so.0"),
    Member("lib/ollama/libggml.so.0", "2", 0, 0o777, "libggml.so.0.25.3"),
    Member("lib/ollama/libggml.so.0.25.3", "0", 266216, 0o755, ""),
    Member("lib/ollama/libgomp.so.1", "2", 0, 0o777, "libgomp.so.1.0.0"),
    Member("lib/ollama/libgomp.so.1.0.0", "0", 271576, 0o755, ""),
    Member("lib/ollama/libllama-common.so", "2", 0, 0o777, "libllama-common.so.0"),
    Member("lib/ollama/libllama-common.so.0", "2", 0, 0o777, "libllama-common.so.0.5.0"),
    Member("lib/ollama/libllama-common.so.0.5.0", "0", 4614416, 0o755, ""),
    Member("lib/ollama/libllama-quantize-impl.so", "0", 68560, 0o755, ""),
    Member("lib/ollama/libllama-server-impl.so", "0", 3168584, 0o755, ""),
    Member("lib/ollama/libllama.so", "2", 0, 0o777, "libllama.so.0"),
    Member("lib/ollama/libllama.so.0", "2", 0, 0o777, "libllama.so.0.5.0"),
    Member("lib/ollama/libllama.so.0.5.0", "0", 3763160, 0o755, ""),
    Member("lib/ollama/libmtmd.so", "2", 0, 0o777, "libmtmd.so.0"),
    Member("lib/ollama/libmtmd.so.0", "2", 0, 0o777, "libmtmd.so.0.5.0"),
    Member("lib/ollama/libmtmd.so.0.5.0", "0", 1385096, 0o755, ""),
    Member("lib/ollama/libomp.so", "0", 1231728, 0o755, ""),
    Member("lib/ollama/llama-quantize", "0", 68384, 0o755, ""),
    Member("lib/ollama/llama-server", "0", 68384, 0o755, ""),
)


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _path(name: str) -> tuple[str, ...]:
    if not name or "\\" in name or "\0" in name or ":" in name or not name.isascii():
        raise QualificationError("MEMBER_PATH")
    parts = tuple(name.split("/"))
    if any(part in {"", ".", ".."} for part in parts):
        raise QualificationError("MEMBER_PATH")
    if parts != ("bin", "ollama") and parts[:2] != ("lib", "ollama"):
        raise QualificationError("MEMBER_PATH")
    return parts


def _link_target(name: str, target: str) -> str:
    if (
        not target
        or target.startswith("/")
        or "\\" in target
        or "\0" in target
        or ":" in target
        or not target.isascii()
    ):
        raise QualificationError("LINK_TARGET")
    parts = list(_path(name)[:-1])
    for part in target.split("/"):
        if part in {"", "."}:
            raise QualificationError("LINK_TARGET")
        if part == "..":
            if not parts:
                raise QualificationError("LINK_TARGET")
            parts.pop()
        else:
            parts.append(part)
    resolved = "/".join(parts)
    _path(resolved)
    return resolved


def _member_name(row: Member) -> str:
    name = row.name[:-1] if row.kind == "5" and row.name.endswith("/") else row.name
    _path(name)
    if row.kind not in {"0", "2", "5"} or row.size < 0:
        raise QualificationError("MEMBER_KIND")
    if row.kind != "0" and row.size != 0:
        raise QualificationError("MEMBER_SIZE")
    allowed = {"0": {0o644, 0o755}, "2": {0o777}, "5": {0o755}}
    if row.mode not in allowed[row.kind]:
        raise QualificationError("MEMBER_MODE")
    if (row.kind == "2") != bool(row.link):
        raise QualificationError("LINK_TARGET")
    return name


def _link_resolves(name: str, row: Member, by_name: dict[str, Member]) -> None:
    target = _link_target(name, row.link)
    seen = {name}
    while True:
        if target in seen:
            raise QualificationError("LINK_CYCLE")
        seen.add(target)
        item = by_name.get(target)
        if item is None:
            raise QualificationError("LINK_MISSING")
        if item.kind == "0":
            return
        if item.kind != "2":
            raise QualificationError("LINK_TARGET")
        target = _link_target(target, item.link)


def _validate_census() -> None:
    by_name: dict[str, Member] = {}
    for row in CENSUS:
        name = _member_name(row)
        if name in by_name:
            raise QualificationError("CENSUS_DUPLICATE")
        by_name[name] = row
    for name, row in by_name.items():
        parents = _path(name)[:-1]
        for count in range(1, len(parents) + 1):
            parent = by_name.get("/".join(parents[:count]))
            if parent is not None and parent.kind != "5":
                raise QualificationError("MEMBER_PARENT")
        if row.kind == "2":
            _link_resolves(name, row, by_name)


def _new_decoder() -> zstd.ZstdDecompressor:
    try:
        return zstd.ZstdDecompressor(
            options={zstd.DecompressionParameter.window_log_max: WINDOW_LOG_MAX}
        )
    except zstd.ZstdError as exc:
        raise QualificationError("ZSTD_FORMAT") from exc


class _Reader:
    """Bounded zstd frames; exact archive hash binds all compressed frames and bytes."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.decoder = _new_decoder()
        self.compressed_hash = hashlib.sha256()
        self.compressed_bytes = 0
        self.tar_bytes = 0
        self.tar_hash = hashlib.sha256()
        self.ended = False
        self.pending = b""

    def _compressed(self) -> bytes:
        raw = self.stream.read(min(CHUNK_BYTES, ARCHIVE_BYTES - self.compressed_bytes + 1))
        self.compressed_bytes += len(raw)
        self.compressed_hash.update(raw)
        if self.compressed_bytes > ARCHIVE_BYTES:
            raise QualificationError("ARCHIVE_CHANGED")
        return raw

    def read(self, size: int) -> bytes:
        if not 0 < size <= CHUNK_BYTES:
            raise QualificationError("READ_BOUND")
        if self.ended:
            return b""
        while True:
            if self.decoder.eof:
                # Standard zstd concatenated/skippable frames are legal containers; the
                # exact trusted compressed identity and final tar extent bind all of them.
                self.pending = self.decoder.unused_data or self._compressed()
                if not self.pending:
                    self.ended = True
                    return b""
                self.decoder = _new_decoder()
            if self.decoder.needs_input:
                raw = self.pending or self._compressed()
                self.pending = b""
                if not raw:
                    raise QualificationError("ZSTD_TRUNCATED")
            else:
                raw = b""
            try:
                data = self.decoder.decompress(raw, size)
            except zstd.ZstdError as exc:
                raise QualificationError("ZSTD_FORMAT") from exc
            self.tar_bytes += len(data)
            self.tar_hash.update(data)
            if self.tar_bytes > TAR_BYTES:
                raise QualificationError("TAR_SIZE")
            if data:
                return data

    def exact(self, size: int) -> bytes:
        if not 0 <= size <= CHUNK_BYTES:
            raise QualificationError("READ_BOUND")
        result = bytearray()
        while len(result) < size:
            chunk = self.read(size - len(result))
            if not chunk:
                raise QualificationError("TAR_TRUNCATED")
            result.extend(chunk)
        return bytes(result)


def _header(raw: bytes, expected: Member) -> None:
    if raw[257:265] != GNU_MAGIC or raw[:100].split(b"\0", 1)[0] != expected.name.encode("ascii"):
        raise QualificationError("TAR_HEADER")
    try:
        member = tarfile.TarInfo.frombuf(raw, "ascii", "strict")
    except (tarfile.TarError, ValueError, UnicodeError) as exc:
        raise QualificationError("TAR_HEADER") from exc
    name = expected.name.rstrip("/") if expected.kind == "5" else expected.name
    if member.name != name or member.type != expected.kind.encode("ascii"):
        raise QualificationError("MEMBER_CENSUS")
    if (
        member.size != expected.size
        or member.mode != expected.mode
        or member.linkname != expected.link
    ):
        raise QualificationError("MEMBER_CENSUS")


def _elf(raw: bytes) -> dict[str, object]:
    if len(raw) != ELF_HEADER_BYTES or raw[:7] != b"\x7fELF\x02\x01\x01":
        raise QualificationError("BINARY_ELF")
    kind, machine, version = struct.unpack_from("<HHI", raw, 16)
    if kind not in {2, 3} or machine != ELF_AARCH64 or version != 1:
        raise QualificationError("BINARY_ARCH")
    return {
        "class": "ELF64",
        "byte_order": "little",
        "machine": "AArch64",
        "type": kind,
        "header_hex": raw.hex(),
    }


def _inspect(reader: _Reader) -> tuple[list[dict[str, object]], dict[str, object]]:
    inventory: list[dict[str, object]] = []
    binary: dict[str, object] | None = None
    for row in CENSUS:
        _header(reader.exact(BLOCK_BYTES), row)
        digest = hashlib.sha256()
        prefix = bytearray()
        remaining = row.size
        while remaining:
            chunk = reader.exact(min(remaining, CHUNK_BYTES))
            digest.update(chunk)
            if row.name == "bin/ollama" and len(prefix) < ELF_HEADER_BYTES:
                prefix.extend(chunk[: ELF_HEADER_BYTES - len(prefix)])
            remaining -= len(chunk)
        padding = reader.exact(-row.size % BLOCK_BYTES)
        if padding.strip(b"\0"):
            raise QualificationError("TAR_PADDING")
        inventory.append(
            {
                "path": row.name.rstrip("/"),
                "type": row.kind,
                "bytes": row.size,
                "mode": f"{row.mode:04o}",
                "link_target": row.link,
                "sha256": digest.hexdigest() if row.kind == "0" else None,
            }
        )
        if row.name == "bin/ollama":
            binary = _elf(bytes(prefix))
    trailer = 0
    while chunk := reader.read(CHUNK_BYTES):
        if chunk.strip(b"\0"):
            raise QualificationError("TAR_TRAILER")
        trailer += len(chunk)
    if trailer < 2 * BLOCK_BYTES or trailer % BLOCK_BYTES or reader.tar_bytes != TAR_BYTES:
        raise QualificationError("TAR_TRAILER")
    if binary is None:
        raise QualificationError("BINARY_MISSING")
    return inventory, binary


def qualify(path: Path) -> dict[str, object]:
    """Read and qualify the pinned archive without extraction or runtime authority."""
    _validate_census()
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError("INPUT_NOT_REGULAR")
    if before.st_size != ARCHIVE_BYTES:
        raise QualificationError("ARCHIVE_SIZE")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if _identity(opened) != _identity(before):
            raise QualificationError("ARCHIVE_CHANGED")
        digest = hashlib.sha256()
        count = 0
        while chunk := stream.read(CHUNK_BYTES):
            count += len(chunk)
            if count > ARCHIVE_BYTES:
                raise QualificationError("ARCHIVE_CHANGED")
            digest.update(chunk)
        if count != ARCHIVE_BYTES or digest.hexdigest() != ARCHIVE_SHA256:
            raise QualificationError("ARCHIVE_SHA256")
        stream.seek(0)
        reader = _Reader(stream)
        inventory, binary = _inspect(reader)
        if (
            reader.compressed_bytes != ARCHIVE_BYTES
            or reader.compressed_hash.hexdigest() != ARCHIVE_SHA256
        ):
            raise QualificationError("ARCHIVE_CHANGED")
        if _identity(os.fstat(stream.fileno())) != _identity(opened) or _identity(
            path.lstat()
        ) != _identity(before):
            raise QualificationError("ARCHIVE_CHANGED")
    return {
        "status": STATUS,
        "provider": "ollama",
        "declared_version": VERSION,
        "source_url": SOURCE_URL,
        "archive_bytes": count,
        "archive_sha256": digest.hexdigest(),
        "tar_bytes": reader.tar_bytes,
        "tar_sha256": reader.tar_hash.hexdigest(),
        "members": inventory,
        "binary": binary,
        "runtime_version_observed": None,
        "installed_tree_measured": False,
        "signature_verified": False,
        "executed": False,
        "installed": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = qualify(args.artifact)
    except (QualificationError, OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
