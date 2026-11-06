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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from typing import Final

from trader.admin.ctl.marketcheck.checks_hub import (
    _LIMITING_FAULTS as __LIMITING_FAULTS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_CLOCK as __SOURCES_CLOCK,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_COUNTERS as __SOURCES_COUNTERS,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_LATENCY as __SOURCES_LATENCY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_LOOP as __SOURCES_LOOP,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_READY as __SOURCES_READY,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RECONCILE as __SOURCES_RECONCILE,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RECONNECT as __SOURCES_RECONNECT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_RTT as __SOURCES_RTT,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _SOURCES_WATCH as __SOURCES_WATCH,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    CHECK_CLOCK,
    CHECK_COUNTERS,
    CHECK_LATENCY,
    CHECK_LOOP_LAG,
    CHECK_READY,
    CHECK_RECONCILE,
    CHECK_RECONNECTS,
    CHECK_REST_RTT,
    CHECK_RESUME,
    CHECK_WATCH,
    PARSE_ERROR_FAIL_PERCENT,
    PERCENT_FULL,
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
from trader.admin.ctl.marketcheck.checks_hub import (
    _counter_findings as __counter_findings,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _global_check as __global_check,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _latency_observed as __latency_observed,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _loss_findings as __loss_findings,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _ms as __ms,
)
from trader.admin.ctl.marketcheck.checks_hub import (
    _reconcile_findings as __reconcile_findings,
)
from trader.marketdata.health import StoreCounters
from trader.marketdata.link import HealthFlag
from trader.sys.marketcheck.common import (
    Finding,
    conclude,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    unknown,
    warn,
)
from trader.sys.marketcheck.facts import MarketFacts
from trader.sys.preflight import checks as preflight_checks
from trader.sys.preflight.model import CheckResult
from trader_domain.clock import NS_PER_MS
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import InputKind
from trader_domain.venues import BINANCE_SEGMENTS

_SOURCES_READY = __SOURCES_READY

_SOURCES_WATCH = __SOURCES_WATCH

_SOURCES_CLOCK = __SOURCES_CLOCK

_SOURCES_LATENCY = __SOURCES_LATENCY

_SOURCES_RTT = __SOURCES_RTT

_SOURCES_LOOP = __SOURCES_LOOP

_SOURCES_RECONNECT = __SOURCES_RECONNECT

_SOURCES_RECONCILE = __SOURCES_RECONCILE

_SOURCES_COUNTERS = __SOURCES_COUNTERS

_LIMITING_FAULTS = __LIMITING_FAULTS

_ms = __ms

_latency_observed = __latency_observed

_global_check = __global_check

_reconcile_findings = __reconcile_findings

_counter_findings = __counter_findings

_loss_findings = __loss_findings

__all__ = [
    "BINANCE_SEGMENTS",
    "CHECK_CLOCK",
    "CHECK_COUNTERS",
    "CHECK_LATENCY",
    "CHECK_LOOP_LAG",
    "CHECK_READY",
    "CHECK_RECONCILE",
    "CHECK_RECONNECTS",
    "CHECK_REST_RTT",
    "CHECK_RESUME",
    "CHECK_WATCH",
    "NS_PER_MS",
    "PARSE_ERROR_FAIL_PERCENT",
    "PERCENT_FULL",
    "CheckResult",
    "Final",
    "Finding",
    "HealthFlag",
    "InputKind",
    "MarketFacts",
    "MarketRestFault",
    "StoreCounters",
    "check_clock",
    "check_counters",
    "check_latency",
    "check_loop_lag",
    "check_ready",
    "check_reconcile",
    "check_reconnects",
    "check_rest_rtt",
    "check_resume",
    "check_watch",
    "conclude",
    "fail",
    "finding_of_input",
    "input_of",
    "name_list",
    "passed",
    "plural",
    "preflight_checks",
    "unknown",
    "warn",
]
