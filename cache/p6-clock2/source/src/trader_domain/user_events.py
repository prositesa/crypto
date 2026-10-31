"""Pure, partial private-event projections (Phase 5 E1/E3, AMEND4/5).

The adapter supplies these native facts and the actual receiver stamps. Nothing
here decodes a frame, reads a clock, reconciles an account or confirms a fill.
Nullable native fields are required arguments: absent does not mean zero, flat,
ready or false. Receiver times, top-level E/T and an order's own T stay distinct.

Field authority: P5 PLAN E3/L-F/L-G/L-H and the retained P2 UM/CM
ORDER_TRADE_UPDATE and UM ALGO_UPDATE examples; research/binance BX-STR-06,
BX-LIF-09, BX-ALG-09. Those examples are documentation, not live captures.
UM commission n remains provisional (F20a); CM algo/Trade Lite delivery is not
asserted. Margin call is a scoped wake-up notification, without guessed financial
fields. StreamState is a local observation, never an invented exchange event.
"""

from dataclasses import replace
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)

from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    NonNegativeInt,
    OrderStatus,
    OrderType,
    PositionSide,
    Side,
    Symbol,
    TimeInForce,
    TimeMs,
    WorkingType,
)
from trader_domain.stream_seam import CloseInfo, CloseInitiator, StreamFaultReason
from trader_domain.venue_models import Money, Nonnegative, ObservedLeverage, Text, VenueScope
from trader_domain.venues import InstrumentKey

__all__ = (
    "AccountBalanceUpdate",
    "AccountEvent",
    "AccountPositionUpdate",
    "AlgoEvent",
    "ConfigEvent",
    "EventStamp",
    "ListenKeyExpired",
    "MarginCallEvent",
    "OrderEvent",
    "StreamState",
    "StreamStateCause",
    "SymbolConfigUpdate",
    "TradeLiteHint",
    "UserEvent",
)


class _EventRecord(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )


class EventStamp(_EventRecord):
    """Original account/listing context, receiver nanoseconds and nullable native E/T."""

    scope: VenueScope
    received_mono_ns: NonNegativeInt
    received_utc_ns: NonNegativeInt
    event_time_ms: TimeMs | None
    transaction_time_ms: TimeMs | None


class _InstrumentRecord(_EventRecord):
    key: InstrumentKey

    @field_validator("key")
    @classmethod
    def _detach_key(cls, value: InstrumentKey) -> InstrumentKey:
        return InstrumentKey(value.segment, value.symbol)


class _InstrumentEvent(_InstrumentRecord):
    stamp: EventStamp

    @model_validator(mode="after")
    def _scope_matches_key(self) -> Self:
        if self.key.segment is not self.stamp.scope.segment:
            raise ValueError("event instrument must match its observed listing segment")
        return self


class AccountBalanceUpdate(_EventRecord):
    """Only the changed balance row; bc is observed, never automatically booked."""

    asset: Text
    wallet_balance: Money | None
    cross_wallet_balance: Money | None
    balance_change: Money | None


class AccountPositionUpdate(_InstrumentRecord):
    """A changed position row, not a full position snapshot or adoption instruction."""

    position_side: PositionSide
    signed_quantity: Money | None
    entry_price: Nonnegative | None
    break_even_price: Nonnegative | None
    cumulative_realized: Money | None
    unrealized_pnl: Money | None
    margin_type: MarginType
    isolated_wallet: Money | None


class SymbolConfigUpdate(_InstrumentRecord):
    """A partial ac symbol update; absent leverage remains unknown."""

    leverage: ObservedLeverage | None


class OrderEvent(_InstrumentEvent):
    """Provisional normal-store update; x/X/z/t/M retain separate native meanings."""

    kind: Literal["ORDER_TRADE_UPDATE"]
    order_id: Text
    client_id: Text | None
    execution_type: Text
    status: OrderStatus
    exchange_status: Text
    original_quantity: Nonnegative | None
    last_quantity: Nonnegative | None
    cumulative_quantity: Nonnegative | None
    last_price: Nonnegative | None
    order_price: Nonnegative | None
    average_price: Nonnegative | None
    trade_id: Text | None
    modification_id: Text | None
    order_trade_time_ms: TimeMs | None
    side: Side
    order_type: OrderType
    tif: TimeInForce | None
    position_side: PositionSide
    reduce_only: StrictBool | None
    close_position: StrictBool | None
    maker: StrictBool | None
    working_type: WorkingType | None
    stop_price: Nonnegative | None
    activation_price: Nonnegative | None
    callback_rate: Nonnegative | None
    price_protect: StrictBool | None
    commission: Money | None
    commission_asset: Text | None
    margin_asset: Text | None
    realized_pnl: Money | None
    stp_raw: Text | None
    price_match_raw: Text | None
    good_till_date_ms: TimeMs | None
    expiry_reason_raw: Text | None


class AlgoEvent(_InstrumentEvent):
    """Algo-store update and possible child relationship, not guaranteed execution."""

    kind: Literal["ALGO_UPDATE"]
    algo_id: Text
    client_algo_id: Text | None
    status: AlgoStatus
    exchange_status: Text
    rejection_reason_raw: Text | None
    algo_type_raw: Text | None
    order_type: OrderType
    side: Side
    position_side: PositionSide
    tif: TimeInForce | None
    quantity: Nonnegative | None
    child_order_id: Text | None
    actual_average_price: Nonnegative | None
    actual_quantity: Nonnegative | None
    actual_order_type_raw: Text | None
    trigger_price: Nonnegative | None
    order_price: Nonnegative | None
    working_type: WorkingType | None
    reduce_only: StrictBool | None
    close_position: StrictBool | None
    price_protect: StrictBool | None
    activated: StrictBool | None
    trigger_time_ms: TimeMs | None
    good_till_date_ms: TimeMs | None
    stp_raw: Text | None
    price_match_raw: Text | None


class AccountEvent(_EventRecord):
    """A partial account delta; omitted positions are neither empty nor flat."""

    kind: Literal["ACCOUNT_UPDATE"]
    stamp: EventStamp
    reason_raw: Text | None
    balances: tuple[AccountBalanceUpdate, ...] | None
    positions: tuple[AccountPositionUpdate, ...] | None
    funding_symbol: Symbol | None

    @model_validator(mode="after")
    def _position_scopes_match(self) -> Self:
        if self.positions is not None and any(
            row.key.segment is not self.stamp.scope.segment for row in self.positions
        ):
            raise ValueError("changed positions must match the observed listing segment")
        return self


class ConfigEvent(_EventRecord):
    """Partial configuration facts; neither capability nor readiness is inferred."""

    kind: Literal["ACCOUNT_CONFIG_UPDATE"]
    stamp: EventStamp
    symbol_change: SymbolConfigUpdate | None
    multi_assets_margin: StrictBool | None

    @model_validator(mode="after")
    def _symbol_scope_matches(self) -> Self:
        if (
            self.symbol_change is not None
            and self.symbol_change.key.segment is not self.stamp.scope.segment
        ):
            raise ValueError("configuration instrument must match the observed listing segment")
        return self


class MarginCallEvent(_EventRecord):
    """A complete scoped wake-up notification, without invented risk/position detail."""

    kind: Literal["MARGIN_CALL"]
    stamp: EventStamp


class TradeLiteHint(_InstrumentEvent):
    """Wake reconciliation only; no cumulative state or confirmed-fill authority."""

    kind: Literal["TRADE_LITE"]
    order_id: Text
    client_id: Text | None
    trade_id: Text | None
    side: Side
    original_quantity: Nonnegative | None
    order_price: Nonnegative | None
    last_quantity: Nonnegative | None
    last_price: Nonnegative | None
    maker: StrictBool | None


class ListenKeyExpired(_EventRecord):
    """Expiry notification; contains no credential and does not prove disconnection."""

    kind: Literal["listenKeyExpired"]
    stamp: EventStamp


class StreamStateCause(StrEnum):
    """Internal labels for the plan's connection/lifecycle observations."""

    OPENED = "OPENED"
    DISCONNECTED = "DISCONNECTED"
    SILENCE = "SILENCE"
    ROTATION = "ROTATION"
    IP_CHANGE = "IP_CHANGE"


class StreamState(_EventRecord):
    """A local transport observation, not a reconciled account or native event."""

    kind: Literal["STREAM_STATE"]
    stamp: EventStamp
    connected: StrictBool
    cause: StreamStateCause
    fault_reason: StreamFaultReason | None
    close_info: CloseInfo | None

    @field_validator("close_info")
    @classmethod
    def _detach_close_info(cls, value: CloseInfo | None) -> CloseInfo | None:
        if value is None:
            return None
        if type(value) is not CloseInfo or not isinstance(value.initiator, CloseInitiator):
            raise ValueError("close information must be the native typed observation")
        return replace(value)

    @model_validator(mode="after")
    def _no_invented_native_times(self) -> Self:
        if self.stamp.event_time_ms is not None or self.stamp.transaction_time_ms is not None:
            raise ValueError("a local stream observation has no native event or transaction time")
        return self


type UserEvent = Annotated[
    OrderEvent
    | AlgoEvent
    | AccountEvent
    | ConfigEvent
    | MarginCallEvent
    | TradeLiteHint
    | ListenKeyExpired
    | StreamState,
    Field(discriminator="kind"),
]
