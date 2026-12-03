"""Hub events and the subscriptions to them: filtered, bounded and counted.

"How does a consumer of the hub (a risk engine, a dashboard, a market command) hear that a symbol's
verdict changed, that the universe changed, or that a book top moved, without polling and without
being able to slow the hub down?" Through an ``EventSubscription``: a filter (kinds and symbols) in
front of a ``BoundedFeed`` whose size and loss policy the subscriber chooses. The hub publishes into
a subscription and never waits for it: a subscriber that is too slow loses events by its own policy
and the loss is a number (``FeedCounters``), never silence (rule G13 of the Phase 3 design).

Owner document: MARKET_INTELLIGENCE.md section 3 (the data flow: the hub offers its consumers a
    view and events) and section 11 (the verdicts that the events carry); the Phase 3 design of
    2026-10-10 (rule G13, the public API of task T13 and the user's amendment of the same day).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The kinds of event:

* ``TOP`` and ``MARK``: the book top or the mark price of a symbol changed since the last pass of
  the publisher. They are produced once per publisher pass (at most once per second per symbol and
  kind), from the immutable snapshot, so a consumer sees the newest state and never a backlog; a
  consumer that needs every tick reads the view or the stream itself.
* ``VERDICT``: the state or the entry gate of one symbol changed. ``GLOBAL``: the state of the feed
  as a whole changed.
* ``UNIVERSE``: a symbol was added, removed, changed its status or was relabelled.
* ``INVALIDATED``: the hub distrusted everything (a resume from sleep, a clock step, a call of
  ``invalidate_all``).
* ``HEALTH``: the picture of the pipes (``HubHealth``), once per publisher pass, only while somebody
  subscribed to it.

A subscription is closed with ``close`` (its feed is closed, pending events stay gettable).
``EventBroker`` is the registry: bounded in the number of subscriptions and in the size of each
queue. Not thread safe: one owner, the asyncio loop of the hub.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from trader.marketdata.feeds import (
    BoundedFeed,
    FeedCounters,
    FeedPolicy,
    PublishOutcome,
    sum_feed_counters,
)
from trader.marketdata.health import HubHealth
from trader.marketdata.state import Receipt
from trader.marketdata.universe import UniverseChange
from trader_domain.clock import ClockOffsetSnapshot
from trader_domain.market_models import BookTop, MarkPriceTick, StreamHost, SymbolSnapshot
from trader_domain.market_ports import KlineEvent, PartialDepthEvent
from trader_domain.market_quality import MAX_NAME_CHARS, GlobalVerdict, SymbolVerdict
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTrade, TradeDisplayChange

if TYPE_CHECKING:
    from trader.marketdata.paper_capture import RawPaperCapture

MAX_SUBSCRIPTIONS: Final = 64
"""Engineering bound, no document id: event subscriptions open at the same time."""

MAX_EVENT_QUEUE: Final = 100_000
"""Engineering bound, no document id: the largest queue a subscription may ask for."""


class MarketEventKind(StrEnum):
    """What happened (see the module docstring)."""

    TOP = "TOP"
    MARK = "MARK"
    VERDICT = "VERDICT"
    GLOBAL = "GLOBAL"
    UNIVERSE = "UNIVERSE"
    INVALIDATED = "INVALIDATED"
    HEALTH = "HEALTH"
    DISPLAY = "DISPLAY"
    RAW_TICK = "RAW_TICK"
    RAW_BAR = "RAW_BAR"
    GAP = "GAP"


class NativeDataKind(StrEnum):
    """Original exchange series; a BAR gap invalidates every interval of that symbol."""

    BOOK_TOP = "BOOK_TOP"
    MARK = "MARK"
    AGGREGATE_TRADE = "AGGREGATE_TRADE"
    BAR = "BAR"
    PARTIAL_DEPTH = "PARTIAL_DEPTH"


@dataclass(frozen=True, slots=True)
class NativeDataKey:
    """Finite subscriber metadata key: one of five kinds and an explicitly subscribed symbol."""

    kind: NativeDataKind
    symbol: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, NativeDataKind):
            raise TypeError("native key needs a NativeDataKind")
        if not isinstance(self.symbol, str):
            raise TypeError("native symbol must be text")
        if not self.symbol:
            raise ValueError("native key needs a symbol")


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeFrameOrigin:
    """Actual seam frame, receipt, serving source and owned clock snapshot captured at ingest.

    None clock/host denotes unavailable provenance, never an estimated or healthy replacement.
    Exchange E/T remain on the original payload, including mark T's funding-time meaning.
    """

    frame: StreamFrame
    receipt: Receipt
    connection: str
    generation: int
    host: StreamHost | None
    clock: ClockOffsetSnapshot | None

    def __post_init__(self) -> None:
        if self.receipt != Receipt.from_frame(self.frame):
            raise ValueError("native receipt must be the original seam receipt")
        if not self.connection or type(self.generation) is not int or self.generation < 1:
            raise ValueError("native origin needs its actual connection generation")


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeData:
    """Unmodified original exchange value; no coalesced snapshot, corrected time or authority."""

    key: NativeDataKey
    stream: str
    value: BookTop | MarkPriceTick | AggregateTrade | KlineEvent | PartialDepthEvent
    origin: NativeFrameOrigin

    def __post_init__(self) -> None:
        expected = {
            NativeDataKind.BOOK_TOP: BookTop,
            NativeDataKind.MARK: MarkPriceTick,
            NativeDataKind.AGGREGATE_TRADE: AggregateTrade,
            NativeDataKind.BAR: KlineEvent,
            NativeDataKind.PARTIAL_DEPTH: PartialDepthEvent,
        }[self.key.kind]
        symbol = (
            self.value.snapshot.symbol
            if isinstance(self.value, PartialDepthEvent)
            else self.value.symbol
        )
        if not isinstance(self.value, expected) or symbol != self.key.symbol:
            raise ValueError("native value must match its series")


class NativeGapReason(StrEnum):
    """Observed loss, never silence, age or a price/clock movement."""

    SUBSCRIBER_LOSS = "SUBSCRIBER_LOSS"
    FRAME_SEQUENCE = "FRAME_SEQUENCE"
    AGGREGATE_ID = "AGGREGATE_ID"
    DECODE_DROP = "DECODE_DROP"
    SOURCE_LOST = "SOURCE_LOST"
    SOURCE_REPLACED = "SOURCE_REPLACED"
    RESUBSCRIBED = "RESUBSCRIBED"
    HOT_DEMOTED = "HOT_DEMOTED"
    SINK_FAILURE = "SINK_FAILURE"


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeGap:
    """Continuity fault for one real series; unknown bounds remain None.

    Aggregate-id gaps record endpoints, never an invented number of missing prints. A lifecycle
    event has a real monotonic coordinate but no fabricated exchange E or receipt.
    """

    key: NativeDataKey
    reason: NativeGapReason
    at_mono_ns: int
    connection: str | None = None
    generation: int | None = None
    origin: NativeFrameOrigin | None = None
    previous_sequence: int | None = None
    next_sequence: int | None = None
    previous_aggregate_id: int | None = None
    next_aggregate_id: int | None = None
    outcome: PublishOutcome | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.reason, NativeGapReason):
            raise TypeError("gap reason must be NativeGapReason")
        if type(self.at_mono_ns) is not int or self.at_mono_ns < 0:
            raise ValueError("gap coordinate must be nonnegative")


_NATIVE_KINDS: Final = frozenset(
    {MarketEventKind.RAW_TICK, MarketEventKind.RAW_BAR, MarketEventKind.GAP}
)


MAX_DETAIL_CHARS: Final = 2 * MAX_NAME_CHARS
"""Engineering bound, no document id: characters of the reason of an INVALIDATED event."""

_PAYLOAD_FIELD: Final = MappingProxyType(
    {
        MarketEventKind.TOP: "snapshot",
        MarketEventKind.MARK: "snapshot",
        MarketEventKind.VERDICT: "verdict",
        MarketEventKind.GLOBAL: "global_verdict",
        MarketEventKind.UNIVERSE: "change",
        MarketEventKind.HEALTH: "health",
        MarketEventKind.DISPLAY: "display",
        MarketEventKind.RAW_TICK: "native",
        MarketEventKind.RAW_BAR: "native",
        MarketEventKind.GAP: "gap",
        MarketEventKind.INVALIDATED: None,
    }
)
_SYMBOL_KINDS: Final = frozenset(
    {
        MarketEventKind.TOP,
        MarketEventKind.MARK,
        MarketEventKind.VERDICT,
        MarketEventKind.UNIVERSE,
        MarketEventKind.DISPLAY,
        MarketEventKind.RAW_TICK,
        MarketEventKind.RAW_BAR,
        MarketEventKind.GAP,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketEvent:
    """One event. Exactly the payload of its kind is set; ``symbol`` is set for symbol events.

    ``as_of_mono_ns`` is the moment of the publisher pass (or the call) that produced it, on the
    monotonic clock of the hub. ``detail`` is a short printable text (the reason of an
    ``INVALIDATED`` event).
    """

    kind: MarketEventKind
    as_of_mono_ns: int
    symbol: str | None = None
    snapshot: SymbolSnapshot | None = None
    verdict: SymbolVerdict | None = None
    global_verdict: GlobalVerdict | None = None
    change: UniverseChange | None = None
    health: HubHealth | None = None
    display: TradeDisplayChange | None = None
    native: NativeData | None = None
    gap: NativeGap | None = None
    paper_capture: "RawPaperCapture | None" = None
    paper_capture_error: Exception | None = None
    detail: str = ""

    def _check_paper_capture(self) -> None:
        """Optional original-RAW metadata keeps a single external coordinate."""
        if self.paper_capture is not None or self.paper_capture_error is not None:
            if (
                self.native is None
                or self.native.key.kind is not NativeDataKind.AGGREGATE_TRADE
                or self.kind is not MarketEventKind.RAW_TICK
            ):
                raise ValueError("PAPER capture accompanies only an original aggregate trade")
            if self.paper_capture is not None and (
                self.paper_capture_error is not None or self.paper_capture.raw != self.native
            ):
                raise ValueError("PAPER capture retains its original RAW binding or a read error")

    def __post_init__(self) -> None:
        """Refuse an event whose payload does not belong to its kind."""
        if not isinstance(self.kind, MarketEventKind):
            raise TypeError("kind must be a MarketEventKind")
        if type(self.as_of_mono_ns) is not int or self.as_of_mono_ns < 0:
            raise ValueError("as_of_mono_ns must be a non-negative int")
        if (self.symbol is not None) != (self.kind in _SYMBOL_KINDS):
            raise ValueError("a symbol is set exactly for the symbol events")
        carried = {
            "snapshot": self.snapshot,
            "verdict": self.verdict,
            "global_verdict": self.global_verdict,
            "change": self.change,
            "health": self.health,
            "display": self.display,
            "native": self.native,
            "gap": self.gap,
        }
        needed = _PAYLOAD_FIELD[self.kind]
        if any((value is not None) != (name == needed) for name, value in carried.items()):
            raise ValueError("an event carries the payload of its kind and nothing else")
        if self.native is not None:
            is_bar = self.native.key.kind is NativeDataKind.BAR
            if self.symbol != self.native.key.symbol or is_bar != (
                self.kind is MarketEventKind.RAW_BAR
            ):
                raise ValueError("native event kind and symbol must match its value")
        self._check_paper_capture()
        if self.gap is not None and self.symbol != self.gap.key.symbol:
            raise ValueError("gap symbol must match its series")
        if needed is None and not self.detail:
            raise ValueError("an INVALIDATED event names its reason")
        if len(self.detail) > MAX_DETAIL_CHARS or not self.detail.isprintable():
            raise ValueError("detail is a short printable text")


class EventSubscription:
    """A filtered, bounded queue of hub events.

    ``kinds`` is the set of kinds wanted; ``symbols`` is None (every symbol) or the set of symbols
    whose symbol events are wanted (events without a symbol are not filtered by it). Events are
    taken with ``get`` (waits) or ``get_nowait``; ``counters`` says what was published, delivered,
    conflated or dropped. The policy decides what a full queue does (see ``feeds``).
    """

    def __init__(
        self,
        broker: "EventBroker",
        kinds: frozenset[MarketEventKind],
        symbols: frozenset[str] | None,
        feed: BoundedFeed[MarketEvent],
    ) -> None:
        """Create a subscription; ``EventBroker.subscribe`` is the way to get one."""
        self._broker = broker
        self._kinds = kinds
        self._symbols = symbols
        self._feed = feed
        self._gaps: dict[NativeDataKey, NativeGap] = {}

    @property
    def kinds(self) -> frozenset[MarketEventKind]:
        """The kinds this subscription wants."""
        return self._kinds

    @property
    def symbols(self) -> frozenset[str] | None:
        """The symbols whose symbol events are wanted (None: all)."""
        return self._symbols

    @property
    def closed(self) -> bool:
        """True after ``close``."""
        return self._feed.closed

    @property
    def counters(self) -> FeedCounters:
        """What the queue did so far."""
        return self._feed.counters

    @property
    def pending(self) -> int:
        """How many events wait to be taken."""
        return len(self._feed) + len(self._gaps)

    def wants(self, event: MarketEvent) -> bool:
        """True when ``event`` passes the filter of this subscription."""
        if event.gap is not None and self._kinds & _NATIVE_KINDS:
            wanted_kind = (
                MarketEventKind.RAW_BAR
                if event.gap.key.kind is NativeDataKind.BAR
                else MarketEventKind.RAW_TICK
            )
            return (
                self._symbols is not None
                and event.symbol in self._symbols
                and (wanted_kind in self._kinds or MarketEventKind.GAP in self._kinds)
            )
        if event.kind not in self._kinds:
            return False
        return self._symbols is None or event.symbol is None or event.symbol in self._symbols

    def deliver(self, event: MarketEvent) -> PublishOutcome:
        """Offer ``event`` to the queue (never blocks; a loss is counted by the queue)."""
        if self.closed:
            return self._feed.publish(event, _event_key(event))
        if event.gap is not None:
            self._mark_gap(event.gap)
            return PublishOutcome.QUEUED
        outcome = self._feed.publish(event, _event_key(event))
        for key in self._feed.last_loss_keys:
            if isinstance(key, NativeDataKey):
                self._mark_gap(
                    NativeGap(
                        key=key,
                        reason=NativeGapReason.SUBSCRIBER_LOSS,
                        at_mono_ns=event.as_of_mono_ns,
                        outcome=outcome,
                    )
                )
        return outcome

    def _mark_gap(self, gap: NativeGap) -> None:
        self._feed.mark_incomplete(gap.key)
        self._gaps[gap.key] = gap
        self._feed.notify_control()

    def _take_gap(self) -> MarketEvent | None:
        if not self._gaps:
            return None
        gap = self._gaps.pop(next(iter(self._gaps)))
        return MarketEvent(
            kind=MarketEventKind.GAP, as_of_mono_ns=gap.at_mono_ns, symbol=gap.key.symbol, gap=gap
        )

    def incomplete_keys(self) -> frozenset[NativeDataKey]:
        """Sticky continuity faults; reading GAP does not certify backfill."""
        return frozenset(
            key for key in self._feed.incomplete_keys() if isinstance(key, NativeDataKey)
        )

    def clear_incomplete(self, key: NativeDataKey) -> bool:
        """Caller attests completed backfill of this actual series, not mere notification."""
        return self._feed.clear_incomplete(key)

    async def get(self) -> MarketEvent:
        """Wait for the next event.

        Raises:
            FeedClosedError: the subscription is closed and nothing is pending.
        """
        return await self._feed.get(before=self._take_gap)

    def get_nowait(self) -> MarketEvent:
        """The next event, at once.

        Raises:
            FeedEmptyError: nothing is pending.
        """
        return self._feed.get_nowait(before=self._take_gap)

    def close(self) -> None:
        """Close the subscription: pending events stay gettable, no new ones arrive."""
        self._feed.close()
        self._broker.release(self)


def _event_key(event: MarketEvent) -> NativeDataKey | tuple[MarketEventKind, str | None]:
    return event.native.key if event.native is not None else (event.kind, event.symbol)


class EventBroker:
    """The registry of subscriptions; publishing is a loop over a handful of filters."""

    def __init__(self, max_subscriptions: int = MAX_SUBSCRIPTIONS) -> None:
        """Create an empty broker that holds at most ``max_subscriptions`` subscriptions."""
        if type(max_subscriptions) is not int or max_subscriptions < 1:
            raise ValueError("max_subscriptions must be an int of at least 1")
        self._max = max_subscriptions
        self._subscriptions: list[EventSubscription] = []
        self._retired = sum_feed_counters(())
        self._published = 0

    def subscribe(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription:
        """Open a subscription.

        Raises:
            ValueError: no kind, an empty symbol set, a queue size outside ``1`` to
                ``MAX_EVENT_QUEUE``, a wrong type, or too many subscriptions.
        """
        wanted = frozenset(kinds)
        if not wanted or not all(isinstance(kind, MarketEventKind) for kind in wanted):
            raise ValueError("kinds is a non-empty set of MarketEventKind")
        chosen = None if symbols is None else frozenset(symbols)
        if chosen is not None and (
            not chosen or not all(type(item) is str and item for item in chosen)
        ):
            raise ValueError("symbols is None or a non-empty set of symbols")
        if wanted & _NATIVE_KINDS and chosen is None:
            raise ValueError("native subscriptions require a finite explicit symbol set")
        if type(maxlen) is not int or not 1 <= maxlen <= MAX_EVENT_QUEUE:
            raise ValueError(f"maxlen must be an int from 1 to {MAX_EVENT_QUEUE}")
        if len(self._subscriptions) >= self._max:
            raise ValueError("too many event subscriptions")
        subscription = EventSubscription(
            self, wanted, chosen, BoundedFeed[MarketEvent](maxlen, policy, key_of=_event_key)
        )
        self._subscriptions.append(subscription)
        return subscription

    def release(self, subscription: EventSubscription) -> None:
        """Forget a closed subscription; its counters stay in the totals."""
        if subscription in self._subscriptions:
            self._subscriptions.remove(subscription)
            self._retired = sum_feed_counters((self._retired, subscription.counters))

    def wants_kind(self, kind: MarketEventKind) -> bool:
        """True when some open subscription wants events of ``kind``."""
        return any(kind in item.kinds for item in self._subscriptions)

    def wants_raw_tick(self, symbol: str) -> bool:
        """A strict RAW consumer needs every tick payload; GAP-only interest needs no decode."""
        return any(
            MarketEventKind.RAW_TICK in sub.kinds
            and sub.symbols is not None
            and symbol in sub.symbols
            for sub in self._subscriptions
        )

    def native_symbols(self) -> frozenset[str]:
        """Finite current native interest; source continuity metadata is pruned to this set."""
        return frozenset(
            symbol
            for sub in self._subscriptions
            if sub.kinds & _NATIVE_KINDS
            for symbol in (sub.symbols or ())
        )

    def publish(self, event: MarketEvent) -> int:
        """Offer ``event`` to every subscription that wants it; return how many were offered."""
        offered = 0
        for subscription in tuple(self._subscriptions):
            if subscription.wants(event):
                subscription.deliver(event)
                offered += 1
        self._published += 1
        return offered

    def publish_all(self, events: Iterable[MarketEvent]) -> int:
        """``publish`` each event; return the number of offers made."""
        return sum(self.publish(event) for event in events)

    @property
    def subscriptions(self) -> int:
        """How many subscriptions are open."""
        return len(self._subscriptions)

    @property
    def published(self) -> int:
        """How many events were published (offered to the filters), delivered or not."""
        return self._published

    def counters(self) -> FeedCounters:
        """The counters of all queues, open and closed ones, added up."""
        return sum_feed_counters((self._retired, *(item.counters for item in self._subscriptions)))

    def release_all(self) -> None:
        """Close every open subscription (the owner of the hub ends)."""
        for subscription in tuple(self._subscriptions):
            subscription.close()


class SnapshotWatcher:
    """Finds the symbols whose book top or mark price changed since the last look (TOP and MARK).

    The comparison is by identity: the store replaces a component as a whole, so a component that
    is the same object is unchanged. ``look`` returns the events of one pass.
    """

    def __init__(self) -> None:
        """Create a watcher that has seen nothing."""
        self._tops: dict[str, object] = {}
        self._marks: dict[str, object] = {}

    def forget(self, symbols: Iterable[str]) -> None:
        """Drop what was remembered about symbols that left the universe."""
        for symbol in symbols:
            self._tops.pop(symbol, None)
            self._marks.pop(symbol, None)

    def look(
        self,
        snapshots: Iterable[SymbolSnapshot],
        now_mono_ns: int,
        *,
        tops: bool,
        marks: bool,
    ) -> list[MarketEvent]:
        """The events for the snapshots whose top (if ``tops``) or mark (if ``marks``) changed."""
        found: list[MarketEvent] = []
        for snapshot in snapshots:
            symbol = snapshot.record.symbol
            if tops and snapshot.top is not None and self._tops.get(symbol) is not snapshot.top:
                self._tops[symbol] = snapshot.top
                found.append(
                    MarketEvent(
                        kind=MarketEventKind.TOP,
                        as_of_mono_ns=now_mono_ns,
                        symbol=symbol,
                        snapshot=snapshot,
                    )
                )
            if marks and snapshot.mark is not None and self._marks.get(symbol) is not snapshot.mark:
                self._marks[symbol] = snapshot.mark
                found.append(
                    MarketEvent(
                        kind=MarketEventKind.MARK,
                        as_of_mono_ns=now_mono_ns,
                        symbol=symbol,
                        snapshot=snapshot,
                    )
                )
        return found
