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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from decimal import Decimal as Decimal
from typing import Final as Final

from trader.admin.ctl.marketcheck.checks_listing import (
    _MIN_AS_OF_NS as _MIN_AS_OF_NS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _NO_LISTING_REASON as _NO_LISTING_REASON,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _NOT_READ as _NOT_READ,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_CROSS as _SOURCES_CROSS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_FAMILIES as _SOURCES_FAMILIES,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _SOURCES_PARSE as _SOURCES_PARSE,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    CHECK_LISTING_CROSS as CHECK_LISTING_CROSS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    CHECK_LISTING_CROSS_COINM as CHECK_LISTING_CROSS_COINM,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    CHECK_LISTING_FAMILIES as CHECK_LISTING_FAMILIES,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    CHECK_LISTING_PARSE as CHECK_LISTING_PARSE,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    FAMILY_GROUPS as FAMILY_GROUPS,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _family_finding as _family_finding,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _group_counts as _group_counts,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _missing_listing as _missing_listing,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _places as _places,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _universe_failures as _universe_failures,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _unknown_symbols as _unknown_symbols,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    _venue_of_group as _venue_of_group,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    book_tickers_of as book_tickers_of,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    check_listing_cross as check_listing_cross,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    check_listing_families as check_listing_families,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    check_listing_parse as check_listing_parse,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    exchange_info_of as exchange_info_of,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    instrument_spec_of as instrument_spec_of,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    listing_source as listing_source,
)
from trader.sys.marketcheck.common import Finding as Finding
from trader.sys.marketcheck.common import conclude as conclude
from trader.sys.marketcheck.common import fail as fail
from trader.sys.marketcheck.common import name_list as name_list
from trader.sys.marketcheck.common import passed as passed
from trader.sys.marketcheck.common import plural as plural
from trader.sys.marketcheck.common import unknown as unknown
from trader.sys.marketcheck.common import warn as warn
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.marketcheck.facts import RestRead as RestRead
from trader.sys.preflight import checks as preflight_checks
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import ReadFailure as ReadFailure
from trader.sys.preflight.model import CheckResult as CheckResult
from trader_domain.contract_family import ContractFamily as ContractFamily
from trader_domain.contract_family import ContractRecord as ContractRecord
from trader_domain.contract_family import ContractVenue as ContractVenue
from trader_domain.exchange_models import BookTicker as BookTicker
from trader_domain.exchange_models import BookTickers as BookTickers
from trader_domain.exchange_models import ExchangeInfo as ExchangeInfo
from trader_domain.exchange_models import InstrumentSpec as InstrumentSpec
from trader_domain.exchange_models import SymbolStatus as SymbolStatus
from trader_domain.market_models import BookTopBatch as BookTopBatch
from trader_domain.market_models import Listing as Listing
from trader_domain.venues import require_binance_segment as require_binance_segment
