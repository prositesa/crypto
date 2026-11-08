"""Actual retained once-open startup refuses an unissued flat financial source.

Healthy original public funding/Clock and fresh GENESIS positive remain OPEN;
this negative never fabricates either upstream fact or a completed risk root.
"""

import asyncio
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.paper import profile
from tests.unit.paper.test_native_flat_pool import flat_policy
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,
    actual_unstarted_public_source,
)
from tests.unit.service.test_paper_runtime import _started
from tests.unit.store.test_native_paper_flat_root import TrapSource
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import SystemClock


def test_actual_retained_once_open_rejects_unissued_source_and_creates_no_gr1(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, _core):
        store.open_paper(
            paper_database_settings(
                Path(settings.bootstrap.paths.data_dir),
                busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        paper = store._paper
        assert paper is not None
        before = paper.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        supplied = TrapSource()

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                bundle = source._bundle
                # Original unbound native clock parts, same actual hardware
                # Clock/transport/shared quotas. No sample or second clock root.
                parts = BinanceNativeClockParts(
                    settings=bundle._settings,
                    transport=bundle._transport,
                    clock=clock,
                    budgets=bundle._budgets,
                )
                runtime = NativePaperRuntime(
                    settings,
                    store,
                    parts.clock_config,
                    financial_policy=flat_policy((profile(),)),
                    financial_source=supplied,
                )
                try:
                    with pytest.raises(
                        RepositoryError, match=r"^PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED$"
                    ):
                        await _started(runtime)
                    assert runtime.repository is None
                    assert runtime._startup_result is None
                    assert runtime._paper is None
                    assert runtime._job.physical_reaped
                    assert store._paper_repository_claimed
                    with pytest.raises(ValueError, match=r"^PAPER_REPOSITORY_ALREADY_CONSTRUCTED$"):
                        # This is deliberately an off-loop genuine public call.
                        await asyncio.to_thread(store.open_paper_repository)
                finally:
                    with pytest.raises(
                        RepositoryError, match=r"^PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED$"
                    ):
                        await runtime.close()

        run_async(scenario())
        assert supplied.calls == 0
        assert paper.call(
            lambda writer: (
                AuditLog(writer, clock).verify(),
                writer.query("SELECT COUNT(*) FROM event_outbox"),
                writer.query("SELECT COUNT(*) FROM paper_order"),
                writer.query("SELECT COUNT(*) FROM paper_fill"),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == (before, [(0,)], [(0,)], [(0,)])
