"""Core's append-only derived chunk/import publication (BT5).

Files are published exclusively after fsync. Import rows follow their chunk,
so an interrupted publication never advertises an incomplete chunk. Existing
versions remain available to already registered jobs; this store deletes none.
"""

import hashlib
import os
import stat
from contextlib import suppress
from pathlib import Path

from pydantic import TypeAdapter

from trader.labdata.importer import ImportRecord
from trader_domain.bar_chunk import MAX_CHUNK_BYTES
from trader_domain.event_archive import EncodedEventArchive
from trader_domain.risk_records import Sha256Hex

_DIGEST: TypeAdapter[str] = TypeAdapter(Sha256Hex)


def _same_file(parent: int, name: str, expected: bytes) -> bool:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent
    )
    try:
        observed = os.fstat(descriptor)
        if not stat.S_ISREG(observed.st_mode) or observed.st_size != len(expected):
            return False
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            return stream.read(len(expected) + 1) == expected
    finally:
        os.close(descriptor)


def _publish(directory: Path, name: str, data: bytes) -> None:
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    pending, created = name + ".pending", False
    try:
        try:
            descriptor = os.open(
                pending,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=parent,
            )
            created = True
            try:
                with os.fdopen(descriptor, "wb", closefd=False) as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(descriptor)
            finally:
                os.close(descriptor)
            try:
                os.link(pending, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            except FileExistsError:
                if not _same_file(parent, name, data):
                    raise ValueError(
                        "an existing immutable import file has different bytes"
                    ) from None
            os.fsync(parent)
        finally:
            if created:
                os.unlink(pending, dir_fd=parent)
                os.fsync(parent)
    finally:
        os.close(parent)


class ChunkStore:
    """A single Core import producer writes this cache through the BT5 sink port."""

    def __init__(self, root: Path) -> None:
        self._chunks, self._records = root / "chunks", root / "imports"
        self._events = root / "events"
        # The caller admits/creates the lab data root. Fixed children cannot
        # substitute a symlink for a cache directory at publication time.
        parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            for name in ("chunks", "imports", "events"):
                with suppress(FileExistsError):
                    os.mkdir(name, mode=0o700, dir_fd=parent)
                descriptor = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=parent,
                )
                os.close(descriptor)
            # Retry this barrier even if a previous mkdir succeeded before a
            # failed fsync. No origin can advertise an unpersisted directory.
            os.fsync(parent)
        finally:
            os.close(parent)

    def put_chunk(self, digest: str, data: bytes) -> None:
        checked = _DIGEST.validate_python(digest, strict=True)
        if type(data) is not bytes or not 0 < len(data) <= MAX_CHUNK_BYTES:
            raise ValueError("stored chunk exceeds its format byte bound")
        _publish(self._chunks, checked + ".zlib", data)

    def append_record(self, record: ImportRecord) -> None:
        checked = ImportRecord.model_validate(record)
        chunk = self._chunks / (checked.chunk_digest + ".zlib")
        observed = chunk.lstat()
        if not stat.S_ISREG(observed.st_mode) or observed.st_size != checked.chunk_stored_bytes:
            raise ValueError("a complete published chunk must precede its import row")
        _publish(self._records, checked.digest() + ".json", checked.canonical_bytes())

    def put_events(self, archive: EncodedEventArchive) -> str:
        """Publish completed original parser output before admitting its manifest.

        Publish the original source/derived-file association only after the event
        file is durable. No record or manifest advertises an incomplete file.
        """
        _publish(self._events, archive.normalized.sha256 + ".jsonl", archive.data)
        record = archive.record_bytes()
        digest = hashlib.sha256(record).hexdigest()
        _publish(self._records, digest + ".json", record)
        return digest
