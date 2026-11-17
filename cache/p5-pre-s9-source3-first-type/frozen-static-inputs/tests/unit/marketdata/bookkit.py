"""Helpers of the order book tests (Phase 3, task T12): a synchroniser world, events, a fake REST.

``SyncWorld`` is the synchronous core of the books on a manual clock: the real state store, the real
policy numbers (registry defaults) and a ``BookSynchroniser`` with a small universe (BTCUSDT and
ETHUSDT on ``fstream/public``, BTCUSD_PERP on ``dstream/public``). A test feeds events and book tops
as the ingest path would, moves the clock, asks ``poll`` what is due and answers the requests
itself, so every decision is visible and no task runs. ``FakeDepthRest`` is the REST port for
the async tests: scripted snapshots and faults, a virtual round trip, and the calls in flight.
"""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final

from tests.unit.domain.market_support import book_top
from tests.unit.domain.order_book_support import DEFAULT_MIN_LEVELS
from tests.unit.marketdata.support import (
    World,
    full_universe,
    make_policy,
    make_settings,
    make_world,
)
from trader.marketdata.book_sync import (
    BookSynchroniser,
    BookTarget,
    SnapshotOutcome,
    SnapshotRequest,
)
from trader.marketdata.ingest import IngestSource, LinkCounters
from trader.marketdata.settings import MarketSettings
from trader.marketdata.state import Receipt
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_ports import (
    BookTopEvent,
    DepthEvent,
    MarketRestError,
    MarketRestFault,
    Waiter,
)
from trader_domain.market_quality import QualityPolicy
from trader_domain.order_book import DepthDelta, DepthSnapshot, Level

S: Final = NS_PER_S
MS: Final = NS_PER_MS
PUBLIC: Final = "fstream/public"
COIN_PUBLIC: Final = "dstream/public"
BTC: Final = "BTCUSDT"
ETH: Final = "ETHUSDT"
COIN: Final = "BTCUSD_PERP"
MIN_LEVELS: Final = DEFAULT_MIN_LEVELS
"""The fewest levels a side may hold in these tests (the small book has four per side)."""

# A book of five levels per side around 100: bids 100..96 and asks 101..105, quantity 1 each.
BIDS: Final = tuple((Decimal(100 - step), Decimal(1)) for step in range(5))
ASKS: Final = tuple((Decimal(101 + step), Decimal(1)) for step in range(5))


def depth_stream_of(symbol: str) -> str:
    """The diff depth stream of a symbol, as depth_event names it (the catalog's form)."""
    return f"{symbol.lower()}@depth@100ms"


def delta(
    symbol: str,
    first: int,
    last: int,
    prev: int,
    *,
    bids: Sequence[Level] = (),
    asks: Sequence[Level] = (),
) -> DepthDelta:
    """A depth event; the levels are absolute quantities (0 removes)."""
    return DepthDelta(
        symbol=symbol,
        first_id=first,
        last_id=last,
        prev_id=prev,
        event_ms=1_000,
        tx_ms=1_000,
        bids=tuple(bids),
        asks=tuple(asks),
    )


def depth_event(
    symbol: str,
    first: int,
    last: int,
    prev: int,
    *,
    bids: Sequence[Level] = (),
    asks: Sequence[Level] = (),
    venue_tag: int | None = None,
) -> DepthEvent:
    """The decoded frame of a depth event."""
    return DepthEvent(
        stream=depth_stream_of(symbol),
        delta=delta(symbol, first, last, prev, bids=bids, asks=asks),
        venue_tag=venue_tag,
    )


def snapshot(
    last_update_id: int,
    *,
    bids: Sequence[Level] = BIDS,
    asks: Sequence[Level] = ASKS,
    limit: int | None = 1000,
) -> DepthSnapshot:
    """A REST snapshot (a side shorter than ``limit`` is known entirely)."""
    return DepthSnapshot(
        last_update_id=last_update_id,
        event_ms=1_000,
        tx_ms=1_000,
        bids=tuple(bids),
        asks=tuple(asks),
        requested_limit=limit,
    )


def ticker_event(
    symbol: str,
    update_id: int,
    *,
    bid: Level = BIDS[0],
    ask: Level = ASKS[0],
    stream: str | None = None,
) -> BookTopEvent:
    """A ``bookTicker`` row; ``stream`` defaults to the per-symbol (real-time) stream."""
    return BookTopEvent(
        stream=stream or f"{symbol.lower()}@bookTicker",
        top=book_top(
            symbol=symbol,
            bid=bid[0],
            bid_qty=bid[1],
            ask=ask[0],
            ask_qty=ask[1],
            update_id=update_id,
            venue_tag=2 if symbol == COIN else 1,
            source=DataSource.STREAM,
        ),
    )


def ok(snapshot_: DepthSnapshot, elapsed_ns: int = 0) -> SnapshotOutcome:
    """The outcome of a request that returned ``snapshot_``."""
    return SnapshotOutcome(snapshot=snapshot_, fault=None, elapsed_ns=elapsed_ns)


def failed(
    fault: MarketRestFault = MarketRestFault.TIMEOUT, retry_after_ns: int = 0
) -> SnapshotOutcome:
    """The outcome of a request that failed with ``fault``."""
    return SnapshotOutcome(snapshot=None, fault=fault, retry_after_ns=retry_after_ns)


@dataclass
class SyncWorld:
    """The synchronous core of the books on a manual clock (see the module docstring)."""

    world: World
    settings: MarketSettings
    policy: QualityPolicy
    sync: BookSynchroniser
    faults: list[tuple[str, int, tuple[str, ...]]] = field(default_factory=list)
    counters: dict[tuple[str, int], LinkCounters] = field(
        default_factory=lambda: defaultdict(LinkCounters)
    )

    @property
    def now(self) -> int:
        """The monotonic reading of the clock."""
        return self.world.clock.monotonic_ns()

    def advance(self, seconds: float) -> int:
        """Move the clock forward; returns the new reading."""
        self.world.clock.advance_ns(round(seconds * S))
        return self.now

    def source(self, link: str = PUBLIC, generation: int = 1) -> IngestSource:
        """The ingest source of a connection (the all-symbol ticker stream is throttled)."""
        return IngestSource(
            link,
            generation,
            "!bookTicker",
            frozenset({"!bookTicker"}),
            self.counters[link, generation],
        )

    def receipt(self) -> Receipt:
        """The receipt of a frame that arrives now."""
        return Receipt(mono_ns=self.now, utc_ns=self.world.clock.now_utc_ns())

    def feed(  # noqa: PLR0913 - mirrors the fields of a depth event plus its connection
        self,
        symbol: str,
        first: int,
        last: int,
        prev: int,
        *,
        bids: Sequence[Level] = (),
        asks: Sequence[Level] = (),
        link: str = PUBLIC,
        generation: int = 1,
        venue_tag: int | None = None,
    ) -> None:
        """Deliver one depth event as the ingest path would."""
        event = depth_event(symbol, first, last, prev, bids=bids, asks=asks, venue_tag=venue_tag)
        self.sync.on_depth(event, self.receipt(), self.source(link, generation))

    def tick(
        self,
        symbol: str,
        update_id: int,
        *,
        bid: Level = BIDS[0],
        ask: Level = ASKS[0],
        stream: str | None = None,
        link: str = PUBLIC,
        generation: int = 1,
    ) -> None:
        """Deliver one ``bookTicker`` row."""
        event = ticker_event(symbol, update_id, bid=bid, ask=ask, stream=stream)
        self.sync.on_book_top(event, self.receipt(), self.source(link, generation))

    def poll(self) -> tuple[SnapshotRequest, ...]:
        """What is due now."""
        return self.sync.poll(self.now)

    def next_request(
        self, symbol: str = BTC, *, limit_s: float = 900, step_s: float = 0.25
    ) -> tuple[SnapshotRequest, float]:
        """Move the clock in steps until a request for ``symbol`` is due: (request, seconds)."""
        waited = 0.0
        while waited <= limit_s:
            found = [item for item in self.poll() if item.symbol == symbol]
            if found:
                return found[0], waited
            self.advance(step_s)
            waited += step_s
        raise AssertionError(f"no request for {symbol} within {limit_s} s")

    def build_all(
        self, symbols: Sequence[str], *, snapshot_id: int = 100, link: str = PUBLIC
    ) -> None:
        """Bring several books to SYNCED (one straddling event and one snapshot each)."""
        self.sync.link_live(link, 1)
        for symbol in symbols:
            self.feed(symbol, 90, 105, 80, link=link)
        wanted = set(symbols)
        requests = [item for item in self.poll() if item.symbol in wanted]
        assert {item.symbol for item in requests} == wanted
        for request in requests:
            self.sync.snapshot_arrived(request, ok(snapshot(snapshot_id)))

    def build(
        self,
        symbol: str = BTC,
        *,
        snapshot_id: int = 100,
        link: str = PUBLIC,
        generation: int = 1,
        first_event: tuple[int, int, int] = (90, 105, 80),
    ) -> SnapshotRequest:
        """Bring the book of ``symbol`` to SYNCED through one event and one snapshot.

        The link goes live, one event that straddles ``snapshot_id`` arrives, the due request is
        answered with the standard small book at ``snapshot_id``. Returns the request.
        """
        self.sync.link_live(link, generation)
        first, last, prev = first_event
        self.feed(symbol, first, last, prev, link=link, generation=generation)
        requests = [item for item in self.poll() if item.symbol == symbol]
        assert len(requests) == 1
        self.sync.snapshot_arrived(requests[0], ok(snapshot(snapshot_id)))
        return requests[0]


def single_world(**overrides: Any) -> SyncWorld:
    """A world whose only book is BTCUSDT on ``fstream/public`` (no request for another symbol)."""
    return make_sync_world(targets=[(BTC, ContractVenue.USD_M, PUBLIC)], **overrides)


def _trading_names(count: int) -> tuple[str, ...]:
    """The first USD-M perpetuals that are TRADING in the captured universe."""
    usd, _ = full_universe()
    names = [
        record.symbol
        for record in usd.records
        if record.is_trading and record.family is ContractFamily.CRYPTO_PERPETUAL
    ]
    return tuple(names[:count])


MANY: Final = _trading_names(40)
"""USD-M perpetuals of the captured universe, for tests that need many books on one link."""


def universe_world(
    targets: Sequence[tuple[str, ContractVenue, str]], **overrides: Any
) -> SyncWorld:
    """A world over the captured universe (924 and 30 symbols) with books for ``targets``."""
    world = make_world(load_small=False)
    for listing in full_universe():
        world.store.set_listing(listing)
    return make_sync_world(base=world, targets=targets, **overrides)


def many_world(count: int, **overrides: Any) -> SyncWorld:
    """A world over the captured universe with ``count`` books on one link."""
    return universe_world(
        [(name, ContractVenue.USD_M, PUBLIC) for name in MANY[:count]], **overrides
    )


def make_sync_world(
    *,
    base: World | None = None,
    targets: Sequence[tuple[str, ContractVenue, str]] | None = None,
    **overrides: Any,
) -> SyncWorld:
    """A world with the small universe, registry defaults (``book.min_levels`` lowered to 3).

    ``targets`` default to BTCUSDT and ETHUSDT on ``fstream/public``; ``overrides`` replace
    ``MarketSettings`` fields (``book_max_resyncs_per_hour=2`` and so on).
    """
    world = base or make_world()
    settings = make_settings(**{"book_min_levels": MIN_LEVELS, **overrides})
    policy = make_policy()
    faults: list[tuple[str, int, tuple[str, ...]]] = []
    sync = BookSynchroniser(
        world.clock,
        world.store,
        settings,
        policy,
        fault_sink=lambda link, generation, symbols: faults.append((link, generation, symbols)),
        depth_stream_of=depth_stream_of,
    )
    chosen = targets or [(BTC, ContractVenue.USD_M, PUBLIC), (ETH, ContractVenue.USD_M, PUBLIC)]
    sync.set_targets(
        [BookTarget(symbol=name, venue=venue, link=link) for name, venue, link in chosen]
    )
    return SyncWorld(world=world, settings=settings, policy=policy, sync=sync, faults=faults)


# ---------------------------------------------------------------------------------------------
# A REST port for the asynchronous tests
# ---------------------------------------------------------------------------------------------


@dataclass
class RestCall:
    """One call of ``fetch_depth`` as the fake saw it."""

    venue: ContractVenue
    symbol: str
    limit: int
    started_ns: int
    finished_ns: int | None = None
    in_flight: int = 0


class FakeDepthRest:
    """The ``fetch_depth`` of ``MarketRest``: scripted answers, a virtual round trip, a call log.

    ``answers`` maps a symbol to a list of answers served in order (a ``DepthSnapshot`` or a
    ``MarketRestError``); the last answer repeats. ``round_trip_ns`` is the time a call takes on the
    manual clock (it waits on the injected ``Waiter``).
    """

    def __init__(self, clock: Any, waiter: Waiter, round_trip_ns: int = 0) -> None:
        self.clock = clock
        self.waiter = waiter
        self.round_trip_ns = round_trip_ns
        self.answers: dict[str, list[DepthSnapshot | MarketRestError]] = {}
        self.calls: list[RestCall] = []
        self.in_flight = 0
        self.high_water = 0
        self.on_call: Callable[[RestCall], None] | None = None

    def serve(self, symbol: str, *answers: DepthSnapshot | MarketRestError) -> None:
        """Script the answers for ``symbol``."""
        self.answers[symbol] = list(answers)

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        call = RestCall(venue, symbol, limit, self.clock.monotonic_ns())
        self.calls.append(call)
        self.in_flight += 1
        self.high_water = max(self.high_water, self.in_flight)
        call.in_flight = self.in_flight
        if self.on_call is not None:
            self.on_call(call)
        try:
            if self.round_trip_ns:
                await self.waiter.wait_until(self.clock.monotonic_ns() + self.round_trip_ns)
            else:
                await asyncio.sleep(0)
            queue = self.answers.get(symbol)
            if not queue:
                raise MarketRestError(MarketRestFault.UNREADABLE, "nothing scripted")
            answer = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(answer, MarketRestError):
                raise answer
            return answer
        finally:
            self.in_flight -= 1
            call.finished_ns = self.clock.monotonic_ns()

    def calls_for(self, symbol: str) -> list[RestCall]:
        """The calls made for one symbol."""
        return [call for call in self.calls if call.symbol == symbol]


def refusal(
    fault: MarketRestFault = MarketRestFault.BUDGET_REFUSED, retry_after_s: float | None = None
) -> MarketRestError:
    """A ``MarketRestError`` as the client raises it (the wait in nanoseconds)."""
    wait = None if retry_after_s is None else round(retry_after_s * S)
    return MarketRestError(fault, "scripted", retry_after_ns=wait)
