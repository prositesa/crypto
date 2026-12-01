"""Parsers of the two working-order stores: ``openOrders`` and ``openAlgoOrders``.

Owner document: research/binance.md BX-ORD-05 (the order fields), BX-LIF-01 (status values),
BX-ALG-01 (the Algo Service is a separate store), BX-ALG-07 (the algo order fields), BX-ALG-08
(``algoStatus`` examples), BX-ALG-11 (``openAlgoOrders``), BX-DC-06 (both stores or nothing),
BX-DC-18 (unknown enumeration values are surfaced), EXECUTION.md EX-RV-03.
Filled in: Phase 2 (AR-P-02), read side.

What is documented and what is not:

* ``openOrders``: the connector comment says "Get all open orders on a symbol" (BX-ALG-11); the row
  keys are those of BX-ORD-05 and BX-LIF-04 (the same order object). Whether it also returns
  untriggered algo orders is NOT stated (BX-PROBE-04, NOT_APPLICABLE without a demo account), so the
  two stores are merged by ``(kind, id)`` and never deduplicated across kinds (EX-RV-03).
* ``openAlgoOrders``: the endpoint and weight are documented (BX-ALG-11); the REST row keys are
  those of ``GET /fapi/v1/algoOrder`` (BX-ALG-07); that the answer is a plain JSON array is
  REQUIRES_VERIFICATION (any other shape fails the read). The REST ``algoStatus`` value set is not
  listed (BX-ALG-08, RV): an unknown value becomes ``UNKNOWN`` and is reported, never a success.

Defaults, stated once. A field the model gives a default (``avgPrice``, ``stopPrice``, ``price`` of
an algo order, ``actualPrice``, ``actualQty``) is zero when the exchange leaves it out, because it
carries no meaning then. The identity and safety fields are never defaulted: ids, symbol, side,
position side, type, status, the two flags and the quantity (see below) fail the read when absent.
Two documented special cases of an algo order:

* ``quantity`` of a ``closePosition`` order: BX-ALG-06 says the order closes the whole position
  and cannot carry a quantity, so a missing or empty quantity is read as zero for it, and as a
  failure for any other algo order.
* ``triggerPrice`` of a ``TRAILING_STOP_MARKET`` order: BX-ALG-03 gives it ``activatePrice`` and
  ``callbackRate`` instead, so a missing or empty trigger price is read as zero for that type, and
  as a failure for any other.
"""

from collections.abc import Mapping
from enum import StrEnum

from trader.adapters.binance.parsing import (
    ParseContext,
    ParseFailure,
    as_array,
    as_flag,
    as_object,
    integer_value,
    non_zero_or_none,
    optional,
    required,
    validated,
)
from trader_domain.exchange_models import (
    AlgoOrder,
    AlgoStatus,
    Order,
    OrderStatus,
    OrderType,
    PositionSide,
    Side,
    TimeInForce,
    WorkingOrders,
    WorkingType,
)

_TRAILING_TYPE = OrderType.TRAILING_STOP_MARKET.value
_NOT_TRIGGERED_ORDER_IDS = frozenset({"", "0"})


def _flag(obj: Mapping[str, object], key: str) -> bool:
    return as_flag(required(obj, key), key)


def _optional_flag(obj: Mapping[str, object], key: str) -> bool | None:
    value = optional(obj, key)
    return None if value is None else as_flag(value, key)


def _note_common_enums(
    ctx: ParseContext,
    obj: Mapping[str, object],
    prefix: str,
    *,
    type_key: str,
    status_key: str,
    status_enum: type[StrEnum],
) -> None:
    ctx.note_enum(f"{prefix}.side", obj.get("side"), Side)
    ctx.note_enum(f"{prefix}.positionSide", obj.get("positionSide"), PositionSide)
    ctx.note_enum(f"{prefix}.{type_key}", obj.get(type_key), OrderType)
    ctx.note_enum(f"{prefix}.timeInForce", obj.get("timeInForce"), TimeInForce)
    ctx.note_enum(f"{prefix}.workingType", obj.get("workingType"), WorkingType)
    ctx.note_enum(f"{prefix}.{status_key}", obj.get(status_key), status_enum)


def _order_row(row: object, ctx: ParseContext, where: str, label: str = "openOrders") -> Order:
    obj = as_object(row, where)
    _note_common_enums(
        ctx, obj, label, type_key="type", status_key="status", status_enum=OrderStatus
    )
    return validated(
        Order,
        {
            "symbol": required(obj, "symbol"),
            "order_id": required(obj, "orderId"),
            "client_order_id": required(obj, "clientOrderId"),
            "side": required(obj, "side"),
            "order_type": required(obj, "type"),
            "status": required(obj, "status"),
            "exchange_status": required(obj, "status"),
            "time_in_force": optional(obj, "timeInForce"),
            "position_side": required(obj, "positionSide"),
            "price": required(obj, "price"),
            "average_price": optional(obj, "avgPrice"),
            "original_quantity": required(obj, "origQty"),
            "executed_quantity": required(obj, "executedQty"),
            "stop_price": optional(obj, "stopPrice"),
            "working_type": optional(obj, "workingType"),
            "reduce_only": _flag(obj, "reduceOnly"),
            "close_position": _flag(obj, "closePosition"),
            "price_protect": _optional_flag(obj, "priceProtect"),
            "good_till_date_ms": non_zero_or_none(obj.get("goodTillDate")),
            "created_time_ms": optional(obj, "time"),
            "update_time_ms": optional(obj, "updateTime"),
        },
        where,
    )


def parse_orders(raw: object, ctx: ParseContext, *, label: str = "openOrders") -> tuple[Order, ...]:
    """``GET /fapi/v1/openOrders`` (BX-ORD-05): the normal store. An empty array means none.

    The same order object is the row of ``allOrders`` and ``forceOrders`` and of their COIN-M
    twins (BX-ORD-05, BX-LIF-04); ``label`` names the answer in a failure's location.

    Raises:
        ParseFailure: the answer is not an array of valid orders, or an order id repeats.
    """
    rows = as_array(raw, label)
    orders = tuple(
        _order_row(row, ctx, f"{label}[{index}]", label) for index, row in enumerate(rows)
    )
    if len({order.order_id for order in orders}) != len(orders):
        raise ParseFailure(label, "duplicate_order_id")
    return orders


def parse_order(raw: object, ctx: ParseContext) -> Order:
    """``GET /fapi/v1/order`` (and ``/dapi/v1/order``): one order object (BX-ORD-05).

    Raises:
        ParseFailure: the answer is not one valid order.
    """
    return _order_row(raw, ctx, "order", "order")


def _algo_quantity(obj: Mapping[str, object], *, close_position: bool) -> object | None:
    value = optional(obj, "quantity")
    if value is None and close_position:
        return 0
    return value


def _algo_trigger_price(obj: Mapping[str, object], order_type: object) -> object | None:
    value = optional(obj, "triggerPrice")
    if value is None and order_type == _TRAILING_TYPE:
        return 0
    return value


def _actual_order_id(obj: Mapping[str, object]) -> int | None:
    value = obj.get("actualOrderId")
    if value is None or (isinstance(value, str) and value in _NOT_TRIGGERED_ORDER_IDS):
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value == 0:
        return None
    return integer_value(value, "actualOrderId")


def _algo_row(
    row: object, ctx: ParseContext, where: str, label: str = "openAlgoOrders"
) -> AlgoOrder:
    obj = as_object(row, where)
    _note_common_enums(
        ctx,
        obj,
        label,
        type_key="orderType",
        status_key="algoStatus",
        status_enum=AlgoStatus,
    )
    close_position = _flag(obj, "closePosition")
    order_type = required(obj, "orderType")
    return validated(
        AlgoOrder,
        {
            "symbol": required(obj, "symbol"),
            "algo_id": required(obj, "algoId"),
            "client_algo_id": required(obj, "clientAlgoId"),
            "algo_type": required(obj, "algoType"),
            "order_type": order_type,
            "status": required(obj, "algoStatus"),
            "exchange_status": required(obj, "algoStatus"),
            "side": required(obj, "side"),
            "position_side": required(obj, "positionSide"),
            "time_in_force": optional(obj, "timeInForce"),
            "quantity": _algo_quantity(obj, close_position=close_position),
            "price": optional(obj, "price"),
            "trigger_price": _algo_trigger_price(obj, order_type),
            "working_type": optional(obj, "workingType"),
            "reduce_only": _flag(obj, "reduceOnly"),
            "close_position": close_position,
            "price_protect": _optional_flag(obj, "priceProtect"),
            "actual_order_id": _actual_order_id(obj),
            "actual_price": optional(obj, "actualPrice"),
            "actual_quantity": optional(obj, "actualQty"),
            "created_time_ms": optional(obj, "createTime"),
            "update_time_ms": optional(obj, "updateTime"),
            "trigger_time_ms": non_zero_or_none(obj.get("triggerTime")),
            "good_till_date_ms": non_zero_or_none(obj.get("goodTillDate")),
        },
        where,
    )


def parse_algo_orders(
    raw: object, ctx: ParseContext, *, label: str = "openAlgoOrders"
) -> tuple[AlgoOrder, ...]:
    """``GET /fapi/v1/openAlgoOrders`` (BX-ALG-07, BX-ALG-11): the Algo Service store.

    ``allAlgoOrders`` answers the same rows (BX-ALG-07); ``label`` names the answer in a
    failure's location.

    Raises:
        ParseFailure: the answer is not a JSON array of valid algo orders, or an algo id repeats.
    """
    rows = as_array(raw, label)
    algos = tuple(_algo_row(row, ctx, f"{label}[{index}]", label) for index, row in enumerate(rows))
    if len({algo.algo_id for algo in algos}) != len(algos):
        raise ParseFailure(label, "duplicate_algo_id")
    return algos


def parse_algo_order(raw: object, ctx: ParseContext) -> AlgoOrder:
    """``GET /fapi/v1/algoOrder``: one algo order object (BX-ALG-07).

    Raises:
        ParseFailure: the answer is not one valid algo order.
    """
    return _algo_row(raw, ctx, "algoOrder", "algoOrder")


def combine_working_orders(
    normal: tuple[Order, ...],
    algo: tuple[AlgoOrder, ...],
    *,
    symbol_scope: str | None,
    ctx: ParseContext,
) -> WorkingOrders:
    """Both stores as one ``WorkingOrders`` (BX-DC-06); it is built only when both were read.

    Raises:
        ParseFailure: an order lies outside ``symbol_scope``.
    """
    return validated(
        WorkingOrders,
        {
            "normal": normal,
            "algo": algo,
            "symbol_scope": symbol_scope,
            "as_of_utc_ns": ctx.as_of_utc_ns,
        },
        "workingOrders",
    )
