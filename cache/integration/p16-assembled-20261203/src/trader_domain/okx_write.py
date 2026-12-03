"""MV18: the ONE pure builder of every keyless OKX V5 swap gate write request.

Owner document: .cache/mv-design/PLAN.md task MV18 (the mapping from the P5 vocabulary) and the
    SafeBox allow-list rows of task SI2 (``trader_safebox/data/allowlist/okx.json``: OK-ORDER,
    OK-CANCEL, OK-ALGO, OK-CANCEL-ALGOS, OK-SET-LEVERAGE); P5 AMENDMENT 5 section 3.
Filled in: multi-venue task MV18.

The mapping (MV18):

* an entry is ``ordType`` ioc with its ``px`` (the face caps it inside [sellLmt, buyLmt]), tdMode
  isolated, ``sz`` in CONTRACTS (the L0 unit of OKX_SWAP is CONTRACT_LINEAR: the quantity is sent
  as it is, never converted to coins, M18-3; ``contracts_from_base`` is the sizing rule
  floor(base / contract_value / lotSz) x lotSz, at least minSz), ``clOrdId`` the P5 AMENDMENT 4
  grammar (32 alphanumerics, never a "-", MV-M44), the constant ``tag`` for foreign-order
  detection, ``stpMode`` cancel_taker on entries and cancel_maker on reduces, and the ``expTime``
  header = the plan's not_after (the P5 horizon); post_only is never sent before the drill;
* a protective stop is an order-algo ``conditional`` with slTriggerPx, slOrdPx -1, slTriggerPxType
  mark, reduceOnly true and ``sz`` (QUANTITY cover; closeFraction 1 waits for CLOSEFRACTION_RULE,
  so whole-position cover is refused here); a take-profit is its own conditional order: NEVER TP
  and SL in one net conditional order (M18-1);
* the trailing stop is ``move_order_stop`` (callbackRatio = the callback rate / 100), additional;
* the emergency close (a MARKET reduce) is ``optimal_limit_ioc`` reduce-only (the band edge, U-9);
* set-leverage writes {lever, mgnMode isolated, instId}.

Amend and margin type are refused by name (entries are IOC; the isolated mode is account setup,
MV22). No batch, no cancel-all.
"""

from decimal import ROUND_DOWN, Decimal
from typing import Final

from trader_domain.contract_family import ContractVenue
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

SEGMENT: Final = ContractVenue.OKX_SWAP
TD_MODE: Final = "isolated"
TAG: Final = "aitrader"
"""The constant order tag (at most 16 alphanumerics, MV18) that marks our own orders."""
ORDER: Final = "OK-ORDER"
CANCEL: Final = "OK-CANCEL"
ALGO: Final = "OK-ALGO"
CANCEL_ALGOS: Final = "OK-CANCEL-ALGOS"
SET_LEVERAGE: Final = "OK-SET-LEVERAGE"
MARKET_PRICE: Final = "-1"
"""slOrdPx / tpOrdPx -1: the leg executes at market when it triggers (DOC; allow-list extra)."""
EXPIRY_MAX_MS: Final = 253_402_300_799_000
"""The allow-list's expTime ceiling (okx.json OK-ORDER headers)."""
_SIDE: Final = {OrderSide.BUY: "buy", OrderSide.SELL: "sell"}
_REDUCE_ORD_TYPE: Final = {Tif.GTC: "limit", Tif.IOC: "ioc", Tif.FOK: "fok"}
_PERCENT: Final = Decimal(100)


def contracts_from_base(
    base: Decimal, contract_value: Decimal, lot_size: Decimal, min_size: Decimal
) -> Decimal | None:
    """floor(base / contract_value / lotSz) x lotSz, or None when it is below minSz (MV18)."""
    for value in (base, contract_value, lot_size, min_size):
        if type(value) is not Decimal or not value.is_finite() or value <= 0:
            raise WriteBuildError("TRADE_NUMBER_REFUSED")
    lots = (base / contract_value / lot_size).to_integral_value(rounding=ROUND_DOWN)
    contracts = lots * lot_size
    return contracts if contracts >= min_size and contracts > 0 else None


def endpoint_for(operation: WriteOperation, request: NativeRequest) -> str:
    """The allow-list row id one write verb selects."""
    del request
    rows = {
        WriteOperation.ORDER_NEW: ORDER,
        WriteOperation.ORDER_CANCEL: CANCEL,
        WriteOperation.ALGO_NEW: ALGO,
        WriteOperation.ALGO_CANCEL: CANCEL_ALGOS,
        WriteOperation.LEVERAGE: SET_LEVERAGE,
    }
    row = rows.get(operation)
    if row is None:
        raise WriteBuildError("TRADE_OPERATION_NOT_BUILT")
    return row


def _side(side: OrderSide) -> str:
    text = _SIDE.get(side)
    if text is None:
        raise WriteBuildError("TRADE_SIDE_REFUSED")
    return text


def _expiry(not_after_ms: int | None) -> str:
    if type(not_after_ms) is not int or not 1 <= not_after_ms <= EXPIRY_MAX_MS:
        raise WriteBuildError("TRADE_NOT_AFTER_REQUIRED")
    return str(not_after_ms)


def _order(
    request: OrderRequest, envelope: GateEnvelope | None, not_after_ms: int | None
) -> dict[str, str]:
    increasing = order_effect(request, envelope)
    if request.resp_type is RespType.FULL:
        raise WriteBuildError("TRADE_RESPONSE_TYPE_REFUSED")
    params = {
        "instId": request.key.symbol,
        "tdMode": TD_MODE,
        "side": _side(request.side),
        "sz": positive_text(request.quantity),
        "clOrdId": request.client_id,
        "tag": TAG,
        "reduceOnly": "false" if increasing else "true",
        "stpMode": "cancel_taker" if increasing else "cancel_maker",
    }
    # An entry always carries the plan's horizon; a reduce (the emergency close among them) carries
    # it when it has one, and is never refused for the lack of it.
    if increasing or not_after_ms is not None:
        params["expTime"] = _expiry(not_after_ms)
    if request.order_type is OrderType.MARKET:
        if increasing:
            raise WriteBuildError("TRADE_MARKET_ENTRY_REFUSED")
        params["ordType"] = "optimal_limit_ioc"
        return params
    if request.tif is Tif.GTX:
        raise WriteBuildError("TRADE_POST_ONLY_UNPROVEN")
    if request.tif is Tif.GTD:
        raise WriteBuildError("TRADE_GTD_IS_ENGINE_TTL")
    if increasing and request.tif is not Tif.IOC:
        raise WriteBuildError("TRADE_ENTRY_IOC_REQUIRED")
    ord_type = _REDUCE_ORD_TYPE.get(request.tif) if request.tif is not None else None
    if ord_type is None:
        raise WriteBuildError("TRADE_TIF_REFUSED")
    params["ordType"] = ord_type
    params["px"] = positive_text(request.price)
    return params


def callback_ratio(request: AlgoRequest) -> str:
    """The P5 callback rate is a percent; OKX callbackRatio is a ratio (1 % is 0.01)."""
    if request.callback_rate is None:
        raise WriteBuildError("TRADE_TRAILING_RATE_REQUIRED")
    return positive_text(request.callback_rate / _PERCENT)


def _algo(request: AlgoRequest, envelope: GateEnvelope | None) -> dict[str, str]:
    order_effect(request, envelope)  # always reducing: an increasing algo is refused there
    if request.working_type is not WorkingType.MARK_PRICE or request.price_protect is not False:
        raise WriteBuildError("TRADE_PROTECTION_PIN_REFUSED")
    if request.close_position:
        raise WriteBuildError("TRADE_CLOSE_FRACTION_UNVERIFIED")
    params = {
        "instId": request.key.symbol,
        "tdMode": TD_MODE,
        "side": _side(request.side),
        "sz": positive_text(request.quantity),
        "reduceOnly": "true",
        "algoClOrdId": request.client_id,
        "tag": TAG,
    }
    if request.algo_type is AlgoType.STOP_MARKET:
        return params | {
            "ordType": "conditional",
            "slTriggerPx": positive_text(request.trigger_price),
            "slOrdPx": MARKET_PRICE,
            "slTriggerPxType": "mark",
        }
    if request.algo_type is AlgoType.TAKE_PROFIT_MARKET:
        return params | {
            "ordType": "conditional",
            "tpTriggerPx": positive_text(request.trigger_price),
            "tpOrdPx": MARKET_PRICE,
            "tpTriggerPxType": "mark",
        }
    if request.algo_type is AlgoType.TRAILING_STOP_MARKET:
        params |= {"ordType": "move_order_stop", "callbackRatio": callback_ratio(request)}
        if request.activation_price is not None:
            params["activePx"] = positive_text(request.activation_price)
        return params
    raise WriteBuildError("TRADE_ALGO_TYPE_NOT_MAPPED")


def build_params(
    operation: WriteOperation,
    request: NativeRequest,
    envelope: GateEnvelope | None,
    not_after_ms: int | None,
) -> dict[str, str]:
    """The exact allow-list parameter map of one OKX write, or ``WriteBuildError``."""
    if isinstance(request, OrderRequest):
        return _order(request, envelope, not_after_ms)
    if isinstance(request, AlgoRequest):
        return _algo(request, envelope)
    if isinstance(request, CancelRequest):
        target = cancel_target(request, operation)
        name = "algoClOrdId" if operation is WriteOperation.ALGO_CANCEL else "clOrdId"
        return {"instId": request.key.symbol, name: target}
    if isinstance(request, SettingRequest) and operation is WriteOperation.LEVERAGE:
        return {
            "instId": request.key.symbol,
            "lever": leverage_text(request, envelope),
            "mgnMode": TD_MODE,
        }
    raise WriteBuildError("TRADE_OPERATION_NOT_BUILT")


def build_write_request(
    operation: WriteOperation,
    request: NativeRequest,
    *,
    request_id: str,
    client_id: str,
    envelope: GateEnvelope | None,
    not_after_ms: int | None,
) -> WriteRequest:
    """The gate.write frame of one OKX write (TX1 storage and the face both call this)."""
    proposed = native(request, request_kind(operation))
    require_segment(proposed, SEGMENT)
    if isinstance(proposed, (OrderRequest, AlgoRequest)) and proposed.envelope != envelope:
        raise WriteBuildError("TRADE_ENVELOPE_BINDING_REFUSED")
    endpoint_id = endpoint_for(operation, proposed)
    return frame(
        venue=VenueId.OKX,
        segment=SEGMENT,
        endpoint_id=endpoint_id,
        params=build_params(operation, proposed, envelope, not_after_ms),
        request_id=request_id,
        client_id=bound_client_id(proposed, client_id),
        intent_id=proposed.dispatch_key.intent_id,
        envelope=envelope,
    )
