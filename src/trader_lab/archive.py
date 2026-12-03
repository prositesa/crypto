"""Manifest-bound local files for a lab job; no discovery, network or archive deletion.

Raw ZIPs come only from /history/archive. Derived chunks are addressed by the
digest recorded at import. Each cached chunk is verified on its first job read;
the bounded cache reuses that verified object across the job's trials.
"""

import os
import stat
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from pydantic import model_validator

from trader_domain.bar_chunk import MAX_CHUNK_BYTES
from trader_domain.chunk_stream import ChunkStream
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import DataManifest
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.replay_events import AvailabilityPolicy, BarClosed
from trader_domain.risk_records import Sha256Hex

HISTORY_ARCHIVE_ROOT = Path("/history/archive")
LOWEST_PRINTABLE_CODEPOINT = 32


def _relative_name(name: str) -> tuple[str, ...]:
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or str(path) != name
        or "\\" in name
        or ":" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
        or any(ord(char) < LOWEST_PRINTABLE_CODEPOINT for char in name)
    ):
        raise ValueError("archive input must be one manifest-listed relative name")
    return path.parts


def read_local_file(root: Path, name: str, max_bytes: int) -> bytes:
    """Read one bounded regular file through no-follow directory descriptors.

    No path component can redirect this read outside the admitted root. The
    caller supplies a manifest size/allocation bound; a growing file is refused.
    """
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("file byte bound must be a nonnegative native integer")
    parts = _relative_name(name)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        for part in parts[:-1]:
            child = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory,
            )
            os.close(directory)
            directory = child
        descriptor = os.open(
            parts[-1],
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
            dir_fd=directory,
        )
        try:
            observed = os.fstat(descriptor)
            if not stat.S_ISREG(observed.st_mode) or observed.st_size > max_bytes:
                raise ValueError("archive input must be a bounded regular file")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                data = stream.read(max_bytes + 1)
            if len(data) > max_bytes or len(data) != observed.st_size:
                raise ValueError("archive input changed size or exceeded its bound")
            return data
        finally:
            os.close(descriptor)
    finally:
        os.close(directory)


class HistoryArchive:
    """The import port for the one approved raw store, including CHECKSUM siblings."""

    def read_local(self, relative_path: str, max_bytes: int) -> bytes:
        if not relative_path.endswith((".zip", ".zip.CHECKSUM")):
            raise ValueError("raw importer reads only ZIPs and their CHECKSUM siblings")
        return read_local_file(HISTORY_ARCHIVE_ROOT, relative_path, max_bytes)


class StoredChunk(LabModel):
    source_name: Ref
    chunk_sha256: Sha256Hex
    stored_bytes: Nanoseconds
    epoch_id: Ref


class ChunkCatalog(LabModel):
    data_manifest_hash: Sha256Hex
    chunks: tuple[StoredChunk, ...]

    @model_validator(mode="after")
    def _unique(self) -> "ChunkCatalog":
        identities = tuple((row.source_name, row.chunk_sha256) for row in self.chunks)
        if tuple(sorted(set(identities))) != identities:
            raise ValueError("chunk catalog is distinct and ordered by source and digest")
        for row in self.chunks:
            _relative_name(row.source_name)
            if not 0 < row.stored_bytes <= MAX_CHUNK_BYTES:
                raise ValueError("stored chunk exceeds its format allocation bound")
        return self


class ArchiveReader:
    """One job's manifest and bounded verified chunk cache, reused by its trials."""

    def __init__(
        self, root: Path, manifest: DataManifest, catalog: ChunkCatalog, *, cache_bytes: int
    ) -> None:
        if type(cache_bytes) is not int or cache_bytes < MAX_CHUNK_BYTES:
            raise ValueError("job cache must hold at least one bounded chunk")
        if catalog.data_manifest_hash != manifest.data_manifest_hash:
            raise ValueError("chunk catalog belongs to the exact job data manifest")
        sources = {row.name: row for row in manifest.files}
        for row in catalog.chunks:
            source = sources.get(row.source_name)
            normalized = sources.get("chunks/" + row.chunk_sha256 + ".bar")
            if (
                source is None
                or normalized is None
                or normalized.sha256 != row.chunk_sha256
                or row.epoch_id not in source.epoch_ids
                or normalized.epoch_ids != (row.epoch_id,)
            ):
                raise ValueError("only manifest-listed sources and epochs may be replayed")
        self._root = root
        self._catalog = catalog
        self._sources = sources
        self._epochs = {row.epoch_id: row for row in manifest.epochs}
        self._limit = cache_bytes
        self._used = 0
        self._cache: OrderedDict[str, tuple[ChunkStream, int]] = OrderedDict()

    def chunk(self, row: StoredChunk) -> ChunkStream:
        if row not in self._catalog.chunks:
            raise ValueError("unlisted chunks are refused before filesystem access")
        cached = self._cache.get(row.chunk_sha256)
        if cached is not None:
            if cached[0].spec.epoch_id != row.epoch_id:
                raise ValueError("cached chunk belongs to another registered epoch")
            self._cache.move_to_end(row.chunk_sha256)
            return cached[0]
        stored = read_local_file(self._root, row.chunk_sha256 + ".zlib", row.stored_bytes)
        if len(stored) != row.stored_bytes:
            raise ValueError("stored chunk was truncated")
        checked = ChunkStream.from_compressed(stored, expected_sha256=row.chunk_sha256)
        epoch = self._epochs[row.epoch_id]
        if (
            checked.spec.epoch_id != row.epoch_id
            or checked.spec.key != epoch.key
            or checked.spec.family is not epoch.family
        ):
            raise ValueError("chunk belongs to another registered epoch")
        normalized = self._sources["chunks/" + row.chunk_sha256 + ".bar"]
        first, last = checked.candle(0), checked.candle(checked.row_count - 1)
        if (
            first.open_time_ms * NS_PER_MS != normalized.start_ns
            or (last.close_time_ms + 1) * NS_PER_MS != normalized.end_ns
        ):
            raise ValueError("chunk interval disagrees with its manifest row")
        # The uncompressed format cap bounds each retained stream. Account that
        # cap conservatively rather than guessing its private object overhead.
        while self._used + MAX_CHUNK_BYTES > self._limit:
            _, (_, size) = self._cache.popitem(last=False)
            self._used -= size
        self._cache[row.chunk_sha256] = (checked, MAX_CHUNK_BYTES)
        self._used += MAX_CHUNK_BYTES
        return checked

    def bars(self, row: StoredChunk, policy: AvailabilityPolicy) -> Iterator[BarClosed]:
        checked = self.chunk(row)
        for index in range(checked.row_count):
            yield checked.bar_closed(index, policy=policy, source_ref=row.source_name, seq=index)
