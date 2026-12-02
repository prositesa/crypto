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

from trader.admin.ctl.marketcheck.checks_data import (
    book_checks,
    check_book_top,
    check_breadth,
    check_candles,
    check_mark,
    check_price,
    check_pu_chain,
    check_top_crosscheck,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_clock,
    check_counters,
    check_latency,
    check_loop_lag,
    check_ready,
    check_reconcile,
    check_reconnects,
    check_rest_rtt,
    check_resume,
    check_watch,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    check_listing_cross,
    check_listing_families,
    check_listing_parse,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    check_stream_control,
    feed_checks,
    route_checks,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts
from trader.admin.ctl.preflight.model import CheckResult
from trader_domain.contract_family import ContractVenue


def all_checks(facts: MarketFacts) -> tuple[CheckResult, ...]:
    """Every check of the market check on ``facts``, in the order of the report."""
    return (
        check_ready(facts),
        check_watch(facts),
        check_clock(facts),
        check_listing_parse(facts),
        check_listing_families(facts),
        check_listing_cross(facts, ContractVenue.USD_M),
        check_listing_cross(facts, ContractVenue.COIN_M),
        *route_checks(facts),
        check_stream_control(facts),
        *feed_checks(facts),
        check_mark(facts),
        check_book_top(facts),
        check_price(facts),
        *book_checks(facts),
        check_pu_chain(facts),
        check_top_crosscheck(facts),
        check_candles(facts),
        check_latency(facts),
        check_rest_rtt(facts),
        check_loop_lag(facts),
        check_reconnects(facts),
        check_resume(facts),
        check_reconcile(facts),
        check_counters(facts),
        check_breadth(facts),
    )
