"""Genuine E2 PRIMARY partial fills reach the manager's original quantity contract.

SIM/Risk/Exec/Desk produces the original TradeRecord and fills. Cursor coordinates
and the manager journal ports are declared unit DATA, not native PAPER evidence.
The frozen no-TP profile chooses no TP rebasing policy.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import make_profile
from tests.unit.position.test_manager_runtime import _runtime
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import frame, profile
from trader.execution.protection import ProtectionStatus
from trader.positions.manager import ExternalFillCursor, ManagedTrade, ManagementOpeningFillCut
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_machine import OrderState
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.manage_vocab import ManageFilters
from trader_domain.risk_money import FundingModel

if TYPE_CHECKING:
    from pathlib import Path


def test_actual_later_primary_fill_updates_current_quantity_without_rewriting_first_fill(
    tmp_path: Path,
) -> None:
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
            assert cover.status is ProtectionStatus.VERIFIED
            frozen = make_profile(
                entry_price=first_fill.price,
                stop=cover.trade.stop.trigger_price,
                quantity=first_fill.quantity,
            )
            managed = ManagedTrade(
                trade_ref=trade_id,
                entry=intent,
                profile=frozen,
                funding_model=FundingModel.DISCRETE,
                filters=ManageFilters(
                    tick=instrument.price_tick,
                    step=instrument.quantity_step,
                    min_qty=instrument.minimum_quantity,
                    min_notional=instrument.minimum_notional,
                    contract_size=None,
                ),
                fill_ns=clock.now_utc_ns(),
                entry_client_id=cover.trade.entry_client_id,
            )
            manager, corrected, *_ports = _runtime()
            corrected.now = clock.now_utc_ns()
            opened = await manager.open(
                managed,
                opening_fills=ManagementOpeningFillCut(
                    cursor=ExternalFillCursor(
                        source_ref="MODEL-entry:1",
                        saved_sequence=1,
                        audit_sequence=1,
                        cumulative_quantity=cover.trade.reduced_quantity,
                    ),
                    filled_quantity=cover.trade.filled_quantity,
                    open_quantity=cover.trade.open_quantity,
                ),
            )
            original_ids = cover.trade.entry_client_ids
            first_mono = cover.trade.first_fill_mono_ns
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
            assert cover.trade.filled_quantity > opened.state.quantity
            assert cover.trade.open_quantity == abs(exchange.cores[instrument.key].quantity)
            assert cover.trade.entry_client_ids == original_ids
            assert cover.trade.first_fill_mono_ns == first_mono
            assert cover.status is ProtectionStatus.VERIFIED
            corrected.now = clock.now_utc_ns()
            # On original905 this actual no-TP case raises
            # MANAGEMENT_CURRENT_OWNED_QUANTITY_UNRECONCILED at the old predicate.
            updated = await manager.observe_external_fills(
                trade_id,
                ManagementOpeningFillCut(
                    cursor=ExternalFillCursor(
                        source_ref="MODEL-entry:2",
                        saved_sequence=2,
                        audit_sequence=2,
                        cumulative_quantity=cover.trade.reduced_quantity,
                    ),
                    filled_quantity=cover.trade.filled_quantity,
                    open_quantity=cover.trade.open_quantity,
                ),
            )
            assert updated.remaining_quantity == cover.trade.open_quantity
            assert updated.trade == opened.trade
            assert updated.trade.profile.quantity == first_fill.quantity
            assert updated.trade.profile.entry_price == first_fill.price
            assert updated.state.state_ver == opened.state.state_ver + 1

    asyncio.run(scenario())
