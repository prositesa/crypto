"""Verify one offline B10/B14 Ollama model bundle by streaming it once, without holding it.

This is the read half of build_ollama_model_bundle.py (the builder): the check a later
``cli-install`` applies before it unpacks a model bundle (brain plan B10 and B14), and the checker
of the two-build acceptance. The real llama3.2:3b bundle is about 2.02 GB (its model layer alone
is 2,019,377,376 bytes), so nothing is snapshotted: the file is read once in chunks of at most
CHUNK_BYTES, inflated in pieces of at most CHUNK_BYTES and parsed as a stream. Of each blob only
its size, its SHA256, its first GGUF_HEADER.size bytes and, when it is at most the builder's
MAX_JSON_BLOB_BYTES long, its bytes are kept; the vendor manifest and manifest.json are kept only
up to the builder's MAX_MANIFEST_BYTES. The number of members of each kind is bounded before any
of them is kept, so the memory held stays a few MiB whatever the bundle claims.

Custody: lstat must see a regular, non-empty file (a final symlink is not followed); the
descriptor is opened with O_NOFOLLOW, its fstat identity must equal the lstat at open and again
after the last byte, the file must end at its observed size, and the path must still name it.

Envelope: the builder's fixed ten-byte gzip header (FLG 0, MTIME 0, XFL 2, OS 255) and nothing
else before one raw deflate stream; CRC32 and ISIZE are computed over the inflated bytes and
compared with the trailer; nothing may follow the trailer. Acceptance is judged on the inflated
tar, never on the compressed bytes, so any deflate encoding inside that envelope is accepted:
``tar_sha256`` is the encoder-independent identity (the value the builder reports) and
``bundle_sha256`` identifies only this file.

Tar: every 512-byte header must equal what the builder's _TarSink.header writes for its name and
size (REGTYPE, mode MEMBER_MODE, mtime 0, uid/gid 0, empty owner names, tobuf USTAR utf-8
strict); names must be strictly increasing (the sorted order of _stream_members); padding is
zero; after the last member come exactly TAR_END_BLOCKS zero blocks and the RECORDSIZE fill of
_TarSink.finish, and nothing after. The members must be exactly manifest.json, the vendor manifest
at the exact path of its pinned registry and artifact/blobs/sha256-<hex> for every descriptor.

Content, decided after the last byte because manifest.json sorts last: the model named by
manifest.json must be in the builder's closed MODELS and its pin row (builder._row, read at call
time) must equal the vendor manifest's exact size and SHA256 before it is parsed; the vendor
manifest is then parsed by the builder's own parser, every blob's streamed size and SHA256 must
equal its descriptor, the config facts, the GGUF DATA and the strict params object are re-derived
through the builder's own functions, and manifest.json must equal, byte for byte, the canonical
bundle manifest the builder derives from those verified facts. Model bundles created before the
model format was named use trader.cli-bundle.v1 and undergo the same byte checks.

Nothing is extracted, written, installed, loaded or executed, and no signature is verified: the
registry manifest is unsigned and the pin is the only authority. The model-store plan returned is
DATA only (the candidate OLLAMA_MODELS root /data/ollama/models, owner ai-local, mode 0700 and the
store paths of brain plan 3.1 and install-ai-tools.sh); the store contract stays open
(MODEL_STORE_CONTRACT_OPEN) and no layout is claimed as measured. The Qwen row also verifies
the projector GGUF data and its exact vendor schema; the Ollama server stays a separate artifact.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import struct
import sys
import tarfile
import zlib
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, Protocol

# Direct isolated CLI execution still loads this repository's fixed sibling builder.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.deploy import build_ollama_model_bundle as builder
from scripts.deploy.build_ollama_model_bundle import QualificationError

STATUS: Final = "BUNDLE_VERIFIED_RUNTIME_OPEN"
_LEGACY_MODEL_FORMAT: Final = "trader.cli-bundle.v1"
# The largest single read and the largest inflated piece; read at call time.
CHUNK_BYTES: Final = 1024 * 1024
BLOCK: Final = tarfile.BLOCKSIZE
RECORD: Final = tarfile.RECORDSIZE
GZIP_MAGIC: Final = b"\x1f\x8b"
# RFC 1952 trailer: CRC32 and ISIZE, little-endian.
GZIP_TRAILER: Final = struct.Struct("<II")
_OPEN_FLAGS: Final[int] = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
    | getattr(os, "O_CLOEXEC", 0)
)
# The USTAR size field _TarSink.header writes: 11 octal digits and a NUL.
_SIZE_FIELD: Final = re.compile(rb"[0-7]{11}\x00")
_VENDOR_PREFIX: Final = f"{builder.ARTIFACT_DIRECTORY}/manifests/"
_BLOB_MEMBER: Final = re.compile(
    re.escape(builder.ARTIFACT_DIRECTORY) + r"/blobs/sha256-[0-9a-f]{64}"
)
_BUNDLE: Final = "bundle-manifest"
_VENDOR: Final = "vendor-manifest"
_BLOB: Final = "blob"
_BUNDLE_JSON: Final = builder._JsonCodes(  # noqa: SLF001
    "BUNDLE_MANIFEST_JSON",
    "BUNDLE_MANIFEST_DUPLICATE_KEY",
    "BUNDLE_MANIFEST_NON_FINITE",
    "BUNDLE_MANIFEST_INTEGER",
    "BUNDLE_MANIFEST_TYPE",
)

type Identity = tuple[int, int, int, int, int]


@dataclass(frozen=True, slots=True)
class _Record:
    """What streaming kept of one member: never more than its head and a bounded content."""

    name: str
    size: int
    sha256: str
    head: bytes
    content: bytes | None


@dataclass(frozen=True, slots=True)
class _Streamed:
    """The identities computed while streaming and the kept part of every member."""

    bundle_bytes: int
    bundle_sha256: str
    tar_bytes: int
    tar_sha256: str
    records: tuple[_Record, ...]


@dataclass(frozen=True, slots=True)
class _Verified:
    """The pin row, the vendor manifest and its descriptors that every check accepted."""

    row: builder.ModelPin
    vendor_member: str
    vendor: bytes
    blobs: tuple[builder.Blob, ...]
    bundle_format: str


def _identity(info: os.stat_result) -> Identity:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns)


def _observe(path: Path) -> os.stat_result:
    """lstat the bundle: present, a regular file (a final symlink is not followed), not empty."""
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise QualificationError("BUNDLE_MISSING") from exc
    if not stat.S_ISREG(before.st_mode):
        raise QualificationError("BUNDLE_NOT_REGULAR")
    if before.st_size <= 0:
        raise QualificationError("BUNDLE_SIZE")
    return before


def _chunks(path: Path, before: os.stat_result) -> Generator[bytes]:
    """Yield the exact bytes ``before`` observed, at most CHUNK_BYTES per read.

    The descriptor must name that observation when it is opened and after the last read, the
    file must end at its observed size, and the path must still name it afterwards. ctime is
    compared only between observations of the same retained descriptor.
    """
    descriptor = os.open(path, _OPEN_FLAGS)
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(before):
            raise QualificationError("BUNDLE_CHANGED")
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(CHUNK_BYTES, remaining))
            if not chunk:
                raise QualificationError("BUNDLE_CHANGED")
            remaining -= len(chunk)
            yield chunk
        after = os.fstat(descriptor)
        if (
            os.read(descriptor, 1)
            or _identity(after) != _identity(before)
            or after.st_ctime_ns != opened.st_ctime_ns
            or _identity(path.lstat()) != _identity(before)
        ):
            raise QualificationError("BUNDLE_CHANGED")
    finally:
        os.close(descriptor)


def _canonical_header(name: str, size: int) -> bytes:
    """The header the builder's _TarSink.header writes for one regular member."""
    entry = tarfile.TarInfo(name)
    entry.type = tarfile.REGTYPE
    entry.size = size
    entry.mode = builder.MEMBER_MODE
    entry.mtime = 0
    entry.uid = 0
    entry.gid = 0
    entry.uname = ""
    entry.gname = ""
    return entry.tobuf(tarfile.USTAR_FORMAT, "utf-8", "strict")


def _header(block: bytes) -> tuple[str, int]:
    """The name and size of one header, which must be the canonical header for them."""
    field = block[124:136]
    if _SIZE_FIELD.fullmatch(field) is None:
        raise QualificationError("TAR_HEADER")
    size = int(field[:-1], 8)
    try:
        name = block[:100].split(b"\x00", 1)[0].decode("utf-8")
        canonical = _canonical_header(name, size)
    except ValueError as exc:
        raise QualificationError("TAR_HEADER") from exc
    if block != canonical:
        raise QualificationError("TAR_HEADER")
    return name, size


def _kind(name: str) -> str:
    """The one member kind a name may have; any other name is refused before it is read."""
    if name == builder.MANIFEST_MEMBER:
        return _BUNDLE
    if name.startswith(_VENDOR_PREFIX):
        return _VENDOR
    if _BLOB_MEMBER.fullmatch(name) is not None:
        return _BLOB
    raise QualificationError("TAR_MEMBER_NAME")


class StreamAdmissionError(ValueError):
    """A new private streaming limit refused; legacy verifier codes remain unchanged."""


class _RecordSink(Protocol):
    """Optional private DATA tee; callbacks grant no installation authority."""

    def begin(self, name: str, size: int) -> None: ...

    def write(self, data: memoryview) -> None: ...

    def end(self, record: _Record) -> None: ...


@dataclass(frozen=True, slots=True)
class _StreamBounds:
    compressed_bytes: int
    tar_bytes: int


class _TarStream:
    """The canonical USTAR stream of _TarSink, parsed in the order it arrives.

    Every bound is fixed before the first member is kept: at most MAX_LAYERS + 1 blobs, one
    vendor manifest and one manifest.json; a blob's bytes are kept only when it is at most
    MAX_JSON_BLOB_BYTES long, a manifest is refused above MAX_MANIFEST_BYTES.
    """

    def __init__(
        self, *, sink: _RecordSink | None = None, bounds: _StreamBounds | None = None
    ) -> None:
        self._sink = sink
        self._bounds = bounds
        # The builder's bounds, read at call time; they are the only bounds.
        self._retain = builder.MAX_JSON_BLOB_BYTES
        self._manifest_limit = builder.MAX_MANIFEST_BYTES
        self._head_size = builder.GGUF_HEADER.size
        self._limits = {_BLOB: builder.MAX_LAYERS + 1, _VENDOR: 1, _BUNDLE: 1}
        self._counts = dict.fromkeys(self._limits, 0)
        self._block = bytearray()
        self._records: list[_Record] = []
        self._last = ""
        self._next = 0
        self._name = ""
        self._size = 0
        self._remaining = 0
        self._padding = 0
        self._digest = hashlib.sha256()
        self._head = bytearray()
        self._content: bytearray | None = None
        self._end: int | None = None
        self._ended = 0

    def feed(self, data: bytes) -> None:
        """Consume the next inflated tar bytes."""
        view = memoryview(data)
        while view:
            if self._remaining:
                used = self._payload(view)
            elif self._padding:
                used = self._pad(view)
            elif self._end is not None:
                used = self._end_region(view, self._end)
            else:
                used = self._header_bytes(view)
            view = view[used:]

    def close(self) -> tuple[_Record, ...]:
        """The kept records, once the stream ended exactly at the end of its end region."""
        if self._block or self._remaining or self._padding:
            raise QualificationError("TAR_TRUNCATED")
        if self._end is None or self._ended != self._end:
            raise QualificationError("TAR_END")
        return tuple(self._records)

    def _header_bytes(self, view: memoryview) -> int:
        used = min(len(view), BLOCK - len(self._block))
        self._block += view[:used]
        if len(self._block) == BLOCK:
            block = bytes(self._block)
            self._block.clear()
            if block.strip(b"\x00"):
                self._open(block)
            else:
                # The first zero block starts the end region _TarSink.finish writes.
                blocks = BLOCK * builder.TAR_END_BLOCKS
                self._end = blocks + (-(self._next + blocks) % RECORD)
                self._ended = BLOCK
        return used

    def _open(self, block: bytes) -> None:
        name, size = _header(block)
        if name <= self._last:
            raise QualificationError("TAR_ORDER")
        self._last = name
        kind = _kind(name)
        self._counts[kind] += 1
        if self._counts[kind] > self._limits[kind]:
            raise QualificationError("TAR_MEMBER_COUNT")
        if kind == _BLOB:
            keep = size <= self._retain
        elif size > self._manifest_limit:
            raise QualificationError("TAR_MEMBER_SIZE")
        else:
            keep = True
        self._name, self._size, self._remaining = name, size, size
        self._padding = -size % BLOCK
        self._next += BLOCK + size + self._padding
        if self._bounds is not None and self._next > self._bounds.tar_bytes:
            raise StreamAdmissionError("TAR_SIZE")
        self._digest = hashlib.sha256()
        self._head = bytearray()
        self._content = bytearray() if keep else None
        if self._sink is not None:
            self._sink.begin(name, size)
        if not size:
            self._close_member()

    def _payload(self, view: memoryview) -> int:
        used = min(len(view), self._remaining)
        piece = view[:used]
        self._digest.update(piece)
        if self._sink is not None:
            self._sink.write(piece)
        if len(self._head) < self._head_size:
            self._head += piece[: self._head_size - len(self._head)]
        if self._content is not None:
            self._content += piece
        self._remaining -= used
        if not self._remaining:
            self._close_member()
        return used

    def _close_member(self) -> None:
        content = None if self._content is None else bytes(self._content)
        record = _Record(
            self._name, self._size, self._digest.hexdigest(), bytes(self._head), content
        )
        self._records.append(record)
        if self._sink is not None:
            self._sink.end(record)
        self._content = None

    def _pad(self, view: memoryview) -> int:
        used = min(len(view), self._padding)
        if bytes(view[:used]).strip(b"\x00"):
            raise QualificationError("TAR_PADDING")
        self._padding -= used
        return used

    def _end_region(self, view: memoryview, end: int) -> int:
        room = end - self._ended
        if bytes(view[:room]).strip(b"\x00"):
            raise QualificationError("TAR_END_DATA")
        if len(view) > room:
            raise QualificationError("TAR_TRAILING_DATA")
        self._ended += len(view)
        return len(view)


class _Gunzip:
    """One gzip member with the builder's fixed header, inflated in bounded pieces.

    CRC32, ISIZE and the tar SHA256 are computed here over the inflated bytes; every piece is
    handed to ``sink`` and none is kept.
    """

    def __init__(
        self, sink: Callable[[bytes], None], *, bounds: _StreamBounds | None = None
    ) -> None:
        self._sink = sink
        self._bounds = bounds
        self._header = bytearray()
        self._engine = zlib.decompressobj(wbits=-zlib.MAX_WBITS)
        self._trailer = bytearray()
        self._crc = 0
        self.tar_bytes = 0
        self.tar_digest = hashlib.sha256()

    def feed(self, data: bytes) -> None:
        """Consume the next bytes of the bundle file."""
        wanted = len(builder.GZIP_HEADER) - len(self._header)
        if wanted > 0:
            self._header += data[:wanted]
            data = data[wanted:]
            if bytes(self._header) != builder.GZIP_HEADER[: len(self._header)]:
                raise QualificationError("GZIP_HEADER")
        if self._engine.eof:
            self._trail(data)
        elif data:
            self._inflate(data)

    def close(self) -> None:
        """Check that the member ended and that its trailer is exactly the computed one."""
        if len(self._header) < len(builder.GZIP_HEADER):
            raise QualificationError("GZIP_HEADER")
        if not self._engine.eof:
            raise QualificationError("GZIP_TRUNCATED")
        self._extra()
        if len(self._trailer) < GZIP_TRAILER.size:
            raise QualificationError("GZIP_TRAILER")
        crc, size = GZIP_TRAILER.unpack(bytes(self._trailer[: GZIP_TRAILER.size]))
        if crc != self._crc:
            raise QualificationError("GZIP_CRC")
        if size != self.tar_bytes & builder.GZIP_SIZE_MASK:
            raise QualificationError("GZIP_SIZE")

    def _inflate(self, data: bytes) -> None:
        engine = self._engine
        while True:
            try:
                piece = engine.decompress(data, CHUNK_BYTES)
            except zlib.error as exc:
                raise QualificationError("GZIP_INVALID") from exc
            if piece:
                self._crc = zlib.crc32(piece, self._crc)
                self.tar_bytes += len(piece)
                if self._bounds is not None and self.tar_bytes > self._bounds.tar_bytes:
                    raise StreamAdmissionError("TAR_SIZE")
                self.tar_digest.update(piece)
                self._sink(piece)
            if engine.eof:
                self._trail(engine.unused_data)
                return
            data = engine.unconsumed_tail
            # A short piece with no input left means zlib holds no pending output.
            if not data and len(piece) < CHUNK_BYTES:
                return

    def _trail(self, data: bytes) -> None:
        self._trailer += data
        if len(self._trailer) > GZIP_TRAILER.size + len(GZIP_MAGIC):
            self._extra()

    def _extra(self) -> None:
        extra = bytes(self._trailer[GZIP_TRAILER.size :])
        if extra:
            if extra.startswith(GZIP_MAGIC):
                raise QualificationError("GZIP_SECOND_MEMBER")
            raise QualificationError("GZIP_TRAILING_BYTES")


def _stream(path: Path) -> _Streamed:
    """Read the bundle once under custody, inflate it and parse its tar as it arrives."""
    before = _observe(path)
    tar = _TarStream()
    gunzip = _Gunzip(tar.feed)
    digest = hashlib.sha256()
    total = 0
    with closing(_chunks(path, before)) as chunks:
        for chunk in chunks:
            digest.update(chunk)
            total += len(chunk)
            gunzip.feed(chunk)
    gunzip.close()
    records = tar.close()
    return _Streamed(
        total, digest.hexdigest(), gunzip.tar_bytes, gunzip.tar_digest.hexdigest(), records
    )


def _verify_held_bundle(
    descriptor: int,
    bounds: _StreamBounds,
    sink: _RecordSink,
    checkpoint: Callable[[], None],
) -> tuple[_Streamed, _Verified]:
    """Private bounded read of a caller-held descriptor; never selects a destination.

    The storage consumer owns approval, descriptor custody, staging and publication.
    This function only tees already-framed member DATA before the final semantic check.
    """
    tar = _TarStream(sink=sink, bounds=bounds)
    gunzip = _Gunzip(tar.feed, bounds=bounds)
    digest = hashlib.sha256()
    total = 0
    while total < bounds.compressed_bytes:
        checkpoint()
        chunk = os.pread(descriptor, min(CHUNK_BYTES, bounds.compressed_bytes - total), total)
        if not chunk:
            raise QualificationError("BUNDLE_CHANGED")
        total += len(chunk)
        digest.update(chunk)
        gunzip.feed(chunk)
    checkpoint()
    if os.pread(descriptor, 1, total):
        raise QualificationError("BUNDLE_CHANGED")
    gunzip.close()
    records = tar.close()
    if gunzip.tar_bytes != bounds.tar_bytes:
        raise StreamAdmissionError("TAR_SIZE")
    streamed = _Streamed(
        total, digest.hexdigest(), gunzip.tar_bytes, gunzip.tar_digest.hexdigest(), records
    )
    verified = _check({record.name: record for record in records})
    checkpoint()
    return streamed, verified


def _member_bytes(records: Mapping[str, _Record], name: str) -> bytes:
    record = records.get(name)
    if record is None or record.content is None:
        raise QualificationError("TAR_MEMBER_SET")
    return record.content


def _blob_member(blob: builder.Blob) -> str:
    return builder._member(builder._store_blob(blob))  # noqa: SLF001


def _json_blob(records: Mapping[str, _Record], blob: builder.Blob) -> bytes:
    """The kept bytes of a JSON blob; a JSON blob above the bound was never kept."""
    content = records[_blob_member(blob)].content
    if content is None:
        raise QualificationError("JSON_BLOB_SIZE")
    return content


def _model(data: dict[str, object]) -> str:
    """The model manifest.json names, accepted only from the builder's closed MODELS."""
    model = data.get("model")
    if type(model) is not str or model not in builder.MODELS:
        raise QualificationError("MODEL_UNKNOWN")
    return model


def _qualified(
    records: Mapping[str, _Record], blobs: tuple[builder.Blob, ...], row: builder.ModelPin
) -> builder._Qualified:
    """Re-derive the config facts, the GGUF DATA and the params check from the kept bytes.

    No file identity exists for a member of a bundle, so ``identities`` stays empty; the bundle
    manifest uses only the config facts and the GGUF DATA.
    """
    config, layers = blobs[0], blobs[1:]
    facts = builder._config_facts(_json_blob(records, config), layers, row)  # noqa: SLF001
    (model,) = [layer for layer in layers if layer.media_type == builder.MODEL_MEDIA_TYPE]
    (params,) = [layer for layer in layers if layer.media_type == builder.PARAMS_MEDIA_TYPE]
    gguf = builder._gguf(records[_blob_member(model)].head)  # noqa: SLF001
    builder._strict_json(_json_blob(records, params), builder._PARAMS_JSON)  # noqa: SLF001
    projectors = [layer for layer in layers if layer.media_type == builder.PROJECTOR_MEDIA_TYPE]
    projector = builder._gguf(records[_blob_member(projectors[0])].head) if projectors else None  # noqa: SLF001
    drafts = [layer for layer in layers if layer.media_type == builder.DRAFT_MEDIA_TYPE]
    draft = builder._gguf(records[_blob_member(drafts[0])].head) if drafts else None  # noqa: SLF001
    identities: dict[str, builder.Identity] = {}
    return builder._Qualified(  # noqa: SLF001
        MappingProxyType(identities),
        MappingProxyType(facts),
        MappingProxyType(gguf),
        MappingProxyType(projector) if projector is not None else None,
        MappingProxyType(draft) if draft is not None else None,
    )


def _check(records: Mapping[str, _Record]) -> _Verified:
    """Every content check, after the last byte: manifest.json sorts after every artifact."""
    raw = _member_bytes(records, builder.MANIFEST_MEMBER)
    data = builder._strict_json(raw, _BUNDLE_JSON)  # noqa: SLF001
    model = _model(data)
    row = builder._row(model)  # noqa: SLF001
    name, tag = builder._parts(model)  # noqa: SLF001
    vendor_member = builder._member(builder._store_manifest(name, tag))  # noqa: SLF001
    vendor = _member_bytes(records, vendor_member)
    # The exact size and SHA256 of the pin are compared before the vendor manifest is parsed.
    pinned = (row.manifest_bytes, row.manifest_sha256)
    if (len(vendor), hashlib.sha256(vendor).hexdigest()) != pinned:
        raise QualificationError("MANIFEST_PIN")
    blobs = builder._model_manifest(vendor, row)  # noqa: SLF001
    members = {_blob_member(blob): blob for blob in blobs}
    if set(records) != {builder.MANIFEST_MEMBER, vendor_member, *members}:
        raise QualificationError("TAR_MEMBER_SET")
    for member, blob in members.items():
        if records[member].size != blob.size:
            raise QualificationError("BLOB_SIZE")
        if records[member].sha256 != blob.sha256:
            raise QualificationError("BLOB_DIGEST")
    qualified = _qualified(records, blobs, row)
    expected = builder._bundle_manifest(row, vendor, blobs, qualified)  # noqa: SLF001
    bundle_format = builder.BUNDLE_FORMAT
    if data.get("format") == _LEGACY_MODEL_FORMAT and model not in {
        builder.DISTILLED_MODEL,
        builder.GEMMA_MODEL,
    }:
        bundle_format = _LEGACY_MODEL_FORMAT
        expected["format"] = bundle_format
    if builder._canonical(expected) != raw:  # noqa: SLF001
        raise QualificationError("BUNDLE_MANIFEST_MISMATCH")
    return _Verified(row, vendor_member, vendor, blobs, bundle_format)


def _store_plan(verified: _Verified) -> dict[str, object]:
    """The candidate model-store layout as DATA; performs no filesystem effect."""
    name, tag = builder._parts(verified.row.model)  # noqa: SLF001
    rows: list[dict[str, object]] = [
        {
            "member": verified.vendor_member,
            "path": builder._store_manifest(name, tag),  # noqa: SLF001
            "bytes": len(verified.vendor),
            "sha256": hashlib.sha256(verified.vendor).hexdigest(),
        }
    ]
    rows.extend(
        {
            "member": _blob_member(blob),
            "path": builder._store_blob(blob),  # noqa: SLF001
            "bytes": blob.size,
            "sha256": blob.sha256,
        }
        for blob in verified.blobs
    )
    return {
        "variable": builder.MODEL_STORE_VARIABLE,
        "root": builder.MODEL_STORE_ROOT,
        "owner": builder.MODEL_STORE_OWNER,
        "mode": builder.MODEL_STORE_MODE,
        "effects_performed": False,
        "rows": rows,
    }


def verify_bundle(path: Path) -> dict[str, object]:
    """Verify one bundle by streaming it once; never extract, install, load or execute it."""
    streamed = _stream(path)
    verified = _check({record.name: record for record in streamed.records})
    _name, tag = builder._parts(verified.row.model)  # noqa: SLF001
    return {
        "status": STATUS,
        "format": verified.bundle_format,
        "model": verified.row.model,
        "provider": verified.row.provider,
        "version": tag,
        "bundle_bytes": streamed.bundle_bytes,
        "bundle_sha256": streamed.bundle_sha256,
        "tar_bytes": streamed.tar_bytes,
        "tar_sha256": streamed.tar_sha256,
        "artifact_sha256": hashlib.sha256(verified.vendor).hexdigest(),
        "blob_count": len(verified.blobs),
        "blob_bytes": sum(blob.size for blob in verified.blobs),
        "installed_layout_measured": False,
        "open_reason": builder.OPEN_REASON,
        "signature_verified": False,
        "executed": False,
        "installed": False,
        "loaded": False,
        "model_store_plan": _store_plan(verified),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = verify_bundle(args.bundle)
    except (QualificationError, ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, QualificationError) else "INPUT_INVALID"
        print(json.dumps({"status": "REFUSED", "reason": reason}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
