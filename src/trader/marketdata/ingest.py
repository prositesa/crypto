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
from typing import TYPE_CHECKING, assert_never, cast

from trader.marketdata.state import MarketStateStore, Receipt, SourceClass
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    SessionEvent,
    StreamDecoder,
    UnknownEvent,
)
from trader_domain.stream_seam import StreamFrame

if TYPE_CHECKING:
    from types import FunctionType


class FrameKind(StrEnum):
    """What a frame turned out to be."""

    CONTROL = "CONTROL"
    BOOK_TOP = "BOOK_TOP"
    DEPTH = "DEPTH"
    MARK = "MARK"
    KLINE = "KLINE"
    SESSION = "SESSION"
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
    depth_unhandled: int = 0
    mark_frames: int = 0
    klines: int = 0
    sessions: int = 0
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
    ) -> None:
        """Describe one connection to the ingest path."""
        self.name = name
        self.generation = generation
        self.canary = canary
        self.throttled = throttled
        self.counters = counters
        self.last_sequence = 0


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
    ) -> None:
        """Create the ingest path over a decoder and a store; the sinks may be set later."""
        self._decoder = decoder
        self._store = store
        self._depth_sink = depth_sink
        self._book_top_sink = book_top_sink
        self._sink_failure = sink_failure
        self._malformed_sink = malformed_sink
        if type(self) is not FrameIngest or any(
            vars(base).get(name) is not value
            for base, name, value in _NATIVE_CONTRACT_INGEST_LAYOUT
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_INGEST_REQUIRED")
        self._native_contract_reception: (
            tuple[KlineEvent, Receipt, StreamFrame, IngestSource] | None
        ) = None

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

    def handle(self, frame: StreamFrame, source: IngestSource) -> Handled:
        """Count, decode and dispatch one frame; return what it was (never raises on bad input)."""
        counters = source.counters
        counters.frames += 1
        counters.bytes_received += frame.size_bytes
        if frame.sequence != source.last_sequence + 1:
            counters.sequence_gaps += 1
        source.last_sequence = frame.sequence
        decoded = self._decoder.decode(frame.text)
        match decoded:
            case ControlReply():
                counters.control_replies += 1
                handled = Handled(FrameKind.CONTROL, decoded)
            case BookTopEvent():
                handled = self._book_top(decoded, frame, source)
            case DepthEvent():
                handled = self._depth(decoded, frame, source)
            case MarkPriceEvents():
                counters.mark_frames += 1
                self._store.apply_mark(decoded, Receipt.from_frame(frame), connection=source.name)
                handled = _data(FrameKind.MARK, decoded.stream, source)
            case KlineEvent():
                counters.klines += 1
                if (
                    type(self) is not FrameIngest
                    or any(
                        vars(base).get(name) is not value
                        for base, name, value in _NATIVE_CONTRACT_INGEST_LAYOUT
                    )
                    or self._native_contract_reception is not None
                ):
                    raise RuntimeError("PAPER_CONTRACT_ORIGINAL_OR_REENTRANT_INGEST_REFUSED")
                receipt = Receipt.from_frame(frame)
                self._native_contract_reception = decoded, receipt, frame, source
                try:
                    self._store.apply_kline(decoded, receipt)
                finally:
                    self._native_contract_reception = None
                handled = _data(FrameKind.KLINE, decoded.stream, source)
            case SessionEvent():
                counters.sessions += 1
                self._store.apply_session(decoded, Receipt.from_frame(frame))
                handled = _data(FrameKind.SESSION, decoded.stream, source)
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


_NATIVE_CONTRACT_INGEST_DICT = vars(FrameIngest)["__dict__"]
_NATIVE_CONTRACT_INGEST_LAYOUT = tuple(
    (base, name, vars(base).get(name))
    for base in FrameIngest.__mro__
    for name in (
        "__dict__",
        "__getattribute__",
        "__getattr__",
        "_native_contract_reception",
        "_store",
        "_decoder",
    )
)
_NATIVE_CONTRACT_INGEST_ROLES = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in ("__init__", "handle")
    for operation in (cast("FunctionType", vars(FrameIngest)[name]),)
)
