"""Read registered normalized market events with one bounded verified job cache."""

from collections import OrderedDict
from collections.abc import Callable, Generator, Iterator
from contextlib import AbstractContextManager
from pathlib import Path

from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.event_archive import iter_event_archive, require_bound
from trader_domain.replay_events import ReplayEvent
from trader_lab.archive import read_local_file


class EventArchiveStream(Iterator[ReplayEvent], AbstractContextManager["EventArchiveStream"]):
    """An explicitly closeable iterator pins its file, including before first next()."""

    def __init__(
        self,
        events: Generator[ReplayEvent],
        release: Callable[["EventArchiveStream"], None],
    ) -> None:
        self._events: Generator[ReplayEvent] | None = events
        self._release = release

    def __next__(self) -> ReplayEvent:
        if self._events is None:
            raise StopIteration
        try:
            return next(self._events)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self._events is not None:
            events = self._events
            self._events = None
            try:
                events.close()
            finally:
                self._release(self)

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

    def events(self, source: ManifestFile) -> EventArchiveStream:
        self._checkpoint()
        if self._closed:
            raise ValueError("event archive reader is closed")
        if source not in self._manifest.files or source.size_bytes > self._file_limit:
            raise ValueError("only registered event files within admission may be opened")
        data = self._cache.get(source.sha256)
        if data is None:
            # Reserve before reading; an active merge iterator still owns its
            # bytes even when the cache would otherwise evict that entry.
            self._make_space(source.size_bytes)
            data = read_local_file(self._root, source.name, source.size_bytes)
            self._checkpoint()
            if not self._manifest.verify_file(source.name, data):
                raise ValueError("event file digest differs from the registered manifest")
            self._checkpoint()
            self._cache[source.sha256] = data
            self._used += len(data)
        self._cache.move_to_end(source.sha256)
        events = iter_event_archive(
            data,
            source,
            self._manifest,
            max_line_bytes=self._line_limit,
            max_events=self._event_limit,
            checkpoint=self._checkpoint,
        )
        self._pins[source.sha256] = self._pins.get(source.sha256, 0) + 1

        def release(stream: EventArchiveStream) -> None:
            self._pins[source.sha256] -= 1
            self._active.remove(stream)

        stream = EventArchiveStream(events, release)
        self._active.append(stream)
        return stream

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
