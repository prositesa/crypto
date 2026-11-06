"""P5 E8/E11: the ONE pure builder of every keyless Binance gate write request.

PR20 integrated review M1: the dispatch row's stored canonical request and its
gate_request_sha256 are produced at TX1 from the native request, and the trade face rebuilds the
frame from the same native request before RPC and refuses unless it hashes equal. Both sides call
``build_write_request`` here, so the rebuilt frame is the stored frame byte for byte; a second
copy of the parameter rules would make every real send fail closed (TRADE_DURABLE_HASH_REFUSED).

Every shape the SafeBox allow-list and guard refuse categorically is refused here, before any
row is stored or any byte leaves core (AMENDMENT 5 section 3, exit key
categorical_gate_refusals = 0). No I/O, time, randomness, signing, credential, registry, rate or
send authority: the result is DATA for the durable journal and the gate, never a permission.
"""

import hashlib
import re
from decimal import Decimal
from fractions import Fraction

from pydantic import BaseModel

from trader_domain.contract_family import ContractVenue, decimal_text
from trader_domain.guard_wire import GateEffect, GateEnvelope, WriteRequest, decode, encode
from trader_domain.venue_amend import DurableAmendContext
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    RespType,
    SettingRequest,
    StpMode,
    Tif,
    WorkingType,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId, require_binance_segment

REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_ORDER_EFFECTS = frozenset({GateEffect.RISK_INCREASING, GateEffect.RISK_REDUCING})
# SafeBox rows BN-UM/CM-LEVERAGE accept leverage 1..50 only (AMENDMENT 5 section 3).
_GATE_LEVERAGE = range(1, 51)
# SafeBox COIN-M rows take a contract count of at most ten digits: ^[1-9][0-9]{0,9}$.
_COIN_M_CONTRACTS_CEILING = 10**10
type NativeRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


class WriteBuildError(ValueError):
    """Local builder refusal before any row or byte; never a remote gate outcome."""


def _native[T: BaseModel](value: object, kind: type[T]) -> T:
    if type(value) is not kind:
        raise WriteBuildError("TRADE_NATIVE_KIND_REFUSED")
    fields = value.__dict__
    names = set(kind.model_fields)
    if (
        type(fields) is not dict
        or set(fields) != names
        or type(value.__pydantic_fields_set__) is not set
        or value.__pydantic_fields_set__ != names
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise WriteBuildError("TRADE_NATIVE_ENVELOPE_REFUSED")
    # Python mapping roundtrip invokes the existing strict native validators, no JSON normalization.
    return kind.model_validate(dict(fields), strict=True)


def request_kind(operation: WriteOperation) -> type[NativeRequest]:
    """The one native request model of each write operation."""
    if operation is WriteOperation.ORDER_NEW:
        return OrderRequest
    if operation is WriteOperation.ALGO_NEW:
        return AlgoRequest
    if operation is WriteOperation.ORDER_AMEND:
        return AmendRequest
    if operation in {WriteOperation.ORDER_CANCEL, WriteOperation.ALGO_CANCEL}:
        return CancelRequest
    if operation in {WriteOperation.LEVERAGE, WriteOperation.MARGIN_TYPE}:
        return SettingRequest
    raise WriteBuildError("TRADE_OPERATION_REFUSED")


def _number(value: Decimal, segment: ContractVenue, *, quantity: bool = False) -> str:
    require_binance_segment(segment)
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise WriteBuildError("TRADE_NUMBER_REFUSED")
    if (
        quantity
        and segment is ContractVenue.COIN_M
        and (Fraction(value).denominator != 1 or value >= _COIN_M_CONTRACTS_CEILING)
    ):
        raise WriteBuildError("TRADE_CONTRACT_QUANTITY_REFUSED")
    return decimal_text(value)


def _stp(request: OrderRequest | AlgoRequest, envelope: GateEnvelope) -> None:
    if envelope.effect not in _ORDER_EFFECTS:
        raise WriteBuildError("TRADE_ENVELOPE_EFFECT_REFUSED")
    increasing = envelope.effect is GateEffect.RISK_INCREASING
    expected = StpMode.EXPIRE_TAKER if increasing else StpMode.EXPIRE_MAKER
    if request.stp is not expected or (increasing and request.reduce_only):
        raise WriteBuildError("TRADE_STP_REFUSED")


def _gate_shape(
    request: OrderRequest | AlgoRequest, segment: ContractVenue, envelope: GateEnvelope
) -> None:
    """Refuse every new-order shape the gate refuses categorically.

    The guard classifies an order by its exchange-enforced reduceOnly flag and an algo by
    reduceOnly or closePosition; a declaration that disagrees is GUARD.ENVELOPE_MISMATCH
    (trader_safebox guard rules _order_effect/_conditional_effect). The allow-list takes algo
    orders only reduce-only or closePosition, no goodTillDate on an algo or on COIN-M, and no
    COIN-M risk-increasing order (P5 C-11, si-design Q22).
    """
    require_binance_segment(segment)
    increasing = envelope.effect is GateEffect.RISK_INCREASING
    reducing = request.reduce_only or (isinstance(request, AlgoRequest) and request.close_position)
    if reducing == increasing:
        raise WriteBuildError("TRADE_EFFECT_BINDING_REFUSED")
    if increasing and isinstance(request, AlgoRequest):
        raise WriteBuildError("TRADE_ALGO_REDUCE_ONLY_REQUIRED")
    if increasing and segment is ContractVenue.COIN_M:
        raise WriteBuildError("TRADE_COINM_ENTRY_REFUSED")
    if request.good_till_date_ms is not None and (
        isinstance(request, AlgoRequest) or segment is ContractVenue.COIN_M
    ):
        raise WriteBuildError("TRADE_GTD_REFUSED")


def _order_params(
    request: OrderRequest, segment: ContractVenue, envelope: GateEnvelope
) -> dict[str, str]:
    params = {
        "type": request.order_type.value,
        "quantity": _number(request.quantity, segment, quantity=True),
        "newClientOrderId": request.client_id,
        "reduceOnly": "true" if request.reduce_only else "false",
        "newOrderRespType": request.resp_type.value,
    }
    if request.order_type is OrderType.MARKET and (
        not request.reduce_only or envelope.effect is not GateEffect.RISK_REDUCING
    ):
        raise WriteBuildError("TRADE_MARKET_ENTRY_REFUSED")
    if (
        request.order_type is OrderType.MARKET or request.tif in {Tif.IOC, Tif.FOK}
    ) and request.resp_type is not RespType.RESULT:
        raise WriteBuildError("TRADE_RESULT_REQUIRED")
    if request.resp_type is RespType.FULL:
        raise WriteBuildError("TRADE_RESPONSE_TYPE_REFUSED")
    if request.price is not None:
        params["price"] = _number(request.price, segment)
    return params


def _algo_params(request: AlgoRequest, segment: ContractVenue) -> dict[str, str]:
    if request.working_type is not WorkingType.MARK_PRICE or request.price_protect is not False:
        raise WriteBuildError("TRADE_PROTECTION_PIN_REFUSED")
    # The SafeBox algo rows take priceProtect only as the exact text TRUE or FALSE.
    params = {
        "algoType": "CONDITIONAL",
        "type": request.algo_type.value,
        "clientAlgoId": request.client_id,
        "workingType": request.working_type.value,
        "priceProtect": "FALSE",
    }
    if request.close_position:
        params["closePosition"] = "true"
    else:
        if request.quantity is None:
            raise WriteBuildError("TRADE_QUANTITY_MISSING")
        params["quantity"] = _number(request.quantity, segment, quantity=True)
        params["reduceOnly"] = "true" if request.reduce_only else "false"
    for name, value in (
        ("triggerPrice", request.trigger_price),
        ("price", request.limit_price),
        ("callbackRate", request.callback_rate),
        ("activatePrice", request.activation_price),
    ):
        if value is not None:
            params[name] = _number(value, segment)
    return params


def _new_params(
    request: OrderRequest | AlgoRequest, segment: ContractVenue, envelope: GateEnvelope
) -> dict[str, str]:
    _stp(request, envelope)
    _gate_shape(request, segment, envelope)
    params = {
        "symbol": request.key.symbol,
        "side": request.side.value,
        "positionSide": "BOTH",
        "selfTradePreventionMode": request.stp.value,
    }
    params.update(
        _order_params(request, segment, envelope)
        if isinstance(request, OrderRequest)
        else _algo_params(request, segment)
    )
    if request.tif is not None:
        params["timeInForce"] = request.tif.value
    if request.good_till_date_ms is not None:
        params["goodTillDate"] = str(request.good_till_date_ms)
    return params


def _amend_params(
    request: AmendRequest,
    envelope: GateEnvelope | None,
    amendment: DurableAmendContext | None,
    request_id: str | None,
) -> dict[str, str]:
    if type(amendment) is not DurableAmendContext or request_id is None:
        raise WriteBuildError("TRADE_AMEND_CONTEXT_UNAVAILABLE")
    facts = _native(amendment, DurableAmendContext).checked_for(request, request_id)
    segment = request.scope.segment
    require_binance_segment(segment)
    if envelope is None or envelope.effect is not GateEffect.RISK_INCREASING:
        raise WriteBuildError("TRADE_AMEND_ENTRY_ENVELOPE_REQUIRED")
    if segment is ContractVenue.COIN_M:
        raise WriteBuildError("TRADE_COINM_ENTRY_UNVERIFIED")
    # Futures Modify has no STP input and resets it to NONE (PLAN5.3/C21).
    # The typed binding rejects protective/reduce-only/unknown local orders.
    return {
        "symbol": request.key.symbol,
        "side": facts.side.value,
        "orderId": facts.order_id,
        "quantity": _number(
            facts.quantity if request.quantity is None else request.quantity,
            segment,
            quantity=True,
        ),
        "price": _number(facts.price if request.price is None else request.price, segment),
        "modifyId": str(facts.modify_id),
    }


def _params(
    operation: WriteOperation,
    request: NativeRequest,
    envelope: GateEnvelope | None,
    *,
    amendment: DurableAmendContext | None = None,
    request_id: str | None = None,
) -> dict[str, str]:
    segment = request.scope.segment
    if isinstance(request, (OrderRequest, AlgoRequest)):
        if envelope is None:
            raise WriteBuildError("TRADE_ENVELOPE_MISSING")
        return _new_params(request, segment, envelope)
    if isinstance(request, AmendRequest):
        return _amend_params(request, envelope, amendment, request_id)
    params = {"symbol": request.key.symbol}
    if isinstance(request, CancelRequest):
        expected = OrderStore.ALGO if operation is WriteOperation.ALGO_CANCEL else OrderStore.ORDER
        if request.store is not expected or request.client_id is None:
            raise WriteBuildError("TRADE_CANCEL_TARGET_REFUSED")
        field = "clientAlgoId" if expected is OrderStore.ALGO else "origClientOrderId"
        params[field] = request.client_id
        return params
    if envelope is None or envelope.effect is not GateEffect.SETTING:
        raise WriteBuildError("TRADE_SETTING_ENVELOPE_MISSING")
    if operation is WriteOperation.LEVERAGE and request.leverage is not None:
        if envelope.target_leverage != request.leverage:
            raise WriteBuildError("TRADE_SETTING_BINDING_REFUSED")
        if request.leverage not in _GATE_LEVERAGE:
            raise WriteBuildError("TRADE_LEVERAGE_RANGE_REFUSED")
        params["leverage"] = str(request.leverage)
    elif operation is WriteOperation.MARGIN_TYPE and request.margin_type is not None:
        if (
            request.margin_type.value != "ISOLATED"
            or envelope.margin_type is None
            or envelope.margin_type.value != request.margin_type.value
        ):
            raise WriteBuildError("TRADE_MARGIN_BINDING_REFUSED")
        params["marginType"] = request.margin_type.value
    else:
        raise WriteBuildError("TRADE_SETTING_VERB_REFUSED")
    return params


def build_write_request(
    operation: WriteOperation,
    proposed: NativeRequest,
    *,
    endpoint_id: str,
    request_id: str,
    client_id: str,
    envelope: GateEnvelope | None,
    amendment: DurableAmendContext | None = None,
) -> WriteRequest:
    """The one canonical gate frame of a native request, for TX1 storage and the face alike.

    ``client_id`` is the dispatch's placement id; a native request that names its own client id
    (a placement, or the target of a cancel/amend) must name the same one. ``envelope`` is the
    durable declaration; an order, algo or amend request must carry exactly that envelope.
    """
    if type(operation) is not WriteOperation:
        raise WriteBuildError("TRADE_OPERATION_REFUSED")
    request = _native(proposed, request_kind(operation))
    if (
        type(endpoint_id) is not str
        or not endpoint_id
        or type(request_id) is not str
        or REQUEST_ID.fullmatch(request_id) is None
    ):
        raise WriteBuildError("TRADE_DURABLE_ID_REFUSED")
    if envelope is not None and type(envelope) is not GateEnvelope:
        raise WriteBuildError("TRADE_ENVELOPE_BINDING_REFUSED")
    if (
        isinstance(request, (OrderRequest, AlgoRequest, AmendRequest))
        and request.envelope != envelope
    ):
        raise WriteBuildError("TRADE_ENVELOPE_BINDING_REFUSED")
    if request.scope.venue_id is not VenueId.BINANCE:
        raise WriteBuildError("TRADE_SCOPE_REFUSED")
    params = _params(operation, request, envelope, amendment=amendment, request_id=request_id)
    if type(client_id) is not str or not client_id:
        raise WriteBuildError("TRADE_CLIENT_ID_MISSING")
    own = (
        request.client_id
        if isinstance(request, (OrderRequest, AlgoRequest, CancelRequest, AmendRequest))
        else None
    )
    if own is not None and own != client_id:
        raise WriteBuildError("TRADE_CLIENT_ID_BINDING_REFUSED")
    wire = WriteRequest(
        request_id=request_id,
        venue=VenueId.BINANCE,
        segment=request.scope.segment.value,
        endpoint_id=endpoint_id,
        params=params,
        client_id=client_id,
        intent_id=request.dispatch_key.intent_id,
        envelope=envelope,
    )
    return decode(WriteRequest, encode(wire))


def frame_sha256(wire: WriteRequest) -> str:
    """The gate_request_sha256 of a canonical frame: SHA-256 of its canonical bytes."""
    if type(wire) is not WriteRequest:
        raise WriteBuildError("TRADE_FRAME_REFUSED")
    return hashlib.sha256(encode(wire)).hexdigest()
