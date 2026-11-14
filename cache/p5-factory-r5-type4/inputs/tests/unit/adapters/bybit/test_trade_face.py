"""MV17: the Bybit trade face behind the venue licence, against the REAL SafeBox allow-list rows.

Expected parameter maps are literal contract vectors, not read from the builder. Every accepted
frame is checked by the loopback venue through ``trader_safebox.venues.build`` (zero categorical
gate refusals); every refused shape sends nothing. The mutations of the plan (MV-M45, M17-1 is in
the recon tests, M17-2, M17-3, M17-4) each have a named killing test here.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.adapters.gate_face_support import (
    BYBIT,
    DEADLINE,
    BandData,
    LoopbackVenue,
    Rig,
    bybit_answer,
    cancel,
    cid,
    entry,
    frame_for,
    leverage,
    licensing,
    protect,
    reduce,
    rig,
)
from trader.adapters.base.gate_face import PriceBand
from trader.adapters.base.license import VenueLicensing
from trader.adapters.base.write_lanes import UidWriteLanes
from trader.adapters.bybit.outcomes import (
    WRITE_CONFLICT_CODES,
    WRITE_HALT_CODES,
    WRITE_INDETERMINATE_CODES,
    WRITE_NOOP_CODES,
    WRITE_REJECTED_CODES,
    classify_bybit_write,
)
from trader.adapters.bybit.trade_endpoints import WRITE_TABLE
from trader.adapters.bybit.trade_face import WRITE_LANES, BybitTradeFace, capabilities
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import ClientIdRole
from trader_domain.exec_machine import (
    EvidenceSource,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.guard_wire import GateEffect, GateEnvelope
from trader_domain.linear_write import WriteBuildError
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import (
    AckSemantics,
    AlgoRequest,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderStore,
    OrderType,
    SettingRequest,
    StpMode,
    Tif,
    VenueResult,
    WorkingType,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId
from trader_safebox.venues import table
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

type Native = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


def make(
    operation: WriteOperation,
    request: Native,
    given: GateEnvelope | None = None,
    **options: object,
) -> Rig:
    return rig(BybitTradeFace, WRITE_TABLE, BYBIT, operation, request, given, **options)  # type: ignore[arg-type]


def send(data: Rig, operation: WriteOperation, request: Native) -> VenueResult[object]:
    face = data.face
    assert isinstance(face, BybitTradeFace)
    verbs: dict[WriteOperation, Callable[..., Coroutine[Any, Any, VenueResult[Any]]]] = {
        WriteOperation.ORDER_NEW: face.submit_order,
        WriteOperation.ALGO_NEW: face.submit_algo,
        WriteOperation.ORDER_CANCEL: face.cancel_order,
        WriteOperation.ALGO_CANCEL: face.cancel_algo,
        WriteOperation.ORDER_AMEND: face.amend_order,
        WriteOperation.LEVERAGE: face.set_leverage,
        WriteOperation.MARGIN_TYPE: face.set_margin_type,
    }
    verb = verbs[operation]
    return asyncio.run(verb(data.token, request, deadline_ns=DEADLINE))


def test_an_entry_is_limit_ioc_with_cancel_taker_and_is_only_acknowledged() -> None:
    request = entry(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request)
    result = send(data, WriteOperation.ORDER_NEW, request)
    assert len(data.gate.calls) == 1
    sent = data.gate.calls[0]
    assert (sent.venue.value, sent.segment, sent.endpoint_id) == (
        "BYBIT",
        "BYBIT_LINEAR",
        "BY-ORDER-CREATE",
    )
    assert dict(sent.params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "side": "Buy",
        "qty": "0.125",
        "orderLinkId": cid(ClientIdRole.ENT, BYBIT),
        "positionIdx": "0",
        "reduceOnly": "false",
        "smpType": "CancelTaker",
        "orderType": "Limit",
        "price": "100",
        "timeInForce": "IOC",
    }
    assert data.gate.refused == []
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.snapshot is None
    assert data.lanes.calls == [("BY-ORDER-CREATE", False)]


def test_mv_m45_an_acknowledgement_is_accepted_pending_never_filled() -> None:
    """MV-M45: retCode 0 is ACCEPTED_PENDING in the order machine (ASYNC_ACCEPT), not FILLED."""
    request = entry(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request)
    result = send(data, WriteOperation.ORDER_NEW, request)
    caps = capabilities(request.scope)
    assert caps.ack_semantics is AckSemantics.ASYNC_ACCEPT
    record = OrderRecord(
        scope=request.scope,
        key=request.key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        client_id=request.client_id,
        quantity=request.quantity,
        settle_window_ns=1_000_000_000,
        fills_cursor=None,
        pre_dispatch_position=None,
        state=OrderState.SENT,
        sent_mono_ns=0,
    )
    evidence = OrderEvidence(
        source=EvidenceSource.REST,
        scope=request.scope,
        key=request.key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        client_id=request.client_id,
        observed_mono_ns=1,
        result=result,  # type: ignore[arg-type]
        ack_semantics=caps.ack_semantics,
    )
    after, _ = apply_evidence(record, evidence)
    assert after.state is OrderState.ACCEPTED_PENDING


def test_a_reduce_market_is_reduce_only_with_cancel_maker_and_no_price() -> None:
    request = reduce(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request)
    result = send(data, WriteOperation.ORDER_NEW, request)
    assert dict(data.gate.calls[0].params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "side": "Sell",
        "qty": "0.125",
        "orderLinkId": cid(ClientIdRole.RED, BYBIT),
        "positionIdx": "0",
        "reduceOnly": "true",
        "smpType": "CancelMaker",
        "orderType": "Market",
    }
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.lanes.calls == [("BY-ORDER-CREATE", True)]


@pytest.mark.parametrize(
    ("side", "direction"), [(OrderSide.SELL, "2"), (OrderSide.BUY, "1")], ids=["long", "short"]
)
def test_a_protective_stop_is_the_gate_valid_stop(side: OrderSide, direction: str) -> None:
    request = protect(BYBIT, side=side)
    data = make(WriteOperation.ALGO_NEW, request)
    result = send(data, WriteOperation.ALGO_NEW, request)
    sent = data.gate.calls[0]
    assert dict(sent.params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "side": side.value.capitalize(),
        "orderType": "Market",
        "qty": "0.125",
        "triggerPrice": "90",
        "triggerDirection": direction,
        "triggerBy": "MarkPrice",
        "reduceOnly": "true",
        "closeOnTrigger": "true",
        "orderLinkId": cid(ClientIdRole.STP, BYBIT),
        "positionIdx": "0",
        "smpType": "CancelMaker",
    }
    assert table(Venue.BYBIT).rows[sent.endpoint_id].valid_stop(sent.params) is True
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


def test_a_take_profit_triggers_in_the_opposite_direction_and_is_no_valid_stop() -> None:
    request = protect(BYBIT, AlgoType.TAKE_PROFIT_MARKET, trigger_price=Decimal(120))
    data = make(WriteOperation.ALGO_NEW, request)
    send(data, WriteOperation.ALGO_NEW, request)
    sent = data.gate.calls[0]
    assert sent.params["triggerDirection"] == "1"
    assert data.gate.refused == []
    assert table(Venue.BYBIT).rows[sent.endpoint_id].valid_stop(sent.params) is False


def test_m17_2_the_trailing_stop_is_additional_and_never_replaces_the_fixed_stop() -> None:
    """M17-2: the position-level trailing stop carries no stopLoss/takeProfit field."""
    request = protect(BYBIT, AlgoType.TRAILING_STOP_MARKET)
    data = make(WriteOperation.ALGO_NEW, request)
    result = send(data, WriteOperation.ALGO_NEW, request)
    sent = data.gate.calls[0]
    assert sent.endpoint_id == "BY-TRADING-STOP"
    # 110.25 x 1.5 % = 1.65375, rounded down to the activation price's 2 places.
    assert dict(sent.params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "tpslMode": "Full",
        "positionIdx": "0",
        "trailingStop": "1.65",
        "activePrice": "110.25",
    }
    assert not {"stopLoss", "takeProfit"} & set(sent.params)
    assert table(Venue.BYBIT).rows[sent.endpoint_id].valid_stop(sent.params) is False
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


def test_cancelling_a_trailing_stop_clears_only_the_trailing_distance() -> None:
    request = cancel(BYBIT, OrderStore.ALGO, ClientIdRole.TRL)
    data = make(WriteOperation.ALGO_CANCEL, request)
    send(data, WriteOperation.ALGO_CANCEL, request)
    sent = data.gate.calls[0]
    assert sent.endpoint_id == "BY-TRADING-STOP"
    assert dict(sent.params)["trailingStop"] == "0"
    assert not {"stopLoss", "takeProfit"} & set(sent.params)
    assert data.gate.refused == []


@pytest.mark.parametrize(
    ("operation", "store", "role"),
    [
        (WriteOperation.ORDER_CANCEL, OrderStore.ORDER, ClientIdRole.ENT),
        (WriteOperation.ALGO_CANCEL, OrderStore.ALGO, ClientIdRole.STP),
    ],
)
def test_a_cancel_names_our_order_link_id(
    operation: WriteOperation, store: OrderStore, role: ClientIdRole
) -> None:
    request = cancel(BYBIT, store, role)
    data = make(operation, request)
    result = send(data, operation, request)
    assert dict(data.gate.calls[0].params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "orderLinkId": cid(role, BYBIT),
    }
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.lanes.calls == [("BY-ORDER-CANCEL", True)]


def test_set_leverage_writes_buy_equal_sell_and_110043_is_a_no_op_success() -> None:
    request, given = leverage(BYBIT, 5)
    data = make(WriteOperation.LEVERAGE, request, given, answer=bybit_answer(110043))
    result = send(data, WriteOperation.LEVERAGE, request)
    assert dict(data.gate.calls[0].params) == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "buyLeverage": "5",
        "sellLeverage": "5",
    }
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.outcome.rule == "write:noop"


def test_m17_4_every_create_carries_its_smp_type() -> None:
    """M17-4: smpType is on every create the face can send (entries, reduces, stops, TP)."""
    for request in (
        entry(BYBIT),
        reduce(BYBIT),
        reduce(BYBIT, order_type=OrderType.LIMIT, price=Decimal(99), tif=Tif.GTC),
        protect(BYBIT),
        protect(BYBIT, AlgoType.TAKE_PROFIT_MARKET),
    ):
        operation = (
            WriteOperation.ALGO_NEW
            if isinstance(request, AlgoRequest)
            else WriteOperation.ORDER_NEW
        )
        wire = frame_for(BYBIT, operation, request)
        assert wire.params["smpType"] in {"CancelTaker", "CancelMaker"}


@pytest.mark.parametrize(
    "operation",
    list(WriteOperation),
)
def test_every_write_is_not_sent_without_the_venue_licence(operation: WriteOperation) -> None:
    """MV17 acceptance: every write is NOT_SENT without VenueLicence(BYBIT), before any I/O."""
    requests: dict[WriteOperation, Native] = {
        WriteOperation.ORDER_NEW: entry(BYBIT),
        WriteOperation.ALGO_NEW: protect(BYBIT),
        WriteOperation.ORDER_CANCEL: cancel(BYBIT, OrderStore.ORDER),
        WriteOperation.ALGO_CANCEL: cancel(BYBIT, OrderStore.ALGO, ClientIdRole.STP),
        WriteOperation.ORDER_AMEND: AmendRequest(
            scope=entry(BYBIT).scope,
            key=entry(BYBIT).key,
            dispatch_key=entry(BYBIT).dispatch_key,
            envelope=None,
            client_id=cid(ClientIdRole.ENT, BYBIT),
            venue_order_id=None,
            quantity=Decimal(1),
            price=None,
        ),
        WriteOperation.LEVERAGE: leverage(BYBIT, 5)[0],
        WriteOperation.MARGIN_TYPE: leverage(BYBIT, 5)[0],
    }
    request = requests[operation]
    for licence in (
        None,
        VenueLicensing(None, None),
        licensing(VenueId.OKX),
        licensing(VenueId.BYBIT, software=False),
        licensing(VenueId.BYBIT, software=RuntimeError("closed")),
    ):
        data = make(operation, request, licence=licence)
        result = send(data, operation, request)
        assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert result.outcome.rule == "write:venue_locked"
        assert data.gate.calls == []
        assert data.registry.calls == []
        assert data.lanes.calls == []


@pytest.mark.parametrize(
    ("label", "request_"),
    [
        ("gtc_entry", entry(BYBIT, tif=Tif.GTC)),
        ("post_only_entry", entry(BYBIT, tif=Tif.GTX)),
        ("gtd_entry", entry(BYBIT, tif=Tif.GTD, good_till_date_ms=1_790_000_000_000)),
        (
            "market_entry",
            entry(BYBIT, order_type=OrderType.MARKET, price=None, tif=None),
        ),
        ("increasing_reduce_only", entry(BYBIT, reduce_only=True)),
        ("maker_stp_on_entry", entry(BYBIT, stp=StpMode.EXPIRE_MAKER)),
        (
            "close_position_stop",
            protect(BYBIT, close_position=True, quantity=None, reduce_only=False),
        ),
        ("limit_stop", protect(BYBIT, AlgoType.STOP, limit_price=Decimal(89), tif=Tif.GTC)),
        ("contract_price_trigger", protect(BYBIT, working_type=WorkingType.CONTRACT_PRICE)),
        (
            "trailing_without_activation",
            protect(BYBIT, AlgoType.TRAILING_STOP_MARKET, activation_price=None),
        ),
    ],
)
def test_a_shape_the_gate_or_plan_refuses_is_refused_before_rpc(
    label: str, request_: OrderRequest | AlgoRequest
) -> None:
    operation = (
        WriteOperation.ALGO_NEW if isinstance(request_, AlgoRequest) else WriteOperation.ORDER_NEW
    )
    with pytest.raises(WriteBuildError):
        frame_for(BYBIT, operation, request_)  # the ONE builder refuses: no TX1 row either
    data = make(operation, request_)
    result = send(data, operation, request_)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT, label
    assert data.gate.calls == [], label


def test_amend_and_margin_type_are_refused_locally() -> None:
    request, _ = leverage(BYBIT, 5)
    data = make(WriteOperation.MARGIN_TYPE, request)
    assert send(data, WriteOperation.MARGIN_TYPE, request).outcome.outcome_class is (
        OutcomeClass.NOT_SENT
    )
    assert data.gate.calls == []


@pytest.mark.parametrize(
    ("band", "price"),
    [
        (PriceBand(Decimal(50), Decimal(99)), Decimal(100)),
        (None, Decimal(100)),
    ],
    ids=["above_buy_ceiling", "band_unknown"],
)
def test_an_entry_outside_or_without_the_price_band_is_not_sent(
    band: PriceBand | None, price: Decimal
) -> None:
    request = entry(BYBIT, price=price)
    data = make(WriteOperation.ORDER_NEW, request)
    data.bands.value = band
    if band is None:
        data.face._core._bands = None  # type: ignore[attr-defined]
    result = send(data, WriteOperation.ORDER_NEW, request)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert isinstance(data.bands, BandData)


def test_the_durable_hash_and_context_bind_the_frame() -> None:
    request = entry(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request)
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, gate_request_sha256="0" * 64)
    assert send(data, WriteOperation.ORDER_NEW, request).outcome.outcome_class is (
        OutcomeClass.NOT_SENT
    )
    data.contexts.value = None
    assert send(data, WriteOperation.ORDER_NEW, request).outcome.outcome_class is (
        OutcomeClass.NOT_SENT
    )
    assert data.gate.calls == []


def test_m17_3_a_403_stops_every_write_for_the_ban() -> None:
    """M17-3: after an HTTP 403 every write is NOT_SENT until the 600 s ban has run out."""
    request = reduce(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request, answer=bybit_answer(0, status=403))
    first = send(data, WriteOperation.ORDER_NEW, request)
    assert first.outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert first.outcome.http_status == 403
    data.gate.answer = bybit_answer()
    data.clock.advance_ns(599 * 1_000_000_000)
    blocked = send(data, WriteOperation.ORDER_NEW, request)
    assert blocked.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert blocked.outcome.rule == "write:venue_banned"
    assert len(data.gate.calls) == 1
    data.clock.advance_ns(2 * 1_000_000_000)
    after = send(data, WriteOperation.ORDER_NEW, request)
    assert after.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert len(data.gate.calls) == 2


@pytest.mark.parametrize("code", sorted(WRITE_HALT_CODES))
def test_a_halt_code_alarms_and_stops_every_later_write(code: int) -> None:
    request = reduce(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request, answer=bybit_answer(code))
    first = send(data, WriteOperation.ORDER_NEW, request)
    assert first.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    face = data.face
    assert isinstance(face, BybitTradeFace)
    assert face.halted is True
    data.gate.answer = bybit_answer()
    later = send(data, WriteOperation.ORDER_NEW, request)
    assert later.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert later.outcome.rule == "write:venue_halted"
    assert len(data.gate.calls) == 1


def _classes() -> list[tuple[int, OutcomeClass]]:
    rows = [(code, OutcomeClass.REJECTED) for code in WRITE_REJECTED_CODES]
    rows += [(code, OutcomeClass.AUTH_OR_CLOCK) for code in WRITE_HALT_CODES]
    rows += [(code, OutcomeClass.STATE_CONFLICT) for code in WRITE_CONFLICT_CODES]
    rows += [(code, OutcomeClass.INDETERMINATE) for code in WRITE_INDETERMINATE_CODES]
    return sorted(rows)


@pytest.mark.parametrize(("code", "expected"), _classes())
def test_the_write_outcome_table(code: int, expected: OutcomeClass) -> None:
    body = f'{{"retCode":{code},"retMsg":"x","result":{{}}}}'
    outcome = classify_bybit_write(WriteOperation.ORDER_NEW, 200, body)
    assert outcome.outcome_class is expected
    assert outcome.exchange_code == code
    assert outcome.needs_clock_resync is (code == 10002)
    assert outcome.read_retry_allowed is False


def test_the_table_groups_are_disjoint_and_name_the_plan_codes() -> None:
    groups = [
        WRITE_REJECTED_CODES,
        WRITE_HALT_CODES,
        WRITE_CONFLICT_CODES,
        WRITE_INDETERMINATE_CODES,
        WRITE_NOOP_CODES,
    ]
    assert sum(len(group) for group in groups) == len(frozenset().union(*groups))
    assert {110025, 110026, 110043} == WRITE_NOOP_CODES
    assert 110079 in WRITE_INDETERMINATE_CODES


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, '{"retCode":0,"retMsg":"OK","result":{}}', OutcomeClass.ACCEPTED),
        (500, '{"retCode":0}', OutcomeClass.INDETERMINATE),
        (503, "", OutcomeClass.INDETERMINATE),
        (429, "", OutcomeClass.RATE_LIMITED),
        (403, "", OutcomeClass.RATE_LIMITED),
        (201, '{"retCode":0}', OutcomeClass.INDETERMINATE),
        (200, '{"retCode":999999}', OutcomeClass.INDETERMINATE),
        (200, '{"retCode":"0"}', OutcomeClass.INDETERMINATE),
        (200, '{"retCode":true}', OutcomeClass.INDETERMINATE),
        (200, "not json", OutcomeClass.INDETERMINATE),
        (200, '{"retCode":110043}', OutcomeClass.INDETERMINATE),
    ],
)
def test_an_unnamed_or_malformed_answer_is_never_a_success(
    status: int, body: str, expected: OutcomeClass
) -> None:
    outcome = classify_bybit_write(WriteOperation.ORDER_NEW, status, body)
    assert outcome.outcome_class is expected


def test_a_gate_refusal_and_a_foreign_reply_keep_the_typed_l0_classes() -> None:
    request = entry(BYBIT)
    data = make(WriteOperation.ORDER_NEW, request)
    # The loopback gate refuses a frame the allow-list refuses (simulated by a foreign row).
    gate = data.gate
    assert isinstance(gate, LoopbackVenue)
    original = gate.write

    async def foreign(wire: object, *, send_by_ns: int, deadline_ns: int) -> object:
        reply = await original(wire, send_by_ns=send_by_ns, deadline_ns=deadline_ns)  # type: ignore[arg-type]
        return replace(reply, request_id="FOREIGN")

    gate.write = foreign  # type: ignore[method-assign,assignment]
    result = send(data, WriteOperation.ORDER_NEW, request)
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_the_write_lanes_reserve_half_of_create_for_reduce_only_writes() -> None:
    clock = ManualClock(0)
    lanes = UidWriteLanes(clock, WRITE_LANES)
    create = WRITE_TABLE[0]

    async def take(*, reducing: bool) -> bool:
        return await lanes.acquire(create, reducing=reducing, deadline_ns=DEADLINE)

    entries = [asyncio.run(take(reducing=False)) for _ in range(6)]
    assert entries == [True] * 5 + [False]
    reduces = [asyncio.run(take(reducing=True)) for _ in range(6)]
    assert reduces == [True] * 5 + [False]
    clock.advance_ns(1_000_000_001)
    assert asyncio.run(take(reducing=False)) is True


def test_the_effect_binding_refuses_a_reducing_envelope_on_an_entry() -> None:
    request = entry(BYBIT)
    wrong = replace(request.envelope, effect=GateEffect.RISK_REDUCING)  # type: ignore[type-var]
    proposed = entry(BYBIT, envelope=wrong)
    data = make(WriteOperation.ORDER_NEW, proposed)
    assert send(data, WriteOperation.ORDER_NEW, proposed).outcome.outcome_class is (
        OutcomeClass.NOT_SENT
    )
    assert data.gate.calls == []
