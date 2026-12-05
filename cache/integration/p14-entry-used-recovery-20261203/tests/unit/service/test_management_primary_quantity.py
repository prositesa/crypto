"""Actual later PRIMARY fills must fit management without rewriting first-fill policy.

The execution path is the existing configured SIM/Risk/Exec/FULL/Desk composition.
The empty TP policy is explicit test DATA: this control makes no TP sizing choice.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import make_profile
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import frame, profile
from trader.execution.protection import ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_machine import OrderState
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.manage_eval import tp_ladder
from trader_domain.manage_vocab import ManageFilters

if TYPE_CHECKING:
    from pathlib import Path


def test_later_owned_primary_fill_keeps_first_fill_profile_manageable(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with simulation_case(
            tmp_path,
            first_cross=True,
            initial_depth="0.001",
            risk_fraction="0.002",
            remainder_policy=RemainderPolicy.KEEP_UNTIL_EXPIRY,
        ) as (job, intent, _source):
            clock, exchange = job.clock, job.exchange
            price = intent.entry_price
            assert price is not None
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            first = await job.submit(intent, deadline_ns=deadline)
            assert first.report.order_state is OrderState.PARTIALLY_FILLED
            trade_id = "trd_" + intent.intent_id.removeprefix("ti_")
            cover = job.protection.cover(trade_id)
            instrument = profile()
            first_fill = exchange.cores[instrument.key].fills[0]
            assert first_fill.quantity == cover.trade.filled_quantity == Decimal("0.001")
            assert cover.status is ProtectionStatus.VERIFIED
            frozen = make_profile(
                entry_price=first_fill.price,
                stop=cover.trade.stop.trigger_price,
                quantity=first_fill.quantity,
            )
            first_mono = cover.trade.first_fill_mono_ns
            original_deadline = cover.deadline_mono_ns
            filters = ManageFilters(
                tick=instrument.price_tick,
                step=instrument.quantity_step,
                min_qty=instrument.minimum_quantity,
                min_notional=instrument.minimum_notional,
                contract_size=None,
            )

            await job.advance_to(clock.now_utc_ns() + NS_PER_MS, deadline_ns=deadline)
            exchange.observe(
                instrument.key,
                frame(
                    sequence=2,
                    now=clock.now_utc_ns(),
                    mark=str(price),
                    contract=str(price),
                    bids=((str(price - 1), "10"),),
                    asks=((str(price - instrument.price_tick), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            assert job.protection.cover(trade_id) is cover
            assert len(cover.trade.fill_ids) >= 2
            assert cover.trade.filled_quantity > frozen.quantity
            assert cover.trade.open_quantity == abs(exchange.cores[instrument.key].quantity)
            assert cover.trade.first_fill_mono_ns == first_mono
            assert cover.deadline_mono_ns == original_deadline
            assert cover.status is ProtectionStatus.VERIFIED

            # This actual position needs management even with no TP targets. Its first-fill
            # profile is unchanged; no new entry/ADD, average price or TP basis is invented.
            assert (
                tp_ladder(
                    frozen,
                    filters,
                    atr=instrument.price_tick,
                    quantity=cover.trade.open_quantity,
                    filled=0,
                )
                == ()
            )

    asyncio.run(scenario())
