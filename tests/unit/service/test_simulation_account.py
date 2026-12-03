"""SIM account DATA comes from actual configured orders/fills, never a Risk grant."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import frame
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.protection import ProtectionStatus
from trader.sys.service.simulation_account import SimulationAccountReader
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader.execution.protection import Cover
    from trader.sys.service.tool_simulation import ConfiguredSimulationJob


def _deadline(job: ConfiguredSimulationJob) -> int:
    return job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


async def _filled(job: ConfiguredSimulationJob, entry: TradeIntent) -> Cover:
    result = await job.submit(entry, deadline_ns=_deadline(job))
    assert result.verdict is not None
    cover = job.protection.cover("trd_" + entry.intent_id.removeprefix("ti_"))
    assert cover.status is ProtectionStatus.VERIFIED
    assert cover.trade.open_quantity > 0
    return cover


async def _stop_flat(job: ConfiguredSimulationJob, cover: Cover) -> None:
    model = job.exchange.cores[cover.trade.key]
    assert model.frame is not None
    tick = model.profile.price_tick
    mark = cover.trade.stop.trigger_price - tick
    job.exchange.observe(
        cover.trade.key,
        frame(
            sequence=model.frame.sequence + 1,
            now=job.clock.now_utc_ns() + NS_PER_MS,
            mark=str(mark),
            contract=str(mark),
            bids=((str(mark - tick), "10"),),
            asks=((str(mark + tick), "10"),),
        ),
    )
    assert model.quantity == 0
    await job.advance_to(job.clock.now_utc_ns(), deadline_ns=_deadline(job))
    assert await job.protection.verify(cover.trade.trade_id) is ProtectionStatus.FLAT
    assert cover.trade.open_quantity == 0


def test_new_protected_trade_keeps_ownership_after_actual_prior_trade_went_flat(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, entry, _source):
            prior = await _filled(job, entry)
            model = job.exchange.cores[prior.trade.key]
            assert model.frame is not None
            mark, tick = model.frame.mark_price, model.profile.price_tick
            await _stop_flat(job, prior)
            assert model.frame is not None
            job.exchange.observe(
                prior.trade.key,
                frame(
                    sequence=model.frame.sequence + 1,
                    now=job.clock.now_utc_ns() + NS_PER_MS,
                    mark=str(mark),
                    contract=str(mark),
                    bids=((str(mark - tick), "10"),),
                    asks=((str(mark), "10"),),
                ),
            )
            document = entry.model_dump(mode="python")
            document["intent_id"] = entry.intent_id[:-1] + (
                "0" if not entry.intent_id.endswith("0") else "1"
            )
            second = TradeIntent.model_validate(document, strict=True)
            current = await _filled(job, second)
            assert current.trade.trade_id != prior.trade.trade_id
            assert job.exchange.cores[current.trade.key] is model
            assert (
                len(
                    {
                        order.request.client_id
                        for order in model.orders.values()
                        if order.executed_quantity > 0 and not order.request.reduce_only
                    }
                )
                == 2
            )
            account = await SimulationAccountReader(job.exchange, job.protection).capture(
                deadline_ns=_deadline(job)
            )
            assert account is not None
            position = account.position(current.trade.key)
            assert position is not None
            assert position.trade_ref == current.trade.trade_id
            assert position.stop_price == current.trade.stop.trigger_price
            assert account.reconciled is False
            assert account.pools == ()

    asyncio.run(scenario())


def test_same_model_position_stop_and_collateral_are_read_without_inventing_pool(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, entry, _source):
            cover = await _filled(job, entry)
            model = job.exchange.cores[cover.trade.key]
            reader = SimulationAccountReader(job.exchange, job.protection)
            assert reader.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
            account = await reader.capture(deadline_ns=_deadline(job))
            assert account is not None
            position = account.position(cover.trade.key)
            assert position is not None
            assert position.quantity == abs(model.quantity)
            assert position.entry_price == model.entry_price
            assert position.isolated_wallet == model.export_state().collateral
            assert position.leverage == model.leverage
            assert position.trade_ref == cover.trade.trade_id
            assert position.stop_price == cover.trade.stop.trigger_price
            assert account.as_of_utc_ns == job.clock.now_utc_ns()
            assert account.durable is False
            assert account.reconciled is False
            assert account.pools == ()
            assert account.modes.trading_locked is None
            assert reader.account(RiskBook.SIMULATION, VenueId.BINANCE) == account
            assert reader.account(RiskBook.LIVE, VenueId.BINANCE) is None
            assert reader.account(RiskBook.SIMULATION, VenueId.OKX) is None
            balance = await job.exchange.balances(deadline_ns=_deadline(job))
            assert balance.snapshot is not None
            assert balance.snapshot[0].wallet_balance > 0
            assert balance.snapshot[0].available_balance is None

    asyncio.run(scenario())


def test_actual_unavailable_read_clears_previous_account_instead_of_reusing_it(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, entry, _source):
            await _filled(job, entry)
            reader = SimulationAccountReader(job.exchange, job.protection)
            assert await reader.capture(deadline_ns=_deadline(job)) is not None
            # The configured script owner changes its actual model's fault
            # schedule under its existing ownership, without holding it over I/O.
            async with job.ownership:
                job.exchange.faults = FaultScript(
                    (Fault(FaultKind.CONNECT_FAIL, "positions", 0, None),)
                )
            assert await reader.capture(deadline_ns=_deadline(job)) is None
            assert reader.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
            assert job.exchange.faults.remaining == ()
            assert await reader.capture(deadline_ns=_deadline(job)) is not None

    asyncio.run(scenario())


def test_real_working_entry_is_not_reported_as_an_empty_order_book(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, initial_depth="0") as (job, entry, _source):
            await job.submit(entry, deadline_ns=_deadline(job))
            reader = SimulationAccountReader(job.exchange, job.protection)
            account = await reader.capture(deadline_ns=_deadline(job))
            assert account is not None
            assert account.positions == ()
            orders = await job.exchange.working_orders(None, deadline_ns=_deadline(job))
            assert orders.snapshot is not None
            assert len(orders.snapshot) == 1
            assert len(account.working_entries) == 1
            actual = orders.snapshot[0]
            working = account.working_entries[0]
            assert working.client_order_id == actual.client_id
            assert working.quantity == actual.quantity - actual.executed_quantity
            assert working.price == actual.price
            assert working.trade_ref is None
            assert entry.protection is not None
            assert entry.protection.stop is not None
            assert working.stop_price == entry.protection.stop.trigger_price

    asyncio.run(scenario())


def test_actual_model_stop_fill_overrides_the_old_desk_quantity_without_a_flat_fallback(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, entry, _source):
            cover = await _filled(job, entry)
            reader = SimulationAccountReader(job.exchange, job.protection)
            assert await reader.capture(deadline_ns=_deadline(job)) is not None
            model = job.exchange.cores[cover.trade.key]
            assert model.frame is not None
            mark = cover.trade.stop.trigger_price - model.profile.price_tick
            job.exchange.observe(
                cover.trade.key,
                frame(
                    sequence=model.frame.sequence + 1,
                    now=job.clock.now_utc_ns() + NS_PER_MS,
                    mark=str(mark),
                    contract=str(mark),
                    bids=((str(mark - model.profile.price_tick), "10"),),
                    asks=((str(mark + model.profile.price_tick), "10"),),
                ),
            )
            assert model.quantity == 0
            assert cover.trade.open_quantity > 0  # Desk has not consumed that original fill yet.
            account = await reader.capture(deadline_ns=_deadline(job))
            assert account is not None
            assert account.positions == ()
            assert account.reconciled is False

    asyncio.run(scenario())
