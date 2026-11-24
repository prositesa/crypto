"""Actual Hub display job ownership across awaits, failure, recovery and cancellation."""

import asyncio
import json
from contextlib import suppress
from dataclasses import asdict, replace
from decimal import Decimal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.market_support import captured_record
from tests.unit.marketdata.hubkit import FSTREAM_MARKET, VirtualWaiter
from tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub
from tests.unit.marketdata.test_trade_display import _apply, _store, _tick
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.marketdata.session import MarketHub
from trader.marketdata.subscriptions import ConnectionKey
from trader.marketdata.trade_display import TradeDisplaySelections
from trader.marketdata.trade_display_owner import TradeDisplayOwner, TradeDisplayParts
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource, StreamKind, stream_host_for
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.trade_display import (
    OpenInterestRead,
    Ticker24hPageRead,
    TradeDisplayKind,
    TradeOpenInterest,
    TradeTicker24h,
    TradeVolumeUnit,
)


class _Waiter(VirtualWaiter):
    def __init__(self, clock: ManualClock) -> None:
        super().__init__(clock)
        self.entered = asyncio.Event()

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.entered.set()
        await super().wait_until(deadline_mono_ns)


class _Rest:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.finished = asyncio.Event()
        self.second_seed = asyncio.Event()
        self.interest_done = asyncio.Event()
        self.interest_failed = asyncio.Event()
        self.seed_calls = 0
        self.interest_calls = 0
        self.fail_interest_once = False

    async def fetch_trade_tickers_24h(self, *, venue: ContractVenue) -> Ticker24hPageRead:
        self.seed_calls += 1
        original_receipt = self.clock.monotonic_ns()
        self.started.set()
        try:
            await self.release.wait()
        finally:
            self.finished.set()
        store, _changes = _store()
        assert _apply(store, _tick())
        observed = store.ticker("BTCUSDT")
        assert observed is not None
        if self.seed_calls == 2:
            self.second_seed.set()
        return Ticker24hPageRead(
            venue=venue, ticks=(observed.ticker,), body_available_mono_ns=original_receipt
        )

    async def fetch_trade_open_interest(
        self, *, venue: ContractVenue, symbol: str
    ) -> OpenInterestRead:
        self.interest_calls += 1
        if self.fail_interest_once:
            self.fail_interest_once = False
            self.interest_failed.set()
            raise MarketRestError(
                MarketRestFault.UNREACHABLE,
                "synthetic peer unavailable",
                retry_after_ns=60 * NS_PER_S,
            )
        self.interest_done.set()
        return OpenInterestRead(
            interest=TradeOpenInterest(
                symbol=symbol, venue=venue, exchange_ms=1000, quantity=Decimal("25.125")
            ),
            body_available_mono_ns=self.clock.monotonic_ns(),
        )


async def _signal(event: asyncio.Event) -> None:
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        await event.wait()


async def _join_cancel(task: asyncio.Task[None]) -> None:
    task.cancel()
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        with suppress(asyncio.CancelledError):
            await task
    assert task.done()


def test_retired_seed_completion_never_publishes_as_the_new_serving_generation() -> None:
    async def scenario() -> None:
        clock = ManualClock(1000, 100)
        waiter = _Waiter(clock)
        store, changes = _store()
        record = captured_record("fapi", "BTCUSDT")
        selections = TradeDisplaySelections(
            clock, lambda _symbol: record, lambda: (), 1, store, lambda: None
        )
        rest = _Rest(clock)
        owner = TradeDisplayOwner(
            TradeDisplayParts(
                clock=clock,
                waiter=waiter,
                rest=rest,
                record=lambda _symbol: record,
                store=store,
                selections=selections,
                pool_room=lambda _weight: True,
            )
        )
        owner.listing_changed(ContractVenue.USD_M, clock.monotonic_ns())
        owner.adopted("fstream/market", 1, clock.monotonic_ns())
        task = asyncio.create_task(owner.run())
        try:
            await _signal(rest.started)
            clock.advance_ns(100)
            owner.adopted("fstream/market", 2, clock.monotonic_ns())
            rest.release.set()
            await _signal(rest.second_seed)
            observed = store.ticker("BTCUSDT")
            assert observed is not None
            assert observed.generation == 2
            assert observed.received_mono_ns == 200
            assert rest.seed_calls == 2
            assert all(
                change.ticker24h.generation == 2 for change, _at in changes if change.ticker24h
            )
            owner.lost("fstream/market", 1, clock.monotonic_ns())
            assert store.ticker("BTCUSDT") == observed
        finally:
            rest.release.set()
            await _join_cancel(task)
        assert waiter.parked == 0

    asyncio.run(scenario())


def test_cancel_joins_the_actual_current_blocked_seed_read() -> None:
    async def scenario() -> None:
        clock = ManualClock(1000, 100)
        waiter = _Waiter(clock)
        store, _changes = _store()
        record = captured_record("fapi", "BTCUSDT")
        selections = TradeDisplaySelections(
            clock, lambda _symbol: record, lambda: (), 1, store, lambda: None
        )
        rest = _Rest(clock)
        owner = TradeDisplayOwner(
            TradeDisplayParts(
                clock=clock,
                waiter=waiter,
                rest=rest,
                record=lambda _symbol: record,
                store=store,
                selections=selections,
                pool_room=lambda _weight: True,
            )
        )
        owner.listing_changed(ContractVenue.USD_M, clock.monotonic_ns())
        owner.adopted("fstream/market", 1, clock.monotonic_ns())
        task = asyncio.create_task(owner.run())
        try:
            await _signal(rest.started)
            assert rest.finished.is_set() is False
            assert store.ticker("BTCUSDT") is None
        finally:
            await _join_cancel(task)
        assert rest.finished.is_set()
        assert store.ticker("BTCUSDT") is None
        assert waiter.parked == 0

    asyncio.run(scenario())


def test_interest_failure_withdraws_old_value_then_recovers_only_at_actual_retry_boundary() -> None:
    async def scenario() -> None:
        clock = ManualClock(1000, 100)
        waiter = _Waiter(clock)
        store, _changes = _store()
        record = captured_record("fapi", "BTCUSDT")

        def replan() -> None:
            selections.physical_watches(())
            owner.selection_changed()

        selections = TradeDisplaySelections(
            clock, lambda _symbol: record, lambda: (), 1, store, replan
        )
        rest = _Rest(clock)
        rest.fail_interest_once = True
        owner = TradeDisplayOwner(
            TradeDisplayParts(
                clock=clock,
                waiter=waiter,
                rest=rest,
                record=lambda _symbol: record,
                store=store,
                selections=selections,
                pool_room=lambda _weight: True,
            )
        )
        borrow = selections.borrow("BTCUSDT")
        assert store.apply_open_interest(
            OpenInterestRead(
                interest=TradeOpenInterest(
                    symbol="BTCUSDT",
                    venue=ContractVenue.USD_M,
                    exchange_ms=900,
                    quantity=Decimal(20),
                ),
                body_available_mono_ns=50,
            )
        )
        task = asyncio.create_task(owner.run())
        try:
            await _signal(rest.interest_failed)
            await _signal(waiter.entered)
            assert store.open_interest("BTCUSDT") is None
            assert rest.interest_calls == 1
            clock.advance_ns(60 * NS_PER_S - 1)
            waiter.release_due()
            assert rest.interest_calls == 1
            clock.advance_ns(1)
            waiter.release_due()
            await _signal(rest.interest_done)
            observed = store.open_interest("BTCUSDT")
            assert observed is not None
            assert observed.interest.quantity == Decimal("25.125")
            assert observed.received_mono_ns == clock.monotonic_ns()
            assert rest.interest_calls == 2
        finally:
            borrow.close()
            await _join_cancel(task)
        assert waiter.parked == 0

    asyncio.run(scenario())


class _HubDisplayRest:
    """Typed public DATA reads; the real Hub owns tasks, feeds and capture clocks."""

    def __init__(self, rig: HubRig) -> None:
        self.rig = rig
        self.seed_venues: list[ContractVenue] = []

    async def fetch_trade_tickers_24h(self, *, venue: ContractVenue) -> Ticker24hPageRead:
        self.seed_venues.append(venue)
        tag = 1 if venue is ContractVenue.USD_M else 2
        unit = TradeVolumeUnit.BASE_QUOTE if tag == 1 else TradeVolumeUnit.CONTRACT_BASE
        ticks = tuple(
            TradeTicker24h(**asdict(_tick(row.symbol, tag)), venue=venue, volume_unit=unit)
            for row in self.rig.rest.records(venue)
            if row.is_trading
        )
        return Ticker24hPageRead(
            venue=venue, ticks=ticks, body_available_mono_ns=self.rig.clock.monotonic_ns()
        )

    async def fetch_trade_open_interest(
        self, *, venue: ContractVenue, symbol: str
    ) -> OpenInterestRead:
        return OpenInterestRead(
            interest=TradeOpenInterest(
                symbol=symbol, venue=venue, exchange_ms=self.rig.now_ms, quantity=Decimal(25)
            ),
            body_available_mono_ns=self.rig.clock.monotonic_ns(),
        )


def _hub_ticker_row(rig: HubRig, symbol: str, tag: int) -> dict[str, object]:
    return {
        "e": "24hrTicker",
        "E": rig.now_ms,
        "s": symbol,
        "st": tag,
        "p": "100.5",
        "P": "0.5",
        "w": "19950.25",
        "c": "20101.5",
        "Q": "2",
        "o": "20000",
        "h": "20200",
        "l": "19800",
        "v": "1000",
        "q": "20000000",
        "O": rig.now_ms - 86_400_000,
        "C": rig.now_ms,
        "F": 40,
        "L": 80,
        "n": 41,
    }


@pytest.mark.parametrize(("symbol", "tag"), [("BTCUSDT", 1), ("BTCUSD_PERP", 2)])
def test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks(
    symbol: str, tag: int
) -> None:
    rig = make_hub()
    rest = _HubDisplayRest(rig)
    rig.parts = replace(rig.parts, display_rest=rest)
    rig.hub = MarketHub(rig.parts, rig.config)

    async def scenario() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await rig.boot()
            page = rig.hub.trade_universe()
            assert set(rest.seed_venues) == {ContractVenue.USD_M, ContractVenue.COIN_M}
            assert page.rows
            assert all(row.ticker24h is not None for row in page.rows)
            assert any("!ticker@arr" in peer.subscriptions for peer in rig.peers(FSTREAM_MARKET))
            feed = rig.hub.subscribe_events(
                (MarketEventKind.DISPLAY,), None, 64, FeedPolicy.DROP_OLDEST_COUNTED
            )
            rig.push(
                FSTREAM_MARKET,
                json.dumps(
                    {
                        "stream": "!ticker@arr",
                        "data": [
                            _hub_ticker_row(rig, "BTCUSDT", 1),
                            _hub_ticker_row(rig, "BTCUSD_PERP", 2),
                        ],
                    }
                ),
            )
            await rig.driver.advance(1_000_000)
            observed = [feed.get_nowait() for _ in range(feed.pending)]
            assert {
                row.symbol
                for row in observed
                if row.display is not None and row.display.kind is TradeDisplayKind.TICKER24H
            } == {"BTCUSDT", "BTCUSD_PERP"}
            rows = {row.record.symbol: row for row in rig.hub.trade_universe().rows}
            for name in ("BTCUSDT", "BTCUSD_PERP"):
                ticker = rows[name].ticker24h
                assert ticker is not None
                assert ticker.source is DataSource.STREAM
            watched = rig.hub.watched
            borrow = rig.hub.borrow_trade_detail(symbol)
            try:
                await rig.hold(12)
                host = stream_host_for(rig.record(symbol).venue, rig.settings.coinm_host)
                key = ConnectionKey(
                    host, rig.parts.catalog.route_for(host, StreamKind.AGGREGATE_TRADE)
                )
                stream = f"{symbol.lower()}@aggTrade"
                assert any(stream in peer.subscriptions for peer in rig.peers(key))
                rig.push(
                    key,
                    json.dumps(
                        {
                            "stream": stream,
                            "data": {
                                "e": "aggTrade",
                                "E": rig.now_ms,
                                "T": rig.now_ms,
                                "s": symbol,
                                "st": tag,
                                "a": 50,
                                "p": "20101.5",
                                "q": "2",
                                "f": 40,
                                "l": 41,
                                "m": True,
                            },
                        }
                    ),
                )
                await rig.driver.advance(1_000_000)
                detail = rig.hub.trade_detail(symbol)
                assert detail is not None
                assert detail.recent_trades[-1].trade.aggregate_id == 50
                assert rig.hub.watched == watched
            finally:
                borrow.close()
                feed.close()
            detail = rig.hub.trade_detail(symbol)
            assert detail is not None
            assert detail.recent_trades == ()
            assert rig.hub.watched == watched

    run_hub(rig, scenario)
