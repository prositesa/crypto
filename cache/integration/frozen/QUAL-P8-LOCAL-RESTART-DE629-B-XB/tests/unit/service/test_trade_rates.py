"""The core RateGovernor behind the Binance trade face (P5 AMENDMENT 5 E11), synthetic answers.

No gate, socket or exchange is used: each GateOutcome below is declared test data.
"""

import asyncio
import json
from dataclasses import replace
from typing import cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.adapters.binance.test_trade_face import declared
from tests.unit.transport.test_sbox_client import _request
from trader.adapters.base.sbox_client import ClientRefusedError, request_frame
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.service.trade_rates import (
    WRITE_WEIGHTS,
    GovernorRateSource,
    RatePermit,
    TradeRateError,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    FaultPhase,
    GateEffect,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
)
from trader_domain.rate_budget import Lane
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import VenueId

UM = ContractVenue.USD_M
CM = ContractVenue.COIN_M


def source() -> tuple[GovernorRateSource, RateGovernor, ManualClock]:
    clock = ManualClock(0, 0)
    governor = RateGovernor(
        {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
    )
    return GovernorRateSource(governor), governor, clock


def admit(rates: GovernorRateSource, row: WriteRow, effect: GateEffect | None) -> RatePermit | None:
    return asyncio.run(rates.acquire(row, effect=effect, deadline_ns=NS_PER_S))


def permit(rates: GovernorRateSource, row: WriteRow, effect: GateEffect | None) -> RatePermit:
    value = admit(rates, row, effect)
    assert value is not None
    return value


@pytest.mark.parametrize("change", ["metadata", "economic"])
def test_send_permit_binds_economics_once_without_binding_transport_metadata(change: str) -> None:
    rates, governor, _clock = source()
    row = row_for(UM, WriteOperation.ORDER_NEW)
    ticket = permit(rates, row, GateEffect.RISK_INCREASING)
    scope = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=UM)
    wire = replace(
        _request(),
        endpoint_id=row.endpoint_id,
        segment=UM.value,
        intent_id="SYNTHETIC_INTENT",
        envelope=declared(),
    )
    guard = rates.send_permit(ticket, wire, scope=scope)
    with pytest.raises(TradeRateError):
        rates.send_permit(ticket, wire, scope=scope)
    if change == "metadata":
        assert wire.envelope is not None
        updated = replace(
            wire,
            request_id="SYNTHETIC_NEW_FRAME",
            envelope=replace(wire.envelope, mark_event_ms=123, facts_seq=456),
        )
        guard.consume(request_frame(updated)[0])
    else:
        updated = replace(wire, params={**wire.params, "quantity": "999"})
        with pytest.raises(ClientRefusedError):
            guard.consume(request_frame(updated)[0])
    with pytest.raises(ClientRefusedError):
        guard.consume(request_frame(wire)[0])
    rates.release(ticket)
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 0


def sent(status: int, headers: dict[str, str]) -> GateOutcome:
    return GateOutcome(
        request_id="SYNTHETIC_E11",
        outcome=GateOutcomeKind.SENT,
        sent=SentAnswer(status=status, rate_headers=headers, body="{}", sign_ts=1),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )


def refused() -> GateOutcome:
    return GateOutcome(
        request_id="SYNTHETIC_E11",
        outcome=GateOutcomeKind.REFUSED,
        sent=None,
        refusal=GateRefusal(
            code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
        ),
        not_ready=None,
        fault_phase=None,
    )


def not_ready() -> GateOutcome:
    return GateOutcome(
        request_id="SYNTHETIC_E11",
        outcome=GateOutcomeKind.NOT_READY,
        sent=None,
        refusal=None,
        not_ready=NotReadyReason.CLOCK,
        fault_phase=None,
    )


def fault(phase: FaultPhase) -> GateOutcome:
    return GateOutcome(
        request_id="SYNTHETIC_E11",
        outcome=GateOutcomeKind.FAULT,
        sent=None,
        refusal=None,
        not_ready=None,
        fault_phase=phase,
    )


def test_core_weights_equal_the_gate_allow_list_for_every_core_row() -> None:
    path = PROJECT_ROOT / "src/trader_safebox/data/allowlist/binance.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    gate = {row["id"]: row["weight"] for row in document["rows"] if "weight" in row}
    assert {row.endpoint_id for row in WRITE_TABLE} == set(WRITE_WEIGHTS)
    assert {name: gate[name] for name in WRITE_WEIGHTS} == dict(WRITE_WEIGHTS)


@pytest.mark.parametrize(
    ("segment", "operation", "effect", "lane", "weight", "orders", "reduce"),
    [
        (UM, WriteOperation.ORDER_CANCEL, None, Lane.PROTECT, 1, False, True),
        (UM, WriteOperation.ALGO_CANCEL, None, Lane.PROTECT, 1, False, True),
        (CM, WriteOperation.ORDER_CANCEL, None, Lane.PROTECT, 1, False, True),
        (UM, WriteOperation.ALGO_NEW, GateEffect.RISK_REDUCING, Lane.PROTECT, 0, True, False),
        (UM, WriteOperation.ORDER_NEW, GateEffect.RISK_REDUCING, Lane.PROTECT, 0, True, False),
        (CM, WriteOperation.ORDER_NEW, GateEffect.RISK_REDUCING, Lane.PROTECT, 1, True, True),
        (UM, WriteOperation.ORDER_NEW, GateEffect.RISK_INCREASING, Lane.EXEC, 1, True, False),
        (UM, WriteOperation.ORDER_AMEND, GateEffect.RISK_INCREASING, Lane.EXEC, 1, True, False),
        (CM, WriteOperation.ORDER_NEW, GateEffect.RISK_INCREASING, Lane.EXEC, 1, True, False),
        (UM, WriteOperation.LEVERAGE, GateEffect.SETTING, Lane.EXEC, 1, False, False),
        (UM, WriteOperation.MARGIN_TYPE, None, Lane.EXEC, 1, False, False),
        (UM, WriteOperation.ORDER_CANCEL, GateEffect.RISK_INCREASING, Lane.EXEC, 1, False, False),
    ],
)
def test_each_row_is_admitted_on_its_lane_weight_and_buckets(
    segment: ContractVenue,
    operation: WriteOperation,
    effect: GateEffect | None,
    lane: Lane,
    weight: int,
    orders: bool,
    reduce: bool,
) -> None:
    rates, governor, _ = source()
    value = permit(rates, row_for(segment, operation), effect)
    assert value.ticket.budget_ticket.lane is lane
    assert value.ticket.budget_ticket.weight == weight
    assert value.ticket.counts_as_order is orders
    assert value.ticket.core_reduce is reduce
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == (weight if reduce else 0)


def test_weight_bearing_cancels_stop_locally_at_core_reduce_on_one_fapi_dapi_pool() -> None:
    rates, governor, clock = source()
    cancels = (row_for(UM, WriteOperation.ORDER_CANCEL), row_for(CM, WriteOperation.ALGO_CANCEL))
    for number in range(300):
        assert admit(rates, cancels[number % 2], None) is not None
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 300
    assert admit(rates, cancels[0], None) is None
    assert admit(rates, cancels[1], GateEffect.RISK_REDUCING) is None
    # Weight-0 reduce-only placements and risk-increasing writes are not CORE_REDUCE.
    assert admit(rates, row_for(UM, WriteOperation.ORDER_NEW), GateEffect.RISK_REDUCING)
    assert admit(rates, row_for(UM, WriteOperation.ORDER_NEW), GateEffect.RISK_INCREASING)
    clock.advance_ns(60 * NS_PER_S)
    assert admit(rates, cancels[0], None) is not None


def test_sent_answer_adopts_the_gate_rate_headers() -> None:
    rates, governor, _ = source()
    value = permit(rates, row_for(UM, WriteOperation.LEVERAGE), GateEffect.SETTING)
    rates.settle(value, sent(200, {"X-MBX-USED-WEIGHT-1M": "1100"}))
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.open_tickets == 0
    assert snapshot.weight.observed_used == 1100
    assert snapshot.weight.used_estimate == 1100
    # The adopted counter now holds back the CORE lane (cap 1200).
    assert admit(rates, row_for(UM, WriteOperation.ORDER_NEW), GateEffect.RISK_INCREASING)
    for _ in range(99):
        assert admit(rates, row_for(UM, WriteOperation.LEVERAGE), GateEffect.SETTING)
    assert admit(rates, row_for(UM, WriteOperation.LEVERAGE), GateEffect.SETTING) is None


def test_429_with_retry_after_holds_core_but_never_protective_writes() -> None:
    rates, governor, clock = source()
    value = permit(rates, row_for(UM, WriteOperation.ORDER_NEW), GateEffect.RISK_INCREASING)
    rates.settle(value, sent(429, {"Retry-After": "37", "x-mbx-used-weight-1m": "2400"}))
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.throttled_until_mono_ns == 37 * NS_PER_S
    assert admit(rates, row_for(UM, WriteOperation.ORDER_NEW), GateEffect.RISK_INCREASING) is None
    assert admit(rates, row_for(UM, WriteOperation.ALGO_NEW), GateEffect.RISK_REDUCING)
    clock.advance_ns(37 * NS_PER_S)
    assert governor.snapshot(VenueId.BINANCE).weight.throttled_until_mono_ns is None


def test_418_stops_every_lane() -> None:
    rates, _, _ = source()
    value = permit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None)
    rates.settle(value, sent(418, {"Retry-After": "120"}))
    assert admit(rates, row_for(UM, WriteOperation.ALGO_NEW), GateEffect.RISK_REDUCING) is None
    assert admit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None) is None


@pytest.mark.parametrize(
    "reply",
    [refused(), not_ready(), fault(FaultPhase.CONNECT)],
    ids=["refused", "not-ready", "connect"],
)
def test_zero_byte_gate_answers_give_the_admission_back(reply: GateOutcome) -> None:
    rates, governor, _ = source()
    value = permit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None)
    rates.settle(value, reply)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.open_tickets == 0
    assert snapshot.weight.own_in_window == 0
    assert snapshot.core_reduce_used == 0


@pytest.mark.parametrize(
    "reply",
    [None, fault(FaultPhase.WRITE), fault(FaultPhase.READ)],
    ids=["lost", "write", "read"],
)
def test_unknown_answers_keep_the_charge(reply: GateOutcome | None) -> None:
    rates, governor, _ = source()
    value = permit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None)
    rates.settle(value, reply)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.open_tickets == 0
    assert snapshot.weight.own_in_window == 1
    assert snapshot.core_reduce_used == 1


def test_each_permit_is_handed_back_once_and_never_by_a_copy() -> None:
    rates, governor, _ = source()
    value = permit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None)
    rates.release(value)
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 0
    with pytest.raises(TradeRateError, match="SETTLED_PERMIT"):
        rates.release(value)
    with pytest.raises(TradeRateError, match="SETTLED_PERMIT"):
        rates.settle(value, None)
    other = permit(rates, row_for(UM, WriteOperation.ORDER_CANCEL), None)
    with pytest.raises(TradeRateError, match="FOREIGN"):
        rates.settle(("permit", 1), None)
    second, _, _ = source()
    with pytest.raises(TradeRateError, match="FOREIGN"):
        second.settle(other, None)
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 1


def test_unknown_rows_and_non_native_inputs_are_refused_before_admission() -> None:
    rates, governor, _ = source()
    foreign = WriteRow("BN-UM-BATCH", UM, WriteOperation.ORDER_NEW, "POST", "/x", None)
    with pytest.raises(TradeRateError, match="WEIGHT_MISSING"):
        admit(rates, foreign, None)
    with pytest.raises(TradeRateError, match="EFFECT"):
        admit(rates, row_for(UM, WriteOperation.ORDER_NEW), cast("GateEffect", "RISK_REDUCING"))
    with pytest.raises(TradeRateError, match="GOVERNOR"):
        GovernorRateSource(cast("RateGovernor", object()))
    with pytest.raises(TradeRateError, match="WEIGHTS"):
        GovernorRateSource(governor, weights={"BN-UM-ORDER-NEW": -1})
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 0
