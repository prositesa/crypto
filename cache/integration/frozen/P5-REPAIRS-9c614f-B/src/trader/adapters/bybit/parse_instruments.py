"""The Bybit instrument list as contract records and risk specs: admission, family, filters.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "parse_instruments.py: output ContractRecord(BYBIT_LINEAR) plus InstrumentRiskSpec; admit
    LinearPerpetual, quote USDT, status Trading, not PreLaunch or isPreListing; exclude USDC
    perpetuals and LinearFutures; family per MV2; fundingInterval in minutes; launchTime as
    onboard_ms; leverageFilter"; section 4.1 and the user's answers Q1 and Q2 of section 9); its
    AMENDMENT FV of 2026-10-23 ("the parsers keep refusing what they refuse today; FV7 and
    FV13-FV15 add the new segments by appending parse rules, never by loosening MV7/MV8 rows. M7-1
    and M8-2 stay mutations of THE MV PARSERS. H-FV8 (gold RWA base-coin row) lands in MV2/MV7's
    coin map"); the coin map of task MV2 (``trader_domain.coin_map``: ``bybit_underlying``,
    ``bybit_special_treatment``, ``GOLD_RWA_COINS``); DOC v5/market/instrument.
Filled in: multi-venue task MV7, READ SIDE ONLY.

Admission (``admission``), checked in this order, each failure an ``ExclusionReason``:

1. the contract type and the two coins must match a row of ``ADMISSION_RULES``: today the ONE row
   (``linear``, ``LinearPerpetual``, quote USDT, settle USDT) of the segment BYBIT_LINEAR. A
   ``LinearFutures`` row is NOT_PERPETUAL, an unknown contract type UNKNOWN_CONTRACT_TYPE, a USDC
   perpetual (``BTCPERP``) NOT_USDT. The FV tasks append rows (USDC perpetuals, dated futures,
   inverse) with segments of their own; no row here is ever widened.
2. ``status`` ``PreLaunch`` or ``isPreListing`` true is PRE_LAUNCH (mutation M7-1). Either one
   alone excludes: LIVE 2026-10-15 the six pre-market contracts had both.
3. any ``status`` other than ``Trading`` is NOT_TRADING (Closed, PendingOpen, Delivering).
4. a non-ASCII symbol is NON_ASCII_SYMBOL: the market reads and public topics cannot address it
   (the plan's non-ASCII addendum). Its printable display name is kept for admitted ASCII symbols.

LIVE 2026-10-15 (the full one-page answer, 906 rows): 798 rows are admitted, 68 USDC perpetuals and
40 LinearFutures are excluded. Of the 798, the coin map gives 519 the family CRYPTO_PERPETUAL (the
393 rows of the main zone and the 128 innovation-zone rows, less tokenized gold XAUTUSDT and
PAXGUSDT, which have an EMPTY ``symbolType``: H-FV8) and 279 the family UNKNOWN (213 stock, 57 ETF,
4 commodity, 3 forex and the two gold rows): they are listed and never traded (Q1). 52 rows carry
the ``ST`` tag: listed, and refused for entries by the coin map (Q2).

The record of an admitted row speaks the vocabulary of ``contract_family`` (as its docstring asks
of this adapter): ``contract_type_raw`` PERPETUAL, ``status_raw`` TRADING (only Trading rows are
admitted), ``underlying_raw`` COIN or UNKNOWN from ``coin_map.bybit_underlying`` (the ``symbolType``
and the ``baseCoin``), the symbol as its own ``pair``, and ``base_asset`` the venue's ``baseCoin``
WITH its multiplier (``SHIB1000``, ``1000000BABYDOGE``: the coin map reads the multiplier from it).
The filters map onto the names of ``InstrumentRiskSpec``: ``tickSize``, ``qtyStep`` (the step of
both order kinds), ``minOrderQty`` (both kinds), ``maxOrderQty`` (LIMIT), ``maxMktOrderQty``
(MARKET), ``minNotionalValue``. Bybit's ``riskParameters`` price limit ratios are NOT mapped onto
the percent-price band: what they bound is not documented well enough (UNVERIFIED), so the band is
None and nothing is assumed. ``fundingInterval`` is kept per symbol in minutes (LIVE: 480, 240 and
60; PUFFERUSDT pays every hour, mutation M7-2) and is never defaulted; a perpetual without a
positive interval is not read. ``launchTime`` is ``onboard_ms``; a perpetual has ``deliveryTime``
"0", which is None.

A row that is admitted but cannot be read is NOT dropped: its symbol is named in
``skipped_symbols`` (it is listed; it has no record, so nothing is scored on it). A row whose
symbol cannot even be read is counted with a sample. Nothing here sends, signs or reads a clock.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from trader.adapters.bybit.endpoints import BybitCategory
from trader.adapters.bybit.parsing import (
    Envelope,
    ParseFailure,
    Rejections,
    as_array,
    as_object,
    decimal_value,
    envelope,
    flag,
    integer_value,
    optional_decimal,
    optional_time_ms,
    required,
    row_name,
    text_value,
)
from trader_domain.coin_map import CoinListing, bybit_special_treatment, bybit_underlying
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    quantity_unit_of,
)
from trader_domain.exchange_models import ContractType, SymbolStatus
from trader_domain.market_models import MAX_SAMPLES, Listing
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec
from trader_domain.venues import InstrumentKey

TRADING_STATUS: Final = "Trading"
"""DOC v5/enum ``status``: the one status of an admitted row (LIVE: 906 of the default answer)."""
PRE_LAUNCH_STATUS: Final = "PreLaunch"
"""DOC v5/enum ``status``: a pre-market contract (LIVE: 6, all with ``isPreListing`` true)."""
KNOWN_CONTRACT_TYPES: Final = frozenset(
    {"LinearPerpetual", "LinearFutures", "InversePerpetual", "InverseFutures"}
)
"""DOC v5/enum ``contractType`` of the derivatives categories; any other text is unknown."""
MAX_CURSOR_CHARS: Final = 512
"""Engineering bound, no document id: characters of a ``nextPageCursor`` (LIVE: at most 50)."""
_CURSOR: Final = re.compile(rf"[!-~]{{1,{MAX_CURSOR_CHARS}}}")
"""A cursor is printable ASCII without white space (LIVE: ``first%3D...%26last%3D...``)."""

_ADMITTED_STATUS_WORD: Final = SymbolStatus.TRADING.value
_LIST: Final = "list"
_CATEGORY: Final = "category"
_NEXT_CURSOR: Final = "nextPageCursor"
_SYMBOL: Final = "symbol"


class ExclusionReason(StrEnum):
    """Why a row of the instrument list is not an instrument of a segment (see the docstring)."""

    NOT_PERPETUAL = "NOT_PERPETUAL"
    UNKNOWN_CONTRACT_TYPE = "UNKNOWN_CONTRACT_TYPE"
    NOT_USDT = "NOT_USDT"
    PRE_LAUNCH = "PRE_LAUNCH"
    NOT_TRADING = "NOT_TRADING"
    NON_ASCII_SYMBOL = "NON_ASCII_SYMBOL"
    OTHER_SEGMENT = "OTHER_SEGMENT"
    """Admitted by a rule of another segment of the same category (none today: one rule)."""


@dataclass(frozen=True, slots=True)
class AdmissionRule:
    """One row of the admission table: which venue words make an instrument of which segment.

    ``contract_type_word`` is the word of the ``contract_family`` vocabulary its record carries.
    """

    category: BybitCategory
    contract_type: str
    quote_coin: str
    settle_coin: str
    segment: ContractVenue
    contract_type_word: str


ADMISSION_RULES: Final[tuple[AdmissionRule, ...]] = (
    AdmissionRule(
        category=BybitCategory.LINEAR,
        contract_type="LinearPerpetual",
        quote_coin="USDT",
        settle_coin="USDT",
        segment=ContractVenue.BYBIT_LINEAR,
        contract_type_word=ContractType.PERPETUAL.value,
    ),
)
"""The admission table (plan MV7). The FV tasks APPEND rows (AMENDMENT FV); none is widened."""


def segment_of(category: BybitCategory) -> ContractVenue:
    """The one listing segment the admission rules of ``category`` admit to.

    Raises:
        ValueError: the category has no rule, or rules of more than one segment (then a listing is
            read per segment, which the FV tasks add with their rules).
    """
    segments = {rule.segment for rule in ADMISSION_RULES if rule.category.value == category.value}
    if len(segments) != 1:
        raise ValueError("the category does not admit to exactly one listing segment")
    return segments.pop()


def admission(
    row: Mapping[str, object], category: BybitCategory
) -> AdmissionRule | ExclusionReason:
    """The rule that admits one instrument row of ``category``, or why it is excluded.

    Reads only ``contractType``, ``quoteCoin``, ``settleCoin``, ``status``, ``isPreListing`` and
    ``symbol`` (see the module docstring for the order), so it runs on full records and on the
    column projection
    of the full capture alike.

    Raises:
        ParseFailure: ``isPreListing`` of a row that matches a rule is not a JSON boolean (such a
            row is never admitted by default).
    """
    contract_type = row.get("contractType")
    candidates = [
        rule
        for rule in ADMISSION_RULES
        if (rule.category, rule.contract_type) == (category, contract_type)
    ]
    if not candidates:
        if contract_type in KNOWN_CONTRACT_TYPES:
            return ExclusionReason.NOT_PERPETUAL
        return ExclusionReason.UNKNOWN_CONTRACT_TYPE
    quote, settle = row.get("quoteCoin"), row.get("settleCoin")
    rule = next(
        (item for item in candidates if item.quote_coin == quote and item.settle_coin == settle),
        None,
    )
    if rule is None:
        return ExclusionReason.NOT_USDT
    status = row.get("status")
    pre_listing = flag(required(row, "isPreListing"), "isPreListing")
    if status == PRE_LAUNCH_STATUS or pre_listing:
        return ExclusionReason.PRE_LAUNCH
    if status != TRADING_STATUS:
        return ExclusionReason.NOT_TRADING
    symbol = row.get(_SYMBOL)
    return (
        ExclusionReason.NON_ASCII_SYMBOL
        if isinstance(symbol, str) and not symbol.isascii()
        else rule
    )


# ---------------------------------------------------------------------------------------------
# One instrument
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LeverageFilter:
    """``leverageFilter``: the lowest and highest leverage and the step (LIVE: "1", "50.00",
    "0.01"). The highest is the venue's cap of the lowest risk-limit tier."""

    minimum: Decimal
    maximum: Decimal
    step: Decimal

    def __post_init__(self) -> None:
        """Refuse a filter no venue would send."""
        if not 0 < self.minimum <= self.maximum or self.step <= 0:
            raise ValueError("a leverage filter has 0 < minimum <= maximum and a positive step")


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitInstrument:
    """One admitted instrument: its contract record, its risk spec and the Bybit-only facts."""

    record: ContractRecord
    risk: InstrumentRiskSpec
    funding_interval_min: int
    """``fundingInterval``: minutes between two fundings of THIS symbol (never assumed)."""
    leverage: LeverageFilter
    special_treatment: bool
    """The ``ST`` tag: listed, refused for entries (answer Q2, ``coin_map``)."""
    symbol_type: str
    """``symbolType`` as sent: "" (main zone), innovation, stock, ETF, commodity, forex."""
    display_name: str
    """``displayName`` as sent (LIVE: three are Chinese, HAJIMIUSDT is 哈基米USDT)."""
    upper_funding_rate: Decimal | None
    lower_funding_rate: Decimal | None
    post_only_max_qty: Decimal | None

    def __post_init__(self) -> None:
        """Refuse parts that do not belong together."""
        if self.risk.symbol != self.record.symbol or self.risk.venue is not self.record.venue:
            raise ValueError("the risk spec belongs to another instrument")
        if type(self.funding_interval_min) is not int or self.funding_interval_min <= 0:
            raise ValueError("a perpetual has a positive funding interval in minutes")

    @property
    def symbol(self) -> str:
        """The venue's symbol."""
        return self.record.symbol

    @property
    def key(self) -> InstrumentKey:
        """The instrument: its listing segment and its symbol."""
        return InstrumentKey(self.record.venue, self.record.symbol)

    @property
    def family(self) -> ContractFamily:
        """The family the coin map's words give the record."""
        return self.record.family

    def coin_listing(self) -> CoinListing:
        """The instrument as the coin map of task MV2 reads it (``baseCoin`` and the ST tag)."""
        return CoinListing.of_record(self.record, special_treatment=self.special_treatment)


def _validated[T](where: str, build: Callable[[], T]) -> T:
    """``build()``; a pydantic or value error becomes a ``ParseFailure`` naming no value."""
    try:
        return build()
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False, include_context=False)[0]
        location = ".".join(str(part) for part in first["loc"]) or where
        raise ParseFailure(f"{where}.{location}", str(first["type"])) from None
    except ValueError:
        raise ParseFailure(where, "invalid") from None


def _text_tuple(row: Mapping[str, object], key: str) -> tuple[str, ...]:
    value = row.get(key)
    if value is None:
        return ()
    return tuple(text_value(item, key) for item in as_array(value, key))


def _instrument(
    row: Mapping[str, object], rule: AdmissionRule, as_of_utc_ns: int
) -> BybitInstrument:
    symbol = text_value(required(row, _SYMBOL), _SYMBOL)
    base = text_value(required(row, "baseCoin"), "baseCoin")
    quote = text_value(required(row, "quoteCoin"), "quoteCoin")
    settle = text_value(required(row, "settleCoin"), "settleCoin")
    prices = as_object(required(row, "priceFilter"), "priceFilter")
    lots = as_object(required(row, "lotSizeFilter"), "lotSizeFilter")
    levers = as_object(required(row, "leverageFilter"), "leverageFilter")
    tick = decimal_value(required(prices, "tickSize"), "priceFilter.tickSize")
    min_price = decimal_value(required(prices, "minPrice"), "priceFilter.minPrice")
    max_price = decimal_value(required(prices, "maxPrice"), "priceFilter.maxPrice")
    step = decimal_value(required(lots, "qtyStep"), "lotSizeFilter.qtyStep")
    min_qty = decimal_value(required(lots, "minOrderQty"), "lotSizeFilter.minOrderQty")
    max_qty = decimal_value(required(lots, "maxOrderQty"), "lotSizeFilter.maxOrderQty")
    max_market_qty = decimal_value(required(lots, "maxMktOrderQty"), "lotSizeFilter.maxMktOrderQty")
    min_notional = decimal_value(
        required(lots, "minNotionalValue"), "lotSizeFilter.minNotionalValue"
    )
    funding_interval = integer_value(required(row, "fundingInterval"), "fundingInterval")
    if funding_interval <= 0:
        raise ParseFailure("fundingInterval", "not_positive")
    launch_ms = integer_value(required(row, "launchTime"), "launchTime")
    delivery_ms = optional_time_ms(row, "deliveryTime")
    symbol_type = text_value(required(row, "symbolType"), "symbolType", allow_empty=True)
    underlying = bybit_underlying(symbol_type, base)
    record = _validated(
        "record",
        lambda: ContractRecord(
            symbol=symbol,
            pair=symbol,
            venue=rule.segment,
            contract_type_raw=rule.contract_type_word,
            status_raw=_ADMITTED_STATUS_WORD,
            underlying_raw=underlying.value,
            base_asset=base,
            quote_asset=quote,
            margin_asset=settle,
            tick_size=tick,
            step_size=step,
            min_price=min_price,
            max_price=max_price,
            delivery_ms=delivery_ms,
            onboard_ms=launch_ms,
            min_notional=min_notional,
        ),
    )
    risk = _validated(
        "risk",
        lambda: InstrumentRiskSpec(
            symbol=symbol,
            venue=rule.segment,
            quantity_unit=quantity_unit_of(rule.segment),
            family=record.family,
            base_asset=base,
            quote_asset=quote,
            margin_asset=settle,
            contract_size=None,
            contract_value=None,
            tick=tick,
            step=step,
            min_qty=min_qty,
            max_qty=max_qty,
            market_step=step,
            market_min_qty=min_qty,
            market_max_qty=max_market_qty,
            min_notional=min_notional,
            percent_price_up=None,
            percent_price_down=None,
            market_take_bound=None,
            trigger_protect=None,
            liquidation_fee=None,
            underlying_type=underlying,
            underlying_sub_types=None,
            delivery_ms=delivery_ms,
            onboard_ms=launch_ms,
            position_control_side=None,
            status_raw=_ADMITTED_STATUS_WORD,
            as_of_utc_ns=as_of_utc_ns,
        ),
    )
    lowest = decimal_value(required(levers, "minLeverage"), "leverageFilter.minLeverage")
    highest = decimal_value(required(levers, "maxLeverage"), "leverageFilter.maxLeverage")
    lever_step = decimal_value(required(levers, "leverageStep"), "leverageFilter.leverageStep")
    leverage = _validated(
        "leverageFilter", lambda: LeverageFilter(minimum=lowest, maximum=highest, step=lever_step)
    )
    display = row.get("displayName")
    return BybitInstrument(
        record=record,
        risk=risk,
        funding_interval_min=funding_interval,
        leverage=leverage,
        special_treatment=bybit_special_treatment(_text_tuple(row, "tags")),
        symbol_type=symbol_type,
        display_name=symbol if display in (None, "") else text_value(display, "displayName"),
        upper_funding_rate=optional_decimal(row, "upperFundingRate", signed=True),
        lower_funding_rate=optional_decimal(row, "lowerFundingRate", signed=True),
        post_only_max_qty=optional_decimal(lots, "postOnlyMaxOrderQty"),
    )


# ---------------------------------------------------------------------------------------------
# One page, and the pages of one listing
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExcludedRow:
    """A row of the list that is not an instrument of a segment, and why."""

    symbol: str
    reason: ExclusionReason


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitInstrumentsPage:
    """One answer of ``instruments-info``: what was admitted, excluded, skipped, and the cursor.

    ``next_cursor`` is None at the end of the list (``nextPageCursor`` "" LIVE), else the cursor AS
    SENT (already percent-escaped by Bybit; LIVE the venue accepted it escaped once more on the
    wire, which is what the transport does). ``rejected`` counts the rows that could not be read,
    named or not; ``skipped_symbols`` names the admitted rows that could not be read.
    """

    category: BybitCategory
    instruments: tuple[BybitInstrument, ...]
    excluded: tuple[ExcludedRow, ...]
    skipped_symbols: tuple[str, ...]
    rejected: int
    samples: tuple[str, ...]
    next_cursor: str | None
    venue_time_ms: int


def _next_cursor(result: Mapping[str, object]) -> str | None:
    value = result.get(_NEXT_CURSOR)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _CURSOR.fullmatch(value):
        raise ParseFailure(_NEXT_CURSOR, "not_a_cursor")
    return value


def _check_category(result: Mapping[str, object], category: BybitCategory, *, empty: bool) -> None:
    """``result.category`` is the category asked for; LIVE an EMPTY answer carries "" instead."""
    value = result.get(_CATEGORY)
    if value == category.value or (empty and value == ""):
        return
    raise ParseFailure(_CATEGORY, "wrong_category")


def parse_instruments_page(
    payload: object, *, category: BybitCategory, as_of_utc_ns: int
) -> BybitInstrumentsPage:
    """One decoded ``instruments-info`` answer of ``category`` (see the module docstring).

    Raises:
        ParseFailure: the envelope, the list, the category or the cursor cannot be read, or a
            symbol appears twice in the page.
    """
    answer: Envelope = envelope(payload)
    rows = as_array(required(answer.result, _LIST), _LIST)
    _check_category(answer.result, category, empty=not rows)
    instruments: list[BybitInstrument] = []
    excluded: list[ExcludedRow] = []
    skipped: list[str] = []
    seen: set[str] = set()
    rejections = Rejections()
    for index, raw in enumerate(rows):
        name = row_name(raw, index)
        try:
            row = as_object(raw, f"list[{index}]")
            symbol = text_value(required(row, _SYMBOL), _SYMBOL)
        except ParseFailure as failure:
            rejections.note(name, failure)
            continue
        if symbol in seen:
            raise ParseFailure(_LIST, "duplicate_symbol")
        seen.add(symbol)
        try:
            verdict = admission(row, category)
            if isinstance(verdict, ExclusionReason):
                excluded.append(ExcludedRow(symbol, verdict))
                continue
            instruments.append(_instrument(row, verdict, as_of_utc_ns))
        except ParseFailure as failure:
            rejections.note(name, failure)
            skipped.append(symbol)
    return BybitInstrumentsPage(
        category=category,
        instruments=tuple(instruments),
        excluded=tuple(excluded),
        skipped_symbols=tuple(skipped),
        rejected=rejections.count,
        samples=rejections.samples,
        next_cursor=_next_cursor(answer.result),
        venue_time_ms=answer.venue_time_ms,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitListing:
    """The whole instrument list of one segment, read over one or more cursor pages.

    ``listing`` and ``risk`` are the L0 values the market hub and the risk engine read;
    ``instruments`` holds the Bybit-only facts by symbol, ``excluded`` the rows of the category
    that are not instruments of this segment, with their reason.
    """

    category: BybitCategory
    segment: ContractVenue
    listing: Listing
    risk: InstrumentRiskListing
    instruments: Mapping[str, BybitInstrument]
    excluded: Mapping[str, ExclusionReason]
    pages: int
    rejected: int
    samples: tuple[str, ...]

    def coin_listings(self) -> tuple[CoinListing, ...]:
        """Every instrument as the coin map reads it, in listing order."""
        return tuple(instrument.coin_listing() for instrument in self.instruments.values())


def assemble_listing(
    pages: Sequence[BybitInstrumentsPage],
    *,
    segment: ContractVenue,
    as_of_utc_ns: int,
) -> BybitListing:
    """The listing of ``segment`` from the pages of ONE cursor walk, in page order.

    Raises:
        ParseFailure: there is no page, the pages are of different categories, or a symbol appears
            on two pages (the walk went wrong; nothing is guessed).
    """
    if not pages:
        raise ParseFailure("pages", "no_page")
    category = pages[0].category
    if any(page.category is not category for page in pages):
        raise ParseFailure("pages", "mixed_categories")
    instruments: dict[str, BybitInstrument] = {}
    excluded: dict[str, ExclusionReason] = {}
    skipped: list[str] = []
    for page in pages:
        names = _page_symbols(page)
        if names & (set(instruments) | set(excluded) | set(skipped)):
            raise ParseFailure("pages", "duplicate_symbol")
        for instrument in page.instruments:
            if instrument.record.venue == segment:
                instruments[instrument.symbol] = instrument
            else:
                excluded[instrument.symbol] = ExclusionReason.OTHER_SEGMENT
        excluded.update((row.symbol, row.reason) for row in page.excluded)
        skipped.extend(page.skipped_symbols)
    records = tuple(instrument.record for instrument in instruments.values())
    specs = tuple(instrument.risk for instrument in instruments.values())
    samples = tuple(sample for page in pages for sample in page.samples)
    return BybitListing(
        category=category,
        segment=segment,
        listing=_validated(
            "listing",
            lambda: Listing(
                venue=segment,
                records=records,
                fetched_utc_ns=as_of_utc_ns,
                skipped_symbols=tuple(skipped),
            ),
        ),
        risk=_validated(
            "risk_listing",
            lambda: InstrumentRiskListing(
                venue=segment,
                specs=specs,
                skipped_symbols=tuple(skipped),
                as_of_utc_ns=as_of_utc_ns,
            ),
        ),
        instruments=MappingProxyType(instruments),
        excluded=MappingProxyType(excluded),
        pages=len(pages),
        rejected=sum(page.rejected for page in pages),
        samples=samples[:MAX_SAMPLES],
    )


def _page_symbols(page: BybitInstrumentsPage) -> set[str]:
    named: Iterable[str] = (
        *(instrument.symbol for instrument in page.instruments),
        *(row.symbol for row in page.excluded),
        *page.skipped_symbols,
    )
    return set(named)


__all__ = [
    "ADMISSION_RULES",
    "KNOWN_CONTRACT_TYPES",
    "MAX_CURSOR_CHARS",
    "PRE_LAUNCH_STATUS",
    "TRADING_STATUS",
    "AdmissionRule",
    "BybitInstrument",
    "BybitInstrumentsPage",
    "BybitListing",
    "ExcludedRow",
    "ExclusionReason",
    "LeverageFilter",
    "admission",
    "assemble_listing",
    "parse_instruments_page",
    "segment_of",
]
