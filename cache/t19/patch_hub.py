from pathlib import Path


def patch(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:90])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


# ---- F6: the sinks of the ingest path are isolated ----------------------------------------------
patch(
    "src/trader/marketdata/ingest.py",
    [
        (
            '''    unknown: int = 0
    malformed: int = 0


class IngestSource:''',
            '''    unknown: int = 0
    malformed: int = 0
    sink_errors: int = 0


class IngestSource:''',
        ),
        (
            '''``depth_unhandled`` counts diffs that arrived while no depth sink was set.
    """''',
            '''``depth_unhandled`` counts diffs that arrived while no depth sink was set. ``sink_errors``
    counts the exceptions that a depth or book top sink raised (a bug there, T9 review F6): the
    frame is lost, the link is not.
    """''',
        ),
        (
            '''type BookTopSink = Callable[[BookTopEvent, Receipt, IngestSource], None]''',
            '''type SinkFailureHook = Callable[[str, str], None]
"""Told ``(kind, symbol)`` when a sink raised, so that the owner of the affected book can withdraw
it. ``kind`` is ``depth`` or ``book_top``. It must not raise; if it does, that is counted too."""

SINK_KIND_DEPTH = "depth"
SINK_KIND_BOOK_TOP = "book_top"

type BookTopSink = Callable[[BookTopEvent, Receipt, IngestSource], None]''',
        ),
        (
            '''        depth_sink: DepthSink | None = None,
        book_top_sink: BookTopSink | None = None,
    ) -> None:
        """Create the ingest path over a decoder and a store; the sinks may be set later."""
        self._decoder = decoder
        self._store = store
        self._depth_sink = depth_sink
        self._book_top_sink = book_top_sink
''',
            '''        depth_sink: DepthSink | None = None,
        book_top_sink: BookTopSink | None = None,
        sink_failure: SinkFailureHook | None = None,
    ) -> None:
        """Create the ingest path over a decoder and a store; the sinks may be set later."""
        self._decoder = decoder
        self._store = store
        self._depth_sink = depth_sink
        self._book_top_sink = book_top_sink
        self._sink_failure = sink_failure
''',
        ),
        (
            '''        if self._book_top_sink is not None:
            self._book_top_sink(event, receipt, source)
        return _data(FrameKind.BOOK_TOP, event.stream, source)''',
            '''        sink = self._book_top_sink
        if sink is not None:
            self._call_sink(SINK_KIND_BOOK_TOP, event.top.symbol, source, lambda: sink(event, receipt, source))
        return _data(FrameKind.BOOK_TOP, event.stream, source)''',
        ),
        (
            '''        if self._depth_sink is None:
            source.counters.depth_unhandled += 1
        else:
            self._depth_sink(event, Receipt.from_frame(frame), source)
        return _data(FrameKind.DEPTH, event.stream, source)
''',
            '''        sink = self._depth_sink
        if sink is None:
            source.counters.depth_unhandled += 1
        else:
            receipt = Receipt.from_frame(frame)
            self._call_sink(
                SINK_KIND_DEPTH, event.delta.symbol, source, lambda: sink(event, receipt, source)
            )
        return _data(FrameKind.DEPTH, event.stream, source)

    def _call_sink(
        self, kind: str, symbol: str, source: IngestSource, call: Callable[[], None]
    ) -> None:
        """Run a sink; a bug in it is counted and its book is withdrawn, the link lives on.

        The reader of a connection calls ``handle``; an exception that left it would end the
        connection with an INTERNAL failure and take every symbol of that connection down with it
        (T9 review F6), while the listener, the rate sink and the generation hook were already
        isolated by the supervisor.
        """
        try:
            call()
        except Exception:  # noqa: BLE001 - see the docstring: counted, the book is withdrawn
            source.counters.sink_errors += 1
            hook = self._sink_failure
            if hook is not None:
                try:
                    hook(kind, symbol)
                except Exception:  # noqa: BLE001 - the hook must not end the link either
                    source.counters.sink_errors += 1
''',
        ),
        (
            '''    def set_book_top_sink(self, sink: BookTopSink | None) -> None:
        """Choose where book top events go after the store; None: nowhere (nothing is counted)."""
        self._book_top_sink = sink
''',
            '''    def set_book_top_sink(self, sink: BookTopSink | None) -> None:
        """Choose where book top events go after the store; None: nowhere (nothing is counted)."""
        self._book_top_sink = sink

    def set_sink_failure_hook(self, hook: SinkFailureHook | None) -> None:
        """Choose who is told when a sink raised; None: nobody (the error is still counted)."""
        self._sink_failure = hook
''',
        ),
    ],
)

# ---- supervisor: parts carry the hook; the hand-over wakes the serving loop ---------------------
patch(
    "src/trader/marketdata/supervisor.py",
    [
        (
            '''    depth_sink: DepthSink | None = None
    book_top_sink: BookTopSink | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SupervisorConfig:''',
            '''    depth_sink: DepthSink | None = None
    book_top_sink: BookTopSink | None = None
    sink_failure: SinkFailureHook | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SupervisorConfig:''',
        ),
        (
            '''            ingest=FrameIngest(parts.decoder, parts.store, parts.depth_sink, parts.book_top_sink),''',
            '''            ingest=FrameIngest(
                parts.decoder,
                parts.store,
                parts.depth_sink,
                parts.book_top_sink,
                parts.sink_failure,
            ),''',
        ),
        (
            '''        self._current = new
        self._last_generation = new.generation
        cycle.handover_ready()''',
            '''        self._current = new
        self._last_generation = new.generation
        # Wake ``_serve`` at once: it still waits on the OLD connection, and until that ends (after
        # the close deadline) a failure of the NEW one would go unnoticed (T9 concurrency review F4).
        self._signal.set()
        cycle.handover_ready()''',
        ),
    ],
)
patch(
    "src/trader/marketdata/session.py",
    [
        (
            '''                depth_sink=self._sync.on_depth,
                book_top_sink=self._sync.on_book_top,
            ),''',
            '''                depth_sink=self._sync.on_depth,
                book_top_sink=self._sync.on_book_top,
                sink_failure=self._sync.on_sink_failure,
            ),''',
        )
    ],
)
patch(
    "src/trader/marketdata/book_sync.py",
    [
        (
            '''    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:''',
            '''    def on_sink_failure(self, kind: str, symbol: str) -> None:
        """A depth or book top sink raised for ``symbol``: withdraw its book (T9 review F6).

        The link is not ended for a bug in this code; the book it touched may be half applied, so
        it is rebuilt from a snapshot like any other book that the chain check does not trust.
        """
        del kind  # the same repair for both: the book is no longer known to be right
        self.demand_resync(symbol, SyncReason.INVALID)

    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:''',
        )
    ],
)

# ---- F3: a read in flight when the store was invalidated is not a proof -------------------------
patch(
    "src/trader/marketdata/reconcile.py",
    [
        (
            '''    pending_overflow: int = 0
    throttled: int = 0
    failures: dict[str, int] = field(default_factory=dict)
''',
            '''    pending_overflow: int = 0
    throttled: int = 0
    stale_epoch_batches: int = 0
    failures: dict[str, int] = field(default_factory=dict)
''',
        ),
        (
            '''        """Read the all-symbol ``bookTicker`` of one host and take its rows; False on a failure."""
        try:
            batch = await self._rest.fetch_book_tickers(venue)
        except MarketRestError as error:
            self._note_failure(venue, error)
            return False
        now = self._clock.monotonic_ns()''',
            '''        """Read the all-symbol ``bookTicker`` of one host and take its rows; False on a failure.

        A read that was in flight when the store was invalidated (a resume from sleep, a clock
        step) is dropped and counted: its rows describe the market before the stall, and taking
        them would reseed the cleared tops and stamp a fresh proof on pre-stall data (T9
        concurrency review F3). The next pass reads again at once.
        """
        epoch = self._store.epoch
        try:
            batch = await self._rest.fetch_book_tickers(venue)
        except MarketRestError as error:
            self._note_failure(venue, error)
            return False
        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False
        now = self._clock.monotonic_ns()''',
        ),
    ],
)
patch(
    "src/trader/marketdata/refresh.py",
    [
        (
            '''    polls: int = 0
    failures: int = 0
    rows: int = 0
    rows_unlisted: int = 0
    rows_not_trading: int = 0
''',
            '''    polls: int = 0
    failures: int = 0
    rows: int = 0
    rows_unlisted: int = 0
    rows_not_trading: int = 0
    stale_epoch_batches: int = 0
''',
        ),
        (
            '''        """Read the mark prices of one host and store the TRADING ones; False on a failure."""
        try:
            batch = await self._rest.fetch_mark_prices(venue)
        except MarketRestError as error:''',
            '''        """Read the mark prices of one host and store the TRADING ones; False on a failure.

        A read that was in flight when the store was invalidated is dropped and counted (T9
        concurrency review F3): its rows describe the market before the stall.
        """
        epoch = self._store.epoch
        try:
            batch = await self._rest.fetch_mark_prices(venue)
        except MarketRestError as error:''',
        ),
        (
            '''        self._failures = 0
        self._counters.polls += 1
        usable = []''',
            '''        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False
        self._failures = 0
        self._counters.polls += 1
        usable = []''',
        ),
    ],
)
