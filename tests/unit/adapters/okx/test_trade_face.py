"""MV18: the OKX trade face behind the venue licence, against the REAL SafeBox allow-list rows.

Expected parameter maps are literal contract vectors. The plan's mutations (MV-M44, M18-1, M18-3,
M18-4; M18-2 is in the recon tests) each have a named killing test here.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.adapters.gate_face_support import (
    DEADLINE,
    NOT_AFTER_MS,
    OKX,
    Rig,
    cancel,
    cid,
    entry,
    frame_for,
    leverage,
    licensing,
    okx_answer,
    protect,
    reduce,
    rig,
)
from trader.adapters.base.gate_face import PriceBand
from trader.adapters.okx.outcomes import (
    WRITE_CONFLICT_CODES,
    WRITE_HALT_CODES,
    WRITE_INDETERMINATE_CODES,
    WRITE_RATE_CODES,
    WRITE_REJECTED_CODES,
    classify_okx_write,
)
from trader.adapters.okx.trade_endpoints import WRITE_TABLE
from trader.adapters.okx.trade_face import OkxTradeFace, capabilities, stored_expiry_ms
from trader_domain.contract_family import QuantityUnit
from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import GateEnvelope
from trader_domain.linear_write import WriteBuildError, frame_sha256
from trader_domain.okx_write import contracts_from_base
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderStore,
    OrderType,
    SettingRequest,
    Tif,
    VenueResult,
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
    return rig(OkxTradeFace, WRITE_TABLE, OKX, operation, request, given, **options)  # type: ignore[arg-type]


def send(data: Rig, operation: WriteOperation, request: Native) -> VenueResult[object]:
    face = data.face
    assert isinstance(face, OkxTradeFace)
    verbs: dict[WriteOperation, Callable[..., Coroutine[Any, Any, VenueResult[Any]]]] = {
        WriteOperation.ORDER_NEW: face.submit_order,
        WriteOperation.ALGO_NEW: face.submit_algo,
        WriteOperation.ORDER_CANCEL: face.cancel_order,
        WriteOperation.ALGO_CANCEL: face.cancel_algo,
        WriteOperation.ORDER_AMEND: face.amend_order,
        WriteOperation.LEVERAGE: face.set_leverage,
        WriteOperation.MARGIN_TYPE: face.set_margin_type,
    }
    return asyncio.run(verbs[operation](data.token, request, deadline_ns=DEADLINE))


def test_an_entry_is_ioc_isolated_tagged_with_cancel_taker_and_exp_time() -> None:
    request = entry(OKX, quantity=Decimal(3))
    data = make(WriteOperation.ORDER_NEW, request)
    result = send(data, WriteOperation.ORDER_NEW, request)
    sent = data.gate.calls[0]
    assert (sent.venue.value, sent.segment, sent.endpoint_id) == ("OKX", "OKX_SWAP", "OK-ORDER")
    assert dict(sent.params) == {
        "instId": "BTC-USDT-SWAP",
        "tdMode": "isolated",
        "side": "buy",
        "sz": "3",
        "clOrdId": cid(ClientIdRole.ENT, OKX),
        "tag": "aitrader",
        "reduceOnly": "false",
        "stpMode": "cancel_taker",
        "expTime": str(NOT_AFTER_MS),
        "ordType": "ioc",
        "px": "100",
    }
    assert data.gate.refused == []
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.snapshot is None


def test_mv_m44_the_client_order_id_has_no_dash_and_fits_okx() -> None:
    """MV-M44: clOrdId is the AMENDMENT 4 grammar: 32 alphanumerics, never a "-"."""
    wire = frame_for(OKX, WriteOperation.ORDER_NEW, entry(OKX))
    value = wire.params["clOrdId"]
    assert "-" not in value
    assert value.isalnum()
    assert len(value) <= 32
    with pytest.raises(ValueError, match="client"):
        entry(OKX, client_id="ent-" + value[4:])


def test_without_the_plan_horizon_an_entry_is_refused_but_never_a_reduce() -> None:
    with pytest.raises(WriteBuildError):
        frame_for(OKX, WriteOperation.ORDER_NEW, entry(OKX), not_after_ms=None)
    close = frame_for(OKX, WriteOperation.ORDER_NEW, reduce(OKX), not_after_ms=None)
    assert "expTime" not in close.params
    assert close.params["ordType"] == "optimal_limit_ioc"


def test_the_emergency_close_is_optimal_limit_ioc_reduce_only() -> None:
    request = reduce(OKX, quantity=Decimal(2))
    data = make(WriteOperation.ORDER_NEW, request)
    result = send(data, WriteOperation.ORDER_NEW, request)
    params = dict(data.gate.calls[0].params)
    assert params["ordType"] == "optimal_limit_ioc"
    assert params["reduceOnly"] == "true"
    assert params["stpMode"] == "cancel_maker"
    assert "px" not in params
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


def test_a_protective_stop_is_the_gate_valid_stop_with_quantity_cover() -> None:
    request = protect(OKX, quantity=Decimal(3))
    data = make(WriteOperation.ALGO_NEW, request)
    result = send(data, WriteOperation.ALGO_NEW, request)
    sent = data.gate.calls[0]
    assert dict(sent.params) == {
        "instId": "BTC-USDT-SWAP",
        "tdMode": "isolated",
        "side": "sell",
        "sz": "3",
        "reduceOnly": "true",
        "algoClOrdId": cid(ClientIdRole.STP, OKX),
        "tag": "aitrader",
        "ordType": "conditional",
        "slTriggerPx": "90",
        "slOrdPx": "-1",
        "slTriggerPxType": "mark",
    }
    assert table(Venue.OKX).rows[sent.endpoint_id].valid_stop(sent.params) is True
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


def test_m18_1_take_profit_and_stop_loss_are_never_one_net_conditional() -> None:
    """M18-1: every conditional the builder makes carries exactly one leg."""
    for request in (
        protect(OKX, quantity=Decimal(3)),
        protect(OKX, AlgoType.TAKE_PROFIT_MARKET, quantity=Decimal(3), trigger_price=Decimal(120)),
    ):
        params = frame_for(OKX, WriteOperation.ALGO_NEW, request).params
        assert params["ordType"] == "conditional"
        assert ("slTriggerPx" in params) != ("tpTriggerPx" in params)


def test_the_trailing_stop_is_move_order_stop_with_a_ratio() -> None:
    request = protect(OKX, AlgoType.TRAILING_STOP_MARKET, quantity=Decimal(3))
    data = make(WriteOperation.ALGO_NEW, request)
    send(data, WriteOperation.ALGO_NEW, request)
    params = dict(data.gate.calls[0].params)
    assert params["ordType"] == "move_order_stop"
    assert params["callbackRatio"] == "0.015"
    assert params["activePx"] == "110.25"
    assert not {"slTriggerPx", "tpTriggerPx"} & set(params)
    assert data.gate.refused == []


def test_m18_3_sz_is_sent_in_contracts_never_in_coins() -> None:
    """M18-3: OKX_SWAP quantities are CONTRACT_LINEAR; the builder never converts them."""
    assert capabilities(entry(OKX).scope).qty_unit is QuantityUnit.CONTRACT_LINEAR
    params = frame_for(OKX, WriteOperation.ORDER_NEW, entry(OKX, quantity=Decimal(7))).params
    assert params["sz"] == "7"
    # floor(base / contract_value / lotSz) x lotSz, at least minSz (MV18).
    assert contracts_from_base(Decimal("0.0537"), Decimal("0.01"), Decimal(1), Decimal(1)) == 5
    assert contracts_from_base(
        Decimal("0.0537"), Decimal("0.01"), Decimal("0.1"), Decimal("0.1")
    ) == Decimal("5.3")
    assert contracts_from_base(Decimal("0.009"), Decimal("0.01"), Decimal(1), Decimal(1)) is None


@pytest.mark.parametrize(
    ("side", "price", "sent"),
    [
        (OrderSide.BUY, Decimal(150), True),
        (OrderSide.BUY, Decimal("150.01"), False),
        (OrderSide.SELL, Decimal(50), True),
        (OrderSide.SELL, Decimal("49.99"), False),
    ],
)
def test_m18_4_a_price_outside_the_band_is_never_sent(
    side: OrderSide, price: Decimal, sent: bool
) -> None:
    """M18-4: px must sit inside [sellLmt, buyLmt] = [50, 150] of the rig's band."""
    request = reduce(OKX, order_type=OrderType.LIMIT, price=price, tif=Tif.IOC, side=side)
    data = make(WriteOperation.ORDER_NEW, request)
    data.bands.value = PriceBand(Decimal(50), Decimal(150))
    result = send(data, WriteOperation.ORDER_NEW, request)
    assert (len(data.gate.calls) == 1) is sent
    assert (result.outcome.outcome_class is OutcomeClass.ACCEPTED) is sent


@pytest.mark.parametrize(
    ("operation", "store", "role", "field"),
    [
        (WriteOperation.ORDER_CANCEL, OrderStore.ORDER, ClientIdRole.ENT, "clOrdId"),
        (WriteOperation.ALGO_CANCEL, OrderStore.ALGO, ClientIdRole.STP, "algoClOrdId"),
    ],
)
def test_a_cancel_names_our_client_id_in_its_store(
    operation: WriteOperation, store: OrderStore, role: ClientIdRole, field: str
) -> None:
    request = cancel(OKX, store, role)
    data = make(operation, request)
    result = send(data, operation, request)
    assert dict(data.gate.calls[0].params) == {"instId": "BTC-USDT-SWAP", field: cid(role, OKX)}
    assert data.gate.refused == []
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


def test_set_leverage_is_isolated() -> None:
    request, given = leverage(OKX, 7)
    data = make(WriteOperation.LEVERAGE, request, given, answer=okx_answer(s_code=None))
    result = send(data, WriteOperation.LEVERAGE, request)
    assert dict(data.gate.calls[0].params) == {
        "instId": "BTC-USDT-SWAP",
        "lever": "7",
        "mgnMode": "isolated",
    }
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED


@pytest.mark.parametrize("operation", list(WriteOperation))
def test_every_write_is_not_sent_without_the_venue_licence(operation: WriteOperation) -> None:
    """MV18 acceptance: every write is NOT_SENT without VenueLicence(OKX)."""
    requests: dict[WriteOperation, Native] = {
        WriteOperation.ORDER_NEW: entry(OKX),
        WriteOperation.ALGO_NEW: protect(OKX),
        WriteOperation.ORDER_CANCEL: cancel(OKX, OrderStore.ORDER),
        WriteOperation.ALGO_CANCEL: cancel(OKX, OrderStore.ALGO, ClientIdRole.STP),
        WriteOperation.ORDER_AMEND: cancel(OKX, OrderStore.ORDER),
        WriteOperation.LEVERAGE: leverage(OKX, 5)[0],
        WriteOperation.MARGIN_TYPE: leverage(OKX, 5)[0],
    }
    request = requests[operation]
    for licence in (None, licensing(VenueId.BYBIT), licensing(VenueId.OKX, software=False)):
        data = make(operation, request, licence=licence)
        result = send(data, operation, request)
        assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert result.outcome.rule == "write:venue_locked"
        assert data.gate.calls == []


@pytest.mark.parametrize(
    ("label", "request_"),
    [
        ("limit_entry", entry(OKX, tif=Tif.GTC)),
        ("post_only_entry", entry(OKX, tif=Tif.GTX)),
        ("market_entry", entry(OKX, order_type=OrderType.MARKET, price=None, tif=None)),
        ("close_fraction", protect(OKX, close_position=True, quantity=None, reduce_only=False)),
        ("limit_stop", protect(OKX, AlgoType.STOP, limit_price=Decimal(89), tif=Tif.GTC)),
    ],
)
def test_a_shape_the_gate_or_plan_refuses_is_refused_before_rpc(
    label: str, request_: OrderRequest | AlgoRequest
) -> None:
    operation = (
        WriteOperation.ALGO_NEW if isinstance(request_, AlgoRequest) else WriteOperation.ORDER_NEW
    )
    with pytest.raises(WriteBuildError):
        frame_for(OKX, operation, request_)
    data = make(operation, request_)
    assert send(data, operation, request_).outcome.outcome_class is OutcomeClass.NOT_SENT, label
    assert data.gate.calls == [], label


@pytest.mark.parametrize("code", sorted(WRITE_HALT_CODES))
def test_an_auth_or_clock_code_halts_every_later_write(code: int) -> None:
    request = reduce(OKX)
    data = make(WriteOperation.ORDER_NEW, request, answer=okx_answer("1", str(code)))
    first = send(data, WriteOperation.ORDER_NEW, request)
    assert first.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    assert isinstance(first.outcome, ClassifiedWriteOutcome)
    assert first.outcome.needs_clock_resync is (code == 50102)
    data.gate.answer = okx_answer()
    later = send(data, WriteOperation.ORDER_NEW, request)
    assert later.outcome.rule == "write:venue_halted"
    assert len(data.gate.calls) == 1


def _classes() -> list[tuple[int, OutcomeClass]]:
    rows = [(code, OutcomeClass.REJECTED) for code in WRITE_REJECTED_CODES]
    rows += [(code, OutcomeClass.AUTH_OR_CLOCK) for code in WRITE_HALT_CODES]
    rows += [(code, OutcomeClass.STATE_CONFLICT) for code in WRITE_CONFLICT_CODES]
    rows += [(code, OutcomeClass.INDETERMINATE) for code in WRITE_INDETERMINATE_CODES]
    rows += [(code, OutcomeClass.RATE_LIMITED) for code in WRITE_RATE_CODES]
    return sorted(rows)


@pytest.mark.parametrize(("code", "expected"), _classes())
def test_the_item_s_code_decides_a_failed_single_order(code: int, expected: OutcomeClass) -> None:
    body = f'{{"code":"1","msg":"","data":[{{"clOrdId":"x","sCode":"{code}","sMsg":""}}]}}'
    outcome = classify_okx_write(WriteOperation.ORDER_NEW, 200, body)
    assert outcome.outcome_class is expected
    assert outcome.exchange_code == code
    top = f'{{"code":"{code}","msg":"","data":[]}}'
    assert classify_okx_write(WriteOperation.ORDER_NEW, 200, top).outcome_class is expected


def test_the_okx_groups_are_disjoint() -> None:
    groups = [
        WRITE_REJECTED_CODES,
        WRITE_HALT_CODES,
        WRITE_CONFLICT_CODES,
        WRITE_INDETERMINATE_CODES,
        WRITE_RATE_CODES,
    ]
    assert sum(len(group) for group in groups) == len(frozenset().union(*groups))
    assert set(range(51101, 51108)) <= WRITE_REJECTED_CODES
    assert set(range(50111, 50115)) <= WRITE_HALT_CODES


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, '{"code":"0","msg":"","data":[{"sCode":"0"}]}', OutcomeClass.ACCEPTED),
        # an order answer without its sCode item is never ACCEPTED (set-leverage below)
        (200, '{"code":"0","msg":"","data":[{"lever":"5"}]}', OutcomeClass.INDETERMINATE),
        (200, '{"code":"0","msg":"","data":[{"sCode":"51000"}]}', OutcomeClass.INDETERMINATE),
        (
            200,
            '{"code":"0","msg":"","data":[{"sCode":"0"},{"sCode":"0"}]}',
            OutcomeClass.INDETERMINATE,
        ),
        (200, '{"code":"1","msg":"","data":[]}', OutcomeClass.INDETERMINATE),
        (200, '{"code":"1","msg":"","data":[{"sCode":"0"}]}', OutcomeClass.INDETERMINATE),
        (200, '{"code":0,"msg":"","data":[]}', OutcomeClass.INDETERMINATE),
        (200, '{"code":"99999","msg":"","data":[]}', OutcomeClass.INDETERMINATE),
        (401, '{"code":"50113","msg":"","data":[]}', OutcomeClass.AUTH_OR_CLOCK),
        (401, '{"code":"0","msg":"","data":[]}', OutcomeClass.INDETERMINATE),
        (429, "", OutcomeClass.RATE_LIMITED),
        (502, '{"code":"0","msg":"","data":[]}', OutcomeClass.INDETERMINATE),
        (200, "[]", OutcomeClass.INDETERMINATE),
    ],
)
def test_an_unnamed_or_malformed_answer_is_never_a_success(
    status: int, body: str, expected: OutcomeClass
) -> None:
    assert classify_okx_write(WriteOperation.ORDER_NEW, status, body).outcome_class is expected


def test_the_exp_time_comes_from_the_stored_frame_and_is_bound_into_the_hash() -> None:
    """The expTime is read from the frame TX1 stored (its hashed params), never a side field."""
    request = entry(OKX)
    data = make(WriteOperation.ORDER_NEW, request)
    context = data.contexts.value
    assert context is not None
    assert context.stored_request is not None
    assert stored_expiry_ms(context) == NOT_AFTER_MS
    assert send(data, WriteOperation.ORDER_NEW, request).outcome.outcome_class is (
        OutcomeClass.ACCEPTED
    )
    assert data.gate.calls[0].params["expTime"] == str(NOT_AFTER_MS)
    other = frame_for(OKX, WriteOperation.ORDER_NEW, request, not_after_ms=NOT_AFTER_MS + 1)
    for changed in (
        replace(context, stored_request=other),
        replace(context, stored_request=None),
        replace(context, stored_request=replace(other, params={**other.params, "expTime": "01"})),
    ):
        data = make(WriteOperation.ORDER_NEW, request)
        data.contexts.value = changed
        assert send(data, WriteOperation.ORDER_NEW, request).outcome.outcome_class is (
            OutcomeClass.NOT_SENT
        )
        assert data.gate.calls == []


def test_a_reduce_without_a_stored_exp_time_is_still_sent() -> None:
    request = reduce(OKX)
    data = make(WriteOperation.ORDER_NEW, request)
    context = data.contexts.value
    assert context is not None
    bare = frame_for(OKX, WriteOperation.ORDER_NEW, request, not_after_ms=None)
    data.contexts.value = replace(
        context, stored_request=bare, gate_request_sha256=frame_sha256(bare)
    )
    assert send(data, WriteOperation.ORDER_NEW, request).outcome.outcome_class is (
        OutcomeClass.ACCEPTED
    )
    assert "expTime" not in data.gate.calls[0].params


@pytest.mark.parametrize(
    ("status", "body", "expected", "code"),
    [
        # LIVE shape (fixture error_books_unknown_instid.json): an error answer without data.
        (401, '{"code":"50113","msg":"Invalid Sign"}', OutcomeClass.AUTH_OR_CLOCK, 50113),
        (401, '{"code":"50113","msg":"Invalid Sign","data":[]}', OutcomeClass.AUTH_OR_CLOCK, 50113),
        (200, '{"code":"50111","msg":"Invalid OK-ACCESS-KEY"}', OutcomeClass.AUTH_OR_CLOCK, 50111),
        (
            200,
            '{"code":"51001","msg":"Instrument ID does not exist."}',
            OutcomeClass.REJECTED,
            51001,
        ),
        (200, '{"code":"51016","msg":"Duplicated clOrdId"}', OutcomeClass.STATE_CONFLICT, 51016),
        (200, '{"code":"1","msg":"failed"}', OutcomeClass.INDETERMINATE, None),
        (200, '{"code":"0","msg":""}', OutcomeClass.INDETERMINATE, None),
    ],
)
def test_an_error_answer_without_data_is_classified_by_its_top_code(
    status: int, body: str, expected: OutcomeClass, code: int | None
) -> None:
    outcome = classify_okx_write(WriteOperation.ORDER_NEW, status, body)
    assert outcome.outcome_class is expected
    assert outcome.exchange_code == code


def test_a_halt_code_without_data_latches_the_face() -> None:
    request = reduce(OKX)

    def answer(_request: object) -> tuple[int, str]:
        return 401, '{"code":"50113","msg":"Invalid Sign"}'

    data = make(WriteOperation.ORDER_NEW, request, answer=answer)
    first = send(data, WriteOperation.ORDER_NEW, request)
    assert first.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    face = data.face
    assert isinstance(face, OkxTradeFace)
    assert face.halted is True
    assert send(data, WriteOperation.ORDER_NEW, request).outcome.rule == "write:venue_halted"
    assert len(data.gate.calls) == 1


@pytest.mark.parametrize(
    "operation",
    [
        WriteOperation.ORDER_NEW,
        WriteOperation.ALGO_NEW,
        WriteOperation.ORDER_CANCEL,
        WriteOperation.ALGO_CANCEL,
    ],
)
def test_an_order_write_is_accepted_only_with_its_s_code_item(operation: WriteOperation) -> None:
    with_item = '{"code":"0","msg":"","data":[{"sCode":"0","sMsg":""}]}'
    without = '{"code":"0","msg":"","data":[{"ordId":"1"}]}'
    assert classify_okx_write(operation, 200, with_item).outcome_class is OutcomeClass.ACCEPTED
    assert classify_okx_write(operation, 200, without).outcome_class is OutcomeClass.INDETERMINATE
    leverage_answer = '{"code":"0","msg":"","data":[{"lever":"5","mgnMode":"isolated"}]}'
    assert (
        classify_okx_write(WriteOperation.LEVERAGE, 200, leverage_answer).outcome_class
        is OutcomeClass.ACCEPTED
    )
