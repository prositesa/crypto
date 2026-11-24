"""Build CACHE-only actual existing ingest/supervisor/Hub wiring from pinned source."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent


def source(relative: str) -> str:
    return (ROOT / "source-pins" / relative).read_text(encoding="utf-8")


def write(relative: str, content: str) -> None:
    target = ROOT / "prototype" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def once(content: str, old: str, new: str) -> str:
    if content.count(old) != 1:
        raise ValueError(f"Expected exactly one anchor: {old[:100]}")
    return content.replace(old, new)


relative = "src/trader/marketdata/ingest.py"
text = once(source(relative), "from typing import assert_never\n", "from typing import Protocol, assert_never\n")
text = once(text, "    ControlReply,\n", "    ControlReply,\n    DecodedFrame,\n")
text = once(text, "from trader_domain.stream_seam import StreamFrame\n",
            "from trader_domain.stream_seam import StreamFrame\n"
            "from trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents\n")
text = once(text, '    SESSION = "SESSION"\n',
            '    SESSION = "SESSION"\n    TICKER24H = "TICKER24H"\n    AGGREGATE_TRADE = "AGGREGATE_TRADE"\n')
text = once(text, "    sessions: int = 0\n", "    sessions: int = 0\n    ticker24h_frames: int = 0\n    aggregate_trades: int = 0\n")
protocol = '''class DisplaySink(Protocol):
    """Read-only display receiver and actual serving-connection lifecycle."""

    def handle(self, event: DecodedFrame, receipt: Receipt, source: IngestSource) -> None: ...
    def failed(self, source: IngestSource, at_mono_ns: int) -> None: ...
    def adopted(self, connection: str, generation: int, at_mono_ns: int) -> None: ...
    def lost(self, connection: str, generation: int, at_mono_ns: int) -> None: ...
    def stopped(self, connection: str, at_mono_ns: int) -> None: ...


'''
text = once(text, "class FrameIngest:\n", protocol + "class FrameIngest:\n")
text = once(text, "        malformed_sink: MalformedSink | None = None,\n", "        malformed_sink: MalformedSink | None = None,\n        display: DisplaySink | None = None,\n")
text = once(text, "        self._malformed_sink = malformed_sink\n", "        self._malformed_sink = malformed_sink\n        self._display = display\n")
text = once(text, "    def handle(self, frame: StreamFrame, source: IngestSource) -> Handled:\n",
            "    def handle(self, frame: StreamFrame, source: IngestSource, *, display_serving: bool = True) -> Handled:\n")
text = once(text, "            case UnknownEvent():\n", '''            case Ticker24hEvents():
                counters.ticker24h_frames += 1
                handled = _data(FrameKind.TICKER24H, decoded.stream, source)
            case AggregateTradeEvent():
                counters.aggregate_trades += 1
                handled = _data(FrameKind.AGGREGATE_TRADE, decoded.stream, source)
            case UnknownEvent():
''')
text = once(text, "        return handled\n", '''        display = self._display
        if display_serving and display is not None and handled.kind not in {
            FrameKind.CONTROL, FrameKind.UNKNOWN, FrameKind.MALFORMED,
        }:
            receipt = Receipt.from_frame(frame)
            try:
                display.handle(decoded, receipt, source)
            except Exception:  # noqa: BLE001 - display failure is counted/withdrawn, financial ingest lives
                counters.sink_errors += 1
                try:
                    display.failed(source, receipt.mono_ns)
                except Exception:  # noqa: BLE001 - a faulty display cleanup cannot end the financial link
                    counters.sink_errors += 1
        return handled
''')
write(relative, text)

relative = "src/trader/marketdata/supervisor.py"
text = once(source(relative), "    DepthSink,\n", "    DepthSink,\n    DisplaySink,\n")
text = once(text, "    malformed_sink: MalformedSink | None = None\n", "    malformed_sink: MalformedSink | None = None\n    display: DisplaySink | None = None\n")
text = once(text, "                parts.malformed_sink,\n", "                parts.malformed_sink,\n                parts.display,\n")
text = once(text, "                handled = ingest.handle(frame, conn.source)\n",
            "                handled = ingest.handle(frame, conn.source, display_serving=self._current is conn)\n")
text = once(text, "            delay = decision.delay_ns\n", '''            display = parts.display
            if display is not None:
                self._notify("display.lost", lambda: display.lost(self.name, self._last_generation, now))
            delay = decision.delay_ns
''')
text = once(text, '            self._notify(\n                "listener.link_stopped", lambda: self._s.parts.listener.link_stopped(self.name)\n            )\n',
            '            self._notify(\n                "listener.link_stopped", lambda: self._s.parts.listener.link_stopped(self.name)\n            )\n'
            '            display = self._s.parts.display\n'
            '            if display is not None:\n'
            '                self._notify("display.stopped", lambda: display.stopped(self.name, self._clock.monotonic_ns()))\n')
text = once(text, "            conn.listed.set()\n", '''                display = self._s.parts.display
                if display is not None:
                    self._notify("display.adopted", lambda: display.adopted(self.name, conn.generation, now_mono_ns))
            conn.listed.set()
''')
text = once(text, "            self._last_generation = new.generation\n", '''            self._last_generation = new.generation
            display = parts.display
            if display is not None:
                now = self._clock.monotonic_ns()
                self._notify("display.adopted", lambda: display.adopted(self.name, new.generation, now))
''')
write(relative, text)

relative = "src/trader/marketdata/subscriptions.py"
text = once(source(relative), "        self, listings: ListingSource, watched: Sequence[str], reference: ReferenceSymbols\n",
            "        self, listings: ListingSource, watched: Sequence[str], reference: ReferenceSymbols,\n"
            "        *, display_enabled: bool = False, detail_symbols: Sequence[str] = (),\n")
text = once(text, "        for kind, name in universe:\n", '''        if display_enabled:
            universe += ((StreamKind.ALL_TICKERS, catalog.build_all_tickers()),)
        for kind, name in universe:
''')
text = once(text, "            self._add_symbol(listings, symbol, wanted, issues)\n", "            self._add_symbol(listings, symbol, wanted, issues, detail_symbols)\n")
text = once(text, "        issues: list[PlanIssue],\n    ) -> None:\n", "        issues: list[PlanIssue],\n        detail_symbols: Sequence[str],\n    ) -> None:\n")
text = once(text, '        except ValueError:\n            detail = f"no stream name for {safe_sample(symbol, MAX_SYMBOL_SAMPLE)}"\n', '''            if symbol in detail_symbols:
                names += ((StreamKind.AGGREGATE_TRADE, catalog.build_aggregate_trade(record.symbol)),)
        except ValueError:
            detail = f"no stream name for {safe_sample(symbol, MAX_SYMBOL_SAMPLE)}"
''')
write(relative, text)

relative = "src/trader/marketdata/session.py"
text = source(relative)
text = once(text, "from trader.marketdata.universe import (\n", '''from trader.marketdata.trade_display import (
    TradeDetailBorrow, TradeDisplayProjection, TradeDisplaySelections, TradeDisplayStore,
)
from trader.marketdata.trade_display_owner import TradeDisplayOwner, TradeDisplayParts
from trader.marketdata.universe import (
''')
text = once(text, "from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate\n", '''from trader_domain.trade_display import (
    TradeDisplayChange, TradeDisplayRest, TradeSymbolDetail, TradeUniversePage,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
''')
text = once(text, "    stats: QuoteStatistics24hRest | None = field(default=None, kw_only=True)\n", "    stats: QuoteStatistics24hRest | None = field(default=None, kw_only=True)\n    display_rest: TradeDisplayRest | None = field(default=None, kw_only=True)\n")
text = once(text, "        self._link_listeners = _FanOut(self._sync)\n", '''        self._display_enabled = parts.display_rest is not None
        self._trade_store = TradeDisplayStore(self._tracker.record, self._display_changed)
        self._trade_selections = TradeDisplaySelections(
            parts.clock, self._tracker.record, lambda: self._tracker.watched,
            settings.book_max_symbols, self._trade_store, self._replan,
        )
        self._physical_watched: tuple[str, ...] = ()
        self._trade_owner = TradeDisplayOwner(TradeDisplayParts(
            clock=parts.clock, waiter=parts.waiter, rest=parts.display_rest,
            record=self._tracker.record, store=self._trade_store,
            selections=self._trade_selections, pool_room=self._pool_room,
        ))
        self._listing_revision = 0
        self._link_listeners = _FanOut(self._sync)
''')
text = once(text, "                malformed_sink=self._sync.on_malformed,\n", "                malformed_sink=self._sync.on_malformed,\n                display=self._trade_owner if self._display_enabled else None,\n")
text = once(text, "        self._broker = EventBroker()\n", '''        self._trade_projection = TradeDisplayProjection(
            parts.clock, self._view, self._trade_store, self._candle_store, self._sync.facts,
            lambda: self._listing_revision, self._trade_selections.state,
        )
        self._broker = EventBroker()
''')
text = once(text, "        if self._candle_keeper is not None:\n            jobs.append(SessionJob(\"candles\", _plain(self._candle_keeper.run)))\n", "        if self._display_enabled:\n            jobs.append(SessionJob(\"trade display\", _plain(self._trade_owner.run)))\n        if self._candle_keeper is not None:\n            jobs.append(SessionJob(\"candles\", _plain(self._candle_keeper.run)))\n")
text = once(text, "    def subscribe_events(\n", '''    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> TradeUniversePage:
        """Bounded actual listed rows, with the listing generation held across continuation pages."""
        return self._trade_projection.universe(after=after, revision=revision, limit=limit)

    def trade_detail(self, symbol: str) -> TradeSymbolDetail | None:
        """Current retained public data; this read never initiates a request."""
        return self._trade_projection.detail(symbol)

    def borrow_trade_detail(self, symbol: str) -> TradeDetailBorrow:
        """Own one bounded subscriber interest; the caller closes the returned handle."""
        if not self._display_enabled:
            raise ValueError("TRADE_DISPLAY_UNAVAILABLE")
        return self._trade_selections.borrow(symbol)

    def _display_changed(self, change: TradeDisplayChange, at_mono_ns: int) -> None:
        self._broker.publish(MarketEvent(
            kind=MarketEventKind.DISPLAY, as_of_mono_ns=at_mono_ns,
            symbol=change.symbol, display=change,
        ))

    def subscribe_events(
''')
text = once(text, "        self._broker.release_all()\n", "        self._broker.release_all()\n        self._trade_selections.close()\n")
text = once(text, "        now = self._clock.monotonic_ns()\n        if applied.removed:\n", '''        now = self._clock.monotonic_ns()
        if applied.added or applied.updated or applied.removed:
            self._listing_revision += 1
            if self._display_enabled:
                self._trade_owner.listing_changed(update.venue, now)
        if applied.removed:
            self._trade_store.forget(applied.removed, now)
''')
text = once(text, "        watched = tuple(s for s in self._tracker.watched if s not in self._paused)\n", '''        physical = self._trade_selections.physical_watches(self._tracker.watched)
        self._physical_watched = physical
        watched = tuple(s for s in physical if s not in self._paused)
        self._trade_owner.selection_changed()
''')
text = once(text, "            self._manager.build(self._tracker, watched, self._tracker.reference_symbols())\n", '''            self._manager.build(
                self._tracker, watched, self._tracker.reference_symbols(),
                display_enabled=self._display_enabled,
                detail_symbols=tuple(s for s in self._trade_selections.selected if s not in self._paused),
            )
''')
text = once(text, "        for symbol in self._tracker.watched:\n", "        for symbol in self._physical_watched:\n")
text = once(text, "            if symbol not in wanted and symbol not in self._tracker.watched:\n", "            if symbol not in wanted and symbol not in self._physical_watched:\n")
text = once(text, "        self._reconciler.reset()\n", "        self._reconciler.reset()\n        self._trade_owner.invalidate(now)\n")
write(relative, text)
