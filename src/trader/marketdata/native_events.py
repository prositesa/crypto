"""Original serving-frame observations and continuity on the existing EventBroker.

No queue, tape, clock estimator, subscription planner or trading authority is created here.
Per-series state is pruned to the finite current native subscriber symbols and five data kinds.
The snapshot is captured before the original keeper runs; publication follows its successful
return. Silent markets and price/clock movement are not continuity faults.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

from trader.marketdata.events import (
    EventBroker,
    MarketEvent,
    MarketEventKind,
    NativeData,
    NativeDataKey,
    NativeDataKind,
    NativeFrameOrigin,
    NativeGap,
    NativeGapReason,
)
from trader.marketdata.state import Receipt
from trader_domain.clock import ClockOffsetSnapshot
from trader_domain.market_ports import (
    BookTopEvent,
    DecodedFrame,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    PartialDepthEvent,
)
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTradeEvent

if TYPE_CHECKING:
    from trader.marketdata.ingest import IngestSource
    from trader.marketdata.paper_capture import RawPaperCapture
    from trader.marketdata.warm import WarmBooks
    from trader_domain.market_models import BookTop, MarkPriceTick
    from trader_domain.trade_display import AggregateTrade


def _capture_original(
    capture: "Callable[[NativeData], RawPaperCapture]", row: NativeData
) -> "RawPaperCapture":
    captured = capture(row)
    if captured.raw != row:
        raise ValueError("PAPER capture RAW binding changed")
    return captured


class NativeEventPublisher:
    """Read-only original RAW/GAP producer owned by the hub event-loop owner."""

    def __init__(
        self,
        broker: EventBroker,
        snapshot: Callable[[], ClockOffsetSnapshot | None],
        *,
        paper_capture: "Callable[[NativeData], RawPaperCapture] | None" = None,
    ) -> None:
        self._broker = broker
        self._snapshot = snapshot
        self._seen: dict[NativeDataKey, NativeData] = {}
        self._aggregate_ids: dict[NativeDataKey, int] = {}
        self._partial: WarmBooks | None = None
        self._paper_capture = paper_capture

    def set_paper_capture(self, capture: "Callable[[NativeData], RawPaperCapture] | None") -> None:
        """Attach or detach one synchronous original-owner capture before this same broker."""
        self._paper_capture = capture

    def compare_paper_capture(
        self,
        expected: "Callable[[NativeData], RawPaperCapture] | None",
        replacement: "Callable[[NativeData], RawPaperCapture] | None",
    ) -> bool:
        """Replace only the retained binding owned on this hub event loop."""
        if self._paper_capture is not expected:
            return False
        self._paper_capture = replacement
        return True

    def set_partial_sink(self, sink: "WarmBooks | None") -> None:
        """Attach the original hub's bounded partial snapshot cache, no second source/queue."""
        self._partial = sink

    @property
    def has_partial_interest(self) -> bool:
        return self._partial is not None and self._partial.has_interest

    def deferred_partial_symbol(self, stream: str | None) -> str | None:
        partial = self._partial
        symbol = None if partial is None else partial.raw_symbol(stream)
        return symbol if symbol is not None and not self._broker.wants_raw_tick(symbol) else None

    def requires_origin(
        self, event: DecodedFrame, frame: StreamFrame, previous_sequence: int
    ) -> bool:
        return self.has_partial_interest and (
            isinstance(event, PartialDepthEvent | MalformedFrame)
            or frame.sequence != previous_sequence + 1
        )

    def accept_partial_raw(
        self,
        stream: str,
        symbol: str,
        origin: NativeFrameOrigin,
        previous_sequence: int,
        source: "IngestSource",
    ) -> None:
        partial = self._partial
        if partial is None:
            raise RuntimeError("partial sink is not attached")
        key = NativeDataKey(NativeDataKind.PARTIAL_DEPTH, symbol)
        previous = partial.latest_origin(symbol)
        self._frame_gap(origin, previous_sequence, {key})
        self._first_sink_gap_key(key, previous, source)
        partial.accept_raw(stream, origin)

    def report_gap(self, gap: NativeGap) -> None:
        """Original WarmBooks reports an actual on-demand/lifecycle fault to this same broker."""
        self._gap(gap)

    def _prune(self) -> frozenset[str]:
        symbols = self._broker.native_symbols()
        for key in tuple(self._seen):
            if key.symbol not in symbols:
                del self._seen[key]
                self._aggregate_ids.pop(key, None)
        return symbols

    def capture(
        self, frame: StreamFrame, source: "IngestSource", *, required: bool = False
    ) -> NativeFrameOrigin | None:
        """Capture the actual source and owned clock once, before the original state application."""
        if not self._prune() and not required:
            return None
        return NativeFrameOrigin(
            frame=frame,
            receipt=Receipt.from_frame(frame),
            connection=source.name,
            generation=source.generation,
            host=source.host,
            clock=self._snapshot(),
        )

    def publish(
        self,
        event: DecodedFrame,
        origin: NativeFrameOrigin,
        previous_sequence: int,
        source: "IngestSource",
    ) -> None:
        """Publish original values after the old state path returns, with causal GAP first."""
        rows = self._rows(event, origin)
        symbols = self._prune()
        rows = [row for row in rows if row.key.symbol in symbols]
        self._frame_gap(origin, previous_sequence, {row.key for row in rows})
        if isinstance(event, MalformedFrame) or (
            isinstance(event, MarkPriceEvents) and event.rejected
        ):
            source.native_decode_drop = origin
            self._decode_gap(event, origin)
            if self._partial is not None:
                self._partial.invalidate_source(
                    origin.connection,
                    origin.generation,
                    origin.receipt.mono_ns,
                    NativeGapReason.DECODE_DROP,
                )
        if isinstance(event, PartialDepthEvent) and self._partial is not None:
            self._partial.accept(event, origin)
        for row in rows:
            previous = self._seen.get(row.key)
            fault = source.native_decode_drop
            if previous is None and fault is not None:
                # A decoder fault before the first identifiable row cannot certify that row's
                # history. Retain its actual unknown-scope source fault, never invent a symbol
                # from broken JSON. Once a genuine series is identified, report the uncertainty.
                self._gap(
                    NativeGap(
                        key=row.key,
                        reason=NativeGapReason.DECODE_DROP,
                        at_mono_ns=fault.receipt.mono_ns,
                        connection=fault.connection,
                        generation=fault.generation,
                        origin=fault,
                    )
                )
            if previous is not None and (
                previous.origin.connection,
                previous.origin.generation,
            ) != (origin.connection, origin.generation):
                self._gap(
                    NativeGap(
                        key=row.key,
                        reason=NativeGapReason.SOURCE_REPLACED,
                        at_mono_ns=origin.receipt.mono_ns,
                        connection=origin.connection,
                        generation=origin.generation,
                        origin=origin,
                    )
                )
                self._aggregate_ids.pop(row.key, None)
            self._first_sink_gap(row, previous, source)
            self._aggregate_gap(event, row)
            self._seen[row.key] = row
            paper_capture = None
            paper_capture_error = None
            capture = self._paper_capture
            if capture is not None and row.key.kind is NativeDataKind.AGGREGATE_TRADE:
                try:
                    paper_capture = _capture_original(capture, row)
                except Exception as error:  # noqa: BLE001 -- Extra read failure stays visible beside unchanged RAW; it is not feed loss.
                    paper_capture = None
                    paper_capture_error = error
            self._broker.publish(
                MarketEvent(
                    kind=MarketEventKind.RAW_BAR
                    if row.key.kind is NativeDataKind.BAR
                    else MarketEventKind.RAW_TICK,
                    as_of_mono_ns=origin.receipt.mono_ns,
                    symbol=row.key.symbol,
                    native=row,
                    paper_capture=paper_capture,
                    paper_capture_error=paper_capture_error,
                )
            )

    def _frame_gap(
        self, origin: NativeFrameOrigin, previous_sequence: int, extra_keys: set[NativeDataKey]
    ) -> None:
        if origin.frame.sequence == previous_sequence + 1:
            return
        partial = self._partial
        partial_keys = (
            set() if partial is None else partial.source_keys(origin.connection, origin.generation)
        )
        if partial is not None:
            partial.invalidate_source(
                origin.connection,
                origin.generation,
                origin.receipt.mono_ns,
                NativeGapReason.FRAME_SEQUENCE,
            )
        keys = self._source_keys(origin.connection, origin.generation) | extra_keys | partial_keys
        for key in keys:
            self._gap(
                NativeGap(
                    key=key,
                    reason=NativeGapReason.FRAME_SEQUENCE,
                    at_mono_ns=origin.receipt.mono_ns,
                    connection=origin.connection,
                    generation=origin.generation,
                    origin=origin,
                    previous_sequence=previous_sequence,
                    next_sequence=origin.frame.sequence,
                )
            )

    def _first_sink_gap(
        self, row: NativeData, previous: NativeData | None, source: "IngestSource"
    ) -> None:
        self._first_sink_gap_key(row.key, None if previous is None else previous.origin, source)

    def _first_sink_gap_key(
        self, key: NativeDataKey, previous: NativeFrameOrigin | None, source: "IngestSource"
    ) -> None:
        fault = source.native_sink_failure
        if fault is None:
            return
        if previous is not None and (previous.connection, previous.generation) == (
            source.name,
            source.generation,
        ):
            return
        # A source fault remains original while each genuine series is first identified.
        self._gap(
            NativeGap(
                key=key,
                reason=NativeGapReason.SINK_FAILURE,
                at_mono_ns=fault.receipt.mono_ns,
                connection=fault.connection,
                generation=fault.generation,
                origin=fault,
            )
        )

    def _decode_gap(self, event: DecodedFrame, origin: NativeFrameOrigin) -> None:
        for key in self._source_keys(origin.connection, origin.generation):
            row = self._seen[key]
            affected = (
                isinstance(event, MalformedFrame)
                and (event.stream is None or row.stream == event.stream)
            ) or (
                isinstance(event, MarkPriceEvents)
                and key.kind is NativeDataKind.MARK
                and (event.is_array or row.stream == event.stream)
            )
            if affected:
                self._gap(
                    NativeGap(
                        key=key,
                        reason=NativeGapReason.DECODE_DROP,
                        at_mono_ns=origin.receipt.mono_ns,
                        connection=origin.connection,
                        generation=origin.generation,
                        origin=origin,
                    )
                )

    def _rows(self, event: DecodedFrame, origin: NativeFrameOrigin) -> list[NativeData]:
        rows: list[NativeData] = []
        if isinstance(event, BookTopEvent):
            rows.append(self._row(NativeDataKind.BOOK_TOP, event.top, event.stream, origin))
        elif isinstance(event, MarkPriceEvents):
            rows.extend(
                self._row(NativeDataKind.MARK, tick, event.stream, origin) for tick in event.ticks
            )
        elif isinstance(event, AggregateTradeEvent):
            rows.append(
                self._row(NativeDataKind.AGGREGATE_TRADE, event.trade, event.stream, origin)
            )
        elif isinstance(event, KlineEvent):
            rows.append(self._row(NativeDataKind.BAR, event, event.stream, origin))
        elif isinstance(event, PartialDepthEvent):
            rows.append(self._row(NativeDataKind.PARTIAL_DEPTH, event, event.stream, origin))
        return rows

    def _aggregate_gap(self, event: DecodedFrame, row: NativeData) -> None:
        origin = row.origin

        if isinstance(event, AggregateTradeEvent):
            before = self._aggregate_ids.get(row.key)
            after = event.trade.aggregate_id
            if before is not None and after > before + 1:
                self._gap(
                    NativeGap(
                        key=row.key,
                        reason=NativeGapReason.AGGREGATE_ID,
                        at_mono_ns=origin.receipt.mono_ns,
                        connection=origin.connection,
                        generation=origin.generation,
                        origin=origin,
                        previous_aggregate_id=before,
                        next_aggregate_id=after,
                    )
                )
            self._aggregate_ids[row.key] = max(before, after) if before is not None else after

    @staticmethod
    def _row(
        kind: NativeDataKind,
        value: "BookTop | MarkPriceTick | AggregateTrade | KlineEvent | PartialDepthEvent",
        stream: str,
        origin: NativeFrameOrigin,
    ) -> NativeData:
        symbol = value.snapshot.symbol if isinstance(value, PartialDepthEvent) else value.symbol
        return NativeData(
            key=NativeDataKey(kind, symbol), stream=stream, value=value, origin=origin
        )

    def _source_keys(self, connection: str, generation: int | None) -> set[NativeDataKey]:
        return {
            key
            for key, row in self._seen.items()
            if row.origin.connection == connection
            and (generation is None or row.origin.generation == generation)
        }

    def _gap(self, gap: NativeGap) -> None:
        self._broker.publish(
            MarketEvent(
                kind=MarketEventKind.GAP,
                as_of_mono_ns=gap.at_mono_ns,
                symbol=gap.key.symbol,
                gap=gap,
            )
        )

    def _source_gap(
        self, connection: str, generation: int | None, at_mono_ns: int, reason: NativeGapReason
    ) -> None:
        self._prune()
        for key in self._source_keys(connection, generation):
            self._gap(
                NativeGap(
                    key=key,
                    reason=reason,
                    at_mono_ns=at_mono_ns,
                    connection=connection,
                    generation=generation,
                )
            )
            self._aggregate_ids.pop(key, None)

    def adopted(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Resubscription/replacement invalidates only observed older generations."""
        if self._partial is not None:
            self._partial.adopted(connection, generation, at_mono_ns)
        self._prune()
        for key in self._source_keys(connection, None):
            if self._seen[key].origin.generation != generation:
                self._gap(
                    NativeGap(
                        key=key,
                        reason=NativeGapReason.SOURCE_REPLACED,
                        at_mono_ns=at_mono_ns,
                        connection=connection,
                        generation=generation,
                    )
                )
                self._aggregate_ids.pop(key, None)

    def demoted(self, symbol: str, at_mono_ns: int) -> None:
        """Actual hot membership was withdrawn; retained RAW windows cannot bridge that boundary."""
        self._prune()
        for key, row in self._seen.items():
            if key.symbol == symbol:
                self._gap(
                    NativeGap(
                        key=key,
                        reason=NativeGapReason.HOT_DEMOTED,
                        at_mono_ns=at_mono_ns,
                        connection=row.origin.connection,
                        generation=row.origin.generation,
                    )
                )
                self._aggregate_ids.pop(key, None)

    def resubscribed(self, symbol: str, at_mono_ns: int) -> None:
        """The original reconciler has actually paused this symbol for UNSUBSCRIBE/SUBSCRIBE."""
        if self._partial is not None:
            self._partial.invalidate_symbol(symbol, at_mono_ns, NativeGapReason.RESUBSCRIBED)
        self._prune()
        for key, row in self._seen.items():
            if key.symbol == symbol:
                self._gap(
                    NativeGap(
                        key=key,
                        reason=NativeGapReason.RESUBSCRIBED,
                        at_mono_ns=at_mono_ns,
                        connection=row.origin.connection,
                        generation=row.origin.generation,
                    )
                )
                self._aggregate_ids.pop(key, None)

    def lost(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Actual serving-source loss, without an invented exchange timestamp/receipt."""
        self._source_gap(connection, generation, at_mono_ns, NativeGapReason.SOURCE_LOST)
        if self._partial is not None:
            self._partial.lost(connection, generation, at_mono_ns)

    def stopped(self, connection: str, at_mono_ns: int) -> None:
        """Actual stopped connection; pending consumer data still follows its GAP."""
        self._source_gap(connection, None, at_mono_ns, NativeGapReason.SOURCE_LOST)
        if self._partial is not None:
            self._partial.stopped(connection, at_mono_ns)

    def failed(self, source: "IngestSource", at_mono_ns: int) -> None:
        """A visible failed RAW sink cannot silently certify continuity."""
        self._source_gap(source.name, source.generation, at_mono_ns, NativeGapReason.SINK_FAILURE)
        if self._partial is not None:
            self._partial.failed(source, at_mono_ns)
