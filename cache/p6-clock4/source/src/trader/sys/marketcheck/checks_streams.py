"""The stream checks: the route probes, the control channel, and the health of each feed.

"Do the streams the hub asked for really deliver, and can the connections be trusted?" Three groups.
``MD.route.<host>.<route>.<kind>``: a first-frame probe for every cell (host, route, kind of stream)
of the links in play. A subscription that was only ACKNOWLEDGED proves nothing, because the exchange
acknowledges any string, a stream on the wrong route is acknowledged and silent (LIVE 2026-10-10,
decision D17), so the probe counts DATA frames of the kind and nothing else. A DENSE cell (the
universe streams and the canary of the link) that stays silent on a LIVE link after the first-frame
deadline is a FAIL; a SPARSE cell (per-symbol streams of a quiet market) that stays silent is
UNKNOWN, never PASS and never FAIL. ``MD.stream.control``: the exchange's ``LIST_SUBSCRIPTIONS``
echo equals what was asked for (the hub declares a link LIVE only then) and no control message was
refused. ``MD.feed.<host>-<route>``: one check per link: alive, no frame lost between the seam and
the hub, no unplanned reconnect, compression negotiated.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 feed age, MI-Q09 reconnects) and MD-01,
    MD-02; research/binance.md BX-RL-06 (repeated disconnects can lead to an IP ban); the Phase 3
    design of 2026-10-10 (decisions D5, D7, D17, D18, section 1.2 and task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

A check id contains the host, the route and the kind of stream and never a symbol.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from typing import Final

from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_CONTROL as __SOURCES_CONTROL,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_FEED as __SOURCES_FEED,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_ROUTE as __SOURCES_ROUTE,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    BLOCKING_FLAGS,
    CHECK_FEED_PREFIX,
    CHECK_ROUTE_PREFIX,
    CHECK_STREAM_CONTROL,
    CONTROL_FAILURES,
    MS_PER_SECOND,
    check_feed,
    check_route,
    check_stream_control,
    feed_check_id,
    feed_checks,
    route_check_id,
    route_checks,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _cell_finding as __cell_finding,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _control_finding as __control_finding,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _feed_findings as __feed_findings,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _feed_observed as __feed_observed,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _rate_text as __rate_text,
)
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.sys.marketcheck.common import (
    Finding,
    conclude,
    fail,
    finding_of_input,
    passed,
    seconds_text,
    unknown,
    warn,
)
from trader.sys.marketcheck.facts import ConnectionFacts, MarketFacts, ProbeCell, link_names
from trader.sys.preflight.model import CheckResult
from trader_domain.market_quality import LinkPhase

_SOURCES_ROUTE = __SOURCES_ROUTE

_SOURCES_CONTROL = __SOURCES_CONTROL

_SOURCES_FEED = __SOURCES_FEED

_rate_text = __rate_text

_cell_finding = __cell_finding

_control_finding = __control_finding

_feed_observed = __feed_observed

_feed_findings = __feed_findings

__all__ = [
    "BLOCKING_FLAGS",
    "CHECK_FEED_PREFIX",
    "CHECK_ROUTE_PREFIX",
    "CHECK_STREAM_CONTROL",
    "CONTROL_FAILURES",
    "MS_PER_SECOND",
    "CheckResult",
    "ConnectionFacts",
    "Final",
    "Finding",
    "HealthFlag",
    "LinkFailureKind",
    "LinkPhase",
    "MarketFacts",
    "ProbeCell",
    "check_feed",
    "check_route",
    "check_stream_control",
    "conclude",
    "fail",
    "feed_check_id",
    "feed_checks",
    "finding_of_input",
    "link_names",
    "passed",
    "route_check_id",
    "route_checks",
    "seconds_text",
    "unknown",
    "warn",
]
