"""Actual native market composition on captured HTTP and scripted stream seams.

The real bundle owns the repository, clock source, market client and meter. No
test can donate a frame, completion, repository or market backend to the bridge.
The hub is deliberately not started: individual real producer terminals are
driven explicitly, without a network or background task.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, cast

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.domain.market_support import FETCHED_UTC_NS
from tests.unit.marketdata.hubkit import (
    ORIGINS,
    Driver,
    FixedJitter,
    LoggingTransport,
    RecordingSink,
    VirtualWaiter,
    target_of,
)
from tests.unit.marketdata.support import NOW, make_policy, make_settings, run_async
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.test_memory_store import _case, _unit
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.marketdata.history import HistorySettings
from trader.marketdata.publisher import CandleFactsSource
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.memory_store import Committed
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_source import MarketSourceFrame
from trader_domain.risk_reservations import empty_ledger

USD = ContractVenue.USD_M
COIN = ContractVenue.COIN_M
BTC = "BTCUSDT"
ETH = "ETHUSDT"


@dataclass
class NativeWorld:
    """One complete fixed graph; public originals remain inspection only."""

    clock: ManualClock
    http: ScriptedTransport
    streams: LoggingTransport
    bundle: BinanceClockBundle
    source: BinanceMarketSource
    hub: MarketHub
    parts: HubParts
    config: HubConfig
    case: FamilyCase

    def capture(self) -> MarketSourceFrame:
        """Read actual owned historical values, never infer completeness."""
        frame = self.source.reader.capture()
        assert frame is not None
        return frame

    def load(self) -> None:
        """Execute actual HTTP parsing and the real listing composite."""

        async def read() -> None:
            assert await self.hub._universe.read_once(USD)
            assert await self.hub._universe.read_once(COIN)

        run_async(read())

    def financial_commit(self) -> Committed:
        """Publish one genuinely evaluated, verified and context-bound entry."""
        result = self.bundle.repository.commit(_unit(self.bundle.repository, self.case))
        assert isinstance(result, Committed)
        return result

    def finance(self) -> tuple[object, ...]:
        """Include every actual financial child, not only the audit head."""
        repo = self.bundle.repository
        root = repo._capture_root()
        return (
            {book: repo.read(book) for book in root.books},
            {key: repo.lookup(item.request) for key, item in root.receipts.items()},
            {key: repo.load_context(key) for key in root.contexts},
            tuple(root.records),
        )


def listing_body(label: str, *, include_session_groups: bool = False) -> bytes:
    """A small original captured subset, retaining complete native rows."""
    document: dict[str, Any] = json.loads(raw_body(f"exchange_info_{label}.json"))
    wanted = {BTC, ETH, "BTCUSD_PERP", "ETHUSD_PERP", "OMGUSDT"}
    if include_session_groups and label == "fapi":
        for group in ("EQUITY", "COMMODITY", "KR_EQUITY", "HK_EQUITY", "CN_EQUITY", "FX"):
            wanted.add(
                next(
                    row["symbol"]
                    for row in document["symbols"]
                    if row.get("underlyingType") == group and row["status"] == "TRADING"
                )
            )
    document["symbols"] = [row for row in document["symbols"] if row["symbol"] in wanted]
    assert document["symbols"]
    return json.dumps(document, separators=(",", ":")).encode("ascii")


def native_world(
    *,
    history: HistorySettings | None = None,
    candles: CandleFactsSource | None = None,
    bind: bool = True,
    include_session_groups: bool = False,
) -> NativeWorld:
    """Build native collaborators without I/O, startup or donated authority."""
    clock = ManualClock(FETCHED_UTC_NS, start_monotonic_ns=NOW)
    http = ScriptedTransport(clock, uplink_ns=500_000, downlink_ns=500_000)
    http.respond_time()
    http.on("/fapi/v1/tradingSchedule", response(raw_body("trading_schedule.json")))
    for label, prefix in (("fapi", "/fapi"), ("dapi", "/dapi")):
        http.on(
            f"{prefix}/v1/exchangeInfo",
            response(listing_body(label, include_session_groups=include_session_groups)),
        )
        http.on(f"{prefix}/v1/ticker/bookTicker", response(raw_body(f"book_tickers_{label}.json")))
    settings = BinanceReadSettings(
        futures_origin="https://native-market.example.invalid",
        coin_m_origin="https://native-coin.example.invalid",
        clock_policy=ClockOffsetPolicy(sample_count=3),
        sync_clock_on_connect=False,
    )
    case = _case()
    bundle = BinanceClockBundle(
        settings=settings,
        transport=http,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=(case[3],),
        ledgers=(empty_ledger(case[0].book),),
    )
    source = build_binance_market_source(bundle)
    streams = LoggingTransport(clock, [])
    parts = HubParts(
        transport=streams,
        catalog=BinanceStreamCatalog(),
        decoder=BinanceStreamDecoder(),
        rest=bundle.metered_rest,
        clock_service=bundle.service,
        clock=clock,
        waiter=VirtualWaiter(clock),
        jitter=FixedJitter(1.0),
        rate_sink=RecordingSink(),
        candles=candles,
        source_writer=source.writer,
    )
    config = HubConfig(
        settings=make_settings(),
        policy=make_policy(),
        origins=ORIGINS,
        history=history,
    )
    hub = MarketHub(parts, config)
    if bind:
        source.bind(hub)
    return NativeWorld(clock, http, streams, bundle, source, hub, parts, config, case)


@asynccontextmanager
async def native_connections(world: NativeWorld) -> AsyncIterator[Driver]:
    """Drive the actual fixed supervisor/reader/subscriber against scripted peers.

    No replacement Connection, watch, counter, operation or report is supplied
    by a test. Endpoint replies go through the real control ledger and decoder.
    """
    world.hub.watch((BTC,))
    for key in world.hub._supervisor._runners:
        world.streams.endpoint(target_of(key))
    driver = Driver(world.clock, cast("VirtualWaiter", world.parts.waiter))
    await world.hub._supervisor.start()
    try:
        await driver.seconds(3)
        yield driver
    finally:
        await world.hub._supervisor.stop()
        await world.streams.aclose()
