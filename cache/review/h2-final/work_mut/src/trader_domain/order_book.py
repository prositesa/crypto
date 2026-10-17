"""The local order book: the Futures synchronisation state machine and read-only views (L0).

"Buffer the depth events, load a REST snapshot, find the event that joins the two, then follow the
chain of final update ids; any break means start again." This module is that rule and nothing
else: it keeps one side of the book per price in memory, tells the caller what each event or
snapshot did (an outcome, never an exception for a market anomaly) and counts every anomaly. It
does no I/O, reads no clock, imports no asyncio and calls no REST layer; the hub (task T12) feeds it
and owns the timing, the snapshot requests and the resync policy.

Owner document: research/binance.md section 13 (order book row) and the official local order book
    procedure (S8, BX-DC-19: ``pu`` continuity checks); MARKET_INTELLIGENCE.md MI-Q03 (book
    integrity: ``pu`` break, crossed book, empty side) and MI-F09 (depth bands, walking the book);
    ARCHITECTURE.md AR-P-03 (recorded-diff replay, ``pu`` breaks, ``undetected_book_desync`` = 0).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The Phase 3 design of 2026-10-10 (decision D2 and
    task T4) is the specification of the rules below.

Synchronisation rule (Futures; LIVE 2026-10-10, order book run w7, live-shapes c2 and c3, data
quality run c8). The Spot rule "first event with ``U <= lastUpdateId + 1 <= u``" is WRONG for
Futures: update ids are one global counter that is not contiguous, ``U`` equalled the previous
``u`` plus 1 in about 1 of 2000 events, and the snapshot id equalled an event's ``u`` in 5 of 8
snapshots, where the Spot form finds no event at all. The rules here are:

1. In EMPTY, BUFFERING and STALE_SNAPSHOT the book buffers events (bounded; an overflow discards
   the buffer, counts it and moves to DESYNC). Events that arrive BEFORE the snapshot response
   stay buffered: the joining event arrived before the response in 5 of 8 snapshots.
2. ``load_snapshot(L)`` drops buffered events with ``u < L``. An empty buffer gives SEEDED (the
   book holds the snapshot and waits; a quiet book can be silent for 46 s while healthy). Else the
   first remaining event must satisfy ``U <= L <= u`` or ``pu == L`` (``pu`` is the final id of
   the previous event, so ``pu == L`` makes it the direct successor of the snapshot state: LIVE,
   one quiet symbol had no covering event at all). It is applied, and every later event needs
   ``pu`` equal to the previous ``u``. A first event with ``U > L`` and ``pu != L`` means the
   snapshot is older than the buffer: NEEDS_NEW_SNAPSHOT (STALE_SNAPSHOT). A chain break inside
   the buffer is a GAP (DESYNC).
3. In SEEDED the first event with ``u >= L`` must satisfy the same joining condition (SYNCED);
   an event with ``u < L`` is IGNORED_OLD; anything else is a GAP.
4. In SYNCED: ``u <= last u`` is IGNORED_OLD (a duplicate or replay changes nothing), ``pu`` not
   equal to the last ``u`` is a GAP, quantities are absolute, quantity 0 removes the level and
   removing an unknown level is normal (1,397 times on BTCUSDT in one run: the snapshot holds
   1,000 levels and the book is deeper). After an event a side that is empty or has fewer than
   ``min_levels`` levels is THIN and a best bid at or above the best ask is CROSSED (LIVE: never
   crossed in 13,000 states); both move the book to DESYNC and the caller resyncs.
5. ``U == previous u + 1`` is never tested. Chains are per stream name: two speeds of one symbol
   are two books.
6. The book is complete only inside the snapshot range. A side that holds fewer levels than the
   requested limit is known entirely; otherwise its frontier is the worst snapshot price. A level
   beyond the frontier is ignored (counted, not inserted), nothing inside it is ever trimmed, and a
   view reports how far from the touch it is complete (LIVE: a 1,000-level BTCUSDT snapshot reaches
   only about 16 bps below and 14.6 bps above the touch, captures of 2026-10-10: 16.42 and 14.53
   in the order book run, so a 25 bps depth band is censored there).
   The known range ERODES with price drift (LIVE: 1.3 bps in 57 s on a quiet BTCUSDT, so a move of
   about 14 bps in one direction empties a side): ``known_depth_bps_*`` is measured from the
   current touch, and the caller (task T12) refreshes the book as a new generation when it falls
   under a floor, before the side is THIN; a THIN book is a resync, which is rationed.
7. Best prices come from sorted price lists, O(1) to read and O(log n) to locate, never a scan.

The latest join is kept as a ``BookJoin`` (``last_join``): the snapshot id, how many events were
buffered and dropped as old, the first event that was tried and the ``JoinRule`` that matched. It
is a record for the displays (``market book``) and is never read by the rules above.

Every anomaly returns an outcome AND increments a counter; nothing is hidden. A market anomaly
never raises. Malformed input (a bad number, a wrong id order) is refused when a ``DepthDelta`` or
``DepthSnapshot`` is constructed and, as a second line of defence, when the book receives one that
was built around the constructor.
"""

import bisect
import dataclasses
from collections import deque
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.exchange_models import DECIMAL_MAX_EXPONENT, SYMBOL_MAX_LENGTH

type Level = tuple[Decimal, Decimal]
"""One price level: ``(price, quantity)``, both exact Decimals, never floats."""

# ---------------------------------------------------------------------------------------------
# Engineering bounds (no document id unless stated)
# ---------------------------------------------------------------------------------------------

MAX_UPDATE_ID: Final = 2**63 - 1
"""Engineering bound, no document id: the largest update id (a signed 64-bit integer; LIVE
2026-10-10 ids were about 1.2e13)."""

MAX_LEVELS_PER_SIDE: Final = 5_000
"""Engineering bound, no document id: levels on one side of one depth event or one snapshot. LIVE
2026-10-10 the largest event held 320 levels and a snapshot at the largest limit holds 1,000."""

DEFAULT_PRECISION: Final = 40
"""Engineering bound, no document id: significant digits of the arithmetic in views. Real prices
and quantities have at most about 20 digits, so price times quantity stays exact."""

_BPS_PER_UNIT: Final = Decimal(10_000)
MAX_BAND_BPS: Final = Decimal(10_000)
"""A band of 10,000 bps is the whole price: the bid edge would reach zero."""
_ZERO: Final = Decimal(0)
_PAIR_LENGTH: Final = 2
_ANOMALY_CHARS: Final = 120
_ARITHMETIC: Final = Context(prec=DEFAULT_PRECISION, rounding=ROUND_HALF_EVEN)


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class BookSide(StrEnum):
    """One side of a book: bids (buyers, best = highest) or asks (sellers, best = lowest)."""

    BID = "BID"
    ASK = "ASK"


class BookState(StrEnum):
    """Where a book is in its synchronisation. Only SEEDED and SYNCED hold a usable book."""

    EMPTY = "EMPTY"
    BUFFERING = "BUFFERING"
    SEEDED = "SEEDED"
    SYNCED = "SYNCED"
    DESYNC = "DESYNC"
    STALE_SNAPSHOT = "STALE_SNAPSHOT"
    RESYNC_LIMITED = "RESYNC_LIMITED"


class ApplyOutcome(StrEnum):
    """What ``apply`` did with one depth event.

    APPLIED and IGNORED_OLD leave the book usable. GAP, CROSSED, THIN and INVALID leave it in
    DESYNC: the caller starts again from a new snapshot. NOT_SYNCED means the book was not in
    SEEDED or SYNCED and did nothing.
    """

    APPLIED = "APPLIED"
    IGNORED_OLD = "IGNORED_OLD"
    GAP = "GAP"
    CROSSED = "CROSSED"
    INVALID = "INVALID"
    NOT_SYNCED = "NOT_SYNCED"
    THIN = "THIN"


class SyncOutcome(StrEnum):
    """What ``load_snapshot`` did.

    SYNCED and SEEDED leave a usable book. NEEDS_NEW_SNAPSHOT keeps the buffer and waits for a
    newer snapshot (STALE_SNAPSHOT). GAP and INVALID leave the book in DESYNC (INVALID covers a
    bad, crossed or thin snapshot, a call in a state that cannot take one, and a replay that
    produced a crossed, thin or invalid book).
    """

    SYNCED = "SYNCED"
    SEEDED = "SEEDED"
    NEEDS_NEW_SNAPSHOT = "NEEDS_NEW_SNAPSHOT"
    GAP = "GAP"
    INVALID = "INVALID"


class JoinRule(StrEnum):
    """The condition that joined a snapshot to the event stream (decision D2 of the design).

    The Spot form ``U <= L + 1 <= u`` is not one of them: it is wrong for Futures.
    """

    STRADDLE = "STRADDLE"
    """``U <= L <= u``: the snapshot id ``L`` lies inside the id range of the event (this includes
    ``u == L``, which is the usual case on the wire)."""
    SUCCESSOR = "SUCCESSOR"
    """``pu == L``: the event follows the snapshot state directly, although no event covers ``L``
    (LIVE 2026-10-10: a quiet symbol)."""


# ---------------------------------------------------------------------------------------------
# Input records
# ---------------------------------------------------------------------------------------------


def _is_plain_int(value: object, minimum: int, maximum: int) -> bool:
    """Exactly an int (a bool is refused) within ``[minimum, maximum]``."""
    return type(value) is int and minimum <= value <= maximum


def _level_fault(level: object, *, positive_quantity: bool) -> str | None:
    """The reason a ``(price, quantity)`` pair is refused, or None."""
    if type(level) is not tuple or len(level) != _PAIR_LENGTH:
        return "a level is not a (price, quantity) pair"
    price, quantity = level
    if not (
        isinstance(price, Decimal)
        and isinstance(quantity, Decimal)
        and price.is_finite()
        and quantity.is_finite()
    ):
        return "price and quantity must be finite Decimals"
    if price <= _ZERO:
        return "price must be positive"
    if quantity < _ZERO or (positive_quantity and quantity == _ZERO):
        return "quantity must be positive" if positive_quantity else "quantity must not be negative"
    if abs(price.adjusted()) > DECIMAL_MAX_EXPONENT or abs(quantity.adjusted()) > (
        DECIMAL_MAX_EXPONENT
    ):
        return "price or quantity is out of range"
    return None


def _delta_levels_fault(levels: object, name: str) -> str | None:
    """The reason the levels of one side of a depth event are refused, or None."""
    if type(levels) is not tuple:
        return f"{name} must be a tuple of levels"
    if len(levels) > MAX_LEVELS_PER_SIDE:
        return f"{name} holds more than {MAX_LEVELS_PER_SIDE} levels"
    seen: set[Decimal] = set()
    for level in levels:
        fault = _level_fault(level, positive_quantity=False)
        if fault is not None:
            return f"{name}: {fault}"
        price = level[0]
        if price in seen:
            return f"{name}: a price appears twice in one event"
        seen.add(price)
    return None


def _snapshot_levels_fault(levels: object, name: str, side: BookSide) -> str | None:
    """The reason the levels of one side of a snapshot are refused, or None.

    A snapshot lists each price once, best first, with a positive quantity (a zero quantity has
    no place in a snapshot).
    """
    if type(levels) is not tuple:
        return f"{name} must be a tuple of levels"
    if len(levels) > MAX_LEVELS_PER_SIDE:
        return f"{name} holds more than {MAX_LEVELS_PER_SIDE} levels"
    previous: Decimal | None = None
    for level in levels:
        fault = _level_fault(level, positive_quantity=True)
        if fault is not None:
            return f"{name}: {fault}"
        price = level[0]
        if previous is not None and (
            price >= previous if side is BookSide.BID else price <= previous
        ):
            return f"{name}: prices must be strictly ordered, best first"
        previous = price
    return None


def _levels_usable(levels: tuple[object, ...]) -> bool:
    """The cheap re-check that ``apply`` makes on a delta that is already past its constructor."""
    for level in levels:
        if type(level) is not tuple or len(level) != _PAIR_LENGTH:
            return False
        price, quantity = level
        if (
            not isinstance(price, Decimal)
            or not isinstance(quantity, Decimal)
            or not price.is_finite()
            or not quantity.is_finite()
            or price <= _ZERO
            or quantity < _ZERO
        ):
            return False
    return True


@dataclass(frozen=True, slots=True)
class DepthDelta:
    """One depth update event of the diff stream (``<symbol>@depth``), validated on construction.

    ``first_id`` is ``U``, ``last_id`` is ``u`` and ``prev_id`` is ``pu`` (the final id of the
    previous event of the same stream). Quantities are ABSOLUTE; quantity 0 removes the level.
    Refused with a ValueError: ids that are not plain ints in range, ``U > u``, ``pu >= U``,
    times that are not plain non-negative ints, a price that is not a finite positive Decimal, a
    quantity that is not a finite non-negative Decimal, more than ``MAX_LEVELS_PER_SIDE`` levels
    on a side, or one price twice on a side. The levels are tuples so that the event is immutable
    and hashable.
    """

    symbol: str
    first_id: int
    last_id: int
    prev_id: int
    event_ms: int
    tx_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    def __post_init__(self) -> None:
        """Refuse an event that no exchange would send."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    def fault(self) -> str | None:
        """The reason this event is malformed, or None. Short, ASCII, no payload text."""
        symbol: object = self.symbol
        if (
            type(symbol) is not str
            or not symbol
            or len(symbol) > SYMBOL_MAX_LENGTH
            or any(not char.isprintable() or char.isspace() for char in symbol)
        ):
            return "symbol is not a valid exchange symbol"
        for name, value in (
            ("first_id", self.first_id),
            ("last_id", self.last_id),
            ("prev_id", self.prev_id),
        ):
            if not _is_plain_int(value, 0, MAX_UPDATE_ID):
                return f"{name} must be an int from 0 to {MAX_UPDATE_ID}"
        if self.first_id > self.last_id:
            return "first_id is greater than last_id"
        if self.prev_id >= self.first_id:
            return "prev_id must be smaller than first_id"
        for name, value in (("event_ms", self.event_ms), ("tx_ms", self.tx_ms)):
            if not _is_plain_int(value, 0, MAX_UPDATE_ID):
                return f"{name} must be a non-negative int"
        return _delta_levels_fault(self.bids, "bids") or _delta_levels_fault(self.asks, "asks")


@dataclass(frozen=True, slots=True)
class DepthSnapshot:
    """A REST depth snapshot (``GET /fapi/v1/depth`` or ``/dapi/v1/depth``), validated.

    ``last_update_id`` is the id that joins the snapshot to the event stream. ``bids`` are listed
    best first (strictly descending prices), ``asks`` best first (strictly ascending), every
    quantity positive. ``requested_limit`` is the ``limit`` the request used: a side with fewer
    levels than that is known entirely (frontier: none); a side with that many levels or more is
    cut off at its last price. ``None`` means unknown and is treated like a full side, which is
    the safe reading. An empty side is known entirely (an expired contract answers 200 with empty
    sides). The extra cross-side check (a crossed or thin snapshot) is made by ``load_snapshot``
    and reported as an outcome.
    """

    last_update_id: int
    event_ms: int
    tx_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    requested_limit: int | None = None

    def __post_init__(self) -> None:
        """Refuse a snapshot that no exchange would send."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    def fault(self) -> str | None:
        """The reason this snapshot is malformed, or None. Short, ASCII, no payload text.

        The constructor refuses a malformed snapshot with this text; ``LocalOrderBook`` asks again
        when it receives one, so an object built around the constructor (``object.__setattr__``)
        is refused as well (hand-off H2-F2: the "second line of defence").
        """
        if not _is_plain_int(self.last_update_id, 0, MAX_UPDATE_ID):
            return f"last_update_id must be an int from 0 to {MAX_UPDATE_ID}"
        for name, value in (("event_ms", self.event_ms), ("tx_ms", self.tx_ms)):
            if not _is_plain_int(value, 0, MAX_UPDATE_ID):
                return f"{name} must be a non-negative int"
        limit: object = self.requested_limit
        if limit is not None and not _is_plain_int(limit, 1, MAX_LEVELS_PER_SIDE):
            return "requested_limit must be None or an int from 1 to the level bound"
        fault = _snapshot_levels_fault(self.bids, "bids", BookSide.BID) or (
            _snapshot_levels_fault(self.asks, "asks", BookSide.ASK)
        )
        if fault is not None:
            return fault
        if self.requested_limit is not None and (
            len(self.bids) > self.requested_limit or len(self.asks) > self.requested_limit
        ):
            return "a side holds more levels than the requested limit"
        return None


# ---------------------------------------------------------------------------------------------
# Output records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BookTopView:
    """The touch of a usable book at one moment: best bid, best ask and their quantities.

    ``last_update_id`` is the final id of the last event (or the snapshot) behind it, which is the
    key of the late-binding top cross-check against the bookTicker stream (task T12).
    """

    bid: Decimal
    bid_quantity: Decimal
    ask: Decimal
    ask_quantity: Decimal
    last_update_id: int
    version: int


@dataclass(frozen=True, slots=True)
class BookView:
    """An immutable picture of a usable book at one ``version``.

    ``bids`` and ``asks`` list the levels best first, at most the number asked for. ``bid_frontier``
    and ``ask_frontier`` are the farthest prices up to which the view lists EVERY level (None: the
    whole side is listed, nothing exists beyond the last level). ``known_depth_bps_*`` is the
    distance from the touch of that side to the frontier in basis points (None when the side is
    complete). ``complete_*`` is True when nothing exists beyond what is listed. A claim about
    liquidity farther from the touch than the frontier is not supported by the view.
    """

    symbol: str
    version: int
    last_update_id: int
    state: BookState
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    bid_frontier: Decimal | None
    ask_frontier: Decimal | None
    known_depth_bps_bid: float | None
    known_depth_bps_ask: float | None
    complete_bid: bool
    complete_ask: bool


@dataclass(frozen=True, slots=False)
class DepthBand:
    """Liquidity within a band of the touch: base quantity, price times quantity, and certainty.

    ``notional`` is price times quantity in the units of the contract (quote currency for linear
    contracts; for an inverse COIN-M contract it is price times CONTRACTS, not USD: convert with
    the contract size of the instrument). ``complete`` is False when the band reaches beyond the
    range the view knows: the true depth is then AT LEAST this much.
    """

    quantity: Decimal
    notional: Decimal
    complete: bool


@dataclass(frozen=True, slots=True)
class WalkResult:
    """The result of walking one side of a view with a notional to fill.

    ``complete`` is True when the whole notional was filled inside the listed levels. When it is
    False, ``censored`` tells why: True means the walk reached the frontier of a side that has
    more levels beyond it (liquidity may exist that this view cannot see); False means the whole
    side was consumed (a real shortage). ``avg_price`` is None when nothing was filled.
    """

    avg_price: Decimal | None
    filled_notional: Decimal
    filled_quantity: Decimal
    complete: bool
    censored: bool


@dataclass(frozen=True, slots=True)
class BookJoin:
    """How the latest snapshot was joined to the depth events: a record for the displays.

    The book itself never reads it. ``snapshot_id`` is ``L``. ``buffered`` is the number of events
    held when the snapshot was loaded and ``dropped_old`` how many of them had ``u < L`` and were
    dropped. ``first_id``, ``last_id`` and ``prev_id`` (``U``, ``u`` and ``pu``) are those of the
    first event that was tried as the joining one (None: no event had arrived, the book is SEEDED
    and waits). ``rule`` is the condition that matched (None: nothing joined yet, or the snapshot
    was older than that event). ``replayed`` counts the buffered events applied after the joining
    one when the snapshot was loaded. ``outcome`` is the state of the join: SYNCED, SEEDED
    (waiting for the first event), NEEDS_NEW_SNAPSHOT, GAP or INVALID.
    """

    snapshot_id: int
    buffered: int
    dropped_old: int
    first_id: int | None
    last_id: int | None
    prev_id: int | None
    rule: JoinRule | None
    replayed: int
    outcome: SyncOutcome


@dataclass(slots=True)
class BookCounters:
    """Every event and every anomaly a book has handled, as plain counts (a copy is handed out)."""

    events_buffered: int = 0
    events_applied: int = 0
    events_ignored_old: int = 0
    events_dropped_old: int = 0
    events_not_synced: int = 0
    gaps: int = 0
    crossed: int = 0
    thin: int = 0
    invalid_events: int = 0
    invalid_snapshots: int = 0
    buffer_overflows: int = 0
    buffer_high_water: int = 0
    snapshots_loaded: int = 0
    stale_snapshots: int = 0
    refused_calls: int = 0
    desyncs: int = 0
    resets: int = 0
    resync_limited: int = 0
    unknown_level_removals: int = 0
    levels_beyond_frontier: int = 0


# ---------------------------------------------------------------------------------------------
# One side of the book
# ---------------------------------------------------------------------------------------------


class _Side:
    """The levels of one side: a price to quantity map and an ascending list of the prices.

    The best bid is the LAST price of the list, the best ask is the FIRST, so the touch is O(1) and
    a level is located with a binary search (``bisect``), never a scan of the map.
    """

    __slots__ = (
        "_is_bid",
        "frontier",
        "levels_beyond_frontier",
        "prices",
        "quantities",
        "unknown_removals",
    )

    def __init__(self, side: BookSide) -> None:
        self._is_bid = side is BookSide.BID
        self.prices: list[Decimal] = []
        self.quantities: dict[Decimal, Decimal] = {}
        self.frontier: Decimal | None = None
        self.unknown_removals = 0
        self.levels_beyond_frontier = 0

    def clear(self) -> None:
        """Forget every level and the frontier (the counts are kept)."""
        self.prices = []
        self.quantities = {}
        self.frontier = None

    def load(self, levels: tuple[Level, ...], frontier: Decimal | None) -> None:
        """Replace the content with a validated snapshot side (best first)."""
        self.quantities = dict(levels)
        ordered = [price for price, _ in levels]
        if self._is_bid:
            ordered.reverse()
        self.prices = ordered
        self.frontier = frontier

    def best(self) -> Decimal:
        """The touch price. The side must not be empty."""
        return self.prices[-1] if self._is_bid else self.prices[0]

    def set_level(self, price: Decimal, quantity: Decimal) -> None:
        """Apply one absolute quantity: insert or change a level, or remove it at quantity 0."""
        frontier = self.frontier
        if frontier is not None and (price < frontier if self._is_bid else price > frontier):
            self.levels_beyond_frontier += 1
            return
        if quantity == _ZERO:
            if price in self.quantities:
                del self.quantities[price]
                del self.prices[bisect.bisect_left(self.prices, price)]
            else:
                self.unknown_removals += 1
            return
        if price not in self.quantities:
            bisect.insort(self.prices, price)
        self.quantities[price] = quantity

    def top_levels(self, count: int | None) -> tuple[Level, ...]:
        """The best ``count`` levels, best first (all of them when ``count`` is None)."""
        prices = self.prices
        if self._is_bid:
            chosen = reversed(prices) if count is None else reversed(prices[-count:])
        else:
            chosen = iter(prices) if count is None else iter(prices[:count])
        quantities = self.quantities
        return tuple((price, quantities[price]) for price in chosen)


def _snapshot_frontier(levels: tuple[Level, ...], requested_limit: int | None) -> Decimal | None:
    """The worst price a snapshot side reaches, or None when the side is known entirely."""
    if not levels:
        return None
    if requested_limit is not None and len(levels) < requested_limit:
        return None
    return levels[-1][0]


def join_rule(delta: DepthDelta, snapshot_id: int) -> JoinRule | None:
    """The rule by which ``delta`` joins a snapshot with id ``snapshot_id`` to the event chain.

    Either the snapshot id lies inside the event (``U <= L <= u``, STRADDLE) or the event is the
    direct successor of the snapshot state (``pu == L``, SUCCESSOR); None when it is neither.
    Never ``U == previous u + 1`` (decision D2).
    """
    if delta.first_id <= snapshot_id <= delta.last_id:
        return JoinRule.STRADDLE
    if delta.prev_id == snapshot_id:
        return JoinRule.SUCCESSOR
    return None


def _covers(delta: DepthDelta, snapshot_id: int) -> bool:
    """True when ``delta`` joins a snapshot with id ``snapshot_id`` to the event chain."""
    return join_rule(delta, snapshot_id) is not None


def _join_of(snapshot_id: int, buffered: int, dropped: int, first: DepthDelta | None) -> BookJoin:
    """The join record of a snapshot as it is loaded: the first kept event and the rule it meets.

    ``first`` is None when no buffered event remains after the old ones are dropped (the book is
    SEEDED); the caller sets the final outcome and the number of events replayed.
    """
    return BookJoin(
        snapshot_id=snapshot_id,
        buffered=buffered,
        dropped_old=dropped,
        first_id=None if first is None else first.first_id,
        last_id=None if first is None else first.last_id,
        prev_id=None if first is None else first.prev_id,
        rule=None if first is None else join_rule(first, snapshot_id),
        replayed=0,
        outcome=SyncOutcome.SEEDED if first is None else SyncOutcome.SYNCED,
    )


_BUFFERING_STATES: Final = frozenset(
    {BookState.EMPTY, BookState.BUFFERING, BookState.STALE_SNAPSHOT}
)
_USABLE_STATES: Final = frozenset({BookState.SEEDED, BookState.SYNCED})


class LocalOrderBook:
    """One symbol and one stream's local order book with the Futures synchronisation rule.

    Typical use by the hub: ``buffer`` every event while the state is EMPTY, BUFFERING or
    STALE_SNAPSHOT; fetch a snapshot; ``load_snapshot`` it and read the outcome; ``apply`` every
    event while the state is SEEDED or SYNCED; on any other state call ``reset`` and begin again
    (after a reconnect always: the first event after a subscription carries an unrelated ``pu``).

    ``max_buffer_events`` bounds the buffer; ``min_levels`` is the fewest levels a side may hold
    after a snapshot or an event before the book is THIN. Both come from the configuration of the
    hub and have no default here.
    """

    def __init__(self, symbol: str, max_buffer_events: int, min_levels: int) -> None:
        """Create an EMPTY book. ``max_buffer_events`` and ``min_levels`` must be at least 1."""
        if type(symbol) is not str or not symbol:
            raise ValueError("symbol must be a non-empty string")
        if not _is_plain_int(max_buffer_events, 1, MAX_UPDATE_ID):
            raise ValueError("max_buffer_events must be an int of at least 1")
        if not _is_plain_int(min_levels, 1, MAX_LEVELS_PER_SIDE):
            raise ValueError("min_levels must be an int of at least 1")
        self._symbol = symbol
        self._max_buffer_events = max_buffer_events
        self._min_levels = min_levels
        self._state = BookState.EMPTY
        self._buffer: deque[DepthDelta] = deque()
        self._bids = _Side(BookSide.BID)
        self._asks = _Side(BookSide.ASK)
        self._last_update_id: int | None = None
        self._version = 0
        self._counters = BookCounters()
        self._last_anomaly: str | None = None
        self._last_join: BookJoin | None = None
        self._view_version = -1
        self._views: dict[int | None, BookView] = {}

    # --- read side --------------------------------------------------------------------------

    @property
    def symbol(self) -> str:
        """The symbol this book belongs to; an event for another symbol is INVALID."""
        return self._symbol

    @property
    def state(self) -> BookState:
        """The synchronisation state."""
        return self._state

    @property
    def is_usable(self) -> bool:
        """True in SEEDED and SYNCED, the only states that offer a top or a view."""
        return self._state in _USABLE_STATES

    @property
    def last_update_id(self) -> int | None:
        """The final id of the last applied event, or of the snapshot; None when there is none."""
        return self._last_update_id

    @property
    def version(self) -> int:
        """Increases on every change of content and on every reset. Never goes back."""
        return self._version

    @property
    def buffered_events(self) -> int:
        """How many events wait in the buffer."""
        return len(self._buffer)

    @property
    def min_levels(self) -> int:
        """The fewest levels a side may hold before the book is THIN."""
        return self._min_levels

    @property
    def max_buffer_events(self) -> int:
        """The most events the buffer holds before it is discarded and the book desyncs."""
        return self._max_buffer_events

    @property
    def last_anomaly(self) -> str | None:
        """A short ASCII note on the latest anomaly (ids and state names only), or None."""
        return self._last_anomaly

    @property
    def last_join(self) -> BookJoin | None:
        """How the latest snapshot was joined to the events, or None before the first snapshot.

        A record for the displays (``market book``): the book never reads it. ``reset`` clears it.
        """
        return self._last_join

    @property
    def counters(self) -> BookCounters:
        """A COPY of the counters; changing it changes nothing in the book."""
        copy = dataclasses.replace(self._counters)
        copy.unknown_level_removals = self._bids.unknown_removals + self._asks.unknown_removals
        copy.levels_beyond_frontier = (
            self._bids.levels_beyond_frontier + self._asks.levels_beyond_frontier
        )
        return copy

    def top(self) -> BookTopView | None:
        """The touch, or None unless the book is SEEDED or SYNCED."""
        if self._state not in _USABLE_STATES or not self._bids.prices or not self._asks.prices:
            return None
        bid = self._bids.best()
        ask = self._asks.best()
        last_update_id = self._last_update_id
        if last_update_id is None:
            return None
        return BookTopView(
            bid=bid,
            bid_quantity=self._bids.quantities[bid],
            ask=ask,
            ask_quantity=self._asks.quantities[ask],
            last_update_id=last_update_id,
            version=self._version,
        )

    def view(self, levels: int | None = None) -> BookView | None:
        """An immutable view of the best ``levels`` levels per side (None: every known level).

        Returns None unless the book is SEEDED or SYNCED. The view is cached per book version and
        per ``levels``, so repeated reads between two events cost nothing.
        """
        if levels is not None and not _is_plain_int(levels, 1, MAX_LEVELS_PER_SIDE):
            raise ValueError("levels must be None or an int of at least 1")
        last_update_id = self._last_update_id
        if (
            self._state not in _USABLE_STATES
            or last_update_id is None
            or not self._bids.prices
            or not self._asks.prices
        ):
            return None
        if self._view_version != self._version:
            self._views = {}
            self._view_version = self._version
        cached = self._views.get(levels)
        if cached is None:
            cached = self._build_view(levels, last_update_id)
            self._views[levels] = cached
        return cached

    def _build_view(self, levels: int | None, last_update_id: int) -> BookView:
        bids = self._bids.top_levels(levels)
        asks = self._asks.top_levels(levels)
        bid_frontier = _view_frontier(self._bids, levels, bids)
        ask_frontier = _view_frontier(self._asks, levels, asks)
        return BookView(
            symbol=self._symbol,
            version=self._version,
            last_update_id=last_update_id,
            state=self._state,
            bids=bids,
            asks=asks,
            bid_frontier=bid_frontier,
            ask_frontier=ask_frontier,
            known_depth_bps_bid=_distance_bps(bids[0][0], bid_frontier),
            known_depth_bps_ask=_distance_bps(asks[0][0], ask_frontier),
            complete_bid=bid_frontier is None,
            complete_ask=ask_frontier is None,
        )

    # --- state changes ----------------------------------------------------------------------

    def reset(self) -> None:
        """Forget the book and the buffer and go back to EMPTY (the counters are kept)."""
        self._buffer.clear()
        self._clear_book()
        self._state = BookState.EMPTY
        self._last_join = None
        self._counters.resets += 1

    def mark_resync_limited(self) -> None:
        """Withhold the book: the hub's resync policy has used up its hourly allowance.

        The book and the buffer are dropped and the state is RESYNC_LIMITED, where ``buffer``,
        ``load_snapshot`` and ``apply`` refuse their input, until ``reset``.
        """
        self._buffer.clear()
        self._clear_book()
        self._state = BookState.RESYNC_LIMITED
        self._counters.resync_limited += 1
        self._note("resync limited")

    def mark_desync(self, reason: str) -> None:
        """Withdraw a book that the HUB found wrong by a check the book cannot make itself.

        The top cross-check against ``bookTicker``, a REST proof that is ahead of the book and a
        book that ignores every event are such checks (task T12). The book moves to DESYNC, drops
        its buffer, counts the desync and keeps ``reason`` (shortened, printable) as its last
        anomaly; ``top`` and ``view`` offer nothing from then on. Any state may be withdrawn; the
        caller starts again with ``reset``.
        """
        self._desync(reason[:_ANOMALY_CHARS])

    def buffer(self, delta: DepthDelta) -> BookState:
        """Keep one event until the snapshot arrives. Returns the state after the call.

        Valid in EMPTY, BUFFERING and STALE_SNAPSHOT. A full buffer is discarded and the book
        goes to DESYNC (the caller restarts); an invalid event goes to DESYNC as well, because a
        lost event breaks the chain. In any other state the event is refused and counted.
        """
        if self._state not in _BUFFERING_STATES:
            self._counters.refused_calls += 1
            self._note(f"buffer refused in state {self._state.value}")
            return self._state
        fault = self._delta_fault(delta)
        if fault is not None:
            self._counters.invalid_events += 1
            self._desync(fault)
            return self._state
        if len(self._buffer) >= self._max_buffer_events:
            self._counters.buffer_overflows += 1
            self._desync("buffer overflow")
            return self._state
        self._buffer.append(delta)
        self._counters.events_buffered += 1
        self._counters.buffer_high_water = max(self._counters.buffer_high_water, len(self._buffer))
        if self._state is BookState.EMPTY:
            self._state = BookState.BUFFERING
        return self._state

    def load_snapshot(self, snapshot: DepthSnapshot) -> SyncOutcome:
        """Join a REST snapshot to the buffered events (rule 2). Valid in EMPTY, BUFFERING and
        STALE_SNAPSHOT; any other state refuses the snapshot (INVALID, state unchanged).
        """
        if self._state not in _BUFFERING_STATES:
            self._counters.refused_calls += 1
            self._note(f"snapshot refused in state {self._state.value}")
            return SyncOutcome.INVALID
        fault = _snapshot_fault(snapshot)
        if fault is not None:
            self._counters.invalid_snapshots += 1
            self._desync(fault)
            return SyncOutcome.INVALID
        snapshot_id = snapshot.last_update_id
        buffered = len(self._buffer)
        remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]
        dropped = buffered - len(remaining)
        self._counters.events_dropped_old += dropped
        self._buffer = deque(remaining)
        first = remaining[0] if remaining else None
        join = _join_of(snapshot_id, buffered, dropped, first)
        if first is not None and join.rule is None:
            self._counters.stale_snapshots += 1
            self._state = BookState.STALE_SNAPSHOT
            self._note(f"snapshot {snapshot_id} is older than the first buffered event")
            self._last_join = replace(join, outcome=SyncOutcome.NEEDS_NEW_SNAPSHOT)
            return SyncOutcome.NEEDS_NEW_SNAPSHOT
        self._install(snapshot)
        integrity = self._integrity_fault()
        if integrity is not None:
            self._count_integrity(integrity)
            self._desync(f"snapshot is {integrity.value.lower()}")
            self._last_join = replace(join, rule=None, outcome=SyncOutcome.INVALID)
            return SyncOutcome.INVALID
        if first is None:
            self._state = BookState.SEEDED
            self._last_join = replace(join, outcome=SyncOutcome.SEEDED)
            return SyncOutcome.SEEDED
        self._state = BookState.SYNCED
        applied_before = self._counters.events_applied
        outcome = self._replay_buffer()
        replayed = max(0, self._counters.events_applied - applied_before - 1)
        self._last_join = replace(join, replayed=replayed, outcome=outcome)
        return outcome

    def apply(self, delta: DepthDelta) -> ApplyOutcome:
        """Apply one event to a SEEDED or SYNCED book (rules 3 and 4); NOT_SYNCED otherwise."""
        if self._state is BookState.SYNCED:
            return self._apply_chained(delta)
        if self._state is BookState.SEEDED:
            return self._apply_seeded(delta)
        self._counters.events_not_synced += 1
        return ApplyOutcome.NOT_SYNCED

    # --- internals --------------------------------------------------------------------------

    def _note(self, text: str) -> None:
        self._last_anomaly = text

    def _clear_book(self) -> None:
        self._bids.clear()
        self._asks.clear()
        self._last_update_id = None
        self._version += 1

    def _desync(self, reason: str) -> None:
        """Move to DESYNC and drop the buffer; the content is kept for diagnosis, never offered."""
        self._state = BookState.DESYNC
        self._buffer.clear()
        self._counters.desyncs += 1
        self._note(reason)

    def _delta_fault(self, delta: object) -> str | None:
        """Why an event cannot be used by THIS book, or None."""
        if not isinstance(delta, DepthDelta):
            return "not a DepthDelta"
        if delta.symbol != self._symbol:
            return "event for another symbol"
        # An event built around its constructor (``object.__setattr__``) can hold ids that no
        # exchange sends (``U > u``, ``pu >= U``): ask the event itself (hand-off H2-F2).
        malformed = delta.fault()
        if malformed is not None:
            return malformed
        if not (_levels_usable(delta.bids) and _levels_usable(delta.asks)):
            return "event holds an unusable level"
        return None

    def _install(self, snapshot: DepthSnapshot) -> None:
        limit = snapshot.requested_limit
        self._bids.load(snapshot.bids, _snapshot_frontier(snapshot.bids, limit))
        self._asks.load(snapshot.asks, _snapshot_frontier(snapshot.asks, limit))
        self._last_update_id = snapshot.last_update_id
        self._version += 1
        self._counters.snapshots_loaded += 1

    def _integrity_fault(self) -> ApplyOutcome | None:
        """THIN when a side is short, CROSSED when the touch is crossed, else None."""
        if len(self._bids.prices) < self._min_levels or len(self._asks.prices) < self._min_levels:
            return ApplyOutcome.THIN
        if self._bids.best() >= self._asks.best():
            return ApplyOutcome.CROSSED
        return None

    def _count_integrity(self, fault: ApplyOutcome) -> None:
        if fault is ApplyOutcome.THIN:
            self._counters.thin += 1
        else:
            self._counters.crossed += 1

    def _commit(self, delta: DepthDelta) -> ApplyOutcome:
        """Apply a joined or chained event, then check the book (THIN, CROSSED, else APPLIED)."""
        for price, quantity in delta.bids:
            self._bids.set_level(price, quantity)
        for price, quantity in delta.asks:
            self._asks.set_level(price, quantity)
        self._last_update_id = delta.last_id
        self._version += 1
        self._counters.events_applied += 1
        integrity = self._integrity_fault()
        if integrity is None:
            return ApplyOutcome.APPLIED
        self._count_integrity(integrity)
        self._desync(f"book is {integrity.value.lower()} after update id {delta.last_id}")
        return integrity

    def _apply_chained(self, delta: DepthDelta) -> ApplyOutcome:
        """SYNCED: an old event is ignored, a broken chain is a GAP, else the event is applied."""
        fault = self._delta_fault(delta)
        if fault is not None:
            self._counters.invalid_events += 1
            self._desync(fault)
            return ApplyOutcome.INVALID
        last_update_id = self._last_update_id
        if last_update_id is None:
            self._desync("synced book without an update id")
            return ApplyOutcome.INVALID
        if delta.last_id <= last_update_id:
            self._counters.events_ignored_old += 1
            return ApplyOutcome.IGNORED_OLD
        if delta.prev_id != last_update_id:
            self._counters.gaps += 1
            self._desync(f"gap: prev_id {delta.prev_id} but last update id {last_update_id}")
            return ApplyOutcome.GAP
        return self._commit(delta)

    def _apply_seeded(self, delta: DepthDelta) -> ApplyOutcome:
        """SEEDED: the first event with ``u >= L`` must join the snapshot (rule 3)."""
        fault = self._delta_fault(delta)
        if fault is not None:
            self._counters.invalid_events += 1
            self._desync(fault)
            return ApplyOutcome.INVALID
        snapshot_id = self._last_update_id
        if snapshot_id is None:
            self._desync("seeded book without an update id")
            return ApplyOutcome.INVALID
        if delta.last_id < snapshot_id:
            self._counters.events_ignored_old += 1
            return ApplyOutcome.IGNORED_OLD
        rule = join_rule(delta, snapshot_id)
        if rule is None:
            self._counters.gaps += 1
            self._desync(
                f"gap: first event after snapshot {snapshot_id} starts at {delta.first_id}"
            )
            self._note_seeded_join(delta, None, SyncOutcome.GAP)
            return ApplyOutcome.GAP
        outcome = self._commit(delta)
        if outcome is ApplyOutcome.APPLIED:
            self._state = BookState.SYNCED
            self._note_seeded_join(delta, rule, SyncOutcome.SYNCED)
        return outcome

    def _note_seeded_join(
        self, delta: DepthDelta, rule: JoinRule | None, outcome: SyncOutcome
    ) -> None:
        """A SEEDED book met its first event: complete the join record with that event."""
        join = self._last_join
        if join is not None:
            self._last_join = replace(
                join,
                first_id=delta.first_id,
                last_id=delta.last_id,
                prev_id=delta.prev_id,
                rule=rule,
                outcome=outcome,
            )

    def _replay_buffer(self) -> SyncOutcome:
        """Apply the buffered events after a snapshot: the first joins, the rest are chained."""
        first = self._buffer.popleft()
        fault = self._delta_fault(first)
        if fault is not None:
            self._counters.invalid_events += 1
            self._desync(fault)
            return SyncOutcome.INVALID
        outcome = self._commit(first)
        while outcome in (ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD) and self._buffer:
            outcome = self._apply_chained(self._buffer.popleft())
        if outcome in (ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD):
            return SyncOutcome.SYNCED
        return SyncOutcome.GAP if outcome is ApplyOutcome.GAP else SyncOutcome.INVALID


def _snapshot_fault(snapshot: object) -> str | None:
    """Why a snapshot cannot be used, or None (a defensive check; the constructor already ran)."""
    if not isinstance(snapshot, DepthSnapshot):
        return "not a DepthSnapshot"
    malformed = snapshot.fault()
    if malformed is not None:
        return malformed
    if not (_levels_usable(snapshot.bids) and _levels_usable(snapshot.asks)):
        return "snapshot holds an unusable level"
    return None


def _view_frontier(side: _Side, levels: int | None, listed: tuple[Level, ...]) -> Decimal | None:
    """The farthest price up to which a view lists every level of ``side`` (None: all of it)."""
    if levels is not None and len(side.prices) > levels:
        return listed[-1][0]
    return side.frontier


def _distance_bps(touch: Decimal, frontier: Decimal | None) -> float | None:
    """Basis points from ``touch`` to ``frontier`` (None for no frontier)."""
    if frontier is None:
        return None
    with localcontext(_ARITHMETIC):
        distance = abs(touch - frontier) * _BPS_PER_UNIT / touch
    return float(distance)


# ---------------------------------------------------------------------------------------------
# Measures on a view
# ---------------------------------------------------------------------------------------------


def _band_value(bps: object) -> Decimal:
    """``bps`` as a Decimal in ``[0, MAX_BAND_BPS]``; a bool, a float or junk is refused."""
    if isinstance(bps, bool) or not isinstance(bps, int | Decimal):
        raise TypeError("bps must be an int or a Decimal")
    value = Decimal(bps)
    if not value.is_finite() or value < _ZERO or value > MAX_BAND_BPS:
        raise ValueError("bps must be between 0 and 10000")
    return value


def depth_within(view: BookView, side: BookSide, bps: Decimal | int) -> DepthBand:
    """Quantity and notional on ``side`` within ``bps`` basis points of that side's touch.

    The band reaches from the best price on ``side`` to ``bps`` basis points away from it (down for
    bids, up for asks), edges included. ``complete`` is False when the edge lies beyond the
    frontier of the view: the book does not know that far, so the result is a lower bound (LIVE
    2026-10-10: a 1,000-level BTCUSDT snapshot covers about 16 bps below and 14.6 bps above the
    touch, 16.42 and 14.53 in the order book run, so a 25 bps band is censored there). The
    distance is measured from the touch of the side, not from the mid price; the two differ by half
    the spread (MI-F09 says "depth within +/-{5,10,25} bps" without a reference point: Phase 4
    decides touch versus mid and amends MI-F09).
    """
    width = _band_value(bps)
    is_bid = side is BookSide.BID
    levels = view.bids if is_bid else view.asks
    frontier = view.bid_frontier if is_bid else view.ask_frontier
    if not levels:
        return DepthBand(_ZERO, _ZERO, complete=frontier is None)
    touch = levels[0][0]
    with localcontext(_ARITHMETIC):
        offset = touch * width / _BPS_PER_UNIT
        edge = touch - offset if is_bid else touch + offset
        quantity = _ZERO
        notional = _ZERO
        for price, level_quantity in levels:
            beyond_edge = price < edge if is_bid else price > edge
            if beyond_edge:
                break
            quantity += level_quantity
            notional += price * level_quantity
    reaches_frontier = frontier is not None and (edge < frontier if is_bid else edge > frontier)
    return DepthBand(quantity, notional, complete=not reaches_frontier)


def walk_book(view: BookView, side: BookSide, notional: Decimal) -> WalkResult:
    """Walk ``side`` from the touch, consuming levels until ``notional`` is filled.

    To model a BUY walk the ASK side; to model a SELL walk the BID side. The last level is taken
    partly. ``notional`` is price times quantity (see ``DepthBand`` for inverse contracts). The
    result says whether the whole notional fitted into the listed levels (``complete``) and, if
    not, whether that is because the view is censored at its frontier or because the side is empty.
    """
    amount: object = notional
    if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= _ZERO:
        raise ValueError("notional must be a finite positive Decimal")
    is_bid = side is BookSide.BID
    levels = view.bids if is_bid else view.asks
    frontier = view.bid_frontier if is_bid else view.ask_frontier
    remaining = notional
    filled_notional = _ZERO
    filled_quantity = _ZERO
    with localcontext(_ARITHMETIC):
        for price, quantity in levels:
            level_notional = price * quantity
            if level_notional >= remaining:
                filled_quantity += remaining / price
                filled_notional += remaining
                remaining = _ZERO
                break
            filled_quantity += quantity
            filled_notional += level_notional
            remaining -= level_notional
        average = filled_notional / filled_quantity if filled_quantity > _ZERO else None
    complete = remaining == _ZERO
    return WalkResult(
        avg_price=average,
        filled_notional=filled_notional,
        filled_quantity=filled_quantity,
        complete=complete,
        censored=(not complete) and frontier is not None,
    )
