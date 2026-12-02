"""P5 E8 BinanceReconReads: every signed read of PLAN 4.5 through the keyless gate.read.

Owner document: .cache/p5-design/PLAN.md 4.5 (the new signed reads, USD-M and the COIN-M twins),
    7.1 (authoritative reads per venue; push events are hints), 7.3 (UNKNOWN: a failed read is
    never "missing" or "flat"), E8, and AMENDMENT 5 section 2 ("Signed reads: gate.read, one
    call") and section 5 E8 ("signed reads go through gate.read by read_id or path, never naming
    a WRITE row"). Shapes: research/binance.md BX-ORD-05, BX-ALG-07, BX-ACC-01..11.

Core never signs, never builds a URL, a query or a header and holds no key: each read is a
``GateReadRequest`` naming an allow-list READ row id (``SEGMENT_PROFILES``) with plain string
parameters. sbox builds the GET, signs it and answers a ``GateOutcome``; this module classifies
that evidence with the existing read classifier. An ACCEPTED body is parsed by the Phase 2
parsers (``parse_orders``, ``parse_account``: one set of field rules for both the adapter and
reconciliation) and the native model is then mapped to the L0 records (VenueOrder, VenueAlgo,
VenuePosition, VenueBalance, VenueConfig). What is this module's own: the gate.read routing,
the windows, the fills-to-orders join and the segment profile. Nothing here can write: the class
holds no gate.write client, needs no LiveLockOpen and never names a WRITE row.

A read the allow-list has no row for on a segment (the COIN-M algo-by-id, allAlgoOrders and the
USD-M-only configuration reads) answers NOT_SENT ``read:no_row_on_segment`` with zero bytes; a
window wider than the venue serves, or an answer of exactly ``limit`` rows (a partial page),
answers NOT_SENT or INDETERMINATE so the caller splits the window: never a truncated "complete"
result. sbox answers FAULT READ for any venue body over its gate.read cap
(``READ_BODY_CAP_BYTES``), which core cannot tell from a transport fault, so every page limit is
sized so that a FULL page of the largest documented row still fits under the cap: a window with
more rows than one page then answers a full page, which is ``read:partial_page``, and the caller
splits it, instead of the same window failing forever.
"""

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
    ObservedReadCancelled,
    SboxGateReader,
    VerbRefusedError,
)
from trader.adapters.binance.parse_account import (
    parse_account,
    parse_account_config,
    parse_api_restrictions,
    parse_api_trading_status,
    parse_balances,
    parse_commission_rate,
    parse_multi_assets_mode,
    parse_position_mode,
    parse_positions,
    parse_symbol_configs,
)
from trader.adapters.binance.parse_orders import (
    parse_algo_order,
    parse_algo_orders,
    parse_order,
    parse_orders,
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
    AlgoOrder,
    ApiRestrictions,
    MarginType,
    Order,
    Position,
    PositionSide,
)
from trader_domain.exchange_models import Side as OrderSide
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
    CompletedPositionReadCancelled,
    ConfigKind,
    VenueAlgo,
    VenueBalance,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueReadClockReceipt,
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
READ_BODY_CAP_BYTES: Final = 32_768
"""sbox's cap on a gate.read venue body (trader_safebox.gate.server.RESPONSE_BODY_CAP_BYTES,
pinned equal by a test): a longer answer comes back FAULT READ, never as data."""
ORDER_ROW_BYTES: Final = 800
"""The largest documented order row (allOrders, forceOrders; BX-ORD-05 with every field, a
36-character client id and long numbers), with room for new fields."""
ALGO_ROW_BYTES: Final = 1_000
"""The largest documented algo row (allAlgoOrders; BX-ALG-07 with every field)."""
TRADE_ROW_BYTES: Final = 450
"""The largest documented userTrades row (USD-M and COIN-M fields)."""
INCOME_ROW_BYTES: Final = 300
"""The largest documented income row."""
ORDER_PAGE: Final = 40
"""allOrders and forceOrders page (both segments; COIN-M serves at most 100)."""
ALGO_PAGE: Final = 30
"""allAlgoOrders page (USD-M only)."""
TRADE_PAGE: Final = 70
"""userTrades page (both segments)."""
INCOME_PAGE: Final = 100
"""income page (both segments)."""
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
    symbol: the reader asks for the key's pair and filters), the notional named
    ``notionalValue``, quantity-capped brackets (qtyCap, qtylFloor), no account totals and no
    symbolConfig (leverage and margin type come from the positionRisk row)."""

    rows: Mapping[ReadName, str]
    coin: bool


SEGMENT_PROFILES: Final = MappingProxyType(
    {
        ContractVenue.USD_M: SegmentProfile(MappingProxyType(_UM), coin=False),
        ContractVenue.COIN_M: SegmentProfile(MappingProxyType(_CM), coin=True),
    }
)
"""The allow-list READ row of every signed read per segment (trader_safebox allowlist
binance.json); a pinned test checks each id is a READ row there and none is a WRITE row."""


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
class _PositionReceipt:
    """Original parsed read DATA, never account, permission or latestness authority."""

    result: VenueResult[tuple[VenuePosition, ...]]
    positions: tuple[Position, ...]
    snapshot: tuple[VenuePosition, ...]
    outcome: ClassifiedOutcome
    observed_ns: int
    deadline_ns: int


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


def _enum[E: StrEnum](kind: type[E], value: object, where: str) -> E:
    """A native enum member; unknown text is UNKNOWN (BX-DC-18), a non-text value fails."""
    if not isinstance(value, str) or not value:
        raise ParseFailure(where, "not_text")
    try:
        return kind(value)
    except ValueError:
        return kind("UNKNOWN")


def _coin_pair(symbol: str) -> str | None:
    """The COIN-M pair of a symbol (BTCUSD_PERP and BTCUSD_251226 are pair BTCUSD), or None."""
    pair, separator, _ = symbol.partition("_")
    return pair if separator and pair else None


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
        self._issued = 0
        self._prefix = f"{id_prefix}.{scope.segment.value}."
        self._position_receipts: dict[int, _PositionReceipt] = {}

    @property
    def scope(self) -> VenueScope:
        return self._scope

    # -- the one gate.read path ----------------------------------------------------------------

    def _request_id(self) -> str:
        self._issued += 1
        return f"{self._prefix}{self._issued}"

    async def _get(
        self, name: ReadName, params: Mapping[str, str], deadline_ns: int
    ) -> tuple[ClassifiedOutcome, object | None]:
        outcome, body, _receipt = await self._get_native(name, params, deadline_ns)
        return outcome, body

    async def _get_native(
        self,
        name: ReadName,
        params: Mapping[str, str],
        deadline_ns: int,
        *,
        observe: bool = False,
        cancelled: list[ObservedReadCancelled] | None = None,
    ) -> tuple[ClassifiedOutcome, object | None, VenueReadClockReceipt | None]:
        row = self._profile.rows.get(name)
        if row is None:
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:no_row_on_segment"), None, None
        try:
            request = GateReadRequest(
                self._request_id(), VenueId.BINANCE, self._segment.value, row, params
            )
            receipt = None
            if observe and type(self._reader) is SboxGateReader:
                try:
                    read = await self._reader.read_observed(request, deadline_ns=deadline_ns)
                except ObservedReadCancelled as error:
                    if cancelled is None:
                        raise
                    cancelled.append(error)
                    read = error.receipt
                outcome = read.outcome
                receipt = VenueReadClockReceipt(
                    request.request_id,
                    request.venue,
                    request.segment,
                    request.read_id,
                    tuple(request.params.items()),
                    outcome,
                    read.observation,
                    read.deadline_ns,
                )
            else:
                outcome = await self._reader.read(request, deadline_ns=deadline_ns)
        except VerbRefusedError:
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:refused_locally"), None, None
        except LinkFailureError as error:
            phase = "CONNECT" if error.phase is LinkPhase.CONNECT else "READ"
            return classify_read_outcome(fault_phase=phase), None, None
        classified, body = _classify(outcome)
        return classified, body, receipt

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

    async def _parsed_observed[T](
        self,
        name: ReadName,
        params: Mapping[str, str],
        deadline_ns: int,
        parse: Callable[[object], T],
        *,
        cancelled: list[ObservedReadCancelled] | None = None,
    ) -> tuple[ClassifiedOutcome, T | None, VenueReadClockReceipt | None]:
        outcome, body, receipt = await self._get_native(
            name, params, deadline_ns, observe=True, cancelled=cancelled
        )
        if not outcome.data_trustworthy:
            return outcome, None, receipt
        try:
            return outcome, parse(body), receipt
        except (ParseFailure, ValueError, TypeError) as error:
            location = error.location if isinstance(error, ParseFailure) else "model"
            return ClassifiedOutcome(OutcomeClass.INDETERMINATE, f"parse:{location}"), None, receipt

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

    # -- the native models (Phase 2 parsers) mapped to the L0 records -------------------------

    def _ctx(self) -> ParseContext:
        return ParseContext(self._now_ns())

    def _venue_order(self, order: Order) -> VenueOrder:
        key = self._key(order.symbol, "order.symbol")
        return VenueOrder(
            scope=self._scope,
            key=key,
            family=self._family(key),
            order_id=str(order.order_id),
            client_id=order.client_order_id,
            side=order.side,
            order_type=order.order_type,
            status=order.status,
            quantity=order.original_quantity,
            executed_quantity=order.executed_quantity,
            price=_positive_or_none(order.price),
            average_price=_positive_or_none(order.average_price),
            tif=order.time_in_force,
            good_till_date_ms=order.good_till_date_ms,
            reduce_only=order.reduce_only,
            update_time_ms=order.update_time_ms or None,
            ownership=native_ownership(order.client_order_id),
        )

    def _orders(self, raw: object, label: str) -> tuple[VenueOrder, ...]:
        return tuple(
            self._venue_order(order) for order in parse_orders(raw, self._ctx(), label=label)
        )

    def _venue_algo(
        self, algo: AlgoOrder, *, empty_child_id_observed: bool | None = None
    ) -> VenueAlgo:
        """A closePosition order has no quantity (BX-ALG-06) and a trailing stop no trigger
        price (BX-ALG-03): the parser's documented zero stays absent here, never a size."""
        key = self._key(algo.symbol, "algo.symbol")
        return VenueAlgo(
            scope=self._scope,
            key=key,
            family=self._family(key),
            algo_id=str(algo.algo_id),
            client_id=algo.client_algo_id,
            child_order_id=None if algo.actual_order_id is None else str(algo.actual_order_id),
            side=algo.side,
            algo_type=algo.order_type,
            status=algo.status,
            quantity=None if algo.close_position and algo.quantity == 0 else algo.quantity,
            trigger_price=_positive_or_none(algo.trigger_price),
            limit_price=_positive_or_none(algo.price),
            tif=algo.time_in_force,
            good_till_date_ms=algo.good_till_date_ms,
            working_type=algo.working_type or ObservedWorkingType.UNKNOWN,
            reduce_only=algo.reduce_only,
            close_position=algo.close_position,
            update_time_ms=algo.update_time_ms or None,
            ownership=native_ownership(algo.client_algo_id),
            price_protect=algo.price_protect,
            position_side=algo.position_side,
            empty_child_id_observed=empty_child_id_observed,
        )

    def _algos(self, raw: object, label: str) -> tuple[VenueAlgo, ...]:
        parsed = parse_algo_orders(raw, self._ctx(), label=label)
        if label != "openAlgoOrders":
            return tuple(self._venue_algo(algo) for algo in parsed)
        originals = _rows(raw, label)
        return tuple(
            self._venue_algo(
                algo,
                empty_child_id_observed=True if original.get("actualOrderId") == "" else None,
            )
            for algo, original in zip(parsed, originals, strict=True)
        )

    def _venue_position(self, position: Position, where: str) -> VenuePosition:
        key = self._key(position.symbol, f"{where}.symbol")
        listed = self._listing.get(key)
        asset = position.margin_asset
        if asset is None and listed is not None:
            asset = listed.margin_asset
        if asset is None:
            raise ParseFailure(f"{where}.marginAsset", "missing")
        if position.position_side is not PositionSide.BOTH:
            raise ParseFailure(f"{where}.positionSide", "not_one_way")
        return VenuePosition(
            scope=self._scope,
            key=key,
            family=self._family(key),
            signed_quantity=position.position_amount,
            qty_unit=quantity_unit_of(self._segment),
            entry_price=position.entry_price,
            mark_price=_positive_or_none(position.mark_price),
            liquidation_price=position.liquidation_price,
            leverage=position.leverage,
            margin_type=position.margin_type or MarginType.UNKNOWN,
            margin_asset=asset,
            unrealized_pnl=position.unrealized_pnl,
            update_time_ms=position.update_time_ms or None,
        )

    def _positions(
        self,
        raw: object,
        *,
        capture: Callable[[tuple[Position, ...]], None] | None = None,
    ) -> tuple[VenuePosition, ...]:
        notional_key = "notionalValue" if self._profile.coin else "notional"
        found = parse_positions(raw, self._ctx(), notional_key=notional_key)
        if capture is not None:
            capture(found)
        return tuple(
            self._venue_position(row, f"positionRisk[{index}]") for index, row in enumerate(found)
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

    def _forced_fill(self, order: Order) -> VenueFill | None:
        """A forceOrders row (the same order object, BX-ORD-05) as the liquidation's own
        execution; an unexecuted row is none."""
        if order.executed_quantity <= 0:
            return None
        ownership = native_ownership(order.client_order_id)
        if ownership not in {
            Ownership.EXCHANGE_LIQUIDATION,
            Ownership.EXCHANGE_ADL,
            Ownership.EXCHANGE_SETTLEMENT,
        }:
            ownership = Ownership.EXCHANGE_LIQUIDATION  # every forceOrders row is the venue's
        when = order.update_time_ms or order.created_time_ms
        if not when:
            raise ParseFailure("forceOrders.time", "missing")
        return VenueFill(
            scope=self._scope,
            key=self._key(order.symbol, "forceOrders.symbol"),
            trade_id=f"force-{order.order_id}",
            order_id=str(order.order_id),
            client_id=order.client_order_id,
            side=order.side,
            quantity=order.executed_quantity,
            price=order.average_price,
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
            lambda raw: self._venue_order(parse_order(raw, self._ctx())),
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
            lambda raw: self._venue_order(parse_order(raw, self._ctx())),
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
            lambda raw: self._venue_algo(parse_algo_order(raw, self._ctx())),
        )
        return VenueResult(outcome, algo)

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        """openOrders; no page exists, so a key keeps the answer small (without one, an answer
        over the gate.read cap is a read fault: read per key then)."""
        self._own_key(key)
        outcome, rows = await self._parsed(
            ReadName.OPEN_ORDERS,
            self._symbol_params(key),
            deadline_ns,
            lambda raw: self._orders(raw, "openOrders"),
        )
        return _result(outcome, rows, "order_id")

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        self._own_key(key)
        outcome, rows, receipt = await self._parsed_observed(
            ReadName.OPEN_ALGO_ORDERS,
            self._symbol_params(key),
            deadline_ns,
            lambda raw: self._algos(raw, "openAlgoOrders"),
        )
        return _result(
            outcome, rows, "algo_id", clock_receipts=() if receipt is None else (receipt,)
        )

    def _position_params(self, key: InstrumentKey | None) -> dict[str, str]:
        """USD-M by symbol; dapi positionRisk takes marginAsset or pair, never symbol, so a COIN-M
        key asks for its pair (a few rows, not the whole listing) and the reader filters."""
        if not self._profile.coin:
            return self._symbol_params(key)
        pair = None if key is None else _coin_pair(key.symbol)
        return {} if pair is None else {"pair": pair}

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        self._own_key(key)
        self._position_time()
        captured: tuple[Position, ...] | None = None
        cancelled: list[ObservedReadCancelled] = []

        def retain(rows: tuple[Position, ...]) -> None:
            nonlocal captured
            captured = rows

        outcome, rows, receipt = await self._parsed_observed(
            ReadName.POSITION_RISK,
            self._position_params(key),
            deadline_ns,
            lambda raw: self._positions(raw, capture=retain),
            cancelled=cancelled,
        )
        if rows is not None:
            if key is not None:
                if captured is not None:
                    captured = tuple(
                        original
                        for original, mapped in zip(captured, rows, strict=True)
                        if mapped.key == key
                    )
                rows = tuple(row for row in rows if row.key == key)
            if len({row.key for row in rows}) != len(rows):
                outcome = ClassifiedOutcome(OutcomeClass.INDETERMINATE, "parse:duplicate_position")
                rows = None
        result = VenueResult(outcome, rows, clock_receipts=() if receipt is None else (receipt,))
        now = self._position_time()
        if (
            now is not None
            and type(deadline_ns) is int
            and now < deadline_ns
            and captured is not None
            and result.snapshot is not None
        ):
            self._position_receipts[id(result)] = _PositionReceipt(
                result, captured, result.snapshot, result.outcome, now, deadline_ns
            )
        if cancelled:
            raise CompletedPositionReadCancelled(result) from cancelled[0]
        return result

    def _position_time(self) -> int | None:
        """Forget unconsumed DATA at its original caller deadline; no new TTL."""
        try:
            now = self._clock.monotonic_ns()
        except Exception:  # noqa: BLE001 -- A failed supplemental clock cannot change the original read classifier.
            self._position_receipts.clear()
            return None
        if type(now) is not int or now < 0:
            self._position_receipts.clear()
            return None
        expired = [
            key
            for key, receipt in self._position_receipts.items()
            if not receipt.observed_ns <= now < receipt.deadline_ns
        ]
        for key in expired:
            del self._position_receipts[key]
        return now

    def position_facts(
        self, result: VenueResult[tuple[VenuePosition, ...]]
    ) -> tuple[Position, ...] | None:
        """Consume original parse facts from this exact positions response, once.

        Recon captures these synchronously before combining/cloning read packets.
        Value equality, a reconstructed ReadSet and another reader confer nothing.
        These facts do not establish current account/Store/Clock or commit authority.
        """
        if self._position_time() is None or type(result) is not VenueResult:
            return None
        receipt = self._position_receipts.get(id(result))
        if receipt is None or receipt.result is not result:
            return None
        del self._position_receipts[id(result)]
        if result.snapshot is not receipt.snapshot or result.outcome is not receipt.outcome:
            return None
        return receipt.positions

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        def parse(raw: object) -> tuple[VenueBalance, ...]:
            return tuple(
                VenueBalance(
                    scope=self._scope,
                    asset=row.asset,
                    wallet_balance=row.wallet_balance,
                    available_balance=row.available_balance,
                    unrealized_pnl=row.cross_unrealized_pnl,
                    update_time_ms=row.update_time_ms or None,
                )
                for row in parse_balances(raw)
            )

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
        params = {
            "symbol": key.symbol,
            "startTime": str(since_ms),
            "endTime": str(end_ms),
            "limit": str(ORDER_PAGE),
        }
        outcome, rows = await self._parsed(
            ReadName.ALL_ORDERS, params, deadline_ns, lambda raw: self._orders(raw, "allOrders")
        )
        if rows is not None and len(rows) >= ORDER_PAGE:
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
        params = {
            "symbol": key.symbol,
            "startTime": str(since_ms),
            "endTime": str(end),
            "limit": str(ALGO_PAGE),
        }
        outcome, rows = await self._parsed(
            ReadName.ALL_ALGO_ORDERS,
            params,
            deadline_ns,
            lambda raw: self._algos(raw, "allAlgoOrders"),
        )
        if rows is not None and len(rows) >= ALGO_PAGE:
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
            "limit": str(TRADE_PAGE),
        }
        outcome, raw = await self._get(ReadName.USER_TRADES, params, deadline_ns)
        if not outcome.data_trustworthy:
            return VenueResult(outcome, None)
        try:
            rows = _rows(raw, "userTrades")
            wanted = {_id(row, "orderId", f"userTrades[{i}]") for i, row in enumerate(rows)}
        except ParseFailure as error:
            return VenueResult(_parse_failed(error.location), None)
        if len(rows) >= TRADE_PAGE:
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
        params["limit"] = str(ORDER_PAGE)
        outcome, orders = await self._parsed(
            ReadName.FORCE_ORDERS,
            params,
            deadline_ns,
            lambda raw: parse_orders(raw, self._ctx(), label="forceOrders"),
        )
        if orders is None:
            return VenueResult(outcome, None)
        if len(orders) >= ORDER_PAGE:
            return VenueResult(_partial(), None)
        try:
            found = (self._forced_fill(order) for order in orders)
            fills = tuple(fill for fill in found if fill is not None)
        except (ParseFailure, ValueError) as error:
            location = error.location if isinstance(error, ParseFailure) else "model"
            return VenueResult(_parse_failed(location), None)
        return _result(outcome, fills, "trade_id")

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        """income by startTime/endTime windows (no page parameter from 2026-10-16, PLAN 4.5)."""
        if type(start_ms) is not int or type(end_ms) is not int or not 0 <= start_ms <= end_ms:
            return VenueResult(_window_refused(), None)
        params = {
            "startTime": str(start_ms),
            "endTime": str(end_ms),
            "limit": str(INCOME_PAGE),
        }

        def parse(raw: object) -> tuple[VenueIncome, ...]:
            rows = _rows(raw, "income")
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
        if rows is not None and len(rows) >= INCOME_PAGE:
            return VenueResult(_partial(), None)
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
            rows = [
                row for row in parse_symbol_configs(raw, self._ctx()) if row.symbol == key.symbol
            ]
            if len(rows) != 1:
                raise ParseFailure("symbolConfig", "symbol_not_answered")
            (row,) = rows
            return self._config(
                ConfigKind.SYMBOL_CONFIG, key, leverage=row.leverage, margin_type=row.margin_type
            )

        outcome, answered = await self._parsed(
            ReadName.SYMBOL_CONFIG, {"symbol": key.symbol}, deadline_ns, parse
        )
        return VenueResult(outcome, answered)

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        def parse(raw: object) -> VenueConfig:
            account = parse_account_config(raw)
            return self._config(
                ConfigKind.ACCOUNT_CONFIG,
                None,
                dual_side_position=account.dual_side_position,
                multi_assets_margin=account.multi_assets_margin,
            )

        outcome, config = await self._parsed(ReadName.ACCOUNT_CONFIG, {}, deadline_ns, parse)
        return VenueResult(outcome, config)

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        def parse(raw: object) -> VenueConfig:
            mode = parse_position_mode(raw)
            return self._config(
                ConfigKind.POSITION_MODE, None, dual_side_position=mode.dual_side_position
            )

        outcome, config, receipt = await self._parsed_observed(
            ReadName.POSITION_SIDE_DUAL, {}, deadline_ns, parse
        )
        return VenueResult(outcome, config, clock_receipts=() if receipt is None else (receipt,))

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        def parse(raw: object) -> VenueConfig:
            mode = parse_multi_assets_mode(raw)
            return self._config(
                ConfigKind.ASSET_MODE, None, multi_assets_margin=mode.multi_assets_margin
            )

        outcome, config = await self._parsed(ReadName.MULTI_ASSETS_MARGIN, {}, deadline_ns, parse)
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
            rate = parse_commission_rate(raw)
            if rate.symbol != key.symbol:
                raise ParseFailure("commissionRate.symbol", "symbol_not_answered")
            return self._config(
                ConfigKind.COMMISSION,
                key,
                maker_commission=rate.maker_commission_rate,
                taker_commission=rate.taker_commission_rate,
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

    async def order_revisions(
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
    outcome: ClassifiedOutcome,
    rows: tuple[T, ...] | None,
    field: str,
    *,
    clock_receipts: tuple[VenueReadClockReceipt, ...] = (),
) -> VenueResult[tuple[T, ...]]:
    """A repeated identifier in one answer is no trustworthy snapshot (UNKNOWN, never merged)."""
    if rows is not None and len({getattr(row, field) for row in rows}) != len(rows):
        return VenueResult(_parse_failed("duplicate_" + field), None, clock_receipts=clock_receipts)
    return VenueResult(outcome, rows, clock_receipts=clock_receipts)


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
