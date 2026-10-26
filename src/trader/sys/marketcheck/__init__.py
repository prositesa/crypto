"""Market check: the facts of a running market data hub, the checks on them, the report.

Owner document: MARKET_INTELLIGENCE.md (section 11: MI-Q01 to MI-Q09, what is judged and what it
    means; section 3: the hub and its sources); research/binance.md BX-DC-06 (a failed read is
    UNKNOWN); ARCHITECTURE.md section 6 (``sys/`` holds Sys, Power, preflight).
Filled in: Phase 3 (AR-P-03, the market check of the public market data hub).

Read side only. The package consumes what the hub shows (its view, its health, its diagnostics) and
the few public REST reads it makes itself; it imports neither ``trader.adapters`` nor
``trader.admin``, touches no key and no Vault, and sends nothing but public GET. Layers, in the
style of ``trader.sys.preflight``:

* ``facts``     ``MarketFacts``, ``ConnectionFacts``, ``ProbeCell``, ``RestRead``, ``WatchFacts``;
* ``gather``    the pure assembly of the link facts from the hub's diagnostics;
* ``common``    ``Finding`` and ``conclude``: how findings become one ``CheckResult``;
* ``checks``    ``all_checks``, over the sibling modules ``checks_listing``, ``checks_streams``,
                ``checks_data`` and ``checks_hub`` (pure functions, one per check);
* ``report``    ``evaluate_market_check`` and the notes about what a run cannot prove;
* ``runner``    ``run_market_check`` and ``collect_market_facts`` (start the hub, observe, read).

The report is the ``PreflightReport`` of Phase 2: PASS, WARN, FAIL, UNKNOWN; UNKNOWN is never a
pass and stops the report like FAIL (exit code 3 in the ctl).
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from trader.sys.marketcheck.checks import all_checks as all_checks
from trader.sys.marketcheck.facts import CellKind as CellKind
from trader.sys.marketcheck.facts import ConnectionFacts as ConnectionFacts
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.marketcheck.facts import ProbeCell as ProbeCell
from trader.sys.marketcheck.facts import RestRead as RestRead
from trader.sys.marketcheck.facts import WatchFacts as WatchFacts
from trader.sys.marketcheck.report import evaluate_market_check as evaluate_market_check
from trader.sys.marketcheck.runner import CheckPlan as CheckPlan
from trader.sys.marketcheck.runner import CheckRuntime as CheckRuntime
from trader.sys.marketcheck.runner import collect_market_facts as collect_market_facts
from trader.sys.marketcheck.runner import run_market_check as run_market_check

__all__ = [
    "CellKind",
    "CheckPlan",
    "CheckRuntime",
    "ConnectionFacts",
    "MarketFacts",
    "ProbeCell",
    "RestRead",
    "WatchFacts",
    "all_checks",
    "collect_market_facts",
    "evaluate_market_check",
    "run_market_check",
]
