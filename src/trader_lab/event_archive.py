"""Read registered normalized market events with one bounded verified job cache."""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from pathlib import Path

from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.event_archive import iter_event_archive, require_bound
from trader_domain.replay_events import ReplayEvent
from trader_lab.archive import read_local_file


class EventArchiveReader:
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

    def events(self, source: ManifestFile) -> Iterator[ReplayEvent]:
        self._checkpoint()
        if source not in self._manifest.files or source.size_bytes > self._file_limit:
            raise ValueError("only registered event files within admission may be opened")
        data = self._cache.get(source.sha256)
        if data is None:
            data = read_local_file(self._root, source.name, source.size_bytes)
            self._checkpoint()
            if not self._manifest.verify_file(source.name, data):
                raise ValueError("event file digest differs from the registered manifest")
            while self._used + len(data) > self._cache_limit:
                _, evicted = self._cache.popitem(last=False)
                self._used -= len(evicted)
            self._cache[source.sha256] = data
            self._used += len(data)
        self._cache.move_to_end(source.sha256)
        return iter_event_archive(
            data,
            source,
            self._manifest,
            max_line_bytes=self._line_limit,
            max_events=self._event_limit,
            checkpoint=self._checkpoint,
        )
