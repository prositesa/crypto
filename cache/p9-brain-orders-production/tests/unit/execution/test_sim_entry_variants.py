"""E12 filled/resting fixture DATA must retain distinct ids and coherent time.

Real E11/SimExchange writes are the oracle, no source fence or success stub.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.execution.e11_support import sim_entry
from tests.unit.execution.e12_support import filled_rig
from trader_domain.exchange_models import OrderStatus
from trader_domain.exchange_models import TimeInForce as Tif
from trader_domain.risk_intent import TimeInForce

if TYPE_CHECKING:
    from typing import Literal


def test_cached_filled_and_resting_entries_keep_their_own_approval_and_venue_history() -> None:
    filled_intent, filled_approval, _ = sim_entry(0)
    resting_intent, resting_approval, _ = sim_entry(0, resting=True)
    assert filled_intent.intent_id != resting_intent.intent_id
    assert filled_approval.time_in_force is TimeInForce.IOC
    assert resting_approval.time_in_force is TimeInForce.GTC
    assert sim_entry(0)[:2] == (filled_intent, filled_approval)
    seeds: tuple[Literal["filled", "resting"], ...] = ("filled", "resting", "filled", "resting")
    for seed in seeds:
        rig = filled_rig(entry_seed=seed)
        core = rig.venue.cores[rig.binding.trade.key]
        (order,) = core.own_orders()
        assert len(rig.executed("submit_order")) == 1
        if seed == "filled":
            assert rig.binding.intent_id == filled_intent.intent_id
            assert order.request.tif is Tif.IOC
            assert order.status is OrderStatus.FILLED
            assert rig.fills
            assert rig.position().signed_quantity > 0
        else:
            assert rig.binding.intent_id == resting_intent.intent_id
            assert order.request.tif is Tif.GTD
            assert order.request.good_till_date_ms is not None
            assert order.request.good_till_date_ms > rig.clock.now_utc_ns() // 1_000_000
            assert order.status is OrderStatus.NEW, order.expiry_reason
            assert not rig.fills
            assert rig.position().signed_quantity == 0
