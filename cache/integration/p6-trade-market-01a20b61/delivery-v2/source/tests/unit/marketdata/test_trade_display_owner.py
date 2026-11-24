"""Actual Hub display job ownership across awaits, failure, recovery and cancellation."""

import asyncio
from contextlib import suppress
from decimal import Decimal

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.market_support import captured_record
from tests.unit.marketdata.hubkit import VirtualWaiter
from tests.unit.marketdata.test_trade_display import _apply, _store, _tick
from trader.marketdata.trade_display import TradeDisplaySelections
from trader.marketdata.trade_display_owner import TradeDisplayOwner, TradeDisplayParts
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.trade_display import OpenInterestRead, Ticker24hPageRead, TradeOpenInterest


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
