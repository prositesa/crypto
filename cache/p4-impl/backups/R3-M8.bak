"""What the risk engine reads: instruments, brackets, fees, the account, the market (L0).

Owner document: RISK_PORTFOLIO.md section 2 (the inputs of a verdict), RK-10 (a verdict replays from
    its record); research/binance.md BX-FLT-01 to BX-FLT-04 (``exchangeInfo`` filters), BX-ACC-03
    and BX-ACC-06 (positions, margin type, leverage, isolated wallet); MARKET_INTELLIGENCE.md MI-Q
    (data quality); the Phase 4 plan of 2026-10-15 (task R3; decisions D-01, D-11, D-12, D-13,
    D-16, D-17 and D-24; amendment 1 (liquidity inputs), amendment 2 (price impact and the
    market-integrity input) and the hand-off H-5 of amendment 4).
Filled in: Phase 4 (AR-P-04), task R3.

Every input is a frozen pydantic model that refuses unknown fields, a float, a NaN and a missing
field (nothing has a default), and carries the moment it describes in nanoseconds UTC of the
exchange-corrected clock (``as_of_utc_ns``): the engine measures every age against
``RiskInputs.now_utc_ns`` and never reads a clock (D-24). Something that is not known is ``None``,
never a default value: the engine rejects a risk-increasing intent whose input is ``None`` (plan
section 3, "UNKNOWN is never PASS"). Money and prices are ``Decimal``; every model is plain JSON
data, so ``risk_records.content_hash`` hashes the whole ``RiskInputs`` (the verdict's
``inputs_hash``).

What is here:

* ``InstrumentRiskSpec``: the filters of one contract of EITHER host (D-12; Phase 2's
  ``InstrumentSpec`` is USD-M only and ``ContractRecord`` has no quantity limits). The model has no
  field for ``maintMarginPercent`` or ``requiredMarginPercent``: the documentation says to ignore
  them (D-11), so nothing reads them.
* Leverage brackets (D-11): ``BracketTable`` with its ``BracketSource``. The signed reads move to
  Phase 5; until then ``SYNTHETIC_PAPER_BRACKETS`` is a labelled code constant that
  ``bracket_admissible`` admits on BACKTEST, SIMULATION and PAPER and NEVER on LIVE.
* ``FeeRates``; the account (``PoolBalance``, ``HeldPosition``, ``WorkingEntry``, ``AccountState``)
  and the reservations the engine holds (``ReservationView``); ``OperatingFacts``.
* The market of one symbol (``MarketFacts``): the mark, the last price, the data-quality verdict
  (``SymbolQuality``, a projection of the Phase 3 verdict whose ``gate_open`` is recorded and never
  trusted, D-16), the liquidity inputs of amendment 1 (``LiquidityFacts``: 24 h quote volume, the
  touch, the depth within 0.5% of the mid, the price impact of amendment 2), the statistics series
  (``SeriesCompleteness``, D-13), the TradFi sessions (``SessionSegment``, D-17) and the
  market-integrity flag of amendment 2 (``IntegrityFact``).
* ``TradeOutcome``, ``LiveAuthorization`` and ``RiskInputs``, which gathers them for one evaluation.

No I/O, no clock, no configuration value: the limits are ``risk_limits.RiskLimitSet``.
"""

from collections.abc import Callable, Iterable, Sequence
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    SessionGroup,
    UnderlyingKind,
    parse_symbol_status,
)
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    Asset,
    Identifier,
    MarginType,
    PositionDirection,
    RawText,
    Symbol,
    SymbolStatus,
)
from trader_domain.market_models import MAX_INT64, SessionType
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    GlobalVerdict,
    NoTradeCode,
    SymbolVerdict,
)
from trader_domain.risk_intent import (
    LiveStage,
    MarginPreference,
    RiskBook,
    Side,
    StrategyVersionId,
)
from trader_domain.risk_limits import LIMIT_LABEL, LeverageCap
from trader_domain.risk_records import ExactDecimal, Sha256Hex

# ---------------------------------------------------------------------------------------------
# Bounds and constants
# ---------------------------------------------------------------------------------------------

MAX_BRACKET_TIERS: Final = 64
"""Engineering bound, no document id: the most tiers one bracket table holds (LIVE 2026-10-15 the
longest USD-M bracket list had 10 tiers)."""
MAX_SUB_TYPES: Final = 16
"""Engineering bound, no document id: the most ``underlyingSubType`` labels kept for one symbol
(LIVE 2026-10-15: at most 2)."""
MAX_LABEL_CHARS: Final = 64
"""Engineering bound, no document id: the longest label or control text kept from the exchange."""
DEPTH_BAND_FRACTION: Final = Decimal("0.005")
"""Plan amendment 1: the visible depth of a side counts the levels within 0.5% of the mid price.
The measure is part of the definition of ``risk.limits.max_notional_share_of_depth``; the
composition root and the lab build ``DepthSample`` with it, so both see the same depth."""
SYNTHETIC_PAPER_LABEL: Final = LIMIT_LABEL
"""The label of every number of ``SYNTHETIC_PAPER_BRACKETS`` (plan section 5: "same label")."""
NO_POSITION_CONTROL: Final = "NONE"
"""``positionControlSide`` of a symbol without a position-risk control (LIVE 2026-10-15: every one
of the 905 USD-M symbols that send the filter)."""

_BPS: Final = Decimal(10_000)
_TWO: Final = Decimal(2)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_ARITHMETIC: Final = Context(prec=4 * DECIMAL_MAX_DIGITS, rounding=ROUND_HALF_EVEN)
"""Engineering bound, no document id: sums and products of numbers of at most
``DECIMAL_MAX_DIGITS`` digits are exact in it; a quotient is rounded at 160 digits. An explicit
context, never the global one (plan section 3)."""
_TRADE_ID: Final = r"^trd_[0-9A-HJKMNP-TV-Z]{26}$"
_INTENT_ID: Final = r"^ti_[0-9A-HJKMNP-TV-Z]{26}$"


# ---------------------------------------------------------------------------------------------
# Value types
# ---------------------------------------------------------------------------------------------


def _in_range(value: Decimal) -> Decimal:
    digits = len(value.as_tuple().digits)
    exponent = abs(value.adjusted()) if value else 0
    if digits > DECIMAL_MAX_DIGITS or exponent > DECIMAL_MAX_EXPONENT:
        raise ValueError("the number is out of the supported range")
    return value


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("must be greater than zero")
    return value


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("must not be negative")
    return value


def _open_unit(value: Decimal) -> Decimal:
    if not 0 < value < 1:
        raise ValueError("must lie in (0, 1)")
    return value


def _fee_rate(value: Decimal) -> Decimal:
    if not -1 < value < 1:
        raise ValueError("a fee rate lies in (-1, 1)")
    return value


Number = Annotated[ExactDecimal, AfterValidator(_in_range)]
"""A finite Decimal of either sign inside the bounds of the exchange models (a PnL, a balance)."""
Positive = Annotated[Number, AfterValidator(_positive)]
"""A price, a quantity or a size above zero."""
NotNegative = Annotated[Number, AfterValidator(_not_negative)]
"""An amount of zero or more."""
OpenUnit = Annotated[Number, AfterValidator(_open_unit)]
"""A ratio strictly between 0 and 1 (a maintenance margin rate, a band)."""
FeeRate = Annotated[Number, AfterValidator(_fee_rate)]
"""A fee as a fraction of notional; negative is a rebate."""
TimeNs = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
"""A moment in nanoseconds UTC of the exchange-corrected clock."""
TimeMs = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
"""A moment in milliseconds UTC as the exchange sends it."""
Count = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
TradeId = Annotated[StrictStr, Field(pattern=_TRADE_ID)]
"""A trade id ``trd_`` + ULID (GLOSSARY 2.13)."""
IntentId = Annotated[StrictStr, Field(pattern=_INTENT_ID)]
"""An intent id ``ti_`` + 26 Crockford base32 characters (GLOSSARY 2.13)."""
Reference = Annotated[StrictStr, Field(pattern=r"^[!-~]{1,128}$")]
"""A short printable reference (a reservation id, a confirmation id)."""


def _label(value: str) -> str:
    if not value or len(value) > MAX_LABEL_CHARS or not value.isprintable():
        raise ValueError("a label is printable text of 1 to 64 characters")
    return value


Label = Annotated[StrictStr, AfterValidator(_label)]
"""Exchange text kept as it was sent (a sub-type label, a control side)."""


class _Input(BaseModel):
    """Base of every input: frozen, no unknown field, no default, no float."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


def _distinct(values: Iterable[object], what: str) -> None:
    seen: set[object] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"{what} repeats")
        seen.add(value)


def _paired(first: object, second: object, what: str) -> None:
    if (first is None) != (second is None):
        raise ValueError(f"{what} come together")


# ---------------------------------------------------------------------------------------------
# Instrument filters (decision D-12)
# ---------------------------------------------------------------------------------------------

_FAMILIES_OF_VENUE: Final = MappingProxyType(
    {
        ContractVenue.USD_M: frozenset(
            {
                ContractFamily.CRYPTO_PERPETUAL,
                ContractFamily.QUARTERLY_DELIVERY,
                ContractFamily.TRADIFI_PERPETUAL,
                ContractFamily.UNKNOWN,
            }
        ),
        ContractVenue.COIN_M: frozenset(
            {
                ContractFamily.COIN_M_PERPETUAL,
                ContractFamily.COIN_M_DELIVERY,
                ContractFamily.UNKNOWN,
            }
        ),
    }
)
_DIRECTIONS: Final = frozenset({PositionDirection.LONG, PositionDirection.SHORT})


class InstrumentRiskSpec(_Input):
    """The filters of one contract of either host, as the risk engine reads them (decision D-12).

    ``tick`` is ``PRICE_FILTER.tickSize``; ``step``, ``min_qty`` and ``max_qty`` are ``LOT_SIZE``
    (a LIMIT order); the ``market_*`` three are ``MARKET_LOT_SIZE`` (a MARKET order: LIVE
    2026-10-15 BTCUSDT allows 1000 on a LIMIT and 120 on a MARKET order). ``min_notional`` is
    ``MIN_NOTIONAL.notional`` on USD-M and None on COIN-M, which has no such filter.
    ``contract_size`` is the USD value of one COIN-M contract (100 for BTC, 10 for the others) and
    None on USD-M (a linear contract is sized in its base asset). ``percent_price_up`` and
    ``_down`` are ``PERCENT_PRICE``; ``market_take_bound``, ``trigger_protect`` and
    ``liquidation_fee`` are the row fields of those names. ``underlying_sub_types`` keeps the
    ``underlyingSubType`` labels in the exchange's order. ``delivery_ms`` is ``deliveryDate`` (a
    far-future sentinel for a perpetual), ``onboard_ms`` is ``onboardDate``.
    ``position_control_side`` is ``POSITION_RISK_CONTROL.positionControlSide`` as sent, None when
    the row has no such filter (every COIN-M row, and 22 TRADING USD-M rows on 2026-10-15).
    ``status_raw`` is ``status`` (USD-M) or ``contractStatus`` (COIN-M) as sent; ``as_of_utc_ns``
    is when the listing was read.
    """

    symbol: Symbol
    venue: ContractVenue
    family: ContractFamily
    base_asset: Asset
    quote_asset: Asset
    margin_asset: Asset
    contract_size: Positive | None
    tick: Positive
    step: Positive
    min_qty: NotNegative
    max_qty: Positive
    market_step: Positive
    market_min_qty: NotNegative
    market_max_qty: Positive
    min_notional: NotNegative | None
    percent_price_up: Positive | None
    percent_price_down: Positive | None
    market_take_bound: NotNegative | None
    trigger_protect: NotNegative | None
    liquidation_fee: NotNegative | None
    underlying_type: UnderlyingKind
    underlying_sub_types: Annotated[tuple[Label, ...], Field(max_length=MAX_SUB_TYPES)] | None
    delivery_ms: TimeMs | None
    onboard_ms: TimeMs | None
    position_control_side: Label | None
    status_raw: RawText
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = [*self._venue_problems(), *self._filter_problems()]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _venue_problems(self) -> list[str]:
        problems: list[str] = []
        coin_m = self.venue is ContractVenue.COIN_M
        if self.family not in _FAMILIES_OF_VENUE[self.venue]:
            problems.append("the family does not belong to the venue")
        if coin_m != (self.contract_size is not None):
            problems.append("a contract size is given exactly for a COIN-M contract")
        if coin_m == (self.min_notional is not None):
            problems.append("a minimum notional is given exactly for a USD-M contract")
        if self.family.is_delivery and self.delivery_ms is None:
            problems.append("a delivery contract carries its delivery time")
        return problems

    def _filter_problems(self) -> list[str]:
        problems: list[str] = []
        if self.min_qty > self.max_qty:
            problems.append("min_qty is above max_qty")
        if self.market_min_qty > self.market_max_qty:
            problems.append("market_min_qty is above market_max_qty")
        up, down = self.percent_price_up, self.percent_price_down
        if (up is None) != (down is None):
            problems.append("percent_price_up and percent_price_down come together")
        elif up is not None and down is not None and not down < up:
            problems.append("percent_price_down is not below percent_price_up")
        return problems

    @property
    def status(self) -> SymbolStatus:
        """The trading status; UNKNOWN for text this code does not know (never TRADING)."""
        return parse_symbol_status(self.status_raw)

    @property
    def is_trading(self) -> bool:
        """True only for status TRADING (BX-DC-16: only TRADING allows an entry)."""
        return self.status is SymbolStatus.TRADING

    @property
    def is_inverse(self) -> bool:
        """True for a COIN-M contract: quoted in USD, sized in contracts, margined in the coin."""
        return self.venue is ContractVenue.COIN_M

    @property
    def session_group(self) -> SessionGroup:
        """The trading-schedule group of the underlying; NONE for coins, indexes and PREMARKET."""
        return self.underlying_type.session_group

    def entry_side_blocked(self, direction: PositionDirection) -> bool:
        """True when ``positionControlSide`` blocks a new entry in ``direction`` (plan task R3).

        ``NONE`` and an absent filter block nothing (the exchange sends no control for that
        symbol). ``LONG`` blocks long entries and ``SHORT`` short ones; any other text blocks both
        sides, because its meaning is unknown (the semantics of the filter are UNVERIFIED). A
        reduction is never judged here.

        Raises:
            ValueError: ``direction`` is FLAT.
        """
        if direction not in _DIRECTIONS:
            raise ValueError("an entry is LONG or SHORT")
        control = self.position_control_side
        if control is None or control == NO_POSITION_CONTROL:
            return False
        if control in _DIRECTIONS:
            return control == direction.value
        return True


class InstrumentRiskListing(_Input):
    """The instrument filters of one host, and the symbols whose row could not be read.

    A skipped symbol has no spec: the engine finds none and rejects an entry on it (fail closed),
    while the name still says that the exchange lists it.
    """

    venue: ContractVenue
    specs: tuple[InstrumentRiskSpec, ...]
    skipped_symbols: tuple[RawText, ...]
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _one_venue_one_spec_per_symbol(self) -> Self:
        if any(spec.venue is not self.venue for spec in self.specs):
            raise ValueError("every spec belongs to the venue of the listing")
        _distinct((spec.symbol for spec in self.specs), "a spec symbol")
        if {spec.symbol for spec in self.specs} & set(self.skipped_symbols):
            raise ValueError("a symbol is either read or skipped")
        return self

    def spec(self, symbol: str) -> InstrumentRiskSpec | None:
        """The spec of ``symbol``, or None when the listing has none."""
        return next((spec for spec in self.specs if spec.symbol == symbol), None)


# ---------------------------------------------------------------------------------------------
# Leverage brackets (decision D-11)
# ---------------------------------------------------------------------------------------------


class BracketBasis(StrEnum):
    """What a bracket tier bounds: the notional (USD-M) or a quantity (the real COIN-M brackets
    are base-asset quantities; plan section 5)."""

    NOTIONAL = "NOTIONAL"
    QUANTITY = "QUANTITY"


class BracketSource(StrEnum):
    """Where a bracket table comes from (decision D-11), most authoritative first."""

    SIGNED_READ = "SIGNED_READ"
    """``GET /fapi/v1/leverageBracket`` or ``/dapi/v2/leverageBracket`` (Phase 5, H5-09)."""
    CONTRACT_INFO_PUSH = "CONTRACT_INFO_PUSH"
    """The brackets of a ``!contractInfo`` event (Phase 5, H5-09)."""
    SYNTHETIC_PAPER = "SYNTHETIC_PAPER"
    """``SYNTHETIC_PAPER_BRACKETS``: a labelled code constant for BACKTEST, SIMULATION and PAPER."""


class BracketTier(_Input):
    """One tier: ``floor`` <= size < ``cap`` (a size at or above the last cap is not allowed),
    the maintenance margin rate, the maintenance amount ``cum`` and the highest leverage."""

    floor: NotNegative
    cap: Positive
    maint_margin_ratio: OpenUnit
    cum: NotNegative
    max_leverage: LeverageCap

    @model_validator(mode="after")
    def _floor_below_cap(self) -> Self:
        if not self.floor < self.cap:
            raise ValueError("a tier's floor lies below its cap")
        return self


class BracketTable(_Input):
    """The leverage brackets of one symbol from one source.

    The tiers start at zero and follow each other without a hole (a tier's floor is the cap of the
    one before it); the maintenance rate never falls and the leverage cap never rises from one
    tier to the next. A real table carries the moment it was read; the synthetic constant has no
    such moment (``as_of_utc_ns`` None) because it never ages. Whether ``cum`` continues across
    the floors is reported by task R4 (a warning), not refused here.
    """

    symbol: Symbol
    source: BracketSource
    basis: BracketBasis
    tiers: Annotated[tuple[BracketTier, ...], Field(min_length=1, max_length=MAX_BRACKET_TIERS)]
    as_of_utc_ns: TimeNs | None

    @model_validator(mode="after")
    def _contiguous(self) -> Self:
        if (self.as_of_utc_ns is None) != (self.source is BracketSource.SYNTHETIC_PAPER):
            raise ValueError("only the synthetic table has no read time")
        if self.tiers[0].floor != 0:
            raise ValueError("the first tier starts at zero")
        for before, after in pairwise(self.tiers):
            if after.floor != before.cap:
                raise ValueError("a tier starts where the one before it ends")
            if after.maint_margin_ratio < before.maint_margin_ratio:
                raise ValueError("the maintenance rate never falls from one tier to the next")
            if after.max_leverage > before.max_leverage:
                raise ValueError("the leverage cap never rises from one tier to the next")
        return self

    @property
    def max_size(self) -> Decimal:
        """The cap of the last tier: the size at and above which no position is allowed."""
        return self.tiers[-1].cap


def _tier(floor: str, cap: str, rate: str, cum: str, leverage: int) -> BracketTier:
    return BracketTier(
        floor=Decimal(floor),
        cap=Decimal(cap),
        maint_margin_ratio=Decimal(rate),
        cum=Decimal(cum),
        max_leverage=leverage,
    )


_USD_M_CRYPTO_TIERS: Final = (
    _tier("0", "50000", "0.010", "0", 20),
    _tier("50000", "250000", "0.020", "500", 10),
    _tier("250000", "1000000", "0.050", "8000", 5),
)
_TRADIFI_TIERS: Final = (
    _tier("0", "25000", "0.050", "0", 10),
    _tier("25000", "100000", "0.100", "1250", 5),
)
_COIN_M_TIERS: Final = (_tier("0", "50000", "0.010", "0", 20),)

SYNTHETIC_PAPER_BRACKETS: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: _USD_M_CRYPTO_TIERS,
        ContractFamily.QUARTERLY_DELIVERY: _USD_M_CRYPTO_TIERS,
        ContractFamily.TRADIFI_PERPETUAL: _TRADIFI_TIERS,
        ContractFamily.COIN_M_PERPETUAL: _COIN_M_TIERS,
        ContractFamily.COIN_M_DELIVERY: _COIN_M_TIERS,
    }
)
"""The synthetic paper brackets of plan section 5, per family, on a NOTIONAL basis in USD.

Every number is a "proposed default, not financial advice, to be calibrated"
(``SYNTHETIC_PAPER_LABEL``), for BACKTEST, SIMULATION and PAPER only. USD-M crypto (perpetual and
quarterly): 0 to 50,000 at 1.0% and 20x, to 250,000 at 2.0% (cum 500) and 10x, to 1,000,000 at
5.0% (cum 8,000) and 5x, nothing above; each ``cum`` is ``cum_(n-1) + floor_n x (MMR_n -
MMR_(n-1))`` (DERIVED). The first rate is about 2.5 times Binance's BTC first tier (a higher rate
puts the liquidation estimate nearer the entry, the safe side). TradFi: to 25,000 at 5.0% and 10x,
to 100,000 at 10.0% (cum 1,250) and 5x. COIN-M: one tier to 50,000 USD of contract value at 1.0%
and 20x (a paper approximation; the real COIN-M brackets are base-asset quantities, read signed in
Phase 5)."""

SYNTHETIC_BRACKET_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER})
"""The books that may size on ``SYNTHETIC_PAPER_BRACKETS`` (decision D-11): never LIVE."""

_SOURCE_RANK: Final = MappingProxyType(
    {
        BracketSource.SIGNED_READ: 0,
        BracketSource.CONTRACT_INFO_PUSH: 1,
        BracketSource.SYNTHETIC_PAPER: 2,
    }
)


def synthetic_paper_table(symbol: str, family: ContractFamily) -> BracketTable | None:
    """The synthetic paper table of ``family`` for ``symbol``; None for the UNKNOWN family."""
    tiers = SYNTHETIC_PAPER_BRACKETS.get(family)
    if tiers is None:
        return None
    return BracketTable(
        symbol=symbol,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.NOTIONAL,
        tiers=tiers,
        as_of_utc_ns=None,
    )


def bracket_admissible(book: RiskBook, table: BracketTable) -> bool:
    """True when ``book`` may size on ``table`` (decision D-11).

    A table the exchange gave (a signed read or a ``!contractInfo`` push) is admissible in every
    book; the synthetic paper table only in BACKTEST, SIMULATION and PAPER. A LIVE book with no
    admissible table gets ``RISK.CALC_FAILURE`` (plan task R10). How old a real table may be is
    the engine's check, not this one.
    """
    if table.source is BracketSource.SYNTHETIC_PAPER:
        return book in SYNTHETIC_BRACKET_BOOKS
    return True


def best_bracket_table(book: RiskBook, tables: Sequence[BracketTable]) -> BracketTable | None:
    """The table ``book`` sizes on among the candidates of one symbol, or None.

    Only admissible tables count. A table the exchange gave beats the synthetic one; among those
    the newest wins (a ``!contractInfo`` push after the last read is the newer word), and at the
    same moment the signed read wins over the push.

    Raises:
        ValueError: the candidates are not all of one symbol.
    """
    if len({table.symbol for table in tables}) > 1:
        raise ValueError("the candidate tables belong to one symbol")
    admissible = [table for table in tables if bracket_admissible(book, table)]
    if not admissible:
        return None
    real = [table for table in admissible if table.as_of_utc_ns is not None]
    if not real:
        return admissible[0]
    return min(
        real,
        key=lambda table: (-(table.as_of_utc_ns or 0), _SOURCE_RANK[table.source]),
    )


# ---------------------------------------------------------------------------------------------
# Fees
# ---------------------------------------------------------------------------------------------


class FeeRates(_Input):
    """The maker and taker fee of one symbol as fractions of notional (paper: the configuration
    ``paper.fee.*``; Phase 5: ``commissionRate``)."""

    symbol: Symbol
    maker_rate: FeeRate
    taker_rate: FeeRate
    as_of_utc_ns: TimeNs


# ---------------------------------------------------------------------------------------------
# The account
# ---------------------------------------------------------------------------------------------


class PoolBalance(_Input):
    """One margin pool: a venue and an asset (USDT, USDC, BTC, ...), as the account reports it.

    ``wallet_balance`` excludes unrealised PnL, ``margin_balance`` includes it and
    ``available_balance`` is what a new order may still use. Equity for sizing takes the smaller
    of wallet and margin balance per pool (plan task R7).
    """

    venue: ContractVenue
    asset: Asset
    wallet_balance: Number
    margin_balance: Number
    available_balance: Number


class HeldPosition(_Input):
    """One open position (one-way mode: one per symbol), with what the exchange says of it.

    ``quantity`` is the size without sign (base asset on USD-M, contracts on COIN-M);
    ``direction`` gives the sign. ``liquidation_price`` is the exchange's estimate, None when it
    reports none. ``isolated_wallet`` is the margin of an ISOLATED position and None under CROSSED.
    ``stop_price`` is the protective stop the program knows of, None when there is none (the
    engine then counts the stress loss as its risk, plan task R7). ``trade_ref`` is the program's
    trade, None for a position the program did not open.
    """

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    entry_price: Positive
    liquidation_price: Positive | None
    margin_type: MarginPreference
    leverage: LeverageCap
    isolated_wallet: Number | None
    margin_asset: Asset
    stop_price: Positive | None
    trade_ref: TradeId | None

    @model_validator(mode="after")
    def _wallet_of_isolated(self) -> Self:
        if (self.margin_type is MarginType.ISOLATED) != (self.isolated_wallet is not None):
            raise ValueError("an isolated wallet is given exactly for an ISOLATED position")
        return self


class WorkingEntryState(StrEnum):
    """What is known of a resting entry order: it works, or its state is not known (it counts
    against the open-position limit either way, plan task R7)."""

    WORKING = "WORKING"
    UNKNOWN = "UNKNOWN"


class WorkingEntry(_Input):
    """A resting LIMIT entry order that has not filled (yet): it may still add exposure."""

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    price: Positive
    stop_price: Positive | None
    client_order_id: Identifier
    trade_ref: TradeId | None
    state: WorkingEntryState


class ReservationView(_Input):
    """A reservation the engine made for an approved entry that has not reached the book yet.

    It counts against every cap like a position until it is released, filled or expired (plan
    task R11); ``dispatched`` is True once Phase 5 sent the order.
    """

    reservation_id: Reference
    intent_id: IntentId
    book: RiskBook
    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Positive
    entry_price: Positive
    stop_price: Positive
    margin_asset: Asset
    margin: Positive
    valid_until_utc_ns: TimeNs
    dispatched: StrictBool


class AccountState(_Input):
    """The account of a book at one moment (hand-off H5-04): pools, positions, working entries.

    ``durable`` is True for an account that outlives the process (a real exchange account or the
    Phase 13 paper ledger): its risk state must be RESTORED before an entry (decision D-01).
    ``reconciled`` is True when the account matches the exchange. ``multi_assets``, ``dual_side``
    and ``api_trading_locked`` are the account modes and the ``apiTradingStatus`` lock; None is
    not known (the engine then refuses entries).
    """

    as_of_utc_ns: TimeNs
    durable: StrictBool
    reconciled: StrictBool
    pools: tuple[PoolBalance, ...]
    positions: tuple[HeldPosition, ...]
    working_entries: tuple[WorkingEntry, ...]
    multi_assets: StrictBool | None
    dual_side: StrictBool | None
    api_trading_locked: StrictBool | None

    @model_validator(mode="after")
    def _one_of_each(self) -> Self:
        _distinct(((pool.venue, pool.asset) for pool in self.pools), "a margin pool")
        _distinct((position.symbol for position in self.positions), "a position symbol")
        _distinct((entry.client_order_id for entry in self.working_entries), "a client order id")
        return self

    def position(self, symbol: str) -> HeldPosition | None:
        """The open position on ``symbol``, or None when the book is flat there."""
        return next((item for item in self.positions if item.symbol == symbol), None)

    def pool(self, venue: ContractVenue, asset: str) -> PoolBalance | None:
        """The margin pool of ``asset`` on ``venue``, or None when the account has none."""
        return next(
            (item for item in self.pools if item.venue is venue and item.asset == asset), None
        )


class ReconciliationStatus(StrEnum):
    """Where the reconciliation with the exchange stands (RECONCILIATION.md)."""

    CLEAN = "CLEAN"
    PENDING = "PENDING"
    FAILED = "FAILED"


class OperatingFacts(_Input):
    """The state of the machine around the engine; each fact maps to a no-trade code (plan R10).

    None is not known, which the engine reads as failing. ``live_lock_passed`` is the software
    live lock (``phase.live_requires``, decision D-15).
    """

    as_of_utc_ns: TimeNs
    ai_available: StrictBool | None
    network_down: StrictBool | None
    exchange_degraded: StrictBool | None
    exchange_inconsistent: StrictBool | None
    reconciliation: ReconciliationStatus | None
    unknown_position_symbols: tuple[Symbol, ...]
    clock_usable: StrictBool | None
    db_ok: StrictBool | None
    audit_ok: StrictBool | None
    withdrawal_permission_detected: StrictBool | None
    malformed_ai_response: StrictBool | None
    live_lock_passed: StrictBool | None

    @model_validator(mode="after")
    def _distinct_symbols(self) -> Self:
        _distinct(self.unknown_position_symbols, "an unknown position symbol")
        return self


# ---------------------------------------------------------------------------------------------
# Market facts of one symbol
# ---------------------------------------------------------------------------------------------


class MarkSample(_Input):
    """The mark and index price of a symbol with its funding (``premiumIndex``, ``markPrice``).

    ``funding_rate`` is signed and None when the exchange sent none; ``next_funding_ms`` is 0 for
    a delivery contract (it pays no funding).
    """

    mark_price: Positive
    index_price: Positive
    funding_rate: Number | None
    next_funding_ms: TimeMs
    as_of_utc_ns: TimeNs


class SymbolQuality(_Input):
    """The data-quality verdict of one symbol as the engine reads it (decision D-16).

    A projection of Phase 3's ``SymbolVerdict``: ``gate_open`` is kept for the record and NEVER
    trusted (the engine recomputes the gate from ``state`` and the global state), ``ntc_codes``
    pass through verbatim, ``as_of_utc_ns`` is when the verdict was made (its age is checked
    against ``risk.inv.verdict_max_age_ms``).
    """

    symbol: Symbol
    state: DataState
    excluded: StrictBool
    provisional: StrictBool
    gate_open: StrictBool
    book_judged: StrictBool
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_utc_ns: TimeNs

    @classmethod
    def of(cls, verdict: SymbolVerdict, *, as_of_utc_ns: int) -> Self:
        """The projection of ``verdict``, made at ``as_of_utc_ns`` (the caller converts the
        verdict's monotonic reading with its clock state)."""
        return cls(
            symbol=verdict.symbol,
            state=verdict.state,
            excluded=verdict.excluded,
            provisional=verdict.provisional,
            gate_open=verdict.gate_open,
            book_judged=verdict.book_judged,
            ntc_codes=verdict.ntc_codes,
            as_of_utc_ns=as_of_utc_ns,
        )


class GlobalQuality(_Input):
    """The data-quality verdict of the whole feed as the engine reads it (decision D-16)."""

    state: GlobalState
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_utc_ns: TimeNs

    @classmethod
    def of(cls, verdict: GlobalVerdict, *, as_of_utc_ns: int) -> Self:
        """The projection of ``verdict``, made at ``as_of_utc_ns``."""
        return cls(state=verdict.state, ntc_codes=verdict.ntc_codes, as_of_utc_ns=as_of_utc_ns)


class SeriesCompleteness(_Input):
    """What the closed-bar series of one symbol and timeframe holds (decision D-13).

    The L0 counterpart of the hub's ``SeriesCoverage``: the number of closed bars, the open time of
    the oldest and the newest, the number of known gaps and whether the store says the history is
    incomplete. The forming bar is never part of a series.
    """

    symbol: Symbol
    timeframe: Timeframe
    bar_count: Count
    first_open_ms: TimeMs | None
    last_open_ms: TimeMs | None
    gap_count: Count
    incomplete: StrictBool
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        first, last = self.first_open_ms, self.last_open_ms
        _paired(first, last, "first_open_ms and last_open_ms")
        if (self.bar_count == 0) != (first is None):
            raise ValueError("an empty series has no open times and a series with bars has both")
        if first is not None and last is not None:
            if first > last:
                raise ValueError("first_open_ms is after last_open_ms")
            for moment in (first, last):
                if bucket_open_ms(moment, self.timeframe) != moment:
                    raise ValueError("an open time lies on a bar boundary of the timeframe")
        return self

    @property
    def complete(self) -> bool:
        """True when the series has bars, no known gap and a complete history."""
        return self.bar_count > 0 and self.gap_count == 0 and not self.incomplete


class TopSample(_Input):
    """The best bid and ask of a symbol (the touch) at one moment."""

    best_bid: Positive
    best_ask: Positive
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _not_crossed(self) -> Self:
        if not self.best_bid < self.best_ask:
            raise ValueError("the best bid lies below the best ask")
        return self

    @property
    def mid_price(self) -> Decimal:
        """The middle of the touch, exact."""
        return _ARITHMETIC.divide(_ARITHMETIC.add(self.best_bid, self.best_ask), _TWO)

    @property
    def spread_bps(self) -> Decimal:
        """The spread in basis points of the mid price, rounded at 160 digits (for display)."""
        return _ARITHMETIC.divide(
            _ARITHMETIC.multiply(_TWO * _BPS, _ARITHMETIC.subtract(self.best_ask, self.best_bid)),
            _ARITHMETIC.add(self.best_ask, self.best_bid),
        )

    def spread_above(self, limit_bps: Decimal) -> bool:
        """True when the spread is wider than ``limit_bps`` basis points of the mid, exactly.

        ``(ask - bid) / mid x 10000 > limit`` is compared as ``20000 x (ask - bid) > limit x
        (ask + bid)``, without a rounded quotient.
        """
        ask, bid = self.best_ask, self.best_bid
        width = _ARITHMETIC.multiply(_TWO * _BPS, _ARITHMETIC.subtract(ask, bid))
        return width > _ARITHMETIC.multiply(limit_bps, _ARITHMETIC.add(ask, bid))


class DepthSample(_Input):
    """The visible depth of each side within a band of the mid price (plan amendment 1, D-13).

    ``band_fraction`` is the band (``DEPTH_BAND_FRACTION``, 0.5%); the bid side counts the levels
    at or above ``mid x (1 - band)``, the ask side those at or below ``mid x (1 + band)``.
    Quantities are in the contract's unit (base asset on USD-M, contracts on COIN-M); notionals in
    the quote currency, for COIN-M in USD (contracts x contract size). ``*_complete`` is False when
    the sample does not reach the band's edge on that side: the true depth is then at least the
    value given (a cap built on it errs on the small side). Built with ``depth_sample``.
    """

    symbol: Symbol
    best_bid: Positive
    best_ask: Positive
    band_fraction: OpenUnit
    bid_quantity: NotNegative
    ask_quantity: NotNegative
    bid_notional: NotNegative
    ask_notional: NotNegative
    bid_complete: StrictBool
    ask_complete: StrictBool
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _not_crossed(self) -> Self:
        if not self.best_bid < self.best_ask:
            raise ValueError("the best bid lies below the best ask")
        return self


type DepthLevel = tuple[Decimal, Decimal]
"""One level: price and quantity, as ``order_book.Level``."""
type _Edge = Callable[[Decimal], bool]


def _usable(value: object) -> bool:
    """True for a finite Decimal above zero inside the bounds of the exchange models."""
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        return False
    try:
        _in_range(value)
    except ValueError:
        return False
    return True


def _side_ordered(levels: Sequence[tuple[object, object]], *, descending: bool) -> bool:
    if not all(_usable(price) and _usable(quantity) for price, quantity in levels):
        return False
    prices = [price for price, _ in levels if isinstance(price, Decimal)]
    return all((a > b) if descending else (a < b) for a, b in pairwise(prices))


def _band_sum(
    levels: Sequence[DepthLevel], inside: _Edge, contract_size: Decimal | None
) -> tuple[Decimal, Decimal, bool]:
    quantity = _ZERO
    notional = _ZERO
    reached_edge = False
    for price, level_quantity in levels:
        if not inside(price):
            reached_edge = True
            break
        quantity = _ARITHMETIC.add(quantity, level_quantity)
        value = (
            _ARITHMETIC.multiply(level_quantity, contract_size)
            if contract_size is not None
            else _ARITHMETIC.multiply(price, level_quantity)
        )
        notional = _ARITHMETIC.add(notional, value)
    return quantity, notional, reached_edge


def depth_sample(  # noqa: PLR0913 - the levels of both sides and how far each is known
    symbol: str,
    as_of_utc_ns: int,
    bids: Sequence[DepthLevel],
    asks: Sequence[DepthLevel],
    *,
    bids_whole: bool,
    asks_whole: bool,
    band_fraction: Decimal,
    contract_size: Decimal | None,
) -> DepthSample | None:
    """The depth within ``band_fraction`` of the mid price, from the levels of a book or snapshot.

    ``bids`` are listed best first (descending prices) and ``asks`` best first (ascending), every
    quantity positive; ``bids_whole`` / ``asks_whole`` say that the side holds every level the
    book has (a snapshot that returned fewer levels than it asked for, ``order_book``), so nothing
    exists beyond the last one. ``contract_size`` is the COIN-M contract size (notional in USD) and
    None for a linear contract (notional = price x quantity). The result is None when a side is
    empty or the book is crossed: the depth is then not known (an entry is refused with
    ``RISK.LIQUIDITY_UNKNOWN``).

    Raises:
        ValueError: a side is not ordered best first, holds a level that is not a positive finite
            Decimal pair, the band does not lie in (0, 1), or the contract size is not positive.
    """
    if not _side_ordered(bids, descending=True) or not _side_ordered(asks, descending=False):
        raise ValueError("each side is listed best first with positive finite levels")
    band: object = band_fraction
    if not _usable(band) or not band_fraction < _ONE:
        raise ValueError("the band is a Decimal in (0, 1)")
    if contract_size is not None and not _usable(contract_size):
        raise ValueError("the contract size is a positive Decimal")
    if not bids or not asks or not bids[0][0] < asks[0][0]:
        return None
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = _ARITHMETIC.divide(_ARITHMETIC.add(best_bid, best_ask), _TWO)
    lower = _ARITHMETIC.multiply(mid, _ARITHMETIC.subtract(_ONE, band_fraction))
    upper = _ARITHMETIC.multiply(mid, _ARITHMETIC.add(_ONE, band_fraction))
    bid_quantity, bid_notional, bid_edge = _band_sum(bids, lambda p: p >= lower, contract_size)
    ask_quantity, ask_notional, ask_edge = _band_sum(asks, lambda p: p <= upper, contract_size)
    return DepthSample(
        symbol=symbol,
        best_bid=best_bid,
        best_ask=best_ask,
        band_fraction=band_fraction,
        bid_quantity=bid_quantity,
        ask_quantity=ask_quantity,
        bid_notional=bid_notional,
        ask_notional=ask_notional,
        bid_complete=bid_edge or bids_whole,
        ask_complete=ask_edge or asks_whole,
        as_of_utc_ns=as_of_utc_ns,
    )


class VolumeSample(_Input):
    """The traded quote volume of the last 24 hours, in the quote currency (COIN-M: USD)."""

    quote_volume_24h: NotNegative
    as_of_utc_ns: TimeNs


class PriceImpact(_Input):
    """A price-impact coefficient of a symbol (plan amendment 2; a Kyle-lambda style measure).

    The expected adverse move of the price, as a fraction of the price, per 1,000,000 units of
    quote notional taken from the book, estimated over ``window_s`` seconds. It may only lower a
    size; a missing or stale one leaves the decision to the liquidity rules of amendment 1.
    """

    fraction_per_million_notional: NotNegative
    window_s: Annotated[StrictInt, Field(ge=1)]
    as_of_utc_ns: TimeNs


class LiquiditySource(StrEnum):
    """Where the liquidity inputs come from (hand-off H-5 of the Phase 12-13 plan)."""

    MARKET_VIEW = "MARKET_VIEW"
    """Measured by the Phase 3 hub on the live market."""
    LIQUIDITY_PROXY = "LIQUIDITY_PROXY"
    """Estimated by the lab for history without a book: BACKTEST and SIMULATION only."""


PROXY_LIQUIDITY_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION})
"""The books that may decide on a ``LIQUIDITY_PROXY`` (hand-off H-5): never PAPER or LIVE."""


def liquidity_input_admissible(book: RiskBook, source: LiquiditySource) -> bool:
    """True when ``book`` may decide on liquidity inputs from ``source`` (hand-off H-5).

    Measured inputs are admissible everywhere; the lab's proxy only in BACKTEST and SIMULATION.
    On PAPER and LIVE an entry on proxy inputs is refused with ``RISK.LIQUIDITY_UNKNOWN``.
    """
    if source is LiquiditySource.LIQUIDITY_PROXY:
        return book in PROXY_LIQUIDITY_BOOKS
    return True


class LiquidityFacts(_Input):
    """The liquidity inputs of one symbol (plan amendment 1; price impact of amendment 2).

    Each part is None when it is not known; a missing or stale part refuses an entry
    (``RISK.LIQUIDITY_UNKNOWN``). The listing cooldown reads ``InstrumentRiskSpec.onboard_ms``
    (the same ``onboardDate`` the hub's listing holds).
    """

    symbol: Symbol
    source: LiquiditySource
    volume: VolumeSample | None
    top: TopSample | None
    depth: DepthSample | None
    impact: PriceImpact | None

    @model_validator(mode="after")
    def _one_symbol(self) -> Self:
        if self.depth is not None and self.depth.symbol != self.symbol:
            raise ValueError("the depth sample belongs to another symbol")
        return self


class SessionSegment(_Input):
    """One segment of the trading schedule of an underlying's market group (decision D-17):
    ``start_ms`` <= moment < ``end_ms``."""

    group: SessionGroup
    session_type: SessionType
    start_ms: TimeMs
    end_ms: TimeMs

    @model_validator(mode="after")
    def _well_formed(self) -> Self:
        if self.group is SessionGroup.NONE:
            raise ValueError("a segment belongs to one of the six schedule groups")
        if not self.start_ms < self.end_ms:
            raise ValueError("a segment starts before it ends")
        return self

    @property
    def is_no_trading(self) -> bool:
        """True when the underlying market is closed in this segment."""
        return self.session_type is SessionType.NO_TRADING

    def contains(self, moment_ms: int) -> bool:
        """True when ``start_ms <= moment_ms < end_ms``."""
        return self.start_ms <= moment_ms < self.end_ms


def session_at(segments: Sequence[SessionSegment], moment_ms: int) -> SessionSegment | None:
    """The one segment that contains ``moment_ms``, or None when none or more than one does (an
    ambiguous schedule is not guessed at; the engine reads None as a closed session, D-17)."""
    found = [segment for segment in segments if segment.contains(moment_ms)]
    return found[0] if len(found) == 1 else None


class IntegrityFact(_Input):
    """The market-integrity verdict of one symbol (plan amendment 2): ``flagged`` closes entries.

    Its producer is a later Phase 3 extension (a cancel-to-fill estimate); until it exists the
    gate is inactive by a HUMAN-owned configuration row and no fact is supplied.
    """

    symbol: Symbol
    flagged: StrictBool
    as_of_utc_ns: TimeNs


class MarketFacts(_Input):
    """Everything the engine reads about the market of one symbol.

    ``mark`` and the ``last_price`` (with its moment) are None when not known; ``quality`` is
    always given (the hub never returns no verdict); ``series`` is the statistics series (1h);
    ``sessions`` are the schedule segments of the underlying's group around now, with the moment
    the schedule was read, both None when not supplied (a crypto underlying has no schedule);
    ``integrity`` is None while its producer does not exist.
    """

    symbol: Symbol
    mark: MarkSample | None
    last_price: Positive | None
    last_price_as_of_utc_ns: TimeNs | None
    quality: SymbolQuality
    liquidity: LiquidityFacts
    series: SeriesCompleteness | None
    sessions: tuple[SessionSegment, ...] | None
    sessions_as_of_utc_ns: TimeNs | None
    integrity: IntegrityFact | None

    @model_validator(mode="after")
    def _one_symbol(self) -> Self:
        _paired(self.last_price, self.last_price_as_of_utc_ns, "last_price and its moment")
        _paired(self.sessions, self.sessions_as_of_utc_ns, "sessions and their moment")
        parts = [self.quality.symbol, self.liquidity.symbol]
        parts += [part.symbol for part in (self.series, self.integrity) if part is not None]
        if any(symbol != self.symbol for symbol in parts):
            raise ValueError("a part of the market facts belongs to another symbol")
        if self.sessions is not None:
            starts = [(segment.start_ms, segment.end_ms) for segment in self.sessions]
            if starts != sorted(starts) or len({s.group for s in self.sessions}) > 1:
                raise ValueError("the segments are of one group, in time order")
        return self


# ---------------------------------------------------------------------------------------------
# Outcomes, the live authorization and the whole input
# ---------------------------------------------------------------------------------------------


class TradeOutcome(_Input):
    """A closed trade of a book: what it risked and what it gave, in R and in money.

    ``r_net`` is the net result in units of the planned risk (fees and funding included); a value
    below zero is a loss. ``risk_fraction`` is the planned loss at the stop as a share of equity at
    entry. The Kelly cap, the loss streak and the re-entry clip read these (plan tasks R6, R8).
    """

    trade_ref: TradeId
    book: RiskBook
    strategy_version_id: StrategyVersionId
    symbol: Symbol
    direction: Side
    quantity: Positive
    risk_fraction: Positive
    r_net: Number
    pnl_net: Number
    opened_utc_ns: TimeNs
    closed_utc_ns: TimeNs

    @model_validator(mode="after")
    def _closed_after_opened(self) -> Self:
        if self.closed_utc_ns < self.opened_utc_ns:
            raise ValueError("a trade closes after it opens")
        return self

    @property
    def is_loss(self) -> bool:
        """True when the trade lost (``r_net`` below zero; breakeven is not a loss)."""
        return self.r_net < 0


class LiveAuthorization(_Input):
    """The user's M§77 LIVE TRADING CONFIRMATION as the engine reads it (decision D-15).

    It binds the hash of a LIVE_CONFIRMED limit set; a LIVE entry needs it, the software live lock
    and a current set that is tighter than or equal to the bound one on every key. Phase 5 records
    it; nothing in Phase 4 makes one.
    """

    confirmation_id: Reference
    limit_set_hash: Sha256Hex
    stage: LiveStage
    confirmed_utc_ns: TimeNs


class RiskInputs(_Input):
    """Everything one evaluation reads besides the intent, the limits and the bars (plan R3).

    ``now_utc_ns`` is the evaluation moment of the exchange-corrected clock (the only time the
    engine knows). ``account`` is None when the account could not be read. Instruments, brackets,
    fees and market facts cover the candidate symbol and every symbol of the book; a symbol with
    no entry is not known (the engine rejects an entry that needs it). The closed bars go to the
    statistics stage separately (plan section 2).
    """

    book: RiskBook
    now_utc_ns: TimeNs
    account: AccountState | None
    operating: OperatingFacts
    global_quality: GlobalQuality
    instruments: tuple[InstrumentRiskSpec, ...]
    brackets: tuple[BracketTable, ...]
    fees: tuple[FeeRates, ...]
    markets: tuple[MarketFacts, ...]
    reservations: tuple[ReservationView, ...]
    outcomes: tuple[TradeOutcome, ...]
    live_authorization: LiveAuthorization | None

    @model_validator(mode="after")
    def _one_per_symbol(self) -> Self:
        _distinct((spec.symbol for spec in self.instruments), "an instrument symbol")
        _distinct((rates.symbol for rates in self.fees), "a fee symbol")
        _distinct((facts.symbol for facts in self.markets), "a market symbol")
        _distinct(
            ((table.symbol, table.source) for table in self.brackets), "a bracket table source"
        )
        _distinct((item.reservation_id for item in self.reservations), "a reservation id")
        _distinct((item.trade_ref for item in self.outcomes), "an outcome trade")
        if any(item.book is not self.book for item in self.reservations):
            raise ValueError("every reservation belongs to the book of the inputs")
        if any(item.book is not self.book for item in self.outcomes):
            raise ValueError("every outcome belongs to the book of the inputs")
        return self

    def instrument(self, symbol: str) -> InstrumentRiskSpec | None:
        """The instrument filters of ``symbol``, or None."""
        return next((spec for spec in self.instruments if spec.symbol == symbol), None)

    def market(self, symbol: str) -> MarketFacts | None:
        """The market facts of ``symbol``, or None."""
        return next((facts for facts in self.markets if facts.symbol == symbol), None)

    def fee_rates(self, symbol: str) -> FeeRates | None:
        """The fees of ``symbol``, or None."""
        return next((rates for rates in self.fees if rates.symbol == symbol), None)

    def bracket_tables(self, symbol: str) -> tuple[BracketTable, ...]:
        """Every bracket table of ``symbol`` (one per source); ``best_bracket_table`` chooses."""
        return tuple(table for table in self.brackets if table.symbol == symbol)
