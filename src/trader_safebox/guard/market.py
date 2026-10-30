"""The guard's own market view: marks, funding, best bid and ask, 24 h volume (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Data" item 2: the guard's own keyless
    public streams; Binance and COIN-M !markPrice@arr@1s fields r and T, !ticker@arr and
    bookTicker; the Bybit tickers fundingRate and nextFundingTime; OKX mark-price, funding-rate
    fundingRate and fundingTime, and tickers; the Kraken ticker relative_funding_rate_prediction,
    next_funding_rate_time and relative_funding_rate, relative, never the absolute funding_rate),
    section 6.D (KRAKEN: the market view, mark at most 3 s old, no new connection) and task SI6
    ("its own public streams ..., decoded in their own thread"; "Must NOT: ... use core's market
    hub").
Filled in: task SI6 of the SAFE BOX plan.

The field maps are data (``FRAME_MAPS``): one row per venue and channel naming the JSON fields
the guard reads. A frame that does not decode against its map is counted and dropped; the view
then goes stale on its own (G3 fails closed). Only authorized symbols are kept.

Funding: ``predicted`` is the rate the venue shows for the coming payment and ``last`` the rate
of the payment just made. Binance, Bybit and OKX publish one rate field: when its next funding
time moves forward, the rate shown before the move becomes ``last``. Kraken publishes both
(relative_funding_rate is ``last``, relative_funding_rate_prediction ``predicted``).

No clock read and no socket: the I/O shell hands each frame with its receive time to
``MarketBook.feed`` (thread safe) or to a ``MarketThread`` queue that decodes in its own thread.
"""

import json
import queue
import threading
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Final

from trader_safebox.guard.rules import Market, MarkHistory, MarkTick
from trader_safebox.guard.staleness import NS_PER_MS, MarkAge
from trader_safebox.wire import Venue

RING_MS: Final = 10_000
"""The mark ring per (venue, symbol): 10 s of the guard's own ticks (the snapshot rule)."""
RING_MAX: Final = 64
QUEUE_MAX: Final = 4_096
THREAD_JOIN_S: Final = 5.0
HOUR_MS: Final = 3_600_000
EIGHT_HOURS_MS: Final = 8 * HOUR_MS


@dataclass(frozen=True, slots=True, kw_only=True)
class FrameMap:
    """The fields of one public channel (None: the channel does not carry that field)."""

    symbol: str
    event_ms: str | None
    mark: str | None
    rate: str | None
    next_funding_ms: str | None
    rate_prediction: str | None
    bid: str | None
    ask: str | None
    quote_volume: str | None


def _map(  # noqa: PLR0913 - one keyword per field of the data row
    symbol: str,
    *,
    event_ms: str | None = None,
    mark: str | None = None,
    rate: str | None = None,
    next_funding_ms: str | None = None,
    rate_prediction: str | None = None,
    bid: str | None = None,
    ask: str | None = None,
    quote_volume: str | None = None,
) -> FrameMap:
    return FrameMap(
        symbol=symbol,
        event_ms=event_ms,
        mark=mark,
        rate=rate,
        next_funding_ms=next_funding_ms,
        rate_prediction=rate_prediction,
        bid=bid,
        ask=ask,
        quote_volume=quote_volume,
    )


FRAME_MAPS: Final[Mapping[tuple[Venue, str], FrameMap]] = MappingProxyType(
    {
        (Venue.BINANCE, "markPriceUpdate"): _map(
            "s", event_ms="E", mark="p", rate="r", next_funding_ms="T"
        ),
        (Venue.BINANCE, "24hrTicker"): _map("s", event_ms="E", quote_volume="q"),
        (Venue.BINANCE, "bookTicker"): _map("s", event_ms="E", bid="b", ask="a"),
        (Venue.BYBIT, "tickers"): _map(
            "symbol",
            mark="markPrice",
            rate="fundingRate",
            next_funding_ms="nextFundingTime",
            bid="bid1Price",
            ask="ask1Price",
            quote_volume="turnover24h",
        ),
        (Venue.OKX, "mark-price"): _map("instId", event_ms="ts", mark="markPx"),
        (Venue.OKX, "funding-rate"): _map(
            "instId", event_ms="ts", rate="fundingRate", next_funding_ms="fundingTime"
        ),
        (Venue.OKX, "tickers"): _map(
            "instId", event_ms="ts", bid="bidPx", ask="askPx", quote_volume="volCcy24h"
        ),
        (Venue.KRAKEN, "ticker"): _map(
            "product_id",
            event_ms="time",
            mark="markPrice",
            rate="relative_funding_rate",
            next_funding_ms="next_funding_rate_time",
            rate_prediction="relative_funding_rate_prediction",
            bid="bid",
            ask="ask",
            quote_volume="volumeQuote",
        ),
    }
)
"""The guard's public field maps (U20 is settled against these and the fakes)."""

FUNDING_INTERVAL_MS: Final[Mapping[Venue, int]] = MappingProxyType(
    {
        Venue.BINANCE: EIGHT_HOURS_MS,
        Venue.BYBIT: EIGHT_HOURS_MS,
        Venue.OKX: EIGHT_HOURS_MS,
        Venue.KRAKEN: HOUR_MS,
    }
)
"""The default interval until two observed funding times give the venue's own (6.D: Kraken is
CONTINUOUS_HOURLY)."""


class FrameError(ValueError):
    """A public frame that does not decode against its field map."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingRow:
    """The guard's funding view of one perpetual (rates are relative, per payment)."""

    predicted: Decimal
    last: Decimal
    next_funding_ms: int
    interval_ms: int
    event_ms: int
    published_ms: int | None
    """When ``last`` was last replaced by a new publication (B3's Kraken hourly trigger)."""


@dataclass(slots=True)
class _Symbol:
    marks: deque[MarkTick]
    mark_recv_ns: int | None = None
    bid: Decimal | None = None
    bid_recv_ns: int | None = None
    ask: Decimal | None = None
    ask_recv_ns: int | None = None
    quote_volume: Decimal | None = None
    funding: FundingRow | None = None
    funding_recv_ns: int | None = None


def _decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise FrameError(f"{name} is not a number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise FrameError(f"{name} is not a number") from error
    if not number.is_finite():
        raise FrameError(f"{name} is not finite")
    return number


def _int(value: object, name: str) -> int:
    number = _decimal(value, name)
    if number != number.to_integral_value() or number < 0:
        raise FrameError(f"{name} is not a whole number")
    return int(number)


def _rows(venue: Venue, document: object) -> list[tuple[str, Mapping[str, object]]]:
    """(channel, row) pairs of one frame, by the venue's envelope shape."""
    if isinstance(document, dict) and "data" in document and venue is Venue.BINANCE:
        document = document["data"]
    if venue is Venue.BINANCE:
        items = document if isinstance(document, list) else [document]
        return [(str(item.get("e")), item) for item in items if isinstance(item, dict)]
    if not isinstance(document, dict):
        raise FrameError("a frame is a JSON object")
    if venue is Venue.BYBIT:
        topic, data = document.get("topic"), document.get("data")
        if not isinstance(topic, str) or not isinstance(data, dict):
            raise FrameError("a Bybit frame has a topic and a data object")
        merged = dict(data)
        merged.setdefault("ts", document.get("ts"))
        return [(topic.split(".", 1)[0], merged)]
    if venue is Venue.OKX:
        arg, data = document.get("arg"), document.get("data")
        if not isinstance(arg, dict) or not isinstance(data, list):
            raise FrameError("an OKX frame has an arg and a data list")
        channel = str(arg.get("channel"))
        return [(channel, item) for item in data if isinstance(item, dict)]
    return [(str(document.get("feed")), document)]


class MarketBook:
    """The guard's market view of its authorized symbols (thread safe)."""

    def __init__(self, authorized: Mapping[Venue, frozenset[str]]) -> None:
        self._lock = threading.Lock()
        self._authorized = dict(authorized)
        self._symbols: dict[tuple[Venue, str], _Symbol] = {}
        self._healthy: dict[Venue, bool] = dict.fromkeys(authorized, False)
        self._dropped = 0

    @property
    def dropped(self) -> int:
        """Frames or rows that did not decode against their field map."""
        with self._lock:
            return self._dropped

    def authorize(self, venue: Venue, symbols: frozenset[str]) -> None:
        with self._lock:
            self._authorized[venue] = symbols
            for key in [key for key in self._symbols if key[0] is venue]:
                if key[1] not in symbols:
                    del self._symbols[key]

    def set_health(self, venue: Venue, *, healthy: bool) -> None:
        """The subscription's health (a frame or pong within 3 s and no gap), from the shell."""
        with self._lock:
            self._healthy[venue] = healthy

    def feed(self, venue: Venue, frame: bytes | str, recv_ns: int) -> int:
        """Decode one public frame; returns the rows applied (0 if dropped)."""
        try:
            document: object = json.loads(frame)
            rows = _rows(venue, document)
        except (ValueError, FrameError):
            with self._lock:
                self._dropped += 1
            return 0
        applied = 0
        with self._lock:
            for channel, row in rows:
                fields = FRAME_MAPS.get((venue, channel))
                if fields is None:
                    continue
                try:
                    applied += self._apply(venue, fields, row, recv_ns)
                except FrameError:
                    self._dropped += 1
        return applied

    def _slot(self, venue: Venue, symbol: str) -> _Symbol | None:
        if symbol not in self._authorized.get(venue, frozenset()):
            return None
        key = (venue, symbol)
        slot = self._symbols.get(key)
        if slot is None:
            slot = _Symbol(marks=deque(maxlen=RING_MAX))
            self._symbols[key] = slot
        return slot

    def _apply(
        self, venue: Venue, fields: FrameMap, row: Mapping[str, object], recv_ns: int
    ) -> int:
        symbol = row.get(fields.symbol)
        if not isinstance(symbol, str):
            raise FrameError("a row names its symbol")
        slot = self._slot(venue, symbol)
        if slot is None:
            return 0
        event = recv_ns // NS_PER_MS
        if fields.event_ms is not None and row.get(fields.event_ms) is not None:
            event = _int(row[fields.event_ms], "event time")
        self._apply_mark(slot, fields, row, event, recv_ns)
        self._apply_book(slot, fields, row, recv_ns)
        if fields.quote_volume is not None and row.get(fields.quote_volume) is not None:
            slot.quote_volume = _decimal(row[fields.quote_volume], "volume")
        if fields.rate is not None and row.get(fields.rate) is not None:
            self._apply_funding(venue, slot, fields, row, event, recv_ns)
        return 1

    @staticmethod
    def _apply_mark(
        slot: _Symbol, fields: FrameMap, row: Mapping[str, object], event: int, recv_ns: int
    ) -> None:
        if fields.mark is None or row.get(fields.mark) is None:
            return
        mark = _decimal(row[fields.mark], "mark")
        if mark <= 0:
            raise FrameError("a mark is positive")
        if slot.marks and event < slot.marks[-1].event_ms:
            return  # an older tick never replaces a newer one
        slot.marks.append(MarkTick(event_ms=event, mark=mark))
        while slot.marks and event - slot.marks[0].event_ms > RING_MS:
            slot.marks.popleft()
        slot.mark_recv_ns = recv_ns

    @staticmethod
    def _apply_book(
        slot: _Symbol, fields: FrameMap, row: Mapping[str, object], recv_ns: int
    ) -> None:
        if fields.bid is not None and row.get(fields.bid) not in {None, ""}:
            slot.bid, slot.bid_recv_ns = _decimal(row[fields.bid], "bid"), recv_ns
        if fields.ask is not None and row.get(fields.ask) not in {None, ""}:
            slot.ask, slot.ask_recv_ns = _decimal(row[fields.ask], "ask"), recv_ns

    @staticmethod
    def _apply_funding(  # noqa: PLR0913 - the row and where it lands
        venue: Venue,
        slot: _Symbol,
        fields: FrameMap,
        row: Mapping[str, object],
        event: int,
        recv_ns: int,
    ) -> None:
        rate = _decimal(row[fields.rate or ""], "funding rate")
        next_ms = (
            _int(row[fields.next_funding_ms], "next funding time")
            if fields.next_funding_ms is not None and row.get(fields.next_funding_ms) is not None
            else None
        )
        old = slot.funding
        if next_ms is None:
            if old is None:
                return
            next_ms = old.next_funding_ms
        interval = FUNDING_INTERVAL_MS[venue]
        if fields.rate_prediction is not None:
            predicted = _decimal(row.get(fields.rate_prediction), "funding prediction")
            published = event if old is None or old.last != rate else old.published_ms
            slot.funding = FundingRow(
                predicted=predicted,
                last=rate,
                next_funding_ms=next_ms,
                interval_ms=interval,
                event_ms=event,
                published_ms=published,
            )
        elif old is None:
            # No publication seen yet: the shown rate stands in for the last one too (never a
            # zero that would hide an adverse last rate) until ``seed_last`` or a publication.
            slot.funding = FundingRow(
                predicted=rate,
                last=rate,
                next_funding_ms=next_ms,
                interval_ms=interval,
                event_ms=event,
                published_ms=None,
            )
        elif next_ms > old.next_funding_ms:
            slot.funding = FundingRow(
                predicted=rate,
                last=old.predicted,
                next_funding_ms=next_ms,
                interval_ms=next_ms - old.next_funding_ms,
                event_ms=event,
                published_ms=event,
            )
        else:
            slot.funding = replace(old, predicted=rate, event_ms=event)
        slot.funding_recv_ns = recv_ns

    def seed_last(self, venue: Venue, symbol: str, last: Decimal) -> None:
        """The last published rate from the guard's own keyless read at start (Binance
        premiumIndex lastFundingRate, Bybit and OKX funding history)."""
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            if slot is not None and slot.funding is not None and slot.funding.published_ms is None:
                slot.funding = replace(slot.funding, last=last)

    # --- reads -------------------------------------------------------------------------------

    def market(self, venue: Venue, symbol: str, now_ns: int) -> Market | None:
        """The rules' Market row, or None until a mark and a funding row exist."""
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            if slot is None or not slot.marks or slot.funding is None:
                return None
            tick = slot.marks[-1]
            return Market(
                mark=tick.mark,
                mark_event_ms=tick.event_ms,
                ask=slot.ask,
                ask_age_ms=_age(slot.ask_recv_ns, now_ns),
                bid=slot.bid,
                bid_age_ms=_age(slot.bid_recv_ns, now_ns),
                predicted_rate=slot.funding.predicted,
                last_rate=slot.funding.last,
            )

    def funding(self, venue: Venue, symbol: str) -> FundingRow | None:
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            return None if slot is None else slot.funding

    def funding_age_ms(self, venue: Venue, symbol: str, now_ns: int) -> int | None:
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            return None if slot is None else _age(slot.funding_recv_ns, now_ns)

    def quote_volume(self, venue: Venue, symbol: str) -> Decimal | None:
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            return None if slot is None else slot.quote_volume

    def mark_age(self, venue: Venue, symbol: str, now_ns: int) -> MarkAge | None:
        """G3's mark age of ``symbol`` (by receive time) and the subscription's health."""
        with self._lock:
            slot = self._symbols.get((venue, symbol))
            age = None if slot is None else _age(slot.mark_recv_ns, now_ns)
            if age is None:
                return None
            return MarkAge(age_ms=age, healthy=self._healthy.get(venue, False))

    def history(self) -> MarkHistory:
        """The 10 s ring of every (venue, symbol), for the snapshot rule."""
        with self._lock:
            ticks = {key: tuple(slot.marks) for key, slot in self._symbols.items() if slot.marks}
        return MarkHistory(ticks=MappingProxyType(ticks))


def _age(recv_ns: int | None, now_ns: int) -> int | None:
    return None if recv_ns is None else max(0, (now_ns - recv_ns) // NS_PER_MS)


class MarketThread:
    """Decodes queued public frames into a ``MarketBook`` in its own thread (task SI6)."""

    def __init__(self, book: MarketBook) -> None:
        self._book = book
        self._queue: queue.Queue[tuple[Venue, bytes, int] | None] = queue.Queue(QUEUE_MAX)
        self._thread = threading.Thread(target=self._run, name="guard-market", daemon=True)
        self._overflow = 0

    @property
    def overflow(self) -> int:
        """Frames dropped because the queue was full (the view then ages and fails closed)."""
        return self._overflow

    def start(self) -> None:
        self._thread.start()

    def put(self, venue: Venue, frame: bytes, recv_ns: int) -> None:
        try:
            self._queue.put_nowait((venue, frame, recv_ns))
        except queue.Full:
            self._overflow += 1

    def stop(self) -> None:
        self._queue.put(None)
        self._thread.join(THREAD_JOIN_S)

    def join_queue(self) -> None:
        """Wait until every queued frame is decoded (tests and the drain at stop)."""
        self._queue.join()

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                self._book.feed(*item)
            finally:
                self._queue.task_done()
