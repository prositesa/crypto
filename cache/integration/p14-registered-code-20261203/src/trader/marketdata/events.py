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
from typing import Final

from trader.marketdata.feeds import (
    BoundedFeed,
    FeedCounters,
    FeedPolicy,
    PublishOutcome,
    sum_feed_counters,
)
from trader.marketdata.health import HubHealth
from trader.marketdata.universe import UniverseChange
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import MAX_NAME_CHARS, GlobalVerdict, SymbolVerdict
from trader_domain.trade_display import TradeDisplayChange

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
    detail: str = ""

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
        }
        needed = _PAYLOAD_FIELD[self.kind]
        if any((value is not None) != (name == needed) for name, value in carried.items()):
            raise ValueError("an event carries the payload of its kind and nothing else")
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
        return len(self._feed)

    def wants(self, event: MarketEvent) -> bool:
        """True when ``event`` passes the filter of this subscription."""
        if event.kind not in self._kinds:
            return False
        return self._symbols is None or event.symbol is None or event.symbol in self._symbols

    def deliver(self, event: MarketEvent) -> PublishOutcome:
        """Offer ``event`` to the queue (never blocks; a loss is counted by the queue)."""
        return self._feed.publish(event, (event.kind, event.symbol))

    async def get(self) -> MarketEvent:
        """Wait for the next event.

        Raises:
            FeedClosedError: the subscription is closed and nothing is pending.
        """
        return await self._feed.get()

    def get_nowait(self) -> MarketEvent:
        """The next event, at once.

        Raises:
            FeedEmptyError: nothing is pending.
        """
        return self._feed.get_nowait()

    def close(self) -> None:
        """Close the subscription: pending events stay gettable, no new ones arrive."""
        self._feed.close()
        self._broker.release(self)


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
        if type(maxlen) is not int or not 1 <= maxlen <= MAX_EVENT_QUEUE:
            raise ValueError(f"maxlen must be an int from 1 to {MAX_EVENT_QUEUE}")
        if len(self._subscriptions) >= self._max:
            raise ValueError("too many event subscriptions")
        subscription = EventSubscription(
            self, wanted, chosen, BoundedFeed[MarketEvent](maxlen, policy)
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
