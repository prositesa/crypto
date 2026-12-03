"""BEFORE witness for the approved later-PRIMARY take-profit allocation rule.

The configured SIM/Risk/Exec/FULL/Desk path produces all entry and TP fills.
The two-target policy and the unused R-target ATR input are declared test DATA;
they claim neither an actual managed-facts producer nor durable TP bindings.
This original source is retained before the allocation/cursor implementation.
"""

from __future__ import annotations

import asyncio
from decimal import ROUND_DOWN, Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import make_profile
from tests.unit.service.test_simulation_account import _filled
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import frame
from trader.execution.protection import ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import Ownership
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.manage_eval import tp_ladder
from trader_domain.manage_vocab import ManageFilters, TpKind, TpTarget

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("partial", [False, True], ids=["completed-target", "partial-target"])
def test_actual_sim_primary_growth_keeps_completed_target(  # noqa: PLR0915 -- One original native entry/TP/later-entry lifetime, before the policy assertion.
    tmp_path: Path, partial: bool
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep the genuine physical prefix and its frozen policy together.
        async with simulation_case(
            tmp_path,
            first_cross=True,
            initial_depth="0.004",
            risk_fraction="0.002",
            remainder_policy=RemainderPolicy.KEEP_UNTIL_EXPIRY,
        ) as (job, intent, _source):
            cover = await _filled(job, intent)
            model = job.exchange.cores[cover.trade.key]
            instrument, clock = model.profile, job.clock
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            entry_client = cover.trade.entry_client_id
            originals = tuple(
                row for row in model.orders.values() if row.request.client_id == entry_client
            )
            assert len(originals) == 1
            assert originals[0].status is OrderStatus.PARTIALLY_FILLED
            first_read = await job.exchange.fills_since(
                instrument.key, 0, until_ms=None, deadline_ns=deadline
            )
            assert first_read.snapshot is not None
            first_fills = tuple(
                fill for fill in first_read.snapshot if fill.client_id == entry_client
            )
            assert len(first_fills) == 1
            first = first_fills[0]
            assert first.ownership is Ownership.OWN
            assert first.side is Side.BUY
            assert cover.trade.filled_quantity == first.quantity
            first_mono = cover.trade.first_fill_mono_ns
            original_deadline = cover.deadline_mono_ns
            assert cover.algo is not None
            stop_client = cover.algo.request.client_id
            stop_price = cover.trade.stop.trigger_price
            filters = ManageFilters(
                tick=instrument.price_tick,
                step=instrument.quantity_step,
                min_qty=instrument.minimum_quantity,
                min_notional=instrument.minimum_notional,
                contract_size=None,
            )
            frozen = make_profile(
                entry_price=first.price,
                stop=stop_price,
                quantity=first.quantity,
                take_profits=(
                    TpTarget(kind=TpKind.R_MULTIPLE, value=Decimal(1), fraction=Decimal("0.5")),
                    TpTarget(kind=TpKind.R_MULTIPLE, value=Decimal(2), fraction=Decimal("0.5")),
                ),
            )
            original = tp_ladder(
                frozen,
                filters,
                atr=instrument.price_tick,
                quantity=cover.trade.open_quantity,
                filled=0,
            )
            assert len(original) == len(frozen.take_profits)
            first_target, second_target = original
            assert first_target.through == 1
            assert second_target.through == len(frozen.take_profits)
            assert first_target.quantity > filters.step
            await job.protection.add_take_profit(
                cover.trade.trade_id,
                price=first_target.price,
                quantity=first_target.quantity,
            )
            assert len(cover.extras) == 1
            _store, tp_client = cover.extras[0]
            assert tp_client != entry_client
            liquidity = filters.step if partial else first_target.quantity
            await job.advance_to(clock.now_utc_ns() + NS_PER_MS, deadline_ns=deadline)
            assert model.frame is not None
            profit_mark = first_target.price + filters.tick
            job.exchange.observe(
                instrument.key,
                frame(
                    sequence=model.frame.sequence + 1,
                    now=clock.now_utc_ns(),
                    mark=str(profit_mark),
                    contract=str(profit_mark),
                    bids=((str(profit_mark), str(liquidity)),),
                    asks=((str(profit_mark + filters.tick), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            tp_read = await job.exchange.fills_since(
                instrument.key, 0, until_ms=None, deadline_ns=deadline
            )
            assert tp_read.snapshot is not None
            tp_fills = tuple(fill for fill in tp_read.snapshot if fill.client_id == tp_client)
            assert tp_fills
            assert all(
                fill.ownership is Ownership.OWN and fill.side is Side.SELL for fill in tp_fills
            )
            tp_quantity = sum((fill.quantity for fill in tp_fills), Decimal(0))
            assert tp_quantity == liquidity == cover.trade.reduced_quantity
            assert all((fill.order_id, fill.trade_id) in cover.trade.fill_ids for fill in tp_fills)
            assert cover.trade.filled_quantity == first.quantity
            if partial:
                assert tp_quantity < first_target.quantity
            else:
                assert tp_quantity == first_target.quantity

            entry_price = intent.entry_price
            assert entry_price is not None
            assert model.frame is not None
            job.exchange.observe(
                instrument.key,
                frame(
                    sequence=model.frame.sequence + 1,
                    now=clock.now_utc_ns(),
                    mark=str(entry_price),
                    contract=str(entry_price),
                    bids=((str(entry_price - 2 * filters.tick), "10"),),
                    asks=((str(entry_price - filters.tick), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            entry_read = await job.exchange.fills_since(
                instrument.key, 0, until_ms=None, deadline_ns=deadline
            )
            assert entry_read.snapshot is not None
            entry_fills = tuple(
                fill for fill in entry_read.snapshot if fill.client_id == entry_client
            )
            assert len(entry_fills) > len(first_fills)
            assert all(
                fill.side is Side.BUY and fill.ownership is Ownership.OWN for fill in entry_fills
            )
            assert sum((fill.quantity for fill in entry_fills), Decimal(0)) == (
                cover.trade.filled_quantity
            )
            growth = cover.trade.filled_quantity - first.quantity
            assert growth > first_target.quantity
            assert cover.trade.open_quantity == first.quantity + growth - tp_quantity
            assert cover.trade.open_quantity == abs(model.quantity)
            assert job.protection.cover(cover.trade.trade_id) is cover
            assert cover.status is ProtectionStatus.VERIFIED
            assert cover.algo is not None
            assert cover.algo.request.client_id == stop_client
            assert cover.trade.stop.trigger_price == frozen.stop == stop_price
            assert cover.trade.first_fill_mono_ns == first_mono
            assert cover.deadline_mono_ns == original_deadline
            assert frozen.entry_price == first.price
            assert frozen.quantity == first.quantity

            # Completion comes from the actual full order quantity joined to the
            # original planner slice. A partial fill consumes no target ordinal.
            used = 0 if partial else first_target.through
            expected: tuple[tuple[Decimal, Decimal, int], ...]
            if partial:
                half_units = (growth / filters.step / 2).to_integral_value(rounding=ROUND_DOWN)
                first_extra = half_units * filters.step
                expected = (
                    (first_target.price, first_target.quantity - tp_quantity + first_extra, 1),
                    (second_target.price, second_target.quantity + growth - first_extra, 2),
                )
            else:
                expected = ((second_target.price, second_target.quantity + growth, 2),)
            # BEFORE: the existing active-TP ladder rejects this genuine held
            # quantity above Qfirst. Its old signature has neither original
            # partial-fill allocation nor durable TP price/binding metadata.
            after = tp_ladder(
                frozen,
                filters,
                atr=instrument.price_tick,
                quantity=cover.trade.open_quantity,
                filled=used,
            )
            assert tuple((item.price, item.quantity, item.through) for item in after) == expected

    asyncio.run(scenario())
