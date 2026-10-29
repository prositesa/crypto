"""Side observations outside the 16 findings (scratch, never committed)."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.sim import NOW, frame, order, profile
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.outcomes import OutcomeClass, classify_write_outcome
from trader_domain.venue_ports import DispatchToken

D = Decimal


def test_side_exchange_observe_refusal_leaves_clock_where() -> None:
    p = profile(fee="0")
    settings = SimSettings(
        scope=p.capabilities.scope, profiles=(p,),
        capital=(SimCapital(key=p.key, wallet=D(200000), isolated_collateral=D(200000),
                            leverage=5),),
        dual_side_position=False, multi_assets_margin=False, closed_client_id_reusable=False,
    )
    ex = SimExchange(settings, ManualClock(NOW), FaultScript(()))
    ex.observe(p.key, frame(mark="1000", contract="1000", bids=(("1000", "1000"),),
                            asks=(("1001", "1000"),)))
    req = order(p, quantity="990", side=Side.SELL)
    asyncio.run(ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=10**15))
    core = ex.cores[p.key]
    assert core.quantity == -990
    with pytest.raises(ValueError):
        ex.observe(p.key, frame(sequence=2, now=NOW + 1, mark="1153", contract="1153",
                                bids=(("1152", "1000"),), asks=(("1154", "1000"),)))
    print("SIDE_CLOCK_AFTER_REFUSED_FRAME", ex.clock.now_utc_ns() - NOW,
          "core_frame_seq", core.frame.sequence if core.frame else None,
          "core_last_time_delta", core._last_time - NOW)


def test_side_coinm_4116_class() -> None:
    out = classify_write_outcome(segment=ContractVenue.COIN_M, http_status=400,
                                 exchange_code=-4116, message="dup")
    print("SIDE_COINM_4116", out.outcome_class, out.rule)
    assert out.outcome_class is not OutcomeClass.REJECTED


def test_side_coinm_sim_duplicate_answer() -> None:
    from tests.unit.sim import simulation

    ex, p = simulation(supplied_profile=profile(inverse=True))
    req = order(p, price="98", tif=TimeInForce.GTC)
    first = asyncio.run(ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=10**15))
    again = asyncio.run(ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=10**15))
    print("SIDE_COINM_SIM_DUP", first.outcome.outcome_class, again.outcome.outcome_class,
          again.outcome.exchange_code)
    assert sum(c.executed for c in ex.log if c.client_id == req.client_id) == 1
