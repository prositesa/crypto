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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from typing import Final as Final

from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_CONTROL as _SOURCES_CONTROL,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_FEED as _SOURCES_FEED,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _SOURCES_ROUTE as _SOURCES_ROUTE,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    BLOCKING_FLAGS as BLOCKING_FLAGS,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    CHECK_FEED_PREFIX as CHECK_FEED_PREFIX,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    CHECK_ROUTE_PREFIX as CHECK_ROUTE_PREFIX,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    CHECK_STREAM_CONTROL as CHECK_STREAM_CONTROL,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    CONTROL_FAILURES as CONTROL_FAILURES,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    MS_PER_SECOND as MS_PER_SECOND,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _cell_finding as _cell_finding,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _control_finding as _control_finding,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _feed_findings as _feed_findings,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _feed_observed as _feed_observed,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    _rate_text as _rate_text,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    check_feed as check_feed,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    check_route as check_route,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    check_stream_control as check_stream_control,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    feed_check_id as feed_check_id,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    feed_checks as feed_checks,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    route_check_id as route_check_id,
)
from trader.admin.ctl.marketcheck.checks_streams import (
    route_checks as route_checks,
)
from trader.marketdata.link import HealthFlag as HealthFlag
from trader.marketdata.link import LinkFailureKind as LinkFailureKind
from trader.sys.marketcheck.common import Finding as Finding
from trader.sys.marketcheck.common import conclude as conclude
from trader.sys.marketcheck.common import fail as fail
from trader.sys.marketcheck.common import finding_of_input as finding_of_input
from trader.sys.marketcheck.common import passed as passed
from trader.sys.marketcheck.common import seconds_text as seconds_text
from trader.sys.marketcheck.common import unknown as unknown
from trader.sys.marketcheck.common import warn as warn
from trader.sys.marketcheck.facts import ConnectionFacts as ConnectionFacts
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.marketcheck.facts import ProbeCell as ProbeCell
from trader.sys.marketcheck.facts import link_names as link_names
from trader.sys.preflight.model import CheckResult as CheckResult
from trader_domain.market_quality import LinkPhase as LinkPhase
