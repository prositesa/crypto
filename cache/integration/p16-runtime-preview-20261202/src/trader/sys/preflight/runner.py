"""Runs a preflight against an adapter: read the facts, grade the store, build the report.

Owner document: research/binance.md BX-DC-13 and BX-DC-14; DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01,
    DP-HC05, DP-HC07); RECONCILIATION.md RC-R02 and RC-R04 (where the later phases call it).
Filled in: Phase 2 (AR-P-02); the key model was added in the Phase 2 follow-up of 2026-10-10.

The two entry points are coroutines because the adapter is (AR-E-01). The SQLite grade is passed as
a callable so that this module opens no database: the caller decides what the grade is computed
from (the ``ctl`` composition root uses the release grade of an empty ``Store``).
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Callable
from dataclasses import dataclass

from trader.adapters.base.interface import ExchangeAdapter
from trader.admin.ctl.preflight.runner import (
    PublicRun,
    StatusRun,
    close_quietly,
    grade_or_none,
    run_exchange_status,
    run_public_probe,
)
from trader.store.grade import SqliteGradeRecord
from trader.sys.preflight.facts import ExchangeFacts, PublicFacts, StatusOptions
from trader.sys.preflight.gather import gather_exchange_facts, gather_public_facts
from trader.sys.preflight.model import PreflightReport
from trader.sys.preflight.report import evaluate_exchange_status, evaluate_public_probe
from trader_domain.clock import Clock
from trader_domain.key_model import ExchangeKeyModel

__all__ = [
    "Callable",
    "Clock",
    "ExchangeAdapter",
    "ExchangeFacts",
    "ExchangeKeyModel",
    "PreflightReport",
    "PublicFacts",
    "PublicRun",
    "SqliteGradeRecord",
    "StatusOptions",
    "StatusRun",
    "close_quietly",
    "dataclass",
    "evaluate_exchange_status",
    "evaluate_public_probe",
    "gather_exchange_facts",
    "gather_public_facts",
    "grade_or_none",
    "run_exchange_status",
    "run_public_probe",
]
