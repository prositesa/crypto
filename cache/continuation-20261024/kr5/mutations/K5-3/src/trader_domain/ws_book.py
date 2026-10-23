"""WebSocket order book synchronisation (L0): each venue's own sequence rules.

"A snapshot replaces the book; every later frame must continue the venue's own sequence; any
inconsistency withdraws the book and asks for a new subscription." This module is that rule for the
Bybit V5 ``orderbook.{depth}.{symbol}`` topics and the OKX ``books``, ``books5`` and ``bbo-tbt``
channels, plus Kraken's full-depth public book feeds (KR5). It keeps one book in memory and answers
every frame with the shared ``BookView`` of ``order_book`` or with a ``Resync``. It does no I/O, reads no
clock, parses no JSON and imports no asyncio: the venue's stream codec (tasks MV7 and MV8) turns a
wire frame into a ``BybitBookFrame``, ``OkxBookFrame`` or ``KrakenBookFrame`` (MV7/MV8/KR6),
and the venue market hub (MV12/KR9)
feeds them in, publishes the views and resubscribes the topic when a ``Resync`` asks for it.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV6 "L0
    WebSocket book sync for Bybit and OKX", section 4.5 E3 "fresh prices", section 10 U-11 and the
    lane D verification MV-07 of 2026-10-23); Kraken plan .cache/kr-design/PLAN.md task KR5
    (full-depth snapshot and per-product seq + 1); the official pages: Bybit
    https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook (quoted in the MV-07
    evidence, accessed 2026-10-23) and the OKX V5 API document saved on 2026-10-15
    (.cache/mv-design/okx-v5/okx-docs-v5-en.txt, "WS / Order book channel", lines 29700-29972).
Filled in: multi-venue task MV6, READ SIDE ONLY. The LIVE facts are the LA-MV1 captures of
    2026-10-15 (.cache/mv-design/fixtures, copied trimmed into tests/unit/domain/data/ws_book).

The rules (each one is a test in tests/unit/domain/test_ws_book.py):

Bybit (``BybitBookSync``; ``u`` is the update id of a frame):

1. A snapshot replaces the book (DOC: "If you receive a new snapshot message, you will have to
   reset your local orderbook"; a level-1 snapshot is pushed again after 3 s without change with
   the SAME ``u``). In SYNCED a snapshot whose ``u`` is BELOW the book's is an inconsistency
   (SNAPSHOT_BEHIND), unless ``u`` is 1: DOC "Occasionally, you'll receive "u"=1, which is a
   snapshot data due to the restart of the service", so a ``u`` = 1 snapshot is a reset and
   replaces the book.
2. A delta applies by ``u``: it must be exactly the last ``u`` plus 1. A delta with ``u`` = 1 is the
   venue's restart (VENUE_RESET: the book is dropped and RESET_PENDING waits for the snapshot of a
   new subscription); any other ``u`` at or below the last is NOT_INCREASING and a ``u`` that skips
   is a SEQUENCE_GAP. U-11: the document never says that ``u`` grows by exactly 1 (MV-07: STILL
   UNVERIFIED); LIVE 2026-10-15 it did on all 2102 deltas of ``orderbook.50.BTCUSDT`` and on all
   1371 snapshots of ``orderbook.1.BTCUSDT``. Until that is proven, any inconsistency resyncs.
3. Quantities are absolute; quantity 0 deletes the level (DOC).

OKX (``OkxBookSync``; ``seqId`` and ``prevSeqId`` of a frame):

1. ``books`` is INCREMENTAL: a snapshot (``action`` snapshot, ``prevSeqId`` -1) replaces the book;
   every update needs ``prevSeqId`` equal to the last ``seqId`` (DOC L29955: "The prevSeqId in the
   new message matches with seqId of the previous message"), else a SEQUENCE_GAP.
2. An update with ``seqId`` below its ``prevSeqId`` is the venue's sequence reset after maintenance
   (DOC L29960). The document says later messages chain again from it but says nothing of the book
   across the maintenance, and no reset has been seen LIVE, so the conservative branch is taken
   (plan law 13): VENUE_RESET, the book is dropped and RESET_PENDING waits for a new snapshot. A
   resubscription costs one of the 480 subscribe operations an hour of an OKX connection.
3. An update with empty ``asks`` and ``bids`` and ``seqId`` equal to ``prevSeqId`` is the heartbeat
   that OKX sends after about 60 s without a change (DOC L29959): it proves the book is still
   continuous and refreshes ``last_confirmed_ms`` without changing the book.
4. ``checksum`` is ignored: it is fixed to 0 and deprecated (DOC L29929: "its value is fixed to 0
   and must no longer be used for integrity verification"; LIVE 0 on all 522 frames), so an
   ``OkxBookFrame`` does not carry it.
5. ``books5`` and ``bbo-tbt`` carry no ``action`` and no ``prevSeqId``: every push is a complete
   snapshot of 5 levels or of 1 (DOC; LIVE 430 and 977 frames), so every frame replaces the book.

Both venues:

* The book is a WINDOW of ``depth`` levels per side that the venue maintains: a level that leaves
  the window is deleted by the venue and a level that enters it is inserted (LIVE 2026-10-15: the
  50-level Bybit book held exactly 50 levels per side after each of 2102 deltas, the 400-level OKX
  book exactly 400 after each of 521 updates, and no delete named an unknown price). A side that
  holds ``depth`` levels is cut at its worst price (the frontier of the view); a side that holds
  fewer is the venue's whole side.
* After each frame the book must still be a window: a delete of a price the book does not hold
  (UNKNOWN_LEVEL), a side with more than ``depth`` levels (OVER_DEPTH), an empty side (EMPTY_SIDE)
  and a best bid at or above the best ask (CROSSED; never LIVE) are inconsistencies. OKX notes
  that a book may cross during the pre-open period (DOC L29705); the program subscribes depth only
  for armed or held instruments that trade (plan MV8 admits state live only), and a crossed book is
  never offered as a view.
* Every inconsistency drops the book, moves to GAP (or to RESET_PENDING for a venue reset) and
  returns ``Resync(resubscribe=True)``: the caller resubscribes the topic, and the venue answers a
  new subscription with a snapshot. Until that snapshot arrives, a frame that is not a snapshot is
  dropped and answered with ``Resync(AWAITING_SNAPSHOT, resubscribe=False)``; the caller's own
  deadline decides when to try again. A frame of another stream (symbol, depth or channel) and a
  malformed frame are inconsistencies as well (a lost frame of this stream may be behind them).
* One exception to the resubscription: a snapshot that is itself not a window (EMPTY_SIDE or
  CROSSED of the venue's own book) drops the book with ``resubscribe=False``. A new subscription
  would only bring that book again, and a snapshot-only stream (OKX ``books5`` and ``bbo-tbt``,
  Bybit depth 1) sends the next snapshot anyway; asking on every push of a lasting state (the OKX
  pre-open, a side the venue has emptied) would spend the 480 subscribe operations an hour of an
  OKX connection (DOC L1900) within minutes. The next sound snapshot, or the caller's deadline on
  an incremental stream, restores the book.
* ``last_confirmed_ms`` is the venue time (``ts``) of the last frame whose continuity was proven: a
  snapshot that was installed, a delta that chained, an OKX heartbeat. Routing freshness reads it
  (plan 4.5 E3: depth no older than ``data.max_age_ms.partial_depth``). A quiet Bybit book of depth
  50 or more sends nothing (only level 1 is pushed again), so its age grows while it is still right.

Every frame and every resync is counted; nothing is hidden. A market anomaly never raises. A
malformed frame is refused when it is constructed (``ValueError``) and, as a second line of defence,
when a sync receives one that was built around the constructor (INVALID_FRAME).
"""

import bisect
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.exchange_models import DECIMAL_MAX_EXPONENT, SYMBOL_MAX_LENGTH
from trader_domain.order_book import (
    DEFAULT_PRECISION,
    MAX_LEVELS_PER_SIDE,
    MAX_UPDATE_ID,
    BookSide,
    BookState,
    BookView,
    Level,
)

# ---------------------------------------------------------------------------------------------
# Venue facts
# ---------------------------------------------------------------------------------------------

BYBIT_BOOK_DEPTHS: Final = frozenset({1, 25, 50, 100, 200, 1000})
"""DOC v5/websocket/public/orderbook (FV research, .cache/fv-design/research/bybit.md): linear,
inverse and spot depths 1, 50, 200 and 1000; option depths 25 and 100."""

BYBIT_RESTART_UPDATE_ID: Final = 1
"""DOC: ``u`` = 1 is snapshot data sent after a restart of the service (MV-07 evidence)."""

OKX_SNAPSHOT_PREV_SEQ_ID: Final = -1
"""DOC L29955: "in snapshot messages ... the prevSeqId is always -1"."""

_PAIR_LENGTH: Final = 2
_BPS_PER_UNIT: Final = Decimal(10_000)
_ZERO: Final = Decimal(0)
_ARITHMETIC: Final = Context(prec=DEFAULT_PRECISION, rounding=ROUND_HALF_EVEN)


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class BookSyncState(StrEnum):
    """Where a venue book is. Only SYNCED offers a view."""

    SYNCED = "SYNCED"
    """A book whose continuity is proven up to ``last_confirmed_ms``."""
    RESET_PENDING = "RESET_PENDING"
    """No book: waiting for the first snapshot, after ``reset`` or after a venue reset."""
    GAP = "GAP"
    """No book: an inconsistency was found; waiting for the snapshot of a new subscription."""


class ResyncReason(StrEnum):
    """Why a frame did not give a view. Every reason asks to resubscribe except AWAITING_SNAPSHOT
    and an EMPTY_SIDE or CROSSED found in a snapshot itself (see ``Resync``)."""

    AWAITING_SNAPSHOT = "AWAITING_SNAPSHOT"
    """No book yet: a frame that is not a snapshot was dropped (the caller resubscribes already)."""
    SEQUENCE_GAP = "SEQUENCE_GAP"
    """Bybit ``u`` skipped; OKX ``prevSeqId`` is not the last ``seqId``."""
    NOT_INCREASING = "NOT_INCREASING"
    """A Bybit delta whose ``u`` is not above the last ``u`` (a repeat or an old frame)."""
    SNAPSHOT_BEHIND = "SNAPSHOT_BEHIND"
    """A Bybit snapshot whose ``u`` is below the book's and is not the restart value 1."""
    VENUE_RESET = "VENUE_RESET"
    """The venue restarted its sequence: a Bybit delta with ``u`` 1, an OKX ``seqId`` below
    ``prevSeqId``. The state is RESET_PENDING."""
    UNKNOWN_LEVEL = "UNKNOWN_LEVEL"
    """A delete named a price that the book does not hold."""
    OVER_DEPTH = "OVER_DEPTH"
    """A side holds more levels than the depth of the stream."""
    EMPTY_SIDE = "EMPTY_SIDE"
    """A side holds no level."""
    CROSSED = "CROSSED"
    """The best bid is at or above the best ask."""
    WRONG_STREAM = "WRONG_STREAM"
    """The frame belongs to another symbol, depth or channel."""
    INVALID_FRAME = "INVALID_FRAME"
    """The frame is malformed (it was built around its constructor) or not a frame of this venue."""


class BybitFrameKind(StrEnum):
    """The ``type`` of a Bybit order book frame."""

    SNAPSHOT = "snapshot"
    DELTA = "delta"


class KrakenFrameKind(StrEnum):
    """The two public Kraken book feeds (KR5); a delta carries one absolute level."""

    SNAPSHOT = "book_snapshot"
    DELTA = "book"


class OkxBookChannel(StrEnum):
    """The OKX public order book channels this module synchronises (DOC "WS / Order book channel").

    ``books-l2-tbt`` and ``books50-l2-tbt`` (VIP4 and above only, error 64003 otherwise),
    ``books-elp`` (deprecated) and ``books-rpi`` (another level format) are not offered.
    """

    BOOKS = "books"
    BOOKS5 = "books5"
    BBO_TBT = "bbo-tbt"


class OkxBookAction(StrEnum):
    """The ``action`` of a frame of an incremental OKX channel."""

    SNAPSHOT = "snapshot"
    UPDATE = "update"


OKX_CHANNEL_DEPTH: Final[Mapping[OkxBookChannel, int]] = MappingProxyType(
    {OkxBookChannel.BOOKS: 400, OkxBookChannel.BOOKS5: 5, OkxBookChannel.BBO_TBT: 1}
)
"""Levels per side of each channel (DOC: books 400, books5 5, bbo-tbt 1)."""

OKX_INCREMENTAL_CHANNELS: Final = frozenset({OkxBookChannel.BOOKS})
"""Channels with a snapshot and then updates chained by ``prevSeqId``; the others push only
complete snapshots and carry no ``action`` and no ``prevSeqId``."""


# ---------------------------------------------------------------------------------------------
# Input frames
# ---------------------------------------------------------------------------------------------


def _is_plain_int(value: object, minimum: int, maximum: int) -> bool:
    """Exactly an int (a bool is refused) within ``[minimum, maximum]``."""
    return type(value) is int and minimum <= value <= maximum


def _symbol_fault(symbol: object, name: str) -> str | None:
    """Why ``symbol`` is not a venue symbol (Bybit ``s``, OKX ``instId``), or None."""
    if (
        type(symbol) is not str
        or not symbol
        or len(symbol) > SYMBOL_MAX_LENGTH
        or any(not char.isprintable() or char.isspace() for char in symbol)
    ):
        return f"{name} is not a valid venue symbol"
    return None


def _level_fault(level: object, *, positive: bool) -> str | None:
    """Why a ``(price, quantity)`` pair is refused, or None."""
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
    if quantity < _ZERO or (positive and quantity == _ZERO):
        return "quantity must be positive" if positive else "quantity must not be negative"
    if max(abs(price.adjusted()), abs(quantity.adjusted())) > DECIMAL_MAX_EXPONENT:
        return "price or quantity is out of range"
    return None


def _side_fault(levels: object, name: str, order: BookSide | None, limit: int) -> str | None:
    """Why the levels of one side of a frame are refused, or None.

    ``order`` is None for a delta or an update: unique prices in any order, quantity 0 deletes. For
    a snapshot it is the side: prices strictly ordered best first, every quantity positive, at most
    ``limit`` levels (the depth of the stream).
    """
    if type(levels) is not tuple:
        return f"{name} must be a tuple of levels"
    if len(levels) > limit:
        return f"{name} holds more than {limit} levels"
    seen: set[Decimal] = set()
    previous: Decimal | None = None
    for level in levels:
        fault = _level_fault(level, positive=order is not None)
        if fault is not None:
            return f"{name}: {fault}"
        price = level[0]
        if price in seen:
            return f"{name}: a price appears twice in one frame"
        seen.add(price)
        if previous is not None and (
            (order is BookSide.BID and price >= previous)
            or (order is BookSide.ASK and price <= previous)
        ):
            return f"{name}: prices must be strictly ordered, best first"
        previous = price
    return None


def _sides_fault(bids: object, asks: object, *, snapshot: bool, depth: int) -> str | None:
    """Why the two sides of a frame are refused, or None."""
    limit = depth if snapshot else MAX_LEVELS_PER_SIDE
    return _side_fault(bids, "bids", BookSide.BID if snapshot else None, limit) or (
        _side_fault(asks, "asks", BookSide.ASK if snapshot else None, limit)
    )


def _time_fault(ts_ms: object) -> str | None:
    """Why a frame time is refused, or None."""
    if not _is_plain_int(ts_ms, 0, MAX_UPDATE_ID):
        return "ts_ms must be a non-negative int"
    return None


@dataclass(frozen=True, slots=True)
class BybitBookFrame:
    """One frame of the Bybit topic ``orderbook.{depth}.{symbol}``, validated on construction.

    ``kind`` is the frame ``type``, ``update_id`` is ``data.u`` and ``ts_ms`` is the top-level
    ``ts`` (the time the venue generated the data). ``depth`` and ``symbol`` come from the topic
    and ``data.s``. A snapshot lists each price once, best first, with a positive quantity and at
    most ``depth`` levels; a delta lists unique prices with absolute quantities (0 deletes).
    ``seq`` and ``cts`` of the wire are not used by the rules and are not carried. Refused with a
    ValueError: a symbol that is not printable text, a depth Bybit does not offer, ids or times
    that are not plain ints in range, and levels that break the rules above.
    """

    symbol: str
    depth: int
    kind: BybitFrameKind
    update_id: int
    ts_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    def __post_init__(self) -> None:
        """Refuse a frame that Bybit would not send."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    def fault(self) -> str | None:
        """The reason this frame is malformed, or None. Short, ASCII, no payload text."""
        kind: object = self.kind
        if not isinstance(kind, BybitFrameKind):
            return "kind must be a BybitFrameKind"
        if not (type(self.depth) is int and self.depth in BYBIT_BOOK_DEPTHS):
            return "depth is not a Bybit order book depth"
        if not _is_plain_int(self.update_id, 0, MAX_UPDATE_ID):
            return f"update_id must be an int from 0 to {MAX_UPDATE_ID}"
        return (
            _symbol_fault(self.symbol, "symbol")
            or _time_fault(self.ts_ms)
            or _sides_fault(
                self.bids, self.asks, snapshot=kind is BybitFrameKind.SNAPSHOT, depth=self.depth
            )
        )


@dataclass(frozen=True, slots=True)
class OkxBookFrame:
    """One push of an OKX order book channel for one ``instId``, validated on construction.

    ``seq_id`` and ``prev_seq_id`` are ``seqId`` and ``prevSeqId``; ``ts_ms`` is the ``ts`` of the
    data (the time the book was generated). An incremental channel (``books``) carries an
    ``action``: a snapshot has ``prev_seq_id`` -1, an update a ``prev_seq_id`` of 0 or more. A
    snapshot channel (``books5``, ``bbo-tbt``) carries neither (both None) and every push is a
    snapshot. A snapshot lists each price once, best first, with a positive quantity and at most the
    channel's depth; an update lists unique prices with absolute quantities (0 deletes). Of a wire
    level ``[price, size, "0", orderCount]`` only price and size are kept (the third field is
    deprecated and always "0"). ``checksum`` is deprecated, fixed to 0 and not carried.
    """

    channel: OkxBookChannel
    inst_id: str
    action: OkxBookAction | None
    seq_id: int
    prev_seq_id: int | None
    ts_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    def __post_init__(self) -> None:
        """Refuse a frame that OKX would not send."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    @property
    def is_snapshot(self) -> bool:
        """True for a snapshot: an incremental channel's snapshot or any snapshot channel push."""
        return self.action is not OkxBookAction.UPDATE

    def fault(self) -> str | None:
        """The reason this frame is malformed, or None. Short, ASCII, no payload text."""
        channel: object = self.channel
        if not isinstance(channel, OkxBookChannel):
            return "channel must be an OkxBookChannel"
        if not _is_plain_int(self.seq_id, 0, MAX_UPDATE_ID):
            return f"seq_id must be an int from 0 to {MAX_UPDATE_ID}"
        return (
            self._sequence_fault(channel)
            or _symbol_fault(self.inst_id, "inst_id")
            or _time_fault(self.ts_ms)
            or _sides_fault(
                self.bids, self.asks, snapshot=self.is_snapshot, depth=OKX_CHANNEL_DEPTH[channel]
            )
        )

    def _sequence_fault(self, channel: OkxBookChannel) -> str | None:
        """Why ``action`` and ``prev_seq_id`` do not fit the channel, or None."""
        action: object = self.action
        previous: object = self.prev_seq_id
        if channel not in OKX_INCREMENTAL_CHANNELS:
            valid = action is None and previous is None
            fault = "a snapshot channel carries no action and no prev_seq_id"
        elif action is OkxBookAction.SNAPSHOT:
            valid = type(previous) is int and previous == OKX_SNAPSHOT_PREV_SEQ_ID
            fault = "a snapshot must have prev_seq_id -1"
        elif action is OkxBookAction.UPDATE:
            valid = _is_plain_int(previous, 0, MAX_UPDATE_ID)
            fault = f"an update needs a prev_seq_id from 0 to {MAX_UPDATE_ID}"
        else:
            valid = False
            fault = "an incremental channel needs an action"
        return None if valid else fault


# ---------------------------------------------------------------------------------------------
# Kraken public full-depth frames (KR5)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KrakenBookFrame:
    """One parsed Kraken book message, with exact levels and the venue's millisecond time.

    A snapshot is the full book, best first on each side. A delta holds exactly one level:
    buy becomes bids, sell becomes asks, and quantity zero deletes it. The codec, not L0,
    parses JSON and maps the wire side. The common 5,000-level bound is a refusal bound;
    an oversized full book is never silently truncated and reported as complete.
    """

    product_id: str
    kind: KrakenFrameKind
    seq: int
    ts_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    def __post_init__(self) -> None:
        """Refuse malformed frames before they can enter a synchroniser."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    def fault(self) -> str | None:
        """Short fixed reason, including defence against constructor-bypassed frames."""
        kind: object = self.kind
        if not isinstance(kind, KrakenFrameKind):
            return "kind must be a KrakenFrameKind"
        if not _is_plain_int(self.seq, 0, MAX_UPDATE_ID):
            return "seq must be a non-negative bounded int"
        fault = (
            _symbol_fault(self.product_id, "product_id")
            or _time_fault(self.ts_ms)
            or _sides_fault(
                self.bids,
                self.asks,
                snapshot=self.kind is KrakenFrameKind.SNAPSHOT,
                depth=MAX_LEVELS_PER_SIDE,
            )
        )
        if fault is not None:
            return fault
        if self.kind is KrakenFrameKind.DELTA and len(self.bids) + len(self.asks) != 1:
            return "a Kraken delta must contain exactly one level"
        return None


# ---------------------------------------------------------------------------------------------
# Output records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Resync:
    """The answer to a frame that did not give a view.

    ``resubscribe`` is True when THIS frame found the inconsistency: the book was dropped and the
    caller must resubscribe the topic to get a new snapshot. It is False for AWAITING_SNAPSHOT (the
    sync had no book already and is waiting for that snapshot) and for a snapshot that is itself
    not a window (EMPTY_SIDE or CROSSED): the book was dropped, but the venue would answer a
    resubscription with the same book, so the next snapshot of the stream or the caller's own
    deadline decides. ``state`` is the state after the frame; ``detail`` is a short ASCII note
    (ids and names, no payload text).
    """

    reason: ResyncReason
    state: BookSyncState
    resubscribe: bool
    detail: str


@dataclass(frozen=True, slots=True)
class BookSyncCounters:
    """What a sync has handled, as plain counts (a copy).

    ``snapshots`` installed, ``deltas`` chained (Bybit deltas, OKX updates with levels),
    ``heartbeats`` (OKX updates without levels that proved continuity), ``resets`` (calls of
    ``reset``) and ``resyncs``: every ``Resync`` returned, per reason (every reason is present).
    """

    snapshots: int
    deltas: int
    heartbeats: int
    resets: int
    resyncs: Mapping[ResyncReason, int]


# ---------------------------------------------------------------------------------------------
# The window of one book
# ---------------------------------------------------------------------------------------------


class _Side:
    """The levels of one side: a price to quantity map and an ascending list of the prices.

    The best bid is the LAST price of the list, the best ask the FIRST, so the touch is O(1) and a
    level is located with a binary search, never a scan of the map.
    """

    __slots__ = ("_is_bid", "prices", "quantities")

    def __init__(self, *, is_bid: bool) -> None:
        self._is_bid = is_bid
        self.prices: list[Decimal] = []
        self.quantities: dict[Decimal, Decimal] = {}

    def clear(self) -> None:
        """Forget every level."""
        self.prices = []
        self.quantities = {}

    def load(self, levels: tuple[Level, ...]) -> None:
        """Replace the content with the levels of a validated snapshot side (best first)."""
        self.quantities = dict(levels)
        ordered = [price for price, _ in levels]
        if self._is_bid:
            ordered.reverse()
        self.prices = ordered

    def set_level(self, price: Decimal, quantity: Decimal) -> bool:
        """Apply one absolute quantity; False when a delete names a price the side does not hold."""
        if quantity == _ZERO:
            if price not in self.quantities:
                return False
            del self.quantities[price]
            del self.prices[bisect.bisect_left(self.prices, price)]
            return True
        if price not in self.quantities:
            bisect.insort(self.prices, price)
        self.quantities[price] = quantity
        return True

    def best(self) -> Decimal:
        """The touch price. The side must not be empty."""
        return self.prices[-1] if self._is_bid else self.prices[0]

    def top_levels(self, count: int) -> tuple[Level, ...]:
        """The best ``count`` levels, best first."""
        prices = self.prices
        chosen = reversed(prices[-count:]) if self._is_bid else iter(prices[:count])
        quantities = self.quantities
        return tuple((price, quantities[price]) for price in chosen)


def _distance_bps(touch: Decimal, frontier: Decimal | None) -> float | None:
    """Basis points from ``touch`` to ``frontier`` (None for none), as in ``order_book``."""
    if frontier is None:
        return None
    with localcontext(_ARITHMETIC):
        distance = abs(touch - frontier) * _BPS_PER_UNIT / touch
    return float(distance)


class _Window:
    """The book of one stream: both sides, the last id and a version that never goes back."""

    __slots__ = (
        "_asks",
        "_bids",
        "_depth",
        "_full_depth",
        "_symbol",
        "_views",
        "last_id",
        "version",
    )

    def __init__(self, symbol: str, depth: int, *, full_depth: bool = False) -> None:
        self._symbol = symbol
        self._depth = depth
        self._full_depth = full_depth
        self._bids = _Side(is_bid=True)
        self._asks = _Side(is_bid=False)
        self.last_id = -1
        self.version = 0
        self._views: dict[int | None, BookView] = {}

    def clear(self) -> None:
        """Forget the book (a new version)."""
        self._bids.clear()
        self._asks.clear()
        self.last_id = -1
        self._bump()

    def install(self, bids: tuple[Level, ...], asks: tuple[Level, ...], last_id: int) -> None:
        """Replace the book with a validated snapshot."""
        self._bids.load(bids)
        self._asks.load(asks)
        self.last_id = last_id
        self._bump()

    def update(self, bids: tuple[Level, ...], asks: tuple[Level, ...], last_id: int) -> bool:
        """Apply a chained frame; False when a delete names a price the book does not hold."""
        known = all(self._bids.set_level(price, quantity) for price, quantity in bids) and all(
            self._asks.set_level(price, quantity) for price, quantity in asks
        )
        self.last_id = last_id
        self._bump()
        return known

    def fault(self) -> ResyncReason | None:
        """OVER_DEPTH, EMPTY_SIDE or CROSSED when the book is no longer a window, else None."""
        bids, asks = self._bids.prices, self._asks.prices
        if len(bids) > self._depth or len(asks) > self._depth:
            return ResyncReason.OVER_DEPTH
        if not bids or not asks:
            return ResyncReason.EMPTY_SIDE
        if self._bids.best() >= self._asks.best():
            return ResyncReason.CROSSED
        return None

    def view(self, levels: int | None) -> BookView:
        """The view of the best ``levels`` levels per side (None: the whole window), cached."""
        cached = self._views.get(levels)
        if cached is None:
            bids, bid_frontier = self._listed(self._bids, levels)
            asks, ask_frontier = self._listed(self._asks, levels)
            cached = BookView(
                symbol=self._symbol,
                version=self.version,
                last_update_id=self.last_id,
                state=BookState.SYNCED,
                bids=bids,
                asks=asks,
                bid_frontier=bid_frontier,
                ask_frontier=ask_frontier,
                known_depth_bps_bid=_distance_bps(bids[0][0], bid_frontier),
                known_depth_bps_ask=_distance_bps(asks[0][0], ask_frontier),
                complete_bid=bid_frontier is None,
                complete_ask=ask_frontier is None,
            )
            self._views[levels] = cached
        return cached

    def _listed(self, side: _Side, levels: int | None) -> tuple[tuple[Level, ...], Decimal | None]:
        """The listed levels of ``side`` and the frontier up to which they are complete.

        A full window (``depth`` levels) may have more levels beyond it at the venue, and a view
        cut below what the side holds has more beyond it here: either way the frontier is the last
        listed price. A side that holds fewer than ``depth`` levels is the venue's whole side.
        """
        held = len(side.prices)
        count = held if levels is None else min(levels, held)
        listed = side.top_levels(count)
        if (held >= self._depth and not self._full_depth) or count < held:
            return listed, listed[-1][0]
        return listed, None

    def _bump(self) -> None:
        self.version += 1
        self._views = {}


# ---------------------------------------------------------------------------------------------
# The synchronisers
# ---------------------------------------------------------------------------------------------


class _BookSync:
    """What both venues share: the state, the window, the counters and the resync answer."""

    def __init__(self, symbol: str, depth: int, *, full_depth: bool = False) -> None:
        fault = _symbol_fault(symbol, "symbol")
        if fault is not None:
            raise ValueError(fault)
        self._symbol = symbol
        self._depth = depth
        self._window = _Window(symbol, depth, full_depth=full_depth)
        self._state = BookSyncState.RESET_PENDING
        self._last_confirmed_ms: int | None = None
        self._last_resync: Resync | None = None
        self._snapshots = 0
        self._deltas = 0
        self._heartbeats = 0
        self._resets = 0
        self._resyncs = dict.fromkeys(ResyncReason, 0)

    # --- read side --------------------------------------------------------------------------

    @property
    def symbol(self) -> str:
        """The venue symbol of this book (a Bybit ``s``, an OKX ``instId``)."""
        return self._symbol

    @property
    def depth(self) -> int:
        """Levels per side of the stream."""
        return self._depth

    @property
    def state(self) -> BookSyncState:
        """The synchronisation state."""
        return self._state

    @property
    def last_update_id(self) -> int | None:
        """The id of the last frame in the book (Bybit ``u``, OKX ``seqId``); None unless SYNCED."""
        return self._window.last_id if self._state is BookSyncState.SYNCED else None

    @property
    def last_confirmed_ms(self) -> int | None:
        """The venue time of the last frame whose continuity was proven; None before the first.

        It is kept after the book is dropped: it says when the book was last known right.
        """
        return self._last_confirmed_ms

    @property
    def version(self) -> int:
        """Increases on every change of the book and every drop. Never goes back."""
        return self._window.version

    @property
    def last_resync(self) -> Resync | None:
        """The latest ``Resync`` returned, or None. A record for the displays."""
        return self._last_resync

    @property
    def counters(self) -> BookSyncCounters:
        """A copy of the counts."""
        return BookSyncCounters(
            snapshots=self._snapshots,
            deltas=self._deltas,
            heartbeats=self._heartbeats,
            resets=self._resets,
            resyncs=MappingProxyType(dict(self._resyncs)),
        )

    def view(self, levels: int | None = None) -> BookView | None:
        """The view of the best ``levels`` levels per side (None: all), or None unless SYNCED."""
        if levels is not None and not _is_plain_int(levels, 1, MAX_LEVELS_PER_SIDE):
            raise ValueError("levels must be None or an int of at least 1")
        if self._state is not BookSyncState.SYNCED:
            return None
        return self._window.view(levels)

    # --- state changes ----------------------------------------------------------------------

    def reset(self) -> None:
        """Drop the book and wait for a snapshot (RESET_PENDING), for example after the hub lost
        the connection or resubscribed the topic on its own. ``last_confirmed_ms`` is kept."""
        self._window.clear()
        self._state = BookSyncState.RESET_PENDING
        self._resets += 1

    # --- internals --------------------------------------------------------------------------

    def _resync(self, reason: ResyncReason, detail: str, *, in_snapshot: bool = False) -> Resync:
        """Answer a frame that gave no view; any reason but AWAITING_SNAPSHOT drops the book.

        ``in_snapshot``: the fault is the content of a snapshot itself, which a new subscription
        would only send again, so no resubscription is asked (module rule "One exception").
        """
        if reason is not ResyncReason.AWAITING_SNAPSHOT:
            self._window.clear()
            self._state = (
                BookSyncState.RESET_PENDING
                if reason is ResyncReason.VENUE_RESET
                else BookSyncState.GAP
            )
        answer = Resync(
            reason=reason,
            state=self._state,
            resubscribe=reason is not ResyncReason.AWAITING_SNAPSHOT and not in_snapshot,
            detail=detail,
        )
        self._resyncs[reason] += 1
        self._last_resync = answer
        return answer

    def _confirm(self, ts_ms: int, *, snapshot: bool) -> BookView | Resync:
        """Check the window after a frame; a sound window is SYNCED and confirmed at ``ts_ms``."""
        fault = self._window.fault()
        if fault is not None:
            where = "snapshot" if snapshot else "book"
            return self._resync(
                fault,
                f"{where} {fault.value.lower()} at id {self._window.last_id}",
                in_snapshot=snapshot,
            )
        self._state = BookSyncState.SYNCED
        self._last_confirmed_ms = ts_ms
        return self._window.view(None)

    def _install(
        self, bids: tuple[Level, ...], asks: tuple[Level, ...], last_id: int, ts_ms: int
    ) -> BookView | Resync:
        self._window.install(bids, asks, last_id)
        self._snapshots += 1
        return self._confirm(ts_ms, snapshot=True)

    def _chain(
        self, bids: tuple[Level, ...], asks: tuple[Level, ...], last_id: int, ts_ms: int
    ) -> BookView | Resync:
        if not self._window.update(bids, asks, last_id):
            return self._resync(
                ResyncReason.UNKNOWN_LEVEL, f"delete of an unknown level at {last_id}"
            )
        self._deltas += 1
        return self._confirm(ts_ms, snapshot=False)


class BybitBookSync(_BookSync):
    """One Bybit order book topic ``orderbook.{depth}.{symbol}`` and its update id rules.

    Feed every frame of the topic to ``apply`` in arrival order. A ``BookView`` means the book is
    SYNCED; a ``Resync`` with ``resubscribe`` means: subscribe the topic again (the venue answers
    with a snapshot). After a reconnect the caller calls ``reset``: the first frame of the new
    subscription is a snapshot, which a sync without a book installs whatever its ``u``.
    """

    def __init__(self, symbol: str, depth: int) -> None:
        """Create a sync in RESET_PENDING. ``depth`` must be a Bybit order book depth."""
        if not (type(depth) is int and depth in BYBIT_BOOK_DEPTHS):
            raise ValueError("depth is not a Bybit order book depth")
        super().__init__(symbol, depth)

    def apply(self, frame: BybitBookFrame) -> BookView | Resync:
        """Apply one frame (module rules Bybit 1-3); the view, or why there is none."""
        refusal = self._refusal(frame)
        if refusal is not None:
            return refusal
        if frame.kind is BybitFrameKind.SNAPSHOT:
            return self._snapshot(frame)
        if self._state is not BookSyncState.SYNCED:
            return self._resync(
                ResyncReason.AWAITING_SNAPSHOT, f"delta u {frame.update_id} without a book"
            )
        return self._delta(frame)

    def _refusal(self, frame: object) -> Resync | None:
        if not isinstance(frame, BybitBookFrame):
            return self._resync(ResyncReason.INVALID_FRAME, "not a BybitBookFrame")
        fault = frame.fault()
        if fault is not None:
            return self._resync(ResyncReason.INVALID_FRAME, fault)
        if frame.symbol != self._symbol or frame.depth != self._depth:
            return self._resync(ResyncReason.WRONG_STREAM, "frame of another symbol or depth")
        return None

    def _snapshot(self, frame: BybitBookFrame) -> BookView | Resync:
        update_id, last_id = frame.update_id, self._window.last_id
        if (
            self._state is BookSyncState.SYNCED
            and update_id < last_id
            and update_id != BYBIT_RESTART_UPDATE_ID
        ):
            return self._resync(
                ResyncReason.SNAPSHOT_BEHIND, f"snapshot u {update_id} behind u {last_id}"
            )
        return self._install(frame.bids, frame.asks, update_id, frame.ts_ms)

    def _delta(self, frame: BybitBookFrame) -> BookView | Resync:
        update_id, last_id = frame.update_id, self._window.last_id
        if update_id == BYBIT_RESTART_UPDATE_ID:
            return self._resync(ResyncReason.VENUE_RESET, "delta u 1: the service restarted")
        if update_id <= last_id:
            return self._resync(ResyncReason.NOT_INCREASING, f"u {update_id} after u {last_id}")
        if update_id != last_id + 1:
            return self._resync(ResyncReason.SEQUENCE_GAP, f"u {update_id} after u {last_id}")
        return self._chain(frame.bids, frame.asks, update_id, frame.ts_ms)


class OkxBookSync(_BookSync):
    """One OKX order book channel of one ``instId`` and its ``seqId`` rules.

    Feed every push of the channel to ``apply`` in arrival order. A ``BookView`` means the book is
    SYNCED; a ``Resync`` with ``resubscribe`` means: subscribe the channel again (the venue answers
    with a snapshot). ``books5`` and ``bbo-tbt`` replace the book on every push.
    """

    def __init__(self, inst_id: str, channel: OkxBookChannel) -> None:
        """Create a sync in RESET_PENDING for ``inst_id`` on ``channel``."""
        if not isinstance(channel, OkxBookChannel):
            raise TypeError("channel must be an OkxBookChannel")
        super().__init__(inst_id, OKX_CHANNEL_DEPTH[channel])
        self._channel = channel

    @property
    def channel(self) -> OkxBookChannel:
        """The channel of this book."""
        return self._channel

    def apply(self, frame: OkxBookFrame) -> BookView | Resync:
        """Apply one push (module rules OKX 1-5); the view, or why there is none."""
        refusal = self._refusal(frame)
        if refusal is not None:
            return refusal
        if frame.is_snapshot:
            return self._install(frame.bids, frame.asks, frame.seq_id, frame.ts_ms)
        if self._state is not BookSyncState.SYNCED:
            return self._resync(
                ResyncReason.AWAITING_SNAPSHOT, f"update seqId {frame.seq_id} without a book"
            )
        return self._update(frame)

    def _refusal(self, frame: object) -> Resync | None:
        if not isinstance(frame, OkxBookFrame):
            return self._resync(ResyncReason.INVALID_FRAME, "not an OkxBookFrame")
        fault = frame.fault()
        if fault is not None:
            return self._resync(ResyncReason.INVALID_FRAME, fault)
        if frame.inst_id != self._symbol or frame.channel is not self._channel:
            return self._resync(ResyncReason.WRONG_STREAM, "frame of another instId or channel")
        return None

    def _update(self, frame: OkxBookFrame) -> BookView | Resync:
        seq_id, previous, last_id = frame.seq_id, frame.prev_seq_id, self._window.last_id
        if previous is None or previous != last_id:
            return self._resync(
                ResyncReason.SEQUENCE_GAP, f"prevSeqId {previous} but last seqId {last_id}"
            )
        if seq_id < previous:
            return self._resync(
                ResyncReason.VENUE_RESET, f"seqId {seq_id} below prevSeqId {previous}"
            )
        if not frame.bids and not frame.asks:
            return self._heartbeat(seq_id, frame.ts_ms)
        return self._chain(frame.bids, frame.asks, seq_id, frame.ts_ms)

    def _heartbeat(self, seq_id: int, ts_ms: int) -> BookView | Resync:
        """An update without levels: the book is unchanged and still continuous."""
        if seq_id != self._window.last_id:
            self._window.update((), (), seq_id)
        self._heartbeats += 1
        return self._confirm(ts_ms, snapshot=False)


class KrakenBookSync(_BookSync):
    """The full Kraken book for ONE product; seq is never shared with another product.

    Every snapshot replaces the book, including after a resubscription or sequence restart.
    A delta must have exactly the previous seq + 1. Any gap, duplicate, malformed frame,
    wrong product, empty/crossed/locked book or resource overflow withdraws the view and
    returns the common Resync contract. The caller unsubscribes/resubscribes after a new
    inconsistency and waits for a full snapshot. No checksum or external price is invented;
    KR9's independent top check remains a separate obligation.
    """

    def __init__(self, product_id: str) -> None:
        """Create a bounded full-depth book in RESET_PENDING."""
        super().__init__(product_id, MAX_LEVELS_PER_SIDE, full_depth=True)
        if not hasattr(KrakenBookSync, "_connection_window"):
            KrakenBookSync._connection_window = self._window
        self._window = KrakenBookSync._connection_window

    def apply(self, frame: KrakenBookFrame) -> BookView | Resync:
        """Apply one product's frame; return a proven continuous view or a resync request."""
        refusal = self._refusal(frame)
        if refusal is not None:
            return refusal
        if frame.kind is KrakenFrameKind.SNAPSHOT:
            return self._install(frame.bids, frame.asks, frame.seq, frame.ts_ms)
        if self._state is not BookSyncState.SYNCED:
            return self._resync(ResyncReason.AWAITING_SNAPSHOT, "delta without a full book")
        last_id = self._window.last_id
        if frame.seq <= last_id:
            return self._resync(ResyncReason.NOT_INCREASING, "book seq did not increase")
        if frame.seq != last_id + 1:
            return self._resync(ResyncReason.SEQUENCE_GAP, "book seq skipped an update")
        return self._chain(frame.bids, frame.asks, frame.seq, frame.ts_ms)

    def _refusal(self, frame: object) -> Resync | None:
        if type(frame) is not KrakenBookFrame:
            return self._resync(ResyncReason.INVALID_FRAME, "not a native KrakenBookFrame")
        fault = frame.fault()
        if fault is not None:
            return self._resync(ResyncReason.INVALID_FRAME, fault)
        if frame.product_id != self._symbol:
            return self._resync(ResyncReason.WRONG_STREAM, "frame of another product")
        return None
