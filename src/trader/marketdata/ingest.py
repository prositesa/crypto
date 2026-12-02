"""The ingest path: a stamped frame goes through the decoder into the state store (synchronous).

"What happens to a frame between the seam and the state?" It is counted, decoded by the pure decoder
and dispatched, in this order and in O(frame): the sequence number is checked for a hole (the seam
numbers the frames of a connection without a gap, so a hole means a frame was lost between the
seam and here), a book top, a mark price, a session or a kline goes to the ``MarketStateStore`` with
the moment the SEAM stamped it (never the moment this code runs, so a queue cannot make a late
frame look fresh), a depth diff goes to the depth sink of the order books (task T12), every book top
event goes on to the book top sink (the top cross-check of the order books, task T12) after the
store has seen it, and a control reply is handed back to the connection, which owns the ledger of
its requests. A frame the decoder
does not understand is counted and one of three samples is kept; nothing is skipped silently. When
such a frame names its stream, the malformed sink is told (hardening finding H2-1: a refused diff
depth frame is a LOST event, and the book of that stream must not go on as if nothing happened).

Owner document: MARKET_INTELLIGENCE.md section 3 (the data flow) and section 11 (MD-01, MD-02, MD-10
    and MD-11: the canary frames, ghost rows, the throttled book top); the Phase 3 design of
    2026-10-10 (plan section 1.3, rule G13, decisions D4, D10, D12 and task T11).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Which frame is the canary of its connection: a decoded frame whose stream name equals the canary
name of the connection. A frame that fails to decode is never a canary frame (an unreadable frame
proves nothing). Which book tops are THROTTLED: those of the streams named by the plan (the
all-symbol ``!bookTicker`` sends one row per symbol every 5 s at most, LIVE 2026-10-10).

Not thread safe: one owner, the asyncio loop of the hub. The reader of a connection calls ``handle``
for each frame; nothing here blocks, awaits or reads a clock.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, assert_never

from trader.marketdata.events import NativeFrameOrigin
from trader.marketdata.native_events import NativeEventPublisher
from trader.marketdata.state import MarketStateStore, Receipt, SourceClass
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    PartialDepthEvent,
    SessionEvent,
    StreamDecoder,
    StreamEnvelopeReader,
    UnknownEvent,
)
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents


class FrameKind(StrEnum):
    """What a frame turned out to be."""

    CONTROL = "CONTROL"
    BOOK_TOP = "BOOK_TOP"
    DEPTH = "DEPTH"
    PARTIAL_DEPTH = "PARTIAL_DEPTH"
    MARK = "MARK"
    KLINE = "KLINE"
    SESSION = "SESSION"
    TICKER24H = "TICKER24H"
    AGGREGATE_TRADE = "AGGREGATE_TRADE"
    UNKNOWN = "UNKNOWN"
    MALFORMED = "MALFORMED"


@dataclass(frozen=True, slots=True)
class Handled:
    """What ``FrameIngest.handle`` did with a frame.

    ``reply`` is the control reply (kind CONTROL), for the connection to match against its
    requests. ``canary`` is True when the frame belongs to the canary stream of its connection.
    """

    kind: FrameKind
    reply: ControlReply | None = None
    canary: bool = False


@dataclass(slots=True)
class LinkCounters:
    """What a link (all its connections, all generations) received and did, as plain counts.

    ``frames`` and ``bytes_received`` count what the seam delivered; ``sequence_gaps`` the holes in
    the gap-free frame numbering. The others count frames by what they turned out to be;
    ``depth_unhandled`` counts diffs that arrived while no depth sink was set. ``sink_errors``
    counts the exceptions that a depth or book top sink raised (a bug there, concurrency review
    F6): the frame is lost, the link is not.
    """

    frames: int = 0
    bytes_received: int = 0
    sequence_gaps: int = 0
    control_replies: int = 0
    canary_frames: int = 0
    book_tops: int = 0
    depth_events: int = 0
    partial_depth_frames: int = 0
    depth_unhandled: int = 0
    mark_frames: int = 0
    klines: int = 0
    sessions: int = 0
    ticker24h_frames: int = 0
    aggregate_trades: int = 0
    unknown: int = 0
    malformed: int = 0
    sink_errors: int = 0


class IngestSource:
    """The connection a frame came over: its name, generation, canary and throttled streams.

    ``name`` is the name of the LINK (``fstream/public``), the same for the two generations of a
    rotation; ``generation`` tells them apart. ``counters`` belong to the link and are shared by its
    generations; ``last_sequence`` is the number of the newest frame of THIS connection.
    """

    def __init__(
        self,
        name: str,
        generation: int,
        canary: str,
        throttled: frozenset[str],
        counters: LinkCounters,
        *,
        host: StreamHost | None = None,
    ) -> None:
        """Describe one connection to the ingest path."""
        self.host = host
        self.name = name
        self.generation = generation
        self.canary = canary
        self.throttled = throttled
        self.counters = counters
        self.last_sequence = 0
        # One retained actual decoder fault per original connection, not a second event queue.
        self.native_decode_drop: NativeFrameOrigin | None = None
        # One actual failed RAW capture/publication, retained across first-series discovery.
        self.native_sink_failure: NativeFrameOrigin | None = None


type DepthSink = Callable[[DepthEvent, Receipt, IngestSource], None]
"""Where a diff depth event goes (the order books of task T12)."""

type SinkFailureHook = Callable[[str, str], None]
"""Told ``(kind, symbol)`` when a sink raised, so that the owner of the affected book can withdraw
it. ``kind`` is ``depth`` or ``book_top``. It must not raise; if it does, that is counted too."""

SINK_KIND_DEPTH = "depth"
SINK_KIND_BOOK_TOP = "book_top"

type MalformedSink = Callable[[str, Receipt, IngestSource], None]
"""Told the stream name of a frame that names its stream but could not be decoded (the order books
withdraw the book whose diff depth stream it was). An exception it raises is counted, never more."""

type BookTopSink = Callable[[BookTopEvent, Receipt, IngestSource], None]
"""Where a book top event goes after the store has seen it (the top cross-check of task T12). The
sink gets EVERY ``bookTicker`` event, the throttled rows of ``!bookTicker`` too, and decides which
it can use (``IngestSource.throttled`` names the throttled streams)."""


class DisplaySink(Protocol):
    """Read-only display receiver and actual serving-connection lifecycle."""

    def handle(self, event: DecodedFrame, receipt: Receipt, source: IngestSource) -> None:
        """Receive one decoded frame with its original receipt and serving source."""
        ...

    def failed(self, source: IngestSource, at_mono_ns: int) -> None:
        """Withdraw observations of the failed serving source."""
        ...

    def adopted(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Record the actual newly serving connection generation."""
        ...

    def lost(self, connection: str, generation: int, at_mono_ns: int) -> None:
        """Withdraw only the retired serving generation."""
        ...

    def stopped(self, connection: str, at_mono_ns: int) -> None:
        """Withdraw a connection that has stopped."""
        ...


class FrameIngest:
    """Decodes frames and applies them to the state store; counts everything it cannot use."""

    def __init__(
        self,
        decoder: StreamDecoder,
        store: MarketStateStore,
        depth_sink: DepthSink | None = None,
        book_top_sink: BookTopSink | None = None,
        sink_failure: SinkFailureHook | None = None,
        malformed_sink: MalformedSink | None = None,
        display: DisplaySink | None = None,
    ) -> None:
        """Create the ingest path over a decoder and a store; the sinks may be set later."""
        self._decoder = decoder
        self._store = store
        self._depth_sink = depth_sink
        self._book_top_sink = book_top_sink
        self._sink_failure = sink_failure
        self._malformed_sink = malformed_sink
        self._display = display
        self._native: NativeEventPublisher | None = None
        # The one kline in reception: the Source joins a raw 1m price to its serving connection.
        self._native_contract_reception: (
            tuple[KlineEvent, Receipt, StreamFrame, IngestSource] | None
        ) = None

    def set_native_sink(self, sink: NativeEventPublisher | None) -> None:
        """Attach the existing broker's raw producer; old constructor ABI stays unchanged."""
        self._native = sink

    def set_depth_sink(self, sink: DepthSink | None) -> None:
        """Choose where diff depth events go; None: nowhere (they are counted as unhandled)."""
        self._depth_sink = sink

    def set_book_top_sink(self, sink: BookTopSink | None) -> None:
        """Choose where book top events go after the store; None: nowhere (nothing is counted)."""
        self._book_top_sink = sink

    def set_sink_failure_hook(self, hook: SinkFailureHook | None) -> None:
        """Choose who is told when a sink raised; None: nobody (the error is still counted)."""
        self._sink_failure = hook

    def set_malformed_sink(self, sink: MalformedSink | None) -> None:
        """Choose who is told the stream of an undecodable frame; None: nobody (still counted)."""
        self._malformed_sink = sink

    def handle(
        self, frame: StreamFrame, source: IngestSource, *, display_serving: bool = True
    ) -> Handled:
        """Count, decode and dispatch one frame; return what it was (never raises on bad input)."""
        counters = source.counters
        counters.frames += 1
        counters.bytes_received += frame.size_bytes
        previous_sequence = source.last_sequence
        if frame.sequence != source.last_sequence + 1:
            counters.sequence_gaps += 1
        source.last_sequence = frame.sequence
        deferred = self._deferred_partial(frame, source, previous_sequence, serving=display_serving)
        if deferred is not None:
            return deferred
        decoded = self._decoder.decode(frame.text)
        required = self._native is not None and self._native.requires_origin(
            decoded, frame, previous_sequence
        )
        origin = self._native_capture(frame, source, serving=display_serving, required=required)
        handled = self._dispatch(decoded, frame, source)
        self._native_publish(decoded, origin, previous_sequence, source)
        self._display_event(decoded, handled, frame, source, display_serving=display_serving)
        return handled

    def _dispatch(self, decoded: DecodedFrame, frame: StreamFrame, source: IngestSource) -> Handled:
        counters = source.counters
        match decoded:
            case ControlReply():
                counters.control_replies += 1
                handled = Handled(FrameKind.CONTROL, decoded)
            case BookTopEvent():
                handled = self._book_top(decoded, frame, source)
            case DepthEvent():
                handled = self._depth(decoded, frame, source)
            case PartialDepthEvent():
                counters.partial_depth_frames += 1
                handled = _data(FrameKind.PARTIAL_DEPTH, decoded.stream, source)
            case MarkPriceEvents():
                counters.mark_frames += 1
                self._store.apply_mark(decoded, Receipt.from_frame(frame), connection=source.name)
                handled = _data(FrameKind.MARK, decoded.stream, source)
            case KlineEvent():
                handled = self._kline(decoded, frame, source)
            case SessionEvent():
                counters.sessions += 1
                self._store.apply_session(decoded, Receipt.from_frame(frame))
                handled = _data(FrameKind.SESSION, decoded.stream, source)
            case Ticker24hEvents():
                counters.ticker24h_frames += 1
                handled = _data(FrameKind.TICKER24H, decoded.stream, source)
            case AggregateTradeEvent():
                counters.aggregate_trades += 1
                handled = _data(FrameKind.AGGREGATE_TRADE, decoded.stream, source)
            case UnknownEvent():
                counters.unknown += 1
                self._store.note_unknown_event()
                handled = Handled(FrameKind.UNKNOWN)
            case MalformedFrame():
                counters.malformed += 1
                self._store.note_malformed(decoded.reason, decoded.sample)
                self._malformed(decoded, frame, source)
                handled = Handled(FrameKind.MALFORMED)
            case _:
                assert_never(decoded)
        return handled

    def _deferred_partial(
        self, frame: StreamFrame, source: IngestSource, previous_sequence: int, *, serving: bool
    ) -> Handled | None:
        native, decoder = self._native, self._decoder
        if (
            not serving
            or native is None
            or not native.has_partial_interest
            or not isinstance(decoder, StreamEnvelopeReader)
        ):
            return None
        stream = decoder.stream_name(frame.text)
        symbol = native.deferred_partial_symbol(stream)
        if symbol is None or stream is None:
            return None
        origin = self._native_capture(frame, source, serving=serving, required=True)
        if origin is not None:
            try:
                native.accept_partial_raw(stream, symbol, origin, previous_sequence, source)
            except (
                ArithmeticError,
                AttributeError,
                LookupError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ):
                self._native_failure(source, origin)
        source.counters.partial_depth_frames += 1
        return _data(FrameKind.PARTIAL_DEPTH, stream, source)

    def _native_capture(
        self, frame: StreamFrame, source: IngestSource, *, serving: bool, required: bool = False
    ) -> NativeFrameOrigin | None:
        native = self._native
        if native is None or not serving:
            return None
        try:
            return native.capture(frame, source, required=required)
        except (
            ArithmeticError,
            AttributeError,
            LookupError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
        ):
            self._native_failure(
                source,
                NativeFrameOrigin(
                    frame=frame,
                    receipt=Receipt.from_frame(frame),
                    connection=source.name,
                    generation=source.generation,
                    host=source.host,
                    clock=None,  # The failed snapshot read supplied no clock fact.
                ),
            )
            return None

    def _native_publish(
        self,
        decoded: DecodedFrame,
        origin: NativeFrameOrigin | None,
        previous_sequence: int,
        source: IngestSource,
    ) -> None:
        native = self._native
        if native is not None and origin is not None:
            try:
                native.publish(decoded, origin, previous_sequence, source)
            except (
                ArithmeticError,
                AttributeError,
                LookupError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ):
                self._native_failure(source, origin)

    def _native_failure(self, source: IngestSource, origin: NativeFrameOrigin) -> None:
        source.native_sink_failure = origin
        source.counters.sink_errors += 1
        native = self._native
        if native is not None:
            try:
                native.failed(source, origin.receipt.mono_ns)
            except (
                ArithmeticError,
                AttributeError,
                LookupError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ):
                source.counters.sink_errors += 1

    def _display_event(
        self,
        decoded: DecodedFrame,
        handled: Handled,
        frame: StreamFrame,
        source: IngestSource,
        *,
        display_serving: bool,
    ) -> None:
        display = self._display
        if (
            display_serving
            and display is not None
            and handled.kind
            not in {
                FrameKind.CONTROL,
                FrameKind.UNKNOWN,
                FrameKind.MALFORMED,
                FrameKind.PARTIAL_DEPTH,
            }
        ):
            receipt = Receipt.from_frame(frame)
            try:
                display.handle(decoded, receipt, source)
            except Exception:  # noqa: BLE001 - display failure is counted/withdrawn, financial ingest lives
                source.counters.sink_errors += 1
                try:
                    display.failed(source, receipt.mono_ns)
                except Exception:  # noqa: BLE001 - a faulty display cleanup cannot end the financial link
                    source.counters.sink_errors += 1

    def _kline(self, event: KlineEvent, frame: StreamFrame, source: IngestSource) -> Handled:
        source.counters.klines += 1
        if self._native_contract_reception is not None:
            raise RuntimeError("PAPER_CONTRACT_REENTRANT_INGEST_REFUSED")
        receipt = Receipt.from_frame(frame)
        self._native_contract_reception = event, receipt, frame, source
        try:
            self._store.apply_kline(event, receipt)
        finally:
            self._native_contract_reception = None
        return _data(FrameKind.KLINE, event.stream, source)

    def _book_top(self, event: BookTopEvent, frame: StreamFrame, source: IngestSource) -> Handled:
        """A book top: THROTTLED when it came over an all-symbol stream, else REALTIME."""
        source.counters.book_tops += 1
        throttled = event.stream in source.throttled
        receipt = Receipt.from_frame(frame)
        self._store.apply_book_top(
            event,
            receipt,
            source_class=SourceClass.THROTTLED if throttled else SourceClass.REALTIME,
            connection=source.name,
        )
        sink = self._book_top_sink
        if sink is not None:
            self._call_sink(
                SINK_KIND_BOOK_TOP, event.top.symbol, source, lambda: sink(event, receipt, source)
            )
        return _data(FrameKind.BOOK_TOP, event.stream, source)

    def _depth(self, event: DepthEvent, frame: StreamFrame, source: IngestSource) -> Handled:
        """A diff depth event: to the depth sink of the order books, or counted as unhandled."""
        source.counters.depth_events += 1
        sink = self._depth_sink
        if sink is None:
            source.counters.depth_unhandled += 1
        else:
            receipt = Receipt.from_frame(frame)
            self._call_sink(
                SINK_KIND_DEPTH, event.delta.symbol, source, lambda: sink(event, receipt, source)
            )
        return _data(FrameKind.DEPTH, event.stream, source)

    def _malformed(self, decoded: MalformedFrame, frame: StreamFrame, source: IngestSource) -> None:
        """Tell the malformed sink the stream of a frame that names one; a bug there is counted."""
        sink, stream = self._malformed_sink, decoded.stream
        if sink is None or stream is None:
            return
        try:
            sink(stream, Receipt.from_frame(frame), source)
        except Exception:  # noqa: BLE001 - the reader must live on; counted like any sink bug
            source.counters.sink_errors += 1

    def _call_sink(
        self, kind: str, symbol: str, source: IngestSource, call: Callable[[], None]
    ) -> None:
        """Run a sink; a bug in it is counted and its book is withdrawn, the link lives on.

        The reader of a connection calls ``handle``; an exception that left it would end the
        connection with an INTERNAL failure and take every symbol of that connection down with it
        (concurrency review F6), while the listener, the rate sink and the generation hook were
        already isolated by the supervisor.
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


def _data(kind: FrameKind, stream: str, source: IngestSource) -> Handled:
    """The result for a typed data frame; it is a canary frame if its stream is the canary."""
    canary = stream == source.canary
    if canary:
        source.counters.canary_frames += 1
    return Handled(kind, canary=canary)
