"""The market check report: the checks, and what this run cannot prove.

"How does a list of checks become the report the person reads?" ``evaluate_market_check`` is pure:
it takes the facts of one run and returns a ``PreflightReport`` (the model of Phase 2: a report
passes only if every check is PASS or WARN, UNKNOWN stops it like FAIL, the exit code is the one of
``exit_code_for``). Beside the checks it lists, as ``NotVerified`` notes that never change the
verdict, what no check of a short run can settle.

Owner document: MARKET_INTELLIGENCE.md section 11 and 13 (what is judged, what the built program
    probes); DEPLOYMENT_DESKTOP.md 8.3 (DP-HC07: every failure prints the check name, the measured
    value and the fix); the Phase 3 design of 2026-10-10 (decisions D6, D18 and task T15; the
    weekend caveat of section 2).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The weekend caveat. Every rate and threshold of the Phase 3 design was measured on a quiet Saturday
(2026-10-10): crypto flow is low and every US, HK, KR and CN equity, commodity and FX session
reports NO_TRADING. When the exchange day of the run is a Saturday or a Sunday (UTC) the report says
so, as a note: "rates and TradFi sessions are weekend values". The exchange day is that of the
exchange time the run read, or of the host clock when that read failed.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from typing import Final

from trader.admin.ctl.marketcheck.report import (
    _DAY_NAMES as __DAY_NAMES,
)
from trader.admin.ctl.marketcheck.report import (
    NV_DEEP_BOOK,
    NV_WEEKEND,
    NV_WINDOW,
    SATURDAY,
    SUBJECT_MARKET,
    SUNDAY,
    WEEKEND_DAYS,
    evaluate_market_check,
    exchange_weekday,
    not_verified_items,
    weekend_note,
)
from trader.sys.marketcheck.checks import all_checks
from trader.sys.marketcheck.facts import MarketFacts
from trader.sys.preflight.model import NotVerified, PreflightReport
from trader_domain.clock import NS_PER_MS, utc_datetime_from_ns

_DAY_NAMES = __DAY_NAMES

__all__ = [
    "NS_PER_MS",
    "NV_DEEP_BOOK",
    "NV_WEEKEND",
    "NV_WINDOW",
    "SATURDAY",
    "SUBJECT_MARKET",
    "SUNDAY",
    "WEEKEND_DAYS",
    "Final",
    "MarketFacts",
    "NotVerified",
    "PreflightReport",
    "all_checks",
    "evaluate_market_check",
    "exchange_weekday",
    "not_verified_items",
    "utc_datetime_from_ns",
    "weekend_note",
]
