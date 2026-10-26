"""Runs a preflight against an adapter: read the facts, grade the store, build the report.

Owner document: research/binance.md BX-DC-13 and BX-DC-14; DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01,
    DP-HC05, DP-HC07); RECONCILIATION.md RC-R02 and RC-R04 (where the later phases call it).
Filled in: Phase 2 (AR-P-02); the key model was added in the Phase 2 follow-up of 2026-10-10.

The two entry points are coroutines because the adapter is (AR-E-01). The SQLite grade is passed as
a callable so that this module opens no database: the caller decides what the grade is computed
from (the ``ctl`` composition root uses the release grade of an empty ``Store``).
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Callable as Callable
from dataclasses import dataclass as dataclass

from trader.adapters.base.interface import ExchangeAdapter as ExchangeAdapter
from trader.admin.ctl.preflight.runner import (
    PublicRun as PublicRun,
)
from trader.admin.ctl.preflight.runner import (
    StatusRun as StatusRun,
)
from trader.admin.ctl.preflight.runner import (
    close_quietly as close_quietly,
)
from trader.admin.ctl.preflight.runner import (
    grade_or_none as grade_or_none,
)
from trader.admin.ctl.preflight.runner import (
    run_exchange_status as run_exchange_status,
)
from trader.admin.ctl.preflight.runner import (
    run_public_probe as run_public_probe,
)
from trader.store.grade import SqliteGradeRecord as SqliteGradeRecord
from trader.sys.preflight.facts import ExchangeFacts as ExchangeFacts
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import StatusOptions as StatusOptions
from trader.sys.preflight.gather import gather_exchange_facts as gather_exchange_facts
from trader.sys.preflight.gather import gather_public_facts as gather_public_facts
from trader.sys.preflight.model import PreflightReport as PreflightReport
from trader.sys.preflight.report import evaluate_exchange_status as evaluate_exchange_status
from trader.sys.preflight.report import evaluate_public_probe as evaluate_public_probe
from trader_domain.clock import Clock as Clock
from trader_domain.key_model import ExchangeKeyModel as ExchangeKeyModel
