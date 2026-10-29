"""Read-only probe: a mark rally past the synthetic table cap. No repo writes."""

import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT + "/src", ROOT]

from decimal import Decimal as D  # noqa: E402

from tests.unit.sim import NOW, frame, order, profile  # noqa: E402
from tests.unit.sim.test_venue_core import AlgoRequest, AlgoType, RespType, StpMode, WorkingType  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.exchange_models import Side  # noqa: E402
from trader_domain.venue_core import VenueCore  # noqa: E402

p = profile(fee="0")
clock = ManualClock(NOW)
engine = VenueCore(p, clock, wallet=D(300000), isolated_collateral=D(200000), leverage=5)
engine.observe(frame(mark="1000", contract="1000", bids=(("999", "5000"),), asks=(("1000", "5000"),)))
filled = engine.accept(order(p, quantity="990"))
print("[P8 entry]", filled.status.value, engine.quantity, engine.entry_price)
base = order(p, serial=2, side=Side.SELL)
tp = engine.conditional(
    AlgoRequest(
        scope=base.scope, key=p.key, dispatch_key=base.dispatch_key, envelope=None,
        client_id=base.client_id, side=Side.SELL, stp=StpMode.NONE, resp_type=RespType.RESULT,
        algo_type=AlgoType.TAKE_PROFIT_MARKET, quantity=None, trigger_price=D(1010), limit_price=None,
        tif=None, good_till_date_ms=None, working_type=WorkingType.MARK_PRICE, reduce_only=False,
        close_position=True, price_protect=False, callback_rate=None, activation_price=None,
    )
)
clock.advance_ns(1)
try:
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="1011", contract="1011",
                         bids=(("1010", "5000"),), asks=(("1012", "5000"),)))
    print("[P8 rally]", "no exception")
except ValueError as exc:
    print("[P8 rally raised]", exc, "| frame seq", engine.frame.sequence,
          "| TP algo", engine.algos[tp.algo_id].status.value, "| position", engine.quantity)
