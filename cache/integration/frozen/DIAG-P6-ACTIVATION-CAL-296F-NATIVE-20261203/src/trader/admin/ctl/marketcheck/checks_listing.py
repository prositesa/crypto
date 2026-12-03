"""The listing checks: the universe parses, the four families exist, the book confirms the listing.

"Is the list of contracts the hub trades on complete, understood, and alive?" Three checks.
``MD.listing.parse``: every symbol of both listings was read and classified (unknown symbols must be
0: a contract kind this code does not know is never scored). ``MD.listing.families``: the four
families of the user (USDT/USDC perpetuals, quarterlies, TradFi perpetuals, COIN-M) all exist, and a
family that exists has a TRADING contract. ``MD.listing.cross``: the listing laid against the live
all-symbol ``bookTicker`` of the same host, the cross-check of Phase 2 (``check_listing``),
reused as it is for USD-M and, under ``MD.listing.cross.coinm``, for COIN-M.

Owner document: research/binance.md BX-FLT-01, BX-DC-16 and BX-DC-18 (the listing, only TRADING
    allows an entry, unknown values are UNKNOWN); MARKET_INTELLIGENCE.md section 3 and MD-16; the
    Phase 3 design of 2026-10-10 (decisions D22 and D23, task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The cross-check is the one of ``trader.sys.preflight.checks`` and needs the Phase 2 models
(``ExchangeInfo``, ``BookTickers``). They are built here from the hub's listing and the REST rows,
and carry ONLY what the cross-check reads: the symbol and the status of each contract, the symbol
and the time of each book row. A contract the parser could not read has no spec here, so a live row
for it shows as "not in the listing" next to the FAIL of ``MD.listing.parse``. A COIN-M quantity is
an integer number of contracts and is not interpreted here. Fields the listing does not carry
(quantity limits) are 0, which the exchange's own convention reads as "disabled" (BX-FLT-02).
"""

from decimal import Decimal
from typing import Final

from trader.admin.ctl.marketcheck.common import (
    Finding,
    conclude,
    fail,
    name_list,
    passed,
    plural,
    unknown,
    warn,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts, RestRead
from trader.admin.ctl.preflight import checks as preflight_checks
from trader.admin.ctl.preflight.facts import PublicFacts, ReadFailure
from trader.admin.ctl.preflight.model import CheckResult
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.exchange_models import (
    BookTicker,
    BookTickers,
    ExchangeInfo,
    InstrumentSpec,
    SymbolStatus,
)
from trader_domain.market_models import BookTopBatch, Listing
from trader_domain.venues import require_binance_segment

CHECK_LISTING_PARSE: Final = "MD.listing.parse"
CHECK_LISTING_FAMILIES: Final = "MD.listing.families"
CHECK_LISTING_CROSS: Final = "MD.listing.cross"
CHECK_LISTING_CROSS_COINM: Final = "MD.listing.cross.coinm"

FAMILY_GROUPS: Final = ("USDT/USDC perpetual", "quarterly", "TradFi", "COIN-M")
"""The four groups of the user (``ContractFamily.user_group``); ``unknown`` is not one of them."""

_SOURCES_PARSE: Final = ("BX-DC-18", "BX-FLT-04", "MD-16")
_SOURCES_FAMILIES: Final = ("MD-16", "plan section 1.2")
_SOURCES_CROSS: Final = ("BX-FLT-01", "BX-DC-16", "D23")
_NOT_READ: Final = "not read"
_NO_LISTING_REASON: Final = "the hub has no listing of this host"
_MIN_AS_OF_NS: Final = 1


# --- MD.listing.parse -----------------------------------------------------------------------------


def _unknown_symbols(listing: Listing) -> tuple[str, ...]:
    """Symbols the parser skipped, or whose family or status this code does not know."""
    names = [*listing.skipped_symbols]
    names.extend(
        record.symbol
        for record in listing.records
        if record.family is ContractFamily.UNKNOWN or record.status is SymbolStatus.UNKNOWN
    )
    return tuple(dict.fromkeys(names))


def _universe_failures(facts: MarketFacts) -> str:
    """The REST faults of the listing reads, as ``FAULT n`` pairs (empty if there are none)."""
    failures = facts.diagnostics.universe.failures
    return ", ".join(f"{name} {count}" for name, count in sorted(failures.items()))


def _missing_listing(facts: MarketFacts, venue: ContractVenue) -> Finding:
    reads = _universe_failures(facts)
    why = f" (listing read faults: {reads})" if reads else ""
    return unknown(f"the listing of {venue.value} was never read{why}, so it is not verified.")


def check_listing_parse(facts: MarketFacts) -> CheckResult:
    """MD.listing.parse: every listed symbol was read and classified (unknown symbols: 0)."""
    findings: list[Finding] = []
    parts: list[str] = []
    for venue in (ContractVenue.USD_M, ContractVenue.COIN_M):
        listing = facts.listing_of(venue)
        if listing is None:
            parts.append(f"{venue.value}: {_NOT_READ}")
            findings.append(_missing_listing(facts, venue))
            continue
        unknown_names = _unknown_symbols(listing)
        read = len(listing.records)
        parts.append(f"{venue.value}: {read} symbols read, {len(unknown_names)} unknown")
        if unknown_names:
            findings.append(
                fail(
                    f"{venue.value} lists {plural(len(unknown_names), 'symbol')} this code cannot "
                    f"read or classify ({name_list(unknown_names)}); they are never scored."
                )
            )
        else:
            findings.append(passed())
    return conclude(
        check_id=CHECK_LISTING_PARSE,
        title="Every listed symbol is read and classified",
        required="every symbol of both listings parses and has a known family and status "
        "(unknown symbols: 0)",
        observed="; ".join(parts),
        findings=findings,
        sources=_SOURCES_PARSE,
    )


# --- MD.listing.families --------------------------------------------------------------------------


def _group_counts(facts: MarketFacts) -> dict[str, tuple[int, int]]:
    """For each of the four groups: (symbols listed, symbols in status TRADING)."""
    counts = dict.fromkeys(FAMILY_GROUPS, (0, 0))
    for venue in (ContractVenue.USD_M, ContractVenue.COIN_M):
        listing = facts.listing_of(venue)
        if listing is None:
            continue
        for record in listing.records:
            group = record.family.user_group
            if group not in counts:
                continue
            listed, trading = counts[group]
            counts[group] = (listed + 1, trading + (1 if record.is_trading else 0))
    return counts


def _venue_of_group(group: str) -> ContractVenue:
    return ContractVenue.COIN_M if group == "COIN-M" else ContractVenue.USD_M


def _family_finding(facts: MarketFacts, group: str, listed: int, trading: int) -> Finding:
    if listed == 0:
        venue = _venue_of_group(group)
        if facts.listing_of(venue) is None:
            return unknown(
                f"the {group} family cannot be judged: the {venue.value} listing is missing."
            )
        return fail(
            f"the {group} family is empty in the listing; the universe is smaller than designed."
        )
    if trading == 0:
        return warn(f"the {group} family has {listed} contracts and none is TRADING.")
    return passed()


def check_listing_families(facts: MarketFacts) -> CheckResult:
    """MD.listing.families: all four families are non-empty, and each has a TRADING contract."""
    counts = _group_counts(facts)
    findings = [
        _family_finding(facts, group, listed, trading)
        for group, (listed, trading) in counts.items()
    ]
    observed = "; ".join(
        f"{group} {listed} listed / {trading} TRADING"
        for group, (listed, trading) in counts.items()
    )
    return conclude(
        check_id=CHECK_LISTING_FAMILIES,
        title="The four contract families exist in the listing",
        required="USDT/USDC perpetual, quarterly, TradFi and COIN-M each have listed contracts, "
        "at least one TRADING",
        observed=observed,
        findings=findings,
        sources=_SOURCES_FAMILIES,
    )


# --- MD.listing.cross -----------------------------------------------------------------------------


def _places(step: Decimal) -> int:
    """The decimal places of a tick or step size (0 for a whole number)."""
    exponent = step.normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def instrument_spec_of(record: ContractRecord) -> InstrumentSpec:
    """The Phase 2 ``InstrumentSpec`` of a contract record: what the cross-check reads is real.

    Symbol, status, assets, tick and step sizes and the price filter come from the record; the
    fields the record does not carry are 0 (disabled, BX-FLT-02).
    """
    return InstrumentSpec(
        symbol=record.symbol,
        pair=record.pair,
        contract_type=record.contract_type,
        status=record.status,
        base_asset=record.base_asset,
        quote_asset=record.quote_asset,
        margin_asset=record.margin_asset,
        onboard_date_ms=record.onboard_ms,
        price_precision=_places(record.tick_size),
        quantity_precision=_places(record.step_size),
        tick_size=record.tick_size,
        min_price=record.min_price,
        max_price=record.max_price,
        step_size=record.step_size,
        min_quantity=Decimal(0),
        max_quantity=Decimal(0),
        market_step_size=record.step_size,
        market_min_quantity=Decimal(0),
        market_max_quantity=Decimal(0),
        min_notional=record.min_notional if record.min_notional is not None else Decimal(0),
    )


def exchange_info_of(listing: Listing) -> ExchangeInfo:
    """The Phase 2 ``ExchangeInfo`` of a listing (the records only; see the module docstring)."""
    return ExchangeInfo(
        symbols=tuple(instrument_spec_of(record) for record in listing.records),
        as_of_utc_ns=max(listing.fetched_utc_ns, _MIN_AS_OF_NS),
    )


def book_tickers_of(batch: BookTopBatch) -> BookTickers:
    """The Phase 2 ``BookTickers`` of the REST rows (the row time is the exchange's ``time``)."""
    return BookTickers(
        rows=tuple(
            BookTicker(
                symbol=top.symbol,
                bid_price=top.bid,
                bid_quantity=top.bid_qty,
                ask_price=top.ask,
                ask_quantity=top.ask_qty,
                time_ms=top.tx_ms,
                last_update_id=top.update_id,
            )
            for top in batch.tops
        ),
        as_of_utc_ns=max(batch.fetched_utc_ns, _MIN_AS_OF_NS),
    )


def listing_source(
    facts: MarketFacts, listing: Listing | None, book: RestRead[BookTopBatch]
) -> PublicFacts:
    """The facts the Phase 2 listing check reads, for one host.

    A missing listing or book is a ``ReadFailure`` with the sentence of the read, so the check says
    UNKNOWN with that reason (a failed read is never "nothing there", BX-DC-06).
    """
    failures: dict[str, ReadFailure] = {}
    info = None if listing is None else exchange_info_of(listing)
    if listing is None:
        failures["exchange_info"] = ReadFailure(
            operation="exchange_info", attempted=True, summary=_NO_LISTING_REASON
        )
    live = None if book.value is None else book_tickers_of(book.value)
    if book.value is None:
        failures["book_tickers"] = ReadFailure(
            operation="book_tickers", attempted=book.attempted, summary=book.failure
        )
    return PublicFacts(
        server_time_ms=facts.exchange_ms,
        offset=None,
        exchange_info=info,
        book_tickers=live,
        failures=failures,
    )


def check_listing_cross(facts: MarketFacts, venue: ContractVenue) -> CheckResult:
    """MD.listing.cross (USD-M) or MD.listing.cross.coinm: the listing against the live book.

    The verdict is that of ``trader.sys.preflight.checks.check_listing`` (PASS when every TRADING
    symbol has a live row and every live row is listed or an expired delivery contract; WARN for a
    TRADING symbol without a live row or a live row that is neither listed nor expired; UNKNOWN for
    a book that is missing, empty or not live; FAIL for an empty listing), under the id of this
    check.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
    """
    require_binance_segment(venue)
    source = listing_source(facts, facts.listing_of(venue), facts.book_of(venue))
    check_id = CHECK_LISTING_CROSS if venue is ContractVenue.USD_M else CHECK_LISTING_CROSS_COINM
    inner = preflight_checks.check_listing(source, check_id)
    return CheckResult(
        check_id=check_id,
        title=f"{venue.value} listing matches the live order books",
        status=inner.status,
        observed=inner.observed,
        required=inner.required,
        detail=inner.detail,
        sources=_SOURCES_CROSS,
    )
