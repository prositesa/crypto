"""Read-only behavioural probes of PR20 E10 (VenueCore/SimExchange). No repo writes."""

import asyncio
import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT + "/src", ROOT]

from decimal import Decimal as D  # noqa: E402

from tests.unit.sim import NOW, core, frame, order, profile, simulation  # noqa: E402
from trader.adapters.sim.scripts import Fault, FaultKind  # noqa: E402
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce  # noqa: E402
from trader_domain.guard_wire import GuardCode  # noqa: E402
from trader_domain.outcomes import (  # noqa: E402
    TransportPhase,
    classify_write_outcome,
)
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.venue_models import AmendRequest, CancelRequest, OrderStore  # noqa: E402
from trader_domain.venue_ports import DispatchToken  # noqa: E402

DL = 10**15


def show(label, value):
    print(f"[{label}] {value}")


async def p1_duplicate_after_fill():
    ex, p = simulation()
    req = order(p)
    first = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    again = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    show("P1 first status", first.snapshot.status)
    o = again.outcome
    show("P1 resend same cid after FILLED", (o.outcome_class, o.exchange_code, o.reason_code))
    real = classify_write_outcome(segment=ContractVenue.USD_M, http_status=400, exchange_code=-4116)
    show("P1 E1 classifier for -4116", (real.outcome_class, real.reason_code))


async def p2_adl_then_cancel_own_working_order():
    ex, p = simulation()
    entry = order(p, quantity="2")
    await ex.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DL)
    tp = order(p, serial=2, side=Side.SELL, price="120", tif=TimeInForce.GTC, reduce_only=True)
    r = await ex.submit_order(DispatchToken(tp.dispatch_key), tp, deadline_ns=DL)
    show("P2 working reduce-only TP", r.snapshot.status)
    ex.inject_adl(p.key, D(1), D(99), D(0))
    cancel = CancelRequest(
        scope=tp.scope, key=tp.key, dispatch_key=tp.dispatch_key,
        client_id=tp.client_id, venue_order_id=None, store=OrderStore.ORDER,
    )
    c = await ex.cancel_order(DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DL)
    show("P2 cancel own working order by cid after ADL", (c.outcome.outcome_class, c.outcome.exchange_code, c.outcome.rule))
    rows = [(k, v.status.value, v.ownership.value) for k, v in ex.cores[p.key].orders.items() if v.request.client_id == tp.client_id]
    show("P2 core rows sharing that cid", rows)


async def p3_latency_lookahead():
    ex, p = simulation(supplied_profile=profile(latency_ns=2))
    req = order(p)
    await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    # Order is ready at NOW+2 while the current book (ask 101) is still valid.
    # The next frame only arrives at NOW+1_000_000 with ask 150 (inside percent band? use mark 150).
    ex.observe(p.key, frame(sequence=2, now=NOW + 1_000_000, mark="150", contract="150",
                            bids=(("149", "100"),), asks=(("150", "100"),)))
    got = await ex.order_by_client_id(p.key, req.client_id, deadline_ns=DL)
    s = got.snapshot
    fill = ex.cores[p.key].fills[0]
    show("P3 order ready at NOW+2, book at NOW+2 ask=101; filled at", (s.average_price, fill.utc_ns - NOW))


async def p4_amend_gtx_to_cross():
    ex, p = simulation()
    req = order(p, price="98", tif=TimeInForce.GTX)
    placed = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    show("P4 GTX placed", placed.snapshot.status)
    amend = AmendRequest(scope=req.scope, key=req.key, dispatch_key=req.dispatch_key, envelope=None,
                         client_id=req.client_id, venue_order_id=None, quantity=None, price=D(101))
    a = await ex.amend_order(DispatchToken(amend.dispatch_key), amend, deadline_ns=DL)
    show("P4 amend outcome", (a.outcome.outcome_class, a.outcome.exchange_code))
    q = await ex.order_by_client_id(p.key, req.client_id, deadline_ns=DL)
    show("P4 venue order after 'rejected' amend", q.snapshot.status)


async def p5_connect_fail_and_gate_race():
    ex, p = simulation(faults=(Fault(FaultKind.CONNECT_FAIL, "submit_order", 0, None),))
    req = order(p)
    a = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    real = classify_write_outcome(segment=ContractVenue.USD_M, fault_phase=TransportPhase.CONNECT)
    show("P5 sim CONNECT_FAIL", (a.outcome.outcome_class, a.outcome.reason_code))
    show("P5 E1 classifier CONNECT", (real.outcome_class, real.reason_code))
    ex, p = simulation(faults=(Fault(FaultKind.GATE_REFUSED, "submit_order", 1500, GuardCode.RATE),))
    a = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    o = a.outcome
    show("P5 sim GATE_REFUSED(GUARD.RATE, value=1500)", (o.outcome_class, o.reason_code, o.refusal_kind, o.retry_after_ms, o.rule))
    ex, p = simulation(faults=(Fault(FaultKind.RATE_429, "submit_order", 7, None),))
    a = await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    o = a.outcome
    show("P5 sim RATE_429(value=7)", (o.outcome_class, o.http_status, o.retry_after_s, o.retry_after_ms, o.refusal_kind))


def p6_resting_rejected_after_accept():
    engine, clock = core(collateral="20")
    engine.observe(frame())
    resting = engine.accept(order(engine.profile, quantity="1", price="100", tif=TimeInForce.GTC))
    show("P6 resting", resting.status)
    # Funding drains collateral; the still-working order is later turned REJECTED.
    engine.accept(order(engine.profile, serial=2, quantity="1"))  # take a position at 101
    engine.funding("drain", D("0.15"), utc_ns=NOW)
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), bids=(("97", "5"),), asks=(("99", "5"),)))
    row = engine.orders[resting.order_id]
    show("P6 previously-accepted resting order now", (row.status, row.rejection_code))


async def p7_algo_child_cid_collision():
    ex, p = simulation()
    entry = order(p)
    await ex.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DL)
    from tests.unit.sim.test_sim_exchange import AlgoRequest, AlgoType, RespType, StpMode, WorkingType  # noqa
    stop = AlgoRequest(scope=entry.scope, key=p.key, dispatch_key=entry.dispatch_key, envelope=None,
                       client_id=entry.client_id, side=Side.SELL, stp=StpMode.NONE, resp_type=RespType.RESULT,
                       algo_type=AlgoType.STOP_MARKET, quantity=None, trigger_price=D(95), limit_price=None,
                       tif=None, good_till_date_ms=None, working_type=WorkingType.MARK_PRICE, reduce_only=False,
                       close_position=True, price_protect=False, callback_rate=None, activation_price=None)
    r = await ex.submit_algo(DispatchToken(stop.dispatch_key), stop, deadline_ns=DL)
    show("P7 algo with cid equal to a normal order's cid accepted", r.outcome.outcome_class)
    try:
        ex.observe(p.key, frame(sequence=2, now=NOW + 1, mark="94", contract="94",
                                bids=(("93", "100"),), asks=(("95", "100"),)))
        show("P7 trigger", "no exception")
    except Exception as exc:  # noqa: BLE001
        core_ = ex.cores[p.key]
        show("P7 trigger raised", (type(exc).__name__, str(exc), "frame seq now", core_.frame.sequence,
                                   "algo", next(iter(core_.algos.values())).status.value, "pos", core_.quantity))


asyncio.run(p1_duplicate_after_fill())
asyncio.run(p2_adl_then_cancel_own_working_order())
asyncio.run(p3_latency_lookahead())
asyncio.run(p4_amend_gtx_to_cross())
asyncio.run(p5_connect_fail_and_gate_race())
p6_resting_rejected_after_accept()
asyncio.run(p7_algo_child_cid_collision())
