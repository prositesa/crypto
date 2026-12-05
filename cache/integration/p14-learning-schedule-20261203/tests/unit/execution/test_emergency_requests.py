"""P5 E16 a procedure step as its venue request (plan 4.4 WRITE_TABLE, RC-FT25.e3).

Each step the 7.7 procedures journal becomes the exact venue_models request inside an exec_plan
SystemIntent, and that request goes through the REAL Binance trade face to its gate write: a
cancel names OUR client id in the order's own store (origClientOrderId or clientAlgoId), a close
is a reduce-only MARKET, a protection a reduce-only STOP_MARKET in the algo store. The gate here
is the trade-face test rig's recording writer: nothing reaches a network or a key.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.adapters.binance.test_trade_face import rig
from tests.unit.control.support import cid
from trader.execution.emergency import (
    EMERGENCY_STRATEGY,
    EmergencyError,
    ProcedureKind,
    ProcedureStep,
    StepKind,
    step_intent,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind, PositionSide, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchPurpose
from trader_domain.exec_plan import SystemIntent
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderType,
    StpMode,
)
from trader_domain.venue_write_binding import WriteOperation

DEADLINE = 1_000_000_000
USD_M = ContractVenue.USD_M


def envelope() -> GateEnvelope:
    return GateEnvelope(
        origin=GateOrigin.SYSTEM,
        effect=GateEffect.RISK_REDUCING,
        reference_symbol="BTCUSDT",
        authority_ref=None,
        authority_kind=None,
        declared_stop=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
        ceiling_set_sha256="0" * 64,
        guard_facts_sha256=None,
        facts_seq=None,
        mark_event_ms=None,
        bracket_sha256=None,
    )


def step(  # noqa: PLR0913 - the step identity fields, all explicit
    kind: StepKind,
    *,
    procedure: ProcedureKind = ProcedureKind.CLOSE_ALL,
    role: ClientIdRole | None = None,
    store: OrderKind | None = None,
    quantity: str | None = None,
    attempt: int = 1,
    book: BookLetter = BookLetter.LIVE,
    client: str | None = None,
) -> ProcedureStep:
    return ProcedureStep(
        run_id="run-r",
        procedure=procedure,
        kind=kind,
        book=book,
        segment=USD_M,
        symbol="BTCUSDT",
        order_id=None if role is None else "8389765",
        client_id=client if client is not None else (None if role is None else cid(role, 7)),
        store=store,
        quantity=None if quantity is None else Decimal(quantity),
        attempt=attempt,
    )


@pytest.mark.parametrize(
    ("kind", "role", "store", "purpose", "operation", "field"),
    [
        (
            StepKind.CANCEL_ENTRY,
            ClientIdRole.ENT,
            OrderKind.ORDER,
            DispatchPurpose.CANCEL_ENTRY,
            WriteOperation.ORDER_CANCEL,
            "origClientOrderId",
        ),
        (
            StepKind.CANCEL_LEFTOVER,
            ClientIdRole.STP,
            OrderKind.ALGO,
            DispatchPurpose.CLEANUP,
            WriteOperation.ALGO_CANCEL,
            "clientAlgoId",
        ),
        (
            StepKind.CANCEL_LEFTOVER,
            ClientIdRole.TKP,
            OrderKind.ORDER,
            DispatchPurpose.CLEANUP,
            WriteOperation.ORDER_CANCEL,
            "origClientOrderId",
        ),
    ],
)
def test_a_cancel_step_is_a_cancel_request_by_our_client_id_in_its_store(
    kind: StepKind,
    role: ClientIdRole,
    store: OrderKind,
    purpose: DispatchPurpose,
    operation: WriteOperation,
    field: str,
) -> None:
    proposed = step(kind, role=role, store=store)
    intent = step_intent(proposed)
    assert type(intent) is SystemIntent
    request = intent.request
    assert type(request) is CancelRequest
    assert request.client_id == proposed.client_id
    assert request.venue_order_id is None
    assert request.store is store
    assert request.scope.segment is USD_M
    assert request.scope.book is RiskBook.LIVE
    assert request.key.symbol == "BTCUSDT"
    assert intent.purpose is purpose
    assert intent.key.strategy_version_id == EMERGENCY_STRATEGY
    assert intent.key.target_ref == proposed.client_id
    # the real trade face sends exactly that cancel to the gate
    params = {"symbol": "BTCUSDT", field: proposed.client_id}
    data = rig(request, params, operation)
    call = (
        data.face.cancel_algo(data.token, request, deadline_ns=DEADLINE)
        if store is OrderKind.ALGO
        else data.face.cancel_order(data.token, request, deadline_ns=DEADLINE)
    )
    asyncio.run(call)
    assert [dict(sent.params) for sent in data.gate.calls] == [params]
    assert data.gate.calls[0].client_id == proposed.client_id


@pytest.mark.parametrize(
    ("role", "purpose", "side", "venue_side"),
    [
        (ClientIdRole.EMG, DispatchPurpose.EMERGENCY, PositionSide.LONG, Side.SELL),
        (ClientIdRole.KFL, DispatchPurpose.KILL_FLATTEN, PositionSide.SHORT, Side.BUY),
    ],
)
def test_a_close_step_is_a_reduce_only_market_of_the_listed_quantity(
    role: ClientIdRole, purpose: DispatchPurpose, side: PositionSide, venue_side: Side
) -> None:
    proposed = step(StepKind.REDUCE_CLOSE, quantity="0.5")
    intent = step_intent(proposed, side=side, role=role, envelope=envelope())
    request = intent.request
    assert type(request) is OrderRequest
    assert (request.order_type, request.reduce_only, request.quantity) == (
        OrderType.MARKET,
        True,
        Decimal("0.5"),
    )
    assert request.side is venue_side
    assert request.stp is StpMode.EXPIRE_MAKER
    assert request.client_id.startswith(f"{role.value}L00")
    assert intent.purpose is purpose
    params = {
        "symbol": "BTCUSDT",
        "side": venue_side.value,
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "type": "MARKET",
        "quantity": "0.5",
        "newClientOrderId": request.client_id,
        "reduceOnly": "true",
        "newOrderRespType": "RESULT",
    }
    data = rig(request, params)
    asyncio.run(data.face.submit_order(data.token, request, deadline_ns=DEADLINE))
    assert [dict(sent.params) for sent in data.gate.calls] == [params]


def test_a_protect_step_is_a_reduce_only_stop_in_the_algo_store() -> None:
    proposed = step(StepKind.PROTECT, procedure=ProcedureKind.PROTECT_ALL, quantity="0.5")
    intent = step_intent(
        proposed, side=PositionSide.LONG, stop_price=Decimal(61000), envelope=envelope()
    )
    request = intent.request
    assert type(request) is AlgoRequest
    assert request.algo_type is AlgoType.STOP_MARKET
    assert (request.reduce_only, request.close_position, request.quantity) == (
        True,
        False,
        Decimal("0.5"),
    )
    assert intent.purpose is DispatchPurpose.PROTECT_STOP
    params = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "clientAlgoId": request.client_id,
        "workingType": "MARK_PRICE",
        "priceProtect": "FALSE",
        "quantity": "0.5",
        "reduceOnly": "true",
        "triggerPrice": "61000",
    }
    data = rig(request, params, WriteOperation.ALGO_NEW)
    asyncio.run(data.face.submit_algo(data.token, request, deadline_ns=DEADLINE))
    assert [dict(sent.params) for sent in data.gate.calls] == [params]


def test_the_intent_and_client_id_are_re_derived_identically_after_a_restart() -> None:
    first = step_intent(step(StepKind.REDUCE_CLOSE, quantity="0.5"), side=PositionSide.LONG,
                        role=ClientIdRole.KFL)  # fmt: skip
    again = step_intent(step(StepKind.REDUCE_CLOSE, quantity="0.5"), side=PositionSide.LONG,
                        role=ClientIdRole.KFL)  # fmt: skip
    assert first.request == again.request
    assert first.request.dispatch_key == again.request.dispatch_key
    other = step_intent(
        step(StepKind.REDUCE_CLOSE, quantity="0.5", attempt=2),
        side=PositionSide.LONG,
        role=ClientIdRole.KFL,
    )
    assert type(other.request) is OrderRequest
    assert type(first.request) is OrderRequest
    assert other.request.client_id != first.request.client_id


def test_a_simulation_book_step_names_the_simulation_scope() -> None:
    proposed = step(
        StepKind.CANCEL_ENTRY,
        role=ClientIdRole.ENT,
        store=OrderKind.ORDER,
        book=BookLetter.SIMULATION,
        client=cid(ClientIdRole.ENT, 7, "S"),
    )
    request = step_intent(proposed).request
    assert request.scope.book is RiskBook.SIMULATION


@pytest.mark.parametrize(
    "bad",
    [
        step(StepKind.CANCEL_ENTRY, role=ClientIdRole.ENT, store=None),
        step(StepKind.CANCEL_ENTRY, store=OrderKind.ORDER, client="web_foreign_1"),
        step(StepKind.CANCEL_ENTRY, store=OrderKind.ORDER, client=cid(ClientIdRole.ENT, 7, "P")),
        step(StepKind.CANCEL_ENTRY, store=OrderKind.ORDER, client=cid(ClientIdRole.GPS, 7)),
        step(StepKind.STOP_LIVE),
    ],
)
def test_a_step_that_cannot_name_its_target_is_refused(bad: ProcedureStep) -> None:
    with pytest.raises((EmergencyError, ValueError)):
        step_intent(bad)


def test_a_close_needs_its_role_side_and_quantity_and_a_protection_its_durable_level() -> None:
    close = step(StepKind.REDUCE_CLOSE, quantity="0.5")
    with pytest.raises(EmergencyError):
        step_intent(close, side=PositionSide.LONG, role=ClientIdRole.ENT)
    with pytest.raises(EmergencyError):
        step_intent(close, side=PositionSide.BOTH, role=ClientIdRole.EMG)
    with pytest.raises(EmergencyError):
        step_intent(step(StepKind.REDUCE_CLOSE), side=PositionSide.LONG, role=ClientIdRole.EMG)
    protect = step(StepKind.PROTECT, quantity="0.5")
    for level in (None, Decimal(0), Decimal("NaN"), 61000):
        with pytest.raises(EmergencyError):
            step_intent(protect, side=PositionSide.LONG, stop_price=level)  # type: ignore[arg-type]


def test_a_risk_increasing_envelope_is_refused_for_a_system_close() -> None:
    increasing = replace(envelope(), effect=GateEffect.RISK_INCREASING)
    with pytest.raises(ValueError, match="E2_SYSTEM_ENVELOPE_MISMATCH"):
        step_intent(
            step(StepKind.REDUCE_CLOSE, quantity="0.5"),
            side=PositionSide.LONG,
            role=ClientIdRole.EMG,
            envelope=increasing,
        )
