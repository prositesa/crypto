"""Normalised, immutable read models of an exchange account and its instruments.

Owner document: EXECUTION.md 10 (the adapter interface: ``symbol_rules``, ``positions``,
    ``balances``, ``account_config``, ``symbol_config``, ``api_permissions``, ``open_orders`` with
    both stores tagged ``kind``) and research/binance.md (response structures: BX-ORD-05,
    BX-LIF-01, BX-ALG-07, BX-ALG-08, BX-ACC-05 to 10 (``apiTradingStatus`` is BX-ACC-10),
    BX-FLT-01 to 04, BX-SEC-05).
Filled in: Phase 2 (AR-P-02).

These models are what an adapter hands to the rest of the program. They are venue-neutral in
shape and Binance-shaped in vocabulary (GL 0.5: symbols upper case, one-way positions). An adapter
parses the raw answer into them; a raw answer that does not fit is an error, never a guess.

Rules enforced here, by construction:

* Money, prices, quantities and every other exchange number are ``Decimal`` (GL 0.5). A ``float``
  or a ``bool`` is REFUSED at the field, also when it arrives inside a dict; text (``"0.001"``) and
  ``int`` are accepted because the exchange sends decimal strings. A NaN, an infinity or a number
  with an absurd number of digits is refused too.
* Every model is frozen and refuses unknown fields: a field the exchange adds is dropped by the
  adapter on purpose (BX-DC-18), not smuggled through.
* An enumeration value this code does not know becomes ``UNKNOWN`` (BX-DC-18, EX-OT-14), never a
  success. Status fields keep the raw text beside the enum (``exchange_status``).
* Times are integer milliseconds as the exchange sends them (``*_time_ms``); ``as_of_utc_ns`` is the
  host moment, corrected by the measured offset, at which the read completed (GL 0.5).

Nothing here reads a clock, a file or the network.
"""

import re
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Final, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)
from pydantic_core import PydanticCustomError

from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from types import FunctionType

DECIMAL_MAX_DIGITS: Final = 40
"""Most significant digits accepted in one number. Engineering bound; real values have far fewer."""
DECIMAL_MAX_EXPONENT: Final = 30
"""Largest ``|exponent|`` (position of the leading digit) accepted. Engineering bound."""
SYMBOL_MAX_LENGTH: Final = 64
ASSET_MAX_LENGTH: Final = 32
ID_MAX_LENGTH: Final = 128
"""Longest client id kept. Binance allows 36 (BX-ORD-03); foreign ids are read, not minted."""

_DECIMAL_TEXT: Final = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


# --- numbers ------------------------------------------------------------------------------------


def to_decimal(value: object) -> Decimal:
    """Convert text, an int or a Decimal to a finite Decimal; refuse a float, a bool, NaN, junk.

    Raises:
        ValueError: ``value`` is not an acceptable exact number.
    """
    if isinstance(value, bool | float):
        raise PydanticCustomError(
            "decimal_float_refused", "a float or bool is refused: money and quantities are Decimal"
        )
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        text = value.strip()
        if _DECIMAL_TEXT.fullmatch(text) is None:
            raise ValueError("not a decimal number")
        try:
            number = Decimal(text)
        except InvalidOperation:
            raise ValueError("not a decimal number") from None
    else:
        raise PydanticCustomError("decimal_type", "not a decimal number")
    if not number.is_finite():
        raise ValueError("a decimal number must be finite")
    if len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS or abs(number.adjusted()) > (
        DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("number out of range")
    return number


def _non_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("must not be negative")
    return value


Amount = Annotated[Decimal, BeforeValidator(to_decimal), Field(allow_inf_nan=False)]
"""Any exact number, either sign (a position quantity, a PnL, a balance that may be negative)."""
NonNegative = Annotated[
    Decimal, BeforeValidator(to_decimal), AfterValidator(_non_negative), Field(allow_inf_nan=False)
]
"""A price, a quantity or a size: zero or more."""
TimeMs = Annotated[StrictInt, Field(ge=0)]
"""Exchange time in milliseconds since the Unix epoch."""
PositiveInt = Annotated[StrictInt, Field(gt=0)]
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]


# --- text identifiers ---------------------------------------------------------------------------


def _valid_symbol(value: str) -> str:
    """Upper case, no whitespace or control characters (GL 0.5; BX-ENV-07 allows non-ASCII)."""
    if (
        not value
        or len(value) > SYMBOL_MAX_LENGTH
        or value != value.upper()
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        raise ValueError("not a valid exchange symbol")
    return value


def _valid_asset(value: str) -> str:
    if not value or len(value) > ASSET_MAX_LENGTH or not value.isalnum() or value != value.upper():
        raise ValueError("not a valid asset code")
    return value


def _valid_identifier(value: str) -> str:
    if not value or len(value) > ID_MAX_LENGTH or any(not char.isprintable() for char in value):
        raise ValueError("not a valid order identifier")
    return value


Symbol = Annotated[StrictStr, AfterValidator(_valid_symbol)]
Asset = Annotated[StrictStr, AfterValidator(_valid_asset)]
Identifier = Annotated[StrictStr, AfterValidator(_valid_identifier)]
RawText = Annotated[StrictStr, Field(max_length=ID_MAX_LENGTH)]


# --- closed enumerations; an unknown value is UNKNOWN, never a success --------------------------


class OrderKind(StrEnum):
    """Which store an order lives in (BX-ALG-01: normal orders and algo orders are separate)."""

    ORDER = "ORDER"
    ALGO = "ALGO"


class Side(StrEnum):
    """Order side (GL 0.5)."""

    BUY = "BUY"
    SELL = "SELL"
    UNKNOWN = "UNKNOWN"


class PositionSide(StrEnum):
    """``positionSide``; ``BOTH`` is one-way mode (INV-14)."""

    BOTH = "BOTH"
    LONG = "LONG"
    SHORT = "SHORT"
    UNKNOWN = "UNKNOWN"


class PositionDirection(StrEnum):
    """Direction of a net position, derived from the sign of its quantity."""

    LONG = "LONG"
    SHORT = "SHORT"
    FLAT = "FLAT"


class OrderType(StrEnum):
    """Order types (BX-ORD-01, BX-LIF-02, BX-ALG-01)."""

    LIMIT = "LIMIT"
    MARKET = "MARKET"
    STOP = "STOP"
    STOP_MARKET = "STOP_MARKET"
    TAKE_PROFIT = "TAKE_PROFIT"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"
    TRAILING_STOP_MARKET = "TRAILING_STOP_MARKET"
    LIQUIDATION = "LIQUIDATION"
    UNKNOWN = "UNKNOWN"


class OrderStatus(StrEnum):
    """REST order status (BX-LIF-01)."""

    NEW = "NEW"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    EXPIRED_IN_MATCH = "EXPIRED_IN_MATCH"
    UNKNOWN = "UNKNOWN"


class AlgoStatus(StrEnum):
    """Algo order status (BX-ALG-08; the REST value set is REQUIRES_VERIFICATION)."""

    NEW = "NEW"
    CANCELED = "CANCELED"
    TRIGGERING = "TRIGGERING"
    TRIGGERED = "TRIGGERED"
    FINISHED = "FINISHED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


class TimeInForce(StrEnum):
    """Time in force (BX-ORD-02)."""

    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"
    GTX = "GTX"
    GTD = "GTD"
    RPI = "RPI"
    UNKNOWN = "UNKNOWN"


class WorkingType(StrEnum):
    """Which price triggers a conditional order (BX-ALG-03)."""

    MARK_PRICE = "MARK_PRICE"
    CONTRACT_PRICE = "CONTRACT_PRICE"
    UNKNOWN = "UNKNOWN"


class MarginType(StrEnum):
    """Margin type of a symbol (BX-ACC-03): information; the program sets it itself (Phase 5)."""

    ISOLATED = "ISOLATED"
    CROSSED = "CROSSED"
    UNKNOWN = "UNKNOWN"


class ContractType(StrEnum):
    """Contract type (BX-ENV-08)."""

    PERPETUAL = "PERPETUAL"
    CURRENT_MONTH = "CURRENT_MONTH"
    NEXT_MONTH = "NEXT_MONTH"
    CURRENT_QUARTER = "CURRENT_QUARTER"
    NEXT_QUARTER = "NEXT_QUARTER"
    PERPETUAL_DELIVERING = "PERPETUAL_DELIVERING"
    TRADIFI_PERPETUAL = "TRADIFI_PERPETUAL"
    UNKNOWN = "UNKNOWN"


class SymbolStatus(StrEnum):
    """Symbol status (BX-FLT-04). Only ``TRADING`` allows a new entry (BX-DC-16)."""

    PENDING_TRADING = "PENDING_TRADING"
    TRADING = "TRADING"
    PRE_DELIVERING = "PRE_DELIVERING"
    DELIVERING = "DELIVERING"
    DELIVERED = "DELIVERED"
    PRE_SETTLE = "PRE_SETTLE"
    SETTLING = "SETTLING"
    CLOSE = "CLOSE"
    TRADING_HALT = "TRADING_HALT"
    TRADING_CANCEL_ONLY = "TRADING_CANCEL_ONLY"
    UNKNOWN = "UNKNOWN"


class RateLimitType(StrEnum):
    """Rate-limit pool in ``exchangeInfo.rateLimits`` (BX-RL-01)."""

    REQUEST_WEIGHT = "REQUEST_WEIGHT"
    ORDERS = "ORDERS"
    UNKNOWN = "UNKNOWN"


class RateLimitInterval(StrEnum):
    """Interval unit of a rate limit."""

    SECOND = "SECOND"
    MINUTE = "MINUTE"
    HOUR = "HOUR"
    DAY = "DAY"
    UNKNOWN = "UNKNOWN"


def _lenient[E: StrEnum](enum_type: type[E], fallback: E) -> Callable[[object], object]:
    """A validator that maps any unknown text to ``fallback`` (the member named UNKNOWN)."""

    def convert(value: object) -> object:
        if isinstance(value, enum_type):
            return value
        if not isinstance(value, str):
            raise PydanticCustomError("enum_text", "expected text")
        try:
            return enum_type(value.strip())
        except ValueError:
            return fallback

    return convert


SideField = Annotated[Side, BeforeValidator(_lenient(Side, Side.UNKNOWN))]
PositionSideField = Annotated[
    PositionSide, BeforeValidator(_lenient(PositionSide, PositionSide.UNKNOWN))
]
OrderTypeField = Annotated[OrderType, BeforeValidator(_lenient(OrderType, OrderType.UNKNOWN))]
OrderStatusField = Annotated[
    OrderStatus, BeforeValidator(_lenient(OrderStatus, OrderStatus.UNKNOWN))
]
AlgoStatusField = Annotated[AlgoStatus, BeforeValidator(_lenient(AlgoStatus, AlgoStatus.UNKNOWN))]
TimeInForceField = Annotated[
    TimeInForce, BeforeValidator(_lenient(TimeInForce, TimeInForce.UNKNOWN))
]
WorkingTypeField = Annotated[
    WorkingType, BeforeValidator(_lenient(WorkingType, WorkingType.UNKNOWN))
]
MarginTypeField = Annotated[MarginType, BeforeValidator(_lenient(MarginType, MarginType.UNKNOWN))]
ContractTypeField = Annotated[
    ContractType, BeforeValidator(_lenient(ContractType, ContractType.UNKNOWN))
]
SymbolStatusField = Annotated[
    SymbolStatus, BeforeValidator(_lenient(SymbolStatus, SymbolStatus.UNKNOWN))
]
RateLimitTypeField = Annotated[
    RateLimitType, BeforeValidator(_lenient(RateLimitType, RateLimitType.UNKNOWN))
]
RateLimitIntervalField = Annotated[
    RateLimitInterval, BeforeValidator(_lenient(RateLimitInterval, RateLimitInterval.UNKNOWN))
]


class ExchangeModel(BaseModel):
    """Base of every read model: immutable, no unknown fields, no float anywhere."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


# --- orders -------------------------------------------------------------------------------------


class Order(ExchangeModel):
    """An order of the normal store (``openOrders``, BX-ORD-05, BX-LIF-04). ``kind`` is ORDER."""

    kind: Literal[OrderKind.ORDER] = OrderKind.ORDER
    symbol: Symbol
    order_id: PositiveInt
    client_order_id: Identifier
    side: SideField
    order_type: OrderTypeField
    status: OrderStatusField
    exchange_status: RawText
    time_in_force: TimeInForceField | None = None
    position_side: PositionSideField = PositionSide.BOTH
    price: NonNegative
    average_price: NonNegative = Decimal(0)
    original_quantity: NonNegative
    executed_quantity: NonNegative
    stop_price: NonNegative = Decimal(0)
    working_type: WorkingTypeField | None = None
    reduce_only: StrictBool
    close_position: StrictBool
    price_protect: StrictBool | None = None
    good_till_date_ms: TimeMs | None = None
    created_time_ms: TimeMs | None = None
    update_time_ms: TimeMs | None = None

    @model_validator(mode="after")
    def _executed_within_original(self) -> "Order":
        if self.executed_quantity > self.original_quantity:
            raise ValueError("executed quantity exceeds original quantity")
        return self

    @property
    def remaining_quantity(self) -> Decimal:
        """Original minus executed. Meaningful only for a non-terminal order (EX-33)."""
        return self.original_quantity - self.executed_quantity


class AlgoOrder(ExchangeModel):
    """A conditional order of the Algo Service (``openAlgoOrders``, BX-ALG-07). ``kind`` is ALGO."""

    kind: Literal[OrderKind.ALGO] = OrderKind.ALGO
    symbol: Symbol
    algo_id: PositiveInt
    client_algo_id: Identifier
    algo_type: RawText
    order_type: OrderTypeField
    status: AlgoStatusField
    exchange_status: RawText
    side: SideField
    position_side: PositionSideField = PositionSide.BOTH
    time_in_force: TimeInForceField | None = None
    quantity: NonNegative
    price: NonNegative = Decimal(0)
    trigger_price: NonNegative
    working_type: WorkingTypeField | None = None
    reduce_only: StrictBool
    close_position: StrictBool
    price_protect: StrictBool | None = None
    actual_order_id: PositiveInt | None = None
    """The engine order id once triggered; the exchange sends an empty string before (BX-ALG-07)."""
    actual_price: NonNegative = Decimal(0)
    actual_quantity: NonNegative = Decimal(0)
    created_time_ms: TimeMs | None = None
    update_time_ms: TimeMs | None = None
    trigger_time_ms: TimeMs | None = None
    good_till_date_ms: TimeMs | None = None
    """``goodTillDate`` of a GTD algo order; the exchange's 0 means none (BX-ALG-07)."""


class WorkingOrders(ExchangeModel):
    """Open orders of BOTH stores read together (BX-DC-06; EX-RV-03: dedupe by ``(kind, id)``).

    Both stores are present or the read failed: an adapter never returns one store alone, because
    a protection check that saw only one store would call a protected position unprotected, or an
    unprotected one protected.
    """

    normal: tuple[Order, ...]
    algo: tuple[AlgoOrder, ...]
    symbol_scope: Symbol | None = None
    as_of_utc_ns: PositiveInt

    @model_validator(mode="after")
    def _ids_are_unique_per_store(self) -> "WorkingOrders":
        if len({order.order_id for order in self.normal}) != len(self.normal):
            raise ValueError("duplicate order id in the normal store")
        if len({order.algo_id for order in self.algo}) != len(self.algo):
            raise ValueError("duplicate algo id in the algo store")
        scope = self.symbol_scope
        if scope is not None and (
            any(order.symbol != scope for order in self.normal)
            or any(algo.symbol != scope for algo in self.algo)
        ):
            raise ValueError("an order outside the requested symbol scope")
        return self

    @property
    def total(self) -> int:
        """Number of working orders over both stores."""
        return len(self.normal) + len(self.algo)


# --- positions and balances ---------------------------------------------------------------------


class Position(ExchangeModel):
    """One position of ``positionRisk`` v3 (BX-ACC-06); short is a negative quantity."""

    symbol: Symbol
    position_side: PositionSideField
    position_amount: Amount
    entry_price: NonNegative
    mark_price: NonNegative
    unrealized_pnl: Amount
    liquidation_price: NonNegative
    """Zero when the exchange reports none (BX-ACC-08: the exchange value is authoritative)."""
    notional: Amount
    margin_asset: Asset | None = None
    break_even_price: NonNegative | None = None
    isolated_margin: Amount | None = None
    isolated_wallet: Amount | None = None
    initial_margin: NonNegative | None = None
    maint_margin: NonNegative | None = None
    position_initial_margin: NonNegative | None = None
    open_order_initial_margin: NonNegative | None = None
    adl: NonNegativeInt | None = None
    leverage: PositiveInt | None = None
    """COIN-M ``positionRisk`` only (BX-ACC-01); v3 carries none (symbolConfig has it)."""
    margin_type: MarginTypeField | None = None
    """COIN-M ``positionRisk`` only (BX-ACC-01); v3 carries none (symbolConfig has it)."""
    update_time_ms: TimeMs

    @property
    def direction(self) -> PositionDirection:
        """LONG for a positive quantity, SHORT for a negative one, FLAT for zero."""
        if self.position_amount > 0:
            return PositionDirection.LONG
        if self.position_amount < 0:
            return PositionDirection.SHORT
        return PositionDirection.FLAT

    @property
    def is_open(self) -> bool:
        """True when the net quantity is not zero."""
        return self.position_amount != 0


class Balance(ExchangeModel):
    """One asset of ``balance`` v3 (BX-ACC-07)."""

    asset: Asset
    wallet_balance: Amount
    available_balance: Amount
    cross_wallet_balance: Amount | None = None
    cross_unrealized_pnl: Amount | None = None
    max_withdraw_amount: NonNegative | None = None
    margin_available: StrictBool | None = None
    update_time_ms: TimeMs | None = None


class AccountSnapshot(ExchangeModel):
    """Totals and assets of ``account`` v3 (BX-ACC-07). Positions are read by ``positions()``."""

    total_wallet_balance: Amount
    total_margin_balance: Amount
    available_balance: Amount
    total_unrealized_pnl: Amount | None = None
    balances: tuple[Balance, ...]
    update_time_ms: TimeMs | None = None
    as_of_utc_ns: PositiveInt

    @model_validator(mode="after")
    def _one_row_per_asset(self) -> "AccountSnapshot":
        if len({balance.asset for balance in self.balances}) != len(self.balances):
            raise ValueError("duplicate asset in the account snapshot")
        return self


# --- the COIN-M side (BX-DC-13: it must be flat) ------------------------------------------------


class CoinMPosition(ExchangeModel):
    """One row of the COIN-M ``positionRisk`` (BX-ACC-01, BX-DC-13): what flatness needs, no more.

    ``position_amount`` is the signed quantity of the row (contracts); the verdict reads only
    whether it is zero. In hedge mode the account has a LONG, a SHORT and a BOTH row per symbol
    and the exchange sends them all, flat ones included.
    """

    symbol: Symbol
    position_side: PositionSideField = PositionSide.UNKNOWN
    position_amount: Amount

    @property
    def is_open(self) -> bool:
        """True when the quantity of this row is not zero."""
        return self.position_amount != 0


class CoinMOrder(ExchangeModel):
    """One working order of the COIN-M ``openOrders`` (BX-DC-13): which symbol, nothing else.

    The exchange lists an order here only while it works, so a row is a working order whatever its
    other fields say; they are not read.
    """

    symbol: Symbol
    order_id: PositiveInt | None = None
    position_side: PositionSideField = PositionSide.UNKNOWN


class CoinMHoldings(ExchangeModel):
    """What the account holds on the COIN-M side: its position rows and its working orders.

    Both come from one read (orders first, then positions, see ``BinanceAdapter.coin_m_holdings``).
    Empty tuples are what the exchange reported; a read that failed or that was not understood
    raises instead and never becomes an empty ``CoinMHoldings`` (BX-DC-06).
    """

    positions: tuple[CoinMPosition, ...]
    working_orders: tuple[CoinMOrder, ...]
    as_of_utc_ns: PositiveInt

    @property
    def held_positions(self) -> tuple[CoinMPosition, ...]:
        """The position rows whose quantity is not zero."""
        return tuple(row for row in self.positions if row.is_open)

    @property
    def is_flat(self) -> bool:
        """True when no position row has a quantity and no order is working."""
        return not self.held_positions and not self.working_orders


# --- account and instrument configuration -------------------------------------------------------


class AccountConfig(ExchangeModel):
    """``accountConfig`` (BX-ACC-10). Preflight needs one-way and single-asset (BX-DC-13)."""

    fee_tier: NonNegativeInt
    can_trade: StrictBool
    can_deposit: StrictBool
    can_withdraw: StrictBool
    """An ACCOUNT flag of unknown meaning. It is never proof about the KEY (BX-SEC-06)."""
    dual_side_position: StrictBool
    multi_assets_margin: StrictBool
    trade_group_id: StrictInt | None = None
    update_time_ms: TimeMs | None = None

    @property
    def is_one_way(self) -> bool:
        """One-way position mode (INV-14)."""
        return not self.dual_side_position

    @property
    def is_single_asset(self) -> bool:
        """Single-asset margin mode (BX-ACC-02)."""
        return not self.multi_assets_margin


class SymbolConfig(ExchangeModel):
    """``symbolConfig`` for one symbol (BX-ACC-03): margin type and leverage."""

    symbol: Symbol
    margin_type: MarginTypeField
    leverage: PositiveInt
    is_auto_add_margin: StrictBool | None = None
    max_notional_value: NonNegative | None = None


class ApiRestrictions(ExchangeModel):
    """``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05, BX-DC-14), spot host.

    Every flag is ``True``, ``False`` or ``None`` (the exchange did not say). Field semantics and
    whether a futures-only key can call the endpoint are REQUIRES_VERIFICATION (BX-PROBE-15), so
    nothing here is read as "safe" unless it is an explicit ``False`` (``withdrawal_disabled``).
    """

    ip_restrict: StrictBool | None = None
    create_time_ms: TimeMs | None = None
    enable_reading: StrictBool | None = None
    enable_withdrawals: StrictBool | None = None
    enable_internal_transfer: StrictBool | None = None
    permits_universal_transfer: StrictBool | None = None
    enable_futures: StrictBool | None = None
    enable_margin: StrictBool | None = None
    enable_spot_and_margin_trading: StrictBool | None = None
    enable_vanilla_options: StrictBool | None = None
    enable_fix_api_trade: StrictBool | None = None
    enable_portfolio_margin_trading: StrictBool | None = None

    @property
    def withdrawal_disabled(self) -> bool:
        """True only if withdrawals AND every transfer permission are explicitly False."""
        return all(
            flag is False
            for flag in (
                self.enable_withdrawals,
                self.enable_internal_transfer,
                self.permits_universal_transfer,
            )
        )

    @property
    def trading_scope_clean(self) -> bool:
        """True only if spot, margin and portfolio-margin trading are explicitly False."""
        return all(
            flag is False
            for flag in (
                self.enable_spot_and_margin_trading,
                self.enable_margin,
                self.enable_portfolio_margin_trading,
            )
        )


ACCOUNT_SCOPE: Final = "ACCOUNT"
"""The key under which ``apiTradingStatus`` reports the indicators of the whole account (the
other keys are symbols). Shown by the official documentation's example; BX-ACC-10."""


class TradingIndicator(ExchangeModel):
    """One entry of ``apiTradingStatus.indicators``: a quantitative rule (BX-ACC-10).

    ``scope`` is the symbol the entry belongs to, or ``ACCOUNT_SCOPE``. ``is_locked`` is the
    exchange's word that trading is blocked by this rule now; ``planned_recover_time_ms`` is when
    it plans to lift the block (``None``: none given, the exchange writes 0 for "none").
    ``value`` and ``trigger_value`` are shown to the reader and never judged: what the indicator
    named ``indicator`` measures is the exchange's (the documentation's example shows UFR for a
    symbol and TMV for the account).
    """

    scope: Symbol
    indicator: Identifier
    is_locked: StrictBool
    planned_recover_time_ms: TimeMs | None = None
    value: Amount | None = None
    trigger_value: Amount | None = None

    def recovery_pending(self, now_ms: int) -> bool:
        """True when the planned recovery lies strictly after ``now_ms`` (exchange time)."""
        recover = self.planned_recover_time_ms
        return recover is not None and recover > now_ms

    def blocks_trading(self, now_ms: int) -> bool:
        """True when the entry is locked, or its planned recovery is still in the future."""
        return self.is_locked or self.recovery_pending(now_ms)


class ApiTradingStatus(ExchangeModel):
    """``GET /fapi/v1/apiTradingStatus`` (BX-ACC-10): the trading restrictions of the account.

    An empty ``indicators`` is what the exchange reported ("no indicator"), not a failed read.
    ``as_of_utc_ns`` is the host moment, corrected by the measured offset, at which the read
    completed; "the recovery lies in the future" is judged against it, in exchange time. The
    ``updateTime`` of the answer is kept as information and is not used for that: nothing
    documents it as the current time.
    """

    indicators: tuple[TradingIndicator, ...]
    update_time_ms: TimeMs | None = None
    as_of_utc_ns: PositiveInt

    @property
    def as_of_ms(self) -> int:
        """The read moment in whole milliseconds since the epoch."""
        return self.as_of_utc_ns // NS_PER_MS

    def blocking(self) -> tuple[TradingIndicator, ...]:
        """The entries that block trading at the read moment: locked, or recovering later."""
        now_ms = self.as_of_ms
        return tuple(item for item in self.indicators if item.blocks_trading(now_ms))


class RateLimit(ExchangeModel):
    """One entry of ``exchangeInfo.rateLimits`` (BX-RL-01)."""

    rate_limit_type: RateLimitTypeField
    interval: RateLimitIntervalField
    interval_num: PositiveInt
    limit: PositiveInt


class InstrumentSpec(ExchangeModel):
    """One symbol of ``exchangeInfo`` with the filters flattened (BX-FLT-01 to 04).

    Round with ``tick_size`` and ``step_size``, never with the precision fields (BX-FLT-01). A
    filter rule the exchange sets to zero is disabled (BX-FLT-02), so zero is kept as zero.
    """

    symbol: Symbol
    pair: Symbol | None = None
    contract_type: ContractTypeField
    status: SymbolStatusField
    base_asset: Asset
    quote_asset: Asset
    margin_asset: Asset
    onboard_date_ms: TimeMs | None = None
    price_precision: NonNegativeInt
    quantity_precision: NonNegativeInt
    tick_size: NonNegative
    min_price: NonNegative
    max_price: NonNegative
    step_size: NonNegative
    min_quantity: NonNegative
    max_quantity: NonNegative
    market_step_size: NonNegative
    market_min_quantity: NonNegative
    market_max_quantity: NonNegative
    min_notional: NonNegative
    max_num_orders: NonNegativeInt | None = None
    percent_price_multiplier_up: NonNegative | None = None
    percent_price_multiplier_down: NonNegative | None = None
    market_take_bound: NonNegative | None = None
    trigger_protect: NonNegative | None = None
    liquidation_fee: NonNegative | None = None
    order_types: tuple[RawText, ...] = ()
    time_in_force_values: tuple[RawText, ...] = ()

    @property
    def is_trading(self) -> bool:
        """True only for status TRADING (BX-DC-16)."""
        return self.status is SymbolStatus.TRADING


class ExchangeInfo(ExchangeModel):
    """``exchangeInfo`` (BX-FLT-01): instruments and rate limits. ``serverTime`` is ignorable."""

    server_time_ms: TimeMs | None = None
    timezone: RawText | None = None
    rate_limits: tuple[RateLimit, ...] = ()
    symbols: tuple[InstrumentSpec, ...]
    as_of_utc_ns: PositiveInt

    @model_validator(mode="after")
    def _one_spec_per_symbol(self) -> "ExchangeInfo":
        if len({spec.symbol for spec in self.symbols}) != len(self.symbols):
            raise ValueError("duplicate symbol in exchange info")
        return self

    def spec(self, symbol: str) -> InstrumentSpec | None:
        """The spec of ``symbol``, or None if the exchange does not list it."""
        return next((spec for spec in self.symbols if spec.symbol == symbol), None)


# --- live order books ---------------------------------------------------------------------------


class BookTicker(ExchangeModel):
    """The best bid and ask of one symbol: a row of ``bookTicker`` (BX section 4.2).

    ``time_ms`` is the matching-engine time of the row. A symbol that trades off hours (a TradFi
    perpetual) keeps an old time: the row is still live, so the time is information, not a verdict.
    ``last_update_id`` is the ``lastUpdateId`` of the row when the exchange sent one (LIVE
    2026-10-10 both hosts do): it is the same counter as the ``u`` of the ``bookTicker`` stream and
    lets a reader compare the row with the stream (Phase 3 decision D12). None when absent.
    """

    symbol: Symbol
    bid_price: NonNegative
    bid_quantity: NonNegative
    ask_price: NonNegative
    ask_quantity: NonNegative
    time_ms: TimeMs
    last_update_id: NonNegativeInt | None = None


class BookTickers(ExchangeModel):
    """The best bid and ask of every symbol being matched now (``bookTicker`` without a symbol).

    One row per symbol. This is LIVE data: the exchange has a row for a symbol only while it
    matches orders in it, which is why the listing is cross-checked against it (``exchangeInfo``
    alone can be a copy; its ``serverTime`` is a fixed stamp, 2026-10-10).
    """

    rows: tuple[BookTicker, ...]
    as_of_utc_ns: PositiveInt

    @model_validator(mode="after")
    def _one_row_per_symbol(self) -> "BookTickers":
        if len({row.symbol for row in self.rows}) != len(self.rows):
            raise ValueError("duplicate symbol in the order books")
        return self


# Original market-channel callbacks are retained by their defining producer.
def market_exchange_models_check() -> None:
    """Authenticate only the project callbacks consumed by the native market wire."""
    for name, owner, metaclass, mro, bindings in _MARKET_EXCHANGE_MODELS_CLASSES:
        current_mro = type.__getattribute__(owner, "__mro__")
        current = type.__getattribute__(owner, "__dict__")
        if (
            _MARKET_EXCHANGE_MODELS_NAMESPACE.get(name, _MARKET_EXCHANGE_MODELS_ABSENT) is not owner
            or type(owner) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or len(current) != len(bindings)
            or any(
                current.get(key, _MARKET_EXCHANGE_MODELS_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_EXCHANGE_MODELS_ERROR("MARKET_SOURCE_REFUSED")
    for function, code, namespace, bindings, closure, contents in _MARKET_EXCHANGE_MODELS_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(
                namespace.get(key, _MARKET_EXCHANGE_MODELS_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_EXCHANGE_MODELS_ERROR("MARKET_SOURCE_REFUSED")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_EXCHANGE_MODELS_ERROR("MARKET_SOURCE_REFUSED")
        except ValueError:
            raise _MARKET_EXCHANGE_MODELS_ERROR("MARKET_SOURCE_REFUSED") from None


_MARKET_EXCHANGE_MODELS_ABSENT: Final = object()
_MARKET_EXCHANGE_MODELS_ERROR: Final = ValueError
_MARKET_EXCHANGE_MODELS_NAMESPACE: Final = globals()
_MARKET_EXCHANGE_MODELS_DEPENDENCIES: Final = ()
_MARKET_EXCHANGE_MODELS_CLASSES: Final = tuple(
    (
        owner.__name__,
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for owner in (
        ExchangeModel,
        ContractType,
        SymbolStatus,
    )
)
_MARKET_EXCHANGE_MODELS_METHODS: Final = ()
_MARKET_EXCHANGE_MODELS_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _MARKET_EXCHANGE_MODELS_ABSENT))
            for key in function.__code__.co_names
            if key != "_MARKET_EXCHANGE_MODELS_FUNCTIONS"
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for raw in (
        market_exchange_models_check,
        to_decimal,
        _non_negative,
        _valid_symbol,
        _valid_asset,
        *_MARKET_EXCHANGE_MODELS_METHODS,
    )
    for function in (cast("FunctionType", raw),)
)
MARKET_EXCHANGE_MODELS_ORIGINALS: Final = (
    market_exchange_models_check,
    market_exchange_models_check.__code__,
    market_exchange_models_check.__globals__,
    tuple(
        (key, market_exchange_models_check.__globals__.get(key, _MARKET_EXCHANGE_MODELS_ABSENT))
        for key in market_exchange_models_check.__code__.co_names
    ),
    _MARKET_EXCHANGE_MODELS_ABSENT,
)
