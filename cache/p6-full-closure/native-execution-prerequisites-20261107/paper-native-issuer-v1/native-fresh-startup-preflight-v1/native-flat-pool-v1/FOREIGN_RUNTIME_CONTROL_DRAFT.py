"""Ignored TESTONLY draft, UNRUN; integrate after genuine first GR1 passes.

Call only from a genuine healthy fixture with Source1/Runtime1/Store1 still alive.
No object/clock/source authority is made here. This is not a collected test yet.
"""

import asyncio
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_paper_runtime import _started
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import SystemClock


async def foreign_runtime_cannot_retire_healthy_source(
    directory: Path,
    clock: SystemClock,
    market: BinanceMarketSource,
    source: NativePaperFinancialSource,
    original: NativePaperRuntime,
) -> None:
    """A refused genuine foreign Runtime cannot close another Runtime's Source."""
    assert type(clock) is SystemClock
    policy = source.policy
    source.require_policy(policy)
    assert type(original._paper) is PaperRepository
    before = await original._paper.native_flat_history()
    assert len(before.latest) == 1
    original_owner = original.require_started_repository()
    with actual_core(directory, clock) as (settings, store, _core):
        await asyncio.to_thread(
            store.open_paper,
            paper_database_settings(
                Path(settings.bootstrap.paths.data_dir),
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ),
        )
        writer = store._paper
        assert writer is not None

        def census() -> object:
            return writer.call(
                lambda actual: (
                    AuditLog(actual, clock).verify(),
                    actual.query("SELECT * FROM event_outbox ORDER BY seq"),
                    actual.query("SELECT * FROM paper_order"),
                    actual.query("SELECT * FROM paper_fill"),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )

        foreign_before = await asyncio.to_thread(census)
        assert isinstance(foreign_before, tuple)
        assert foreign_before[1:] == ([], [], [])
        bundle = market._bundle
        parts = BinanceNativeClockParts(
            settings=bundle._settings,
            transport=bundle._transport,
            clock=clock,
            budgets=bundle._budgets,
        )
        refused = NativePaperRuntime(
            settings,
            store,
            parts.clock_config,
            financial_policy=policy,
            financial_source=source,
        )
        try:
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_FINANCIAL_ACTUAL_OPEN_REQUIRED$",
            ):
                await _started(refused)
        finally:
            with pytest.raises(
                NativePaperFinancialUnavailableError,
                match=r"^PAPER_FINANCIAL_ACTUAL_OPEN_REQUIRED$",
            ):
                await refused.close()
        assert refused._job.physical_reaped
        assert not writer.closed
        assert await asyncio.to_thread(census) == foreign_before
        # This actual public original property/method must remain usable. No
        # private Source origin, bound list or live/capability flag is donated.
        assert source.policy is policy
        source.require_policy(policy)
        assert original.require_started_repository() is original_owner
        after = await original._paper.native_flat_history()
        assert after.latest == before.latest
        assert after.financial == before.financial
        assert after.risk == before.risk
