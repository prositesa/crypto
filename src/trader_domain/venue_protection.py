"""Native protective-form evidence, not query authentication or position protection.

SI4.5 VALID_STOP, MV17/18 and KR-W1 own the shape. Inputs are supplied decoded
read data. FORM_VALID says only that the documented fields match a supported
shape; recon still owns actual row/position joining, ownership, coverage, loss
side, expiry, floors and acknowledgement. No HTTP producer, IO or authority.

Primary field references: Bybit v5 order/realtime and position/trading-stop;
OKX v5 trade/order-algo (saved official MV docs); Kraken derivatives openorders
(KR-01 verified schema) and sendorder. The last read is document-level evidence,
not an assertion of an authenticated delivery or a successful private query.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final, cast

from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    OrderStatus,
    OrderType,
    Side,
    TimeInForce,
    WorkingType,
    to_decimal,
)
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.venue_models import OrderStore, VenueAlgo, VenueOrder, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey

__all__ = ("ProtectionEvidence", "ProtectionForm", "parse_protection")

type NativeRow = VenueOrder | VenueAlgo
type NativeScalar = str | int | bool | Decimal | None
MAX_NATIVE_ROWS: Final = 10_000
MAX_NATIVE_TEXT: Final = 1024
_PAIR_SIZE: Final = 2
_FIELDS: Final = frozenset(
    {
        "orderId",
        "orderLinkId",
        "symbol",
        "qty",
        "leavesQty",
        "cumExecQty",
        "side",
        "orderType",
        "orderStatus",
        "positionIdx",
        "triggerPrice",
        "triggerDirection",
        "triggerBy",
        "reduceOnly",
        "closeOnTrigger",
        "stopOrderType",
        "tpslMode",
        "slTriggerBy",
        "slLimitPrice",
        "timeInForce",
        "activePrice",
        "trailingStop",
        "algoId",
        "algoClOrdId",
        "clOrdId",
        "instId",
        "instType",
        "ordType",
        "sz",
        "closeFraction",
        "posSide",
        "tdMode",
        "state",
        "slOrdPx",
        "slTriggerPx",
        "slTriggerPxType",
        "activePx",
        "callbackRatio",
        "callbackSpread",
        "order_id",
        "cliOrdId",
        "unfilledSize",
        "filledSize",
        "stopPrice",
        "triggerSignal",
        "limitPrice",
        "limitPriceOffsetValue",
        "limitPriceOffsetUnit",
        "status",
        "goodTillDate",
        "expireTime",
        "@category",
    }
)


class ProtectionForm(StrEnum):
    UNKNOWN = "UNKNOWN"
    INVALID = "INVALID"
    FORM_VALID = "FORM_VALID"


def _copy_row(row: NativeRow) -> NativeRow:
    if type(row) not in {VenueOrder, VenueAlgo}:
        raise ValueError("PROTECTION_NATIVE_ROW")
    kind = type(row)
    if set(row.__dict__) != set(kind.model_fields):
        raise ValueError("PROTECTION_NATIVE_FIELDS")
    scope = row.scope
    if type(scope) is not VenueScope or type(row.key) is not InstrumentKey:
        raise ValueError("PROTECTION_NATIVE_BINDING")
    if set(scope.__dict__) != set(VenueScope.model_fields) or row.model_extra or scope.model_extra:
        raise ValueError("PROTECTION_NATIVE_FIELDS")
    copied_scope = VenueScope.model_validate(
        {name: getattr(scope, name) for name in VenueScope.model_fields}, strict=True
    )
    key = InstrumentKey(row.key.segment, row.key.symbol)
    values = {name: getattr(row, name) for name in kind.model_fields}
    values.update(scope=copied_scope, key=key)
    copied = kind.model_validate(values, strict=True)
    for name in (
        "quantity",
        "executed_quantity",
        "price",
        "average_price",
        "trigger_price",
        "limit_price",
    ):
        value = getattr(copied, name, None)
        if value is not None:
            to_decimal(value)
    return copied


def _scalar(value: object) -> NativeScalar:
    if value is None or type(value) in {bool, int}:
        return cast("NativeScalar", value)
    if type(value) is str and len(value) <= MAX_NATIVE_TEXT and "\x00" not in value:
        return value
    if type(value) is Decimal:
        return to_decimal(value)
    raise ValueError("PROTECTION_NATIVE_FIELD")


@dataclass(frozen=True, slots=True)
class _Assessment:
    missing: tuple[str, ...]
    invalid: tuple[str, ...]
    side: Side | None = None
    quantity: Decimal | None = None
    trigger_price: Decimal | None = None
    whole_position: bool = False
    one_way: bool | None = None
    no_expiry: bool | None = None

    @property
    def form(self) -> ProtectionForm:
        if self.missing:
            return ProtectionForm.UNKNOWN
        return ProtectionForm.INVALID if self.invalid else ProtectionForm.FORM_VALID


class _Reader:
    def __init__(self, fields: tuple[tuple[str, NativeScalar], ...]) -> None:
        self.fields = dict(fields)
        self.missing: list[str] = []
        self.invalid: list[str] = []

    def value(self, name: str) -> NativeScalar:
        if name not in self.fields or self.fields[name] is None:
            self.missing.append(name)
            return None
        return self.fields[name]

    def text(self, name: str, *, empty: bool = False) -> str | None:
        value = self.value(name)
        if value is None:
            return None
        if type(value) is not str:
            raise ValueError("PROTECTION_TEXT_FIELD")
        if not value and not empty:
            self.missing.append(name)
            return None
        return value

    def choice(self, name: str, known: set[str], *, empty: bool = False) -> str | None:
        value = self.text(name, empty=empty)
        if value is not None and value not in known:
            self.missing.append(name)
            return None
        return value

    def number(self, name: str) -> Decimal | None:
        value = self.value(name)
        if value == "":
            self.missing.append(name)
            return None
        if value is None:
            return None
        try:
            return to_decimal(value)
        except ValueError:
            raise ValueError("PROTECTION_NUMBER_FIELD") from None

    def boolean(self, name: str, *, text: bool = False) -> bool | None:
        value = self.value(name)
        if value is None:
            return None
        if text:
            if type(value) is not str or value not in {"true", "false"}:
                raise ValueError("PROTECTION_BOOLEAN_FIELD")
            return value == "true"
        if type(value) is not bool:
            raise ValueError("PROTECTION_BOOLEAN_FIELD")
        return value

    def require(self, value: object, name: str) -> None:
        if value is False:
            self.invalid.append(name)

    def forbidden(self, names: tuple[str, ...], *, empty: bool = False) -> None:
        # These are documented optional arguments. Omission means no argument;
        # a reported null is unknown, never an invented false/zero fact.
        for name in names:
            if name in self.fields:
                value = self.value(name)
                if value is not None and not (empty and value == ""):
                    self.invalid.append(name)

    def finish(
        self,
        *,
        side: Side | None = None,
        quantity: Decimal | None = None,
        trigger_price: Decimal | None = None,
        whole_position: bool = False,
        one_way: bool | None = None,
        no_expiry: bool | None = None,
    ) -> _Assessment:
        return _Assessment(
            tuple(sorted(set(self.missing))),
            tuple(sorted(set(self.invalid))),
            side,
            quantity,
            trigger_price,
            whole_position,
            one_way,
            no_expiry,
        )


@dataclass(frozen=True, slots=True)
class ProtectionEvidence:
    result: VenueResult[NativeRow]
    native_fields: tuple[tuple[str, NativeScalar], ...] = ()
    unknown: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            type(self.result) is not VenueResult
            or type(self.result.outcome) is not ClassifiedOutcome
        ):
            raise ValueError("PROTECTION_READ_TYPE")
        if type(self.result.outcome.outcome_class) is not OutcomeClass:
            raise ValueError("PROTECTION_OUTCOME_TYPE")
        row = self.result.snapshot
        copied = None if row is None else _copy_row(row)
        object.__setattr__(
            self,
            "result",
            VenueResult(replace(self.result.outcome), copied, native_code=self.result.native_code),
        )
        if type(self.native_fields) is not tuple or type(self.unknown) is not tuple:
            raise ValueError("PROTECTION_FIELDS_TYPE")
        names = []
        held = []
        for raw_pair in cast("tuple[object, ...]", self.native_fields):
            if type(raw_pair) is not tuple or len(raw_pair) != _PAIR_SIZE:
                raise ValueError("PROTECTION_FIELDS_TYPE")
            name, value = cast("tuple[object, object]", raw_pair)
            if type(name) is not str or name not in _FIELDS:
                raise ValueError("PROTECTION_FIELDS_TYPE")
            names.append(name)
            held.append((name, _scalar(value)))
        if len(names) != len(set(names)) or any(type(v) is not str for v in self.unknown):
            raise ValueError("PROTECTION_FIELDS_TYPE")
        object.__setattr__(self, "native_fields", tuple(held))

    @property
    def row(self) -> NativeRow | None:
        return self.result.snapshot

    @property
    def store(self) -> OrderStore | None:
        if self.row is None:
            return None
        return OrderStore.ORDER if type(self.row) is VenueOrder else OrderStore.ALGO

    @property
    def form(self) -> ProtectionForm:
        return _assess(self).form

    @property
    def missing_fields(self) -> tuple[str, ...]:
        return _assess(self).missing

    @property
    def reasons(self) -> tuple[str, ...]:
        return _assess(self).invalid

    @property
    def side(self) -> Side | None:
        return _assess(self).side

    @property
    def quantity(self) -> Decimal | None:
        return _assess(self).quantity

    @property
    def trigger_price(self) -> Decimal | None:
        return _assess(self).trigger_price

    @property
    def whole_position(self) -> bool:
        return _assess(self).whole_position

    @property
    def one_way(self) -> bool | None:
        return _assess(self).one_way

    @property
    def no_expiry(self) -> bool | None:
        return _assess(self).no_expiry


def _bind_text(reader: _Reader, name: str, expected: str | None) -> None:
    value = reader.text(name, empty=expected is None)
    if value is not None:
        reader.require((value or None) == expected, name)


def _side(reader: _Reader, row: NativeRow, *, title: bool) -> Side | None:
    value = reader.text("side")
    sides = {"Buy": Side.BUY, "Sell": Side.SELL} if title else {"buy": Side.BUY, "sell": Side.SELL}
    side = sides.get(value or "")
    if side is None:
        reader.missing.append("side")
    else:
        reader.require(side is row.side, "side_binding")
    return side


def _quantity(reader: _Reader, row: NativeRow, total: str, filled: str) -> Decimal | None:
    quantity, executed = reader.number(total), reader.number(filled)
    if quantity is not None:
        reader.require(quantity > 0, total)
        if row.quantity is not None:
            reader.require(quantity == row.quantity, "quantity_binding")
    if type(row) is VenueOrder and executed is not None:
        reader.require(executed == row.executed_quantity, "filled_binding")
    return quantity


def _linear(reader: _Reader, row: NativeRow) -> _Assessment:
    _bind_text(reader, "orderId", row.order_id if type(row) is VenueOrder else None)
    _bind_text(reader, "orderLinkId", row.client_id)
    _bind_text(reader, "symbol", row.key.symbol)
    reader.require(reader.text("@category") == "linear", "category")
    side = _side(reader, row, title=True)
    quantity = _quantity(reader, row, "qty", "cumExecQty")
    leaves = reader.number("leavesQty")
    filled = reader.number("cumExecQty")
    if filled is not None:
        reader.require(filled == 0, "untriggered_filled")
    if quantity is not None and leaves is not None and filled is not None:
        reader.require(
            Fraction(leaves) + Fraction(filled) == Fraction(quantity), "remaining_binding"
        )
        reader.require(leaves > 0, "leavesQty")
    trigger = reader.number("triggerPrice")
    if trigger is not None:
        reader.require(trigger > 0, "triggerPrice")
    reader.require(reader.choice("orderType", {"Market", "Limit"}) == "Market", "orderType")
    reader.require(
        reader.choice(
            "orderStatus",
            {
                "Untriggered",
                "New",
                "PartiallyFilled",
                "Filled",
                "Cancelled",
                "Rejected",
                "Triggered",
                "Deactivated",
            },
        )
        == "Untriggered",
        "orderStatus",
    )
    stop_type = reader.choice(
        "stopOrderType",
        {"Stop", "StopLoss", "TakeProfit", "TrailingStop", "PartialStopLoss", "PartialTakeProfit"},
    )
    reader.require(
        stop_type in {"Stop", "StopLoss"} if stop_type is not None else None, "stopOrderType"
    )
    mode = reader.choice("tpslMode", {"", "Full", "Partial"}, empty=True)
    whole = mode == "Full" and stop_type == "StopLoss"
    if mode == "Partial":
        reader.invalid.append("tpslMode")
    reader.require(reader.boolean("reduceOnly"), "reduceOnly")
    reference = reader.choice(
        "slTriggerBy" if whole else "triggerBy", {"MarkPrice", "LastPrice", "IndexPrice"}
    )
    reader.require(reference == "MarkPrice" if reference is not None else None, "mark_trigger")
    if not whole:
        reader.require(reader.boolean("closeOnTrigger"), "closeOnTrigger")
        direction = reader.value("triggerDirection")
        if direction is not None:
            if type(direction) is not int:
                raise ValueError("PROTECTION_TRIGGER_DIRECTION")
            reader.require(direction == (2 if side is Side.SELL else 1), "triggerDirection")
    index = reader.value("positionIdx")
    if index is not None and type(index) is not int:
        raise ValueError("PROTECTION_POSITION_INDEX")
    one_way = None if index is None else index == 0
    reader.require(one_way, "positionIdx")
    tif = reader.choice("timeInForce", {"GTC", "IOC", "FOK", "PostOnly", "RPI"})
    reader.require(tif == "GTC" if tif is not None else None, "timeInForce")
    reader.forbidden(("activePrice", "trailingStop"), empty=True)
    if whole:
        reader.forbidden(("slLimitPrice",), empty=True)
    return reader.finish(
        side=side,
        quantity=leaves,
        trigger_price=trigger,
        whole_position=whole,
        one_way=one_way,
        no_expiry=None if tif is None else tif == "GTC",
    )


def _known_expiry(reader: _Reader, row: NativeRow) -> bool | None:
    if row.tif is None:
        reader.missing.append("native_no_expiry")
        return None
    return row.tif is TimeInForce.GTC


def _swap(reader: _Reader, row: NativeRow) -> _Assessment:
    _bind_text(reader, "algoId", row.algo_id if type(row) is VenueAlgo else None)
    _bind_text(reader, "instId", row.key.symbol)
    cid_fields = [name for name in ("algoClOrdId", "clOrdId") if name in reader.fields]
    if not cid_fields:
        reader.missing.append("algoClOrdId")
    values = {reader.text(name, empty=True) for name in cid_fields}
    reported = values - {None, ""}
    if reported:
        reader.require(reported == {row.client_id}, "client_binding")
    elif row.client_id is not None:
        reader.missing.append("client_binding")
    reader.require(reader.text("instType") == "SWAP", "instType")
    reader.require(
        reader.choice(
            "ordType",
            {
                "conditional",
                "oco",
                "trigger",
                "move_order_stop",
                "iceberg",
                "twap",
                "chase",
                "smart_iceberg",
            },
        )
        in {"conditional", "oco"},
        "ordType",
    )
    reader.require(
        reader.choice(
            "state",
            {
                "live",
                "pause",
                "partially_effective",
                "effective",
                "canceled",
                "order_failed",
                "partially_failed",
            },
        )
        == "live",
        "state",
    )
    reader.require(reader.choice("tdMode", {"isolated", "cross", "cash"}) == "isolated", "tdMode")
    side = _side(reader, row, title=False)
    mode = reader.choice("posSide", {"net", "long", "short"})
    one_way = None if mode is None else mode == "net"
    reader.require(one_way, "posSide")
    reader.require(reader.boolean("reduceOnly", text=True), "reduceOnly")
    quantity = reader.number("sz")
    if quantity is not None:
        reader.require(quantity > 0, "sz")
        if row.quantity is not None:
            reader.require(quantity == row.quantity, "quantity_binding")
    fraction = reader.text("closeFraction", empty=True)
    if fraction == "1":
        reader.missing.append("close_fraction_capability_rule")
    elif fraction not in {None, ""}:
        reader.invalid.append("closeFraction")
    order_price, trigger = reader.number("slOrdPx"), reader.number("slTriggerPx")
    if order_price is not None:
        reader.require(order_price == -1, "slOrdPx")
    if trigger is not None:
        reader.require(trigger > 0, "slTriggerPx")
    reference = reader.choice("slTriggerPxType", {"mark", "last", "index"})
    reader.require(reference == "mark" if reference is not None else None, "mark_trigger")
    reader.forbidden(("activePx", "callbackRatio", "callbackSpread"), empty=True)
    return reader.finish(
        side=side,
        quantity=quantity,
        trigger_price=trigger,
        one_way=one_way,
        no_expiry=_known_expiry(reader, row),
    )


def _pf(reader: _Reader, row: NativeRow) -> _Assessment:
    _bind_text(reader, "order_id", row.order_id if type(row) is VenueOrder else None)
    _bind_text(reader, "cliOrdId", row.client_id)
    _bind_text(reader, "symbol", row.key.symbol)
    side = _side(reader, row, title=False)
    reader.require(
        reader.choice(
            "orderType",
            {"stop", "stp", "lmt", "take_profit", "mkt", "post", "ioc", "fok", "trailing_stop"},
        )
        in {"stop", "stp"},
        "orderType",
    )
    reader.require(
        reader.choice("status", {"untouched", "partiallyFilled"}) == "untouched", "status"
    )
    reader.require(reader.boolean("reduceOnly"), "reduceOnly")
    reference = reader.choice("triggerSignal", {"mark", "last", "spot"})
    reader.require(reference == "mark" if reference is not None else None, "mark_trigger")
    remaining, filled = reader.number("unfilledSize"), reader.number("filledSize")
    if filled is not None:
        reader.require(filled == 0, "untouched_filled")
    if remaining is not None:
        reader.require(remaining > 0, "unfilledSize")
    if type(row) is VenueOrder and remaining is not None and filled is not None:
        reader.require(
            Fraction(remaining) + Fraction(filled) == Fraction(row.quantity), "quantity_binding"
        )
        reader.require(filled == row.executed_quantity, "filled_binding")
    trigger = reader.number("stopPrice")
    if trigger is not None:
        reader.require(trigger > 0, "stopPrice")
    reader.forbidden(("limitPrice", "limitPriceOffsetValue", "limitPriceOffsetUnit"))
    # KR3/plan: net by design, no mode write. Expiry remains an observed native fact.
    return reader.finish(
        side=side,
        quantity=remaining,
        trigger_price=trigger,
        one_way=True,
        no_expiry=_known_expiry(reader, row),
    )


def _native_checks(reader: _Reader, row: NativeRow) -> None:
    if not row.family.is_known:
        reader.missing.append("native_family")
    if row.side is Side.UNKNOWN:
        reader.missing.append("native_side")
    active = row.status is (OrderStatus.NEW if isinstance(row, VenueOrder) else AlgoStatus.NEW)
    if row.status in {OrderStatus.UNKNOWN, AlgoStatus.UNKNOWN}:
        reader.missing.append("native_status")
    else:
        reader.require(active, "native_status")
    order_type = row.order_type if isinstance(row, VenueOrder) else row.algo_type
    if order_type is OrderType.UNKNOWN:
        reader.missing.append("native_order_type")
    else:
        reader.require(order_type is OrderType.STOP_MARKET, "native_order_type")
    if row.reduce_only is False:
        reader.invalid.append("native_reduce_only")
    if row.tif is TimeInForce.UNKNOWN:
        reader.missing.append("native_tif")
    elif row.tif is not None:
        reader.require(row.tif is TimeInForce.GTC, "native_tif")
    limit = row.price if isinstance(row, VenueOrder) else row.limit_price
    if limit is not None and limit > 0:
        reader.invalid.append("native_limit_price")
    reader.forbidden(("goodTillDate", "expireTime"), empty=True)
    if row.good_till_date_ms is not None:
        reader.invalid.append("native_expiry")


def _algo_checks(assessed: _Assessment, row: VenueAlgo) -> _Assessment:
    if row.working_type is WorkingType.UNKNOWN:
        assessed = replace(assessed, missing=(*assessed.missing, "native_working_type"))
    elif row.working_type is not WorkingType.MARK_PRICE:
        assessed = replace(assessed, invalid=(*assessed.invalid, "native_working_type"))
    if row.close_position is True and not assessed.whole_position:
        assessed = replace(assessed, invalid=(*assessed.invalid, "native_close_position"))
    if (
        row.trigger_price is not None
        and assessed.trigger_price is not None
        and row.trigger_price != assessed.trigger_price
    ):
        assessed = replace(assessed, invalid=(*assessed.invalid, "trigger_binding"))
    return assessed


def _assess(evidence: ProtectionEvidence) -> _Assessment:
    row = evidence.row
    if not evidence.result.outcome.data_trustworthy or row is None or evidence.unknown:
        return _Assessment(tuple(sorted({*evidence.unknown, "read_outcome"})), ())
    row = _copy_row(row)
    reader = _Reader(evidence.native_fields)
    _native_checks(reader, row)
    segment = row.scope.segment
    if segment is ContractVenue.BYBIT_LINEAR and isinstance(row, VenueOrder):
        return _linear(reader, row)
    if segment is ContractVenue.OKX_SWAP and isinstance(row, VenueAlgo):
        return _algo_checks(_swap(reader, row), row)
    if segment is ContractVenue.KRAKEN_PF and isinstance(row, VenueOrder):
        return _pf(reader, row)
    reader.missing.append("unsupported_native_store")
    return reader.finish()


def _object(value: object) -> dict[str, object]:
    if type(value) is not dict or any(type(name) is not str for name in value):
        raise ValueError("PROTECTION_NATIVE_OBJECT")
    return cast("dict[str, object]", value)


def _code(body: dict[str, object], name: str, expected: int | str) -> str | None:
    value = body.get(name)
    if value is None:
        return name
    if type(value) is not type(expected):
        raise ValueError("PROTECTION_NATIVE_CODE")
    return None if value == expected else "native_outcome"


def _envelope(
    segment: ContractVenue, body: dict[str, object]
) -> tuple[object, str, object, tuple[str, ...]]:
    category: object = None
    if segment is ContractVenue.BYBIT_LINEAR:
        issue = _code(body, "retCode", 0)
        if issue is not None:
            return None, "", None, (issue,)
        if body.get("result") is None:
            return None, "", None, ("result",)
        result = _object(body["result"])
        rows, identifier = result.get("list"), "orderId"
        category = result.get("category")
    elif segment is ContractVenue.OKX_SWAP:
        issue = _code(body, "code", "0")
        if issue is not None:
            return None, "", None, (issue,)
        rows, identifier = body.get("data"), "algoId"
    elif segment is ContractVenue.KRAKEN_PF:
        issue = _code(body, "result", "success")
        if issue is not None:
            return None, "", None, (issue,)
        rows, identifier = body.get("openOrders"), "order_id"
    else:
        return None, "", None, ("unsupported_segment",)
    return rows, identifier, category, ()


def _select(
    row: NativeRow, payload: object
) -> tuple[tuple[tuple[str, NativeScalar], ...], tuple[str, ...]]:
    if payload is None:
        return (), ("native_payload",)
    rows, identifier, category, issues = _envelope(row.scope.segment, _object(payload))
    if issues:
        return (), issues
    if rows is None:
        return (), ("native_rows",)
    if type(rows) is not list or len(rows) > MAX_NATIVE_ROWS:
        raise ValueError("PROTECTION_NATIVE_ROWS")
    native_id = row.order_id if isinstance(row, VenueOrder) else row.algo_id
    matches = [value for value in rows if _object(value).get(identifier) == native_id]
    if len(matches) != 1:
        return (), ("native_id_binding",)
    selected = _object(matches[0])
    fields = {name: _scalar(value) for name, value in selected.items() if name in _FIELDS}
    if row.scope.segment is ContractVenue.BYBIT_LINEAR:
        fields["@category"] = _scalar(category)
    return tuple(sorted(fields.items())), ()


def parse_protection[T: NativeRow](result: VenueResult[T], payload: object) -> ProtectionEvidence:
    """Copy supplied native read facts and derive shape; never authenticate their delivery."""
    if type(result) is not VenueResult:
        raise ValueError("PROTECTION_READ_TYPE")
    held: VenueResult[NativeRow] = VenueResult(
        result.outcome, result.snapshot, native_code=result.native_code
    )
    evidence = ProtectionEvidence(held)
    if not evidence.result.outcome.data_trustworthy or evidence.row is None:
        return replace(evidence, unknown=("read_outcome",))
    fields, unknown = _select(evidence.row, payload)
    result_evidence = replace(evidence, native_fields=fields, unknown=unknown)
    _assess(result_evidence)  # Validate known field kinds now, not only on property access.
    return result_evidence
