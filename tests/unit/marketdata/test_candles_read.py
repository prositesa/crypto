"""FN1 integration with genuine CandleStore/KlinePage constructors, scripted public reads.

Prices are synthetic fixtures. No live exchange, wall clock, sleep, second hub,
production mutation, private store edit or fabricated market-source publication.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.marketdata.candle_store import CandleSettings, CandleStore, ExchangeNow
from trader.marketdata.candles_read import (
    CandleReadBinding,
    CandleReadPage,
    CandleReadService,
    CandleReadUnavailableError,
)
from trader_domain.admin_wire import MarketCandlesRequest
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault
from trader_domain.portal_candle_reads import DEFAULT_CHART_POLICY, ChartReadPolicy, RateCapped
from trader_domain.venues import InstrumentKey

MINUTE = 60_000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


def bar(opened: int, *, timeframe: Timeframe = Timeframe.M1, price: str = "100") -> KlineBar:
    value = Decimal(price)
    return KlineBar(
        open_time_ms=opened,
        close_time_ms=opened + timeframe.milliseconds - 1,
        open=value,
        high=value,
        low=value,
        close=value,
        volume=Decimal(1),
        quote_volume=value,
        trades=1,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
    )


def request(
    *, before: int | None = 3 * MINUTE, limit: int = 2, symbol: str = "BTCUSDT"
) -> MarketCandlesRequest:
    return MarketCandlesRequest(
        v=1,
        request_id="chart-1",
        verb="market.candles",
        symbol=symbol,
        tf=Timeframe.M1,
        before_ms=before,
        limit=limit,
    )


@dataclass
class Exchange:
    current: ExchangeNow | None = field(default_factory=lambda: ExchangeNow(10 * MINUTE, 0))

    def read(self) -> ExchangeNow | None:
        return self.current


class ScriptedRest:
    """Only the original MarketRest.fetch_klines signature; every call is observed."""

    def __init__(self, clock: ManualClock, exchange: Exchange, *, price: str = "100") -> None:
        self.clock, self.exchange, self.price = clock, exchange, price
        self.calls: list[tuple[ContractVenue, str, str, int, int | None]] = []
        self.response: KlinePage | None = None
        self.error: BaseException | None = None
        self.block: asyncio.Event | None = None
        self.started: asyncio.Queue[None] = asyncio.Queue()
        self.on_return: Callable[[], None] | None = None

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        self.calls.append((venue, symbol, timeframe, limit, end_ms))
        self.started.put_nowait(None)
        if self.block is not None:
            await self.block.wait()
        if self.error is not None:
            raise self.error
        answer = self.response or self.answer(venue, symbol, timeframe, limit, end_ms)
        if self.on_return is not None:
            self.on_return()
        return answer

    def answer(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        now = self.exchange.current
        if now is None:
            raise RuntimeError("the fixture needs its exchange time to make a REST page")
        frame = Timeframe(timeframe)
        length = frame.milliseconds
        newest = min(now.now_ms, now.now_ms if end_ms is None else end_ms) // length * length
        raw = tuple(
            bar(opened, timeframe=frame, price=self.price)
            for opened in range(max(0, newest - (limit - 1) * length), newest + 1, length)
        )
        closed = tuple(row for row in raw if row.close_time_ms <= now.now_ms - now.uncertainty_ms)
        return KlinePage(
            venue=venue,
            symbol=symbol,
            interval=timeframe,
            bars=closed,
            forming_dropped=len(raw) != len(closed),
            requested_limit=limit,
            end_ms=end_ms,
            fetched_utc_ns=self.clock.now_utc_ns(),
        )


@dataclass
class World:
    clock: ManualClock
    exchange: Exchange
    store: CandleStore
    rest: ScriptedRest
    service: CandleReadService
    instrument: InstrumentKey

    @property
    def deadline(self) -> int:
        return self.clock.monotonic_ns() + WAIT_NS

    def history(self, *opened: int) -> tuple[Candle, ...]:
        candles = tuple(
            Candle.from_bar(
                symbol=self.instrument.symbol,
                timeframe=Timeframe.M1,
                kind=CandleKind.TRADE,
                source=CandleSource.REST,
                bar=bar(at),
                closed=True,
            )
            for at in opened
        )
        self.store.add_history(self.instrument.symbol, Timeframe.M1, candles)
        return candles


def world(
    *,
    key: InstrumentKey = KEY,
    reference: str = "BTCUSDT",
    policy: ChartReadPolicy = DEFAULT_CHART_POLICY,
) -> World:
    # Host UTC, monotonic origin and exchange time are deliberately different domains.
    clock = ManualClock(9_000_000 * NS_PER_MS, 123_000 * NS_PER_MS)
    exchange = Exchange()
    store = CandleStore(
        clock,
        CandleSettings(min_days=30, bar_close_grace_ms=8_000, volume_tolerance=Decimal("0.001")),
        exchange.read,
    )
    store.track(key.symbol, key.segment, Decimal("0.1"))
    rest = ScriptedRest(clock, exchange)
    binding = CandleReadBinding(key, reference, store, cast("MarketRest", rest), exchange.read)
    service = CandleReadService(clock, (binding,), policy=policy)
    return World(clock, exchange, store, rest, service, key)


def test_original_store_complete_page_is_first_and_before_is_exclusive() -> None:
    w = world()
    held = w.history(0, MINUTE, 2 * MINUTE, 3 * MINUTE)

    async def run() -> None:
        result = await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert result.candles == held[1:3]
        assert result.as_of_utc_ns == w.clock.now_utc_ns()
        assert w.rest.calls == []
        assert w.service.cached_pages == 0

    asyncio.run(run())


@pytest.mark.parametrize("opened", [(MINUTE,), (0, 2 * MINUTE)])
def test_short_or_gapped_local_window_uses_original_data_rest(opened: tuple[int, ...]) -> None:
    w = world()
    w.history(*opened)

    async def run() -> None:
        result = await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert [row.open_time_ms for row in result.candles] == [MINUTE, 2 * MINUTE]
        assert w.rest.calls == [(ContractVenue.USD_M, "BTCUSDT", "1m", 2, 3 * MINUTE - 1)]
        # Browsing never adds fetched bars to the original market owner.
        assert tuple(row.open_time_ms for row in w.store.closed("BTCUSDT", Timeframe.M1)) == opened

    asyncio.run(run())


def test_original_universe_reference_maps_to_actual_okx_symbol_without_conversion() -> None:
    key = InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
    w = world(key=key)

    async def run() -> None:
        result = await w.service.read(key, request(), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert {row.symbol for row in result.candles} == {"BTC-USDT-SWAP"}
        assert w.rest.calls[0][:2] == (ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
        with pytest.raises(ValueError, match="does not match"):
            await w.service.read(key, request(symbol="ETHUSDT"), deadline_ns=w.deadline)
        assert len(w.rest.calls) == 1

    asyncio.run(run())


def test_wrong_store_venue_cannot_supply_another_venues_bars() -> None:
    w = world()
    w.history(MINUTE, 2 * MINUTE)
    other = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    binding = CandleReadBinding(
        other, "BTCUSDT", w.store, cast("MarketRest", w.rest), w.exchange.read
    )
    service = CandleReadService(w.clock, (binding,))

    async def run() -> None:
        await service.read(other, request(), deadline_ns=w.deadline)
        assert w.rest.calls[0][0] is ContractVenue.BYBIT_LINEAR

    asyncio.run(run())


def test_global_namespaced_lru_reuses_then_evicts_across_venues() -> None:
    w = world()
    other = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    second = ScriptedRest(w.clock, w.exchange, price="200")
    sources = (
        CandleReadBinding(KEY, "BTCUSDT", None, cast("MarketRest", w.rest), w.exchange.read),
        CandleReadBinding(other, "BTCUSDT", None, cast("MarketRest", second), w.exchange.read),
    )
    service = CandleReadService(w.clock, sources, policy=ChartReadPolicy(page_cache=2))

    async def read(key: InstrumentKey, before: int = MINUTE) -> CandleReadPage:
        result = await service.read(key, request(before=before, limit=1), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        return result

    async def run() -> None:
        assert (await read(KEY)).candles[0].close == Decimal(100)
        assert (await read(other)).candles[0].close == Decimal(200)
        await read(KEY)  # refresh the first venue globally
        await read(KEY, 2 * MINUTE)  # evict the other venue's page
        assert (await read(other)).candles[0].close == Decimal(200)
        assert len(w.rest.calls) == 2
        assert len(second.calls) == 2
        assert service.cached_pages == 2

    asyncio.run(run())


@pytest.mark.parametrize("before", [None, 10 * MINUTE + 1])
def test_newest_or_open_page_is_fetched_again_and_never_cached(before: int | None) -> None:
    w = world()

    async def run() -> None:
        for _ in range(2):
            await w.service.read(KEY, request(before=before), deadline_ns=w.deadline)
        assert len(w.rest.calls) == 2
        assert w.service.cached_pages == 0

    asyncio.run(run())


def test_uncertainty_keeps_the_edge_bar_out_of_closed_history() -> None:
    w = world()
    w.exchange.current = ExchangeNow(3 * MINUTE - 1, 1)
    w.history(MINUTE, 2 * MINUTE)

    async def run() -> None:
        result = await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert [row.open_time_ms for row in result.candles] == [MINUTE]
        assert len(w.rest.calls) == 1
        assert w.service.cached_pages == 0

    asyncio.run(run())


def test_unknown_clock_or_absent_normalized_source_is_explicitly_unavailable() -> None:
    w = world()
    no_rest = CandleReadService(
        w.clock, (CandleReadBinding(KEY, "BTCUSDT", w.store, None, w.exchange.read),)
    )

    async def run() -> None:
        with pytest.raises(CandleReadUnavailableError, match="normalized"):
            await no_rest.read(KEY, request(), deadline_ns=w.deadline)
        w.exchange.current = None
        with pytest.raises(CandleReadUnavailableError, match="clock"):
            await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert w.rest.calls == []

    asyncio.run(run())


def test_failed_fetch_keeps_its_charge_without_retry() -> None:
    w = world(policy=ChartReadPolicy(weight_per_min=5))
    w.rest.error = MarketRestError(MarketRestFault.TIMEOUT, "scripted timeout")

    async def run() -> None:
        with pytest.raises(MarketRestError, match="scripted timeout"):
            await w.service.read(KEY, request(limit=1000), deadline_ns=w.deadline)
        refusal = await w.service.read(KEY, request(limit=1000), deadline_ns=w.deadline)
        assert isinstance(refusal, RateCapped)
        assert refusal.retry_after_ms == MINUTE
        assert len(w.rest.calls) == 1

    asyncio.run(run())


def test_concurrent_clients_share_the_actual_global_cap_and_cancel_retains_charges() -> None:
    w = world()

    async def run() -> None:
        w.rest.block = asyncio.Event()
        pending: list[asyncio.Task[CandleReadPage | RateCapped]] = []
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            try:
                for _ in range(24):  # 24 original heavy pages consume the shared 120 weight.
                    pending.append(
                        asyncio.create_task(
                            w.service.read(KEY, request(limit=1000), deadline_ns=w.deadline)
                        )
                    )
                    await w.rest.started.get()
                refusal = await w.service.read(KEY, request(limit=1000), deadline_ns=w.deadline)
                assert isinstance(refusal, RateCapped)
                assert len(w.rest.calls) == 24
            finally:
                for task in pending:
                    task.cancel()
                outcomes = await asyncio.gather(*pending, return_exceptions=True)
                assert all(isinstance(outcome, asyncio.CancelledError) for outcome in outcomes)
            assert isinstance(
                await w.service.read(KEY, request(limit=1000), deadline_ns=w.deadline), RateCapped
            )
            assert w.service.cached_pages == 0

    asyncio.run(run())


def test_expired_caller_has_no_fetch_and_late_completed_page_is_retained() -> None:
    w = world()

    async def run() -> None:
        with pytest.raises(TimeoutError, match="expired"):
            await w.service.read(KEY, request(), deadline_ns=w.clock.monotonic_ns())
        assert w.rest.calls == []
        w.rest.on_return = lambda: w.clock.advance_ns(WAIT_NS + 1)
        with pytest.raises(TimeoutError, match="expired"):
            await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert w.service.cached_pages == 1
        result = await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert len(w.rest.calls) == 1

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["venue", "symbol", "frame", "limit", "end", "gap", "forming"])
def test_rest_identity_gaps_and_unclosed_rows_are_never_a_cached_success(fault: str) -> None:
    w = world()
    answer = w.rest.answer(ContractVenue.USD_M, "BTCUSDT", "1m", 2, 3 * MINUTE - 1)
    if fault == "venue":
        answer = replace(answer, venue=ContractVenue.BYBIT_LINEAR)
    elif fault == "symbol":
        answer = replace(answer, symbol="ETHUSDT")
    elif fault == "frame":
        answer = replace(answer, interval="1h")
    elif fault == "limit":
        answer = replace(answer, requested_limit=3)
    elif fault == "end":
        answer = replace(answer, end_ms=3 * MINUTE)
    elif fault == "gap":
        answer = replace(answer, bars=(bar(0), bar(2 * MINUTE)))
    else:
        answer = replace(answer, bars=(bar(10 * MINUTE),))
    w.rest.response = answer

    async def run() -> None:
        with pytest.raises(CandleReadUnavailableError, match="REST"):
            await w.service.read(KEY, request(), deadline_ns=w.deadline)
        assert len(w.rest.calls) == 1
        assert w.service.cached_pages == 0

    asyncio.run(run())


def test_epoch_boundary_is_empty_without_a_negative_rest_request() -> None:
    w = world()

    async def run() -> None:
        result = await w.service.read(KEY, request(before=0), deadline_ns=w.deadline)
        assert isinstance(result, CandleReadPage)
        assert result.candles == ()
        assert w.rest.calls == []

    asyncio.run(run())
