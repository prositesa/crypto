"""Actual zero-fill STREAM ACK debt completes through original QUERY and FULL."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service.native_paper_ack_proof import assert_ack_query_full
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    import pytest

    from tests.unit.service.test_native_paper_initial_state import InitialInputs


initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_actual_zero_fill_ack_closes_its_exact_verify_debt_before_delivery_returns(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            order = actual.records.order(key)
            assert order is not None
            assert order.state is OrderState.ACKED
            assert order.cumulative_quantity == 0
            assert (
                await actual.records.pending_primary_effects(
                    deadline_ns=market_cases._deadline(actual)
                )
                == ()
            )
            cut = (await case.paper.native_flat_history()).financial
            assert cut is not None
            assert cut.fill_ids == ()
            await assert_ack_query_full(case.paper, key)

    asyncio.run(scenario())
