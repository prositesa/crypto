"""The coin map of the multi-venue build (L0): which coin each listed instrument trades, at what
multiplier, and whether that is known well enough to trade it or to count it as one bet.

"Is Bybit ``SHIB1000USDT`` the same bet as the USD-M ``1000SHIBUSDT`` and the OKX
``SHIB-USDT-SWAP``, and how do their prices and quantities translate?" One coin on two venues is
ONE bet (multi-venue plan conflict C8): the risk engine sums exposure per coin, the router sends a
decision on a coin to one venue, and the brains see a coin by its reference symbol. A wrong split
(two names of one token kept apart) UNDER-counts exposure, so every rule here fails closed.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.1
    "Identity", check K8, conflicts C8, C16 and C17, task MV2; the user's answers Q1 to Q3 of its
    section 9) and the rule of ``contract_family`` that a symbol is never classified by the look of
    its name.
Filled in: multi-venue task MV2.

The rules:

* THE COIN FIELD. Each venue names the coin of a contract in its own field: Binance ``baseAsset``,
  Bybit ``baseCoin``, OKX ``ctValCcy`` (``CoinListing.coin_text``). A field may carry a MULTIPLIER
  (LIVE 2026-10-15: Binance ``1000SHIB``, Bybit ``SHIB1000`` and ``1000000MOG``): the closed grammar
  of ``parse_coin`` reads a prefix OR a suffix power of ten in {1000000, 100000, 10000, 1000, 100,
  10}, or the prefix ``1M``, and nothing else. The leftover must be a valid ``CoinKey`` whose
  first (prefix) or last (suffix) character is not a digit, so ``1INCH``, ``API3``, ``HK1810`` and
  ``0G`` keep their names; a field that parses both ways is ambiguous and maps to no coin.
* A NAME NEVER DECIDES ALONE. Every coin has ONE reference instrument: the trading USD-M USDT
  perpetual when Binance lists one, else the Bybit one, else the OKX one (plan 4.1). Another
  instrument of the same venue whose coin field is exactly the reference's (USD-M ``BTCUSDC``,
  COIN-M ``BTCUSD_PERP``, a quarterly) is matched by that venue's own word. Every OTHER instrument,
  that is every cross-venue match and every match through a different multiplier, is MATCHED only
  when CONFIRMED by price: its price per coin (mark / multiplier) is within ``max_price_dev`` of
  the reference's on at least ``confirm_reads`` reads, the first and the last at least
  ``confirm_gap_s`` apart, and on NO read outside it (then it is CONFLICT; LIVE 2026-10-15: OKX
  ``QNT`` at 37.12 against 206.62 on Bybit, OKX ``BB`` about 1000 times Bybit's). Until then it is
  UNMAPPED. The caller decides how far back the reads go, so a conflict lasts as long as the read
  that showed it stays in the caller's window.
* THE ALIAS CHECK. A coin that Binance does not list at all (listed on Bybit or OKX only, or on
  both: plan K8 counts both against the Binance rows) may be a Binance coin under another ticker
  (Bybit ``PUMPFUN`` and ``RAYDIUM``). Against EVERY Binance coin that has a reference instrument:
  when its price per coin at the latest read sits within ``max_price_dev`` of a power of ten of
  that coin's, and the 1-minute return correlation of the two reference instruments over
  ``ALIAS_BARS`` bars is at least ``alias_rho``, it is ALIAS_SUSPECT, not tradable. A price or a
  series that is missing, too short or flat leaves the check undone, and an undone check is
  ALIAS_SUSPECT too: unknown never clears a coin.
* A Binance TradFi perpetual's underlying is a TradFi asset, not a coin: its name lives APART from
  coin names (grouped by name and class; ``CoinMap.tradfi_references``), because one name can be
  both (LIVE 2026-10-15: USD-M ``1000CATUSDT`` is the CAT token, ``CATUSDT`` is Caterpillar).
* Bybit and OKX also list stock, ETF, commodity and forex perpetuals; the user trades crypto only
  there (answer Q1), so ``bybit_underlying`` and ``okx_underlying`` give a crypto row the
  underlying ``COIN`` and everything else ``UNKNOWN`` (family UNKNOWN, never matched). Bybit
  innovation-zone coins are crypto; ST-tagged ("special treatment") symbols are refused for entries
  (answer Q2: ``bybit_special_treatment``, ``CoinEntry.tradable``). A name never decides alone,
  but a pinned base-coin row may refuse one: tokenized gold and other real-world-asset tokens
  (``GOLD_RWA_COINS``: ``XAUT``, ``PAXG``) are TradFi, not crypto, whatever the venue's crypto
  type says (FV plan .cache/fv-design/PLAN.md C-FV22 and hand-off H-FV8, the user's Q-FV-30
  default of 2026-10-23; LIVE 2026-10-15: Bybit ``XAUTUSDT`` and ``PAXGUSDT`` carry an EMPTY
  ``symbolType``), so both classifiers give them ``UNKNOWN`` (task FV6 later gives them
  TRADIFI_PERPETUAL, switched OFF). Binance names its own underlying and keeps it.
* Translation: ``CoinMap.price_to_reference`` moves a price to the reference instrument's units
  (exact: the multipliers are powers of ten), ``CoinMap.qty_to_coin`` a quantity to coins (the
  contract record's own unit rule, then the multiplier). Both refuse an instrument that is not
  MATCHED: a multiplier counts only when it is confirmed.

Every table is keyed by a ``ContractVenue`` or a ``VenueId`` and is TOTAL, so a fourth venue is
added by rows. No I/O, no clock (the moments are data), no configuration value: the four numbers
are ``CoinMapPolicy``, built by the caller from the class C keys ``map.max_price_dev``,
``map.confirm_reads``, ``map.confirm_gap_s`` and ``map.alias_rho``.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    UnderlyingKind,
)
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.risk_intent import ReferenceSymbol
from trader_domain.venues import InstrumentKey, VenueId, coin_key, venue_of

__all__ = [
    "ALIAS_BARS",
    "GOLD_RWA_COINS",
    "MAX_PRICE_DEV",
    "MINUTE_MS",
    "MULTIPLIER_POWERS",
    "MULTIPLIER_PREFIX_MILLION",
    "REFERENCE_QUOTE",
    "AliasCandidate",
    "CoinEntry",
    "CoinListing",
    "CoinMap",
    "CoinMapPolicy",
    "CoinName",
    "MarkRead",
    "MatchReason",
    "MatchState",
    "MinuteCloses",
    "alias_candidates",
    "build_coin_map",
    "bybit_special_treatment",
    "bybit_underlying",
    "gold_rwa_coin",
    "near_power_of_ten",
    "okx_underlying",
    "parse_coin",
    "returns_correlated",
]


# ---------------------------------------------------------------------------------------------
# Constants of the plan (task MV2)
# ---------------------------------------------------------------------------------------------

MULTIPLIER_POWERS: Final[tuple[int, ...]] = (1_000_000, 100_000, 10_000, 1_000, 100, 10)
"""The powers of ten a coin field may carry as a prefix or a suffix (plan task MV2, closed)."""
MULTIPLIER_PREFIX_MILLION: Final = "1M"
"""The one written prefix: ``1MBABYDOGE`` is 1000000 BABYDOGE."""
_MILLION: Final = 1_000_000
ALIAS_BARS: Final = 1440
"""The alias check correlates the 1-minute returns of the last 1440 bars (plan task MV2)."""
MINUTE_MS: Final = 60_000
REFERENCE_QUOTE: Final = "USDT"
"""A reference instrument is a USDT perpetual (plan 4.1)."""
_MS_PER_S: Final = 1000
_MIN_CONFIRM_READS: Final = 2
"""A confirmation compares at least two reads a gap apart ("2 reads at least 60 s apart")."""
MAX_PRICE_DEV: Final = Decimal("0.5")
"""The widest price deviation a policy may set (technical bound, no document id): up to 0.9 the
three powers that ``near_power_of_ten`` tries are the only candidates, and half the price is
already no confirmation at all."""
_MIN_RETURNS: Final = 3
"""Below three returns a correlation says nothing; the alias check never uses fewer."""

_EXACT: Final = Context(prec=4 * DECIMAL_MAX_DIGITS + 20, rounding=ROUND_HALF_EVEN)
"""Engineering bound, no document id: a product of three numbers of at most ``DECIMAL_MAX_DIGITS``
digits and a power of ten is exact in it (the price comparisons below never divide)."""
_CORRELATION: Final = Context(prec=2 * DECIMAL_MAX_DIGITS, rounding=ROUND_HALF_EVEN)
"""Engineering bound, no document id: returns and their sums keep 80 significant digits, far more
than any decision against ``alias_rho`` needs (tests compare with an exact Fraction oracle)."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class MatchState(StrEnum):
    """How well the coin of an instrument is known (plan task MV2). Only MATCHED trades."""

    MATCHED = "MATCHED"
    UNMAPPED = "UNMAPPED"
    CONFLICT = "CONFLICT"
    ALIAS_SUSPECT = "ALIAS_SUSPECT"


class MatchReason(StrEnum):
    """Why an entry has its state (appended only). ``_STATE_OF_REASON`` is total over it.

    REFERENCE: the coin's reference instrument. SAME_VENUE_FIELD: the reference's venue names the
    same coin field. PRICE_CONFIRMED: the price agreed with the reference on enough reads.
    AWAITING_CONFIRMATION: not enough agreeing reads yet. NO_REFERENCE: the coin has no trading
    USDT perpetual on any reference segment. NOT_CLASSIFIED: the family is UNKNOWN (a stock, ETF,
    commodity or forex perpetual of Bybit or OKX, or a row no rule names). NO_COIN: the coin field
    names no coin. PRICE_DISAGREES: a read put the price outside the deviation. REFERENCE_AMBIGUOUS:
    two instruments of one segment could each be the reference. ALIAS_SUSPECTED: price and returns
    say it may be a Binance coin under another name. ALIAS_UNCHECKED: the alias check could not be
    made (a price or a series is missing).
    """

    REFERENCE = "REFERENCE"
    SAME_VENUE_FIELD = "SAME_VENUE_FIELD"
    PRICE_CONFIRMED = "PRICE_CONFIRMED"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    NO_REFERENCE = "NO_REFERENCE"
    NOT_CLASSIFIED = "NOT_CLASSIFIED"
    NO_COIN = "NO_COIN"
    PRICE_DISAGREES = "PRICE_DISAGREES"
    REFERENCE_AMBIGUOUS = "REFERENCE_AMBIGUOUS"
    ALIAS_SUSPECTED = "ALIAS_SUSPECTED"
    ALIAS_UNCHECKED = "ALIAS_UNCHECKED"


_STATE_OF_REASON: Final[Mapping[MatchReason, MatchState]] = MappingProxyType(
    {
        MatchReason.REFERENCE: MatchState.MATCHED,
        MatchReason.SAME_VENUE_FIELD: MatchState.MATCHED,
        MatchReason.PRICE_CONFIRMED: MatchState.MATCHED,
        MatchReason.AWAITING_CONFIRMATION: MatchState.UNMAPPED,
        MatchReason.NO_REFERENCE: MatchState.UNMAPPED,
        MatchReason.NOT_CLASSIFIED: MatchState.UNMAPPED,
        MatchReason.NO_COIN: MatchState.UNMAPPED,
        MatchReason.PRICE_DISAGREES: MatchState.CONFLICT,
        MatchReason.REFERENCE_AMBIGUOUS: MatchState.CONFLICT,
        MatchReason.ALIAS_SUSPECTED: MatchState.ALIAS_SUSPECT,
        MatchReason.ALIAS_UNCHECKED: MatchState.ALIAS_SUSPECT,
    }
)
"""The state every reason gives (total; tests/unit/venues/test_coin_map.py pins it)."""
_ALIAS_REASONS: Final = frozenset({MatchReason.ALIAS_SUSPECTED, MatchReason.ALIAS_UNCHECKED})


class _SymbolStyle(StrEnum):
    VENUE_SYMBOL = "VENUE_SYMBOL"
    """The reference symbol is the venue's own symbol (already without a dash)."""
    COIN_USDT = "COIN_USDT"
    """The reference symbol is written ``<COIN>USDT`` (an OKX ``instId`` has dashes, plan 4.1)."""


@dataclass(frozen=True, slots=True)
class _ReferenceRule:
    rank: int
    """Lower wins: Binance USD-M, then Bybit, then OKX (plan 4.1)."""
    style: _SymbolStyle


_REFERENCE_RULES: Final[Mapping[ContractVenue, _ReferenceRule | None]] = MappingProxyType(
    {
        ContractVenue.USD_M: _ReferenceRule(0, _SymbolStyle.VENUE_SYMBOL),
        ContractVenue.COIN_M: None,
        ContractVenue.BYBIT_LINEAR: _ReferenceRule(1, _SymbolStyle.VENUE_SYMBOL),
        ContractVenue.OKX_SWAP: _ReferenceRule(2, _SymbolStyle.COIN_USDT),
        # Kraken (task KR0 of .cache/kr-design/PLAN.md): a fail-closed placeholder until task KR3
        # gives the segment its rank (after OKX) and its symbol style: never a reference yet
        ContractVenue.KRAKEN_PF: None,
    }
)
"""Which listing segments may hold a reference instrument, in which order, and how its symbol is
written (TOTAL over ``ContractVenue``; COIN-M quotes in USD and is never a reference)."""

_REFERENCE_FAMILIES: Final = frozenset(
    {ContractFamily.CRYPTO_PERPETUAL, ContractFamily.TRADIFI_PERPETUAL}
)
"""The families a reference instrument may have: a perpetual (a Binance TradFi perpetual is the
reference of its own underlying; Bybit and OKX TradFi rows are family UNKNOWN, answer Q1)."""

_TRADFI_FAMILIES: Final = frozenset({ContractFamily.TRADIFI_PERPETUAL})
"""The families whose underlying is a TradFi asset, not a coin: grouped apart from coin names."""

_ALIAS_ANCHOR: Final = VenueId.BINANCE
"""The venue whose coins a coin listed only elsewhere is checked against (plan task MV2)."""

_REFERENCE_SYMBOL: Final = TypeAdapter(ReferenceSymbol)


# ---------------------------------------------------------------------------------------------
# The coin field and the families of Bybit and OKX
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CoinName:
    """What a venue's coin field says: the coin and how many of it one price unit is."""

    coin: str
    multiplier: int


def _leftover_ok(text: str, *, first: bool) -> bool:
    if not text:
        return False
    edge = text[0] if first else text[-1]
    if edge.isdigit():
        return False
    try:
        coin_key(text)
    except ValueError:
        return False
    return True


def parse_coin(text: str) -> CoinName | None:
    """The coin and multiplier a venue's coin field names, by the closed grammar; None if none.

    ``1000PEPE`` is 1000 PEPE, ``SHIB1000`` 1000 SHIB, ``1000000MOG`` 1000000 MOG and
    ``1MBABYDOGE`` 1000000 BABYDOGE; ``BTC``, ``1INCH`` and ``API3`` are themselves (multiplier 1).
    None when the text is not a valid coin field or reads as a prefix AND as a suffix multiplier.
    """
    value: object = text
    if not isinstance(value, str):
        return None
    try:
        coin_key(value)
    except ValueError:
        return None
    prefixes = [
        CoinName(value[len(word) :], power)
        for word, power in (
            (MULTIPLIER_PREFIX_MILLION, _MILLION),
            *((str(power), power) for power in MULTIPLIER_POWERS),
        )
        if value.startswith(word) and _leftover_ok(value[len(word) :], first=True)
    ]
    suffixes = [
        CoinName(value[: -len(str(power))], power)
        for power in MULTIPLIER_POWERS
        if value.endswith(str(power)) and _leftover_ok(value[: -len(str(power))], first=False)
    ]
    found = prefixes + suffixes
    if len(found) > 1:
        return None
    return found[0] if found else CoinName(value, 1)


_BYBIT_CRYPTO_SYMBOL_TYPES: Final = frozenset({"", "innovation"})
"""Bybit ``symbolType`` of a crypto row: "" (the main zone) and ``innovation`` (LIVE 2026-10-15:
393 and 128 of the 798 admitted rows; stock 213, ETF 57, commodity 4, forex 3)."""
_OKX_CRYPTO_CATEGORIES: Final = frozenset({"1"})
"""OKX ``instCategory`` of a crypto row: 1 (LIVE 2026-10-15: 286 of the 485 admitted SWAP rows;
3 and 4 are the rest)."""
_SPECIAL_TREATMENT_TAG: Final = "ST"
GOLD_RWA_COINS: Final[frozenset[str]] = frozenset({"XAUT", "PAXG"})
"""The pinned base-coin row of tokenized gold and other real-world-asset tokens (FV plan C-FV22,
hand-off H-FV8; the user's Q-FV-30 default of 2026-10-23: gold RWA is TradFi, not crypto, and OFF).
A later gold or RWA token is added here as a row; nothing removes one without his decision."""


def gold_rwa_coin(coin_text: str) -> bool:
    """True when a venue's coin field names a coin of ``GOLD_RWA_COINS``, as written or after the
    multiplier grammar (``1000XAUT`` would be XAUT too)."""
    value: object = coin_text
    if not isinstance(value, str):
        return False
    name = parse_coin(value)
    return value in GOLD_RWA_COINS or (name is not None and name.coin in GOLD_RWA_COINS)


def bybit_underlying(symbol_type: str, base_coin: str) -> UnderlyingKind:
    """``COIN`` for a Bybit crypto ``symbolType`` ("" or ``innovation``) whose ``baseCoin`` is not
    a gold or RWA token (``gold_rwa_coin``); everything else, a stock, ETF, commodity, forex or
    unknown type, tokenized gold (``XAUTUSDT`` and ``PAXGUSDT`` have an EMPTY ``symbolType``) or a
    coin field that is not text, is ``UNKNOWN`` (answer Q1: crypto only on Bybit; H-FV8)."""
    value: object = symbol_type
    coin: object = base_coin
    if not isinstance(coin, str) or gold_rwa_coin(coin):
        return UnderlyingKind.UNKNOWN
    if isinstance(value, str) and value in _BYBIT_CRYPTO_SYMBOL_TYPES:
        return UnderlyingKind.COIN
    return UnderlyingKind.UNKNOWN


def okx_underlying(inst_category: str, coin_text: str) -> UnderlyingKind:
    """``COIN`` for OKX ``instCategory`` 1 whose ``ctValCcy`` is not a gold or RWA token
    (``gold_rwa_coin``, C-FV22); any other category (or none), or such a token, is ``UNKNOWN``."""
    value: object = inst_category
    coin: object = coin_text
    if not isinstance(coin, str) or gold_rwa_coin(coin):
        return UnderlyingKind.UNKNOWN
    if isinstance(value, str) and value in _OKX_CRYPTO_CATEGORIES:
        return UnderlyingKind.COIN
    return UnderlyingKind.UNKNOWN


def bybit_special_treatment(tags: Sequence[str]) -> bool:
    """True when the Bybit ``tags`` carry ``ST`` (special treatment): refused for entries (Q2)."""
    return _SPECIAL_TREATMENT_TAG in tuple(tags)


# ---------------------------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------------------------


def _check_number(value: object, what: str) -> Decimal:
    """``value`` when it is a finite Decimal above zero inside the bounds of every model number."""
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{what} is a finite Decimal above zero")
    if (
        len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError(f"{what} is outside the supported range")
    return value


def _check_time(value: object, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{what} is a whole number of milliseconds, zero or more")
    return value


@dataclass(frozen=True, slots=True)
class CoinListing:
    """One listed instrument as the coin map needs it (built by the venue adapters).

    ``coin_text`` is the venue's own coin field (Binance ``baseAsset``, Bybit ``baseCoin``, OKX
    ``ctValCcy``), ``quote`` its quote or settle asset, ``family`` its ``ContractFamily``,
    ``trading`` whether it trades now (only a trading instrument can be a reference) and
    ``special_treatment`` the Bybit ST tag.

    Raises (on construction):
        TypeError: a field has the wrong type.
    """

    key: InstrumentKey
    coin_text: str
    quote: str
    family: ContractFamily
    trading: bool
    special_treatment: bool

    def __post_init__(self) -> None:
        """Refuse a listing of the wrong types."""
        key: object = self.key
        family: object = self.family
        if not isinstance(key, InstrumentKey) or not isinstance(family, ContractFamily):
            raise TypeError("a listing has an instrument key and a contract family")
        coin_text: object = self.coin_text
        quote: object = self.quote
        if not isinstance(coin_text, str) or not isinstance(quote, str):
            raise TypeError("a listing's coin field and quote are text")
        trading: object = self.trading
        special_treatment: object = self.special_treatment
        if not isinstance(trading, bool) or not isinstance(special_treatment, bool):
            raise TypeError("a listing's trading and special-treatment flags are booleans")

    @classmethod
    def of_record(cls, record: ContractRecord, *, special_treatment: bool) -> "CoinListing":
        """The listing of a Phase 3 contract record whose ``base_asset`` holds the venue's coin
        field (the adapters of tasks MV7 and MV8 write Bybit ``baseCoin`` and OKX ``ctValCcy``)."""
        return cls(
            key=InstrumentKey(record.venue, record.symbol),
            coin_text=record.base_asset,
            quote=record.quote_asset,
            family=record.family,
            trading=record.is_trading,
            special_treatment=special_treatment,
        )


@dataclass(frozen=True, slots=True)
class MarkRead:
    """The marks of many instruments read at one moment (exchange time, milliseconds).

    The caller assembles a read from the freshest mark of each venue at that moment (the scan
    pollers and the hubs); the coin map never asks how fresh a mark was.

    Raises (on construction):
        ValueError: the moment is not a time, or a mark is not a positive Decimal in range.
        TypeError: a key is not an ``InstrumentKey``.
    """

    at_ms: int
    marks: Mapping[InstrumentKey, Decimal]

    def __post_init__(self) -> None:
        """Freeze the marks and refuse a bad one."""
        _check_time(self.at_ms, "a read's moment")
        frozen: dict[InstrumentKey, Decimal] = {}
        for key, mark in dict(self.marks).items():
            if not isinstance(key, InstrumentKey):
                raise TypeError("a mark is keyed by an instrument key")
            frozen[key] = _check_number(mark, "a mark")
        object.__setattr__(self, "marks", MappingProxyType(frozen))


@dataclass(frozen=True, slots=True)
class MinuteCloses:
    """The closes of consecutive complete 1-minute bars of one instrument, from ``start_ms``.

    Raises (on construction):
        ValueError: ``start_ms`` is not a whole minute, or a close is not a positive Decimal.
    """

    key: InstrumentKey
    start_ms: int
    closes: tuple[Decimal, ...]

    def __post_init__(self) -> None:
        """Refuse a series that does not start on a minute or holds a bad close."""
        if not isinstance(self.key, InstrumentKey):
            raise TypeError("a series is keyed by an instrument key")
        _check_time(self.start_ms, "a series start")
        if self.start_ms % MINUTE_MS:
            raise ValueError("a series of 1-minute bars starts on a whole minute")
        object.__setattr__(
            self, "closes", tuple(_check_number(close, "a close") for close in self.closes)
        )

    @property
    def last_ms(self) -> int:
        """The open time of the last bar (the start when the series is empty)."""
        return self.start_ms + max(len(self.closes) - 1, 0) * MINUTE_MS


@dataclass(frozen=True, slots=True)
class CoinMapPolicy:
    """The four numbers of the coin map: class C keys of the plan (task MV2), built by the caller.

    ``max_price_dev`` (map.max_price_dev, 0.02), ``confirm_reads`` (map.confirm_reads, 2),
    ``confirm_gap_s`` (map.confirm_gap_s, 60) and ``alias_rho`` (map.alias_rho, 0.95), "proposed
    default, not financial advice, to be calibrated".

    Raises (on construction):
        ValueError: a number is outside its range: the deviation in (0, 0.5], at least two
            reads, a gap of at least one second, the correlation threshold in (0, 1].
    """

    max_price_dev: Decimal
    confirm_reads: int
    confirm_gap_s: int
    alias_rho: Decimal

    def __post_init__(self) -> None:
        """Refuse a policy outside the technical ranges."""
        dev = _check_number(self.max_price_dev, "the price deviation")
        rho = _check_number(self.alias_rho, "the alias correlation")
        if dev > MAX_PRICE_DEV:
            raise ValueError("the price deviation lies in (0, 0.5]")
        if rho > 1:
            raise ValueError("the alias correlation lies in (0, 1]")
        checks: tuple[tuple[object, int], ...] = (
            (self.confirm_reads, _MIN_CONFIRM_READS),
            (self.confirm_gap_s, 1),
        )
        for value, least in checks:
            if not isinstance(value, int) or isinstance(value, bool) or value < least:
                raise ValueError("a confirmation needs two reads and a gap of a second at least")


# ---------------------------------------------------------------------------------------------
# Price arithmetic (exact) and the return correlation
# ---------------------------------------------------------------------------------------------


def _same_price(
    mark: Decimal, multiplier: int, other: Decimal, other_multiplier: int, dev: Decimal
) -> bool:
    """True when ``mark / multiplier`` is within ``dev`` of ``other / other_multiplier`` (relative
    to the second), compared exactly: |m x M' - m' x M| <= dev x m' x M."""
    gap = _EXACT.subtract(
        _EXACT.multiply(mark, other_multiplier), _EXACT.multiply(other, multiplier)
    )
    bound = _EXACT.multiply(_EXACT.multiply(dev, other), multiplier)
    return gap.copy_abs() <= bound


def near_power_of_ten(price: Decimal, other: Decimal, dev: Decimal) -> int | None:
    """The power ``k`` when ``price`` is within ``dev`` of ``10**k x other`` (relative to the
    latter), the smallest such ``k``; None when no power of ten is that close.

    Exact (no division): |price - 10**k x other| <= dev x 10**k x other.

    Raises:
        ValueError: a number is not a positive Decimal in range, or ``dev`` is not in (0, 0.5].
    """
    _check_number(price, "a price")
    _check_number(other, "a price")
    if _check_number(dev, "the deviation") > MAX_PRICE_DEV:
        raise ValueError("the deviation lies in (0, 0.5]")
    centre = price.adjusted() - other.adjusted()
    for power in (centre - 1, centre, centre + 1):
        scaled = other.scaleb(power, context=_EXACT)
        if _EXACT.subtract(price, scaled).copy_abs() <= _EXACT.multiply(dev, scaled):
            return power
    return None


def _returns(closes: Sequence[Decimal]) -> list[Decimal]:
    return [
        _CORRELATION.divide(_CORRELATION.subtract(now, before), before)
        for before, now in pairwise(closes)
    ]


def returns_correlated(
    first: Sequence[Decimal], second: Sequence[Decimal], threshold: Decimal
) -> bool | None:
    """Whether the simple returns of two equally long close series correlate at ``threshold`` or
    more (Pearson); None when it cannot be said: fewer than three returns, or a flat series.

    Decided without a square root: rho >= t (t > 0) iff cov > 0 and cov**2 >= t**2 x var1 x var2.

    Raises:
        ValueError: the series differ in length, a close is not a positive Decimal, or the
            threshold is not in (0, 1].
    """
    if len(first) != len(second):
        raise ValueError("the two series have the same length")
    if _check_number(threshold, "the threshold") > 1:
        raise ValueError("the threshold lies in (0, 1]")
    for close in (*first, *second):
        _check_number(close, "a close")
    xs, ys = _returns(first), _returns(second)
    count = len(xs)
    if count < _MIN_RETURNS:
        return None
    ctx = _CORRELATION
    sum_x = _decimal_sum(xs)
    sum_y = _decimal_sum(ys)
    sum_xx = _decimal_sum([ctx.multiply(x, x) for x in xs])
    sum_yy = _decimal_sum([ctx.multiply(y, y) for y in ys])
    sum_xy = _decimal_sum([ctx.multiply(x, y) for x, y in zip(xs, ys, strict=True)])
    n = Decimal(count)
    cov = ctx.subtract(ctx.multiply(n, sum_xy), ctx.multiply(sum_x, sum_y))
    var_x = ctx.subtract(ctx.multiply(n, sum_xx), ctx.multiply(sum_x, sum_x))
    var_y = ctx.subtract(ctx.multiply(n, sum_yy), ctx.multiply(sum_y, sum_y))
    if var_x <= 0 or var_y <= 0:
        return None
    if cov <= 0:
        return False
    left = ctx.multiply(cov, cov)
    right = ctx.multiply(ctx.multiply(ctx.multiply(threshold, threshold), var_x), var_y)
    return left >= right


def _decimal_sum(values: Iterable[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total = _CORRELATION.add(total, value)
    return total


def _aligned(first: MinuteCloses, second: MinuteCloses) -> tuple[list[Decimal], list[Decimal]]:
    """The last ``ALIAS_BARS`` bars both series hold at the same open times (empty if fewer)."""
    if not first.closes or not second.closes:
        return [], []
    last = min(first.last_ms, second.last_ms)
    start = last - (ALIAS_BARS - 1) * MINUTE_MS
    if start < max(first.start_ms, second.start_ms):
        return [], []
    a = (start - first.start_ms) // MINUTE_MS
    b = (start - second.start_ms) // MINUTE_MS
    return list(first.closes[a : a + ALIAS_BARS]), list(second.closes[b : b + ALIAS_BARS])


# ---------------------------------------------------------------------------------------------
# The map
# ---------------------------------------------------------------------------------------------

_MULTIPLIERS: Final = frozenset({1, *MULTIPLIER_POWERS})


def _exponent(multiplier: int) -> int:
    """``k`` of a multiplier ``10**k`` (every multiplier of the grammar is one)."""
    return len(str(multiplier)) - 1


@dataclass(frozen=True, slots=True)
class CoinEntry:
    """The coin of one listed instrument (plan task MV2).

    ``coin`` is the coin the venue's field names (None only for NO_COIN; kept for an UNMAPPED
    entry too, because grouping by name can only over-count exposure, never under-count it),
    ``multiplier`` how many coins one price unit is, ``match`` the state that ``reason`` gives,
    ``as_of_ms`` the moment of the data the map was built from, ``special_treatment`` the Bybit ST
    tag, ``tradfi`` whether the underlying is a TradFi asset and not a coin (TradFi names live
    apart from coin names: LIVE 2026-10-15, Binance ``1000CATUSDT`` is the CAT token and ``CATUSDT``
    is Caterpillar), ``alias_of`` the Binance coin an ALIAS_SUSPECT entry may be (None when no price
    was there to compare).

    Raises (on construction):
        ValueError: the fields disagree with each other or with the grammar.
    """

    key: InstrumentKey
    coin: str | None
    multiplier: Decimal
    match: MatchState
    as_of_ms: int
    reason: MatchReason
    special_treatment: bool
    tradfi: bool
    alias_of: str | None

    def __post_init__(self) -> None:
        """Refuse an entry whose fields contradict each other."""
        key: object = self.key
        reason: object = self.reason
        if not isinstance(key, InstrumentKey) or not isinstance(reason, MatchReason):
            raise TypeError("an entry has an instrument key and a reason")
        if self.match is not _STATE_OF_REASON[self.reason]:
            raise ValueError("the state of an entry is the one its reason gives")
        if (self.coin is None) != (self.reason is MatchReason.NO_COIN):
            raise ValueError("only an entry whose field names no coin has no coin")
        if self.coin is not None:
            coin_key(self.coin)
        multiplier: object = self.multiplier
        if (
            not isinstance(multiplier, Decimal)
            or not self.multiplier.is_finite()
            or self.multiplier != self.multiplier.to_integral_value()
            or int(self.multiplier) not in _MULTIPLIERS
        ):
            raise ValueError("a multiplier is 1 or a power of ten of the grammar")
        if self.alias_of is not None:
            if self.reason not in _ALIAS_REASONS:
                raise ValueError("only an alias suspect names the coin it may be")
            coin_key(self.alias_of)
        _check_time(self.as_of_ms, "the moment of an entry")
        special_treatment: object = self.special_treatment
        tradfi: object = self.tradfi
        if not isinstance(special_treatment, bool) or not isinstance(tradfi, bool):
            raise TypeError("special treatment and TradFi are booleans")

    @property
    def tradable(self) -> bool:
        """True only for a MATCHED entry without the special-treatment tag (answer Q2)."""
        return self.match is MatchState.MATCHED and not self.special_treatment


@dataclass(frozen=True, slots=True)
class CoinMap:
    """Every listed instrument's coin entry and every coin's reference instrument, at one moment.

    Built by ``build_coin_map``. ``references`` names the reference instrument of each coin that
    has exactly one (whatever its state), ``tradfi_references`` the same for each TradFi underlying;
    ``reference_of`` answers only for a MATCHED one.

    Raises (on construction):
        ValueError: an entry is filed under another key, or a reference is not the REFERENCE entry
            of its own coin (of its own class).
    """

    as_of_ms: int
    entries: Mapping[InstrumentKey, CoinEntry]
    references: Mapping[str, InstrumentKey]
    tradfi_references: Mapping[str, InstrumentKey]

    def __post_init__(self) -> None:
        """Freeze the tables and refuse a map that disagrees with itself."""
        _check_time(self.as_of_ms, "the moment of a map")
        entries = dict(self.entries)
        if any(entry.key != key for key, entry in entries.items()):
            raise ValueError("an entry is filed under its own key")
        for name, tradfi in (("references", False), ("tradfi_references", True)):
            table: dict[str, InstrumentKey] = dict(getattr(self, name))
            for coin, key in table.items():
                entry = entries.get(key)
                if (
                    entry is None
                    or entry.coin != coin
                    or entry.tradfi is not tradfi
                    or entry.reason not in _REFERENCE_REASONS
                ):
                    raise ValueError("a reference is an entry of its own coin")
            object.__setattr__(self, name, MappingProxyType(table))
        object.__setattr__(self, "entries", MappingProxyType(entries))

    def entry(self, key: InstrumentKey) -> CoinEntry | None:
        """The entry of ``key``, or None when the instrument was not listed."""
        return self.entries.get(key)

    def entries_of(self, coin: str, *, tradfi: bool = False) -> tuple[CoinEntry, ...]:
        """Every entry that names ``coin`` (a TradFi underlying with ``tradfi``), in key order."""
        return tuple(
            sorted(
                (
                    entry
                    for entry in self.entries.values()
                    if entry.coin == coin and entry.tradfi is tradfi
                ),
                key=lambda entry: entry.key,
            )
        )

    def reference_of(self, coin: str, *, tradfi: bool = False) -> CoinEntry | None:
        """The reference entry of ``coin`` (a TradFi underlying with ``tradfi``) when it is
        MATCHED; None otherwise (no reference, an ambiguous one, or a coin under alias suspicion
        has none to speak of)."""
        key = (self.tradfi_references if tradfi else self.references).get(coin)
        entry = None if key is None else self.entries.get(key)
        return entry if entry is not None and entry.match is MatchState.MATCHED else None

    def reference_symbol(self, coin: str, *, tradfi: bool = False) -> str | None:
        """The symbol the brains, plans, armings and authority scopes know ``coin`` by (plan 4.1):
        the venue's own symbol of a Binance or Bybit reference, ``<COIN>USDT`` for an OKX one;
        None when the coin has no MATCHED reference."""
        entry = self.reference_of(coin, tradfi=tradfi)
        if entry is None or entry.coin is None:
            return None
        return _reference_symbol(entry.key, entry.coin)

    def _matched(self, key: InstrumentKey) -> tuple[CoinEntry, CoinEntry]:
        entry = self.entries.get(key)
        if entry is None or entry.match is not MatchState.MATCHED or entry.coin is None:
            raise ValueError("only a MATCHED instrument translates: its multiplier is confirmed")
        reference = self.reference_of(entry.coin, tradfi=entry.tradfi)
        if reference is None:
            raise ValueError("the coin has no MATCHED reference instrument")
        return entry, reference

    def price_to_reference(self, key: InstrumentKey, price: Decimal) -> Decimal:
        """``price`` of instrument ``key`` in the units of its coin's reference instrument: price x
        reference multiplier / own multiplier, exact (``SHIB1000USDT`` 0.005129 is
        ``1000SHIBUSDT`` 0.005129; ``SHIB-USDT-SWAP`` 0.000005129 is 0.005129 there).

        Raises:
            ValueError: the instrument or its coin's reference is not MATCHED, or ``price`` is not
                a positive Decimal in range.
        """
        entry, reference = self._matched(key)
        shift = _exponent(int(reference.multiplier)) - _exponent(int(entry.multiplier))
        return _check_number(price, "a price").scaleb(shift, context=_EXACT)

    def qty_to_coin(
        self, key: InstrumentKey, qty: Decimal, record: ContractRecord, price: Decimal
    ) -> Decimal:
        """``qty`` of instrument ``key`` as a number of coins: the record's own unit rule
        (``ContractRecord.coin_value``: base, contracts of a USD size, contracts of a coin value)
        times the multiplier (one ``1000PEPEUSDT`` unit is 1000 PEPE).

        Raises:
            ValueError: the instrument or its coin's reference is not MATCHED, the record is of
                another instrument, or the price or the quantity is refused by the record.
        """
        entry, _ = self._matched(key)
        if InstrumentKey(record.venue, record.symbol) != key:
            raise ValueError("the contract record is of another instrument")
        coins = record.coin_value(price, qty)
        return coins.scaleb(_exponent(int(entry.multiplier)), context=_EXACT)


_REFERENCE_REASONS: Final = frozenset({MatchReason.REFERENCE, *_ALIAS_REASONS})
"""The reasons a coin's reference entry can have: the reference itself, or under alias suspicion."""


def _reference_symbol(key: InstrumentKey, coin: str) -> str:
    rule = _REFERENCE_RULES[key.segment]
    if rule is not None and rule.style is _SymbolStyle.COIN_USDT:
        return f"{coin}{REFERENCE_QUOTE}"
    return key.symbol


def _valid_reference_symbol(key: InstrumentKey, coin: str) -> bool:
    try:
        _REFERENCE_SYMBOL.validate_python(_reference_symbol(key, coin), strict=True)
    except ValidationError:
        return False
    return True


# ---------------------------------------------------------------------------------------------
# Building the map
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AliasCandidate:
    """A coin Binance does not list whose price per coin sits within the deviation of a power of
    ten of a Binance coin's at the latest read: the two reference series decide (task MV2)."""

    coin: str
    reference: InstrumentKey
    other_coin: str
    other_reference: InstrumentKey
    power: int


@dataclass(frozen=True, slots=True)
class _Group:
    """The classified listings that name one coin, and the outcome of the reference rule."""

    coin: str
    tradfi: bool
    members: tuple[CoinListing, ...]
    reference: InstrumentKey | None
    ambiguous: bool
    anchored: bool


@dataclass(frozen=True, slots=True)
class _Survey:
    candidates: tuple[AliasCandidate, ...]
    unchecked: Mapping[str, str | None]
    """Coins whose alias check could not be made, with the first Binance coin it lacked."""


type _Reason = tuple[MatchReason, str | None]


def _distinct_listings(listings: Iterable[CoinListing]) -> dict[InstrumentKey, CoinListing]:
    table: dict[InstrumentKey, CoinListing] = {}
    for listing in listings:
        if not isinstance(listing, CoinListing):
            raise TypeError("a listing is a CoinListing")
        if listing.key in table:
            raise ValueError("an instrument is listed twice")
        table[listing.key] = listing
    return table


def _names(listings: Mapping[InstrumentKey, CoinListing]) -> dict[InstrumentKey, CoinName | None]:
    return {key: parse_coin(listing.coin_text) for key, listing in listings.items()}


def _is_reference_candidate(listing: CoinListing, coin: str) -> bool:
    return (
        _REFERENCE_RULES[listing.key.segment] is not None
        and listing.trading
        and listing.family in _REFERENCE_FAMILIES
        and listing.quote == REFERENCE_QUOTE
        and _valid_reference_symbol(listing.key, coin)
    )


def _rank(listing: CoinListing) -> int:
    rule = _REFERENCE_RULES[listing.key.segment]
    if rule is None:
        raise ValueError("a segment without a reference rule ranks no reference")
    return rule.rank


def _groups(
    listings: Mapping[InstrumentKey, CoinListing], names: Mapping[InstrumentKey, CoinName | None]
) -> dict[tuple[str, bool], _Group]:
    """The classified listings by (coin, TradFi underlying): a coin and a TradFi asset of the same
    name are never one group."""
    members: dict[tuple[str, bool], list[CoinListing]] = {}
    for key in sorted(listings):
        listing, name = listings[key], names[key]
        if name is None or not listing.family.is_known:
            continue
        members.setdefault((name.coin, listing.family in _TRADFI_FAMILIES), []).append(listing)
    groups: dict[tuple[str, bool], _Group] = {}
    for (coin, tradfi), rows in members.items():
        candidates = [row for row in rows if _is_reference_candidate(row, coin)]
        best = min((_rank(row) for row in candidates), default=None)
        top = [row for row in candidates if _rank(row) == best]
        groups[coin, tradfi] = _Group(
            coin=coin,
            tradfi=tradfi,
            members=tuple(rows),
            reference=top[0].key if len(top) == 1 else None,
            ambiguous=len(top) > 1,
            anchored=any(venue_of(row.key.segment) is _ALIAS_ANCHOR for row in rows),
        )
    return groups


def _ordered_reads(reads: Iterable[MarkRead]) -> tuple[MarkRead, ...]:
    items = list(reads)
    if any(not isinstance(read, MarkRead) for read in items):
        raise TypeError("a read is a MarkRead")
    ordered = sorted(items, key=lambda read: read.at_ms)
    moments = [read.at_ms for read in ordered]
    if len(set(moments)) != len(moments):
        raise ValueError("two reads share one moment")
    return tuple(ordered)


def _per_coin(mark: Decimal, multiplier: int) -> Decimal:
    return mark.scaleb(-_exponent(multiplier), context=_EXACT)


def _survey(
    groups: Mapping[tuple[str, bool], _Group],
    names: Mapping[InstrumentKey, CoinName | None],
    reads: Sequence[MarkRead],
    policy: CoinMapPolicy,
) -> _Survey:
    """The alias pairs of every coin Binance does not list, from the LATEST read: a coin whose
    reference has no mark there, or a Binance coin whose reference has none, leaves the check
    undone (``unchecked``), never cleared."""
    latest: Mapping[InstrumentKey, Decimal] = reads[-1].marks if reads else MappingProxyType({})
    comparators = [
        (group.coin, group.reference)
        for group in sorted(groups.values(), key=lambda group: (group.coin, group.tradfi))
        if group.anchored and group.reference is not None
    ]
    candidates: list[AliasCandidate] = []
    unchecked: dict[str, str | None] = {}
    for group in sorted(groups.values(), key=lambda group: (group.coin, group.tradfi)):
        reference = group.reference
        if group.anchored or reference is None:
            continue
        mark, name = latest.get(reference), names[reference]
        if mark is None or name is None:
            unchecked[group.coin] = None
            continue
        price = _per_coin(mark, name.multiplier)
        for other_coin, other_reference in comparators:
            other_mark, other_name = latest.get(other_reference), names[other_reference]
            if other_mark is None or other_name is None:
                unchecked.setdefault(group.coin, other_coin)
                continue
            other_price = _per_coin(other_mark, other_name.multiplier)
            power = near_power_of_ten(price, other_price, policy.max_price_dev)
            if power is not None:
                candidates.append(
                    AliasCandidate(group.coin, reference, other_coin, other_reference, power)
                )
    return _Survey(tuple(candidates), MappingProxyType(unchecked))


def alias_candidates(
    listings: Iterable[CoinListing], reads: Iterable[MarkRead], policy: CoinMapPolicy
) -> tuple[AliasCandidate, ...]:
    """The pairs whose 1-minute series the alias check needs (the caller fetches them before
    ``build_coin_map``): every coin Binance does not list, against every Binance coin whose price
    per coin at the latest read sits within ``policy.max_price_dev`` of a power of ten of its own.

    Raises:
        TypeError, ValueError: as ``build_coin_map`` for the listings and the reads.
    """
    table = _distinct_listings(listings)
    names = _names(table)
    return _survey(_groups(table, names), names, _ordered_reads(reads), policy).candidates


def _confirmation(
    key: InstrumentKey,
    multiplier: int,
    reference: InstrumentKey,
    reference_multiplier: int,
    reads: Sequence[MarkRead],
    policy: CoinMapPolicy,
) -> MatchReason:
    """PRICE_DISAGREES when any read holding both marks puts the prices per coin apart by more
    than the deviation; PRICE_CONFIRMED with enough agreeing reads spanning the gap; else
    AWAITING_CONFIRMATION (a name never decides alone)."""
    agreeing: list[int] = []
    for read in reads:
        mark, other = read.marks.get(key), read.marks.get(reference)
        if mark is None or other is None:
            continue
        if not _same_price(mark, multiplier, other, reference_multiplier, policy.max_price_dev):
            return MatchReason.PRICE_DISAGREES
        agreeing.append(read.at_ms)
    if (
        len(agreeing) >= policy.confirm_reads
        and agreeing[-1] - agreeing[0] >= policy.confirm_gap_s * _MS_PER_S
    ):
        return MatchReason.PRICE_CONFIRMED
    return MatchReason.AWAITING_CONFIRMATION


def _alias_verdict(
    coin: str,
    survey: _Survey,
    series: Mapping[InstrumentKey, MinuteCloses],
    policy: CoinMapPolicy,
) -> _Reason | None:
    """ALIAS_SUSPECTED when a candidate pair correlates at ``alias_rho`` or more; ALIAS_UNCHECKED
    when a price or a usable series was missing; None when the coin is cleared."""
    missing = coin in survey.unchecked
    unchecked = survey.unchecked.get(coin)
    for candidate in survey.candidates:
        if candidate.coin != coin:
            continue
        first, second = series.get(candidate.reference), series.get(candidate.other_reference)
        aligned: tuple[list[Decimal], list[Decimal]] = (
            ([], []) if first is None or second is None else _aligned(first, second)
        )
        correlated = (
            returns_correlated(aligned[0], aligned[1], policy.alias_rho) if aligned[0] else None
        )
        if correlated:
            return MatchReason.ALIAS_SUSPECTED, candidate.other_coin
        if correlated is None and not missing:
            missing, unchecked = True, candidate.other_coin
    return (MatchReason.ALIAS_UNCHECKED, unchecked) if missing else None


def _distinct_series(
    series: Iterable[MinuteCloses], as_of_ms: int
) -> dict[InstrumentKey, MinuteCloses]:
    table: dict[InstrumentKey, MinuteCloses] = {}
    for item in series:
        if not isinstance(item, MinuteCloses):
            raise TypeError("a series is a MinuteCloses")
        if item.key in table:
            raise ValueError("an instrument has two series")
        if item.closes and item.last_ms + MINUTE_MS > as_of_ms:
            raise ValueError("a series holds a bar that has not closed at the moment of the map")
        table[item.key] = item
    return table


def _group_reasons(
    group: _Group,
    table: Mapping[InstrumentKey, CoinListing],
    names: Mapping[InstrumentKey, CoinName | None],
    reads: Sequence[MarkRead],
    policy: CoinMapPolicy,
) -> dict[InstrumentKey, _Reason]:
    reference = group.reference
    if reference is None:
        reason = MatchReason.REFERENCE_AMBIGUOUS if group.ambiguous else MatchReason.NO_REFERENCE
        return {row.key: (reason, None) for row in group.members}
    anchor, anchor_name = table[reference], names[reference]
    if anchor_name is None:
        raise ValueError("a reference instrument names its coin")
    reasons: dict[InstrumentKey, _Reason] = {}
    for row in group.members:
        name = names[row.key]
        if name is None:
            raise ValueError("a grouped instrument names its coin")
        if row.key == reference:
            reasons[row.key] = (MatchReason.REFERENCE, None)
        elif row.coin_text == anchor.coin_text and (
            venue_of(row.key.segment) is venue_of(reference.segment)
        ):
            reasons[row.key] = (MatchReason.SAME_VENUE_FIELD, None)
        else:
            confirmation = _confirmation(
                row.key, name.multiplier, reference, anchor_name.multiplier, reads, policy
            )
            reasons[row.key] = (confirmation, None)
    return reasons


def _entry(
    listing: CoinListing, name: CoinName | None, reason: _Reason, as_of_ms: int
) -> CoinEntry:
    why, alias_of = reason
    return CoinEntry(
        key=listing.key,
        coin=None if name is None else name.coin,
        multiplier=Decimal(1 if name is None else name.multiplier),
        match=_STATE_OF_REASON[why],
        as_of_ms=as_of_ms,
        reason=why,
        special_treatment=listing.special_treatment,
        tradfi=listing.family in _TRADFI_FAMILIES,
        alias_of=alias_of,
    )


def build_coin_map(
    listings: Iterable[CoinListing],
    reads: Iterable[MarkRead],
    series: Iterable[MinuteCloses],
    policy: CoinMapPolicy,
    as_of_ms: int,
) -> CoinMap:
    """The coin map of ``listings`` at ``as_of_ms`` from the price ``reads`` and the 1-minute
    ``series`` of the alias check (plan task MV2; the rules are in the module docstring).

    Raises:
        TypeError: an input of the wrong type.
        ValueError: an instrument listed twice, two reads of one moment, two series of one
            instrument, a read or a bar later than ``as_of_ms``.
    """
    _check_time(as_of_ms, "the moment of a map")
    if not isinstance(policy, CoinMapPolicy):
        raise TypeError("the policy is a CoinMapPolicy")
    table = _distinct_listings(listings)
    ordered = _ordered_reads(reads)
    if ordered and ordered[-1].at_ms > as_of_ms:
        raise ValueError("a read is later than the moment of the map")
    bars = _distinct_series(series, as_of_ms)
    names = _names(table)
    groups = _groups(table, names)
    survey = _survey(groups, names, ordered, policy)
    reasons: dict[InstrumentKey, _Reason] = {}
    for key, listing in table.items():
        if names[key] is None:
            reasons[key] = (MatchReason.NO_COIN, None)
        elif not listing.family.is_known:
            reasons[key] = (MatchReason.NOT_CLASSIFIED, None)
    references: dict[bool, dict[str, InstrumentKey]] = {False: {}, True: {}}
    for group in groups.values():
        reasons.update(_group_reasons(group, table, names, ordered, policy))
        if group.reference is None:
            continue
        references[group.tradfi][group.coin] = group.reference
        alias = None if group.anchored else _alias_verdict(group.coin, survey, bars, policy)
        if alias is None:
            continue
        for row in group.members:
            if _STATE_OF_REASON[reasons[row.key][0]] is not MatchState.CONFLICT:
                reasons[row.key] = alias
    entries = {
        key: _entry(listing, names[key], reasons[key], as_of_ms) for key, listing in table.items()
    }
    return CoinMap(
        as_of_ms=as_of_ms,
        entries=entries,
        references=references[False],
        tradfi_references=references[True],
    )
