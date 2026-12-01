"""Frozen execution requests and native snapshots (Phase 5 E1, AMEND4/5).

These are L0 values, not an exchange client or permission to send. Listing segments,
books, identifiers and exact native money stay explicit. Adapters normalize native
facts; the later dispatcher projects an existing approval into the existing gate
envelope. No model signs, classifies a response, reads a clock or invents a price.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Literal, Self, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    quantity_unit_of,
)
from trader_domain.exchange_models import (
    AlgoStatus,
    ApiTradingStatus,
    MarginType,
    OrderStatus,
    PositionSide,
)
from trader_domain.exchange_models import (
    OrderKind as OrderStore,
)
from trader_domain.exchange_models import (
    OrderType as AlgoType,
)
from trader_domain.exchange_models import (
    Side as OrderSide,
)
from trader_domain.exchange_models import (
    TimeInForce as Tif,
)
from trader_domain.exchange_models import (
    WorkingType as ObservedWorkingType,
)
from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchKey, Ownership
from trader_domain.guard_wire import (
    GateEnvelope,
    GateOutcome,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
)
from trader_domain.outcomes import ClassifiedOutcome, ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import BracketTable
from trader_domain.risk_intent import (
    MarginPreference,
    RiskBook,
    WorkingType,
)
from trader_domain.risk_intent import (
    OrderKind as OrderType,
)
from trader_domain.risk_limits import LeverageCap
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venues import InstrumentKey, VenueId, venue_of

__all__ = (
    "AckSemantics",
    "AlgoRequest",
    "AlgoStatus",
    "AlgoType",
    "AmendRequest",
    "CancelRequest",
    "CapabilityStatus",
    "ConditionalStore",
    "ConfigKind",
    "GateEnvelope",
    "GateOutcome",
    "GateRefusal",
    "MarginModeScope",
    "MarginType",
    "OrderRequest",
    "OrderSide",
    "OrderStatus",
    "OrderStore",
    "OrderType",
    "RespType",
    "SettingRequest",
    "StpMode",
    "Tif",
    "VenueAlgo",
    "VenueBalance",
    "VenueCapabilities",
    "VenueConfig",
    "VenueFill",
    "VenueIncome",
    "VenueOrder",
    "VenuePosition",
    "VenueReadClockReceipt",
    "VenueResult",
    "VenueScope",
    "WorkingType",
)


def _text(value: str) -> str:
    if not value or "\x00" in value:
        raise ValueError("native text is nonempty and contains no NUL")
    return value


Text = Annotated[StrictStr, AfterValidator(_text)]
Money = Annotated[Decimal, Field(strict=True, allow_inf_nan=False)]
Positive = Annotated[Money, Field(gt=0)]
Nonnegative = Annotated[Money, Field(ge=0)]
NativeTime = Annotated[StrictInt, Field(ge=0)]
ObservedLeverage = Annotated[StrictInt, Field(ge=1)]


class StpMode(StrEnum):
    """C-21: every order supplies its own explicit native STP choice."""

    NONE = "NONE"
    EXPIRE_TAKER = "EXPIRE_TAKER"
    EXPIRE_MAKER = "EXPIRE_MAKER"
    EXPIRE_BOTH = "EXPIRE_BOTH"


class RespType(StrEnum):
    """The requested response shape, never an assertion that a fill occurred."""

    ACK = "ACK"
    RESULT = "RESULT"
    FULL = "FULL"


class CapabilityStatus(StrEnum):
    """A captured capability can be unknown, verified or definitively refused."""

    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    REFUSED = "REFUSED"


class MarginModeScope(StrEnum):
    """AMEND4: where a venue applies its margin-mode setting."""

    PER_SYMBOL = "PER_SYMBOL"
    PER_ORDER = "PER_ORDER"
    ACCOUNT = "ACCOUNT"


class AckSemantics(StrEnum):
    """AMEND4: synchronous state versus asynchronous acceptance."""

    SYNC_STATE = "SYNC_STATE"
    ASYNC_ACCEPT = "ASYNC_ACCEPT"


class ConditionalStore(StrEnum):
    """AMEND4: whether conditional orders have their own native store."""

    SEPARATE_ALGO = "SEPARATE_ALGO"
    SAME_STORE = "SAME_STORE"


class ConfigKind(StrEnum):
    """The closed set of configuration read projections in VenueReads."""

    SYMBOL_CONFIG = "SYMBOL_CONFIG"
    ACCOUNT_CONFIG = "ACCOUNT_CONFIG"
    POSITION_MODE = "POSITION_MODE"
    ASSET_MODE = "ASSET_MODE"
    TRADING_STATUS = "TRADING_STATUS"
    BRACKETS = "BRACKETS"
    COMMISSION = "COMMISSION"


class _Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )


class VenueScope(_Record):
    """One existing risk book and one venue listing segment, without enum coercion."""

    book: RiskBook
    venue_id: VenueId
    segment: ContractVenue

    @model_validator(mode="after")
    def _account_matches_segment(self) -> Self:
        if self.venue_id is not venue_of(self.segment):
            raise ValueError("scope venue_id must own its listing segment")
        return self


class _ScopedInstrument(_Record):
    scope: VenueScope
    key: InstrumentKey

    @field_validator("key")
    @classmethod
    def _detach_key(cls, value: InstrumentKey) -> InstrumentKey:
        return InstrumentKey(value.segment, value.symbol)

    @model_validator(mode="after")
    def _instrument_matches_scope(self) -> Self:
        if self.key.segment is not self.scope.segment:
            raise ValueError("instrument and scope must name the same listing segment")
        return self


_BOOK_LETTER: Final = {
    RiskBook.LIVE: "L",
    RiskBook.PAPER: "P",
    RiskBook.SIMULATION: "S",
    RiskBook.BACKTEST: "B",
}
_GUARD_ROLES: Final = frozenset({"gps", "gfl", "gfd"})
_WRITE_TIFS: Final = frozenset({Tif.GTC, Tif.IOC, Tif.FOK, Tif.GTX, Tif.GTD})
_ALGO_TYPES: Final = frozenset(
    {
        AlgoType.STOP_MARKET,
        AlgoType.TAKE_PROFIT_MARKET,
        AlgoType.STOP,
        AlgoType.TAKE_PROFIT,
        AlgoType.TRAILING_STOP_MARKET,
    }
)


def _core_client_id(value: str, book: RiskBook) -> None:
    if OWN_CLIENT_ID_RE.fullmatch(value) is None or value[:3] in _GUARD_ROLES:
        raise ValueError("a new core request needs a core-owned client id, never a guard role")
    if value[3] != _BOOK_LETTER[book]:
        raise ValueError("client id and request must name the same book")


def _target(client_id: str | None, venue_order_id: str | None, book: RiskBook) -> None:
    if (client_id is None) == (venue_order_id is None):
        raise ValueError("exactly one client id or native venue id identifies the target")
    if client_id is not None and OWN_CLIENT_ID_RE.fullmatch(client_id) is not None:
        _core_client_id(client_id, book)


class _DispatchRequest(_ScopedInstrument):
    dispatch_key: DispatchKey

    @field_validator("dispatch_key")
    @classmethod
    def _detach_dispatch_key(cls, value: DispatchKey) -> DispatchKey:
        return DispatchKey(value.intent_id, value.purpose, value.attempt, value.slice)


class _EnvelopeRequest(_DispatchRequest):
    envelope: GateEnvelope | None

    @field_validator("envelope")
    @classmethod
    def _detach_envelope(cls, value: GateEnvelope | None) -> GateEnvelope | None:
        return None if value is None else replace(value)


class _NewRequest(_EnvelopeRequest):
    client_id: Text
    side: OrderSide
    stp: StpMode
    resp_type: RespType

    @model_validator(mode="after")
    def _new_request_identity(self) -> Self:
        _core_client_id(self.client_id, self.scope.book)
        if self.side is OrderSide.UNKNOWN:
            raise ValueError("a write explicitly buys or sells")
        return self


class OrderRequest(_NewRequest):
    """A normal order: LIMIT has explicit price/TIF; MARKET has neither."""

    order_type: OrderType
    quantity: Positive
    price: Positive | None
    tif: Tif | None
    good_till_date_ms: NativeTime | None
    reduce_only: StrictBool

    @model_validator(mode="after")
    def _order_shape(self) -> Self:
        limit = self.order_type is OrderType.LIMIT
        if (self.price is not None) != limit or (self.tif is not None) != limit:
            raise ValueError("LIMIT needs price and TIF; MARKET has neither")
        if self.tif is not None and self.tif not in _WRITE_TIFS:
            raise ValueError("write TIF must be GTC, IOC, FOK, GTX or GTD")
        if (self.good_till_date_ms is not None) != (self.tif is Tif.GTD):
            raise ValueError("only GTD carries its explicit good-till-date time")
        return self


class AlgoRequest(_NewRequest):
    """A conditional order; whole-position cover has no quantity or reduceOnly."""

    algo_type: AlgoType
    quantity: Positive | None
    trigger_price: Positive | None
    limit_price: Positive | None
    tif: Tif | None
    good_till_date_ms: NativeTime | None
    working_type: WorkingType
    reduce_only: StrictBool
    close_position: StrictBool
    price_protect: StrictBool
    callback_rate: Positive | None
    activation_price: Positive | None

    @model_validator(mode="after")
    def _algo_shape(self) -> Self:
        if self.algo_type not in _ALGO_TYPES:
            raise ValueError("algo_type must be one of the five conditional order types")
        whole_types = {AlgoType.STOP_MARKET, AlgoType.TAKE_PROFIT_MARKET}
        if self.close_position:
            if self.algo_type not in whole_types or self.quantity is not None or self.reduce_only:
                raise ValueError(
                    "whole-position cover is market conditional without quantity/reduceOnly"
                )
        elif self.quantity is None:
            raise ValueError("quantity cover needs an explicit positive quantity")
        trailing = self.algo_type is AlgoType.TRAILING_STOP_MARKET
        if (self.callback_rate is not None) != trailing:
            raise ValueError("only a trailing stop needs callback_rate")
        if trailing:
            if self.trigger_price is not None:
                raise ValueError("a trailing stop has no fixed trigger price")
        elif self.trigger_price is None or self.activation_price is not None:
            raise ValueError("a non-trailing conditional needs trigger_price, no activation_price")
        priced = self.algo_type in {AlgoType.STOP, AlgoType.TAKE_PROFIT}
        if (self.limit_price is not None) != priced or (self.tif is not None) != priced:
            raise ValueError("only STOP/TAKE_PROFIT carry an explicit limit price and TIF")
        if self.tif is not None and self.tif not in _WRITE_TIFS:
            raise ValueError("conditional limit TIF must be GTC, IOC, FOK, GTX or GTD")
        if (self.good_till_date_ms is not None) != (self.tif is Tif.GTD):
            raise ValueError("only GTD carries its explicit good-till-date time")
        return self


class CancelRequest(_DispatchRequest):
    """One normal/algo target; native IDs remain strings, including leading zeroes."""

    client_id: Text | None
    venue_order_id: Text | None
    store: OrderStore

    @model_validator(mode="after")
    def _cancel_target(self) -> Self:
        _target(self.client_id, self.venue_order_id, self.scope.book)
        return self


class AmendRequest(_EnvelopeRequest):
    """One target and at least one actual changed field, without native parameter maps."""

    client_id: Text | None
    venue_order_id: Text | None
    quantity: Positive | None
    price: Positive | None

    @model_validator(mode="after")
    def _amend_shape(self) -> Self:
        _target(self.client_id, self.venue_order_id, self.scope.book)
        if self.quantity is None and self.price is None:
            raise ValueError("an amend changes quantity or price")
        return self


class SettingRequest(_DispatchRequest):
    """Exactly one requested setting; the later adapter also checks the named verb."""

    leverage: LeverageCap | None
    margin_type: MarginPreference | None

    @model_validator(mode="after")
    def _one_setting(self) -> Self:
        if (self.leverage is None) == (self.margin_type is None):
            raise ValueError("exactly one leverage or margin-type setting is required")
        return self


class VenueOrder(_ScopedInstrument):
    """A native normal-order snapshot, not a local OMS state or durable adoption."""

    family: ContractFamily
    order_id: Text
    client_id: Text | None
    side: OrderSide
    order_type: AlgoType
    status: OrderStatus
    quantity: Nonnegative
    executed_quantity: Nonnegative
    price: Nonnegative | None
    average_price: Nonnegative | None
    tif: Tif | None
    good_till_date_ms: NativeTime | None
    reduce_only: StrictBool | None
    update_time_ms: NativeTime | None
    ownership: Ownership

    @model_validator(mode="after")
    def _filled_quantity(self) -> Self:
        if self.executed_quantity > self.quantity:
            raise ValueError("executed quantity cannot exceed the original order quantity")
        return self


class VenueAlgo(_ScopedInstrument):
    """Native conditional-store facts; an absent child id or price stays absent."""

    family: ContractFamily
    algo_id: Text
    client_id: Text | None
    child_order_id: Text | None
    side: OrderSide
    algo_type: AlgoType
    status: AlgoStatus
    quantity: Nonnegative | None
    trigger_price: Nonnegative | None
    limit_price: Nonnegative | None
    tif: Tif | None
    good_till_date_ms: NativeTime | None
    working_type: ObservedWorkingType
    reduce_only: StrictBool | None
    close_position: StrictBool | None
    update_time_ms: NativeTime | None
    ownership: Ownership
    price_protect: StrictBool | None = Field(default=None, exclude_if=lambda value: value is None)
    position_side: PositionSide | None = Field(default=None, exclude_if=lambda value: value is None)
    empty_child_id_observed: StrictBool | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class VenueFill(_ScopedInstrument):
    """An exact native execution; signed commission/PnL are never clamped or converted."""

    trade_id: Text
    order_id: Text
    client_id: Text | None
    side: OrderSide
    quantity: Positive
    price: Positive
    commission: Money | None
    commission_asset: Text | None
    realized_pnl: Money | None
    event_time_ms: NativeTime
    ownership: Ownership


class VenuePosition(_ScopedInstrument):
    """A native signed position; flat zero and unknown None have distinct meanings."""

    family: ContractFamily
    signed_quantity: Money
    qty_unit: QuantityUnit
    entry_price: Nonnegative | None
    mark_price: Positive | None
    liquidation_price: Nonnegative | None
    leverage: ObservedLeverage | None
    margin_type: MarginType
    margin_asset: Text
    unrealized_pnl: Money | None
    update_time_ms: NativeTime | None

    @model_validator(mode="after")
    def _native_quantity_unit(self) -> Self:
        if self.qty_unit is not quantity_unit_of(self.scope.segment):
            raise ValueError("position quantity unit must match its listing segment")
        return self


class VenueBalance(_Record):
    """Asset-native wallet facts; a negative balance or unknown available amount is retained."""

    scope: VenueScope
    asset: Text
    wallet_balance: Money
    available_balance: Money | None
    unrealized_pnl: Money | None
    update_time_ms: NativeTime | None


class VenueIncome(_Record):
    """One recorded income row; later reconciliation owns flow classification/windows."""

    scope: VenueScope
    key: InstrumentKey | None
    transaction_id: Text
    income_type: Text
    asset: Text
    amount: Money
    event_time_ms: NativeTime

    @field_validator("key")
    @classmethod
    def _detach_optional_key(cls, value: InstrumentKey | None) -> InstrumentKey | None:
        return None if value is None else InstrumentKey(value.segment, value.symbol)

    @model_validator(mode="after")
    def _income_scope(self) -> Self:
        if self.key is not None and self.key.segment is not self.scope.segment:
            raise ValueError("income instrument and scope must name the same listing segment")
        return self


_CONFIG_FIELDS: Final = {
    ConfigKind.SYMBOL_CONFIG: frozenset({"leverage", "margin_type"}),
    ConfigKind.ACCOUNT_CONFIG: frozenset({"dual_side_position", "multi_assets_margin"}),
    ConfigKind.POSITION_MODE: frozenset({"dual_side_position"}),
    ConfigKind.ASSET_MODE: frozenset({"multi_assets_margin"}),
    ConfigKind.TRADING_STATUS: frozenset({"trading_status"}),
    ConfigKind.BRACKETS: frozenset({"brackets"}),
    ConfigKind.COMMISSION: frozenset({"maker_commission", "taker_commission"}),
}


class VenueConfig(_Record):
    """A tagged configuration projection with explicit unknowns and no readiness flags."""

    scope: VenueScope
    kind: ConfigKind
    key: InstrumentKey | None
    leverage: ObservedLeverage | None
    margin_type: MarginType | None
    dual_side_position: StrictBool | None
    multi_assets_margin: StrictBool | None
    trading_status: ApiTradingStatus | None
    brackets: BracketTable | None
    maker_commission: Money | None
    taker_commission: Money | None

    @field_validator("key")
    @classmethod
    def _detach_optional_key(cls, value: InstrumentKey | None) -> InstrumentKey | None:
        return None if value is None else InstrumentKey(value.segment, value.symbol)

    @field_validator("brackets")
    @classmethod
    def _detach_brackets(cls, value: BracketTable | None) -> BracketTable | None:
        if value is None:
            return None
        return BracketTable.model_validate(value.model_dump(mode="python"), strict=True)

    @field_validator("trading_status")
    @classmethod
    def _detach_trading_status(cls, value: ApiTradingStatus | None) -> ApiTradingStatus | None:
        if value is None:
            return None
        return ApiTradingStatus.model_validate(value.model_dump(mode="python"), strict=True)

    @model_validator(mode="after")
    def _tagged_fields(self) -> Self:
        allowed = _CONFIG_FIELDS[self.kind]
        all_fields = set().union(*_CONFIG_FIELDS.values())
        if any(getattr(self, name) is not None for name in all_fields - allowed):
            raise ValueError("configuration fields must belong to their declared read kind")
        per_symbol = self.kind in {
            ConfigKind.SYMBOL_CONFIG,
            ConfigKind.BRACKETS,
            ConfigKind.COMMISSION,
        }
        if per_symbol and self.key is None:
            raise ValueError("this configuration read needs an instrument key")
        account_wide = self.kind in {
            ConfigKind.ACCOUNT_CONFIG,
            ConfigKind.POSITION_MODE,
            ConfigKind.ASSET_MODE,
        }
        if account_wide and self.key is not None:
            raise ValueError("an account-wide configuration read has no instrument key")
        if self.key is not None and self.key.segment is not self.scope.segment:
            raise ValueError(
                "configuration instrument and scope must name the same listing segment"
            )
        if self.brackets is not None and self.brackets.key != self.key:
            raise ValueError("the native bracket table must belong to the requested instrument")
        return self


class VenueCapabilities(_Record):
    """Declared adapter facts, conservatively unknown until supported by real evidence."""

    scope: VenueScope
    algo_query_by_id: StrictBool = False
    algo_push: StrictBool = False
    gtd: StrictBool = False
    close_position_stop: CapabilityStatus = CapabilityStatus.UNVERIFIED
    algo_params_verified: StrictBool = False
    preplaced_stop: Literal["UNPROVEN"] = "UNPROVEN"
    dead_man: Literal[False] = False
    amend: StrictBool = False
    margin_mode_scope: MarginModeScope | None = None
    ack_semantics: AckSemantics | None = None
    attached_stop: StrictBool = False
    conditional_store: ConditionalStore | None = None
    qty_unit: QuantityUnit | None = None
    price_band: StrictBool = False
    post_only_tif: Tif | None = None

    @field_validator("dead_man", mode="before")
    @classmethod
    def _dead_man_is_a_native_bool(cls, value: object) -> object:
        if type(value) is not bool:
            raise ValueError("dead_man must be the native boolean False")
        return value

    @model_validator(mode="after")
    def _post_only_is_explicit(self) -> Self:
        if self.post_only_tif is not None and self.post_only_tif is not Tif.GTX:
            raise ValueError("post_only_tif is the normalized GTX member when supplied")
        if self.qty_unit is not None and self.qty_unit is not quantity_unit_of(self.scope.segment):
            raise ValueError("capability quantity unit must match its listing segment")
        return self


def _optional_native_int(value: object, name: str, *, nonnegative: bool = False) -> None:
    if value is None:
        return
    if type(value) is not int:
        raise TypeError(f"{name} must be a plain native integer or None")
    if nonnegative and value < 0:
        raise ValueError(f"{name} must be nonnegative")


def _copy_outcome(value: ClassifiedOutcome) -> ClassifiedOutcome:
    """Copy typed metadata without deriving any classification or caller reason."""
    if type(value) not in {ClassifiedOutcome, ClassifiedWriteOutcome}:
        raise TypeError("outcome must be the native read or write classified record")
    kind: object = value.outcome_class
    rule: object = value.rule
    if not isinstance(kind, OutcomeClass) or not isinstance(rule, str):
        raise TypeError("outcome needs its native class and textual rule")
    _optional_native_int(value.http_status, "http_status")
    _optional_native_int(value.exchange_code, "exchange_code")
    _optional_native_int(value.retry_after_s, "retry_after_s", nonnegative=True)
    if isinstance(value, ClassifiedWriteOutcome):
        _write_metadata(value)
    return replace(value)


def _write_metadata(value: ClassifiedWriteOutcome) -> None:
    fields = (
        (value.segment, ContractVenue),
        (value.reason_code, RiskCode),
        (value.guard_code, GuardCode),
        (value.refusal_kind, RefusalKind),
        (value.not_ready, NotReadyReason),
    )
    if any(item is not None and not isinstance(item, kind) for item, kind in fields):
        raise TypeError("write metadata must retain its existing native enum types")
    if type(value.needs_clock_resync) is not bool:
        raise TypeError("needs_clock_resync must be a bool")
    _optional_native_int(value.retry_after_ms, "retry_after_ms", nonnegative=True)


_SNAPSHOT_TYPES: Final = frozenset(
    {VenueOrder, VenueAlgo, VenueFill, VenuePosition, VenueBalance, VenueConfig, VenueIncome}
)


def _snapshot_scope(value: object) -> VenueScope | None:
    if isinstance(
        value,
        (VenueOrder, VenueAlgo, VenueFill, VenuePosition, VenueBalance, VenueConfig, VenueIncome),
    ):
        return value.scope
    return None


def _copy_snapshot(value: object) -> object:
    if value is None:
        return None
    if type(value) is tuple:
        if any(type(row) not in _SNAPSHOT_TYPES for row in value):
            raise TypeError("a snapshot collection contains only declared native records")
        if len({type(row) for row in value}) > 1:
            raise TypeError("a snapshot collection has one typed row kind")
        copied = tuple(_copy_snapshot(row) for row in value)
        scopes = [_snapshot_scope(row) for row in copied]
        if scopes and any(scope != scopes[0] for scope in scopes[1:]):
            raise ValueError("a snapshot collection belongs to one book and listing segment")
        return copied
    if isinstance(value, _Record) and type(value) in _SNAPSHOT_TYPES:
        fields = {name: getattr(value, name) for name in type(value).model_fields}
        return type(value).model_validate(fields, strict=True)
    if type(value) is BracketTable:
        return BracketTable.model_validate(value.model_dump(mode="python"), strict=True)
    raise TypeError("snapshot must be a declared immutable native record or tuple of records")


@dataclass(frozen=True, slots=True)
class VenueReadClockReceipt:
    """The original gate request/outcome and its optional Core receipt clock point."""

    request_id: str
    venue: VenueId
    segment: str
    read_id: str
    params: tuple[tuple[str, str], ...]
    outcome: GateOutcome
    observation: OwnedExchangeObservation | None
    deadline_mono_ns: int

    def __post_init__(self) -> None:
        if (
            type(self.request_id) is not str
            or not self.request_id
            or type(self.venue) is not VenueId
            or type(self.segment) is not str
            or type(self.read_id) is not str
            or type(self.params) is not tuple
            or type(self.outcome) is not GateOutcome
            or self.outcome.request_id != self.request_id
            or type(self.deadline_mono_ns) is not int
            or self.deadline_mono_ns <= 0
            or (
                self.observation is not None
                and (
                    type(self.observation) is not OwnedExchangeObservation
                    or self.observation.source is not self.venue
                )
            )
        ):
            raise ValueError("VENUE_READ_CLOCK_RECEIPT_INVALID")


@dataclass(frozen=True, slots=True)
class VenueResult[T]:
    """An adapter-owned outcome and optional immutable facts, never a second classifier.

    ``exch_code`` is the legacy stable catalogue reason view, including NTC gate
    statuses. The native integer stays in outcome.exchange_code; string native
    codes have separate metadata.
    Neither a parsed snapshot nor this wrapper can make an outcome ACCEPTED.
    """

    outcome: ClassifiedOutcome
    snapshot: T | None
    native_code: int | str | None = field(default=None, kw_only=True)
    # Supplementary current planning DATA, never a durable result/snapshot schema field.
    liquidation_status: Annotated[LiquidationStatus | None, Field(exclude=True)] = field(
        default=None, kw_only=True
    )
    clock_receipts: Annotated[tuple[VenueReadClockReceipt, ...], Field(exclude=True)] = field(
        default=(), kw_only=True, compare=False
    )

    def __post_init__(self) -> None:
        outcome = _copy_outcome(self.outcome)
        if type(self.clock_receipts) is not tuple or any(
            type(item) is not VenueReadClockReceipt for item in self.clock_receipts
        ):
            raise TypeError("native read clock receipts required")
        if not outcome.data_trustworthy and self.snapshot is not None:
            raise ValueError("only an ACCEPTED outcome may carry a snapshot")
        if self.native_code is not None and type(self.native_code) not in {int, str}:
            raise TypeError("native_code must be a plain int, str or None")
        if isinstance(self.native_code, str):
            _text(self.native_code)
        if (
            self.native_code is not None
            and outcome.exchange_code is not None
            and (type(self.native_code) is not int or self.native_code != outcome.exchange_code)
        ):
            raise ValueError("native_code must agree with the existing native integer code")
        snapshot = _copy_snapshot(self.snapshot)
        if isinstance(outcome, ClassifiedWriteOutcome) and outcome.segment is not None:
            rows = snapshot if isinstance(snapshot, tuple) else (snapshot,)
            for row in rows:
                scope = _snapshot_scope(row)
                segment = row.venue if isinstance(row, BracketTable) else None
                if scope is not None:
                    segment = scope.segment
                if segment is not None and segment is not outcome.segment:
                    raise ValueError(
                        "write outcome and snapshot must name the same listing segment"
                    )
        object.__setattr__(self, "outcome", outcome)
        object.__setattr__(self, "snapshot", cast("T | None", snapshot))

    @property
    def exch_code(self) -> RiskCode | None:
        """Read-only compatibility view of the write classifier's stable caller reason."""
        if isinstance(self.outcome, ClassifiedWriteOutcome):
            return self.outcome.reason_code
        return None


class CompletedPositionReadCancelled(asyncio.CancelledError):
    """The original position read completed before its caller was cancelled."""

    def __init__(self, result: VenueResult[tuple[VenuePosition, ...]]) -> None:
        super().__init__("POSITION_READ_CANCELLED_AFTER_REPLY")
        self.result = result
