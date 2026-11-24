"""Runs a preflight against an adapter: read the facts, grade the store, build the report.

Owner document: research/binance.md BX-DC-13 and BX-DC-14; DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01,
    DP-HC05, DP-HC07); RECONCILIATION.md RC-R02 and RC-R04 (where the later phases call it).
Filled in: Phase 2 (AR-P-02); the key model was added in the Phase 2 follow-up of 2026-10-10.

The two entry points are coroutines because the adapter is (AR-E-01). The SQLite grade is passed as
a callable so that this module opens no database: the caller decides what the grade is computed
from (the ``ctl`` composition root uses the release grade of an empty ``Store``).
"""

from collections.abc import Callable
from dataclasses import dataclass

from trader.adapters.base.interface import ExchangeAdapter
from trader.admin.ctl.preflight.facts import ExchangeFacts, PublicFacts, StatusOptions
from trader.admin.ctl.preflight.gather import gather_exchange_facts, gather_public_facts
from trader.admin.ctl.preflight.model import PreflightReport
from trader.admin.ctl.preflight.report import evaluate_exchange_status, evaluate_public_probe
from trader.store.grade import SqliteGradeRecord
from trader_domain.clock import Clock
from trader_domain.key_model import ExchangeKeyModel


@dataclass(frozen=True, slots=True)
class StatusRun:
    """The facts, the SQLite grade, the key model and the report of one authenticated status run."""

    facts: ExchangeFacts
    sqlite: SqliteGradeRecord | None
    report: PreflightReport
    key_model: ExchangeKeyModel


@dataclass(frozen=True, slots=True)
class PublicRun:
    """The facts and the report of one keyless run."""

    facts: PublicFacts
    report: PreflightReport


def grade_or_none(
    sqlite_grade: Callable[[], SqliteGradeRecord],
) -> tuple[SqliteGradeRecord | None, str | None]:
    """Compute the grade; on any failure return no grade and the exception type name only."""
    try:
        return sqlite_grade(), None
    except Exception as error:  # noqa: BLE001
        # The grade is one check among many; whatever went wrong must not stop the report. The
        # type name is shown, the text is not (it could carry a path).
        return None, f"the grade could not be computed ({type(error).__name__})"


async def close_quietly(adapter: ExchangeAdapter) -> str | None:
    """Close ``adapter``; return the exception type name if that failed, else None.

    A failed close never replaces the report. The text of the exception is dropped: it could
    carry a URL or a path.
    """
    try:
        await adapter.close()
    except Exception as error:  # noqa: BLE001
        return type(error).__name__
    return None


async def run_exchange_status(
    adapter: ExchangeAdapter,
    clock: Clock,
    options: StatusOptions,
    sqlite_grade: Callable[[], SqliteGradeRecord],
    key_model: ExchangeKeyModel,
) -> StatusRun:
    """Connect ``adapter``, read everything the status needs, close it, build the report.

    ``key_model`` is the key model in force (configuration key ``sec.exchange_key.model``); it
    decides how the permission flags are judged and has no default here.
    """
    try:
        facts = await gather_exchange_facts(adapter, options)
    finally:
        await close_quietly(adapter)
    record, failure = grade_or_none(sqlite_grade)
    report = evaluate_exchange_status(
        facts, options, record, failure, clock.now_utc_ns(), key_model
    )
    return StatusRun(facts=facts, sqlite=record, report=report, key_model=key_model)


async def run_public_probe(adapter: ExchangeAdapter, clock: Clock) -> PublicRun:
    """Connect ``adapter``, read server time, clock offset and exchange info, close it (no key)."""
    try:
        facts = await gather_public_facts(adapter)
    finally:
        await close_quietly(adapter)
    return PublicRun(facts=facts, report=evaluate_public_probe(facts, clock.now_utc_ns()))
