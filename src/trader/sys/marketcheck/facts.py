"""What one market check run observed: the facts the checks judge (plain immutable values).

"What did the hub show in these seconds, and what did the check read for itself?" ``MarketFacts`` is
the whole answer, taken at the END of the observation window from the hub's public side only (its
view, its health and its diagnostics, never a private attribute) plus the few public REST reads the
check makes itself (the all-symbol ``bookTicker`` of both hosts and the exchange time, for the
cross-check of the listing). Nothing here reads a clock, a file or the network, and nothing holds a
secret: there is none in public market data.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09: what is judged), section 3
    (the sources and the route of each stream); research/binance.md BX-DC-06 (a failed read is
    UNKNOWN, never "nothing there"); the Phase 3 design of 2026-10-10 (decisions D7, D17, D18, D23
    and task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

An absent REST answer is a ``RestRead`` with a failure sentence, never ``None`` alone: a checker
that finds no value and no sentence has a bug and reports UNKNOWN. The route probes are built from
``ProbeCell``: one cell per (host, route, kind of stream) of a link, with the frames of that kind
seen on the link. A cell is DENSE when the stream flows several times a second whatever the market
does (the all-symbol streams and the canary of the link; LIVE 2026-10-10), SPARSE when it carries
per-symbol streams that a quiet market can silence for a long time. Silence of a dense cell is a
fault, silence of a sparse cell proves nothing (decision D10, D18).
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

import math as math
from collections.abc import Sequence as Sequence
from dataclasses import dataclass as dataclass
from enum import StrEnum as StrEnum
from typing import Final as Final

from trader.admin.ctl.marketcheck.facts import (
    ALL_LINKS as ALL_LINKS,
)
from trader.admin.ctl.marketcheck.facts import (
    ALWAYS_ON_LINKS as ALWAYS_ON_LINKS,
)
from trader.admin.ctl.marketcheck.facts import (
    DSTREAM as DSTREAM,
)
from trader.admin.ctl.marketcheck.facts import (
    EXPECTED_CELLS as EXPECTED_CELLS,
)
from trader.admin.ctl.marketcheck.facts import (
    FSTREAM as FSTREAM,
)
from trader.admin.ctl.marketcheck.facts import (
    LINK_SEPARATOR as LINK_SEPARATOR,
)
from trader.admin.ctl.marketcheck.facts import (
    MARKET as MARKET,
)
from trader.admin.ctl.marketcheck.facts import (
    PUBLIC as PUBLIC,
)
from trader.admin.ctl.marketcheck.facts import (
    CellKind as CellKind,
)
from trader.admin.ctl.marketcheck.facts import (
    CellSpec as CellSpec,
)
from trader.admin.ctl.marketcheck.facts import (
    ConnectionFacts as ConnectionFacts,
)
from trader.admin.ctl.marketcheck.facts import (
    MarketFacts as MarketFacts,
)
from trader.admin.ctl.marketcheck.facts import (
    ProbeCell as ProbeCell,
)
from trader.admin.ctl.marketcheck.facts import (
    RestRead as RestRead,
)
from trader.admin.ctl.marketcheck.facts import (
    WatchFacts as WatchFacts,
)
from trader.admin.ctl.marketcheck.facts import (
    link_names as link_names,
)
from trader.admin.ctl.marketcheck.facts import (
    link_order_key as link_order_key,
)
from trader.marketdata.health import HubHealth as HubHealth
from trader.marketdata.link import HealthFlag as HealthFlag
from trader.marketdata.link import LinkFailureKind as LinkFailureKind
from trader.marketdata.session import HubDiagnostics as HubDiagnostics
from trader_domain.clock import OffsetEstimate as OffsetEstimate
from trader_domain.contract_family import ContractVenue as ContractVenue
from trader_domain.market_models import BookTopBatch as BookTopBatch
from trader_domain.market_models import Listing as Listing
from trader_domain.market_quality import GlobalVerdict as GlobalVerdict
from trader_domain.market_quality import InputVerdict as InputVerdict
from trader_domain.market_quality import LinkPhase as LinkPhase
from trader_domain.market_quality import SymbolVerdict as SymbolVerdict
from trader_domain.venues import require_binance_segment as require_binance_segment
