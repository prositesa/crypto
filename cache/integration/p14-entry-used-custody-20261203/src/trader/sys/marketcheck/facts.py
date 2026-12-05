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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader.admin.ctl.marketcheck.facts import (
    ALL_LINKS,
    ALWAYS_ON_LINKS,
    DSTREAM,
    EXPECTED_CELLS,
    FSTREAM,
    LINK_SEPARATOR,
    MARKET,
    PUBLIC,
    CellKind,
    CellSpec,
    ConnectionFacts,
    MarketFacts,
    ProbeCell,
    RestRead,
    WatchFacts,
    link_names,
    link_order_key,
)
from trader.marketdata.health import HubHealth
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.marketdata.session import HubDiagnostics
from trader_domain.clock import OffsetEstimate
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTopBatch, Listing
from trader_domain.market_quality import GlobalVerdict, InputVerdict, LinkPhase, SymbolVerdict
from trader_domain.venues import require_binance_segment

__all__ = [
    "ALL_LINKS",
    "ALWAYS_ON_LINKS",
    "DSTREAM",
    "EXPECTED_CELLS",
    "FSTREAM",
    "LINK_SEPARATOR",
    "MARKET",
    "PUBLIC",
    "BookTopBatch",
    "CellKind",
    "CellSpec",
    "ConnectionFacts",
    "ContractVenue",
    "Final",
    "GlobalVerdict",
    "HealthFlag",
    "HubDiagnostics",
    "HubHealth",
    "InputVerdict",
    "LinkFailureKind",
    "LinkPhase",
    "Listing",
    "MarketFacts",
    "OffsetEstimate",
    "ProbeCell",
    "RestRead",
    "Sequence",
    "StrEnum",
    "SymbolVerdict",
    "WatchFacts",
    "dataclass",
    "link_names",
    "link_order_key",
    "math",
    "require_binance_segment",
]
