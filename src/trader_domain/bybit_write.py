"""MV17: the ONE pure builder of every keyless Bybit V5 linear gate write request.

Owner document: .cache/mv-design/PLAN.md task MV17 (the mapping from the P5 vocabulary) and the
    SafeBox allow-list rows of task SI2 (``trader_safebox/data/allowlist/bybit.json``: BY-ORDER-
    CREATE, BY-ORDER-CANCEL, BY-TRADING-STOP, BY-SET-LEVERAGE); P5 AMENDMENT 5 section 3.
Filled in: multi-venue task MV17.

The mapping (MV17):

* an entry is ``Limit`` + ``IOC`` with its price (the face caps it inside the price-limit band);
  ``PostOnly`` (GTX) is PAPER and SIMULATION only until the venue's drill (U2), and GTD is the
  engine's time-to-live, so neither is ever sent on the LIVE book;
* a protective STOP_MARKET is ``Market`` + ``triggerPrice`` + ``triggerDirection`` + ``triggerBy``
  MarkPrice + ``reduceOnly`` + ``closeOnTrigger`` + our ``orderLinkId`` (the allow-list's
  VALID_STOP form (a)); a TAKE_PROFIT_MARKET is the opposite direction;
* the trailing stop is the position-level ``trailingStop`` of ``position/trading-stop``, ADDITIONAL
  to the fixed stop (P5 AMENDMENT 1): that request never carries ``stopLoss`` or ``takeProfit``, so
  the fixed stop is never replaced or cancelled by it (M17-2);
* the attached ``stopLoss`` on an entry is never sent (capability attached_stop UNPROVEN);
* ``smpType`` CancelTaker on entries and CancelMaker on reduces, on every create (M17-4);
* set-leverage writes buyLeverage = sellLeverage.

No mode, asset or account path is built here (MV22 owns the mode setup), no cancel-all and no
batch. Amend and margin type are refused by name: entries are IOC and never rest, and the margin
mode is an account path.
"""

from decimal import ROUND_DOWN, Decimal
from typing import Final

from trader_domain.contract_family import ContractVenue

from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import GateEnvelope, WriteRequest
from trader_domain.linear_write import (
    NativeRequest,
    WriteBuildError,
    bound_client_id,
    cancel_target,
    frame,
    leverage_text,
    native,
    order_effect,
    positive_text,
    request_kind,
    require_segment,
)
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderType,
    RespType,
    SettingRequest,
    Tif,
    WorkingType,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId

SEGMENT: Final = ContractVenue.BYBIT_LINEAR
CATEGORY: Final = "linear"
ORDER_CREATE: Final = "BY-ORDER-CREATE"
ORDER_CANCEL: Final = "BY-ORDER-CANCEL"
TRADING_STOP: Final = "BY-TRADING-STOP"
SET_LEVERAGE: Final = "BY-SET-LEVERAGE"
ONE_WAY_INDEX: Final = "0"
"""positionIdx 0: one-way mode, the only index the allow-list rows take."""
_SIDE: Final = {OrderSide.BUY: "Buy", OrderSide.SELL: "Sell"}
_REDUCE_TIF: Final = {Tif.GTC: "GTC", Tif.IOC: "IOC", Tif.FOK: "FOK"}
_RISES: Final = "1"
_FALLS: Final = "2"
_STOP_DIRECTION: Final = {OrderSide.SELL: _FALLS, OrderSide.BUY: _RISES}
"""A protective stop of a long sells when the mark FALLS (2); of a short buys when it RISES (1)."""
_TAKE_PROFIT_DIRECTION: Final = {OrderSide.SELL: _RISES, OrderSide.BUY: _FALLS}
_TRAILING_ROLE: Final = ClientIdRole.TRL.value
_ROLE_LENGTH: Final = 3
_PERCENT: Final = Decimal(100)
TRAILING_CANCEL: Final = "0"
"""trading-stop ``trailingStop`` "0" removes the position's trailing stop (DOC; allow-list extra)."""


def _role(client_id: str | None) -> str | None:
    return None if client_id is None else client_id[:_ROLE_LENGTH]


def endpoint_for(operation: WriteOperation, request: NativeRequest) -> str:
    """The allow-list row id one write verb and request select (no row is chosen by data)."""
    if operation is WriteOperation.ORDER_NEW:
        return ORDER_CREATE
    if operation is WriteOperation.ALGO_NEW and isinstance(request, AlgoRequest):
        trailing = request.algo_type is AlgoType.TRAILING_STOP_MARKET
        return TRADING_STOP if trailing else ORDER_CREATE
    if operation is WriteOperation.ORDER_CANCEL:
        return ORDER_CANCEL
    if operation is WriteOperation.ALGO_CANCEL and isinstance(request, CancelRequest):
        return TRADING_STOP if _role(request.client_id) == _TRAILING_ROLE else ORDER_CANCEL
    if operation is WriteOperation.LEVERAGE:
        return SET_LEVERAGE
    raise WriteBuildError("TRADE_OPERATION_NOT_BUILT")


def _side(side: OrderSide) -> str:
    text = _SIDE.get(side)
    if text is None:
        raise WriteBuildError("TRADE_SIDE_REFUSED")
    return text


def _base(request: OrderRequest | AlgoRequest | CancelRequest | SettingRequest) -> dict[str, str]:
    return {"category": CATEGORY, "symbol": request.key.symbol}


def _order(request: OrderRequest, envelope: GateEnvelope | None) -> dict[str, str]:
    increasing = order_effect(request, envelope)
    if request.resp_type is RespType.FULL:
        raise WriteBuildError("TRADE_RESPONSE_TYPE_REFUSED")
    params = _base(request) | {
        "side": _side(request.side),
        "qty": positive_text(request.quantity),
        "orderLinkId": request.client_id,
        "positionIdx": ONE_WAY_INDEX,
        "reduceOnly": "false" if increasing else "true",
        "smpType": "CancelTaker" if increasing else "CancelMaker",
    }
    if request.order_type is OrderType.MARKET:
        if increasing:
            raise WriteBuildError("TRADE_MARKET_ENTRY_REFUSED")
        params["orderType"] = "Market"
        return params
    if request.tif is Tif.GTX:
        raise WriteBuildError("TRADE_POST_ONLY_UNPROVEN")
    if request.tif is Tif.GTD:
        raise WriteBuildError("TRADE_GTD_IS_ENGINE_TTL")
    if increasing and request.tif is not Tif.IOC:
        raise WriteBuildError("TRADE_ENTRY_IOC_REQUIRED")
    tif = _REDUCE_TIF.get(request.tif) if request.tif is not None else None
    if tif is None:
        raise WriteBuildError("TRADE_TIF_REFUSED")
    params["orderType"] = "Limit"
    params["price"] = positive_text(request.price)
    params["timeInForce"] = tif
    return params


def trailing_distance(request: AlgoRequest) -> str:
    """trailingStop = activation price x callback rate %, rounded DOWN to the activation price's
    own decimal places (a price distance; the tick fit stays UNVERIFIED until the drill)."""
    activation = request.activation_price
    rate = request.callback_rate
    if activation is None or rate is None:
        raise WriteBuildError("TRADE_TRAILING_ACTIVATION_REQUIRED")
    exponent = activation.as_tuple().exponent
    if type(exponent) is not int:
        raise WriteBuildError("TRADE_NUMBER_REFUSED")
    step = Decimal(1).scaleb(min(exponent, 0))
    distance = (activation * rate / _PERCENT).quantize(step, rounding=ROUND_DOWN)
    if distance <= 0:
        raise WriteBuildError("TRADE_TRAILING_DISTANCE_REFUSED")
    return positive_text(distance)


def _algo(request: AlgoRequest, envelope: GateEnvelope | None) -> dict[str, str]:
    order_effect(request, envelope)  # always reducing: an increasing algo is refused there
    if request.working_type is not WorkingType.MARK_PRICE or request.price_protect is not False:
        raise WriteBuildError("TRADE_PROTECTION_PIN_REFUSED")
    if request.close_position:
        # A Bybit conditional order needs its qty: whole-position cover is QUANTITY cover here.
        raise WriteBuildError("TRADE_CLOSE_POSITION_UNSUPPORTED")
    if request.algo_type is AlgoType.TRAILING_STOP_MARKET:
        params = _base(request) | {
            "tpslMode": "Full",
            "positionIdx": ONE_WAY_INDEX,
            "trailingStop": trailing_distance(request),
        }
        if request.activation_price is not None:
            params["activePrice"] = positive_text(request.activation_price)
        return params
    if request.algo_type is AlgoType.STOP_MARKET:
        direction = _STOP_DIRECTION.get(request.side)
    elif request.algo_type is AlgoType.TAKE_PROFIT_MARKET:
        direction = _TAKE_PROFIT_DIRECTION.get(request.side)
    else:
        raise WriteBuildError("TRADE_ALGO_TYPE_NOT_MAPPED")
    if direction is None:
        raise WriteBuildError("TRADE_SIDE_REFUSED")
    return _base(request) | {
        "side": _side(request.side),
        "orderType": "Market",
        "qty": positive_text(request.quantity),
        "triggerPrice": positive_text(request.trigger_price),
        "triggerDirection": direction,
        "triggerBy": "MarkPrice",
        "reduceOnly": "true",
        "closeOnTrigger": "true",
        "orderLinkId": request.client_id,
        "positionIdx": ONE_WAY_INDEX,
        "smpType": "CancelMaker",
    }


def _cancel(request: CancelRequest, operation: WriteOperation, endpoint_id: str) -> dict[str, str]:
    target = cancel_target(request, operation)
    if endpoint_id == TRADING_STOP:
        return _base(request) | {
            "tpslMode": "Full",
            "positionIdx": ONE_WAY_INDEX,
            "trailingStop": TRAILING_CANCEL,
        }
    return _base(request) | {"orderLinkId": target}


def build_params(
    operation: WriteOperation,
    request: NativeRequest,
    envelope: GateEnvelope | None,
    endpoint_id: str,
) -> dict[str, str]:
    """The exact allow-list parameter map of one Bybit write, or ``WriteBuildError``."""
    if isinstance(request, OrderRequest):
        return _order(request, envelope)
    if isinstance(request, AlgoRequest):
        return _algo(request, envelope)
    if isinstance(request, CancelRequest):
        return _cancel(request, operation, endpoint_id)
    if isinstance(request, SettingRequest) and operation is WriteOperation.LEVERAGE:
        leverage = leverage_text(request, envelope)
        return _base(request) | {"buyLeverage": leverage, "sellLeverage": leverage}
    raise WriteBuildError("TRADE_OPERATION_NOT_BUILT")


def build_write_request(
    operation: WriteOperation,
    request: NativeRequest,
    *,
    request_id: str,
    client_id: str,
    envelope: GateEnvelope | None,
) -> WriteRequest:
    """The gate.write frame of one Bybit write (TX1 storage and the face both call this)."""
    proposed = native(request, request_kind(operation))
    require_segment(proposed, SEGMENT)
    if (
        isinstance(proposed, (OrderRequest, AlgoRequest))
        and proposed.envelope != envelope
    ):
        raise WriteBuildError("TRADE_ENVELOPE_BINDING_REFUSED")
    endpoint_id = endpoint_for(operation, proposed)
    params = build_params(operation, proposed, envelope, endpoint_id)
    return frame(
        venue=VenueId.BYBIT,
        segment=SEGMENT,
        endpoint_id=endpoint_id,
        params=params,
        request_id=request_id,
        client_id=bound_client_id(proposed, client_id),
        intent_id=proposed.dispatch_key.intent_id,
        envelope=envelope,
    )
