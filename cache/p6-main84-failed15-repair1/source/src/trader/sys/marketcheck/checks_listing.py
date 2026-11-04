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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from decimal import Decimal
from typing import Final

from trader.admin.ctl.marketcheck.checks_listing import (
    _MIN_AS_OF_NS as __MIN_AS_OF_NS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _NO_LISTING_REASON as __NO_LISTING_REASON,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _NOT_READ as __NOT_READ,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_CROSS as __SOURCES_CROSS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_FAMILIES as __SOURCES_FAMILIES,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_PARSE as __SOURCES_PARSE,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    CHECK_LISTING_CROSS,
    CHECK_LISTING_CROSS_COINM,
    CHECK_LISTING_FAMILIES,
    CHECK_LISTING_PARSE,
    FAMILY_GROUPS,
    book_tickers_of,
    check_listing_cross,
    check_listing_families,
    check_listing_parse,
    exchange_info_of,
    instrument_spec_of,
    listing_source,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _family_finding as __family_finding,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _group_counts as __group_counts,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _missing_listing as __missing_listing,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _places as __places,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _universe_failures as __universe_failures,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _unknown_symbols as __unknown_symbols,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _venue_of_group as __venue_of_group,
)
from trader.sys.marketcheck.common import (
    Finding,
    conclude,
    fail,
    name_list,
    passed,
    plural,
    unknown,
    warn,
)
from trader.sys.marketcheck.facts import MarketFacts, RestRead
from trader.sys.preflight import checks as preflight_checks
from trader.sys.preflight.facts import PublicFacts, ReadFailure
from trader.sys.preflight.model import CheckResult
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

_SOURCES_PARSE = __SOURCES_PARSE

_SOURCES_FAMILIES = __SOURCES_FAMILIES

_SOURCES_CROSS = __SOURCES_CROSS

_NOT_READ = __NOT_READ

_NO_LISTING_REASON = __NO_LISTING_REASON

_MIN_AS_OF_NS = __MIN_AS_OF_NS

_unknown_symbols = __unknown_symbols

_universe_failures = __universe_failures

_missing_listing = __missing_listing

_group_counts = __group_counts

_venue_of_group = __venue_of_group

_family_finding = __family_finding

_places = __places

__all__ = [
    "CHECK_LISTING_CROSS",
    "CHECK_LISTING_CROSS_COINM",
    "CHECK_LISTING_FAMILIES",
    "CHECK_LISTING_PARSE",
    "FAMILY_GROUPS",
    "BookTicker",
    "BookTickers",
    "BookTopBatch",
    "CheckResult",
    "ContractFamily",
    "ContractRecord",
    "ContractVenue",
    "Decimal",
    "ExchangeInfo",
    "Final",
    "Finding",
    "InstrumentSpec",
    "Listing",
    "MarketFacts",
    "PublicFacts",
    "ReadFailure",
    "RestRead",
    "SymbolStatus",
    "book_tickers_of",
    "check_listing_cross",
    "check_listing_families",
    "check_listing_parse",
    "conclude",
    "exchange_info_of",
    "fail",
    "instrument_spec_of",
    "listing_source",
    "name_list",
    "passed",
    "plural",
    "preflight_checks",
    "require_binance_segment",
    "unknown",
    "warn",
]
