"""What the exchange would answer (Phase 3, task T18): REST rows and books derived from a recording.

The hub reads the exchange through REST beside its streams: the all-symbol ``bookTicker`` for its
proofs, ``premiumIndex`` for the mark price fallback and ``depth`` for its order books. A replay has
to answer these reads in step with the stream it replays, and a FAULT must not change the answers:
a dropped depth event is dropped for the hub only, the exchange still has it. So the answers come
from the UNFAULTED recording ("the truth"), at the moment the exchange would have read them:

* ``bookTicker`` rows: of each symbol the newest recorded row (stream ``u`` equals the REST
  ``lastUpdateId``, LIVE 2026-10-10, plan decision D12) whose event time is not after the moment; a
  symbol with no row yet (or none in the whole recording) has the captured REST row of the last read
  before the window. For a symbol of ``Recording.rest_tracks`` only its real-time track counts:
  the exchange answers with its newest change, which the throttled ``!bookTicker`` delivers seconds
  later (hardening finding H1-01).
* ``premiumIndex`` rows: the newest recorded mark row.
* ``depth``: the book of the exchange, kept by a ``TruthBook``: the first captured snapshot of the
  symbol joined to the recorded events by the plain Futures rule, as a perfect hub would keep it.
  ``tests/integration/marketdata/test_recordings.py`` proves that this book equals the later
  captured snapshot of the minute-long capture of XAUUSDT, so the answers are the exchange's.
"""

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from tests.integration.marketdata.recording import (
    ALL_BOOK_TICKER,
    ALL_MARK_PRICE,
    DEPTH_SUFFIX,
    TICKER_SUFFIX,
    CapturedSnapshot,
    Frame,
    Recording,
    expired_rows,
)
from tests.unit.domain.order_book_support import delta_from_wire, snapshot_from_wire
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.order_book import (
    ApplyOutcome,
    BookTopView,
    BookView,
    DepthDelta,
    LocalOrderBook,
    SyncOutcome,
)

TRUTH_BUFFER: Final = 100_000
"""Events the truth book may buffer before its snapshot (a recording holds a few thousand)."""
TRUTH_MIN_LEVELS: Final = 1
"""The truth book is never THIN: it is the exchange's, not a hub's."""
JOINED: Final = frozenset({SyncOutcome.SYNCED, SyncOutcome.SEEDED})
FOLLOWED: Final = frozenset({ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD})


def level_text(level: tuple[Decimal, Decimal]) -> list[str]:
    """A level as the exchange spells it: ``[price, quantity]`` strings."""
    return [str(level[0]), str(level[1])]


def rest_row(data: Mapping[str, Any], pair: str | None) -> dict[str, Any]:
    """A REST ``bookTicker`` row from a stream row (``pair`` is added for COIN-M)."""
    row: dict[str, Any] = {
        "symbol": data["s"],
        "bidPrice": data["b"],
        "bidQty": data["B"],
        "askPrice": data["a"],
        "askQty": data["A"],
        "time": data["T"],
        "lastUpdateId": data["u"],
    }
    if pair is not None:
        row["pair"] = pair
    return row


def premium_row(data: Mapping[str, Any]) -> dict[str, Any]:
    """A REST ``premiumIndex`` row from a stream mark row."""
    return {
        "symbol": data["s"],
        "markPrice": data["p"],
        "indexPrice": data["i"],
        "estimatedSettlePrice": data["P"],
        "lastFundingRate": data["r"],
        "interestRate": "0.00010000",
        "nextFundingTime": data["T"],
        "time": data["E"],
    }


@dataclass(frozen=True, slots=True)
class EventInfo:
    """One recorded depth event and the exchange's book right after it (for choosing faults)."""

    frame: Frame
    delta: DepthDelta
    top: BookTopView | None
    bid_levels: tuple[Decimal, ...]
    ask_levels: tuple[Decimal, ...]
    """The best prices of each side BEFORE the event (up to ``SCAN_LEVELS`` levels)."""


SCAN_LEVELS: Final = 60
"""How many levels of each side a scan keeps before every event."""


class TruthBook:
    """The exchange's order book of one symbol, advanced through the recorded events.

    The captured snapshot is joined to the events that had arrived when its answer did, and the
    rest of the events follow in order. Every event must be APPLIED or IGNORED_OLD, otherwise the
    recording does not hold together and the build of the replay fails loudly. Queries move forward
    in time only.
    """

    def __init__(self, symbol: str, events: Sequence[Frame], snapshot: CapturedSnapshot) -> None:
        """Join ``snapshot`` to ``events`` (frames of the depth stream of ``symbol``)."""
        self.symbol = symbol
        ordered = sorted(events, key=lambda frame: frame.data["u"])
        self._frames = ordered
        self._deltas: list[DepthDelta] = [delta_from_wire(frame.data) for frame in ordered]
        self._book = LocalOrderBook(symbol, TRUTH_BUFFER, TRUTH_MIN_LEVELS)
        buffered = 0
        for frame, delta in zip(ordered, self._deltas, strict=True):
            if frame.t_ms > snapshot.response_ms:
                break
            self._book.buffer(delta)
            buffered += 1
        outcome = self._book.load_snapshot(snapshot_from_wire(dict(snapshot.body), snapshot.limit))
        if outcome not in JOINED:
            raise AssertionError(f"{symbol}: the captured snapshot does not join its events")
        self._next = buffered
        self._at_ms = snapshot.response_ms

    @property
    def last_update_id(self) -> int | None:
        """The update id of the book now."""
        return self._book.last_update_id

    def advance(self, at_ms: int) -> None:
        """Apply every event whose event time is not after ``at_ms``."""
        if at_ms < self._at_ms:
            return
        self._at_ms = at_ms
        while self._next < len(self._deltas) and self._deltas[self._next].event_ms <= at_ms:
            outcome = self._book.apply(self._deltas[self._next])
            if outcome not in FOLLOWED:
                raise AssertionError(f"{self.symbol}: the recorded events do not chain ({outcome})")
            self._next += 1

    def advance_to_update(self, update_id: int) -> None:
        """Apply every event whose final id is not above ``update_id``."""
        while self._next < len(self._deltas) and self._deltas[self._next].last_id <= update_id:
            outcome = self._book.apply(self._deltas[self._next])
            if outcome not in FOLLOWED:
                raise AssertionError(f"{self.symbol}: the recorded events do not chain ({outcome})")
            self._next += 1

    def view(self, levels: int | None = None) -> BookView | None:
        """The book now (a view of the best ``levels`` levels per side)."""
        return self._book.view(levels)

    def scan(self) -> list[EventInfo]:
        """Apply every event still to come, one by one, and describe each (fresh book needed).

        For each event: the best prices of both sides before it and the top after it. Used to pick
        the event a fault is applied to (one that touches the top, one that lies deep in the book).
        """
        found: list[EventInfo] = []
        while self._next < len(self._deltas):
            delta, frame = self._deltas[self._next], self._frames[self._next]
            before = self._book.view(SCAN_LEVELS)
            outcome = self._book.apply(delta)
            if outcome not in FOLLOWED:
                raise AssertionError(f"{self.symbol}: the recorded events do not chain ({outcome})")
            self._next += 1
            found.append(
                EventInfo(
                    frame=frame,
                    delta=delta,
                    top=self._book.top(),
                    bid_levels=() if before is None else tuple(price for price, _ in before.bids),
                    ask_levels=() if before is None else tuple(price for price, _ in before.asks),
                )
            )
        return found

    def book_body(self, at_ms: int, limit: int) -> dict[str, Any]:
        """The REST ``depth`` body the exchange would answer at ``at_ms``."""
        self.advance(at_ms)
        view = self._book.view(limit)
        if view is None:
            raise AssertionError(f"{self.symbol}: the truth book is not usable")
        return {
            "lastUpdateId": view.last_update_id,
            "E": at_ms,
            "T": at_ms,
            "bids": [level_text(level) for level in view.bids],
            "asks": [level_text(level) for level in view.asks],
        }


class Truth:
    """The exchange as the unfaulted recording describes it (see the module docstring)."""

    def __init__(self, recording: Recording, records: Mapping[str, ContractRecord]) -> None:
        """Index the recording; ``records`` are the contract records of both listings."""
        self.recording = recording
        self._records = records
        self._top_times: dict[str, list[int]] = {}
        self._top_rows: dict[str, list[dict[str, Any]]] = {}
        self._mark_times: dict[str, list[int]] = {}
        self._mark_rows: dict[str, list[dict[str, Any]]] = {}
        self._depth: dict[str, list[Frame]] = {}
        self._books: dict[str, TruthBook] = {}
        self._pre: dict[str, dict[str, Any]] = {
            row["symbol"]: row for rows in recording.pre_rest.values() for row in rows
        }
        for frame in recording.frames:
            self._index(frame)

    def _index(self, frame: Frame) -> None:
        data = frame.data
        if frame.stream == ALL_MARK_PRICE:
            for row in data:
                self._put(self._mark_times, self._mark_rows, row["s"], row["E"], premium_row(row))
        elif frame.stream.endswith(DEPTH_SUFFIX):
            self._depth.setdefault(data["s"], []).append(frame)
        elif frame.stream.endswith(TICKER_SUFFIX) or (
            # a symbol of ``rest_tracks`` is answered from its real-time track only
            frame.stream == ALL_BOOK_TICKER and data["s"] not in self.recording.rest_tracks
        ):
            record = self._records.get(data["s"])
            pair = None if record is None or record.venue is ContractVenue.USD_M else record.pair
            self._put(self._top_times, self._top_rows, data["s"], data["E"], rest_row(data, pair))
        elif isinstance(data, dict) and data.get("e") == "markPriceUpdate":
            self._put(self._mark_times, self._mark_rows, data["s"], data["E"], premium_row(data))

    @staticmethod
    def _put(
        times: dict[str, list[int]],
        rows: dict[str, list[dict[str, Any]]],
        symbol: str,
        event_ms: int,
        row: dict[str, Any],
    ) -> None:
        times.setdefault(symbol, []).append(event_ms)
        rows.setdefault(symbol, []).append(row)

    # -- bookTicker ---------------------------------------------------------------------------

    def top_row(self, symbol: str, at_ms: int) -> dict[str, Any] | None:
        """The REST row of ``symbol`` at ``at_ms``: newest recorded row, else the pre-window row."""
        times = self._top_times.get(symbol)
        if times:
            position = bisect_right(times, at_ms)
            if position:
                return self._top_rows[symbol][position - 1]
        return self._pre.get(symbol)

    def book_tickers_body(self, venue: ContractVenue, at_ms: int) -> list[dict[str, Any]]:
        """The all-symbol ``bookTicker`` answer: TRADING symbols of a host and the expired rows."""
        rows: list[dict[str, Any]] = []
        for symbol, record in self._records.items():
            if record.venue is venue and record.is_trading:
                found = self.top_row(symbol, at_ms)
                if found is not None:
                    rows.append(found)
        rows.extend(expired_rows(venue))
        return rows

    # -- premiumIndex -------------------------------------------------------------------------

    def mark_row(self, symbol: str, at_ms: int) -> dict[str, Any] | None:
        """The REST ``premiumIndex`` row of ``symbol``: the newest recorded mark at ``at_ms``."""
        times = self._mark_times.get(symbol)
        if not times:
            return None
        position = max(1, bisect_right(times, at_ms))
        return self._mark_rows[symbol][position - 1]

    def premium_body(self, venue: ContractVenue, at_ms: int) -> list[dict[str, Any]]:
        """The all-symbol ``premiumIndex`` answer for the symbols of one host."""
        rows: list[dict[str, Any]] = []
        for symbol, record in self._records.items():
            if record.venue is venue:
                found = self.mark_row(symbol, at_ms)
                if found is not None:
                    rows.append(found)
        return rows

    # -- depth --------------------------------------------------------------------------------

    def book(self, symbol: str) -> TruthBook:
        """The truth book of a symbol that has a depth track and a captured snapshot."""
        found = self._books.get(symbol)
        if found is None:
            found = self._books[symbol] = self.fresh_book(symbol)
        return found

    def depth_body(self, symbol: str, at_ms: int, limit: int) -> dict[str, Any]:
        """The REST ``depth`` body of a symbol at ``at_ms``."""
        return self.book(symbol).book_body(at_ms, limit)

    def fresh_book(self, symbol: str) -> TruthBook:
        """A new truth book of a symbol (a scan or a comparison must not move the shared one)."""
        snapshots = [item for item in self.recording.snapshots if item.symbol == symbol]
        if not snapshots or symbol not in self._depth:
            raise AssertionError(f"{symbol}: the recording holds no book")
        return TruthBook(symbol, self._depth[symbol], min(snapshots, key=lambda s: s.response_ms))

    def scan(self, symbol: str) -> list[EventInfo]:
        """Every depth event of a symbol with the book around it (see ``TruthBook.scan``)."""
        return self.fresh_book(symbol).scan()
