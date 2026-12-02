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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.admin.ctl.marketcheck.gather import (
    NO_SNAPSHOT,
    LinkSnapshot,
    all_connection_facts,
    connection_facts,
    connection_verdicts,
    kind_counts,
    probe_cells,
    snapshot_links,
    watched_hosts,
)
from trader.admin.ctl.marketcheck.gather import (
    _age_ms as __age_ms,
)
from trader.marketdata.ingest import LinkCounters
from trader.marketdata.session import HubDiagnostics
from trader.marketdata.supervisor import LinkStatus
from trader.sys.marketcheck.facts import (
    EXPECTED_CELLS,
    LINK_SEPARATOR,
    CellKind,
    ConnectionFacts,
    ProbeCell,
    link_order_key,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import ConnectionVerdict, InputVerdict

_age_ms = __age_ms

__all__ = [
    "EXPECTED_CELLS",
    "LINK_SEPARATOR",
    "NO_SNAPSHOT",
    "NS_PER_MS",
    "CellKind",
    "ConnectionFacts",
    "ConnectionVerdict",
    "Final",
    "HubDiagnostics",
    "InputVerdict",
    "Iterable",
    "LinkCounters",
    "LinkSnapshot",
    "LinkStatus",
    "Mapping",
    "MappingProxyType",
    "ProbeCell",
    "all_connection_facts",
    "connection_facts",
    "connection_verdicts",
    "dataclass",
    "kind_counts",
    "link_order_key",
    "probe_cells",
    "snapshot_links",
    "watched_hosts",
]
