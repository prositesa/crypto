"""Persisted journal/report rows do not set the PAPER local processing budget."""

from __future__ import annotations

import asyncio
import sys
import threading
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row as configuration_row
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_runtime import (
    _existing_financial_store,
    _physical_reaped,
    _started,
)
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import build_settings
from trader.risk.paper_prepared import _runtime_capture
from trader.store.repos.paper import PaperRepository
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path
    from types import CodeType


def test_saved_journal_500_and_report_8000_keep_read_after_raw_journal_window(  # noqa: PLR0915 -- One genuine saved-row READ, Writer and physical-retirement lifecycle.
    tmp_path: Path,
) -> None:
    journal = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (configuration_row(journal, "500"), configuration_row(EXEC_REPORT_WAIT_MS, "8000"))
    settings = build_settings(settings_at(tmp_path / "settings").bootstrap, rows)
    assert settings.version_of(journal) == 1
    assert settings.version_of(EXEC_REPORT_WAIT_MS) == 1
    assert settings.get(journal) == 500
    assert settings.get(EXEC_REPORT_WAIT_MS) == 8_000
    monitor = sys.monitoring
    prior_tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(prior_tools) if owner is None)
    original = vars(PaperRepository)["_capture_native_work"]
    release = threading.Event()
    notifications: list[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = []

    def started(code: CodeType, _offset: int) -> None:
        if code is original.__code__:
            loop, entered = notifications[0]
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "READ not released"

    with _existing_financial_store(settings, configuration_rows=rows) as (
        store,
        configured_clock,
        policy,
        source,
    ):

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings,
                store,
                configured_clock,
                financial_policy=policy,
                financial_source=source,
            )
            operation = None
            try:
                repository = await _started(runtime)
                assert _runtime_capture(repository)[4] == 500
                snapshot = repository.read(RiskBook.PAPER)
                assert snapshot is not None
                root = repository._capture_root()
                entered = asyncio.Event()
                notifications.append((asyncio.get_running_loop(), entered))
                monitor.set_local_events(tool, original.__code__, monitor.events.PY_START)
                deadline = configured_clock.clock.monotonic_ns() + (
                    FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                )
                operation = asyncio.create_task(
                    repository.capture_source_async(snapshot.stamp, deadline_ns=deadline)
                )
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await entered.wait()
                    # Deliberate deadline subject: pass the old raw500ms timer while
                    # the original READ is held, without releasing its physical Writer.
                    await asyncio.sleep(0.6)
                    assert not operation.done()
                    assert runtime._job.pending
                    assert not _physical_reaped(runtime)
                    assert len(repository._works) == 1
                    release.set()
                    saved = await operation
                assert saved.reservation_ledger == snapshot.ledger
                assert repository._capture_root() is root
                assert not repository._works
                assert _runtime_capture(repository)[4] == 500
                assert settings.get(EXEC_REPORT_WAIT_MS) == 8_000
            finally:
                release.set()
                monitor.set_local_events(tool, original.__code__, 0)
                primary = sys.exception()
                retirement_failures: list[BaseException] = []
                if operation is not None:
                    if not operation.done():
                        operation.cancel()
                    observed = await asyncio.gather(operation, return_exceptions=True)
                    retirement_failures.extend(
                        result
                        for result in observed
                        if isinstance(result, BaseException)
                        and not isinstance(result, asyncio.CancelledError)
                        and result is not primary
                    )
                try:
                    await runtime.close()
                except BaseException as failure:  # noqa: BLE001 -- Preserve primary and every real retirement failure.
                    if failure is not primary and all(
                        failure is not previous for previous in retirement_failures
                    ):
                        retirement_failures.append(failure)
                if retirement_failures:
                    if primary is not None:
                        retirement_failures.insert(0, primary)
                    raise BaseExceptionGroup(
                        "Saved processing READ or physical retirement failed", retirement_failures
                    ) from None
            assert _physical_reaped(runtime)

        monitor.use_tool_id(tool, "saved-paper-processing-window")
        try:
            assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
            asyncio.run(scenario())
        finally:
            release.set()
            monitor.set_local_events(tool, original.__code__, 0)
            monitor.register_callback(tool, monitor.events.PY_START, None)
            monitor.free_tool_id(tool)
    assert tuple(monitor.get_tool(index) for index in range(6)) == prior_tools
