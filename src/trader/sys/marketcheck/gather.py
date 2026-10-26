"""Turns what the hub shows into the facts of the check (pure assembly, no I/O).

"How does the picture of a running hub become ``ConnectionFacts`` and ``ProbeCell``?" The hub's
public ``diagnostics()`` lists its links with LIVE counters (they keep counting while the hub runs),
so a snapshot taken at the start of the observation window has to be a COPY: ``LinkSnapshot``
freezes the counts that the probes need, and the difference to a later snapshot is what arrived in
the window. Everything here is synchronous and reads no clock: the moments are arguments.

Owner document: MARKET_INTELLIGENCE.md section 3 (the route of each stream) and section 11 (MD-01,
    MD-02: the canary of a link, the first frame); the Phase 3 design of 2026-10-10 (plan section
    1.2, decisions D7 and D17, task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

A per-symbol cell (depth or kline of the watch set, bookTicker on dstream) is only expected on a
host that a watched symbol rides. The host of a watched symbol is the host of the link that carries
its local book (``BookHealth.link``): that is how a hub with ``stream.coinm_host`` set to
``fstream`` and a hub with ``dstream`` are both probed correctly without the check knowing the
setting.
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Iterable as Iterable
from collections.abc import Mapping as Mapping
from dataclasses import dataclass as dataclass
from types import MappingProxyType as MappingProxyType
from typing import Final as Final

from trader.admin.ctl.marketcheck.gather import (
    NO_SNAPSHOT as NO_SNAPSHOT,
)
from trader.admin.ctl.marketcheck.gather import (
    LinkSnapshot as LinkSnapshot,
)
from trader.admin.ctl.marketcheck.gather import (
    _age_ms as _age_ms,
)
from trader.admin.ctl.marketcheck.gather import (
    all_connection_facts as all_connection_facts,
)
from trader.admin.ctl.marketcheck.gather import (
    connection_facts as connection_facts,
)
from trader.admin.ctl.marketcheck.gather import (
    connection_verdicts as connection_verdicts,
)
from trader.admin.ctl.marketcheck.gather import (
    kind_counts as kind_counts,
)
from trader.admin.ctl.marketcheck.gather import (
    probe_cells as probe_cells,
)
from trader.admin.ctl.marketcheck.gather import (
    snapshot_links as snapshot_links,
)
from trader.admin.ctl.marketcheck.gather import (
    watched_hosts as watched_hosts,
)
from trader.marketdata.ingest import LinkCounters as LinkCounters
from trader.marketdata.session import HubDiagnostics as HubDiagnostics
from trader.marketdata.supervisor import LinkStatus as LinkStatus
from trader.sys.marketcheck.facts import EXPECTED_CELLS as EXPECTED_CELLS
from trader.sys.marketcheck.facts import LINK_SEPARATOR as LINK_SEPARATOR
from trader.sys.marketcheck.facts import CellKind as CellKind
from trader.sys.marketcheck.facts import ConnectionFacts as ConnectionFacts
from trader.sys.marketcheck.facts import ProbeCell as ProbeCell
from trader.sys.marketcheck.facts import link_order_key as link_order_key
from trader_domain.clock import NS_PER_MS as NS_PER_MS
from trader_domain.market_quality import ConnectionVerdict as ConnectionVerdict
from trader_domain.market_quality import InputVerdict as InputVerdict
