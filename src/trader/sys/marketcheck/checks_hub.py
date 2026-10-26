"""The hub checks: readiness, the watch set, the clock, the latencies, REST proofs and the counters.

"Is the machine that feeds the data healthy, and is it quietly losing something?" The checks here
judge the PIPE rather than the prices: whether the hub came up (``MD.hub.ready``), whether it
watches
what was asked (``MD.watch``), the clock estimate (``MD.clock``), the stream lag
(``MI-Q06.latency``), the REST round trip (``MI-Q06.rest-rtt``), the event loop (``MD.loop-lag``),
the reconnects and the resume guard (``MD.reconnects``, ``MD.resume``), the REST proofs of the
streams (``MD.rest.reconcile``) and the counters of everything the hub dropped, filtered or could
not read (``MD.hub.counters``).

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01, MI-Q06 stream lag, MI-Q09 reconnects)
    and MD-03 to MD-08; research/binance.md BX-RL-03 (429 and 418), BX-DC-10 and DP-HC05 (the
    clock); master-prompt.md M§66 (never assume what happened while disconnected); the Phase 3
    design of 2026-10-10 (decisions D11, D12, D13, D23 and task T15, rule G13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The latency verdicts are the hub's own (``evaluate_latency`` and its siblings); this module adds the
numbers a person needs to read them (percentiles, uncertainty, round trips). An unusable clock
estimate makes the latency UNKNOWN, never PASS (decision D13). Ghost rows (symbols the stream sends
and the listing does not hold) are a WARN, never a FAIL: the mark array carries eight of them all
day long (LIVE 2026-10-10, decision D23).
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from typing import Final as Final

from trader.admin.ctl.marketcheck.checks_hub import (
    _LIMITING_FAULTS as _LIMITING_FAULTS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_CLOCK as _SOURCES_CLOCK,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_COUNTERS as _SOURCES_COUNTERS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_LATENCY as _SOURCES_LATENCY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_LOOP as _SOURCES_LOOP,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_READY as _SOURCES_READY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RECONCILE as _SOURCES_RECONCILE,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RECONNECT as _SOURCES_RECONNECT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RTT as _SOURCES_RTT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_WATCH as _SOURCES_WATCH,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_CLOCK as CHECK_CLOCK,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_COUNTERS as CHECK_COUNTERS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_LATENCY as CHECK_LATENCY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_LOOP_LAG as CHECK_LOOP_LAG,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_READY as CHECK_READY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_RECONCILE as CHECK_RECONCILE,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_RECONNECTS as CHECK_RECONNECTS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_REST_RTT as CHECK_REST_RTT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_RESUME as CHECK_RESUME,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_WATCH as CHECK_WATCH,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    PARSE_ERROR_FAIL_PERCENT as PARSE_ERROR_FAIL_PERCENT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    PERCENT_FULL as PERCENT_FULL,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _counter_findings as _counter_findings,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _global_check as _global_check,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _latency_observed as _latency_observed,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _loss_findings as _loss_findings,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _ms as _ms,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _reconcile_findings as _reconcile_findings,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_clock as check_clock,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_counters as check_counters,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_latency as check_latency,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_loop_lag as check_loop_lag,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_ready as check_ready,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_reconcile as check_reconcile,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_reconnects as check_reconnects,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_rest_rtt as check_rest_rtt,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_resume as check_resume,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    check_watch as check_watch,
)
from trader.marketdata.health import StoreCounters as StoreCounters
from trader.marketdata.link import HealthFlag as HealthFlag
from trader.sys.marketcheck.common import Finding as Finding
from trader.sys.marketcheck.common import conclude as conclude
from trader.sys.marketcheck.common import fail as fail
from trader.sys.marketcheck.common import finding_of_input as finding_of_input
from trader.sys.marketcheck.common import input_of as input_of
from trader.sys.marketcheck.common import name_list as name_list
from trader.sys.marketcheck.common import passed as passed
from trader.sys.marketcheck.common import plural as plural
from trader.sys.marketcheck.common import unknown as unknown
from trader.sys.marketcheck.common import warn as warn
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.preflight import checks as preflight_checks
from trader.sys.preflight.model import CheckResult as CheckResult
from trader_domain.clock import NS_PER_MS as NS_PER_MS
from trader_domain.market_ports import MarketRestFault as MarketRestFault
from trader_domain.market_quality import InputKind as InputKind
from trader_domain.venues import BINANCE_SEGMENTS as BINANCE_SEGMENTS
