"""P5 E8 BinanceReconReads: every signed read of PLAN 4.5 through the keyless gate.read.

Owner document: .cache/p5-design/PLAN.md 4.5 (the new signed reads, USD-M and the COIN-M twins),
    7.1 (authoritative reads per venue; push events are hints), 7.3 (UNKNOWN: a failed read is
    never "missing" or "flat"), E8, and AMENDMENT 5 section 2 ("Signed reads: gate.read, one
    call") and section 5 E8 ("signed reads go through gate.read by read_id or path, never naming
    a WRITE row"). Shapes: research/binance.md BX-ORD-05, BX-ALG-07, BX-ACC-01..11 (the same
    fields the Phase 2 parsers read; ``parse_account`` is reused for the account and
    apiRestrictions answers).

Core never signs, never builds a URL, a query or a header and holds no key: each read is a
``GateReadRequest`` naming an allow-list READ row id (``SEGMENT_PROFILES``) with plain string
parameters. sbox builds the GET, signs it and answers a ``GateOutcome``; this module classifies
that evidence with the existing read classifier and parses an ACCEPTED body into the existing
L0 native records. Nothing here can write: the class holds no gate.write client, needs no
LiveLockOpen and never names a WRITE row.

A read the allow-list has no row for on a segment (the COIN-M algo-by-id, allAlgoOrders and the
USD-M-only configuration reads) answers NOT_SENT ``read:no_row_on_segment`` with zero bytes; a
window wider than the venue serves, or an answer of exactly ``limit`` rows (a partial page),
answers NOT_SENT or INDETERMINATE so the caller splits the window: never a truncated "complete"
result.
"""

import itertools
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader.adapters.base.sbox_verbs import (
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    VerbRefusedError,
)
from trader.adapters.binance.parse_account import (
    parse_account,
    parse_api_restrictions,
    parse_api_trading_status,
)
from trader.adapters.binance.parsing import (
    JsonError,
    ParseContext,
    ParseFailure,
    as_array,
    as_object,
    decode_json,
    integer_value,
    optional,
    required,
)
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import (
    AccountSnapshot,
    AlgoStatus,
    ApiRestrictions,
    MarginType,
    OrderStatus,
)
from trader_domain.exchange_models import OrderType as AlgoType
from trader_domain.exchange_models import Side as OrderSide
from trader_domain.exchange_models import TimeInForce as Tif
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import Ownership, classify_client_id
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    RefusalKind,
)
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass, classify_read_outcome
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.venue_models import (
    ConfigKind,
    VenueAlgo,
    VenueBalance,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

__all__ = (
    "SEGMENT_PROFILES",
    "BinanceReconReads",
    "GateReader",
    "ListedInstrument",
    "OrderAmendment",
    "ReadAnswer",
    "ReadName",
)

_NS_PER_MS: Final = 1_000_000
_DAY_MS: Final = 86_400_000
SEVEN_DAYS_MS: Final = 7 * _DAY_MS
"""allOrders and userTrades serve a window under seven days (PLAN 4.5, DOC)."""
JOIN_LOOKUPS_MAX: Final = 20
"""Fills whose order is outside the allOrders window are joined by single order reads, at most
this many per call; more fails the read (fail closed, never an unowned fill)."""
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]{1,40}(?:\.[0-9]{1,40})?", re.ASCII)
_LIQUIDATION_PREFIX: Final = "autoclose-"
_ADL_PREFIX: Final = "adl_autoclose"
_SETTLEMENT_PREFIX: Final = "settlement_autoclose-"


class ReadName(StrEnum):
    """The signed reads of PLAN 4.5 (one allow-list READ row each, per segment)."""

    ORDER = "ORDER"
    ALGO_ORDER = "ALGO_ORDER"
    OPEN_ORDERS = "OPEN_ORDERS"
    OPEN_ALGO_ORDERS = "OPEN_ALGO_ORDERS"
    ALL_ORDERS = "ALL_ORDERS"
    ALL_ALGO_ORDERS = "ALL_ALGO_ORDERS"
    USER_TRADES = "USER_TRADES"
    FORCE_ORDERS = "FORCE_ORDERS"
    INCOME = "INCOME"
    SYMBOL_CONFIG = "SYMBOL_CONFIG"
    ACCOUNT_CONFIG = "ACCOUNT_CONFIG"
    POSITION_SIDE_DUAL = "POSITION_SIDE_DUAL"
    MULTI_ASSETS_MARGIN = "MULTI_ASSETS_MARGIN"
    API_TRADING_STATUS = "API_TRADING_STATUS"
    LEVERAGE_BRACKET = "LEVERAGE_BRACKET"
    COMMISSION_RATE = "COMMISSION_RATE"
    ORDER_AMENDMENT = "ORDER_AMENDMENT"
    POSITION_RISK = "POSITION_RISK"
    BALANCE = "BALANCE"
    ACCOUNT = "ACCOUNT"
    API_RESTRICTIONS = "API_RESTRICTIONS"


_UM: Final = {
    ReadName.ORDER: "BN-UM-R-ORDER",
    ReadName.ALGO_ORDER: "BN-UM-R-ALGO-ORDER",
    ReadName.OPEN_ORDERS: "BN-UM-R-OPEN-ORDERS",
    ReadName.OPEN_ALGO_ORDERS: "BN-UM-R-OPEN-ALGO-ORDERS",
    ReadName.ALL_ORDERS: "BN-UM-R-ALL-ORDERS",
    ReadName.ALL_ALGO_ORDERS: "BN-UM-R-ALL-ALGO-ORDERS",
    ReadName.USER_TRADES: "BN-UM-R-USER-TRADES",
    ReadName.FORCE_ORDERS: "BN-UM-R-FORCE-ORDERS",
    ReadName.INCOME: "BN-UM-R-INCOME",
    ReadName.SYMBOL_CONFIG: "BN-UM-R-SYMBOL-CONFIG",
    ReadName.ACCOUNT_CONFIG: "BN-UM-R-ACCOUNT-CONFIG",
    ReadName.POSITION_SIDE_DUAL: "BN-UM-R-POSITION-SIDE-DUAL",
    ReadName.MULTI_ASSETS_MARGIN: "BN-UM-R-MULTI-ASSETS-MARGIN",
    ReadName.API_TRADING_STATUS: "BN-UM-R-API-TRADING-STATUS",
    ReadName.LEVERAGE_BRACKET: "BN-UM-R-LEVERAGE-BRACKET",
    ReadName.COMMISSION_RATE: "BN-UM-R-COMMISSION-RATE",
    ReadName.ORDER_AMENDMENT: "BN-UM-R-ORDER-AMENDMENT",
    ReadName.POSITION_RISK: "BN-UM-R-POSITION-RISK",
    ReadName.BALANCE: "BN-UM-R-BALANCE",
    ReadName.ACCOUNT: "BN-UM-R-ACCOUNT",
    ReadName.API_RESTRICTIONS: "BN-R-API-RESTRICTIONS",
}
_CM: Final = {
    ReadName.ORDER: "BN-CM-R-ORDER",
    ReadName.OPEN_ORDERS: "BN-CM-R-OPEN-ORDERS",
    ReadName.OPEN_ALGO_ORDERS: "BN-CM-R-OPEN-ALGO-ORDERS",
    ReadName.ALL_ORDERS: "BN-CM-R-ALL-ORDERS",
    ReadName.USER_TRADES: "BN-CM-R-USER-TRADES",
    ReadName.FORCE_ORDERS: "BN-CM-R-FORCE-ORDERS",
    ReadName.INCOME: "BN-CM-R-INCOME",
    ReadName.POSITION_RISK: "BN-CM-R-POSITION-RISK",
    ReadName.BALANCE: "BN-CM-R-BALANCE",
    ReadName.ACCOUNT: "BN-CM-R-ACCOUNT",
    ReadName.LEVERAGE_BRACKET: "BN-CM-R-LEVERAGE-BRACKET",
    ReadName.COMMISSION_RATE: "BN-CM-R-COMMISSION-RATE",
    ReadName.API_RESTRICTIONS: "BN-R-API-RESTRICTIONS",
}


@dataclass(frozen=True, slots=True)
class SegmentProfile:
    """What differs between the two Binance segments for the signed reads (PLAN 4.5).

    ``coin`` marks COIN-M: contract quantities, positionRisk by marginAsset or pair (never by
    symbol, so the reader filters), quantity-capped brackets (qtyCap, qtylFloor), no account
    totals and no symbolConfig (leverage and margin type come from the positionRisk row)."""

    rows: Mapping[ReadName, str]
    history_limit: int
    coin: bool


SEGMENT_PROFILES: Final = MappingProxyType(
    {
        ContractVenue.USD_M: SegmentProfile(MappingProxyType(_UM), 1000, coin=False),
        ContractVenue.COIN_M: SegmentProfile(MappingProxyType(_CM), 100, coin=True),
    }
)
"""The allow-list READ row of every signed read per segment (trader_safebox allowlist
binance.json); a pinned test checks each id is a READ row there and none is a WRITE row."""
_TRADES_LIMIT: Final = 1000
_INCOME_LIMIT: Final = 1000
_FORCE_LIMIT: Final = 100


class GateReader(Protocol):
    """The keyless gate.read client (sbox_verbs.SboxGateReader in production)."""

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome: ...


@dataclass(frozen=True, slots=True)
class ListedInstrument:
    """What the listing says of one instrument: its family and its margin asset."""

    family: ContractFamily
    margin_asset: str


@dataclass(frozen=True, slots=True)
class ReadAnswer[T]:
    """A classified read and its parsed value; only an ACCEPTED outcome carries a value."""

    outcome: ClassifiedOutcome
    value: T | None

    def __post_init__(self) -> None:
        if not self.outcome.data_trustworthy and self.value is not None:
            raise ValueError("only an ACCEPTED outcome may carry a value")


@dataclass(frozen=True, slots=True)
class OrderAmendment:
    """One row of GET orderAmendment (DOC): what an amendment changed, never a fill."""

    amendment_id: str
    order_id: str
    client_id: str | None
    time_ms: int
    price_before: Decimal | None
    price_after: Decimal | None
    quantity_before: Decimal | None
    quantity_after: Decimal | None
    count: int | None


# ---------------------------------------------------------------------------------------------
# Field readers (strict: an absent required field fails the read; text numbers only)
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, where: str) -> Decimal:
    if isinstance(value, bool):
        raise ParseFailure(where, "not_a_number")
    if isinstance(value, int | Decimal):
        number = Decimal(value)
    elif isinstance(value, str) and _DECIMAL_TEXT.fullmatch(value):
        try:
            number = Decimal(value)
        except InvalidOperation:
            raise ParseFailure(where, "not_a_number") from None
    else:
        raise ParseFailure(where, "not_a_number")
    if not number.is_finite():
        raise ParseFailure(where, "not_a_number")
    return number


def _req_dec(obj: Mapping[str, object], key: str, where: str) -> Decimal:
    return _decimal(required(obj, key), f"{where}.{key}")


def _opt_dec(obj: Mapping[str, object], key: str, where: str) -> Decimal | None:
    value = optional(obj, key)
    return None if value is None else _decimal(value, f"{where}.{key}")


def _positive_or_none(value: Decimal | None) -> Decimal | None:
    return value if value is not None and value > 0 else None


def _id(obj: Mapping[str, object], key: str, where: str) -> str:
    return str(integer_value(required(obj, key), f"{where}.{key}"))


def _opt_text(obj: Mapping[str, object], key: str) -> str | None:
    value = optional(obj, key)
    if value is None:
        return None
    if not isinstance(value, str) or "\x00" in value:
        raise ParseFailure(key, "not_text")
    return value


def _req_text(obj: Mapping[str, object], key: str, where: str) -> str:
    value = _opt_text(obj, key)
    if value is None:
        raise ParseFailure(f"{where}.{key}", "missing")
    return value


def _opt_flag(obj: Mapping[str, object], key: str, where: str) -> bool | None:
    value = obj.get(key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ParseFailure(f"{where}.{key}", "not_a_boolean")
    return value


def _opt_time(obj: Mapping[str, object], key: str, where: str) -> int | None:
    value = obj.get(key)
    if value is None or (type(value) is int and value == 0):
        return None
    return integer_value(value, f"{where}.{key}")


def _enum[E: StrEnum](kind: type[E], value: object, where: str) -> E:
    """A native enum member; unknown text is UNKNOWN (BX-DC-18), a non-text value fails."""
    if not isinstance(value, str) or not value:
        raise ParseFailure(where, "not_text")
    try:
        return kind(value)
    except ValueError:
        return kind("UNKNOWN")


def _opt_enum[E: StrEnum](kind: type[E], obj: Mapping[str, object], key: str) -> E | None:
    value = optional(obj, key)
    return None if value is None else _enum(kind, value, key)


def _margin_type(value: object, where: str) -> MarginType:
    if not isinstance(value, str):
        raise ParseFailure(where, "not_text")
    folded = value.strip().upper()
    if folded == "CROSS":
        return MarginType.CROSSED
    return _enum(MarginType, folded, where)


def native_ownership(client_id: str | None) -> Ownership:
    """Exchange-generated client ids (DOC user-data pages) first, then the common classifier."""
    if client_id is not None:
        if client_id.startswith(_LIQUIDATION_PREFIX):
            return Ownership.EXCHANGE_LIQUIDATION
        if client_id.startswith(_ADL_PREFIX):
            return Ownership.EXCHANGE_ADL
        if client_id.startswith(_SETTLEMENT_PREFIX):
            return Ownership.EXCHANGE_SETTLEMENT
    return classify_client_id(client_id)


def _rows(raw: object, where: str) -> list[Mapping[str, object]]:
    return [as_object(row, f"{where}[{index}]") for index, row in enumerate(as_array(raw, where))]


# ---------------------------------------------------------------------------------------------
# The reads
# ---------------------------------------------------------------------------------------------


class BinanceReconReads:
    """VenueReads for one Binance segment; every read is one keyless gate.read (or a join)."""

    def __init__(
        self,
        scope: VenueScope,
        *,
        reader: GateReader,
        clock: Clock,
        listing: Mapping[InstrumentKey, ListedInstrument],
        id_prefix: str = "rr",
    ) -> None:
        if type(scope) is not VenueScope:
            raise TypeError("BinanceReconReads needs a native VenueScope")
        require_binance_segment(scope.segment)
        if not re.fullmatch(r"[a-z]{1,8}", id_prefix):
            raise ValueError("request id prefix refused")
        self._scope = scope
        self._segment = scope.segment
        self._profile = SEGMENT_PROFILES[scope.segment]
        self._reader = reader
        self._clock = clock
        self._listing = MappingProxyType(
            {key: item for key, item in listing.items() if key.segment is scope.segment}
        )
        self._ids = itertools.count(1)
        self._prefix = f"{id_prefix}.{scope.segment.value}."

    @property
    def scope(self) -> VenueScope:
        return self._scope

    # -- the one gate.read path ----------------------------------------------------------------

    def _request_id(self) -> str:
        return f"{self._prefix}{next(self._ids)}"

    async def _get(
        self, name: ReadName, params: Mapping[str, str], deadline_ns: int
    ) -> tuple[ClassifiedOutcome, object | None]:
        row = self._profile.rows.get(name)
        if row is None:
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:no_row_on_segment"), None
        try:
            request = GateReadRequest(
                self._request_id(), VenueId.BINANCE, self._segment.value, row, params
            )
            outcome = await self._reader.read(request, deadline_ns=deadline_ns)
        except VerbRefusedError:
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:refused_locally"), None
        except LinkFailureError as error:
            phase = "CONNECT" if error.phase is LinkPhase.CONNECT else "READ"
            return classify_read_outcome(fault_phase=phase), None
        return _classify(outcome)

    async def _parsed[T](
        self,
        name: ReadName,
        params: Mapping[str, str],
        deadline_ns: int,
        parse: Callable[[object], T],
    ) -> tuple[ClassifiedOutcome, T | None]:
        outcome, body = await self._get(name, params, deadline_ns)
        if not outcome.data_trustworthy:
            return outcome, None
        try:
            return outcome, parse(body)
        except (ParseFailure, ValueError, TypeError) as error:
            location = error.location if isinstance(error, ParseFailure) else "model"
            return ClassifiedOutcome(OutcomeClass.INDETERMINATE, f"parse:{location}"), None

    def _now_ns(self) -> int:
        return self._clock.now_utc_ns()

    def _key(self, symbol: object, where: str) -> InstrumentKey:
        if not isinstance(symbol, str):
            raise ParseFailure(where, "not_text")
        return InstrumentKey(self._segment, symbol)

    def _family(self, key: InstrumentKey) -> ContractFamily:
        listed = self._listing.get(key)
        return ContractFamily.UNKNOWN if listed is None else listed.family

    @staticmethod
    def _symbol_params(key: InstrumentKey | None) -> dict[str, str]:
        return {} if key is None else {"symbol": key.symbol}

    def _own_key(self, key: InstrumentKey | None) -> None:
        if key is not None and (type(key) is not InstrumentKey or key.segment is not self._segment):
            raise ValueError("instrument key must belong to this reader's segment")

    # -- row parsers ---------------------------------------------------------------------------

    def _order(self, obj: Mapping[str, object], where: str) -> VenueOrder:
        key = self._key(required(obj, "symbol"), f"{where}.symbol")
        client_id = _opt_text(obj, "clientOrderId")
        return VenueOrder(
            scope=self._scope,
            key=key,
            family=self._family(key),
            order_id=_id(obj, "orderId", where),
            client_id=client_id,
            side=_enum(OrderSide, required(obj, "side"), f"{where}.side"),
            order_type=_enum(AlgoType, required(obj, "type"), f"{where}.type"),
            status=_enum(OrderStatus, required(obj, "status"), f"{where}.status"),
            quantity=_req_dec(obj, "origQty", where),
            executed_quantity=_req_dec(obj, "executedQty", where),
            price=_positive_or_none(_opt_dec(obj, "price", where)),
            average_price=_positive_or_none(_opt_dec(obj, "avgPrice", where)),
            tif=_opt_enum(Tif, obj, "timeInForce"),
            good_till_date_ms=_opt_time(obj, "goodTillDate", where),
            reduce_only=_opt_flag(obj, "reduceOnly", where),
            update_time_ms=_opt_time(obj, "updateTime", where),
            ownership=native_ownership(client_id),
        )

    def _algo(self, obj: Mapping[str, object], where: str) -> VenueAlgo:
        key = self._key(required(obj, "symbol"), f"{where}.symbol")
        client_id = _opt_text(obj, "clientAlgoId")
        child = optional(obj, "actualOrderId")
        child_id = None if child in (None, 0, "0") else str(integer_value(child, "actualOrderId"))
        working = _opt_enum(ObservedWorkingType, obj, "workingType")
        return VenueAlgo(
            scope=self._scope,
            key=key,
            family=self._family(key),
            algo_id=_id(obj, "algoId", where),
            client_id=client_id,
            child_order_id=child_id,
            side=_enum(OrderSide, required(obj, "side"), f"{where}.side"),
            algo_type=_enum(AlgoType, required(obj, "orderType"), f"{where}.orderType"),
            status=_enum(AlgoStatus, required(obj, "algoStatus"), f"{where}.algoStatus"),
            quantity=_opt_dec(obj, "quantity", where),
            trigger_price=_positive_or_none(_opt_dec(obj, "triggerPrice", where)),
            limit_price=_positive_or_none(_opt_dec(obj, "price", where)),
            tif=_opt_enum(Tif, obj, "timeInForce"),
            good_till_date_ms=_opt_time(obj, "goodTillDate", where),
            working_type=ObservedWorkingType.UNKNOWN if working is None else working,
            reduce_only=_opt_flag(obj, "reduceOnly", where),
            close_position=_opt_flag(obj, "closePosition", where),
            update_time_ms=_opt_time(obj, "updateTime", where),
            ownership=native_ownership(client_id),
        )

    def _position(self, obj: Mapping[str, object], where: str) -> VenuePosition:
        key = self._key(required(obj, "symbol"), f"{where}.symbol")
        listed = self._listing.get(key)
        asset = _opt_text(obj, "marginAsset")
        if asset is None and listed is not None:
            asset = listed.margin_asset
        if asset is None:
            raise ParseFailure(f"{where}.marginAsset", "missing")
        side = _opt_text(obj, "positionSide")
        if side not in (None, "BOTH"):
            raise ParseFailure(f"{where}.positionSide", "not_one_way")
        raw_type = optional(obj, "marginType")
        leverage = optional(obj, "leverage")
        return VenuePosition(
            scope=self._scope,
            key=key,
            family=self._family(key),
            signed_quantity=_req_dec(obj, "positionAmt", where),
            qty_unit=quantity_unit_of(self._segment),
            entry_price=_opt_dec(obj, "entryPrice", where),
            mark_price=_positive_or_none(_opt_dec(obj, "markPrice", where)),
            liquidation_price=_opt_dec(obj, "liquidationPrice", where),
            leverage=None if leverage is None else integer_value(leverage, f"{where}.leverage"),
            margin_type=MarginType.UNKNOWN
            if raw_type is None
            else _margin_type(raw_type, f"{where}.marginType"),
            margin_asset=asset,
            unrealized_pnl=_opt_dec(obj, "unRealizedProfit", where),
            update_time_ms=_opt_time(obj, "updateTime", where),
        )

    def _fill(
        self, obj: Mapping[str, object], where: str, owners: Mapping[str, str | None]
    ) -> VenueFill:
        key = self._key(required(obj, "symbol"), f"{where}.symbol")
        order_id = _id(obj, "orderId", where)
        if order_id not in owners:
            raise ParseFailure(f"{where}.orderId", "order_not_joined")
        client_id = owners[order_id]
        return VenueFill(
            scope=self._scope,
            key=key,
            trade_id=_id(obj, "id", where),
            order_id=order_id,
            client_id=client_id,
            side=_enum(OrderSide, required(obj, "side"), f"{where}.side"),
            quantity=_req_dec(obj, "qty", where),
            price=_req_dec(obj, "price", where),
            commission=_opt_dec(obj, "commission", where),
            commission_asset=_opt_text(obj, "commissionAsset"),
            realized_pnl=_opt_dec(obj, "realizedPnl", where),
            event_time_ms=integer_value(required(obj, "time"), f"{where}.time"),
            ownership=native_ownership(client_id),
        )

    def _forced_fill(self, obj: Mapping[str, object], where: str) -> VenueFill | None:
        """A forceOrders row as the liquidation's own execution; an unexecuted row is none."""
        executed = _req_dec(obj, "executedQty", where)
        if executed <= 0:
            return None
        client_id = _opt_text(obj, "clientOrderId")
        ownership = native_ownership(client_id)
        if ownership not in {
            Ownership.EXCHANGE_LIQUIDATION,
            Ownership.EXCHANGE_ADL,
            Ownership.EXCHANGE_SETTLEMENT,
        }:
            ownership = Ownership.EXCHANGE_LIQUIDATION  # every forceOrders row is the venue's
        order_id = _id(obj, "orderId", where)
        when = _opt_time(obj, "updateTime", where) or _opt_time(obj, "time", where)
        if when is None:
            raise ParseFailure(f"{where}.time", "missing")
        return VenueFill(
            scope=self._scope,
            key=self._key(required(obj, "symbol"), f"{where}.symbol"),
            trade_id="force-" + order_id,
            order_id=order_id,
            client_id=client_id,
            side=_enum(OrderSide, required(obj, "side"), f"{where}.side"),
            quantity=executed,
            price=_req_dec(obj, "avgPrice", where),
            commission=None,
            commission_asset=None,
            realized_pnl=None,
            event_time_ms=when,
            ownership=ownership,
        )

    def _config(self, kind: ConfigKind, key: InstrumentKey | None, **facts: object) -> VenueConfig:
        fields: dict[str, object] = dict.fromkeys(
            (
                "leverage",
                "margin_type",
                "dual_side_position",
                "multi_assets_margin",
                "trading_status",
                "brackets",
                "maker_commission",
                "taker_commission",
            )
        )
        fields.update(facts)
        return VenueConfig.model_validate(
            {"scope": self._scope, "kind": kind, "key": key, **fields}, strict=True
        )

    def _brackets(self, raw: object, key: InstrumentKey) -> BracketTable:
        entry: Mapping[str, object] | None = None
        if isinstance(raw, list):
            matches = [
                row for row in _rows(raw, "leverageBracket") if row.get("symbol") == key.symbol
            ]
            entry = matches[0] if len(matches) == 1 else None
        elif isinstance(raw, dict) and raw.get("symbol") == key.symbol:
            entry = raw
        if entry is None:
            raise ParseFailure("leverageBracket", "symbol_not_answered")
        coin = self._profile.coin
        cap_key, floor_key = ("qtyCap", "qtylFloor") if coin else ("notionalCap", "notionalFloor")
        tiers = []
        for index, row in enumerate(_rows(required(entry, "brackets"), "brackets")):
            where = f"brackets[{index}]"
            tiers.append(
                BracketTier(
                    floor=_req_dec(row, floor_key, where),
                    cap=_req_dec(row, cap_key, where),
                    maint_margin_ratio=_req_dec(row, "maintMarginRatio", where),
                    cum=_req_dec(row, "cum", where),
                    max_leverage=integer_value(
                        required(row, "initialLeverage"), f"{where}.initialLeverage"
                    ),
                )
            )
        return BracketTable(
            symbol=key.symbol,
            venue=self._segment,
            source=BracketSource.SIGNED_READ,
            basis=BracketBasis.QUANTITY if coin else BracketBasis.NOTIONAL,
            tiers=tuple(tiers),
            as_of_utc_ns=self._now_ns(),
        )

    # -- VenueReads ----------------------------------------------------------------------------

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        self._own_key(key)
        params = {"symbol": key.symbol, "origClientOrderId": client_id}
        outcome, order = await self._parsed(
            ReadName.ORDER,
            params,
            deadline_ns,
            lambda raw: self._order(as_object(raw, "order"), "order"),
        )
        return VenueResult(outcome, order)

    async def order_by_id(
        self, key: InstrumentKey, order_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        """GET order by the venue's orderId (the join of a fill whose order is out of window)."""
        self._own_key(key)
        params = {"symbol": key.symbol, "orderId": order_id}
        outcome, order = await self._parsed(
            ReadName.ORDER,
            params,
            deadline_ns,
            lambda raw: self._order(as_object(raw, "order"), "order"),
        )
        return VenueResult(outcome, order)

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        self._own_key(key)
        params = {"symbol": key.symbol, "clientAlgoId": client_id}
        outcome, algo = await self._parsed(
            ReadName.ALGO_ORDER,
            params,
            deadline_ns,
            lambda raw: self._algo(as_object(raw, "algo"), "algo"),
        )
        return VenueResult(outcome, algo)

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        self._own_key(key)
        outcome, rows = await self._parsed(
            ReadName.OPEN_ORDERS,
            self._symbol_params(key),
            deadline_ns,
            lambda raw: tuple(
                self._order(row, f"openOrders[{i}]")
                for i, row in enumerate(_rows(raw, "openOrders"))
            ),
        )
        return _result(outcome, rows, "order_id")

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        self._own_key(key)
        outcome, rows = await self._parsed(
            ReadName.OPEN_ALGO_ORDERS,
            self._symbol_params(key),
            deadline_ns,
            lambda raw: tuple(
                self._algo(row, f"openAlgoOrders[{i}]")
                for i, row in enumerate(_rows(raw, "openAlgoOrders"))
            ),
        )
        return _result(outcome, rows, "algo_id")

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        self._own_key(key)
        # dapi positionRisk takes marginAsset or pair, never symbol: read all, keep the key's row.
        params = {} if self._profile.coin else self._symbol_params(key)
        outcome, rows = await self._parsed(
            ReadName.POSITION_RISK,
            params,
            deadline_ns,
            lambda raw: tuple(
                self._position(row, f"positionRisk[{i}]")
                for i, row in enumerate(_rows(raw, "positionRisk"))
            ),
        )
        if rows is not None:
            if key is not None:
                rows = tuple(row for row in rows if row.key == key)
            if len({row.key for row in rows}) != len(rows):
                return VenueResult(
                    ClassifiedOutcome(OutcomeClass.INDETERMINATE, "parse:duplicate_position"), None
                )
        return VenueResult(outcome, rows)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        def parse(raw: object) -> tuple[VenueBalance, ...]:
            result = []
            for index, row in enumerate(_rows(raw, "balance")):
                where = f"balance[{index}]"
                result.append(
                    VenueBalance(
                        scope=self._scope,
                        asset=_req_text(row, "asset", where),
                        wallet_balance=_req_dec(row, "balance", where),
                        available_balance=_opt_dec(row, "availableBalance", where),
                        unrealized_pnl=_opt_dec(row, "crossUnPnl", where),
                        update_time_ms=_opt_time(row, "updateTime", where),
                    )
                )
            if len({row.asset for row in result}) != len(result):
                raise ParseFailure("balance", "duplicate_asset")
            return tuple(result)

        outcome, rows = await self._parsed(ReadName.BALANCE, {}, deadline_ns, parse)
        return VenueResult(outcome, rows)

    def _window(self, since_ms: int, until_ms: int | None, span_ms: int | None) -> int | None:
        if type(since_ms) is not int or since_ms < 0:
            return None
        end = until_ms if until_ms is not None else self._now_ns() // _NS_PER_MS
        if type(end) is not int or end < since_ms:
            return None
        if span_ms is not None and end - since_ms >= span_ms:
            return None
        return end

    async def _history_orders(
        self, key: InstrumentKey, since_ms: int, end_ms: int, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, tuple[VenueOrder, ...] | None]:
        limit = self._profile.history_limit
        params = {
            "symbol": key.symbol,
            "startTime": str(since_ms),
            "endTime": str(end_ms),
            "limit": str(limit),
        }
        outcome, rows = await self._parsed(
            ReadName.ALL_ORDERS,
            params,
            deadline_ns,
            lambda raw: tuple(
                self._order(row, f"allOrders[{i}]") for i, row in enumerate(_rows(raw, "allOrders"))
            ),
        )
        if rows is not None and len(rows) >= limit:
            return _partial(), None
        return outcome, rows

    async def orders_since(
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        self._own_key(key)
        end = self._window(since_ms, until_ms, SEVEN_DAYS_MS)
        if end is None:
            return VenueResult(_window_refused(), None)
        outcome, rows = await self._history_orders(key, since_ms, end, deadline_ns)
        return _result(outcome, rows, "order_id")

    async def algos_since(
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        self._own_key(key)
        end = self._window(since_ms, until_ms, SEVEN_DAYS_MS)
        if end is None:
            return VenueResult(_window_refused(), None)
        limit = self._profile.history_limit
        params = {
            "symbol": key.symbol,
            "startTime": str(since_ms),
            "endTime": str(end),
            "limit": str(limit),
        }
        outcome, rows = await self._parsed(
            ReadName.ALL_ALGO_ORDERS,
            params,
            deadline_ns,
            lambda raw: tuple(
                self._algo(row, f"allAlgoOrders[{i}]")
                for i, row in enumerate(_rows(raw, "allAlgoOrders"))
            ),
        )
        if rows is not None and len(rows) >= limit:
            return VenueResult(_partial(), None)
        return _result(outcome, rows, "algo_id")

    async def fills_since(  # noqa: PLR0911 - one answer per step of the join
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueFill, ...]]:
        """userTrades joined to their orders (userTrades carries no client id, DOC)."""
        self._own_key(key)
        end = self._window(since_ms, until_ms, SEVEN_DAYS_MS)
        if end is None:
            return VenueResult(_window_refused(), None)
        params = {
            "symbol": key.symbol,
            "startTime": str(since_ms),
            "endTime": str(end),
            "limit": str(_TRADES_LIMIT),
        }
        outcome, raw = await self._get(ReadName.USER_TRADES, params, deadline_ns)
        if not outcome.data_trustworthy:
            return VenueResult(outcome, None)
        try:
            rows = _rows(raw, "userTrades")
            wanted = {_id(row, "orderId", f"userTrades[{i}]") for i, row in enumerate(rows)}
        except ParseFailure as error:
            return VenueResult(_parse_failed(error.location), None)
        if len(rows) >= _TRADES_LIMIT:
            return VenueResult(_partial(), None)
        owners: dict[str, str | None] = {}
        if wanted:
            joined, orders = await self._history_orders(key, since_ms, end, deadline_ns)
            if orders is None:
                return VenueResult(joined, None)
            owners.update((order.order_id, order.client_id) for order in orders)
            missing = sorted(wanted - owners.keys())
            if len(missing) > JOIN_LOOKUPS_MAX:
                return VenueResult(_partial(), None)
            for order_id in missing:
                single = await self.order_by_id(key, order_id, deadline_ns=deadline_ns)
                if single.snapshot is None:
                    return VenueResult(single.outcome, None)
                owners[order_id] = single.snapshot.client_id
        try:
            fills = tuple(self._fill(row, f"userTrades[{i}]", owners) for i, row in enumerate(rows))
        except (ParseFailure, ValueError) as error:
            location = error.location if isinstance(error, ParseFailure) else "model"
            return VenueResult(_parse_failed(location), None)
        return _result(outcome, fills, "trade_id")

    async def liquidations_since(
        self,
        key: InstrumentKey | None,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueFill, ...]]:
        self._own_key(key)
        end = self._window(since_ms, until_ms, SEVEN_DAYS_MS)
        if end is None:
            return VenueResult(_window_refused(), None)
        params = {**self._symbol_params(key), "startTime": str(since_ms), "endTime": str(end)}
        params["limit"] = str(_FORCE_LIMIT)

        def parse(raw: object) -> tuple[VenueFill, ...]:
            rows = _rows(raw, "forceOrders")
            if len(rows) >= _FORCE_LIMIT:
                raise ParseFailure("forceOrders", "partial_page")
            found = (self._forced_fill(row, f"forceOrders[{i}]") for i, row in enumerate(rows))
            return tuple(fill for fill in found if fill is not None)

        outcome, rows = await self._parsed(ReadName.FORCE_ORDERS, params, deadline_ns, parse)
        return _result(outcome, rows, "trade_id")

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        """income by startTime/endTime windows (no page parameter from 2026-10-16, PLAN 4.5)."""
        if type(start_ms) is not int or type(end_ms) is not int or not 0 <= start_ms <= end_ms:
            return VenueResult(_window_refused(), None)
        params = {
            "startTime": str(start_ms),
            "endTime": str(end_ms),
            "limit": str(_INCOME_LIMIT),
        }

        def parse(raw: object) -> tuple[VenueIncome, ...]:
            rows = _rows(raw, "income")
            if len(rows) >= _INCOME_LIMIT:
                raise ParseFailure("income", "partial_page")
            result = []
            for index, row in enumerate(rows):
                where = f"income[{index}]"
                symbol = _opt_text(row, "symbol")
                result.append(
                    VenueIncome(
                        scope=self._scope,
                        key=None if symbol is None else self._key(symbol, f"{where}.symbol"),
                        transaction_id=str(
                            integer_value(required(row, "tranId"), f"{where}.tranId")
                        ),
                        income_type=_req_text(row, "incomeType", where),
                        asset=_req_text(row, "asset", where),
                        amount=_req_dec(row, "income", where),
                        event_time_ms=integer_value(required(row, "time"), f"{where}.time"),
                    )
                )
            return tuple(result)

        outcome, rows = await self._parsed(ReadName.INCOME, params, deadline_ns, parse)
        if rows is not None and len({(r.transaction_id, r.income_type) for r in rows}) != len(rows):
            return VenueResult(_parse_failed("income.duplicate"), None)
        return VenueResult(outcome, rows)

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        self._own_key(key)
        if self._profile.coin:
            # No dapi symbolConfig row: the COIN-M positionRisk row carries leverage and type.
            positions = await self.positions(key, deadline_ns=deadline_ns)
            if positions.snapshot is None:
                return VenueResult(positions.outcome, None)
            if len(positions.snapshot) != 1:
                return VenueResult(_parse_failed("positionRisk.no_row"), None)
            (row,) = positions.snapshot
            if row.leverage is None or row.margin_type is MarginType.UNKNOWN:
                return VenueResult(_parse_failed("positionRisk.config_missing"), None)
            config = self._config(
                ConfigKind.SYMBOL_CONFIG, key, leverage=row.leverage, margin_type=row.margin_type
            )
            return VenueResult(positions.outcome, config)

        def parse(raw: object) -> VenueConfig:
            rows = [row for row in _rows(raw, "symbolConfig") if row.get("symbol") == key.symbol]
            if len(rows) != 1:
                raise ParseFailure("symbolConfig", "symbol_not_answered")
            (row,) = rows
            return self._config(
                ConfigKind.SYMBOL_CONFIG,
                key,
                leverage=integer_value(required(row, "leverage"), "symbolConfig.leverage"),
                margin_type=_margin_type(required(row, "marginType"), "symbolConfig.marginType"),
            )

        outcome, answered = await self._parsed(
            ReadName.SYMBOL_CONFIG, {"symbol": key.symbol}, deadline_ns, parse
        )
        return VenueResult(outcome, answered)

    def _flag_config(
        self, kind: ConfigKind, names: tuple[str, ...]
    ) -> Callable[[object], VenueConfig]:
        fields = {
            "dualSidePosition": "dual_side_position",
            "multiAssetsMargin": "multi_assets_margin",
        }

        def parse(raw: object) -> VenueConfig:
            obj = as_object(raw, kind.value)
            facts: dict[str, object] = {}
            for name in names:
                value = required(obj, name)
                if not isinstance(value, bool):
                    raise ParseFailure(name, "not_a_boolean")
                facts[fields[name]] = value
            return self._config(kind, None, **facts)

        return parse

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        outcome, config = await self._parsed(
            ReadName.ACCOUNT_CONFIG,
            {},
            deadline_ns,
            self._flag_config(ConfigKind.ACCOUNT_CONFIG, ("dualSidePosition", "multiAssetsMargin")),
        )
        return VenueResult(outcome, config)

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        outcome, config = await self._parsed(
            ReadName.POSITION_SIDE_DUAL,
            {},
            deadline_ns,
            self._flag_config(ConfigKind.POSITION_MODE, ("dualSidePosition",)),
        )
        return VenueResult(outcome, config)

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        outcome, config = await self._parsed(
            ReadName.MULTI_ASSETS_MARGIN,
            {},
            deadline_ns,
            self._flag_config(ConfigKind.ASSET_MODE, ("multiAssetsMargin",)),
        )
        return VenueResult(outcome, config)

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        self._own_key(key)
        outcome, config = await self._parsed(
            ReadName.API_TRADING_STATUS,
            self._symbol_params(key),
            deadline_ns,
            lambda raw: self._config(
                ConfigKind.TRADING_STATUS,
                key,
                trading_status=parse_api_trading_status(raw, ParseContext(self._now_ns())),
            ),
        )
        return VenueResult(outcome, config)

    async def brackets(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[BracketTable]:
        self._own_key(key)
        outcome, table = await self._parsed(
            ReadName.LEVERAGE_BRACKET,
            {"symbol": key.symbol},
            deadline_ns,
            lambda raw: self._brackets(raw, key),
        )
        return VenueResult(outcome, table)

    async def commission(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        self._own_key(key)

        def parse(raw: object) -> VenueConfig:
            obj = as_object(raw, "commissionRate")
            if obj.get("symbol") != key.symbol:
                raise ParseFailure("commissionRate.symbol", "symbol_not_answered")
            return self._config(
                ConfigKind.COMMISSION,
                key,
                maker_commission=_req_dec(obj, "makerCommissionRate", "commissionRate"),
                taker_commission=_req_dec(obj, "takerCommissionRate", "commissionRate"),
            )

        outcome, config = await self._parsed(
            ReadName.COMMISSION_RATE, {"symbol": key.symbol}, deadline_ns, parse
        )
        return VenueResult(outcome, config)

    # -- the other signed reads of PLAN 4.5 (not on the VenueReads protocol) -------------------

    async def account(self, *, deadline_ns: int) -> ReadAnswer[AccountSnapshot]:
        """GET /fapi/v3/account (USD-M; the COIN-M account answer has no totals: NOT_SENT)."""
        if self._profile.coin:
            return ReadAnswer(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:no_row_on_segment"), None
            )
        outcome, snapshot = await self._parsed(
            ReadName.ACCOUNT,
            {},
            deadline_ns,
            lambda raw: parse_account(raw, ParseContext(self._now_ns())),
        )
        return ReadAnswer(outcome, snapshot)

    async def api_restrictions(self, *, deadline_ns: int) -> ReadAnswer[ApiRestrictions]:
        """GET /sapi/v1/account/apiRestrictions (sbox polls it too; core's copy is a display)."""
        outcome, value = await self._parsed(
            ReadName.API_RESTRICTIONS, {}, deadline_ns, parse_api_restrictions
        )
        return ReadAnswer(outcome, value)

    async def order_amendments(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> ReadAnswer[tuple[OrderAmendment, ...]]:
        """GET /fapi/v1/orderAmendment by origClientOrderId (USD-M only)."""
        self._own_key(key)

        def side(amend: Mapping[str, object], name: str, part: str) -> Decimal | None:
            block = amend.get(name)
            if block is None:
                return None
            return _opt_dec(as_object(block, name), part, name)

        def parse(raw: object) -> tuple[OrderAmendment, ...]:
            result = []
            for index, row in enumerate(_rows(raw, "orderAmendment")):
                where = f"orderAmendment[{index}]"
                amend = as_object(required(row, "amendment"), f"{where}.amendment")
                count = amend.get("count")
                result.append(
                    OrderAmendment(
                        amendment_id=_id(row, "amendmentId", where),
                        order_id=_id(row, "orderId", where),
                        client_id=_opt_text(row, "clientOrderId"),
                        time_ms=integer_value(required(row, "time"), f"{where}.time"),
                        price_before=side(amend, "price", "before"),
                        price_after=side(amend, "price", "after"),
                        quantity_before=side(amend, "origQty", "before"),
                        quantity_after=side(amend, "origQty", "after"),
                        count=None if count is None else integer_value(count, f"{where}.count"),
                    )
                )
            return tuple(result)

        params = {"symbol": key.symbol, "origClientOrderId": client_id}
        outcome, rows = await self._parsed(ReadName.ORDER_AMENDMENT, params, deadline_ns, parse)
        return ReadAnswer(outcome, rows)


# ---------------------------------------------------------------------------------------------
# Classification of gate.read evidence
# ---------------------------------------------------------------------------------------------


def _window_refused() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused")


def _partial() -> ClassifiedOutcome:
    """A full page is a partial answer: the caller splits the window (never a short result)."""
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "read:partial_page")


def _parse_failed(location: str) -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, f"parse:{location}")


def _result[T](
    outcome: ClassifiedOutcome, rows: tuple[T, ...] | None, field: str
) -> VenueResult[tuple[T, ...]]:
    """A repeated identifier in one answer is no trustworthy snapshot (UNKNOWN, never merged)."""
    if rows is not None and len({getattr(row, field) for row in rows}) != len(rows):
        return VenueResult(_parse_failed("duplicate_" + field), None)
    return VenueResult(outcome, rows)


def _retry_s(milliseconds: int | None) -> int | None:
    if milliseconds is None:
        return None
    return max(1, -(-milliseconds // 1000))


def _classify(outcome: object) -> tuple[ClassifiedOutcome, object | None]:  # noqa: PLR0911
    """The read class of one gate.read GateOutcome and, when ACCEPTED, the decoded body."""
    if type(outcome) is not GateOutcome:
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "read:gate_answer_malformed"), None
    kind = outcome.outcome
    if kind is GateOutcomeKind.REFUSED and outcome.refusal is not None:
        refusal = outcome.refusal
        race = refusal.kind is RefusalKind.RACE
        return (
            ClassifiedOutcome(
                OutcomeClass.RATE_LIMITED if race else OutcomeClass.NOT_SENT,
                "read:gate_refused:" + refusal.code.value,
                retry_after_s=_retry_s(refusal.retry_after_ms),
            ),
            None,
        )
    if kind is GateOutcomeKind.NOT_READY and outcome.not_ready is not None:
        return (
            ClassifiedOutcome(
                OutcomeClass.NOT_SENT, "read:gate_not_ready:" + outcome.not_ready.value
            ),
            None,
        )
    if kind is GateOutcomeKind.FAULT and outcome.fault_phase is not None:
        return classify_read_outcome(fault_phase=outcome.fault_phase.value), None
    if kind is not GateOutcomeKind.SENT or outcome.sent is None:
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "read:gate_answer_malformed"), None
    sent = outcome.sent
    try:
        body: object = decode_json(sent.body.encode("utf-8"))
    except (JsonError, UnicodeError):
        body = None
    code: int | None = None
    message: str | None = None
    if isinstance(body, dict) and "code" in body and "msg" in body:
        raw_code, raw_message = body.get("code"), body.get("msg")
        if type(raw_code) is int:
            code = raw_code
        if isinstance(raw_message, str):
            message = raw_message
    classified = classify_read_outcome(http_status=sent.status, exchange_code=code, message=message)
    if not classified.data_trustworthy:
        return classified, None
    if body is None:
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "parse:body_not_json"), None
    return classified, body
