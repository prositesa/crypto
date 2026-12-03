"""Original nonempty SYSTEM SENT history survives physical SQLite restart.

The original CREATED restart control remains in test_native_paper_system_journal.
This case adds the missing SENT branch using its genuine P4, TX1/TX2 and economic
FULL producers. It grants no S11, LIVE, installed-UID or process-restart credit.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as original
from trader.adapters.paper.venue import PaperVenue
from trader.execution.system import SystemStatus
from trader.risk.native_paper import encode_paper_root
from trader.store.migrate import require_full
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import IntentOrigin

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.repos.paper_risk import PaperRiskEvent
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.paper_ports import PaperSaved

initial_inputs = original.initial_inputs
__all__ = ["initial_inputs"]


@contextmanager
def _observe_original_leverage_calls() -> Iterator[list[int]]:
    """Observe public writes before any native handoff/dedup; replace no method."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    code = PaperVenue.set_leverage.__code__
    calls: list[int] = []

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code:
            calls.append(1)

    monitor.use_tool_id(tool, "p19-system-recovery-no-resend")
    callback = monitor.register_callback(tool, monitor.events.PY_START, entered)
    events = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_START, callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


async def _seed_actual_sent(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> tuple[DispatchRecord, PaperSaved, tuple[tuple[str, PaperRiskEvent], ...]]:
    async with (
        read_cases._active_case(inputs, monkeypatch) as active,
        original._actual_setting_chain(active, inputs, observe_market=True) as actual,
    ):
        source = actual.original
        assert source.intent.origin is IntentOrigin.MANUAL
        key = DispatchKey(source.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)

        async def prepare() -> None:
            deadline = (
                active.case.paper.owner.clock.monotonic_ns()
                + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
            intake = await source.intake.evaluate(
                source.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(source.intent),
            )
            assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
            assert intake.answer.approval is not None, intake.answer.verdict.reason_codes
            intake.answer.approval.verify()
            await actual.coordinator.prepare(source.intent, deadline_ns=deadline)

        with original._pause_actual_setting_full() as (entered, release):
            operation = asyncio.create_task(prepare())
            try:
                if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await operation
                    pytest.fail("actual setting economic FULL was not reached")
                if operation.done():
                    await operation
                    pytest.fail("original setting observer ended before the retained FULL barrier")
                operation.cancel()
                await asyncio.sleep(0)
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await operation
            finally:
                release.set()
                if not operation.done():
                    operation.cancel()
                await asyncio.gather(operation, return_exceptions=True)
        await active.case.financial.quiesce_economic()
        assert actual.records.dispatch_state(key) == "SENT"
        assert actual.records.order(key) is None
        events = await original._original_case_events(active.case)
        assert original._actual_setting_phases(events) == ("TX1", "TX2")
        assert any(event.operation == "ECONOMIC" for _, event in events)
        record = actual.records.record(key)
        assert record is not None
        assert record.key.purpose is DispatchPurpose.SETTING_LEVERAGE
        saved = await asyncio.to_thread(active.case.paper.latest, record.scope)
        assert saved is not None
        assert saved.transition.operation == "LEVERAGE"
        await active.case.paper.owner.run(require_full)
        assert not active.case.owner._works
        assert not active.case.paper._native_commits
        return record, saved, events


async def _recover_actual_sent(
    inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    record: DispatchRecord,
    saved: PaperSaved,
    events: tuple[tuple[str, PaperRiskEvent], ...],
) -> None:
    async with (
        original._reopen_actual_economic_case(inputs, monkeypatch, expected_saved=saved) as case,
        original._original_recovery_graph(case) as (records, engine),
    ):
        with _observe_original_leverage_calls() as calls:
            assert await original._original_case_events(case) == events
            assert records.record(record.key) == record
            assert records.dispatch_state(record.key) == "SENT"
            before = encode_paper_root(case.owner._capture_root())
            machine = case.owner.machine_snapshot()
            await case.paper.owner.run(require_full)
            reports = await engine.resume_system()
            assert len(reports) == 1
            assert reports[0].key == record.key
            assert reports[0].status is SystemStatus.UNKNOWN_OUTCOME
            assert reports[0].client_id == record.client_id
            assert records.record(record.key) == record
            assert records.dispatch_state(record.key) == "SENT"
            assert records.order(record.key) is None
            assert calls == []
            assert engine._submitted is False
            assert case.owner.machine_snapshot() == machine
            assert encode_paper_root(case.owner._capture_root()) == before
            assert await original._original_case_events(case) == events
            assert (await case.paper.native_flat_history()).latest == (saved,)
            assert not case.owner._works
            assert not case.paper._native_commits


def test_sent_system_reopens_original_sqlite_and_reports_unknown_without_resend(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, saved, events = asyncio.run(_seed_actual_sent(initial_inputs, monkeypatch))
    directory = Path(initial_inputs[2].bootstrap.paths.data_dir)
    files = tuple(directory / name for name in ("core.db", "paper.db"))
    identities = tuple((path.stat().st_dev, path.stat().st_ino) for path in files)
    with original._same_actual_sqlite_store(initial_inputs) as restored:
        assert tuple((path.stat().st_dev, path.stat().st_ino) for path in files) == identities
        asyncio.run(_recover_actual_sent(restored, monkeypatch, record, saved, events))
