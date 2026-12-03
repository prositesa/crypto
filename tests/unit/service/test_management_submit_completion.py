"""Genuine same-submit completion survives a later management DATA callback fault.

All entry authority, Risk, native PAPER/OMS and Core results are produced by
original owners. Observers only forward and delay the real completed producer;
the test supplies no report, fill, approval, profile or management horizon.
"""

from __future__ import annotations

import asyncio
from contextlib import ExitStack, asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_management_first_fill_binding as binding_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.sys.service.paper_service import NativePaperService
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.admin.ctl.clock_service import BinanceNativeClockParts
    from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.config.settings import Settings
    from trader.positions.manager import ManagementRecord
    from trader.store.repos.paper_protection import PaperManagementCurrentCut
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.ai_health import AiHealthPort
    from trader_domain.manage_vocab import ManageFacts
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.venues import InstrumentKey

crossing_peer = origin_cases.crossing_peer
__all__ = ["crossing_peer"]


class _OriginalPostSubmissionError(RuntimeError):
    """One observer fails after the real producer's original result exists."""


@asynccontextmanager
async def _original_ai_owner(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[NativePaperService, NativePaperExecution, TradeIntent]]:
    script = origin_cases._ScriptedAgent.original()
    retained: list[tuple[BrainOrderAuthorities, str, origin_cases._ScriptedAgent]] = []
    with ExitStack() as journals, monkeypatch.context() as patch:

        def original_authority_service(
            settings: Settings,
            store: ExecutionStoreRuntime,
            *,
            public_source: BinanceMarketSource,
            public_parts: BinanceNativeClockParts,
            wiring: BinanceMarketWiring,
            keys: tuple[InstrumentKey, ...],
            ai_health: AiHealthPort | None = None,
        ) -> NativePaperService:
            authorities, decision_id, published, _pack = journals.enter_context(
                origin_cases._published_scripted_authorities(
                    directory / "scripted-orders", store.clock, script
                )
            )
            retained.append((authorities, decision_id, published))
            return NativePaperService(
                settings,
                store,
                public_source=public_source,
                public_parts=public_parts,
                wiring=wiring,
                keys=keys,
                ai_health=ai_health,
                authorities=authorities.for_book(RiskBook.PAPER),
            )

        patch.setattr(execution_cases, "NativePaperService", original_authority_service)
        async with execution_cases._owner_case(
            directory / "native", monkeypatch, declared=True, healthy_brain=True
        ) as (service, owner):
            await service.start_execution()
            (authorities, decision_id, published) = retained[0]
            entry = published.intent(authorities, decision_id, created_ns=owner._clock.now_utc_ns())
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            assert (await service.prepare_settings(entry, deadline_ns=deadline)).verdict is (
                SettingsVerdict.READY
            )
            yield service, owner, entry


def test_same_submit_collects_original_tool_result_after_management_callback_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    async def scenario() -> None:
        async with _original_ai_owner(tmp_path, monkeypatch) as (service, owner, entry):
            facts_owner = owner._management_facts
            assert facts_owner is not None
            original_producer = owner._submit_captured_result
            original_facts = facts_owner.observe_current
            first_task: asyncio.Task[object] | None = None
            completed: list[ToolSubmission] = []
            producer_calls: list[TradeIntent] = []
            failure = _OriginalPostSubmissionError("original post-submission DATA callback failed")
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with binding_cases._observe_original_binding(owner) as opened:

                async def produce(intent: TradeIntent, deadline_ns: int) -> ToolSubmission:
                    nonlocal first_task
                    producer_calls.append(intent)
                    result = await original_producer(intent, deadline_ns)
                    if len(producer_calls) == 1:
                        first_task = asyncio.current_task()
                        assert first_task in owner._requests
                        assert result.report.status is ExecStatus.RECORDED
                        assert result.report.client_id is not None
                        assert result.report.order_state is not None
                        completed.append(result)
                        # The real financial producer has returned outside its
                        # FIFO/Exec scope. A genuine public peer now supplies the
                        # first fill while this SAME original submission waits.
                        await origin_cases._cross_actual_entry(owner, crossing_peer)
                        try:
                            await asyncio.wait_for(
                                opened.opened.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                            )
                        except TimeoutError as observed:
                            observed.add_note(f"ORIGINAL_PAPER_REPORT {result.report!r}")
                            origin_cases._raise_actual_retained_native_errors(owner, observed)
                            raise
                    return result

                async def after_full(
                    current: PaperManagementCurrentCut,
                    record: ManagementRecord,
                    *,
                    journal_deadline_ns: int,
                    operation_horizon: ManagementOperationHorizonV1 | None,
                ) -> tuple[ManagementRecord, ManageFacts] | None:
                    result = await original_facts(
                        current,
                        record,
                        journal_deadline_ns=journal_deadline_ns,
                        operation_horizon=operation_horizon,
                    )
                    if first_task is not None and asyncio.current_task() is first_task:
                        assert record == opened.records[0].record
                        raise failure
                    return result

                monkeypatch.setattr(owner, "_submit_captured_result", produce)
                monkeypatch.setattr(facts_owner, "observe_current", after_full)
                with pytest.raises(_OriginalPostSubmissionError) as observed:
                    await service.submit_tool(entry, deadline_ns=deadline)
                assert observed.value is failure
                (original,) = completed
                assert opened.records
                # Public recollection must consume the completed original
                # operation before considering expiry or another financial call.
                collected = await service.submit_tool(entry, deadline_ns=deadline)
                assert collected is original, (original.report, collected.report)
                assert producer_calls == [entry]
                assert collected.report.client_id == original.report.client_id
                assert collected.report.order_state == original.report.order_state

    asyncio.run(scenario())
