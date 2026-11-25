"""Runs the market check: start the hub, watch, observe, read, judge.

"What does ``market check`` do, in order, and who stops what it started?" ``collect_market_facts``
takes a runtime (the hub and the REST port the composition root built, the clock, the waiter and
the quality policy), starts the hub when nobody has (and stops it afterwards only then: a hub
owned by an application supervisor is never stopped here), takes over the watch set when the plan
names symbols or families, waits for the hub to be ready, takes a snapshot of the link counters,
reads for itself the all-symbol ``bookTicker`` of both hosts and the exchange time (the cross-check
of the listing), lets the observation window run, and assembles the ``MarketFacts``.
``run_market_check`` judges them (``evaluate_market_check``). The exit code of the report is the
business of the caller (``exit_code_for`` in the ctl, which this package must not import).
``observe_hub`` is the same start-up as an asynchronous context manager (start, watch set, wait
until ready, stop when it started the hub) for the commands that run the window themselves
(``market watch`` prints every few seconds, ``market book`` and ``market candles`` read more than
the check does); ``read_cross_check`` makes the three reads of the check and
``Observation.facts`` turns the hub's state into the facts at any moment of the window.

Owner document: MARKET_INTELLIGENCE.md section 3 (the hub and its view) and section 11; the user's
    amendment of 2026-10-10 (the hub is a long-lived component owned by a supervisor, the market
    commands are diagnostic clients: A1, A2); research/binance.md BX-RL-03 (stop on 429 and 418);
    the Phase 3 design of 2026-10-10 (task T15, rule G7: public GET only, at most 60 requests a
    minute).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

What the check itself asks the exchange (public GET, no key): ``GET /fapi/v1/time`` once and the
all-symbol ``bookTicker`` of both hosts once each (weight 1 + 5 + 5); the rest is the hub's own
traffic. A 429 or a 418 on any of them stops every further read of the check and is reported as the
failure of that read (the checks then say UNKNOWN, never PASS). The check sends nothing signed,
opens no private stream, and never touches the Vault.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Protocol

from trader.admin.ctl.marketcheck.runner import (
    _LIMITING as __LIMITING,
)
from trader.admin.ctl.marketcheck.runner import (
    _NOT_ATTEMPTED as __NOT_ATTEMPTED,
)
from trader.admin.ctl.marketcheck.runner import (
    _OPTIONAL_ROLES as __OPTIONAL_ROLES,
)
from trader.admin.ctl.marketcheck.runner import (
    _ROLE_FAMILY as __ROLE_FAMILY,
)
from trader.admin.ctl.marketcheck.runner import (
    LISTING_POLL_NS,
    MAX_FAILURE_CHARS,
    MAX_REQUESTED_SYMBOLS,
    MAX_WINDOW_S,
    READY_WAIT_S,
    VENUES,
    CheckPlan,
    CheckRuntime,
    CrossCheckReads,
    HubObservation,
    Observation,
    RestReader,
    apply_watch,
    assemble_facts,
    collect_market_facts,
    observe_hub,
    read_cross_check,
    restore_watch,
    run_market_check,
    unread_cross_check,
)
from trader.admin.ctl.marketcheck.runner import (
    _failure_text as __failure_text,
)
from trader.admin.ctl.marketcheck.runner import (
    _family_of as __family_of,
)
from trader.admin.ctl.marketcheck.runner import (
    _roles_text as __roles_text,
)
from trader.admin.ctl.marketcheck.runner import (
    _wait_for_listings as __wait_for_listings,
)
from trader.admin.ctl.marketcheck.runner import (
    _window_ns as __window_ns,
)
from trader.marketdata.session import MarketHub
from trader.marketdata.universe import ReferenceRole
from trader.sys.marketcheck.common import ascii_text, clip
from trader.sys.marketcheck.facts import MarketFacts, RestRead, WatchFacts
from trader.sys.marketcheck.gather import (
    LinkSnapshot,
    all_connection_facts,
    connection_verdicts,
    snapshot_links,
)
from trader.sys.marketcheck.report import evaluate_market_check
from trader.sys.preflight.model import PreflightReport
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import BookTopBatch
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault, Waiter
from trader_domain.market_quality import QualityPolicy

_LIMITING = __LIMITING

_NOT_ATTEMPTED = __NOT_ATTEMPTED

_OPTIONAL_ROLES = __OPTIONAL_ROLES

_ROLE_FAMILY = __ROLE_FAMILY

_window_ns = __window_ns

_failure_text = __failure_text

_family_of = __family_of

_roles_text = __roles_text

_wait_for_listings = __wait_for_listings

__all__ = [
    "LISTING_POLL_NS",
    "MAX_FAILURE_CHARS",
    "MAX_REQUESTED_SYMBOLS",
    "MAX_WINDOW_S",
    "NS_PER_S",
    "READY_WAIT_S",
    "VENUES",
    "Any",
    "Awaitable",
    "BookTopBatch",
    "Callable",
    "CheckPlan",
    "CheckRuntime",
    "Clock",
    "ContractFamily",
    "ContractVenue",
    "CrossCheckReads",
    "Final",
    "HubObservation",
    "LinkSnapshot",
    "Mapping",
    "MappingProxyType",
    "MarketFacts",
    "MarketHub",
    "MarketRest",
    "MarketRestError",
    "MarketRestFault",
    "Observation",
    "PreflightReport",
    "Protocol",
    "QualityPolicy",
    "ReferenceRole",
    "RestRead",
    "RestReader",
    "Waiter",
    "WatchFacts",
    "all_connection_facts",
    "apply_watch",
    "ascii_text",
    "assemble_facts",
    "clip",
    "collect_market_facts",
    "connection_verdicts",
    "dataclass",
    "evaluate_market_check",
    "math",
    "observe_hub",
    "read_cross_check",
    "restore_watch",
    "run_market_check",
    "snapshot_links",
    "unread_cross_check",
]
