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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

import math as math
from collections.abc import Awaitable as Awaitable
from collections.abc import Callable as Callable
from collections.abc import Mapping as Mapping
from dataclasses import dataclass as dataclass
from types import MappingProxyType as MappingProxyType
from typing import Any as Any
from typing import Final as Final
from typing import Protocol as Protocol

from trader.admin.ctl.marketcheck.runner import (
    _LIMITING as _LIMITING,
)
from trader.admin.ctl.marketcheck.runner import (
    _NOT_ATTEMPTED as _NOT_ATTEMPTED,
)
from trader.admin.ctl.marketcheck.runner import (
    _OPTIONAL_ROLES as _OPTIONAL_ROLES,
)
from trader.admin.ctl.marketcheck.runner import (
    _ROLE_FAMILY as _ROLE_FAMILY,
)
from trader.admin.ctl.marketcheck.runner import (
    LISTING_POLL_NS as LISTING_POLL_NS,
)
from trader.admin.ctl.marketcheck.runner import (
    MAX_FAILURE_CHARS as MAX_FAILURE_CHARS,
)
from trader.admin.ctl.marketcheck.runner import (
    MAX_REQUESTED_SYMBOLS as MAX_REQUESTED_SYMBOLS,
)
from trader.admin.ctl.marketcheck.runner import (
    MAX_WINDOW_S as MAX_WINDOW_S,
)
from trader.admin.ctl.marketcheck.runner import (
    READY_WAIT_S as READY_WAIT_S,
)
from trader.admin.ctl.marketcheck.runner import (
    VENUES as VENUES,
)
from trader.admin.ctl.marketcheck.runner import (
    CheckPlan as CheckPlan,
)
from trader.admin.ctl.marketcheck.runner import (
    CheckRuntime as CheckRuntime,
)
from trader.admin.ctl.marketcheck.runner import (
    CrossCheckReads as CrossCheckReads,
)
from trader.admin.ctl.marketcheck.runner import (
    HubObservation as HubObservation,
)
from trader.admin.ctl.marketcheck.runner import (
    Observation as Observation,
)
from trader.admin.ctl.marketcheck.runner import (
    RestReader as RestReader,
)
from trader.admin.ctl.marketcheck.runner import (
    _failure_text as _failure_text,
)
from trader.admin.ctl.marketcheck.runner import (
    _family_of as _family_of,
)
from trader.admin.ctl.marketcheck.runner import (
    _roles_text as _roles_text,
)
from trader.admin.ctl.marketcheck.runner import (
    _wait_for_listings as _wait_for_listings,
)
from trader.admin.ctl.marketcheck.runner import (
    _window_ns as _window_ns,
)
from trader.admin.ctl.marketcheck.runner import (
    apply_watch as apply_watch,
)
from trader.admin.ctl.marketcheck.runner import (
    assemble_facts as assemble_facts,
)
from trader.admin.ctl.marketcheck.runner import (
    collect_market_facts as collect_market_facts,
)
from trader.admin.ctl.marketcheck.runner import (
    observe_hub as observe_hub,
)
from trader.admin.ctl.marketcheck.runner import (
    read_cross_check as read_cross_check,
)
from trader.admin.ctl.marketcheck.runner import (
    restore_watch as restore_watch,
)
from trader.admin.ctl.marketcheck.runner import (
    run_market_check as run_market_check,
)
from trader.admin.ctl.marketcheck.runner import (
    unread_cross_check as unread_cross_check,
)
from trader.marketdata.session import MarketHub as MarketHub
from trader.marketdata.universe import ReferenceRole as ReferenceRole
from trader.sys.marketcheck.common import ascii_text as ascii_text
from trader.sys.marketcheck.common import clip as clip
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.marketcheck.facts import RestRead as RestRead
from trader.sys.marketcheck.facts import WatchFacts as WatchFacts
from trader.sys.marketcheck.gather import LinkSnapshot as LinkSnapshot
from trader.sys.marketcheck.gather import all_connection_facts as all_connection_facts
from trader.sys.marketcheck.gather import connection_verdicts as connection_verdicts
from trader.sys.marketcheck.gather import snapshot_links as snapshot_links
from trader.sys.marketcheck.report import evaluate_market_check as evaluate_market_check
from trader.sys.preflight.model import PreflightReport as PreflightReport
from trader_domain.clock import NS_PER_S as NS_PER_S
from trader_domain.clock import Clock as Clock
from trader_domain.contract_family import ContractFamily as ContractFamily
from trader_domain.contract_family import ContractVenue as ContractVenue
from trader_domain.market_models import BookTopBatch as BookTopBatch
from trader_domain.market_ports import MarketRest as MarketRest
from trader_domain.market_ports import MarketRestError as MarketRestError
from trader_domain.market_ports import MarketRestFault as MarketRestFault
from trader_domain.market_ports import Waiter as Waiter
from trader_domain.market_quality import QualityPolicy as QualityPolicy
