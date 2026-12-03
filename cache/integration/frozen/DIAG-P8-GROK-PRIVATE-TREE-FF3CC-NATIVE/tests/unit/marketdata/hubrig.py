"""The whole hub on fakes (Phase 3, task T13): a scripted REST port, a fake stream transport, time.

``make_hub`` builds a ``MarketHub`` exactly as the composition root will, except that every port is
a fake: ``FakeMarketRest`` answers the seven public reads from the CAPTURED listings of both hosts
(35 USD-M and 30 COIN-M contracts of 2026-10-10 08:10 UTC, classification and filters real) and
from scripted rows whose prices are SYNTHETIC but valid for the price filters of each contract (a
bid 1000 ticks above the minimum price, an ask one tick above it, a mark between them); the stream
side is the ``LoggingTransport`` of ``hubkit`` over ``FakeStreamTransport`` with the real catalog
and decoder; time is the virtual time of ``hubkit`` (a ``Driver`` moves a ``ManualClock`` from
deadline to deadline). A test pushes frames to the scripted peers and moves time; it never sleeps.
The hub reads REST through the one actual meter of the native clock bundle (an exact
``BinanceMarketClient`` over an exact ``ReadClient``); only the HTTP seam below it is scripted, and
it answers from ``FakeMarketRest`` (``owned_clock_support.RestFactsTransport``).
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final, TypedDict

from tests.contract.stream.fakes import FakeEndpoint, FakePeer
from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing
from tests.unit.marketdata.hubkit import (
    ALL_KEYS,
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    ORIGINS,
    Driver,
    FixedJitter,
    LoggingTransport,
    RecordingSink,
    VirtualWaiter,
    target_of,
)
from tests.unit.marketdata.owned_clock_support import OwnedTestClock, owned_test_clock
from tests.unit.marketdata.support import (
    NOW,
    RecordingMarketSourceWriter,
    make_policy,
    make_settings,
    run_async,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.history import HistorySettings
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.marketdata.settings import MarketSettings
from trader.marketdata.subscriptions import ConnectionKey
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ManualClock,
)
from trader_domain.contract_family import ContractRecord, ContractVenue, SessionGroup
from trader_domain.market_models import (
    BookTop,
    BookTopBatch,
    DataSource,
    KlinePage,
    Listing,
    MarkPriceBatch,
    MarkPriceTick,
    SessionState,
    SessionType,
    TradingSchedule,
)
from trader_domain.market_quality import QualityPolicy
from trader_domain.order_book import DepthSnapshot, Level

if TYPE_CHECKING:
    from trader_domain.market_ports import MarketRestError

S: Final = NS_PER_S
MS: Final = NS_PER_MS
BID_QTY: Final = Decimal(5)
ASK_QTY: Final = Decimal(6)
TICKS_ABOVE_MINIMUM: Final = 1000
HALF: Final = Decimal("0.5")
FIRST_ID: Final = 1_000
"""The update id of the REST rows until a test sets another."""
SNAPSHOT_ID: Final = 2_000
BOOK_LEVELS: Final = 6
CANARY_DEPTH_BASE: Final = 20_000
"""The update ids of the canary depth events of BTCUSD_PERP count up from here."""


def bid_of(record: ContractRecord) -> Decimal:
    """A bid every price filter of the record accepts: on the tick, above the minimum price."""
    return record.min_price + record.tick_size * TICKS_ABOVE_MINIMUM


def ask_of(record: ContractRecord) -> Decimal:
    """The ask one tick above the bid."""
    return bid_of(record) + record.tick_size


def mark_of(record: ContractRecord) -> Decimal:
    """A mark between the bid and the ask (inside every percent band)."""
    return bid_of(record) + record.tick_size * HALF


def venue_tag(record: ContractRecord) -> int:
    """The ``st`` field of the stream rows of a contract (USD-M 1, COIN-M 2)."""
    return 1 if record.venue is ContractVenue.USD_M else 2


def book_levels(record: ContractRecord) -> tuple[tuple[Level, ...], tuple[Level, ...]]:
    """Six levels a side around the standard top of a record (a tick apart)."""
    tick = record.tick_size
    bids = tuple(
        (bid_of(record) - tick * n, Decimal(2) if n else BID_QTY) for n in range(BOOK_LEVELS)
    )
    asks = tuple(
        (ask_of(record) + tick * n, Decimal(2) if n else ASK_QTY) for n in range(BOOK_LEVELS)
    )
    return bids, asks


def snapshot_of(
    record: ContractRecord, last_update_id: int = SNAPSHOT_ID, limit: int = 1000
) -> DepthSnapshot:
    """A depth snapshot of the standard book of a record (the whole of it: six levels a side)."""
    bids, asks = book_levels(record)
    return DepthSnapshot(
        last_update_id=last_update_id,
        event_ms=1_000,
        tx_ms=1_000,
        bids=bids,
        asks=asks,
        requested_limit=limit,
    )


def trading_schedule(
    now_ms: int, session_type: SessionType = SessionType.NO_TRADING
) -> TradingSchedule:
    """A schedule in which every group is in one session of ``session_type`` around ``now_ms``."""
    sessions = tuple(
        SessionState(
            group=group,
            session_type=session_type,
            start_ms=now_ms - 86_400_000,
            end_ms=now_ms + 86_400_000,
        )
        for group in SessionGroup
        if group is not SessionGroup.NONE
    )
    return TradingSchedule(sessions=sessions, fetched_utc_ns=now_ms * MS, update_ms=now_ms)


SMALL_UNIVERSE: Final = frozenset(
    {
        "BTCUSDT",
        "ETHUSDT",
        "XAUUSDT",
        "TSLAUSDT",
        "NVDAUSDT",
        "LGELECTRONICSUSDT",
        "BTCUSDC",
        "BTCUSDT_261225",
        "BTCUSDT_270326",
        "ETHUSDT_270326",
        "OMGUSDT",
        "GAIBUSDT",
        "BTCUSD_PERP",
        "BTCUSD_261225",
        "ETHUSD_PERP",
    }
)
"""The contracts of the default test hub: every family, the reference symbols, a SETTLING and a
PENDING_TRADING contract. The whole captured universe (65 contracts) is ``universe=None``; a pass
of the publisher costs time in proportion, which adds up over the many seconds the hub tests run."""


def _only(listing: Listing, universe: Collection[str] | None) -> Listing:
    """The listing reduced to the contracts named (all of them for None)."""
    if universe is None:
        return listing
    return Listing(
        venue=listing.venue,
        records=tuple(r for r in listing.records if r.symbol in universe),
        fetched_utc_ns=listing.fetched_utc_ns,
    )


@dataclass
class RestCall:
    """One call of the fake REST port."""

    name: str
    argument: Any
    at_mono_ns: int


class FakeMarketRest:
    """The seven reads of ``MarketRest`` from scripted data, with a virtual round trip.

    * ``listings`` start as the captured listings; a test replaces one to change the universe.
    * ``tops`` maps a symbol to its REST row; a symbol without a row gets the standard top with
      ``default_id``. ``extra_tops`` are rows that are not in the listing (expired contracts).
    * ``failures[name]`` is a queue of errors: the next call of that read raises the first and
      removes it; ``broken[name]`` is an error raised by EVERY call until it is removed.
    * ``offset_ns`` is the exchange clock minus the host clock (what ``fetch_server_time`` shows).
    * ``snapshot_ids[symbol]`` is the ``lastUpdateId`` of the depth snapshot of that symbol.
    """

    def __init__(
        self,
        clock: ManualClock,
        waiter: VirtualWaiter,
        round_trip_ns: int = 200 * MS,
        universe: Collection[str] | None = None,
    ) -> None:
        self.clock = clock
        self.waiter = waiter
        self.round_trip_ns = round_trip_ns
        self.listings: dict[ContractVenue, Listing] = {
            venue: _only(captured_listing(label), universe)
            for venue, label in ((ContractVenue.USD_M, "fapi"), (ContractVenue.COIN_M, "dapi"))
        }
        self.tops: dict[str, BookTop] = {}
        self.extra_tops: dict[ContractVenue, list[BookTop]] = {
            ContractVenue.USD_M: [],
            ContractVenue.COIN_M: [],
        }
        self.marks: dict[str, MarkPriceTick] = {}
        self.snapshot_ids: dict[str, int] = {}
        self.default_id = FIRST_ID
        self.offset_ns = 0
        self.schedule_type = SessionType.NO_TRADING
        self.schedule: TradingSchedule | None = None
        """A schedule to serve instead of the standard one (every group in ``schedule_type``)."""
        self.failures: dict[str, list[MarketRestError]] = {}
        self.broken: dict[str, MarketRestError] = {}
        self.listing_errors: dict[ContractVenue, MarketRestError] = {}
        """An error raised by EVERY listing read of that host until it is removed."""
        self.calls: list[RestCall] = []
        self.in_flight = 0
        self.high_water = 0
        """The most calls that were on their way at the same time."""
        self.depth_in_flight = 0
        self.depth_high_water = 0
        """The most depth snapshots that were on their way at the same time."""
        self.klines: (
            Callable[[ContractVenue, str, str, int, int | None], Awaitable[KlinePage]] | None
        ) = None
        """The script of the klines reads (task T14); None: the hub is not to read any."""

    # -- helpers for tests --------------------------------------------------------------------

    def calls_of(self, name: str) -> list[RestCall]:
        """The calls of one read, in order."""
        return [call for call in self.calls if call.name == name]

    def set_top(self, symbol: str, update_id: int, *, shift_ticks: int = 0) -> None:
        """Script the REST row of ``symbol`` (``shift_ticks`` moves it away from the standard)."""
        self.tops[symbol] = self.row(symbol, update_id, shift_ticks=shift_ticks)

    def record_of(self, symbol: str) -> ContractRecord:
        """The captured record of ``symbol``."""
        for listing in self.listings.values():
            found = listing.get(symbol)
            if found is not None:
                return found
        raise KeyError(symbol)

    def row(self, symbol: str, update_id: int, *, shift_ticks: int = 0) -> BookTop:
        """A REST row of the standard top."""
        record = self.record_of(symbol)
        shift = record.tick_size * shift_ticks
        return BookTop(
            symbol=symbol,
            bid=bid_of(record) + shift,
            bid_qty=BID_QTY,
            ask=ask_of(record) + shift,
            ask_qty=ASK_QTY,
            update_id=update_id,
            event_ms=self.clock.now_utc_ns() // MS,
            tx_ms=self.clock.now_utc_ns() // MS,
            source=DataSource.REST,
        )

    def records(self, venue: ContractVenue) -> tuple[ContractRecord, ...]:
        """The records of one host's listing."""
        return self.listings[venue].records

    # -- the port -----------------------------------------------------------------------------

    async def _enter(self, name: str, argument: Any = None) -> None:
        self.calls.append(RestCall(name, argument, self.clock.monotonic_ns()))
        self.in_flight += 1
        self.high_water = max(self.high_water, self.in_flight)
        try:
            await self.waiter.wait_until(self.clock.monotonic_ns() + self.round_trip_ns)
        finally:
            self.in_flight -= 1
        if name in self.broken:
            raise self.broken[name]
        queue = self.failures.get(name)
        if queue:
            raise queue.pop(0)

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        await self._enter("listing", venue)
        if venue in self.listing_errors:
            raise self.listing_errors[venue]
        listing = self.listings[venue]
        return Listing(venue=venue, records=listing.records, fetched_utc_ns=self.clock.now_utc_ns())

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        self.depth_in_flight += 1
        self.depth_high_water = max(self.depth_high_water, self.depth_in_flight)
        try:
            await self._enter("depth", (venue, symbol, limit))
        finally:
            self.depth_in_flight -= 1
        return snapshot_of(
            self.record_of(symbol), self.snapshot_ids.get(symbol, SNAPSHOT_ID), limit
        )

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        await self._enter("klines", (venue, symbol, timeframe, limit, end_ms))
        if self.klines is None:
            raise AssertionError("T13 reads no klines")
        return await self.klines(venue, symbol, timeframe, limit, end_ms)

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        await self._enter("book_tickers", venue)
        rows = [
            self.tops.get(record.symbol) or self.row(record.symbol, self.default_id)
            for record in self.records(venue)
        ]
        rows.extend(self.extra_tops[venue])
        return BookTopBatch(
            venue=venue, tops=tuple(rows), rejected_rows=0, fetched_utc_ns=self.clock.now_utc_ns()
        )

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        await self._enter("mark_prices", venue)
        now_ms = self.clock.now_utc_ns() // MS
        ticks = tuple(
            self.marks.get(record.symbol)
            or MarkPriceTick(
                symbol=record.symbol,
                mark=mark_of(record),
                index=mark_of(record),
                next_funding_ms=now_ms + 8 * 3_600_000,
                event_ms=now_ms - 1_000,
                source=DataSource.REST,
            )
            for record in self.records(venue)
        )
        return MarkPriceBatch(
            venue=venue, ticks=ticks, rejected_rows=0, fetched_utc_ns=self.clock.now_utc_ns()
        )

    async def fetch_trading_schedule(self) -> TradingSchedule:
        await self._enter("schedule")
        if self.schedule is not None:
            return self.schedule
        return trading_schedule(self.clock.now_utc_ns() // MS, self.schedule_type)

    async def fetch_server_time(self) -> int:
        await self._enter("time")
        return (self.clock.now_utc_ns() + self.offset_ns) // MS


# ---------------------------------------------------------------------------------------------
# Frames of the standard world
# ---------------------------------------------------------------------------------------------


def dumps(document: Any) -> str:
    """Compact JSON text, non-ASCII kept (the form of a wire frame)."""
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


def top_data(
    record: ContractRecord, update_id: int, event_ms: int, **fields: str
) -> dict[str, Any]:
    """The ``data`` of a ``bookTicker`` frame of the standard top."""
    data: dict[str, Any] = {
        "e": "bookTicker",
        "u": update_id,
        "s": record.symbol,
        "ps": record.pair,
        "b": str(bid_of(record)),
        "B": str(BID_QTY),
        "a": str(ask_of(record)),
        "A": str(ASK_QTY),
        "T": event_ms,
        "E": event_ms,
        "st": venue_tag(record),
    }
    data.update(fields)
    return data


def mark_data(record: ContractRecord, event_ms: int) -> dict[str, Any]:
    """One element of a mark price frame (the standard mark)."""
    return {
        "e": "markPriceUpdate",
        "E": event_ms,
        "s": record.symbol,
        "p": str(mark_of(record)),
        "ap": str(mark_of(record)),
        "P": str(mark_of(record)),
        "i": str(mark_of(record)),
        "r": "0.00010000",
        "T": event_ms + 8 * 3_600_000,
        "st": venue_tag(record),
    }


def depth_data(
    record: ContractRecord, event_ms: int, first: int, last: int, prev: int
) -> dict[str, Any]:
    """The ``data`` of a depth frame: one new level on each side far from the touch."""
    return {
        "e": "depthUpdate",
        "E": event_ms,
        "T": event_ms,
        "s": record.symbol,
        "ps": record.pair,
        "U": first,
        "u": last,
        "pu": prev,
        "b": [[str(bid_of(record) - record.tick_size * 50), "3"]],
        "a": [[str(ask_of(record) + record.tick_size * 50), "3"]],
        "st": venue_tag(record),
    }


# ---------------------------------------------------------------------------------------------
# The rig
# ---------------------------------------------------------------------------------------------


class QuickDriver(Driver):
    """A ``Driver`` whose ``settle`` gives the tasks ``rounds`` turns instead of the fixed 40.

    For the long scenarios: a quiet hub needs a few turns per tick, and the event loop turns are
    what the time of a long scenario is made of. Time stays deterministic with any number.
    """

    def __init__(self, clock: ManualClock, waiter: VirtualWaiter, rounds: int = 40) -> None:
        super().__init__(clock, waiter)
        self.rounds = rounds

    async def settle(self) -> None:
        for _ in range(self.rounds):
            await asyncio.sleep(0)


@dataclass
class HubRig:
    """A hub over fakes, with the handles a test needs."""

    clock: ManualClock
    waiter: VirtualWaiter
    driver: Driver
    transport: LoggingTransport
    events: list[str]
    rest: FakeMarketRest
    owned_clock: OwnedTestClock
    hub: MarketHub
    settings: MarketSettings
    policy: QualityPolicy
    sink: RecordingSink
    parts: HubParts
    config: HubConfig
    beats: int = 0
    canary_symbol: str = "BTCUSDT"

    @property
    def now_ms(self) -> int:
        """The wall clock of the test in milliseconds (the event time of a fresh frame)."""
        return self.clock.now_utc_ns() // MS

    def record(self, symbol: str) -> ContractRecord:
        """The contract record of a captured symbol."""
        return self.rest.record_of(symbol)

    def endpoint(self, key: ConnectionKey) -> FakeEndpoint:
        """The scripted endpoint of a connection key."""
        return self.transport.endpoint(target_of(key))

    def peers(self, key: ConnectionKey) -> list[FakePeer]:
        """The open connections of a key (the server side)."""
        return [peer for peer in self.endpoint(key).peers if not peer.closed]

    def push(self, key: ConnectionKey, text: str) -> None:
        """Push a frame to the open connections of ``key``."""
        for peer in self.peers(key):
            peer.push_text(text)

    # -- frames -------------------------------------------------------------------------------

    def push_marks(self, symbols: Iterable[str] | None = None) -> None:
        """Push one ``!markPrice@arr@1s`` frame (default: every TRADING symbol of both hosts)."""
        now = self.now_ms
        rows = [mark_data(record, now) for record in self._records(symbols)]
        self.push(FSTREAM_MARKET, dumps({"stream": "!markPrice@arr@1s", "data": rows}))

    def push_top(
        self, symbol: str, update_id: int, *, stream: str | None = None, **fields: str
    ) -> None:
        """Push one ``bookTicker`` row of ``symbol`` (default stream: the all-symbol one)."""
        record = self.record(symbol)
        frame = dumps(
            {
                "stream": stream or "!bookTicker",
                "data": top_data(record, update_id, self.now_ms, **fields),
            }
        )
        self.push(FSTREAM_PUBLIC, frame)

    def push_tops(self, update_id: int, symbols: Iterable[str] | None = None) -> None:
        """Push one all-symbol ``bookTicker`` row for each symbol (default: all TRADING)."""
        for record in self._records(symbols):
            self.push_top(record.symbol, update_id)

    def push_beat(self, *, marks: Iterable[str] | None = ("BTCUSDT",), market: bool = True) -> None:
        """Push a canary frame on every open link (the heartbeat of a healthy world).

        ``marks`` are the symbols whose mark price rides the array of the beat (None: all);
        ``market`` False leaves the two ``market`` links silent (the mark price stream is dead).
        """
        self.beats += 1
        if market:
            self.push_marks(marks)
        self.push_top(self.canary_symbol, 10_000 + self.beats)
        coin = self.record("BTCUSD_PERP")
        now = self.now_ms
        last = CANARY_DEPTH_BASE + self.beats
        self.rest.snapshot_ids[coin.symbol] = last
        self.push(
            DSTREAM_PUBLIC,
            dumps(
                {
                    "stream": "btcusd_perp@depth@100ms",
                    "data": depth_data(coin, now, last, last, last - 1),
                }
            ),
        )
        if market:
            self.push(
                DSTREAM_MARKET,
                dumps({"stream": "btcusd_perp@markPrice@1s", "data": mark_data(coin, now)}),
            )

    def _records(self, symbols: Iterable[str] | None) -> list[ContractRecord]:
        if symbols is None:
            return [
                record
                for venue in (ContractVenue.USD_M, ContractVenue.COIN_M)
                for record in self.rest.records(venue)
                if record.is_trading
            ]
        return [self.record(symbol) for symbol in symbols]

    # -- time ---------------------------------------------------------------------------------

    async def hold(
        self,
        seconds: float,
        *,
        step_s: float = 1,
        marks: Iterable[str] | None = None,
        market: bool = True,
    ) -> None:
        """Let ``seconds`` pass; every ``step_s`` a beat keeps the open links alive.

        ``marks`` are the symbols whose mark price is pushed with each beat (default: all);
        ``market`` False leaves the ``market`` links silent.
        """
        remaining = round(seconds * S)
        step = round(step_s * S)
        symbols = None if marks is None else tuple(marks)
        while remaining > 0:
            self.push_beat(marks=symbols, market=market)
            await self.driver.advance(min(step, remaining))
            remaining -= step

    async def boot(self, seconds: float = 12) -> None:
        """Start the hub and let it come up: listings, connections, first proofs, first verdicts."""
        await self.hub.start()
        await self.hold(seconds)


class _RestPoolArguments(TypedDict, total=False):
    rest_pool: Callable[[], Any]


def make_hub(
    *,
    settings_overrides: dict[str, Any] | None = None,
    policy_overrides: dict[str, Any] | None = None,
    round_trip_s: float = 0.2,
    candles: Any = None,
    rest_pool: Callable[[], Any] | None = None,
    universe: Collection[str] | None = SMALL_UNIVERSE,
    history: HistorySettings | None = None,
) -> HubRig:
    """A hub over fakes: captured listings, virtual time, the real catalog and decoder.

    ``universe`` names the contracts that are listed (default ``SMALL_UNIVERSE``; None: all 65
    captured ones).
    """
    clock = ManualClock(FETCHED_UTC_NS, NOW)
    waiter = VirtualWaiter(clock)
    overrides = {"book_min_levels": 3, **(settings_overrides or {})}
    settings = make_settings(**overrides)
    policy = make_policy(**(policy_overrides or {}))
    events: list[str] = []
    transport = LoggingTransport(clock, events)
    for key in ALL_KEYS:
        transport.endpoint(target_of(key))
    rest = FakeMarketRest(clock, waiter, round_trip_ns=round(round_trip_s * S), universe=universe)
    owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())
    sink = RecordingSink()
    rest_pool_arguments: _RestPoolArguments = {} if rest_pool is None else {"rest_pool": rest_pool}
    parts = HubParts(
        transport=transport,
        catalog=BinanceStreamCatalog(),
        decoder=BinanceStreamDecoder(),
        rest=owned_clock.metered,
        clock_service=owned_clock.service,
        clock=clock,
        waiter=waiter,
        jitter=FixedJitter(1.0),
        rate_sink=sink,
        candles=candles,
        **rest_pool_arguments,
        source_writer=RecordingMarketSourceWriter(),
    )
    config = HubConfig(settings=settings, policy=policy, origins=ORIGINS, history=history)
    return HubRig(
        clock=clock,
        waiter=waiter,
        driver=QuickDriver(clock, waiter),
        transport=transport,
        events=events,
        rest=rest,
        owned_clock=owned_clock,
        hub=MarketHub(parts, config),
        settings=settings,
        policy=policy,
        sink=sink,
        parts=parts,
        config=config,
    )


def run_hub(rig: HubRig, scenario: Callable[[], Any], *, check_clean: bool = True) -> None:
    """Run ``scenario`` with the hub started and stopped around it, then check nothing is left."""

    async def main() -> None:
        async with rig.hub:
            await scenario()
        if check_clean:
            assert rig.hub.live_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(main())


@dataclass
class RestWorld:
    """A fake REST port on virtual time, without a hub (for the tests of one component)."""

    clock: ManualClock
    waiter: VirtualWaiter
    driver: Driver
    rest: FakeMarketRest


def make_rest_world(round_trip_s: float = 0.2) -> RestWorld:
    """A fake REST port, a manual clock and a driver."""
    clock = ManualClock(FETCHED_UTC_NS, NOW)
    waiter = VirtualWaiter(clock)
    return RestWorld(
        clock, waiter, Driver(clock, waiter), FakeMarketRest(clock, waiter, round(round_trip_s * S))
    )


async def drive[T](driver: Driver, awaitable: Coroutine[Any, Any, T], seconds: float = 2) -> T:
    """Run ``awaitable`` as a task, move time ``seconds`` forward, and return its result."""
    task = asyncio.ensure_future(awaitable)
    await driver.seconds(seconds)
    return await task
