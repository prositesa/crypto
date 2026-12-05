"""What the risk engine reads: instruments, brackets, fees, the account, the market (L0).

Owner document: RISK_PORTFOLIO.md section 2 (the inputs of a verdict), RK-10 (a verdict replays from
    its record); research/binance.md BX-FLT-01 to BX-FLT-04 (``exchangeInfo`` filters), BX-ACC-03
    and BX-ACC-06 (positions, margin type, leverage, isolated wallet); MARKET_INTELLIGENCE.md MI-Q
    (data quality); the Phase 4 plan of 2026-10-15 (task R3; decisions D-01, D-11, D-12, D-13,
    D-16, D-17 and D-24; amendment 1 (liquidity inputs), amendment 2 (price impact and the
    market-integrity input) and the hand-off H-5 of amendment 4); the multi-venue plan of
    2026-10-16 (.cache/mv-design/PLAN.md section 4.4 and task MV1; P4 AMENDMENT 5: "nothing is
    keyed by a bare symbol"); the Kraken plan of 2026-10-16 (.cache/kr-design/PLAN.md section 4.4
    and task KR1; P4 AMENDMENT 10).
Filled in: Phase 4 (AR-P-04), task R3; multi-venue task MV1 keyed every per-instrument fact by
    ``venues.InstrumentKey`` (listing segment and symbol), made the instrument rules one TOTAL
    per-segment table, split the account and the operating facts per venue (``AccountState`` per
    ``VenueId`` with its ``AccountModes``, ``VenueOperatingFacts``), and added
    ``VenueAuthorization`` and ``venue_binding_code``; the chunk-B residual of hand-off H-5 added
    ``authority_admissible`` beside ``liquidity_input_admissible``. Kraken task KR1 gave the
    KRAKEN_PF segment its rule (crypto perpetuals, the minimum quantity is the step, one USD pool),
    gave ``AccountModes`` the two modes of a multi-collateral wallet (``unified_wallet``,
    ``pnl_usd_symbols``) and ``AccountState.modes_supported``, and gave ``RiskInputs`` the
    settlement quote and the basis state (``settlement``, ``basis``).

LEGACY BYTES (Kraken task KR1): ``AccountModes.unified_wallet`` and ``.pnl_usd_symbols`` and
``RiskInputs.settlement`` and ``.basis`` are the only fields with a default: None, and a None is
left out of the model's dump. So the inputs of a book without Kraken hash exactly as before (every
P4 golden byte-identical, plan check MVP-7), and a stored record written before KR1 reads back.
None means "not known" there too: the engine refuses what needs the value (an entry on a venue
whose account reports these modes), and every reader of the basis treats None as UNKNOWN.
P5 E15 adds ``RiskInputs.native_paper`` under the same rule: None (no native PAPER source) is left
out, so the inputs of every book without a native PAPER account hash and read back exactly as
before, and a native PAPER account requires its source (``_native_paper_originals``). The new
``PaperAccountState`` has no legacy bytes, so every field of it is required.

Phase 10 OP2 appends optional, omitted-when-absent fast_use and per-side DepthFact inputs.
Absent means UNKNOWN; existing native PAPER inputs and their validation remain unchanged.

THE KEY (multi-venue task MV1): the USD-M segment and Bybit both list ``BTCUSDT``, so a symbol alone
names no instrument. Every per-instrument input carries its listing segment (the field ``venue``,
a ``ContractVenue``) beside its ``symbol``, its ``key`` is the ``InstrumentKey`` of the two, every
uniqueness rule is over that key and every accessor of ``RiskInputs`` takes one. The account is
one per venue (one key, one wallet, one reconciliation): ``RiskInputs.accounts`` holds at most one
``AccountState`` per ``VenueId``, and an account holds only pools, positions and entries of its own
venue's segments.

Every input is a frozen pydantic model that refuses unknown fields, a float, a NaN and a missing
field (nothing has a default), and carries the moment it describes in nanoseconds UTC of the
exchange-corrected clock (``as_of_utc_ns``): the engine measures every age against
``RiskInputs.now_utc_ns`` and never reads a clock (D-24). Something that is not known is ``None``,
never a default value: the engine rejects a risk-increasing intent whose input is ``None`` (plan
section 3, "UNKNOWN is never PASS"). Money and prices are ``Decimal``; every model is plain JSON
data, so ``risk_records.content_hash`` hashes the whole ``RiskInputs`` (the verdict's
``inputs_hash``).

What is here:

* ``InstrumentRiskSpec``: the filters of one contract of any listing segment (D-12; Phase 2's
  ``InstrumentSpec`` is USD-M only and ``ContractRecord`` has no quantity limits), with the unit of
  its quantity and, for an OKX swap, its contract value. The model has no field for
  ``maintMarginPercent`` or ``requiredMarginPercent``: the documentation says to ignore them
  (D-11), so nothing reads them.
* Leverage brackets (D-11): ``BracketTable`` with its ``BracketSource``. The signed reads move to
  Phase 5; until then ``SYNTHETIC_PAPER_BRACKETS`` is a labelled code constant that
  ``bracket_admissible`` admits on BACKTEST, SIMULATION and PAPER and NEVER on LIVE.
* ``FeeRates``; the account of one venue (``PoolBalance``, ``HeldPosition``, ``WorkingEntry``,
  ``AccountModes``, ``AccountState``) and the reservations the engine holds
  (``ReservationView``); the global ``OperatingFacts`` and the ``VenueOperatingFacts`` of each
  venue; the per-venue authorization ``VenueAuthorization`` (``vau_``).
* The market of one symbol (``MarketFacts``): the mark, the last price, the data-quality verdict
  (``SymbolQuality``, a projection of the Phase 3 verdict whose ``gate_open`` is recorded and never
  trusted, D-16), the liquidity inputs of amendment 1 (``LiquidityFacts``: 24 h quote volume, the
  touch, the depth within 0.5% of the mid, the price impact of amendment 2), the statistics series
  (``SeriesCompleteness``, D-13), the TradFi sessions (``SessionSegment``, D-17) and the
  market-integrity flag of amendment 2 (``IntegrityFact``).
* ``TradeOutcome``, ``LiveAuthorization`` and ``RiskInputs``, which gathers them for one evaluation,
  and ``venue_binding_code``: a trade stays on the segment it was first reserved on.

No I/O, no clock, no configuration value: the limits are ``risk_limits.RiskLimitSet``.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from functools import cache
from itertools import pairwise
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Final, Literal, Self, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    FieldSerializationInfo,
    PrivateAttr,
    SerializerFunctionWrapHandler,
    StrictBool,
    StrictInt,
    StrictStr,
    TypeAdapter,
    field_serializer,
    field_validator,
    model_validator,
)

from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    SessionGroup,
    UnderlyingKind,
    parse_symbol_status,
    quantity_unit_of,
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
from trader_domain.financial_job_scope import once_by_bytes
from trader_domain.market_models import MAX_INT64, SessionType
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    GlobalVerdict,
    NoTradeCode,
    SymbolVerdict,
)
from trader_domain.paper_cash import PaperCashAmount, asset_dimensions
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    ENTRY_ACTIONS,
    NEW_TRADE,
    AuthorityKind,
    LiveStage,
    MarginPreference,
    ReferenceSymbol,
    RiskBook,
    Side,
    StrategyVersionId,
    TradeIntent,
)
from trader_domain.risk_limits import LIMIT_LABEL, LeverageCap
from trader_domain.risk_records import ExactDecimal, Sha256Hex, content_hash
from trader_domain.settlement import BasisState, SettlementAsset, SettlementQuote
from trader_domain.venues import (
    SEGMENTS_OF,
    VENUE_DESCRIPTORS,
    CoinKey,
    CredentialKind,
    InstrumentKey,
    MarginModel,
    VenueId,
    margin_model_of,
    venue_of,
)

if TYPE_CHECKING:
    from trader_domain.exec_machine import TradeRecord
    from trader_domain.paper_financial import PaperFinancialCut as _OriginalCut
    from trader_domain.paper_financial import PaperFinancialPolicy as _OriginalPolicy
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_reservations import ReservationLedger

# ---------------------------------------------------------------------------------------------
# Bounds and constants
# ---------------------------------------------------------------------------------------------

MAX_BRACKET_TIERS: Final = 128
"""Engineering resource bound (MV8): the saved OKX BTC table has99 tiers; the longest
USD-M capture had10. This bounds schema memory, not a financial risk ceiling.
"""
MAX_SUB_TYPES: Final = 16
"""Engineering bound, no document id: the most ``underlyingSubType`` labels kept for one symbol
(LIVE 2026-10-15: at most 2)."""
MAX_LABEL_CHARS: Final = 64
"""Engineering bound, no document id: the longest label or control text kept from the exchange."""
DEPTH_BAND_FRACTION: Final = Decimal("0.005")
"""Plan amendment 1: the visible depth of a side counts the levels within 0.5% of the mid price.
The measure is part of the definition of ``risk.limits.max_notional_share_of_depth``; the
composition root and the lab build ``DepthSample`` with it, so both see the same depth."""
DEPTH_BAND_BPS: Final = 50
"""``DEPTH_BAND_FRACTION`` in basis points: the widest coverage a ``DepthFact`` can report."""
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
_VAU_ID: Final = r"^vau_[0-9A-HJKMNP-TV-Z]{26}$"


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
VauId = Annotated[StrictStr, Field(pattern=_VAU_ID)]
"""A venue authorization id ``vau_`` + ULID (multi-venue plan conflict C12)."""


def _label(value: str) -> str:
    if not value or len(value) > MAX_LABEL_CHARS or not value.isprintable():
        raise ValueError("a label is printable text of 1 to 64 characters")
    return value


Label = Annotated[StrictStr, AfterValidator(_label)]
"""Exchange text kept as it was sent (a sub-type label, a control side)."""


class _Input(BaseModel):
    """Base of every input: frozen, no unknown field, no default, no float."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class GuardSource(StrEnum):
    """The book-selected producer; an explicit contract, not a cryptographic attestation."""

    SBOX_CLIENT = "SBOX_CLIENT"
    VIRTUAL_ACCOUNT = "VIRTUAL_ACCOUNT"


class CanarySource(StrEnum):
    SBOX_LAST = "SBOX_LAST"
    CIJ = "CIJ"
    UNAVAILABLE = "UNAVAILABLE"


class CanaryOtherVenues(StrEnum):
    TRADE_AT_CAP = "TRADE_AT_CAP"
    PAUSE = "PAUSE"


class GuardOrigin(_Input):
    """Bind guard provenance to its book and the producer's complete virtual-account hash.

    The hash names the canonical PaperAccount projection, not RiskInputs.accounts, whose
    schema and equity basis differ. R11 chooses the producer; L0 never invents provenance.
    """

    book: RiskBook
    source: GuardSource
    virtual_account_hash: Sha256Hex | None
    canary_source: CanarySource
    canary_other_venues: CanaryOtherVenues | None

    @model_validator(mode="after")
    def _book_source(self) -> Self:
        if self.book is RiskBook.LIVE:
            if (
                self.source is not GuardSource.SBOX_CLIENT
                or self.virtual_account_hash is not None
                or self.canary_source is not CanarySource.SBOX_LAST
            ):
                raise ValueError("LIVE guard facts come from the safe-box client")
        elif self.source is not GuardSource.VIRTUAL_ACCOUNT or self.virtual_account_hash is None:
            raise ValueError("a virtual book requires its own virtual-account source and hash")
        return self


class VenueStateName(StrEnum):
    """Read-only MV2 gate projection; no activation controller is implemented here."""

    CODE_LOCKED = "CODE_LOCKED"
    NOT_CONNECTED = "NOT_CONNECTED"
    KEY_PENDING = "KEY_PENDING"
    CHECKING = "CHECKING"
    READY = "READY"
    DRILL = "DRILL"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    ENTRY_BLOCKED = "ENTRY_BLOCKED"
    UNKNOWN = "UNKNOWN"
    BLOCKED_MODE = "BLOCKED_MODE"
    BLOCKED_PERMISSION = "BLOCKED_PERMISSION"
    KEY_INVALID = "KEY_INVALID"
    HALTED = "HALTED"
    DISCONNECTED = "DISCONNECTED"


class VenueActivationFacts(_Input):
    """An observed LIVE activation; non-live books never read this switch."""

    venue_id: VenueId
    state: VenueStateName
    as_of_utc_ns: TimeNs


class CoinMatch(StrEnum):
    MATCHED = "MATCHED"
    UNMAPPED = "UNMAPPED"
    CONFLICT = "CONFLICT"
    ALIAS_SUSPECT = "ALIAS_SUSPECT"


class CoinMappingFacts(_Input):
    """The MV3 mapping projection, without implementing its unit translator."""

    venue: ContractVenue
    symbol: Symbol
    match: CoinMatch
    coin: CoinKey | None
    multiplier: Positive | None
    reference_symbol: ReferenceSymbol | None
    as_of_ms: TimeMs

    @model_validator(mode="after")
    def _matched_fields(self) -> Self:
        if self.match is CoinMatch.MATCHED and (
            self.coin is None or self.multiplier is None or self.reference_symbol is None
        ):
            raise ValueError("a matched mapping requires its coin, multiplier and reference")
        return self

    @property
    def key(self) -> InstrumentKey:
        return InstrumentKey(self.venue, self.symbol)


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


@dataclass(frozen=True, slots=True)
class _SegmentRule:
    """What a contract of one listing segment is and carries (multi-venue task MV1): the families
    it may have, and which size fields it has (each one exactly, or never)."""

    label: str
    """The start of a sentence about such a contract: "a USD-M", "an OKX swap"."""
    families: frozenset[ContractFamily]
    contract_size: bool
    """The USD value of one contract (an inverse contract)."""
    contract_value: bool
    """The coin quantity of one contract (a linear contract sized in contracts)."""
    min_notional: bool
    """A minimum order notional the venue states for the contract."""
    min_qty_is_step: bool
    """The minimum quantity is the quantity step (and the market minimum the market step): the
    venue states no other minimum (Kraken plan 4.4: "size step only")."""
    usd_settled: bool
    """The segment settles in USD: its account holds USD pools only, and no other segment holds a
    USD pool (Kraken plan 4.4; P4 AMENDMENT 10: "one pool (KRAKEN_PF, "USD")")."""


_SEGMENT_RULES: Final = MappingProxyType(
    {
        ContractVenue.USD_M: _SegmentRule(
            label="a USD-M",
            families=frozenset(
                {
                    ContractFamily.CRYPTO_PERPETUAL,
                    ContractFamily.QUARTERLY_DELIVERY,
                    ContractFamily.TRADIFI_PERPETUAL,
                    ContractFamily.UNKNOWN,
                }
            ),
            contract_size=False,
            contract_value=False,
            min_notional=True,
            min_qty_is_step=False,
            usd_settled=False,
        ),
        ContractVenue.COIN_M: _SegmentRule(
            label="a COIN-M",
            families=frozenset(
                {
                    ContractFamily.COIN_M_PERPETUAL,
                    ContractFamily.COIN_M_DELIVERY,
                    ContractFamily.UNKNOWN,
                }
            ),
            contract_size=True,
            contract_value=False,
            min_notional=False,
            min_qty_is_step=False,
            usd_settled=False,
        ),
        ContractVenue.BYBIT_LINEAR: _SegmentRule(
            label="a Bybit linear",
            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=False,
            min_notional=True,
            min_qty_is_step=False,
            usd_settled=False,
        ),
        ContractVenue.OKX_SWAP: _SegmentRule(
            label="an OKX swap",
            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=True,
            min_notional=False,
            min_qty_is_step=False,
            usd_settled=False,
        ),
        ContractVenue.KRAKEN_PF: _SegmentRule(
            label="a Kraken perpetual",
            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),
            contract_size=False,
            contract_value=False,
            min_notional=False,
            min_qty_is_step=True,
            usd_settled=True,
        ),
    }
)
"""The TOTAL per-segment rule of an ``InstrumentRiskSpec`` (multi-venue task MV1; it replaces the
two-member family table and the two-way size rules of task R3). USD-M: the four USD-M families, a
minimum notional (``MIN_NOTIONAL``), no contract size. COIN-M: the two COIN-M families, a contract
size (USD per contract), no minimum notional. Bybit linear: crypto perpetuals only (the user's
answer Q1 of the multi-venue plan), a minimum notional (``minNotionalValue``), no size field. OKX
swap: crypto perpetuals only, a contract value (``ctVal x ctMult`` coin per contract) and no
minimum notional (the venue's minimum is ``minSz`` contracts, that is ``min_qty x
contract_value`` coin). Kraken PF (Kraken plan task KR1, which replaced the KR0 placeholder):
crypto perpetuals only (the user's Q-KR1), no size field (one contract is one base unit, BASE),
no minimum notional, the minimum quantity is the step (``10^-contractValueTradePrecision``, BTC
0.0001), and the segment settles in USD (its pools are USD). UNKNOWN is allowed everywhere (it
is never traded). A segment without a row is REFUSED by the spec, never a lookup error
(tests/unit/risk/test_venue_inputs.py)."""
_DIRECTIONS: Final = frozenset({PositionDirection.LONG, PositionDirection.SHORT})


def segment_families(segment: ContractVenue) -> frozenset[ContractFamily]:
    """The families a contract of ``segment`` may have (UNKNOWN included); empty for a segment
    without a rule (none today: the table is total)."""
    rule = _SEGMENT_RULES.get(segment)
    return frozenset() if rule is None else rule.families


class InstrumentRiskSpec(_Input):
    """The filters of one contract of any listing segment, as the risk engine reads them (D-12).

    ``venue`` is the listing segment and ``symbol`` that segment's own symbol; ``key`` is the
    ``InstrumentKey`` of the two. ``quantity_unit`` is what one unit of ``step``, ``min_qty`` and
    the other quantities is (``contract_family.quantity_unit_of`` of the segment, checked): the
    base coin on USD-M and Bybit linear, contracts of ``contract_size`` USD on COIN-M, contracts of
    ``contract_value`` coin on an OKX swap. ``tick`` is ``PRICE_FILTER.tickSize``; ``step``,
    ``min_qty`` and ``max_qty`` are ``LOT_SIZE`` (a LIMIT order); the ``market_*`` three are
    ``MARKET_LOT_SIZE`` (a MARKET order: LIVE 2026-10-15 BTCUSDT allows 1000 on a LIMIT and 120 on
    a MARKET order); a venue adapter maps its own fields onto these names. ``min_notional`` is
    ``MIN_NOTIONAL.notional`` on USD-M, ``minNotionalValue`` on Bybit linear and None on COIN-M
    and OKX swap, which have none. ``contract_size`` is the USD value of one COIN-M contract (100
    for BTC, 10 for the others) and None elsewhere; ``contract_value`` is the coin quantity of one
    OKX swap contract and None elsewhere (``_SEGMENT_RULES``). ``percent_price_up`` and ``_down``
    are ``PERCENT_PRICE``; ``market_take_bound``, ``trigger_protect`` and ``liquidation_fee`` are
    the row fields of those names. ``underlying_sub_types`` keeps the ``underlyingSubType`` labels
    in the exchange's order. ``delivery_ms`` is ``deliveryDate`` (a far-future sentinel for a
    perpetual), ``onboard_ms`` is ``onboardDate``. ``position_control_side`` is
    ``POSITION_RISK_CONTROL.positionControlSide`` as sent, None when the row has no such filter
    (every COIN-M row, and 22 TRADING USD-M rows on 2026-10-15). ``status_raw`` is the status text
    as sent; ``as_of_utc_ns`` is when the listing was read.
    """

    symbol: Symbol
    venue: ContractVenue
    quantity_unit: QuantityUnit
    family: ContractFamily
    base_asset: Asset
    quote_asset: Asset
    margin_asset: Asset
    contract_size: Positive | None
    contract_value: Positive | None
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
        problems = [*self._segment_problems(), *self._filter_problems()]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _segment_problems(self) -> list[str]:
        """The spec against the rule of its segment (``_SEGMENT_RULES``): a segment without a
        rule is refused here, never a lookup error."""
        rule = _SEGMENT_RULES.get(self.venue)
        if rule is None:
            return ["the listing segment has no instrument rule"]
        problems: list[str] = []
        if self.quantity_unit is not quantity_unit_of(self.venue):
            problems.append("the quantity unit is not the unit of the listing segment")
        if self.family not in rule.families:
            problems.append("the family does not belong to the listing segment")
        for name, required, value in (
            ("contract size", rule.contract_size, self.contract_size),
            ("contract value", rule.contract_value, self.contract_value),
            ("minimum notional", rule.min_notional, self.min_notional),
        ):
            if required and value is None:
                problems.append(f"{rule.label} contract needs its {name}")
            elif not required and value is not None:
                problems.append(f"{rule.label} contract has no {name}")
        if self.family.is_delivery and self.delivery_ms is None:
            problems.append("a delivery contract carries its delivery time")
        if rule.min_qty_is_step and (
            self.min_qty != self.step or self.market_min_qty != self.market_step
        ):
            problems.append(f"{rule.label} contract's minimum quantity is its step")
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
    def key(self) -> InstrumentKey:
        """The instrument: the listing segment and its symbol."""
        return InstrumentKey(self.venue, self.symbol)

    @property
    def venue_id(self) -> VenueId:
        """The venue (the account) whose segment lists this contract."""
        return venue_of(self.venue)

    @property
    def margin_model(self) -> MarginModel:
        """The margin arithmetic of the contract (``risk_money`` takes it)."""
        return margin_model_of(self.venue)

    @property
    def is_inverse(self) -> bool:
        """True for an inverse contract (COIN-M): quoted in USD, sized in contracts of a fixed USD
        value, margined in the coin. Read from the quantity unit, never from a segment name."""
        return self.quantity_unit is QuantityUnit.CONTRACT_INVERSE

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
    """The instrument filters of ONE listing segment, and the symbols whose row could not be read.

    A skipped symbol has no spec: the engine finds none and rejects an entry on it (fail closed),
    while the name still says that the exchange lists it. Every spec is of the listing's segment,
    so inside one listing the symbol names the instrument (``spec``); across listings the key is
    ``InstrumentRiskSpec.key``.
    """

    venue: ContractVenue
    specs: tuple[InstrumentRiskSpec, ...]
    skipped_symbols: tuple[RawText, ...]
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _one_segment_one_spec_per_instrument(self) -> Self:
        if any(spec.venue is not self.venue for spec in self.specs):
            raise ValueError("every spec belongs to the listing segment of the listing")
        _distinct((spec.key for spec in self.specs), "a spec instrument")
        if {spec.symbol for spec in self.specs} & set(self.skipped_symbols):
            raise ValueError("a symbol is either read or skipped")
        return self

    def spec(self, symbol: str) -> InstrumentRiskSpec | None:
        """The spec of ``symbol`` in this listing's segment, or None when the listing has none."""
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
    VENUE_PUBLIC_READ = "VENUE_PUBLIC_READ"
    """An unsigned venue risk-tier read, such as Bybit's public risk-limit table (MV7)."""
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
    """The leverage brackets of one instrument (listing segment and symbol) from one source.

    The tiers start at zero and follow each other without a hole (a tier's floor is the cap of the
    one before it); the maintenance rate never falls and the leverage cap never rises from one
    tier to the next. A real table carries the moment it was read; the synthetic constant has no
    such moment (``as_of_utc_ns`` None) because it never ages. Whether ``cum`` continues across
    the floors is reported by task R4 (a warning), not refused here. A Bybit risk-limit table is
    on a NOTIONAL basis, an OKX position-tier table on a QUANTITY basis in contracts (multi-venue
    plan 4.4).
    """

    symbol: Symbol
    venue: ContractVenue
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

    @property
    def key(self) -> InstrumentKey:
        """The instrument whose brackets these are."""
        return InstrumentKey(self.venue, self.symbol)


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
Phase 5). A crypto perpetual of a Bybit linear or OKX swap segment takes the crypto tiers too, on
the same NOTIONAL basis (paper only; the venues' own tables are notional on Bybit and in contracts
on OKX, multi-venue plan 4.4)."""

SYNTHETIC_BRACKET_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER})
"""The books that may size on ``SYNTHETIC_PAPER_BRACKETS`` (decision D-11): never LIVE."""

_SOURCE_RANK: Final = MappingProxyType(
    {
        BracketSource.SIGNED_READ: 0,
        BracketSource.VENUE_PUBLIC_READ: 1,
        BracketSource.CONTRACT_INFO_PUSH: 2,
        BracketSource.SYNTHETIC_PAPER: 3,
    }
)


def synthetic_paper_table(key: InstrumentKey, family: ContractFamily) -> BracketTable | None:
    """The synthetic paper table of ``family`` for the instrument ``key``; None for the UNKNOWN
    family and for a family its listing segment does not list (``segment_families``)."""
    tiers = SYNTHETIC_PAPER_BRACKETS.get(family)
    if tiers is None or family not in segment_families(key.segment):
        return None
    return BracketTable(
        symbol=key.symbol,
        venue=key.segment,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.NOTIONAL,
        tiers=tiers,
        as_of_utc_ns=None,
    )


def bracket_admissible(book: RiskBook, table: BracketTable) -> bool:
    """True when ``book`` may size on ``table`` (decision D-11).

    A table the exchange gave (a signed or public read, or a ``!contractInfo`` push) is admissible
    in every book; the synthetic paper table only in BACKTEST, SIMULATION and PAPER. A LIVE book
    with no admissible table gets ``RISK.CALC_FAILURE`` (plan task R10). How old a real table may
    be is the engine's check, not this one.
    """
    if table.source is BracketSource.SYNTHETIC_PAPER:
        return book in SYNTHETIC_BRACKET_BOOKS
    return True


def best_bracket_table(book: RiskBook, tables: Sequence[BracketTable]) -> BracketTable | None:
    """The table ``book`` sizes on among the candidates of one instrument, or None.

    Only admissible tables count. A table the exchange gave beats the synthetic one; among those
    the newest wins (a ``!contractInfo`` push after the last read is the newer word), and at the
    same moment an account-specific signed read wins over a public venue read, then the push.

    Raises:
        ValueError: the candidates are not all of one instrument (segment and symbol).
    """
    if len({table.key for table in tables}) > 1:
        raise ValueError("the candidate tables belong to one instrument")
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
    """The maker and taker fee of one instrument as fractions of notional (paper: the configuration
    ``paper.fee.*``; Phase 5: each venue's own fee read of the account, multi-venue plan 4.5)."""

    symbol: Symbol
    venue: ContractVenue
    maker_rate: FeeRate
    taker_rate: FeeRate
    as_of_utc_ns: TimeNs

    @property
    def key(self) -> InstrumentKey:
        """The instrument of these fees."""
        return InstrumentKey(self.venue, self.symbol)


# ---------------------------------------------------------------------------------------------
# The account
# ---------------------------------------------------------------------------------------------


class PoolBalance(_Input):
    """One margin pool: a listing segment and an asset (USDT, USDC, BTC, ...), as the account
    reports it.

    ``wallet_balance`` excludes unrealised PnL, ``margin_balance`` includes it and
    ``available_balance`` is what a new order may still use. Equity for sizing takes the smaller
    of wallet and margin balance per pool (plan task R7).
    """

    venue: ContractVenue
    asset: Asset
    wallet_balance: Number
    margin_balance: Number
    available_balance: Number


class SettlementCollateral(_Input):
    """An original wallet currency row; values/collateral are USD, quantity is its asset.

    KR12 keeps the live haircut ``collateral/value`` rather than assigning one.
    Only the two collateral assets admitted by KR1's separate-wallet contract are supported.
    """

    asset: SettlementAsset
    quantity: NotNegative
    value: NotNegative
    collateral: NotNegative

    @model_validator(mode="after")
    def _currency_row(self) -> Self:
        if self.asset not in {SettlementAsset.USD, SettlementAsset.USDT}:
            raise ValueError("settlement collateral is USD or USDT")
        if self.collateral > self.value:
            raise ValueError("collateral cannot exceed the reported currency value")
        if (self.quantity == 0) != (self.value == 0):
            raise ValueError("zero quantity has zero value, and a held currency has a value")
        return self


class SettlementPool(_Input):
    """Original KR12 account totals and currency rows, before component conversion.

    ``margin_equity`` includes open losses/funding; portfolioValue is never a substitute.
    The account validator binds these totals and this moment to its native USD pool.
    """

    as_of_utc_ns: TimeNs
    collateral_value: NotNegative
    margin_equity: Number
    currencies: Annotated[tuple[SettlementCollateral, ...], Field(max_length=2)]

    @model_validator(mode="after")
    def _totals(self) -> Self:
        _distinct((row.asset for row in self.currencies), "a settlement currency")
        total = _ZERO
        for row in self.currencies:
            total = _ARITHMETIC.add(total, row.collateral)
        if total != self.collateral_value:
            raise ValueError("collateralValue equals the sum of the original currency collateral")
        return self


class SettlementHistory(_Input):
    """The retained basis level/clear clock and last fresh quote, not a new observation.

    ``held`` and ``since_ms`` precede the current quote. KR1's native basis_state applies it
    at the decision moment; stale quote age never becomes stale account equity.
    """

    as_of_utc_ns: TimeNs
    held: BasisState
    since_ms: TimeMs | None
    last_fresh: SettlementQuote | None

    @model_validator(mode="after")
    def _history(self) -> Self:
        now_ms = self.as_of_utc_ns // 1_000_000
        if self.held is BasisState.UNKNOWN:
            raise ValueError("UNKNOWN is not a retained basis level")
        if self.since_ms is not None and self.since_ms > now_ms:
            raise ValueError("a basis clear clock is not from the future")
        if self.last_fresh is not None and self.last_fresh.as_of_ms > now_ms:
            raise ValueError("the last fresh quote is not from the future")
        return self


class SettlementSourceView(_Input):
    """One read port's original quote and retained history; neither is made fresh by reading."""

    quote: SettlementQuote | None
    history: SettlementHistory | None


class HeldPosition(_Input):
    """One open position (one-way mode: one per instrument), with what the exchange says of it.

    ``quantity`` is the size without sign, in the quantity unit of the segment (the base coin on
    USD-M and Bybit linear, contracts on COIN-M and OKX swap); ``direction`` gives the sign.
    ``liquidation_price`` is the exchange's estimate, None when it reports none.
    ``isolated_wallet`` is the margin of an ISOLATED position and None under CROSSED.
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

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the position."""
        return InstrumentKey(self.venue, self.symbol)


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

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the order."""
        return InstrumentKey(self.venue, self.symbol)


class ReservationView(_Input):
    """A reservation the engine made for an approved entry that has not reached the book yet.

    It counts against every cap like a position until it is released, filled or expired (plan
    task R11); ``dispatched`` is True once Phase 5 sent the order. ``trade_ref`` is the trade the
    reservation belongs to, None while no trade id names it: the first reservation of a trade binds
    the trade to its listing segment (``venue_binding_code``, multi-venue task MV1).
    """

    reservation_id: Reference
    intent_id: IntentId
    book: RiskBook
    symbol: Symbol
    venue: ContractVenue
    trade_ref: TradeId | None
    direction: Side
    quantity: Positive
    entry_price: Positive
    stop_price: Positive
    margin_asset: Asset
    margin: Positive
    valid_until_utc_ns: TimeNs
    dispatched: StrictBool

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the reserved entry."""
        return InstrumentKey(self.venue, self.symbol)


def _absent(value: object) -> bool:
    """True for None: a LEGACY BYTES field (module docstring) is left out of the dump then."""
    return value is None


def _distinct_symbols(value: tuple[str, ...] | None) -> tuple[str, ...] | None:
    """The symbols sorted and without a repeat (one canonical form, so one hash)."""
    if value is None:
        return None
    if len(set(value)) != len(value):
        raise ValueError("a symbol repeats")
    return tuple(sorted(value))


COLLATERAL_WALLET_ASSETS: Final = frozenset({SettlementAsset.USD.value, SettlementAsset.USDT.value})
"""The only collateral a multi-collateral wallet may hold for ``single_asset_ok`` (Kraken plan 4.4,
the user's Q-KR2: never other coins; a USDC balance is refused too, so no USDC quote is needed)."""
COLLATERAL_FIX_LINE: Final = "keep only USDT or USD in the Kraken derivatives wallet"
"""The fix line of the ACCOUNT_MODE_UNSUPPORTED refusal of other collateral (Kraken plan 4.4)."""
FULL_ACCESS: Final = "FULL_ACCESS"
"""The general permission of a key that may trade; any other (or none) locks trading."""


class AccountModes(_Input):
    """The modes of one venue's account that the engine trades under (multi-venue task MV1).

    ``one_way`` is True when the account holds one position per instrument (no hedge mode);
    ``single_asset_ok`` is True when the margin of one pool cannot be taken by another asset's
    losses (no multi-asset margin across pools); ``trading_locked`` is True when the venue has
    locked trading through the API for the account. None is not known: the engine refuses an
    entry (``RISK.ACCOUNT_MODE_UNSUPPORTED`` for the first two, decision D-10; the lock is an
    exchange restriction). Each venue's adapter maps its own fields onto these three (Bybit and
    OKX in the multi-venue tasks MV9 and MV10); ``of_flags`` maps the flags of an account that
    reports a hedge-mode flag, a multi-asset margin flag and an API trading lock (USD-M and
    COIN-M: ``dualSidePosition``, ``multiAssetsMargin`` and the ``apiTradingStatus`` lock).

    The two modes of a multi-collateral wallet (Kraken task KR1; plan 4.4, U-KR-27 and KC6), given
    only on the account of a venue whose wallet reports them (``wallet_modes_of``: KRAKEN), None on
    every other account and then left out of the dump (LEGACY BYTES, module docstring):
    ``unified_wallet`` is True on the venue's opt-in unified wallet, where every spot stablecoin
    balance would become collateral, so an ENTRY is refused while it is True or not known (None:
    the field absent from the venue's feed, refused until his one-time recorded confirmation makes
    it False; a later True latches the refusal in the adapter); protection, reductions and
    cancellations stay allowed. ``pnl_usd_symbols`` are the symbols whose effective PnL currency is
    USD (the symbol's preference, else the account-wide one): an entry on any other symbol is
    refused until mode_setup has written and read back USD for it; None is not known.
    ``of_collateral_wallet`` builds the modes of such an account.
    """

    one_way: StrictBool | None
    single_asset_ok: StrictBool | None
    trading_locked: StrictBool | None
    unified_wallet: StrictBool | None = Field(default=None, exclude_if=_absent)
    pnl_usd_symbols: Annotated[tuple[Symbol, ...], AfterValidator(_distinct_symbols)] | None = (
        Field(default=None, exclude_if=_absent)
    )

    @classmethod
    def of_collateral_wallet(
        cls,
        *,
        collateral_assets: Iterable[str] | None,
        unified_wallet: bool | None,
        general_permission: str | None,
        pnl_usd_symbols: Iterable[str] | None,
    ) -> Self:
        """The modes of a multi-collateral wallet account (Kraken task KR1, plan 4.4).

        Net only, so ``one_way`` is True (DOC S-FAQ). ``single_asset_ok`` is True only when every
        asset that holds collateral (``collateral_assets``, those with a balance) is USD or USDT
        (``COLLATERAL_WALLET_ASSETS``), else None, which refuses an entry with
        ``RISK.ACCOUNT_MODE_UNSUPPORTED`` and ``COLLATERAL_FIX_LINE``; None too when the assets are
        not known. ``trading_locked`` is True unless the key's general permission is
        ``FULL_ACCESS`` (None when not known). The two wallet modes as given.
        """
        assets = None if collateral_assets is None else frozenset(collateral_assets)
        return cls(
            one_way=True,
            single_asset_ok=(
                True if assets is not None and assets <= COLLATERAL_WALLET_ASSETS else None
            ),
            trading_locked=(
                None if general_permission is None else general_permission != FULL_ACCESS
            ),
            unified_wallet=unified_wallet,
            pnl_usd_symbols=None if pnl_usd_symbols is None else tuple(pnl_usd_symbols),
        )

    @classmethod
    def of_flags(
        cls,
        *,
        hedge_mode: bool | None,
        multi_assets_margin: bool | None,
        api_trading_locked: bool | None,
    ) -> Self:
        """The modes of an account from its hedge-mode, multi-asset margin and API lock flags:
        ``one_way`` is not hedge mode, ``single_asset_ok`` is not multi-asset margin, and an
        unknown flag stays unknown."""
        return cls(
            one_way=None if hedge_mode is None else not hedge_mode,
            single_asset_ok=None if multi_assets_margin is None else not multi_assets_margin,
            trading_locked=api_trading_locked,
        )


_WALLET_MODES: Final = MappingProxyType(
    {VenueId.BINANCE: False, VenueId.BYBIT: False, VenueId.OKX: False, VenueId.KRAKEN: True}
)
"""Per venue: whether its account reports the two modes of a multi-collateral wallet
(``AccountModes.unified_wallet`` and ``.pnl_usd_symbols``; Kraken task KR1)."""


def wallet_modes_of(venue: VenueId) -> bool:
    """True when the account of ``venue`` reports the wallet modes (``_WALLET_MODES``). A venue
    without a row (one appended later) counts as reporting them, so an entry there is refused
    until its adapter does (fail closed)."""
    return _WALLET_MODES.get(venue, True)


class AccountState(_Input):
    """The account of a book on ONE venue at one moment (hand-off H5-04; multi-venue task MV1):
    pools, positions, working entries.

    ``venue_id`` names the venue (one key, one wallet, one reconciliation); every pool, position
    and working entry is of one of that venue's listing segments (``venues.SEGMENTS_OF``): an
    account never holds another venue's pool. ``durable`` is True for an account that outlives the
    process (a real exchange account or the Phase 13 paper ledger): its risk state must be RESTORED
    before an entry (decision D-01). ``reconciled`` is True when the account matches the exchange.
    ``modes`` are the account modes (``AccountModes``; None inside it is not known).
    """

    as_of_utc_ns: TimeNs
    venue_id: VenueId
    durable: StrictBool
    reconciled: StrictBool
    pools: tuple[PoolBalance, ...]
    positions: tuple[HeldPosition, ...]
    working_entries: tuple[WorkingEntry, ...]
    modes: AccountModes
    settlement_pool: SettlementPool | None = Field(default=None, exclude_if=_absent)

    @field_serializer("pools", "positions", "working_entries", mode="wrap")
    def _canonical_rows(
        self,
        rows: tuple[object, ...],
        handler: SerializerFunctionWrapHandler,
        info: FieldSerializationInfo,
    ) -> object:
        if info.field_name == "pools":
            pools = cast("tuple[PoolBalance, ...]", rows)
            return cast(
                "object",
                handler(tuple(sorted(pools, key=lambda row: (row.venue.value, row.asset)))),
            )
        if info.field_name == "positions":
            positions = cast("tuple[HeldPosition, ...]", rows)
            return cast(
                "object",
                handler(tuple(sorted(positions, key=lambda row: (row.venue.value, row.symbol)))),
            )
        entries = cast("tuple[WorkingEntry, ...]", rows)
        return cast(
            "object",
            handler(
                tuple(
                    sorted(
                        entries, key=lambda row: (row.venue.value, row.symbol, row.client_order_id)
                    )
                )
            ),
        )

    @model_validator(mode="after")
    def _one_venue_one_of_each(self) -> Self:
        own = SEGMENTS_OF[self.venue_id]
        rows: list[ContractVenue] = [pool.venue for pool in self.pools]
        rows += [position.venue for position in self.positions]
        rows += [entry.venue for entry in self.working_entries]
        if any(segment not in own for segment in rows):
            raise ValueError("a pool, position or entry belongs to another venue's segment")
        for pool in self.pools:
            rule = _SEGMENT_RULES.get(pool.venue)
            if rule is None or (pool.asset == SettlementAsset.USD.value) != rule.usd_settled:
                raise ValueError(
                    "a USD pool belongs to a USD-settled segment, which holds no other pool"
                )
        if not wallet_modes_of(self.venue_id) and (
            self.modes.unified_wallet is not None or self.modes.pnl_usd_symbols is not None
        ):
            raise ValueError("only a multi-collateral wallet account reports its wallet modes")
        _distinct(((pool.venue, pool.asset) for pool in self.pools), "a margin pool")
        _distinct((position.key for position in self.positions), "a position instrument")
        _distinct((entry.client_order_id for entry in self.working_entries), "a client order id")
        if self.settlement_pool is not None:
            observed = self.settlement_pool
            if self.venue_id is not VenueId.KRAKEN or len(self.pools) != 1:
                raise ValueError("component settlement belongs to one Kraken USD pool")
            pool = self.pools[0]
            if (
                pool.asset != SettlementAsset.USD.value
                or pool.wallet_balance != observed.collateral_value
                or pool.margin_balance != observed.margin_equity
                or observed.as_of_utc_ns != self.as_of_utc_ns
            ):
                raise ValueError(
                    "component settlement must match the original account pool and moment"
                )
        return self

    def position(self, key: InstrumentKey) -> HeldPosition | None:
        """The open position on the instrument ``key``, or None when the account is flat there."""
        return next((item for item in self.positions if item.key == key), None)

    def pool(self, venue: ContractVenue, asset: str) -> PoolBalance | None:
        """The margin pool of ``asset`` on the segment ``venue``, or None when the account has
        none."""
        return next(
            (item for item in self.pools if item.venue is venue and item.asset == asset), None
        )

    def modes_supported(self, key: InstrumentKey, *, entry: bool) -> bool:
        """True when the account's modes allow a risk-increasing intent on ``key``.

        One-way and single-asset, both known (decision D-10, ``RISK.ACCOUNT_MODE_UNSUPPORTED``
        otherwise). For an ENTRY (``entry``: an entry action; a protection move is not one) on the
        account of a venue that reports the wallet modes (``wallet_modes_of``), also not a unified
        wallet (False, never None) and ``key``'s symbol among ``pnl_usd_symbols`` (Kraken task KR1,
        plan 4.4 and KC6).

        Raises:
            ValueError: ``key`` is not an instrument of this account's venue.
        """
        if key.venue is not self.venue_id:
            raise ValueError("the instrument belongs to another venue's account")
        modes = self.modes
        if modes.one_way is not True or modes.single_asset_ok is not True:
            return False
        if not entry or not wallet_modes_of(self.venue_id):
            return True
        symbols = modes.pnl_usd_symbols
        return modes.unified_wallet is False and symbols is not None and key.symbol in symbols


class ReconciliationStatus(StrEnum):
    """Where the reconciliation with the exchange stands (RECONCILIATION.md)."""

    CLEAN = "CLEAN"
    PENDING = "PENDING"
    FAILED = "FAILED"


class OperatingFacts(_Input):
    """The state of the machine around the engine that is not of one venue; each fact maps to a
    no-trade code (plan R10). The facts of each venue are ``VenueOperatingFacts`` (multi-venue
    task MV1).

    None is not known, which the engine reads as failing.
    """

    as_of_utc_ns: TimeNs
    ai_available: StrictBool | None
    db_ok: StrictBool | None
    audit_ok: StrictBool | None
    malformed_ai_response: StrictBool | None


class VenueOperatingFacts(_Input):
    """The state of one venue's link and account around the engine (multi-venue task MV1); each
    fact maps to a no-trade code (plan R10) on that venue only.

    None is not known, which the engine reads as failing. ``unknown_position_symbols`` are the
    venue's own symbols whose position state is not known (the key is the venue and its symbol,
    as Phase 5 locks per venue and symbol). ``live_lock_passed`` is the software live lock of this
    venue (``phase.live_requires`` and the venue's licence row, decision D-15; multi-venue plan
    4.6).
    """

    as_of_utc_ns: TimeNs
    venue_id: VenueId
    network_down: StrictBool | None
    exchange_degraded: StrictBool | None
    exchange_inconsistent: StrictBool | None
    reconciliation: ReconciliationStatus | None
    unknown_position_symbols: tuple[Symbol, ...]
    clock_usable: StrictBool | None
    withdrawal_permission_detected: StrictBool | None
    live_lock_passed: StrictBool | None

    @field_serializer("unknown_position_symbols")
    def _canonical_symbols(self, symbols: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(symbols))

    @model_validator(mode="after")
    def _distinct_symbols(self) -> Self:
        _distinct(self.unknown_position_symbols, "an unknown position symbol")
        return self

    def position_unknown(self, key: InstrumentKey) -> bool:
        """True when the position state of the instrument ``key`` of this venue is not known."""
        return venue_of(key.segment) is self.venue_id and key.symbol in set(
            self.unknown_position_symbols
        )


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


class FundingSample(_Input):
    """Both explicitly observed funding rates for the Amendment 8 G6F fence.

    Rates are signed observations, not fee-policy values. The single historical mark funding
    field cannot substitute for a missing prediction.
    """

    symbol: Symbol
    venue: ContractVenue
    predicted_rate: Number
    last_rate: Number
    as_of_utc_ns: TimeNs

    @property
    def key(self) -> InstrumentKey:
        return InstrumentKey(self.venue, self.symbol)


class GuardLeverageBound(_Input):
    """Explicit guard.leverage_bound answer; never inferred from an exchange tier.

    The consumer also checks ``m_eff`` against its cited ceiling view's maintenance floor.
    """

    symbol: Symbol
    venue: ContractVenue
    m_eff: Positive
    bracket_sha256: Sha256Hex
    max_leverage: LeverageCap
    as_of_utc_ns: TimeNs

    @property
    def key(self) -> InstrumentKey:
        return InstrumentKey(self.venue, self.symbol)


class SymbolQuality(_Input):
    """The data-quality verdict of one instrument as the engine reads it (decision D-16).

    A projection of Phase 3's ``SymbolVerdict``: ``gate_open`` is kept for the record and NEVER
    trusted (the engine recomputes the gate from ``state`` and the global state), ``ntc_codes``
    pass through verbatim, ``as_of_utc_ns`` is when the verdict was made (its age is checked
    against ``risk.inv.verdict_max_age_ms``). ``venue`` is the listing segment of the hub that
    judged it (a verdict of one venue's feed never stands for another venue's instrument).
    """

    symbol: Symbol
    venue: ContractVenue
    state: DataState
    excluded: StrictBool
    provisional: StrictBool
    gate_open: StrictBool
    book_judged: StrictBool
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_utc_ns: TimeNs

    @classmethod
    def of(cls, verdict: SymbolVerdict, *, venue: ContractVenue, as_of_utc_ns: int) -> Self:
        """The projection of ``verdict`` of an instrument of the segment ``venue``, made at
        ``as_of_utc_ns`` (the caller converts the verdict's monotonic reading with its clock
        state)."""
        return cls(
            symbol=verdict.symbol,
            venue=venue,
            state=verdict.state,
            excluded=verdict.excluded,
            provisional=verdict.provisional,
            gate_open=verdict.gate_open,
            book_judged=verdict.book_judged,
            ntc_codes=verdict.ntc_codes,
            as_of_utc_ns=as_of_utc_ns,
        )

    @property
    def key(self) -> InstrumentKey:
        """The instrument the verdict is about."""
        return InstrumentKey(self.venue, self.symbol)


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
            _ARITHMETIC.multiply(
                _ARITHMETIC.multiply(_TWO, _BPS),
                _ARITHMETIC.subtract(self.best_ask, self.best_bid),
            ),
            _ARITHMETIC.add(self.best_ask, self.best_bid),
        )

    def spread_above(self, limit_bps: Decimal) -> bool:
        """True when the spread is wider than ``limit_bps`` basis points of the mid, exactly.

        ``(ask - bid) / mid x 10000 > limit`` is compared as ``20000 x (ask - bid) > limit x
        (ask + bid)``, without a rounded quotient.
        """
        ask, bid = self.best_ask, self.best_bid
        width = _ARITHMETIC.multiply(
            _ARITHMETIC.multiply(_TWO, _BPS), _ARITHMETIC.subtract(ask, bid)
        )
        return width > _ARITHMETIC.multiply(limit_bps, _ARITHMETIC.add(ask, bid))


class DepthSample(_Input):
    """The visible depth of each side within a band of the mid price (plan amendment 1, D-13).

    ``band_fraction`` is the band (``DEPTH_BAND_FRACTION``, 0.5%); the bid side counts the levels
    at or above ``mid x (1 - band)``, the ask side those at or below ``mid x (1 + band)``.
    Quantities are in the contract's unit (the base coin on USD-M and Bybit linear, contracts on
    COIN-M and OKX swap); notionals in the quote currency, for COIN-M in USD (contracts x contract
    size), for an OKX swap price x contracts x contract value. ``*_complete`` is False when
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


def _level_notional(
    price: Decimal,
    quantity: Decimal,
    contract_size: Decimal | None,
    contract_value: Decimal | None,
) -> Decimal:
    """The notional of one level, exact: contracts x contract size for an inverse contract, price x
    contracts x contract value for a linear contract sized in contracts, else price x quantity."""
    if contract_size is not None:
        return _ARITHMETIC.multiply(quantity, contract_size)
    coins = quantity if contract_value is None else _ARITHMETIC.multiply(quantity, contract_value)
    return _ARITHMETIC.multiply(price, coins)


def _band_sum(
    levels: Sequence[DepthLevel],
    inside: _Edge,
    contract_size: Decimal | None,
    contract_value: Decimal | None,
) -> tuple[Decimal, Decimal, bool]:
    quantity = _ZERO
    notional = _ZERO
    reached_edge = False
    for price, level_quantity in levels:
        if not inside(price):
            reached_edge = True
            break
        quantity = _ARITHMETIC.add(quantity, level_quantity)
        value = _level_notional(price, level_quantity, contract_size, contract_value)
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
    contract_value: Decimal | None,
) -> DepthSample | None:
    """The depth within ``band_fraction`` of the mid price, from the levels of a book or snapshot.

    ``bids`` are listed best first (descending prices) and ``asks`` best first (ascending), every
    quantity positive; ``bids_whole`` / ``asks_whole`` say that the side holds every level the
    book has (a snapshot that returned fewer levels than it asked for, ``order_book``), so nothing
    exists beyond the last one. ``contract_size`` is the COIN-M contract size (notional in USD) and
    None otherwise; ``contract_value`` is the coin quantity of one contract of a linear contract
    sized in contracts (OKX swap: notional = price x contracts x contract value, multi-venue task
    MV1) and None otherwise; with neither the notional is price x quantity. The result is None when
    a side is empty or the book is crossed: the depth is then not known (an entry is refused with
    ``RISK.LIQUIDITY_UNKNOWN``).

    Raises:
        ValueError: a side is not ordered best first, holds a level that is not a positive finite
            Decimal pair, the band does not lie in (0, 1), a contract size or value is not
            positive, or both are given.
    """
    if not _side_ordered(bids, descending=True) or not _side_ordered(asks, descending=False):
        raise ValueError("each side is listed best first with positive finite levels")
    band: object = band_fraction
    if not _usable(band) or not band_fraction < _ONE:
        raise ValueError("the band is a Decimal in (0, 1)")
    if contract_size is not None and not _usable(contract_size):
        raise ValueError("the contract size is a positive Decimal")
    if contract_value is not None and not _usable(contract_value):
        raise ValueError("the contract value is a positive Decimal")
    if contract_size is not None and contract_value is not None:
        raise ValueError("a contract has a contract size or a contract value, not both")
    if not bids or not asks or not bids[0][0] < asks[0][0]:
        return None
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = _ARITHMETIC.divide(_ARITHMETIC.add(best_bid, best_ask), _TWO)
    lower = _ARITHMETIC.multiply(mid, _ARITHMETIC.subtract(_ONE, band_fraction))
    upper = _ARITHMETIC.multiply(mid, _ARITHMETIC.add(_ONE, band_fraction))
    bid_quantity, bid_notional, bid_edge = _band_sum(
        bids, lambda p: p >= lower, contract_size, contract_value
    )
    ask_quantity, ask_notional, ask_edge = _band_sum(
        asks, lambda p: p <= upper, contract_size, contract_value
    )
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


class DepthFact(_Input):
    """The depth of ONE side of a book within the band of plan amendment 1, as the market view
    reports it for a pair without a full local book (Phase 10 task OP2 item 5, K28, Q3).

    ``value_usd`` is the side's notional within ``coverage_bps`` of the mid price, in the
    contract's quote currency as ``DepthSample`` counts it ; ``coverage_bps``
    (1 to ``DEPTH_BAND_BPS``) is how far from the mid the levels it saw reach; ``exact`` says the
    value is the depth of the whole band (the levels reach its edge, or the book has no more).
    With ``exact`` false the value is a LOWER BOUND of the true depth (a top-20 partial book): it
    feeds the ``max_notional_share_of_depth`` cap unchanged, so the cap can only be smaller than
    with the true depth, and it is used only while at most ``data.max_age_ms.partial_depth`` old
    (older, or that age not known: ``RISK.LIQUIDITY_UNKNOWN``). An exact fact ages as a depth
    snapshot does (``data.max_age_ms.depth_snapshot``).
    """

    value_usd: NotNegative
    coverage_bps: Annotated[StrictInt, Field(ge=1, le=DEPTH_BAND_BPS)]
    exact: StrictBool
    as_of_utc_ns: TimeNs

    @model_validator(mode="after")
    def _exact_covers_the_band(self) -> Self:
        if self.exact and self.coverage_bps != DEPTH_BAND_BPS:
            raise ValueError("an exact depth covers the whole band")
        return self


class FastBookUse(_Input):
    """What the FAST budget of the book holds now (Phase 10 task OP2 item 4), from Core's own
    journal of FAST-class intents (every venue of the book together).

    ``open_trades`` are the FAST trades open, working or reserved (an entry in flight counts, so
    two fires in one second cannot both pass the limit); ``day_loss_usd`` is the realised FAST
    loss of the UTC day of ``as_of_utc_ns`` (exchange clock), never below zero; and
    ``day_start_equity_usd`` the book's equity at the start of that day. ``as_of_utc_ns`` is the
    moment of the read. The engine sums the loss only over the day of its own decision moment: a
    read of an earlier day is a day whose FAST loss is not today's (the cap holds until the next
    UTC day, then releases), and a read from the future or older than the account age is not
    known (a FAST entry is refused ``RISK.CALC_FAILURE``).
    """

    open_trades: Count
    day_loss_usd: NotNegative
    day_start_equity_usd: NotNegative
    as_of_utc_ns: TimeNs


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


ASSUMED_AUTHORITY_BOOKS: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION})
"""The books that may decide on a ``LAB_ASSUMED_ARMED`` authority (hand-off H-5): never PAPER or
LIVE, where nothing trades without the brains (plan amendment 3)."""


def authority_admissible(book: RiskBook, kind: AuthorityKind | None) -> bool:
    """True when ``book`` may decide on a brain authority of ``kind`` (hand-off H-5).

    A plan or an arming of the brains is admissible everywhere; the lab's assumption that the
    brains armed a code rule only in BACKTEST and SIMULATION. On PAPER and LIVE an entry under it is
    refused with ``RISK.NO_BRAIN_AUTHORITY``; a reduction never asks. A missing kind is not judged
    here: ``authority_ref_valid`` refuses it.
    """
    if kind is AuthorityKind.LAB_ASSUMED_ARMED:
        return book in ASSUMED_AUTHORITY_BOOKS
    return True


class LiquidityFacts(_Input):
    """The liquidity inputs of one symbol (plan amendment 1; price impact of amendment 2).

    Each part is None when it is not known; a missing or stale part refuses an entry
    (``RISK.LIQUIDITY_UNKNOWN``). The listing cooldown reads ``InstrumentRiskSpec.onboard_ms``
    (the same ``onboardDate`` the hub's listing holds). ``bid_depth`` and ``ask_depth`` are the
    market view's ``DepthFact`` of each side (Phase 10 task OP2 item 5; LEGACY BYTES, module
    docstring): the engine reads them only when ``depth`` is missing or stale, so an input with
    a fresh ``DepthSample`` decides exactly as before.
    """

    symbol: Symbol
    source: LiquiditySource
    volume: VolumeSample | None
    top: TopSample | None
    depth: DepthSample | None
    impact: PriceImpact | None
    bid_depth: DepthFact | None = Field(default=None, exclude_if=_absent)
    ask_depth: DepthFact | None = Field(default=None, exclude_if=_absent)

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
    """Everything the engine reads about the market of one instrument.

    ``venue`` and ``symbol`` name the instrument (``key``). ``mark`` and the ``last_price`` (with
    its moment) are None when not known; ``quality`` is always given (the hub never returns no
    verdict) and is a verdict on this same instrument; ``series`` is the statistics series (1h);
    ``sessions`` are the schedule segments of the underlying's group around now, with the moment
    the schedule was read, both None when not supplied (a crypto underlying has no schedule);
    ``integrity`` is None while its producer does not exist.
    """

    symbol: Symbol
    venue: ContractVenue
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
    def _one_instrument(self) -> Self:
        _paired(self.last_price, self.last_price_as_of_utc_ns, "last_price and its moment")
        _paired(self.sessions, self.sessions_as_of_utc_ns, "sessions and their moment")
        if self.quality.key != self.key:
            raise ValueError("the quality verdict belongs to another instrument")
        parts = [self.liquidity.symbol]
        parts += [part.symbol for part in (self.series, self.integrity) if part is not None]
        if any(symbol != self.symbol for symbol in parts):
            raise ValueError("a part of the market facts belongs to another symbol")
        if self.sessions is not None:
            starts = [(segment.start_ms, segment.end_ms) for segment in self.sessions]
            if starts != sorted(starts) or len({s.group for s in self.sessions}) > 1:
                raise ValueError("the segments are of one group, in time order")
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of these facts."""
        return InstrumentKey(self.venue, self.symbol)


# ---------------------------------------------------------------------------------------------
# Outcomes, the authorizations and the whole input
# ---------------------------------------------------------------------------------------------


class TradeOutcome(_Input):
    """A closed trade of a book: what it risked and what it gave, in R and in money.

    ``r_net`` is the net result in units of the planned risk (fees and funding included); a value
    below zero is a loss. ``risk_fraction`` is the planned loss at the stop as a share of equity at
    entry. The Kelly cap, the loss streak and the re-entry clip read these (plan tasks R6, R8);
    ``venue`` (the listing segment the trade was on, multi-venue task MV1) lets the loss trips of
    one venue count that venue's trades (multi-venue plan 4.4).
    """

    trade_ref: TradeId
    book: RiskBook
    strategy_version_id: StrategyVersionId
    symbol: Symbol
    venue: ContractVenue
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

    @property
    def key(self) -> InstrumentKey:
        """The instrument the trade was on."""
        return InstrumentKey(self.venue, self.symbol)


class LiveAuthorization(_Input):
    """The user's M§77 LIVE TRADING CONFIRMATION as the engine reads it (decision D-15).

    It binds the hash of a LIVE_CONFIRMED limit set; a LIVE entry needs it, the software live lock
    and a current set that is tighter than or equal to the bound one on every key. Phase 5 records
    it; nothing in Phase 4 makes one. It is the ONE global consent (``lva_``) of every venue; each
    venue adds its own ``VenueAuthorization`` (multi-venue plan conflict C12).
    """

    confirmation_id: Reference
    limit_set_hash: Sha256Hex
    stage: LiveStage
    confirmed_utc_ns: TimeNs


class VenueAuthorization(_Input):
    """The authorization of ONE venue to trade live (``vau_``; multi-venue plan 4.6 and C12).

    SYSTEM mints it after the venue's gates pass (the key and a signed read, the permissions, the
    account, the modes, the private stream, a clean reconciliation, the shapes, the global
    ``lva_`` and the drill); its origin is the user's connect act on a paired device. A LIVE entry
    on a venue needs the ``lva_`` AND that venue's ``vau_`` (``bound_to``). ``lva_id`` is the
    ``confirmation_id`` of the ``LiveAuthorization`` it builds on; ``account_fingerprint`` and
    ``key_fingerprint`` are SHA-256 fingerprints of the account and of the key (a change of either
    voids the authorization); ``signing_algorithm`` is one of the credential kinds the program uses
    on that venue (``venues.VENUE_DESCRIPTORS``); ``permissions_hash`` and ``limit_set_hash`` are
    the hashes of the key-permission verdict and of the limit set it was minted under;
    ``recon_clean_utc_ns`` is the clean reconciliation it rests on (never after ``issued_utc_ns``);
    ``drill_evidence_hash`` is the hash of the drill evidence, None while no drill evidence is
    bound. No secret is ever part of it.
    """

    vau_id: VauId
    venue_id: VenueId
    lva_id: Reference
    account_fingerprint: Sha256Hex
    key_fingerprint: Sha256Hex
    signing_algorithm: CredentialKind
    permissions_hash: Sha256Hex
    limit_set_hash: Sha256Hex
    recon_clean_utc_ns: TimeNs
    drill_evidence_hash: Sha256Hex | None
    issued_utc_ns: TimeNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.signing_algorithm not in VENUE_DESCRIPTORS[self.venue_id].credential_kinds:
            raise ValueError("the signing algorithm is not one the program uses on the venue")
        if self.recon_clean_utc_ns > self.issued_utc_ns:
            raise ValueError("the clean reconciliation comes before the authorization")
        return self

    def bound_to(self, live: LiveAuthorization | None) -> bool:
        """True when this authorization builds on ``live``: the same ``lva_`` id and the same
        limit-set hash. None (no global consent) binds nothing."""
        return (
            live is not None
            and self.lva_id == live.confirmation_id
            and self.limit_set_hash == live.limit_set_hash
        )


class _ValidatedOriginals:
    """The immutable cut and policy a source was validated with; copies share them.

    They are frozen validated values, so a deep copy of the source shares them instead of
    copying a large cut again (VALIDATE-AT-BOUNDARY-20261121).
    """

    __slots__ = ("cut", "cut_json", "policy", "policy_json")

    def __init__(self, cut_json: str, policy_json: str, cut: object, policy: object) -> None:
        self.cut_json, self.policy_json, self.cut, self.policy = cut_json, policy_json, cut, policy

    def __copy__(self) -> "_ValidatedOriginals":
        return self

    def __eq__(self, other: object) -> bool:
        # Pydantic compares private attributes in model equality. This holder carries no
        # identity of its own: two sources are equal exactly when their fields are.
        return other is None or isinstance(other, _ValidatedOriginals)

    def __hash__(self) -> int:
        return 0

    def __deepcopy__(self, memo: dict[int, object]) -> "_ValidatedOriginals":
        return self


class _ValidatedLedger:
    """The immutable ledger one exact ``risk_ledger_json`` text was validated into.

    VALIDATE-AT-BOUNDARY-20261121: copies share it, it carries no identity of its own in
    model equality, and it is used only while the source still holds that same text.
    """

    __slots__ = ("ledger", "text")

    def __init__(self, text: str, ledger: object) -> None:
        self.text, self.ledger = text, ledger

    def __copy__(self) -> "_ValidatedLedger":
        return self

    def __eq__(self, other: object) -> bool:
        return other is None or isinstance(other, _ValidatedLedger)

    def __hash__(self) -> int:
        return 0

    def __deepcopy__(self, memo: dict[int, object]) -> "_ValidatedLedger":
        return self


class NativePaperSource(_Input):
    """Canonical committed PAPER originals; a value is never native issuer authority."""

    version: Literal[1]
    cut_json: StrictStr
    policy_json: StrictStr
    # VALIDATE-AT-BOUNDARY-20261121: the cut and policy this source was validated with where
    # it entered (decoded, received or constructed); in-process consumers use these.
    _validated: _ValidatedOriginals | None = PrivateAttr(default=None)

    @field_validator("version", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native PAPER source requires the literal integer version 1")
        return value

    @model_validator(mode="after")
    def _original_bytes(self) -> Self:
        from trader_domain.paper_financial import (  # noqa: PLC0415 - avoid model import cycle
            PaperFinancialCut,
            PaperFinancialPolicy,
            decode_financial,
            encode_financial,
            policy_hash,
        )

        held = self._validated
        if (
            held is not None
            and held.cut_json is self.cut_json
            and held.policy_json is self.policy_json
        ):
            # This very instance already passed this validator for these exact originals; a
            # model_validate that re-uses the instance re-runs after-validators on it.
            return self
        # decode_financial already requires cut_json to be the cut's exact canonical encoding.
        cut = decode_financial(self.cut_json.encode("utf-8"))
        # One validation per exact policy text inside one publish job (VALIDATE-SOURCE-ONCE-
        # PER-JOB-20261120); its canonical re-encoding below is checked as before.
        policy = once_by_bytes(
            "native_policy",
            self.policy_json,
            lambda: PaperFinancialPolicy.model_validate_json(self.policy_json, strict=True),
        )
        if (
            type(self.version) is not int
            or type(cut) is not PaperFinancialCut
            or encode_financial(policy).decode("utf-8") != self.policy_json
            or cut.policy_sha256 != policy_hash(policy)
            or cut.unpublished_scopes
        ):
            raise ValueError("native PAPER requires canonical same-policy committed originals")
        self._validated = _ValidatedOriginals(self.cut_json, self.policy_json, cut, policy)
        return self

    def validated_originals(self) -> "tuple[_OriginalCut, _OriginalPolicy]":
        """The cut and policy validated when this immutable source entered.

        A source that never passed its validator (built without validation) is validated here
        first, so a consumer never reads unvalidated originals.
        """
        held = self._validated
        if (
            held is None
            or held.cut_json is not self.cut_json
            or held.policy_json is not self.policy_json
        ):
            # Never validated here, or a copy changed its originals: validate them now.
            checked = type(self).model_validate_json(self.model_dump_json(), strict=True)
            held = checked._validated  # noqa: SLF001
            self._validated = held
        if held is None:
            raise ValueError("native PAPER source has no validated originals")
        return cast("tuple[_OriginalCut, _OriginalPolicy]", (held.cut, held.policy))

    @property
    def sha256(self) -> str:
        return content_hash(self.model_dump())


def _canonical_recheck_model[ModelT: BaseModel](kind: type[ModelT], text: str) -> ModelT:
    from trader_domain.canonical_json import canonical_bytes, loads_strict  # noqa: PLC0415 -- Pure codec only.

    raw = text.encode("ascii")
    value = kind.model_validate_json(raw, strict=True)
    if (
        type(value) is not kind
        or canonical_bytes(loads_strict(TypeAdapter(kind).dump_json(value))) != raw
    ):
        raise ValueError("native PAPER recheck requires canonical original model bytes")
    return value


class NativePaperRecheckData(_Input):
    """One historical answer/record pair, not native issuance or a release token."""

    prior_answer_json: StrictStr
    prior_record_json: StrictStr
    evaluation_utc_ns: TimeNs

    @property
    def prior_answer(self) -> "GateAnswer":
        from trader_domain.risk_ports import GateAnswer  # noqa: PLC0415 -- Original model cycle.

        return _canonical_recheck_model(GateAnswer, self.prior_answer_json)

    @property
    def prior_record(self) -> "RiskCheckRecord":
        from trader_domain.risk_records import RiskCheckRecord  # noqa: PLC0415 -- Original model only.

        return _canonical_recheck_model(RiskCheckRecord, self.prior_record_json)

    @model_validator(mode="after")
    def _original_pair(self) -> Self:
        from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415 -- Pure codec.
        from trader_domain.exchange_models import Side as OrderSide  # noqa: PLC0415 -- Original side mapping.
        from trader_domain.risk_intent import IntentEffect, parse_intent_json  # noqa: PLC0415 -- Original parser.
        from trader_domain.risk_verdict import RiskVerdict  # noqa: PLC0415 -- Original model cycle.

        answer, record = self.prior_answer, self.prior_record
        approval = answer.approval
        if approval is None or answer.protection_approval is not None:
            raise ValueError("native PAPER recheck needs its original entry answer")
        approval.verify()  # Content integrity ONLY; actual native receipt custody is separate.
        record.verify()
        intent = parse_intent_json(canonical_bytes(record.intent).decode("ascii"))
        verdict = _canonical_recheck_model(
            RiskVerdict, canonical_bytes(record.verdict).decode("ascii")
        )
        if (
            verdict != answer.verdict
            or verdict.dry_run
            or verdict.effect is not IntentEffect.RISK_INCREASING
            or record.book is not RiskBook.PAPER
            or intent.book is not RiskBook.PAPER
            or (record.intent_id, intent.intent_id) != (approval.intent_id, approval.intent_id)
            or intent.action not in ENTRY_ACTIONS
            or (approval.book, approval.venue, approval.symbol)
            != (intent.book, intent.venue, intent.symbol)
            or (
                intent.entry_direction is not None
                and approval.side
                is not (
                    OrderSide.BUY
                    if intent.entry_direction is PositionDirection.LONG
                    else OrderSide.SELL
                )
            )
            or approval.reservation_id is None
        ):
            raise ValueError("native PAPER recheck original pair disagrees")
        return self

    def evaluation_ledger(self, current: "ReservationLedger") -> "ReservationLedger":
        from trader_domain.exchange_models import Side as OrderSide  # noqa: PLC0415 -- Original side mapping.
        from trader_domain.risk_reservations import revoke  # noqa: PLC0415 -- Original H1 math.

        approval = self.prior_answer.approval
        if (
            approval is None
            or approval.reservation_id is None
            or current.book is not RiskBook.PAPER
            or approval.provenance is None
            or approval.entry_price is None
        ):
            raise ValueError("native PAPER recheck original reservation is absent")
        originals = tuple(
            item.spec.original
            for item in current.items
            if item.spec.original.reservation_id == approval.reservation_id
        )
        if len(originals) != 1:
            raise ValueError("native PAPER recheck reservation is not unique")
        original = originals[0]
        if (
            original.book,
            original.intent_id,
            original.venue,
            original.symbol,
            original.direction,
            original.quantity,
            original.margin_asset,
            original.entry_price,
            original.stop_price,
            original.valid_until_utc_ns,
        ) != (
            approval.book,
            approval.intent_id,
            approval.venue,
            approval.symbol,
            PositionDirection.LONG if approval.side is OrderSide.BUY else PositionDirection.SHORT,
            approval.quantity,
            approval.margin_asset,
            approval.entry_price,
            approval.provenance.declared_stop,
            approval.valid_until_utc_ns,
        ):
            raise ValueError("native PAPER recheck changes original reservation identity")
        # Includes the original EXPIRED duplicate retry, and all original refusals.
        return revoke(current, approval.reservation_id, self.evaluation_utc_ns).ledger


_NATIVE_PAPER_SOURCE_V2: Final = 2


class NativePaperSourceV2(_Input):
    """Separate audited risk coordinates over byte-exact economic originals.

    This closed value is calculation DATA. Native same-writer custody, current
    predecessor and publication are verified by the actual PAPER owner.
    """

    version: Literal[2]
    economic_source: NativePaperSource
    economic_event_id: Sha256Hex
    economic_audit_sequence: Annotated[StrictInt, Field(ge=1)]
    risk_publication_id: Sha256Hex
    risk_revision: Count
    risk_audit_head: Sha256Hex
    risk_ledger_json: StrictStr
    recheck: NativePaperRecheckData | None = Field(default=None, exclude_if=_absent)
    owned_trades_json: StrictStr | None = Field(default=None, exclude_if=_absent)
    # VALIDATE-AT-BOUNDARY-20261121: the ledger this exact risk_ledger_json was validated into
    # when the source entered; every later read of the same text uses it.
    _ledger: _ValidatedLedger | None = PrivateAttr(default=None)

    @field_validator("version", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != _NATIVE_PAPER_SOURCE_V2:
            raise ValueError("native PAPER source requires the literal integer version 2")
        return value

    @property
    def reservation_ledger(self) -> "ReservationLedger":
        from trader_domain.canonical_json import (  # noqa: PLC0415 - avoid input/ledger cycle
            canonical_bytes,
            loads_strict,
        )
        from trader_domain.risk_reservations import (  # noqa: PLC0415 - avoid input/ledger cycle
            ReservationLedger,
        )

        text = self.risk_ledger_json
        held = self._ledger
        if held is not None and held.text is text:
            return cast("ReservationLedger", held.ledger)
        raw = text.encode("ascii")
        adapter = _reservation_ledger_adapter()
        ledger = adapter.validate_json(raw, strict=True)
        if (
            type(ledger) is not ReservationLedger
            or ledger.book is not RiskBook.PAPER
            or canonical_bytes(loads_strict(adapter.dump_json(ledger, warnings="error"))) != raw
        ):
            raise ValueError("native PAPER requires its canonical original PAPER ledger")
        self._ledger = _ValidatedLedger(text, ledger)
        return ledger

    @model_validator(mode="after")
    def _original_bytes(self) -> Self:
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure late model dependency
            _reservation_prefix,
        )

        # The economic source was validated when it entered (VALIDATE-AT-BOUNDARY-20261121).
        cut, _policy = self.economic_source.validated_originals()
        _reservation_prefix(cut.inputs.reservation_ledger, self.reservation_ledger)
        _ = self.evaluation_ledger
        _ = self.owned_trades
        return self

    @property
    def owned_trades(self) -> "tuple[TradeRecord, ...]":
        """Actual retained trade DATA; native same-Writer custody remains separate."""
        if self.owned_trades_json is None:
            return ()
        from trader_domain.canonical_json import canonical_bytes, loads_strict  # noqa: PLC0415 -- Pure original codec.
        from trader_domain.exec_machine import TradeRecord, TradeState  # noqa: PLC0415 -- exec_machine/venue_models/input model cycle.

        raw = self.owned_trades_json.encode("ascii")
        adapter = TypeAdapter(tuple[TradeRecord, ...])
        trades = adapter.validate_json(raw, strict=True)
        if (
            not trades
            or canonical_bytes(loads_strict(adapter.dump_json(trades))) != raw
            or tuple(trade.trade_id for trade in trades)
            != tuple(sorted({trade.trade_id for trade in trades}))
            or len({trade.key for trade in trades}) != len(trades)
            or any(
                trade.scope.book is not RiskBook.PAPER
                or trade.state is TradeState.CLOSED
                or trade.open_quantity <= 0
                for trade in trades
            )
        ):
            raise ValueError("native PAPER requires canonical unique actual open trades")
        return trades

    @property
    def evaluation_ledger(self) -> "ReservationLedger":
        current = self.reservation_ledger
        return current if self.recheck is None else self.recheck.evaluation_ledger(current)

    @property
    def sha256(self) -> str:
        return content_hash(self.model_dump())


NativePaperDataSource = NativePaperSource | NativePaperSourceV2


@cache
def _reservation_ledger_adapter() -> "TypeAdapter[ReservationLedger]":
    """ADAPTER-ONCE-20261121: the one TypeAdapter of ReservationLedger (a dataclass, so each
    construction generated its schema again: ~2.9 ms on the host; measured DIAG-X86-PROF3-
    46bf1b39-B, 87 ledger reads and 91 adapter constructions in one decision commit job). The
    adapter holds the schema only; every read still validates its exact bytes in full."""
    from trader_domain.risk_reservations import (  # noqa: PLC0415 - avoid input/ledger cycle
        ReservationLedger,
    )

    return TypeAdapter(ReservationLedger)


class PaperPoolBalance(_Input):
    """Native PAPER balances retain their full original cash graph, not scalar proxies."""

    venue: ContractVenue
    asset: Asset
    wallet_balance: PaperCashAmount
    margin_balance: PaperCashAmount
    available_balance: PaperCashAmount

    @model_validator(mode="after")
    def _one_source_and_unit(self) -> Self:
        rows = (self.wallet_balance, self.margin_balance, self.available_balance)
        if any(
            type(row) is not PaperCashAmount
            or row.book.value != RiskBook.PAPER.value
            or row.unit != self.asset
            or row.dimensions != asset_dimensions(self.asset)
            or row.root_sha256 != rows[0].root_sha256
            or row.utc_ns != rows[0].utc_ns
            for row in rows
        ):
            raise ValueError("native PAPER pool balances need one original source and unit")
        return self


class PaperHeldPosition(HeldPosition):
    """One open position (one-way mode: one per instrument), with what the exchange says of it.

    ``quantity`` is the size without sign, in the quantity unit of the segment (the base coin on
    USD-M and Bybit linear, contracts on COIN-M and OKX swap); ``direction`` gives the sign.
    ``liquidation_price`` is the exchange's estimate, None when it reports none.
    ``isolated_wallet`` is the margin of an ISOLATED position and None under CROSSED.
    ``stop_price`` is the protective stop the program knows of, None when there is none (the
    engine then counts the stress loss as its risk, plan task R7). ``trade_ref`` is the program's
    trade, None for a position the program did not open.
    """

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Annotated[ExactDecimal, AfterValidator(_positive)]
    entry_price: Annotated[ExactDecimal, AfterValidator(_positive)]
    liquidation_price: Annotated[ExactDecimal, AfterValidator(_positive)] | None
    margin_type: MarginPreference
    leverage: LeverageCap
    isolated_wallet: ExactDecimal | None
    margin_asset: Asset
    stop_price: Annotated[ExactDecimal, AfterValidator(_positive)] | None
    trade_ref: TradeId | None

    @model_validator(mode="after")
    def _wallet_of_isolated(self) -> Self:
        if (self.margin_type is MarginType.ISOLATED) != (self.isolated_wallet is not None):
            raise ValueError("an isolated wallet is given exactly for an ISOLATED position")
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the position."""
        return InstrumentKey(self.venue, self.symbol)


class PaperWorkingEntry(_Input):
    """A native working order: its absent MARKET price is never a valuation proxy.

    native_price_bound retains the original current cap/band endpoint as source
    metadata only. It is not a universal worst execution/exposure price.
    """

    symbol: Symbol
    venue: ContractVenue
    direction: Side
    quantity: Annotated[ExactDecimal, AfterValidator(_positive)]
    native_order_kind: Literal["LIMIT", "MARKET"]
    price_basis: Literal["ORDER_LIMIT", "NATIVE_MARKET_BOUND"]
    native_price_bound: Annotated[ExactDecimal, AfterValidator(_positive)]
    price: Annotated[ExactDecimal, AfterValidator(_positive)] | None
    stop_price: Annotated[ExactDecimal, AfterValidator(_positive)] | None
    client_order_id: Identifier
    trade_ref: TradeId | None
    state: WorkingEntryState

    @model_validator(mode="after")
    def _original_price_shape(self) -> Self:
        if self.native_order_kind == "LIMIT":
            if (
                self.price is None
                or self.price_basis != "ORDER_LIMIT"
                or self.price != self.native_price_bound
            ):
                raise ValueError("native PAPER LIMIT reference differs from its original order")
        elif self.price is not None or self.price_basis != "NATIVE_MARKET_BOUND":
            raise ValueError("native PAPER MARKET keeps its absent original order price")
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of the order."""
        return InstrumentKey(self.venue, self.symbol)


class PaperAccountState(_Input):
    """The account of a book on ONE venue at one moment (hand-off H5-04; multi-venue task MV1):
    pools, positions, working entries.

    ``venue_id`` names the venue (one key, one wallet, one reconciliation); every pool, position
    and working entry is of one of that venue's listing segments (``venues.SEGMENTS_OF``): an
    account never holds another venue's pool. ``durable`` is True for an account that outlives the
    process (a real exchange account or the Phase 13 paper ledger): its risk state must be RESTORED
    before an entry (decision D-01). ``reconciled`` is True when the account matches the exchange.
    ``modes`` are the account modes (``AccountModes``; None inside it is not known).
    """

    native_version: Literal[1]
    source_sha256: Sha256Hex
    as_of_utc_ns: TimeNs
    venue_id: VenueId
    durable: StrictBool
    reconciled: StrictBool
    pools: tuple[PaperPoolBalance, ...]
    positions: tuple[PaperHeldPosition, ...]
    working_entries: tuple[PaperWorkingEntry, ...]
    modes: AccountModes
    settlement_pool: SettlementPool | None

    @field_validator("native_version", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native PAPER account requires the literal integer version 1")
        return value

    @field_serializer("pools", "positions", "working_entries", mode="wrap")
    def _canonical_rows(
        self,
        rows: tuple[object, ...],
        handler: SerializerFunctionWrapHandler,
        info: FieldSerializationInfo,
    ) -> object:
        if info.field_name == "pools":
            pools = cast("tuple[PoolBalance, ...]", rows)
            return cast(
                "object",
                handler(tuple(sorted(pools, key=lambda row: (row.venue.value, row.asset)))),
            )
        if info.field_name == "positions":
            positions = cast("tuple[HeldPosition, ...]", rows)
            return cast(
                "object",
                handler(tuple(sorted(positions, key=lambda row: (row.venue.value, row.symbol)))),
            )
        entries = cast("tuple[WorkingEntry, ...]", rows)
        return cast(
            "object",
            handler(
                tuple(
                    sorted(
                        entries, key=lambda row: (row.venue.value, row.symbol, row.client_order_id)
                    )
                )
            ),
        )

    @model_validator(mode="after")
    def _one_venue_one_of_each(self) -> Self:
        own = SEGMENTS_OF[self.venue_id]
        rows: list[ContractVenue] = [pool.venue for pool in self.pools]
        rows += [position.venue for position in self.positions]
        rows += [entry.venue for entry in self.working_entries]
        if any(segment not in own for segment in rows):
            raise ValueError("a pool, position or entry belongs to another venue's segment")
        for pool in self.pools:
            rule = _SEGMENT_RULES.get(pool.venue)
            if rule is None or (pool.asset == SettlementAsset.USD.value) != rule.usd_settled:
                raise ValueError(
                    "a USD pool belongs to a USD-settled segment, which holds no other pool"
                )
        if not wallet_modes_of(self.venue_id) and (
            self.modes.unified_wallet is not None or self.modes.pnl_usd_symbols is not None
        ):
            raise ValueError("only a multi-collateral wallet account reports its wallet modes")
        _distinct(((pool.venue, pool.asset) for pool in self.pools), "a margin pool")
        _distinct((position.key for position in self.positions), "a position instrument")
        _distinct((entry.client_order_id for entry in self.working_entries), "a client order id")
        if self.settlement_pool is not None:
            observed = self.settlement_pool
            if self.venue_id is not VenueId.KRAKEN or len(self.pools) != 1:
                raise ValueError("component settlement belongs to one Kraken USD pool")
            pool = self.pools[0]
            if (
                pool.asset != SettlementAsset.USD.value
                or pool.wallet_balance != observed.collateral_value
                or pool.margin_balance != observed.margin_equity
                or observed.as_of_utc_ns != self.as_of_utc_ns
            ):
                raise ValueError(
                    "component settlement must match the original account pool and moment"
                )
        return self

    def position(self, key: InstrumentKey) -> PaperHeldPosition | None:
        """The open position on the instrument ``key``, or None when the account is flat there."""
        return next((item for item in self.positions if item.key == key), None)

    def pool(self, venue: ContractVenue, asset: str) -> PaperPoolBalance | None:
        """The margin pool of ``asset`` on the segment ``venue``, or None when the account has
        none."""
        return next(
            (item for item in self.pools if item.venue is venue and item.asset == asset), None
        )

    def modes_supported(self, key: InstrumentKey, *, entry: bool) -> bool:
        """True when the account's modes allow a risk-increasing intent on ``key``.

        One-way and single-asset, both known (decision D-10, ``RISK.ACCOUNT_MODE_UNSUPPORTED``
        otherwise). For an ENTRY (``entry``: an entry action; a protection move is not one) on the
        account of a venue that reports the wallet modes (``wallet_modes_of``), also not a unified
        wallet (False, never None) and ``key``'s symbol among ``pnl_usd_symbols`` (Kraken task KR1,
        plan 4.4 and KC6).

        Raises:
            ValueError: ``key`` is not an instrument of this account's venue.
        """
        if key.venue is not self.venue_id:
            raise ValueError("the instrument belongs to another venue's account")
        modes = self.modes
        if modes.one_way is not True or modes.single_asset_ok is not True:
            return False
        if not entry or not wallet_modes_of(self.venue_id):
            return True
        symbols = modes.pnl_usd_symbols
        return modes.unified_wallet is False and symbols is not None and key.symbol in symbols


type NativeWorkingEntry = WorkingEntry | PaperWorkingEntry


type NativeAccountState = AccountState | PaperAccountState
type NativePoolBalance = PoolBalance | PaperPoolBalance


def working_price(entry: NativeWorkingEntry) -> Decimal:
    """An original LIMIT price only; a native MARKET bound cannot value every risk."""
    if type(entry) is PaperWorkingEntry:
        if entry.price is None:
            raise ValueError(
                "native PAPER MARKET has no original price for risk-increasing calculation"
            )
        return entry.price
    if not isinstance(entry, WorkingEntry):
        raise TypeError("an exact original working entry is required")
    return entry.price


def pool_fraction(pool: PoolBalance | PaperPoolBalance, name: str) -> Fraction:
    """Read one exact native amount without rounding the retained PAPER graph."""
    if name not in {"wallet_balance", "margin_balance", "available_balance"}:
        raise ValueError("unknown native pool amount")
    if type(pool) is PaperPoolBalance:
        value = getattr(pool, name)
        if type(value) is not PaperCashAmount:
            raise ValueError("native PAPER pool amount lost its original graph")
        return value.fraction()
    if type(pool) is not PoolBalance:
        raise TypeError("an exact original native pool is required")
    return Fraction(getattr(pool, name))


class LiveCapitalAllocation(_Input):
    """Original acknowledged per-account SYSTEM capital state, not a config row."""

    venue_id: VenueId
    mode: Literal["SMALL", "LADDER"]
    rung: Annotated[Positive, Field(le=1)]
    ai_share: Annotated[Positive, Field(le=1)] | None
    source_ref: Reference
    revision: Annotated[Count, Field(ge=1)]

    @model_validator(mode="after")
    def _approved_rung(self) -> Self:
        if self.rung not in (Decimal("0.10"), Decimal("0.25"), Decimal("0.50"), Decimal(1)):
            raise ValueError("capital state carries an approved SYSTEM rung")
        return self


class RiskInputs(_Input):
    """Everything one evaluation reads besides the intent, the limits and the bars (plan R3).

    ``now_utc_ns`` is the evaluation moment of the exchange-corrected clock (the only time the
    engine knows). ``accounts`` holds the account of each venue that could be read, at most one per
    ``VenueId``: a venue without one is not known (``account``). ``operating`` are the global facts
    and ``venue_operating`` the facts of each venue (at most one per venue);
    ``venue_authorizations`` the ``vau_`` of each venue that has one (at most one per venue).
    Instruments, brackets, fees and market facts cover the candidate instrument and every
    instrument of the book, keyed by ``InstrumentKey`` (one each per instrument, one bracket table
    per instrument and source); an instrument with no entry is not known (the engine rejects an
    entry that needs it). The closed bars go to the statistics stage separately (plan section 2).
    ``settlement`` is the price of one USDT in USD as last read and ``basis`` the basis state the
    composition root holds for it (``settlement.basis_state``; Kraken task KR1): both None on a
    book without a USD-settled venue (LEGACY BYTES, module docstring); without a quote the basis
    is UNKNOWN or None, and a quote comes with its basis. ``settlement_basis`` reads None as
    UNKNOWN. ``fast_use`` is what the book's FAST budget holds (Phase 10 task OP2; LEGACY BYTES):
    None is not known, and a FAST entry is then refused.
    """

    book: RiskBook
    native_paper: NativePaperDataSource | None = Field(default=None, exclude_if=_absent)
    live_capital_allocations: tuple[LiveCapitalAllocation, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    now_utc_ns: TimeNs
    accounts: tuple[AccountState | PaperAccountState, ...]
    operating: OperatingFacts
    venue_operating: tuple[VenueOperatingFacts, ...]
    venue_authorizations: tuple[VenueAuthorization, ...]
    global_quality: GlobalQuality
    instruments: tuple[InstrumentRiskSpec, ...]
    brackets: tuple[BracketTable, ...]
    fees: tuple[FeeRates, ...]
    markets: tuple[MarketFacts, ...]
    reservations: tuple[ReservationView, ...]
    outcomes: tuple[TradeOutcome, ...]
    live_authorization: LiveAuthorization | None
    # Every input is explicit: an empty projection means UNKNOWN, never ACTIVE/MATCHED.
    venue_activations: tuple[VenueActivationFacts, ...]
    coin_mappings: tuple[CoinMappingFacts, ...]
    settlement: SettlementQuote | None = Field(default=None, exclude_if=_absent)
    basis: BasisState | None = Field(default=None, exclude_if=_absent)
    settlement_history: SettlementHistory | None = Field(default=None, exclude_if=_absent)
    fast_use: FastBookUse | None = Field(default=None, exclude_if=_absent)

    @field_serializer("live_capital_allocations", mode="wrap")
    def _capital_rows(
        self,
        rows: tuple[LiveCapitalAllocation, ...],
        handler: SerializerFunctionWrapHandler,
    ) -> object:
        return cast("object", handler(tuple(sorted(rows, key=lambda row: row.venue_id.value))))

    @model_validator(mode="after")
    def _capital_accounts(self) -> Self:
        _distinct(
            (row.venue_id for row in self.live_capital_allocations), "capital allocation venue"
        )
        if self.live_capital_allocations and self.book is not RiskBook.LIVE:
            raise ValueError("live capital allocations belong to the LIVE book")
        return self

    @field_serializer(
        "accounts",
        "venue_operating",
        "venue_authorizations",
        "venue_activations",
        "instruments",
        "fees",
        "markets",
        "coin_mappings",
        "brackets",
        "reservations",
        "outcomes",
        mode="wrap",
    )
    def _canonical_rows(
        self,
        rows: tuple[object, ...],
        handler: SerializerFunctionWrapHandler,
        info: FieldSerializationInfo,
    ) -> object:
        if info.field_name in {
            "accounts",
            "venue_operating",
            "venue_authorizations",
            "venue_activations",
        }:
            venues = cast(
                "tuple[AccountState | VenueOperatingFacts | "
                "VenueAuthorization | VenueActivationFacts, ...]",
                rows,
            )
            return cast(
                "object", handler(tuple(sorted(venues, key=lambda row: row.venue_id.value)))
            )
        if info.field_name in {"instruments", "fees", "markets", "coin_mappings"}:
            instruments = cast(
                "tuple[InstrumentRiskSpec | FeeRates | MarketFacts | CoinMappingFacts, ...]", rows
            )
            return cast(
                "object",
                handler(tuple(sorted(instruments, key=lambda row: (row.venue.value, row.symbol)))),
            )
        if info.field_name == "brackets":
            brackets = cast("tuple[BracketTable, ...]", rows)
            return cast(
                "object",
                handler(
                    tuple(
                        sorted(
                            brackets,
                            key=lambda row: (row.venue.value, row.symbol, row.source.value),
                        )
                    )
                ),
            )
        if info.field_name == "reservations":
            reservations = cast("tuple[ReservationView, ...]", rows)
            return cast(
                "object", handler(tuple(sorted(reservations, key=lambda row: row.reservation_id)))
            )
        outcomes = cast("tuple[TradeOutcome, ...]", rows)
        return cast(
            "object",
            handler(tuple(sorted(outcomes, key=lambda row: (row.closed_utc_ns, row.trade_ref)))),
        )

    def canonical_snapshot(self) -> Self:
        """Revalidate the typed normal form before both calculation and hashing.

        Only keyed collections are sorted; bars, bracket tiers, sessions and executable
        plans retain their contract order. Revalidation also catches forged model_copy
        duplicates instead of choosing the first account, mapping or position.
        """
        data = self.model_dump(exclude_computed_fields=True)
        if self.native_paper is not None:
            # VALIDATE-AT-BOUNDARY-20261121: the native source is an immutable value validated
            # where it entered; it re-enters as that object, not as a dump to decode again.
            data["native_paper"] = self.native_paper
        return type(self).model_validate(data)

    @model_validator(mode="after")
    def _one_per_instrument_and_venue(self) -> Self:
        _distinct((account.venue_id for account in self.accounts), "an account venue")
        _distinct((facts.venue_id for facts in self.venue_operating), "a venue's operating facts")
        _distinct((item.venue_id for item in self.venue_authorizations), "a venue authorization")
        _distinct((spec.key for spec in self.instruments), "an instrument")
        _distinct((rates.key for rates in self.fees), "a fee instrument")
        _distinct((facts.key for facts in self.markets), "a market instrument")
        _distinct(((table.key, table.source) for table in self.brackets), "a bracket table source")
        _distinct((item.reservation_id for item in self.reservations), "a reservation id")
        _distinct((item.trade_ref for item in self.outcomes), "an outcome trade")
        _distinct((item.venue_id for item in self.venue_activations), "a venue activation")
        _distinct((item.key for item in self.coin_mappings), "an instrument mapping")
        if any(item.book is not self.book for item in self.reservations):
            raise ValueError("every reservation belongs to the book of the inputs")
        if any(item.book is not self.book for item in self.outcomes):
            raise ValueError("every outcome belongs to the book of the inputs")
        return self

    @model_validator(mode="after")
    def _basis_of_the_quote(self) -> Self:
        if self.settlement is None and self.basis not in {None, BasisState.UNKNOWN}:
            raise ValueError("without a settlement quote the basis is UNKNOWN or not given")
        if self.settlement is not None and self.basis is None:
            raise ValueError("a settlement quote comes with its basis state")
        return self

    @property
    def settlement_basis(self) -> BasisState:
        """The basis state; UNKNOWN when none was given (never OK by default)."""
        return BasisState.UNKNOWN if self.basis is None else self.basis

    @model_validator(mode="after")
    def _native_paper_originals(self) -> Self:
        native = any(type(account) is PaperAccountState for account in self.accounts)
        if self.native_paper is None:
            if native:
                raise ValueError("native PAPER accounts require their complete original source")
            return self
        if self.book is not RiskBook.PAPER or not native:
            raise ValueError("native PAPER source cannot enter another or empty account book")
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure late model dependency
            native_paper_projection,
        )
        from trader_domain.risk_reservations import (  # noqa: PLC0415 - avoid input/ledger cycle
            reservation_views,
        )

        projection = native_paper_projection(self.native_paper)
        if (
            type(self.native_paper) is NativePaperSourceV2
            and self.native_paper.recheck is not None
            and self.native_paper.recheck.evaluation_utc_ns != self.now_utc_ns
        ):
            raise ValueError("native PAPER recheck evaluation time differs from its input epoch")
        if (
            self.accounts != projection.accounts
            or self.reservations != reservation_views(projection.reservation_ledger).views
        ):
            raise ValueError(
                "native PAPER accounts/reservations differ from their same-cut originals"
            )
        return self

    def account(self, venue: VenueId) -> AccountState | PaperAccountState | None:
        """The account of ``venue``, or None when it could not be read (or is not connected)."""
        return next((item for item in self.accounts if item.venue_id is venue), None)

    def activation_of(self, venue: VenueId) -> VenueActivationFacts | None:
        return next((item for item in self.venue_activations if item.venue_id is venue), None)

    def coin_mapping(self, key: InstrumentKey) -> CoinMappingFacts | None:
        return next((item for item in self.coin_mappings if item.key == key), None)

    def operating_of(self, venue: VenueId) -> VenueOperatingFacts | None:
        """The operating facts of ``venue``, or None when none were supplied (not known)."""
        return next((item for item in self.venue_operating if item.venue_id is venue), None)

    def venue_authorization(self, venue: VenueId) -> VenueAuthorization | None:
        """The ``vau_`` of ``venue``, or None when the venue has none."""
        return next((item for item in self.venue_authorizations if item.venue_id is venue), None)

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The instrument filters of ``key``, or None."""
        return next((spec for spec in self.instruments if spec.key == key), None)

    def market(self, key: InstrumentKey) -> MarketFacts | None:
        """The market facts of ``key``, or None."""
        return next((facts for facts in self.markets if facts.key == key), None)

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The fees of ``key``, or None."""
        return next((rates for rates in self.fees if rates.key == key), None)

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every bracket table of ``key`` (one per source); ``best_bracket_table`` chooses."""
        return tuple(table for table in self.brackets if table.key == key)

    def trade_segments(self, trade_ref: str) -> frozenset[ContractVenue]:
        """The listing segments the trade ``trade_ref`` is found on: its reservations, and the
        positions and working entries of every account that carry it (one segment for a sound
        trade, none for a trade these inputs do not hold)."""
        found: set[ContractVenue] = {
            item.venue for item in self.reservations if item.trade_ref == trade_ref
        }
        for account in self.accounts:
            found.update(item.venue for item in account.positions if item.trade_ref == trade_ref)
            found.update(
                item.venue for item in account.working_entries if item.trade_ref == trade_ref
            )
        return frozenset(found)


def venue_binding_code(intent: TradeIntent, inputs: RiskInputs) -> RiskCode | None:
    """``RISK.VENUE_MISMATCH`` when ``intent`` acts on a trade bound to another listing segment.

    A trade binds to the segment of its first reservation (multi-venue task MV1): every later
    intent on that ``trade_ref`` (an ADD, a REDUCE, a CLOSE, a protection move, a cancel or a
    replacement) must name the same segment, so a trade never moves venue. An entry that opens a
    trade (``trade_ref`` NEW) binds nothing yet, and a trade these inputs do not hold is left to
    the other gates. A trade found on two segments is unsound: an entry-placing action on it is
    refused whatever its segment, while a reduction on one of its segments still passes (a
    reduction is never blocked by an unknown, INV-20). None when nothing is wrong.
    """
    if intent.trade_ref == NEW_TRADE:
        return None
    bound = inputs.trade_segments(intent.trade_ref)
    if not bound:
        return None
    if intent.venue not in bound or (len(bound) > 1 and intent.action in ENTRY_ACTIONS):
        return RiskCode.VENUE_MISMATCH
    return None
