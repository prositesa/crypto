"""All the checks of the market check, in the order of the report.

"What does a market check judge, and in what order does the person read it?" ``all_checks`` runs
every check on one ``MarketFacts`` and returns the results in the order of the report: the start-up
(``MD.hub.ready``, ``MD.watch``), the clock, the listing, the route probes, the control channel and
the feeds, the data (mark price, book top, price, local books, candles), the latencies and the
global inputs, the REST proofs, the counters, the breadth. Each check is a pure function of the
facts (no clock, no file, no network) in one of the sibling modules; the ids are:

* ``MD.hub.ready``, ``MD.watch``, ``MD.clock``;
* ``MD.listing.parse``, ``MD.listing.families``, ``MD.listing.cross`` (and ``.coinm``);
* ``MD.route.<host>.<route>.<kind>`` (one per cell of each link), ``MD.stream.control``,
  ``MD.feed.<host>-<route>``;
* ``MI-Q01.mark``, ``MI-Q01.book-top``, ``MI-Q02.price``, ``MI-Q03.book.<n>``,
  ``MI-Q03.pu-chain``, ``MI-Q03.top-crosscheck``, ``MI-Q05.candles``;
* ``MI-Q06.latency``, ``MI-Q06.rest-rtt``, ``MD.loop-lag``, ``MD.reconnects``, ``MD.resume``;
* ``MD.rest.reconcile``, ``MD.hub.counters``, ``MD.breadth``.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09); research/binance.md BX-DC-06
    (a failed read is UNKNOWN); the Phase 3 design of 2026-10-10 (task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

A check id matches ``^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$`` and never contains symbol text (the symbol
of a book check is in its ``observed``; its id carries the position in the watch set).
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from trader.admin.ctl.marketcheck.checks import (
    all_checks as all_checks,
)
from trader.sys.marketcheck.checks_data import book_checks as book_checks
from trader.sys.marketcheck.checks_data import check_book_top as check_book_top
from trader.sys.marketcheck.checks_data import check_breadth as check_breadth
from trader.sys.marketcheck.checks_data import check_candles as check_candles
from trader.sys.marketcheck.checks_data import check_mark as check_mark
from trader.sys.marketcheck.checks_data import check_price as check_price
from trader.sys.marketcheck.checks_data import check_pu_chain as check_pu_chain
from trader.sys.marketcheck.checks_data import check_top_crosscheck as check_top_crosscheck
from trader.sys.marketcheck.checks_hub import check_clock as check_clock
from trader.sys.marketcheck.checks_hub import check_counters as check_counters
from trader.sys.marketcheck.checks_hub import check_latency as check_latency
from trader.sys.marketcheck.checks_hub import check_loop_lag as check_loop_lag
from trader.sys.marketcheck.checks_hub import check_ready as check_ready
from trader.sys.marketcheck.checks_hub import check_reconcile as check_reconcile
from trader.sys.marketcheck.checks_hub import check_reconnects as check_reconnects
from trader.sys.marketcheck.checks_hub import check_rest_rtt as check_rest_rtt
from trader.sys.marketcheck.checks_hub import check_resume as check_resume
from trader.sys.marketcheck.checks_hub import check_watch as check_watch
from trader.sys.marketcheck.checks_listing import check_listing_cross as check_listing_cross
from trader.sys.marketcheck.checks_listing import check_listing_families as check_listing_families
from trader.sys.marketcheck.checks_listing import check_listing_parse as check_listing_parse
from trader.sys.marketcheck.checks_streams import check_stream_control as check_stream_control
from trader.sys.marketcheck.checks_streams import feed_checks as feed_checks
from trader.sys.marketcheck.checks_streams import route_checks as route_checks
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.preflight.model import CheckResult as CheckResult
from trader_domain.contract_family import ContractVenue as ContractVenue
