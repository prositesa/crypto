import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


P = "src/trader/marketdata/book_sync.py"
sub(
    P,
    """        self._targets = fresh
        self._by_link = {}
        for item in wanted:
            self._by_link.setdefault(item.link, {})[item.symbol] = item
        now = self._clock.monotonic_ns()""",
    """        self._targets = fresh
        self._by_link = {}
        for item in wanted:
            self._by_link.setdefault(item.link, {})[item.symbol] = item
        self._depth_symbols = self._depth_names(wanted)
        now = self._clock.monotonic_ns()""",
)
sub(
    P,
    """    def _remove_symbol(self, symbol: str) -> None:""",
    """    def _depth_names(self, targets: Sequence[BookTarget]) -> dict[str, str]:
        \"\"\"The diff depth stream name of every target, to the symbol (empty without a namer).\"\"\"
        namer = self._depth_stream_of
        if namer is None:
            return {}
        names: dict[str, str] = {}
        for item in targets:
            try:
                names[namer(item.symbol)] = item.symbol
            except ValueError:  # a name no stream can carry: the ticker guard still watches it
                continue
        return names

    def _remove_symbol(self, symbol: str) -> None:""",
)
sub(
    P,
    """        serving = entry.serving
        if serving is None:
            return
        if serving.is_usable:
            serving.mark_desync(f"withdrawn: {reason.value}")
        entry.topcheck = None""",
    """        serving = entry.serving
        if serving is None:
            return
        if serving.is_usable:
            serving.mark_desync(f"withdrawn: {reason.value}")
        entry.topcheck = None
        entry.ahead.clear()""",
)
sub(
    P,
    """        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            generation = self._admit(source.name, source.generation, now)
            if generation is None:
                counters.depth_stale_generation += 1
                return
        delta = event.delta""",
    """        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            generation = self._admit(source.name, source.generation, now)
            if generation is None:
                counters.depth_stale_generation += 1
                return
        generation.last_frame_ns = max(generation.last_frame_ns, now)
        delta = event.delta""",
)
sub(
    P,
    """        if outcome is ApplyOutcome.APPLIED:
            counters.events_applied += 1
            entry.ignored_streak = 0
            entry.seeded_since_ns = None
            top = serving.top()""",
    """        if outcome is ApplyOutcome.APPLIED:
            counters.events_applied += 1
            entry.ignored_streak = 0
            entry.seeded_since_ns = None
            _settle_ahead(entry.ahead, serving.last_update_id)
            top = serving.top()""",
)
sub(
    P,
    """        This is the ``BookTopSink`` of the ingest path. Rows of the throttled all-symbol stream
        prove nothing about ordering and are ignored; so are rows of a connection that has no book
        for the symbol.
        \"\"\"
        if event.stream in source.throttled:
            return
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            return
        entry = generation.entries.get(event.top.symbol)
        if entry is None or entry.topcheck is None:
            return
        tag = event.top.venue_tag
        if tag is not None and tag != _VENUE_TAGS[entry.target.venue]:
            return
        now = receipt.mono_ns
        results = entry.topcheck.record_ticker(event.top, now)""",
    """        This is the ``BookTopSink`` of the ingest path. Rows of the throttled all-symbol stream
        prove nothing about ordering and are ignored (they only show that the connection
        delivers); so are rows of a connection that has no book for the symbol. A real-time row
        whose update id is beyond the book's is remembered until the book reaches it (the ticker
        guard of ``_watch_serving``).
        \"\"\"
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            return
        now = receipt.mono_ns
        generation.last_frame_ns = max(generation.last_frame_ns, now)
        if event.stream in source.throttled:
            return
        entry = generation.entries.get(event.top.symbol)
        if entry is None:
            return
        tag = event.top.venue_tag
        if tag is not None and tag != _VENUE_TAGS[entry.target.venue]:
            return
        _note_ahead(entry, event.top.update_id, now)
        if entry.topcheck is None:
            return
        results = entry.topcheck.record_ticker(event.top, now)""",
)
sub(
    P,
    """    def _watch_serving(self, entry: _Entry, now: int) -> None:
        serving = entry.serving
        if serving is None or not serving.is_usable:
            return
        if (""",
    """    def _watch_serving(self, entry: _Entry, now: int) -> None:
        serving = entry.serving
        if serving is None or not serving.is_usable:
            return
        ahead = entry.ahead
        if ahead and entry.generation.last_frame_ns - ahead[0][1] > self._grace_ns:
            self._pull_book(entry, SyncReason.TICKER_AHEAD, now)
            return
        if (""",
)
sub(
    P,
    """        entry.build = None
        entry.serving = build.book
        entry.topcheck = TopCrossCheck(self._grace_ns)""",
    """        entry.build = None
        entry.serving = build.book
        entry.ahead.clear()
        entry.topcheck = TopCrossCheck(self._grace_ns)""",
)
sub(
    P,
    """    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:""",
    """    def on_malformed(self, stream: str, receipt: Receipt, source: IngestSource) -> None:
        \"\"\"A frame of ``stream`` on a connection could not be decoded (the ``MalformedSink``).

        When it is the diff depth stream of a book of that connection, an event of the book is
        LOST: the serving book is withdrawn (DEPTH_LOST) and rebuilt like any other book the chain
        no longer proves (hardening finding H2-1). Other streams change nothing here.
        \"\"\"
        symbol = self._depth_symbols.get(stream)
        if symbol is None:
            return
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            return
        entry = generation.entries.get(symbol)
        if entry is None:
            return
        self._counters.depth_frames_lost += 1
        serving = entry.serving
        if serving is not None and serving.is_usable:
            self._pull_book(entry, SyncReason.DEPTH_LOST, receipt.mono_ns)

    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:""",
)
sub(
    P,
    """def _anomaly_text(book: LocalOrderBook) -> str | None:""",
    """def _note_ahead(entry: _Entry, update_id: int, now: int) -> None:
    \"\"\"Remember a real-time ticker whose update id the serving book has not reached yet.\"\"\"
    serving = entry.serving
    if serving is None or not serving.is_usable:
        return
    book_id = serving.last_update_id
    ahead = entry.ahead
    if book_id is None or update_id <= book_id or (ahead and update_id <= ahead[-1][0]):
        return
    if len(ahead) < MAX_AHEAD_TICKERS:
        ahead.append((update_id, now))


def _settle_ahead(ahead: deque[tuple[int, int]], book_id: int | None) -> None:
    \"\"\"Forget the tickers the book has now reached.\"\"\"
    if book_id is None:
        return
    while ahead and ahead[0][0] <= book_id:
        ahead.popleft()


def _anomaly_text(book: LocalOrderBook) -> str | None:""",
)
sub(
    P,
    """from collections.abc import Callable, Iterable, Mapping, Sequence""",
    """from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence""",
)
print("ok")
