"""The four Binance futures families and the record of one listed contract (L0).

"Which kind of contract is this symbol, what is it quoted and margined in, and what does a
quantity of it mean?" This module answers from the exchange's own words and from nothing else: a
symbol is never classified by the look of its name (the five Chinese-named symbols and
``BTCUSDT_261225`` show why), a status or a type this code does not know is ``UNKNOWN`` and never a
success, and a combination that no table row names is ``UNKNOWN`` too. It does no I/O, reads no
clock and holds no configuration value.

Owner document: research/binance.md BX-ENV-07 (non-ASCII symbols), BX-ENV-08 (``contractType``),
    BX-FLT-01 to 04 (filters, status) and BX-DC-16 (the universe filter that excludes TradFi);
    MARKET_INTELLIGENCE.md section 4 (universe) and section 11 (MI-Q02 price sanity, MI-Q03 book);
    the Phase 3 design of 2026-10-10 (decisions D18, D21 to D23 and task T5).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The families (LIVE 2026-10-10 08:10 UTC, the whole ``exchangeInfo`` of both hosts):

* USD-M ``fapi`` 924 symbols: ``PERPETUAL`` 703 (568 TRADING, 134 SETTLING, 1 PENDING_TRADING;
  underlying COIN 700 and INDEX 3: DEFIUSDT, BTCDOMUSDT, ALLUSDT), ``TRADIFI_PERPETUAL`` 217
  (EQUITY 179, HK_EQUITY 15, COMMODITY 8, KR_EQUITY 8, PREMARKET 4, CN_EQUITY 2, FX 1) and four
  quarterlies (``CURRENT_QUARTER`` and ``NEXT_QUARTER`` of BTCUSDT and ETHUSDT).
* COIN-M ``dapi`` 30 symbols: 20 ``PERPETUAL`` and 10 quarterlies, quoted in USD, margined in the
  coin, sized in contracts (``contractSize`` 100 for BTC, 10 for the rest). A quantity is a number
  of CONTRACTS: USD notional = contracts x contract size, coin value = contracts x contract size /
  price, truncated to 8 decimals (LIVE: 257 contracts at 82714.4 gave ``baseQty`` 0.31070768; the
  exact value is 0.3107076881, so the exchange truncates).

The user's group "USDT/USDC perpetual" is not only USDT and USDC: of the 568 TRADING perpetuals the
quote and margin asset is USDT 525, USDC 38, USD1 2, U 2 and BTC 1 (ETHBTC). The family is decided
by the contract type and the underlying, never by the quote asset, and the record carries
``margin_asset`` so that a report can show it.

``ContractRecord`` stores what the exchange said (raw text) and DERIVES the family, the status and
the underlying kind from it, so a record cannot disagree with itself. Changes of the delivery
contract at a quarter end (the ``CURRENT_QUARTER`` contract leaves the listing and the
``NEXT_QUARTER`` one is relabelled) are inferred from onboard dates and are UNVERIFIED.

Multi-venue (the multi-venue plan of 2026-10-16, .cache/mv-design/PLAN.md section 4.1 and task
MV0): ``ContractVenue`` is the LISTING SEGMENT, one host family of one venue, and gains
``BYBIT_LINEAR`` (Bybit USDT linear perpetuals) and ``OKX_SWAP`` (OKX USDT-margined swaps),
appended. What a quantity means is a TOTAL table per segment (``quantity_unit_of``): the base
coin on USD-M and Bybit, contracts of ``contract_size`` USD on COIN-M, contracts of
``contract_value`` coin on OKX (``ctVal x ctMult``; LIVE 2026-10-15: ``ctMult`` 1 on every SWAP
row, BTC-USDT-SWAP ``ctVal`` 0.01). Every USD-M and COIN-M result is unchanged. The venue
identity, the instrument key and the other venue words live in ``trader_domain.venues``.

Kraken (the Kraken plan of 2026-10-16, .cache/kr-design/PLAN.md section 4.1 and task KR0):
``ContractVenue`` gains ``KRAKEN_PF`` (Kraken Derivatives multi-collateral linear perpetuals,
symbols ``PF_<BASE>USD``, quoted, margined and settled in USD), appended. One contract is one base
unit (``contractSize`` 1 on every ``PF_`` row, LIVE 2026-10-16), so a quantity is BASE and the
record carries neither size field; its one family row is a perpetual on a COIN underlying, as on
Bybit and OKX. Every USD-M, COIN-M, Bybit and OKX result is unchanged.
"""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Context, Decimal
from enum import StrEnum
from types import FunctionType, MappingProxyType
from typing import Annotated, Final, cast

from pydantic import AfterValidator, BeforeValidator, Field, model_validator

from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    MARKET_EXCHANGE_MODELS_ORIGINALS,
    Asset,
    ContractType,
    ExchangeModel,
    NonNegative,
    RawText,
    Symbol,
    SymbolStatus,
    TimeMs,
    to_decimal,
)

COIN_VALUE_QUANTUM: Final = Decimal("1E-8")
"""``baseAssetPrecision`` is 8 on every row of both hosts (LIVE 2026-10-10): a coin value is cut,
not rounded, at the 8th decimal (the exchange's ``baseQty`` of a COIN-M trade)."""

_ARITHMETIC_MARGIN: Final = 20
_ARITHMETIC: Final = Context(prec=2 * DECIMAL_MAX_DIGITS + _ARITHMETIC_MARGIN, rounding=ROUND_DOWN)
"""Engineering bound, no document id: a product of two numbers of at most ``DECIMAL_MAX_DIGITS``
digits is exact, and a quotient keeps more digits than the 8 decimals that are cut from it."""
_TRIPLE_ARITHMETIC: Final = Context(
    prec=3 * DECIMAL_MAX_DIGITS + _ARITHMETIC_MARGIN, rounding=ROUND_DOWN
)
"""Engineering bound, no document id: a product of three such numbers (the OKX notional, quantity x
contract value x price) is exact."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class ContractVenue(StrEnum):
    """The LISTING SEGMENT of a contract: one host family of one venue (multi-venue plan 4.1).

    USD_M (Binance ``fapi``) and COIN_M (Binance ``dapi``), then, appended by the multi-venue task
    MV0, BYBIT_LINEAR (Bybit V5 ``category=linear``, the USDT perpetuals) and OKX_SWAP (OKX V5
    ``instType=SWAP``, the USDT-margined swaps), then, appended by the Kraken task KR0, KRAKEN_PF
    (Kraken Derivatives ``PF_`` multi-collateral linear perpetuals, settled in USD).
    ``trader_domain.venues.venue_of`` names the account of each. Members are appended only and
    never renamed. A branch written for the two Binance members must not send a third member to
    its second arm: every Binance-only path calls ``trader_domain.venues.require_binance_segment``
    first (tests/architecture/test_venue_static.py keeps it so).
    """

    USD_M = "USD_M"
    COIN_M = "COIN_M"
    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"
    KRAKEN_PF = "KRAKEN_PF"


class QuantityUnit(StrEnum):
    """What one unit of an order quantity is on a listing segment (multi-venue plan 4.1).

    BASE: the base coin (USD-M, Bybit linear and Kraken PF, where one contract is one base unit);
        notional = quantity x price.
    CONTRACT_INVERSE: contracts of ``contract_size`` USD each (COIN-M); notional = quantity x
        contract size, whatever the price.
    CONTRACT_LINEAR: contracts of ``contract_value`` coin each (OKX swap: ``ctVal x ctMult``);
        notional = quantity x contract value x price.
    """

    BASE = "BASE"
    CONTRACT_INVERSE = "CONTRACT_INVERSE"
    CONTRACT_LINEAR = "CONTRACT_LINEAR"


_QUANTITY_UNITS: Final = MappingProxyType(
    {
        ContractVenue.USD_M: QuantityUnit.BASE,
        ContractVenue.COIN_M: QuantityUnit.CONTRACT_INVERSE,
        ContractVenue.BYBIT_LINEAR: QuantityUnit.BASE,
        ContractVenue.OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
        ContractVenue.KRAKEN_PF: QuantityUnit.BASE,
    }
)


def quantity_unit_of(segment: ContractVenue) -> QuantityUnit:
    """The unit of an order quantity on ``segment`` (a total table).

    Raises:
        TypeError: ``segment`` is not a ``ContractVenue``.
    """
    value: object = segment
    if not isinstance(value, ContractVenue):
        raise TypeError("not a listing segment")
    return _QUANTITY_UNITS[value]


class ContractFamily(StrEnum):
    """The kind of a contract as the user groups them; ``UNKNOWN`` is the fail-closed member.

    The user sees four groups: USDT/USDC perpetuals, quarterlies, TradFi and COIN-M. COIN-M has two
    members here because a perpetual and a delivery contract of the COIN-M host differ in what the
    rollover does.
    """

    CRYPTO_PERPETUAL = "CRYPTO_PERPETUAL"
    QUARTERLY_DELIVERY = "QUARTERLY_DELIVERY"
    TRADIFI_PERPETUAL = "TRADIFI_PERPETUAL"
    COIN_M_PERPETUAL = "COIN_M_PERPETUAL"
    COIN_M_DELIVERY = "COIN_M_DELIVERY"
    UNKNOWN = "UNKNOWN"

    @property
    def user_group(self) -> str:
        """The group name the user sees (reports use these four words, UNKNOWN shows as such)."""
        return _USER_GROUPS[self]

    @property
    def is_delivery(self) -> bool:
        """True for a dated delivery contract (a quarterly of either host)."""
        return self in _DELIVERY_FAMILIES

    @property
    def is_known(self) -> bool:
        """False only for ``UNKNOWN``."""
        return self is not ContractFamily.UNKNOWN


_USER_GROUPS: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: "USDT/USDC perpetual",
        ContractFamily.QUARTERLY_DELIVERY: "quarterly",
        ContractFamily.TRADIFI_PERPETUAL: "TradFi",
        ContractFamily.COIN_M_PERPETUAL: "COIN-M",
        ContractFamily.COIN_M_DELIVERY: "COIN-M",
        ContractFamily.UNKNOWN: "unknown",
    }
)
_DELIVERY_FAMILIES: Final = frozenset(
    {ContractFamily.QUARTERLY_DELIVERY, ContractFamily.COIN_M_DELIVERY}
)


class SessionGroup(StrEnum):
    """The key under which ``tradingSchedule`` and the ``tradingSession`` stream report a session.

    ``NONE`` is the group of a symbol that has no schedule key: crypto coins, the three index
    perpetuals and the pre-IPO (PREMARKET) symbols (LIVE 2026-10-10: the schedule has exactly the
    six keys below).
    """

    EQUITY = "EQUITY"
    COMMODITY = "COMMODITY"
    KR_EQUITY = "KR_EQUITY"
    HK_EQUITY = "HK_EQUITY"
    CN_EQUITY = "CN_EQUITY"
    FX = "FX"
    NONE = "NONE"


class UnderlyingKind(StrEnum):
    """``underlyingType`` of a symbol (LIVE 2026-10-10); unknown text is ``UNKNOWN``."""

    COIN = "COIN"
    INDEX = "INDEX"
    EQUITY = "EQUITY"
    HK_EQUITY = "HK_EQUITY"
    KR_EQUITY = "KR_EQUITY"
    CN_EQUITY = "CN_EQUITY"
    COMMODITY = "COMMODITY"
    FX = "FX"
    PREMARKET = "PREMARKET"
    UNKNOWN = "UNKNOWN"

    @property
    def session_group(self) -> SessionGroup:
        """The schedule key that governs this underlying; ``NONE`` for COIN, INDEX, PREMARKET."""
        return _SESSION_GROUPS.get(self, SessionGroup.NONE)


_SESSION_GROUPS: Final = MappingProxyType(
    {
        UnderlyingKind.EQUITY: SessionGroup.EQUITY,
        UnderlyingKind.HK_EQUITY: SessionGroup.HK_EQUITY,
        UnderlyingKind.KR_EQUITY: SessionGroup.KR_EQUITY,
        UnderlyingKind.CN_EQUITY: SessionGroup.CN_EQUITY,
        UnderlyingKind.COMMODITY: SessionGroup.COMMODITY,
        UnderlyingKind.FX: SessionGroup.FX,
    }
)


def parse_underlying_kind(text: object) -> UnderlyingKind:
    """The ``UnderlyingKind`` named by ``text``; anything else (no string, unknown) is UNKNOWN."""
    if isinstance(text, str):
        try:
            return UnderlyingKind(text.strip())
        except ValueError:
            return UnderlyingKind.UNKNOWN
    return UnderlyingKind.UNKNOWN


def parse_contract_type(text: object) -> ContractType:
    """The ``ContractType`` named by ``text``; anything else (not a string, unknown) is UNKNOWN."""
    if isinstance(text, str):
        try:
            return ContractType(text.strip())
        except ValueError:
            return ContractType.UNKNOWN
    return ContractType.UNKNOWN


def parse_symbol_status(text: object) -> SymbolStatus:
    """The ``SymbolStatus`` named by ``text``; anything else (not a string, unknown) is UNKNOWN.

    An unknown status is never ``TRADING`` (BX-DC-16: only TRADING allows an entry).
    """
    if isinstance(text, str):
        try:
            return SymbolStatus(text.strip())
        except ValueError:
            return SymbolStatus.UNKNOWN
    return SymbolStatus.UNKNOWN


def parse_session_group(text: object) -> SessionGroup | None:
    """The schedule group named by ``text`` (one of the six keys), or None for anything else.

    ``SessionGroup.NONE`` is never produced from text: it is not a key the exchange sends.
    """
    if isinstance(text, str):
        try:
            group = SessionGroup(text.strip())
        except ValueError:
            return None
        return None if group is SessionGroup.NONE else group
    return None


# ---------------------------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------------------------

_CRYPTO_UNDERLYINGS: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})
_TRADIFI_UNDERLYINGS: Final = frozenset(
    {
        UnderlyingKind.EQUITY,
        UnderlyingKind.HK_EQUITY,
        UnderlyingKind.KR_EQUITY,
        UnderlyingKind.CN_EQUITY,
        UnderlyingKind.COMMODITY,
        UnderlyingKind.FX,
        UnderlyingKind.PREMARKET,
    }
)
_COIN_ONLY: Final = frozenset({UnderlyingKind.COIN})

_RULES: Final = MappingProxyType(
    {
        (ContractVenue.USD_M, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _CRYPTO_UNDERLYINGS,
        ),
        (ContractVenue.USD_M, ContractType.TRADIFI_PERPETUAL): (
            ContractFamily.TRADIFI_PERPETUAL,
            _TRADIFI_UNDERLYINGS,
        ),
        (ContractVenue.USD_M, ContractType.CURRENT_QUARTER): (
            ContractFamily.QUARTERLY_DELIVERY,
            _COIN_ONLY,
        ),
        (ContractVenue.USD_M, ContractType.NEXT_QUARTER): (
            ContractFamily.QUARTERLY_DELIVERY,
            _COIN_ONLY,
        ),
        (ContractVenue.COIN_M, ContractType.PERPETUAL): (
            ContractFamily.COIN_M_PERPETUAL,
            _COIN_ONLY,
        ),
        (ContractVenue.COIN_M, ContractType.CURRENT_QUARTER): (
            ContractFamily.COIN_M_DELIVERY,
            _COIN_ONLY,
        ),
        (ContractVenue.COIN_M, ContractType.NEXT_QUARTER): (
            ContractFamily.COIN_M_DELIVERY,
            _COIN_ONLY,
        ),
        (ContractVenue.BYBIT_LINEAR, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
        (ContractVenue.OKX_SWAP, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
        (ContractVenue.KRAKEN_PF, ContractType.PERPETUAL): (
            ContractFamily.CRYPTO_PERPETUAL,
            _COIN_ONLY,
        ),
    }
)
"""(venue, contract type) -> (family, underlyings allowed). Every other combination is UNKNOWN,
among them the monthly and ``PERPETUAL_DELIVERING`` types (not seen on either host, LIVE
2026-10-10) and a TradFi type on a coin underlying.

The Bybit and OKX rows (multi-venue task MV0): crypto only on those venues (the user's answer Q1
of the multi-venue plan, 2026-10-16), so the one row of each segment is a perpetual on a COIN
underlying and everything else there (their stock, ETF, commodity and forex perpetuals, a dated
future) is UNKNOWN and never traded. Their adapters (tasks MV7 and MV8) write the words of this
vocabulary: ``PERPETUAL`` for Bybit ``LinearPerpetual`` and for an OKX ``SWAP`` of ``ctType``
linear, ``COIN`` for a crypto underlying, and the symbol itself as the ``pair`` (neither venue has
a separate pair field, and a perpetual is its own pair here as on USD-M).

The Kraken row (Kraken task KR0, plan 4.1): the same rule. Its adapter (task KR6) writes
``PERPETUAL`` only for a ``PF_`` perpetual row, ``COIN`` only for the 13 crypto categories of the
instruments list (every other category, the xStocks and Pre-IPO rows among them, is UNKNOWN) and
the symbol itself as the ``pair``. Until task KR1 the risk inputs admit only family UNKNOWN on
this segment (``risk_inputs._SEGMENT_RULES``), so a Kraken entry is refused."""

_NAME_SAME_AS_PAIR: Final = frozenset(
    {
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.TRADIFI_PERPETUAL,
    }
)


def classify_contract(
    venue: ContractVenue,
    contract_type: str,
    underlying_type: str | None,
    symbol: str,
    pair: str | None,
) -> ContractFamily:
    """The family of a listed contract, from the words of ``exchangeInfo``; UNKNOWN if unmapped.

    ``contract_type`` and ``underlying_type`` are the raw texts of the row. The family is decided
    by the table ``_RULES`` on (venue, contract type), and the underlying must be one that the
    family allows (a TRADIFI_PERPETUAL on a coin, or a perpetual on a stock, is UNKNOWN). The quote
    asset plays no part (USD1, U and BTC quoted perpetuals are crypto perpetuals) and the symbol
    text is never parsed. ``symbol`` and ``pair`` are only compared with each other, as a sanity
    check of the row: a USD-M perpetual is its own pair (``BTCUSDT`` / ``BTCUSDT``), every other
    contract is not (``BTCUSDT_261225`` / ``BTCUSDT``, ``BTCUSD_PERP`` / ``BTCUSD``); a ``pair``
    of None skips that check. A row that fails it is UNKNOWN (LIVE 2026-10-10: all 954 rows of
    both hosts pass).
    """
    venue_value: object = venue
    symbol_value: object = symbol
    if (
        not isinstance(venue_value, ContractVenue)
        or not isinstance(symbol_value, str)
        or not symbol_value
    ):
        return ContractFamily.UNKNOWN
    rule = _RULES.get((venue_value, parse_contract_type(contract_type)))
    if rule is None:
        return ContractFamily.UNKNOWN
    family, underlyings = rule
    if parse_underlying_kind(underlying_type) not in underlyings:
        return ContractFamily.UNKNOWN
    if pair is not None:
        is_own_pair = pair == symbol
        if is_own_pair != (family in _NAME_SAME_AS_PAIR):
            return ContractFamily.UNKNOWN
    return family


# ---------------------------------------------------------------------------------------------
# The record of one listed contract
# ---------------------------------------------------------------------------------------------


def _above_zero(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("must be greater than zero")
    return value


PositiveDecimal = Annotated[
    Decimal, BeforeValidator(to_decimal), AfterValidator(_above_zero), Field(allow_inf_nan=False)
]
"""A finite Decimal above zero (a contract size, a contract value)."""


@dataclass(frozen=True, slots=True)
class _SegmentSizes:
    """Which size fields a record of one listing segment carries (each one exactly or never)."""

    label: str
    """The start of a sentence about such a contract: "a USD-M", "an OKX swap"."""
    contract_size: bool
    contract_value: bool


_SEGMENT_SIZES: Final = MappingProxyType(
    {
        ContractVenue.USD_M: _SegmentSizes("a USD-M", contract_size=False, contract_value=False),
        ContractVenue.COIN_M: _SegmentSizes("a COIN-M", contract_size=True, contract_value=False),
        ContractVenue.BYBIT_LINEAR: _SegmentSizes(
            "a Bybit linear", contract_size=False, contract_value=False
        ),
        ContractVenue.OKX_SWAP: _SegmentSizes(
            "an OKX swap", contract_size=False, contract_value=True
        ),
        ContractVenue.KRAKEN_PF: _SegmentSizes(
            "a Kraken perpetual", contract_size=False, contract_value=False
        ),
    }
)
"""The TOTAL per-segment rule of ``ContractRecord`` (multi-venue task MV0): USD-M, Bybit linear and
Kraken PF (task KR0) carry neither size, COIN-M carries its contract size (USD per contract), OKX
swap its contract value (coin per contract). A test pins that it agrees with
``quantity_unit_of``."""


def _size_problem(record: "ContractRecord") -> str | None:
    """The first size field that ``record`` has against the rule of its segment, as a sentence."""
    sizes = _SEGMENT_SIZES[record.venue]
    for name, required, value in (
        ("contract size", sizes.contract_size, record.contract_size),
        ("contract value", sizes.contract_value, record.contract_value),
    ):
        if required and value is None:
            return f"{sizes.label} contract needs its {name}"
        if not required and value is not None:
            return f"{sizes.label} contract has no {name}"
    return None


def decimal_text(value: Decimal) -> str:
    """The canonical text of a Decimal: plain digits, no exponent, no trailing zeros, zero as "0".

    Equal numbers give equal text (``0.10`` and ``0.1`` both give ``0.1``), which is what makes a
    flat record (``to_record``) deterministic. Used by every recordable model of Phase 3.

    Raises:
        ValueError: ``value`` is not a finite Decimal.
    """
    number: object = value
    if not isinstance(number, Decimal) or not number.is_finite():
        raise ValueError("only a finite Decimal has a canonical text")
    if value == 0:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


class ContractRecord(ExchangeModel):
    """One symbol of ``exchangeInfo``, either host, with what Phase 3 needs from its filters.

    Not an ``InstrumentSpec``: that model requires a ``status`` and a ``MIN_NOTIONAL`` filter and
    the COIN-M listing has neither (``contractStatus``, no notional filter).

    The raw texts are stored; ``family``, ``status``, ``underlying`` and ``contract_type`` are
    derived from them on access, so a record cannot disagree with itself and an unknown text is
    ``UNKNOWN``. A zero filter value means the rule is disabled (BX-FLT-02) and is kept as zero.
    ``contract_size`` is set for COIN-M and only for COIN-M; ``contract_value`` (coin per contract,
    ``ctVal x ctMult``) for OKX swap and only for it (``_SEGMENT_SIZES``, a total table). ``venue``
    is the listing segment. ``delivery_ms`` of a live perpetual is a far-future sentinel (LIVE:
    4133404800000); a SETTLING perpetual carries its real settlement time.
    """

    symbol: Symbol
    pair: Symbol
    venue: ContractVenue
    contract_type_raw: RawText
    status_raw: RawText
    underlying_raw: RawText
    base_asset: Asset
    quote_asset: Asset
    margin_asset: Asset
    tick_size: NonNegative
    step_size: NonNegative
    min_price: NonNegative
    max_price: NonNegative
    contract_size: PositiveDecimal | None = None
    delivery_ms: TimeMs | None = None
    onboard_ms: TimeMs | None = None
    percent_price_up: NonNegative | None = None
    percent_price_down: NonNegative | None = None
    min_notional: NonNegative | None = None
    contract_value: PositiveDecimal | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "ContractRecord":
        problem = _size_problem(self)
        if problem is not None:
            raise ValueError(problem)
        if self.max_price > 0 and self.min_price > self.max_price:
            raise ValueError("min_price is above max_price")
        up, down = self.percent_price_up, self.percent_price_down
        if (up is None) != (down is None):
            raise ValueError("percent_price_up and percent_price_down come together")
        if up is not None and down is not None and down > up:
            raise ValueError("percent_price_down is above percent_price_up")
        return self

    # -- derived classification --------------------------------------------------------------

    @property
    def contract_type(self) -> ContractType:
        """The contract type; UNKNOWN for text this code does not know."""
        return parse_contract_type(self.contract_type_raw)

    @property
    def status(self) -> SymbolStatus:
        """The trading status; UNKNOWN for text this code does not know (never TRADING)."""
        return parse_symbol_status(self.status_raw)

    @property
    def underlying(self) -> UnderlyingKind:
        """The underlying kind; UNKNOWN for text this code does not know."""
        return parse_underlying_kind(self.underlying_raw)

    @property
    def family(self) -> ContractFamily:
        """The family (``classify_contract`` over this record's own words)."""
        return classify_contract(
            self.venue, self.contract_type_raw, self.underlying_raw, self.symbol, self.pair
        )

    @property
    def session_group(self) -> SessionGroup:
        """The schedule key of the underlying; NONE for coins, indexes and PREMARKET symbols."""
        return self.underlying.session_group

    @property
    def is_trading(self) -> bool:
        """True only for status TRADING (BX-DC-16)."""
        return self.status is SymbolStatus.TRADING

    @property
    def quantity_unit(self) -> QuantityUnit:
        """What one unit of quantity is on this record's segment (``quantity_unit_of``)."""
        return quantity_unit_of(self.venue)

    @property
    def is_inverse(self) -> bool:
        """True for a COIN-M contract: quoted in USD, sized in contracts, margined in the coin."""
        return self.quantity_unit is QuantityUnit.CONTRACT_INVERSE

    @property
    def is_delivery(self) -> bool:
        """True for a dated delivery contract (a quarterly of either host)."""
        return self.family.is_delivery

    # -- sizes -------------------------------------------------------------------------------

    def notional(self, price: Decimal, qty: Decimal) -> Decimal:
        """The size of ``qty`` at ``price``: quote currency (linear) or USD (inverse).

        Per ``quantity_unit``. BASE (USD-M, Bybit linear): ``price x qty`` in the QUOTE asset
        (USDT, USDC, USD1, U or BTC). CONTRACT_INVERSE (COIN-M): ``qty`` is a number of contracts
        and the size in USD is ``qty x contract_size``, whatever the price. CONTRACT_LINEAR (OKX
        swap): ``qty`` is a number of contracts of ``contract_value`` coin each, so the size is
        ``qty x contract_value x price`` in the quote asset, exact. The price is always required
        to be positive.

        Raises:
            ValueError: ``price`` is not a finite positive Decimal or ``qty`` is not a finite
                non-negative Decimal.
        """
        _check_price_and_quantity(price, qty)
        unit = self.quantity_unit
        if unit is QuantityUnit.CONTRACT_INVERSE and self.contract_size is not None:
            return _ARITHMETIC.multiply(qty, self.contract_size)
        if unit is QuantityUnit.CONTRACT_LINEAR and self.contract_value is not None:
            coins = _ARITHMETIC.multiply(qty, self.contract_value)
            return _TRIPLE_ARITHMETIC.multiply(coins, price)
        return _ARITHMETIC.multiply(price, qty)

    def coin_value(self, price: Decimal, qty: Decimal) -> Decimal:
        """The size of ``qty`` at ``price`` in the BASE coin.

        BASE: ``qty`` already is a base quantity. CONTRACT_INVERSE: ``qty x contract_size / price``
        cut (not rounded) at the 8th decimal, as the exchange does (LIVE: 257 contracts at 82714.4
        with contract size 100 is 0.31070768). CONTRACT_LINEAR: ``qty x contract_value``, exact
        (no division: 0.01 contracts of 0.01 BTC are 0.0001 BTC).

        Raises:
            ValueError: as for ``notional``.
        """
        _check_price_and_quantity(price, qty)
        unit = self.quantity_unit
        if unit is QuantityUnit.CONTRACT_LINEAR and self.contract_value is not None:
            return _ARITHMETIC.multiply(qty, self.contract_value)
        if unit is not QuantityUnit.CONTRACT_INVERSE or self.contract_size is None:
            return qty
        quotient = _ARITHMETIC.divide(_ARITHMETIC.multiply(qty, self.contract_size), price)
        return quotient.quantize(COIN_VALUE_QUANTUM, rounding=ROUND_DOWN, context=_ARITHMETIC)

    def to_record(self) -> dict[str, str | int]:
        """The canonical flat record: sorted keys, text and ints only, absent values left out."""
        record: dict[str, str | int] = {
            "kind": "contract",
            "symbol": self.symbol,
            "pair": self.pair,
            "venue": self.venue.value,
            "family": self.family.value,
            "contract_type": self.contract_type_raw,
            "status": self.status_raw,
            "underlying": self.underlying_raw,
            "base_asset": self.base_asset,
            "quote_asset": self.quote_asset,
            "margin_asset": self.margin_asset,
            "tick_size": decimal_text(self.tick_size),
            "step_size": decimal_text(self.step_size),
            "min_price": decimal_text(self.min_price),
            "max_price": decimal_text(self.max_price),
        }
        optional_decimals = {
            "contract_size": self.contract_size,
            "percent_price_up": self.percent_price_up,
            "percent_price_down": self.percent_price_down,
            "min_notional": self.min_notional,
            "contract_value": self.contract_value,
        }
        record.update(
            {
                name: decimal_text(value)
                for name, value in optional_decimals.items()
                if value is not None
            }
        )
        if self.delivery_ms is not None:
            record["delivery_ms"] = self.delivery_ms
        if self.onboard_ms is not None:
            record["onboard_ms"] = self.onboard_ms
        return dict(sorted(record.items()))


def _in_range(value: Decimal) -> bool:
    """True when ``value`` is inside the bounds every number of the models obeys (40 digits and an
    exponent of at most 30), so that the exact arithmetic below can never run out of precision."""
    return (
        len(value.as_tuple().digits) <= DECIMAL_MAX_DIGITS
        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT
    )


def _check_price_and_quantity(price: Decimal, qty: Decimal) -> None:
    price_value: object = price
    qty_value: object = qty
    if not isinstance(price_value, Decimal) or not price_value.is_finite() or price_value <= 0:
        raise ValueError("price must be a finite Decimal above zero")
    if not isinstance(qty_value, Decimal) or not qty_value.is_finite() or qty_value < 0:
        raise ValueError("quantity must be a finite Decimal, zero or more")
    # A finite number outside the bounds used to reach the quantize of ``coin_value`` and raise
    # decimal.InvalidOperation instead of the documented ValueError (wire finding W6).
    if not (_in_range(price_value) and _in_range(qty_value)):
        raise ValueError("price or quantity is outside the supported range")


# Original market-channel callbacks are retained by their defining producer.
def market_contract_family_check() -> None:
    """Authenticate only the project callbacks consumed by the native market wire."""
    for function, code, namespace, bindings, missing in _MARKET_CONTRACT_FAMILY_DEPENDENCIES:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, missing) is not value for key, value in bindings)
        ):
            raise _MARKET_CONTRACT_FAMILY_ERROR("MARKET_SOURCE_REFUSED")
        function()
    for name, owner, metaclass, mro, bindings in _MARKET_CONTRACT_FAMILY_CLASSES:
        current_mro = type.__getattribute__(owner, "__mro__")
        current = type.__getattribute__(owner, "__dict__")
        if (
            _MARKET_CONTRACT_FAMILY_NAMESPACE.get(name, _MARKET_CONTRACT_FAMILY_ABSENT) is not owner
            or type(owner) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or len(current) != len(bindings)
            or any(
                current.get(key, _MARKET_CONTRACT_FAMILY_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_CONTRACT_FAMILY_ERROR("MARKET_SOURCE_REFUSED")
    for function, code, namespace, bindings, closure, contents in _MARKET_CONTRACT_FAMILY_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(
                namespace.get(key, _MARKET_CONTRACT_FAMILY_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_CONTRACT_FAMILY_ERROR("MARKET_SOURCE_REFUSED")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_CONTRACT_FAMILY_ERROR("MARKET_SOURCE_REFUSED")
        except ValueError:
            raise _MARKET_CONTRACT_FAMILY_ERROR("MARKET_SOURCE_REFUSED") from None


_MARKET_CONTRACT_FAMILY_ABSENT: Final = object()
_MARKET_CONTRACT_FAMILY_ERROR: Final = ValueError
_MARKET_CONTRACT_FAMILY_NAMESPACE: Final = globals()
_MARKET_CONTRACT_FAMILY_DEPENDENCIES: Final = (MARKET_EXCHANGE_MODELS_ORIGINALS,)
_MARKET_CONTRACT_FAMILY_CLASSES: Final = tuple(
    (
        owner.__name__,
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for owner in (
        ContractRecord,
        ContractVenue,
        ContractFamily,
        SessionGroup,
        _SegmentSizes,
    )
)
_MARKET_CONTRACT_FAMILY_METHODS: Final = tuple(
    function
    for owner, names in ((ContractRecord, ("_consistent",)),)
    for name in names
    for descriptor in (type.__getattribute__(owner, "__dict__").get(name),)
    for function in (descriptor.fget if type(descriptor) is property else descriptor,)
    if type(function) is FunctionType
)
_MARKET_CONTRACT_FAMILY_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _MARKET_CONTRACT_FAMILY_ABSENT))
            for key in function.__code__.co_names
            if key != "_MARKET_CONTRACT_FAMILY_FUNCTIONS"
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for raw in (
        market_contract_family_check,
        _above_zero,
        _size_problem,
        *_MARKET_CONTRACT_FAMILY_METHODS,
    )
    for function in (cast("FunctionType", raw),)
)
MARKET_CONTRACT_FAMILY_ORIGINALS: Final = (
    market_contract_family_check,
    market_contract_family_check.__code__,
    market_contract_family_check.__globals__,
    tuple(
        (key, market_contract_family_check.__globals__.get(key, _MARKET_CONTRACT_FAMILY_ABSENT))
        for key in market_contract_family_check.__code__.co_names
    ),
    _MARKET_CONTRACT_FAMILY_ABSENT,
)
