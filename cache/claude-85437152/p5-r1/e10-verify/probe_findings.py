"""Independent re-probes of the PR20 E10 behaviour findings (scratch, never committed).

Each probe re-creates the original review probe (P1, P2, P3, P5, P7, P8) or a variant of it,
with expected values computed here, never read from the code under test.
"""

import asyncio
from collections.abc import Coroutine
from decimal import Decimal

import pytest

from tests.unit.sim import NOW, frame, order, profile, simulation
from trader.adapters.sim.exchange import SimExchange, SimWriteStatus
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript, PriceScript, PriceStep
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain import recon_model
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
)
from trader_domain.outcomes import OutcomeClass, classify_write_outcome
from trader_domain.risk_codes import RiskCode
from trader_domain.user_events import OrderEvent
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    RespType,
    StpMode,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken

D = Decimal
DEADLINE = 10**15
SC = OutcomeClass.STATE_CONFLICT
OK = OutcomeClass.ACCEPTED


def run[T](call: Coroutine[object, object, T]) -> T:
    return asyncio.run(call)


def submit(ex: SimExchange, req: OrderRequest):  # type: ignore[no-untyped-def]
    return run(ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE))


def stop(req: OrderRequest, *, side: Side, trigger: str, cid: str | None = None,
         algo_type: AlgoType = AlgoType.STOP_MARKET) -> AlgoRequest:
    return AlgoRequest(
        scope=req.scope, key=req.key, dispatch_key=req.dispatch_key, envelope=None,
        client_id=req.client_id if cid is None else cid, side=side, stp=StpMode.NONE,
        resp_type=RespType.RESULT, algo_type=algo_type, quantity=None,
        trigger_price=D(trigger), limit_price=None, tif=None, good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE, reduce_only=False, close_position=True,
        price_protect=False, callback_rate=None, activation_price=None,
    )


def cancel_req(req: OrderRequest, cid: str) -> CancelRequest:
    return CancelRequest(scope=req.scope, key=req.key, dispatch_key=req.dispatch_key,
                         client_id=cid, venue_order_id=None, store=OrderStore.ORDER)


def triple(result) -> tuple[object, object, object]:  # type: ignore[no-untyped-def]
    snap = result.snapshot
    return (result.outcome.outcome_class, result.outcome.exchange_code,
            None if snap is None else snap.status)


# ---------------------------------------------------------------- finding 1: -2013 class
def test_f1_not_found_and_query_lag_are_e1_state_conflict_2013() -> None:
    ex, p = simulation(faults=(Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),))
    req = order(p, price="98", tif=TimeInForce.GTC)
    assert triple(submit(ex, req)) == (OK, None, OrderStatus.NEW)
    lag = run(ex.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE))
    found = run(ex.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE))
    other = order(p, serial=9).client_id
    missing = run(ex.order_by_client_id(p.key, other, deadline_ns=DEADLINE))
    algo_missing = run(ex.algo_by_client_id(p.key, other, deadline_ns=DEADLINE))
    assert triple(found) == (OK, None, OrderStatus.NEW)
    for result in (lag, missing, algo_missing):
        assert triple(result) == (SC, -2013, None)
        # E3 recon absence predicate, literally (recon_model.py ~698-703).
        assert (result.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
                and result.outcome.exchange_code == recon_model._BINANCE_ORDER_ABSENT
                and result.snapshot is None)


# ------------------------------------------------------- finding 2: reused client id -4116
@pytest.mark.parametrize("reusable", [False, True])
def test_f2_client_id_reuse_after_fill_and_while_working(reusable: bool) -> None:
    ex, p = simulation(closed_client_id_reusable=reusable)
    req = order(p)  # MARKET BUY 1, fills at 101
    assert triple(submit(ex, req)) == (OK, None, OrderStatus.FILLED)
    again = submit(ex, req)
    executed = sum(call.executed for call in ex.log if call.client_id == req.client_id)
    if reusable:
        assert triple(again) == (OK, None, OrderStatus.FILLED)
        assert executed == 2
        assert ex.cores[p.key].quantity == 2
    else:
        assert triple(again) == (SC, -4116, None)
        assert executed == 1
        assert ex.cores[p.key].quantity == 1
    working = order(p, serial=2, price="98", tif=TimeInForce.GTC)
    assert triple(submit(ex, working)) == (OK, None, OrderStatus.NEW)
    assert triple(submit(ex, working)) == (SC, -4116, None)
    assert sum(call.executed for call in ex.log if call.client_id == working.client_id) == 1


def test_f2_e1_classifies_4116_as_state_conflict_usdm() -> None:
    out = classify_write_outcome(segment=ContractVenue.USD_M, http_status=400,
                                 exchange_code=-4116, message="dup")
    assert out.outcome_class is OutcomeClass.STATE_CONFLICT


# ---------------------------------------------------------------- finding 3: gate faults
def _write_with(fault: Fault):  # type: ignore[no-untyped-def]
    ex, p = simulation(faults=(fault,))
    req = order(p)
    result = submit(ex, req)
    return ex, p, req, result


def test_f3_race_refusal_matches_e1_and_carries_retry_after_ms() -> None:
    ex, p, req, result = _write_with(Fault(FaultKind.GATE_REFUSED, "submit_order", 1500,
                                           GuardCode.RATE))
    expected = classify_write_outcome(
        segment=ContractVenue.USD_M,
        gate_outcome=GateOutcome(
            request_id="probe", outcome=GateOutcomeKind.REFUSED,
            refusal=GateRefusal(code=GuardCode.RATE, kind=RefusalKind.RACE, retry_after_ms=1500),
            sent=None, not_ready=None, fault_phase=None,
        ),
    )
    out = result.outcome
    assert out == expected
    assert out.outcome_class is OutcomeClass.NOT_SENT
    assert out.rule == "write:gate_race"
    assert out.reason_code is None
    assert out.retry_after_ms == 1500
    assert out.refusal_kind is RefusalKind.RACE
    assert result.snapshot is None
    assert ex.cores[p.key].quantity == 0
    assert ex.write_status(req.client_id) is SimWriteStatus.NEVER_SENT


def test_f3_categorical_refusal_is_gate_refused_without_delay() -> None:
    _, _, _, result = _write_with(Fault(FaultKind.GATE_REFUSED, "submit_order", 0,
                                        GuardCode.ALLOWLIST))
    out = result.outcome
    assert (out.outcome_class, out.rule, out.reason_code, out.retry_after_ms) == (
        OutcomeClass.NOT_SENT, "write:gate_refused", RiskCode.GATE_REFUSED, None)
    with pytest.raises(ValueError):
        Fault(FaultKind.GATE_REFUSED, "submit_order", 5, GuardCode.ALLOWLIST)


@pytest.mark.parametrize(("kind", "value"), [(FaultKind.RATE_429, 7), (FaultKind.BAN_418, 120)])
def test_f3_rate_answers_carry_retry_after_seconds(kind: FaultKind, value: int) -> None:
    ex, p, req, result = _write_with(Fault(kind, "submit_order", value, None))
    out = result.outcome
    assert out.outcome_class is OutcomeClass.RATE_LIMITED
    assert out.retry_after_s == value
    assert out.retry_after_ms is None
    assert ex.cores[p.key].quantity == 0
    assert ex.write_status(req.client_id) is SimWriteStatus.SENT


def test_f3_connect_fail_is_not_sent_like_e1_connect() -> None:
    ex, p, req, result = _write_with(Fault(FaultKind.CONNECT_FAIL, "submit_order", 0, None))
    e1 = classify_write_outcome(segment=ContractVenue.USD_M, fault_phase="CONNECT")
    assert e1.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == e1.rule
    assert ex.cores[p.key].quantity == 0
    assert ex.write_status(req.client_id) is SimWriteStatus.NEVER_SENT


def test_f3_not_ready_clock_and_gate_down() -> None:
    _, _, _, nr = _write_with(Fault(FaultKind.NOT_READY_CLOCK, "submit_order", 0, None))
    assert nr.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert nr.outcome.not_ready is NotReadyReason.CLOCK
    _, _, _, gd = _write_with(Fault(FaultKind.GATE_DOWN, "submit_order", 0, None))
    assert gd.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert gd.outcome.reason_code is RiskCode.GATE_DOWN


def test_f3_write_status_never_sent_sent_unknown() -> None:
    ex, p = simulation(faults=(Fault(FaultKind.WRITE_UNKNOWN, "write_status", 0, None),))
    req = order(p)
    assert ex.write_status(req.client_id) is SimWriteStatus.UNKNOWN  # scripted answer
    assert ex.write_status(req.client_id) is SimWriteStatus.NEVER_SENT
    submit(ex, req)
    assert ex.write_status(req.client_id) is SimWriteStatus.SENT
    ex2, p2, req2, dropped = _write_with(Fault(FaultKind.DROP_RESPONSE, "submit_order", 0, None))
    assert dropped.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert ex2.write_status(req2.client_id) is SimWriteStatus.SENT
    assert ex2.cores[p2.key].quantity == 1


# ---------------------------------------------------------- finding 4: latency + book gap
def _gap_frame(seq: int, now: int) -> object:
    return frame(sequence=seq, now=now, mark="150", contract="150",
                 bids=(("149", "100"),), asks=(("150", "100"),))


def test_f4_gap_between_frames_fills_on_book_at_ready_time_observe() -> None:
    p = profile(latency_ns=2, fee="0")
    ex, _ = simulation(supplied_profile=p)
    req = order(p)
    placed = submit(ex, req)
    assert placed.snapshot is not None and placed.snapshot.executed_quantity == 0
    ex.observe(p.key, _gap_frame(2, NOW + 1_000_000))  # type: ignore[arg-type]
    fills = ex.cores[p.key].fills
    assert [(f.price, f.utc_ns) for f in fills] == [(D(101), NOW + 2)]


def test_f4_gap_between_frames_via_price_script_play() -> None:
    p = profile(latency_ns=2, fee="0")
    ex, _ = simulation(supplied_profile=p)
    submit(ex, order(p))
    PriceScript((PriceStep(p.key, _gap_frame(2, NOW + 1_000_000)),)).play(ex)  # type: ignore[arg-type]
    assert [(f.price, f.utc_ns) for f in ex.cores[p.key].fills] == [(D(101), NOW + 2)]


def test_f4_order_ready_exactly_at_frame_meets_new_book() -> None:
    p = profile(latency_ns=1_000_000, fee="0")
    ex, _ = simulation(supplied_profile=p)
    submit(ex, order(p))
    ex.observe(p.key, _gap_frame(2, NOW + 1_000_000))  # type: ignore[arg-type]
    assert [(f.price, f.utc_ns) for f in ex.cores[p.key].fills] == [(D(150), NOW + 1_000_000)]


# ------------------------------------------- finding 5: observe atomic / last tier / child
def test_f5_short_mark_rally_above_last_cap_applies_frame_and_triggers_stop() -> None:
    p = profile(fee="0")
    clock = ManualClock(NOW)
    engine = VenueCore(p, clock, wallet=D(200000), isolated_collateral=D(200000), leverage=5)
    engine.observe(frame(mark="1000", contract="1000", bids=(("1000", "1000"),),
                         asks=(("1001", "1000"),)))
    entry = engine.accept(order(p, quantity="990", side=Side.SELL))
    assert (engine.quantity, engine.entry_price) == (D(-990), D(1000))
    placed = engine.conditional(stop(order(p, serial=2), side=Side.BUY, trigger="1010"))
    clock.advance_ns(1)
    # notional 990 x 1011 = 1,000,890 > last cap 1,000,000; equity 200,000 - 990 x 11 = 189,110
    # far above 1,000,890 x 5% - 8,000 = 42,044.5: no liquidation; the stop must trigger.
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="1011", contract="1011",
                         bids=(("1010", "1000"),), asks=(("1012", "1000"),)))
    assert engine.frame is not None and engine.frame.sequence == 2
    assert engine.algos[placed.algo_id].status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0
    assert engine.orders[entry.order_id].status is OrderStatus.FILLED


@pytest.mark.parametrize("reusable", [False, True])
def test_f5_exchange_stop_with_entry_client_id_is_rejected_not_raised(reusable: bool) -> None:
    ex, p = simulation(closed_client_id_reusable=reusable)
    entry = order(p)
    submit(ex, entry)
    algo = stop(order(p, serial=2), side=Side.SELL, trigger="95", cid=entry.client_id)
    placed = run(ex.submit_algo(DispatchToken(algo.dispatch_key), algo, deadline_ns=DEADLINE))
    assert placed.snapshot is not None
    ex.observe(p.key, frame(sequence=2, now=NOW + 1, mark="94", contract="94",
                            bids=(("93", "100"),), asks=(("95", "100"),)))
    core = ex.cores[p.key]
    assert core.frame is not None and core.frame.sequence == 2
    status = core.algos[placed.snapshot.algo_id].status
    if reusable:
        assert status is AlgoStatus.TRIGGERED
        assert core.quantity == 0
    else:
        assert status is AlgoStatus.REJECTED
        assert core.quantity == 1


# ------------------------------------------------------ finding 7: ADL / liquidation rows
def test_f7_cancel_and_amend_working_tp_after_adl_by_client_id() -> None:
    for action in ("cancel", "amend", "query"):
        ex, p = simulation()
        submit(ex, order(p))
        tp = order(p, serial=2, side=Side.SELL, price="102", tif=TimeInForce.GTC,
                   reduce_only=True)
        assert triple(submit(ex, tp)) == (OK, None, OrderStatus.NEW)
        adl = ex.inject_adl(p.key, D(1), D(99), D(0))
        assert adl.client_id != tp.client_id
        if action == "cancel":
            res = run(ex.cancel_order(DispatchToken(tp.dispatch_key),
                                      cancel_req(tp, tp.client_id), deadline_ns=DEADLINE))
            assert triple(res) == (OK, None, OrderStatus.CANCELED)
        elif action == "amend":
            amend = AmendRequest(scope=tp.scope, key=tp.key, dispatch_key=tp.dispatch_key,
                                 envelope=None, client_id=tp.client_id, venue_order_id=None,
                                 quantity=None, price=D(103))
            res = run(ex.amend_order(DispatchToken(amend.dispatch_key), amend,
                                     deadline_ns=DEADLINE))
            assert res.outcome.outcome_class is OK
            assert res.snapshot is not None and res.snapshot.price == 103
        else:
            res = run(ex.order_by_client_id(p.key, tp.client_id, deadline_ns=DEADLINE))
            assert res.snapshot is not None and res.snapshot.status is OrderStatus.NEW
            rows = run(ex.orders_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE))
            assert rows.snapshot is not None
            assert sum(r.client_id == tp.client_id for r in rows.snapshot) == 1


def _liq_exchange() -> tuple[SimExchange, object]:
    p = profile(fee="0")
    settings = SimSettings(
        scope=p.capabilities.scope, profiles=(p,),
        capital=(SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(11),
                            leverage=10),),
        dual_side_position=False, multi_assets_margin=False, closed_client_id_reusable=False,
    )
    ex = SimExchange(settings, ManualClock(NOW), FaultScript(()))
    ex.observe(p.key, frame())
    return ex, p


def test_f7_liquidation_row_never_answers_working_tp_client_id() -> None:
    ex, p = _liq_exchange()
    submit(ex, order(p))  # type: ignore[arg-type]
    tp = order(p, serial=2, side=Side.SELL, price="105", tif=TimeInForce.GTC,  # type: ignore[arg-type]
               reduce_only=True)
    assert triple(submit(ex, tp)) == (OK, None, OrderStatus.NEW)
    ex.observe(p.key, frame(sequence=2, now=NOW + 1, mark="90", contract="90",  # type: ignore[attr-defined]
                            bids=(("89", "9"),), asks=(("91", "9"),)))
    core = ex.cores[p.key]  # type: ignore[attr-defined]
    assert core.fills[-1].liquidation
    assert core.quantity == 0
    q = run(ex.order_by_client_id(p.key, tp.client_id, deadline_ns=DEADLINE))  # type: ignore[attr-defined]
    assert q.snapshot is not None
    assert q.snapshot.order_type is not AlgoType.LIQUIDATION
    assert q.snapshot.status is OrderStatus.CANCELED  # cancelled by the liquidation
    res = run(ex.cancel_order(DispatchToken(tp.dispatch_key), cancel_req(tp, tp.client_id),
                              deadline_ns=DEADLINE))
    assert triple(res) == (SC, -2011, None)

    async def drain() -> list[OrderEvent]:
        return [e async for e in ex.events() if isinstance(e, OrderEvent)]

    events = run(drain())
    liq = [e for e in events if e.last_quantity is not None and e.client_id != tp.client_id
           and e.client_id.startswith("autoclose")]
    assert liq, [(e.client_id, e.execution_type) for e in events]
    # Record the Sim liquidation identity for the contract-difference note.
    print("SIM_LIQ_EVENT", [(e.client_id, e.execution_type) for e in liq])
