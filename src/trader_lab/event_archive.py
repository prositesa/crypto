"""Read registered normalized market events with one bounded verified job cache."""

import hashlib
from collections import OrderedDict
from collections.abc import Callable, Generator, Iterator
from contextlib import AbstractContextManager
from pathlib import Path

from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.event_archive import (
    EventArchiveAssociation,
    iter_event_archive,
    require_bound,
)
from trader_domain.replay_events import ReplayEvent, event_order_key
from trader_domain.replay_read import (
    EventOrderKey,
    EventReadEnd,
    EventReadPrefix,
    EventReadReceipt,
)
from trader_lab.archive import read_local_file


class _Prefix:
    def __init__(self) -> None:
        self.offset = 0
        self.count = 0
        self.digest = hashlib.sha256()
        self.first: EventOrderKey | None = None
        self.last: EventOrderKey | None = None
        self.exchange: tuple[int, int] | None = None
        self.available: tuple[int, int] | None = None

    def parsed(self, event: ReplayEvent, offset: int, count: int, raw: bytes) -> None:
        self.offset, self.count = offset, count
        self.digest.update(raw)
        self.last = event_order_key(event)
        if self.first is None:
            self.first = self.last
        self.exchange = self._range(self.exchange, event.exchange_ns)
        self.available = self._range(self.available, event.available_ns)

    @staticmethod
    def _range(previous: tuple[int, int] | None, stamp: int) -> tuple[int, int]:
        return (
            (stamp, stamp)
            if previous is None
            else (min(previous[0], stamp), max(previous[1], stamp))
        )

    def snapshot(self) -> EventReadPrefix:
        return EventReadPrefix(
            self.offset,
            self.count,
            self.digest.hexdigest(),
            self.first,
            self.last,
            None if self.exchange is None else self.exchange[0],
            None if self.exchange is None else self.exchange[1],
            None if self.available is None else self.available[0],
            None if self.available is None else self.available[1],
        )


class _ReadState:
    def __init__(
        self,
        manifest: DataManifest,
        source: ManifestFile,
        association_file: ManifestFile | None,
        association: EventArchiveAssociation | None,
    ) -> None:
        self.manifest_sha256 = manifest.data_manifest_hash
        self.source, self.association_file, self.association = source, association_file, association
        self.parsed = _Prefix()
        self.returned = self.parsed.snapshot()
        self.end: EventReadEnd = "OPEN"
        self.error_type: str | None = None
        self.cleanup_error_type: str | None = None
        self.local_cleanup_pending = True

    def fail(self, error: BaseException) -> None:
        self.end = "FAILED"
        if self.error_type is None:
            self.error_type = type(error).__name__

    def snapshot(self) -> EventReadReceipt:
        return EventReadReceipt(
            self.manifest_sha256,
            self.source,
            self.association_file,
            self.association,
            self.source.size_bytes,
            self.source.sha256,
            self.parsed.snapshot(),
            self.returned,
            self.end,
            self.error_type,
            self.cleanup_error_type,
            self.local_cleanup_pending,
        )


class EventArchiveStream(Iterator[ReplayEvent], AbstractContextManager["EventArchiveStream"]):
    """A closeable iterator retains bounded read progress, including before first next()."""

    def __init__(
        self,
        events: Generator[ReplayEvent],
        release: Callable[["EventArchiveStream"], None],
        state: _ReadState,
    ) -> None:
        self._events: Generator[ReplayEvent] | None = events
        self._release = release
        self._state = state
        self._release_error: BaseException | None = None

    def snapshot(self) -> EventReadReceipt:
        return self._state.snapshot()

    def __next__(self) -> ReplayEvent:
        if self._events is None or self._state.end != "OPEN":
            raise StopIteration
        try:
            event = next(self._events)
        except StopIteration:
            self._finish()
            raise
        except BaseException as error:
            self._failed(error)
            raise
        self._state.returned = self._state.parsed.snapshot()
        return event

    def _finish(self) -> None:
        expected = self._state.association
        if expected is not None and expected.row_count != self._state.parsed.count:
            error = ValueError("event file count differs from its registered association")
            self._failed(error)
            raise error
        self._state.end = "EOF"
        self.close()

    def _failed(self, error: BaseException) -> None:
        self._state.fail(error)
        try:
            self.close()
        except BaseException as cleanup:
            error.add_note("event stream cleanup also failed: " + type(cleanup).__name__)
            raise error from cleanup

    def close(self) -> None:
        if self._release_error is not None:
            raise RuntimeError(
                "event stream local release remains unresolved"
            ) from self._release_error
        if self._events is None:
            return
        try:
            self._events.close()
        except BaseException as error:
            self._state.cleanup_error_type = type(error).__name__
            self._state.fail(error)
            raise
        self._events = None
        try:
            self._release(self)
        except BaseException as error:
            self._release_error = error
            self._state.cleanup_error_type = type(error).__name__
            self._state.fail(error)
            raise
        self._state.local_cleanup_pending = False
        if self._state.end == "OPEN":
            self._state.end = "CLOSED"

    def __exit__(self, *exc: object) -> None:
        self.close()


class EventArchiveReader(AbstractContextManager["EventArchiveReader"]):
    def __init__(
        self,
        root: Path,
        manifest: DataManifest,
        *,
        cache_bytes: int,
        max_file_bytes: int,
        max_line_bytes: int,
        max_events: int,
        checkpoint: Callable[[], None],
    ) -> None:
        for bound in (cache_bytes, max_file_bytes, max_line_bytes, max_events):
            require_bound(bound)
        if cache_bytes < max_file_bytes:
            raise ValueError("event cache must hold one admitted file")
        self._root, self._manifest = root, manifest
        self._cache_limit, self._file_limit = cache_bytes, max_file_bytes
        self._line_limit, self._event_limit = max_line_bytes, max_events
        self._checkpoint = checkpoint
        self._used = 0
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._pins: dict[str, int] = {}
        self._active: list[EventArchiveStream] = []
        self._closed = False

    def events(
        self,
        source: ManifestFile,
        *,
        association: ManifestFile | None = None,
    ) -> EventArchiveStream:
        self._checkpoint()
        if self._closed:
            raise ValueError("event archive reader is closed")
        publication = self._association(source, association)
        data = self._read_verified(source)
        state = _ReadState(self._manifest, source, association, publication)
        events = iter_event_archive(
            data,
            source,
            self._manifest,
            max_line_bytes=self._line_limit,
            max_events=self._event_limit,
            checkpoint=self._checkpoint,
            parsed=state.parsed.parsed,
        )
        self._pins[source.sha256] = self._pins.get(source.sha256, 0) + 1

        def release(stream: EventArchiveStream) -> None:
            self._pins[source.sha256] -= 1
            self._active.remove(stream)

        stream = EventArchiveStream(events, release, state)
        self._active.append(stream)
        return stream

    def _association(
        self, source: ManifestFile, association: ManifestFile | None
    ) -> EventArchiveAssociation | None:
        if association is None:
            return None
        raw = self._read_verified(association)
        publication = EventArchiveAssociation.from_bytes(raw)
        self._checkpoint()
        if (
            publication.canonical_bytes() != raw
            or publication.normalized != source
            or publication.source not in self._manifest.files
            or any(item not in self._manifest.files for item in publication.coverage_sources)
            or publication.row_count > self._event_limit
        ):
            raise ValueError("event association differs from the registered source and allocation")
        return publication

    def _read_verified(self, source: ManifestFile) -> bytes:
        if source not in self._manifest.files or source.size_bytes > self._file_limit:
            raise ValueError("only registered event files within admission may be opened")
        data = self._cache.get(source.sha256)
        if data is None:
            # Reserve before reading; active merge iterators still own their bytes.
            self._make_space(source.size_bytes)
            data = read_local_file(self._root, source.name, source.size_bytes)
            self._checkpoint()
            if not self._manifest.verify_file(source.name, data):
                raise ValueError("event file digest differs from the registered manifest")
            self._checkpoint()
            self._cache[source.sha256] = data
            self._used += len(data)
        elif len(data) != source.size_bytes:
            raise ValueError("cached file size differs from the registered manifest")
        self._cache.move_to_end(source.sha256)
        return data

    def _make_space(self, size: int) -> None:
        for digest in tuple(self._cache):
            if self._used + size <= self._cache_limit:
                return
            if not self._pins.get(digest, 0):
                self._used -= len(self._cache.pop(digest))
                self._pins.pop(digest, None)
        if self._used + size > self._cache_limit:
            raise ValueError("live event streams exceed the admitted cache allocation")

    def close(self) -> None:
        for stream in tuple(self._active):
            stream.close()
        self._cache.clear()
        self._pins.clear()
        self._used = 0
        self._closed = True

    def __exit__(self, *exc: object) -> None:
        self.close()
