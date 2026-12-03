"""One actual saved AI/PAPER fill supplies normal management DATA.

The existing native fixture drives its original scripted provider/loopback peer,
Risk, PRIMARY, fill, protection and Core manager. This new control forwards every
producer. It grants no H, Risk verdict, financial effect or native phase credit.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_management_first_fill_recovery as managed_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.store.repos.paper_risk import PaperRiskRepository
from trader.sys.service.brain_market import HubFacts
from trader.sys.service.management_entry import observe_management_current_cut
from trader.sys.service.management_facts import NativePaperManagementFacts
from trader_domain.brain_targets import TARGET_HISTORY_HOURS
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.manage_vocab import Truth
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_intent import TimeInForce
from trader_domain.risk_sizing import round_trip_cost_fraction

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.marketdata.session import MarketHub
    from trader.positions.manager import ManagementEvent, ManagementRecord
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import PaperManagementCurrentCut
    from trader_domain.manage_vocab import ManageFacts
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import NativePaperSourceV2

crossing_peer = origin_cases.crossing_peer
__all__ = ["crossing_peer"]


def _assert_original_native_values(
    current: PaperManagementCurrentCut, record: ManagementRecord, facts: ManageFacts, hub: MarketHub
) -> None:
    (engine,) = (
        row
        for row in current.saved.transition.state.engines
        if row.profile.key == record.trade.entry.instrument_key
    )
    assert engine.frame is not None
    assert facts.mark == engine.frame.mark_price
    assert facts.now_ns >= engine.frame.utc_ns
    assert not HubFacts(hub).closed_candles(
        record.trade.entry.symbol,
        Timeframe.H1,
        TARGET_HISTORY_HOURS + 1,
        engine.frame.utc_ns // NS_PER_MS,
    )
    assert facts.atr is None
    position = next(
        row
        for account in native_paper_projection(current.source).accounts
        for row in account.positions
        if row.trade_ref == record.trade.trade_ref
    )
    assert position.quantity == record.state.quantity
    if position.liquidation_price is None:
        assert facts.liquidation is None
    else:
        assert facts.liquidation is not None
        assert facts.liquidation.price == position.liquidation_price
    expected_entry_fee = (
        engine.profile.maker_fee
        if record.trade.entry.time_in_force is TimeInForce.GTX
        else engine.profile.taker_fee
    )
    assert facts.cost_rt == round_trip_cost_fraction(
        entry_fee_rate=expected_entry_fee, exit_fee_rate=engine.profile.taker_fee
    )


def _forward_automatic_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[list[tuple[NativePaperManagementFacts, ManagementRecord]], asyncio.Event]:
    original_observe = NativePaperManagementFacts.observe_current
    automated: list[tuple[NativePaperManagementFacts, ManagementRecord]] = []
    automatic = asyncio.Event()

    async def observe_factory(
        self: NativePaperManagementFacts,
        current: PaperManagementCurrentCut,
        record: ManagementRecord,
        *,
        journal_deadline_ns: int,
        operation_horizon: ManagementOperationHorizonV1 | None,
    ) -> tuple[ManagementRecord, ManageFacts] | None:
        assert operation_horizon is None
        result = await original_observe(
            self,
            current,
            record,
            journal_deadline_ns=journal_deadline_ns,
            operation_horizon=operation_horizon,
        )
        automated.append((self, record))
        automatic.set()
        return result

    monkeypatch.setattr(NativePaperManagementFacts, "observe_current", observe_factory)
    return automated, automatic


def test_original_cut_supplies_real_facts_without_a_second_read_or_response_horizon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    async def scenario() -> None:
        automated, automatic = _forward_automatic_facts(monkeypatch)
        async with managed_cases._actual_managed(tmp_path, monkeypatch, crossing_peer) as managed:
            await asyncio.wait_for(automatic.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            execution, runtime = managed.owner, managed.runtime
            source = execution._financial
            original_read = source.management_current_cut
            original_projection = PaperRiskRepository.capture_source
            reads: list[str] = []
            projections: list[NativePaperSourceV2] = []
            caller = asyncio.current_task()

            async def observe_read(
                trade_ref: str, *, deadline_ns: int
            ) -> PaperManagementCurrentCut | None:
                if asyncio.current_task() is caller:
                    reads.append(trade_ref)
                return await original_read(trade_ref, deadline_ns=deadline_ns)

            def observe_projection(
                self: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
            ) -> NativePaperSourceV2:
                result = original_projection(self, writer, cut)
                projections.append(result)
                return result

            monkeypatch.setattr(source, "management_current_cut", observe_read)
            monkeypatch.setattr(PaperRiskRepository, "capture_source", observe_projection)
            deadline = execution._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            record = await runtime.snapshot_async(
                managed.opened.trade.trade_ref, journal_deadline_ns=deadline
            )
            current = await source.management_current_cut(
                record.trade.trade_ref, deadline_ns=deadline
            )
            assert current is not None
            assert any(current.source is result for result in projections)
            producer = execution._management_facts
            assert producer is not None
            assert any(owner is producer and row == managed.opened for owner, row in automated)
            original_handle = runtime.handle
            handles: list[ManagementEvent] = []

            async def observe_handle(
                event: ManagementEvent,
                *,
                journal_deadline_ns: int,
                operation_horizon: ManagementOperationHorizonV1 | None = None,
            ) -> ManagementRecord:
                handles.append(event)
                return await original_handle(
                    event,
                    journal_deadline_ns=journal_deadline_ns,
                    operation_horizon=operation_horizon,
                )

            # Forward the original method only; no result or financial authority
            # is supplied by the observer.
            monkeypatch.setattr(runtime, "handle", observe_handle)
            result = await producer.observe_current(
                current, record, journal_deadline_ns=deadline, operation_horizon=None
            )
            assert result is not None
            returned, facts = result
            assert returned is record
            assert reads == [record.trade.trade_ref]
            assert not handles
            assert producer.normal_response_duration_authority == "MISSING"
            assert facts.btc_shock_down is None
            assert facts.cluster_longs is None
            assert facts.cluster_cap_drift is None
            assert facts.invalidation[0].truth is Truth.UNKNOWN
            assert facts.funding is None  # Following settlement time was not supplied.
            _assert_original_native_values(current, record, facts, execution._hub)
            assert record.trade.profile == managed.opened.trade.profile
            assert record.trade.fill_ns == managed.opened.trade.fill_ns
            monkeypatch.setattr(runtime, "handle", original_handle)

    asyncio.run(scenario())


class _AfterCoreFullError(RuntimeError):
    """One DATA callback fails after the original durable management result."""


@pytest.mark.parametrize("cancel", [False, True], ids=["visible-error", "cancelled-observer"])
def test_callback_failure_preserves_original_full_and_redelivers_without_another_effect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
    *,
    cancel: bool,
) -> None:
    async def scenario() -> None:
        async with managed_cases._actual_managed(tmp_path, monkeypatch, crossing_peer) as managed:
            owner, runtime = managed.owner, managed.runtime
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            delivered: list[ManagementRecord] = []
            reached, blocked = asyncio.Event(), asyncio.Event()
            failure = _AfterCoreFullError("original DATA callback failed")

            async def interrupt(
                _current: PaperManagementCurrentCut, record: ManagementRecord
            ) -> None:
                delivered.append(record)
                reached.set()
                if cancel:
                    await blocked.wait()
                raise failure

            job = asyncio.create_task(
                observe_management_current_cut(
                    runtime,
                    owner._financial,
                    managed.opened.trade.trade_ref,
                    deadline_ns=deadline,
                    on_current=interrupt,
                )
            )
            try:
                await asyncio.wait_for(reached.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
                if cancel:
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                else:
                    with pytest.raises(_AfterCoreFullError) as raised:
                        await job
                    assert raised.value is failure
            finally:
                if not job.done():
                    job.cancel()
                (outcome,) = await asyncio.gather(job, return_exceptions=True)
                if (
                    isinstance(outcome, BaseException)
                    and outcome is not failure
                    and not isinstance(outcome, asyncio.CancelledError)
                ):
                    raise outcome
            (original,) = delivered
            # Read the actual committed Core row after the callback observer left.
            assert await managed_cases._core_latest(owner, original.trade.trade_ref) == original

            async def collect(
                _current: PaperManagementCurrentCut, record: ManagementRecord
            ) -> None:
                delivered.append(record)

            result = await observe_management_current_cut(
                runtime,
                owner._financial,
                original.trade.trade_ref,
                deadline_ns=deadline,
                on_current=collect,
            )
            assert result == original
            assert delivered == [original, original]
            assert result.pending == original.pending == ()
            assert await managed_cases._core_latest(owner, original.trade.trade_ref) == original

    asyncio.run(scenario())
