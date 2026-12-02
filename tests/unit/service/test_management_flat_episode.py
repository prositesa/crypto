"""Actual flat A, same-instrument entry B, then original pending Core recovery.

Provider/quorum output and scheduling barriers are declared test DATA. Both AI
entries, their Risk/Exec/Paper FULLs, fills, protection and Core records use the
original owners. A barrier never holds the Paper/Core Writer or an Exec lock.
The separate closed-TP-debt control retains its declared unit-DATA scope.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.pack_builders import CYCLE
from tests.unit.service import test_management_debt_recovery_index as debt_cases
from tests.unit.service import test_management_first_fill_binding as binding_cases
from tests.unit.service import test_management_first_fill_recovery as recovery_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus
from trader.sys.service import paper_execution
from trader.sys.service.management_entry import recover_management_entry
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_records import DecisionRecordV2
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path

    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.positions.manager import ManagementRecord
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock import Clock
    from trader_domain.risk_intent import TradeIntent

crossing_peer = origin_cases.crossing_peer


def _deadline(owner: NativePaperExecution) -> int:
    value = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    assert type(value) is int
    return value


@asynccontextmanager
async def _two_original_episodes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing: _CrossingPeer
) -> AsyncIterator[tuple[recovery_cases._Managed, TradeIntent]]:
    original = origin_cases._published_scripted_authorities
    second: list[tuple[origin_cases._ScriptedAgent, BrainOrderAuthorities, str]] = []

    @contextmanager
    def published(
        directory: Path, clock: Clock, script: origin_cases._ScriptedAgent
    ) -> Iterator[tuple[BrainOrderAuthorities, str, origin_cases._ScriptedAgent, EvidencePack]]:
        # The existing A IDs remain unchanged. B is another original discussion
        # on the same actual journal/pack/authority owner before either entry I/O.
        cycle = cycle_id_of(clock.now_utc_ns() // 1_000_000)
        assert cycle != CYCLE
        with original(directory, clock, script, extra_cycle_id=cycle) as result:
            authorities, first_id, authored, _pack = result
            book = authorities.for_book(RiskBook.PAPER)
            (second_id,) = tuple(key for key in book.registered_authorities() if key != first_id)
            accepted = book.accepted_entry(second_id)
            assert accepted is not None
            assert isinstance(accepted[1].record, DecisionRecordV2)
            assert accepted[1].record.cycle_id == cycle
            second.append((authored, authorities, second_id))
            yield result

    with monkeypatch.context() as patch:
        patch.setattr(origin_cases, "_published_scripted_authorities", published)
        async with recovery_cases._actual_managed(tmp_path, monkeypatch, crossing) as actual:
            authored, authorities, second_id = second[0]
            entry = authored.intent(
                authorities, second_id, created_ns=actual.owner._clock.now_utc_ns()
            )
            assert entry.origin is IntentOrigin.AI
            assert entry.decision_id != actual.entry.decision_id
            assert entry.intent_id != actual.entry.intent_id
            assert entry.instrument_key == actual.entry.instrument_key
            yield actual, entry


@dataclass
class _Gate:
    reached: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)


@contextmanager
def _hold_background_before_lock(
    owner: NativePaperExecution, patch: pytest.MonkeyPatch
) -> Iterator[_Gate]:
    original = asyncio.Lock.acquire
    gate = _Gate()

    async def acquire(self: asyncio.Lock) -> bool:
        if self is owner._lock and asyncio.current_task() is owner._market:
            # The original acquire has not run: this Task owns no native lock.
            gate.reached.set()
            await gate.release.wait()
        return await original(self)

    patch.setattr(asyncio.Lock, "acquire", acquire)
    try:
        yield gate
    finally:
        gate.release.set()


@contextmanager
def _hold_original_recovery(
    owner: NativePaperExecution, reference: str, patch: pytest.MonkeyPatch
) -> Iterator[_Gate]:
    original = recover_management_entry
    gate = _Gate()

    async def recover(
        runtime: NativeManagementRuntime, trade_ref: str, *, deadline_ns: int
    ) -> ManagementRecord:
        if trade_ref == reference:
            assert runtime is owner._management
            assert asyncio.current_task() in owner._requests
            assert not owner._lock.locked()
            # B's original submit has exited its lock and reached C310. Original
            # A recovery has not entered Core/Writer; it runs after release.
            gate.reached.set()
            await gate.release.wait()
        return await original(runtime, trade_ref, deadline_ns=deadline_ns)

    patch.setattr(paper_execution, "recover_management_entry", recover)
    try:
        yield gate
    finally:
        gate.release.set()


def test_actual_pending_flat_episode_recovers_after_next_owned_entry_full(  # noqa: PLR0915 -- One original A/B financial lifetime and its retained recovery.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep original physical fate and exact retained Task in one lifetime.
        async with _two_original_episodes(tmp_path, monkeypatch, crossing_peer) as (
            actual,
            entry_b,
        ):
            owner, runtime, opened = actual.owner, actual.runtime, actual.opened
            reference_a = opened.trade.trade_ref
            with (
                monkeypatch.context() as patch,
                _hold_background_before_lock(owner, patch) as market,
            ):
                owner._wake.set()
                await asyncio.wait_for(market.reached.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
                horizon = await recovery_cases._issue_original_horizon(owner, runtime)
                closed = recovery_cases._record_close(owner, runtime, opened, patch)
                with recovery_cases._observe_physical_close(owner, closed):
                    try:
                        result = await runtime.handle(
                            recovery_cases._close_event(owner, opened),
                            journal_deadline_ns=_deadline(owner),
                            operation_horizon=horizon,
                        )
                    except recovery_cases._BeforeCoreCloseCompletionError:
                        assert closed.interrupted
                    else:
                        assert not result.closed
                        assert result.pending
                    # ACK is not flat. This original market observation runs
                    # the actual next frame/latency/fill/protection FULL.
                    async with owner._lock:
                        await owner._observe_market(_deadline(owner))
                    await asyncio.wait_for(
                        closed.physical.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                    )
                (command,) = closed.commands
                await recovery_cases._assert_actual_filled_close(
                    owner, command, deadline_ns=_deadline(owner)
                )
                pending_a = await recovery_cases._core_latest(owner, reference_a)
                assert pending_a.pending
                assert not pending_a.closed
                cut_a = await owner._financial.management_current_cut(
                    reference_a, deadline_ns=_deadline(owner)
                )
                assert cut_a is not None
                assert cut_a.rule == "PROTECTION_CHECKPOINT_FLAT"
                assert cut_a.trade.open_quantity == 0
                assert cut_a.saved.transition.state.engines[0].quantity == 0
                with (
                    _hold_original_recovery(owner, reference_a, patch) as recovery,
                    binding_cases._observe_original_binding(owner) as binding,
                ):
                    submission = asyncio.create_task(
                        actual.service.submit_tool(entry_b, deadline_ns=_deadline(owner))
                    )
                    try:
                        try:
                            await asyncio.wait_for(
                                recovery.reached.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                            )
                        except TimeoutError:
                            if submission.done():
                                await submission
                            raise
                        primary_b = owner._records.record(
                            DispatchKey(entry_b.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                        )
                        assert primary_b is not None
                        assert primary_b.client_id is not None
                        # The crossed GTC is matchable, but submit's RTT wait
                        # does not itself advance its captured VenueCore.
                        # Use the same production observation as the original
                        # recovery fixture, without a guessed sleep or QUERY.
                        async with owner._lock:
                            await owner._observe_market(_deadline(owner))
                        protection = owner._runtime.require_native_protection()
                        (cover_b,) = tuple(
                            cover
                            for cover in protection._owner.desk.covers()
                            if primary_b.client_id in cover.trade.entry_client_ids
                        )
                        assert cover_b.status is ProtectionStatus.VERIFIED
                        assert cover_b.trade.trade_id != reference_a
                        assert cover_b.trade.open_quantity > 0
                        saved_b = owner._plans._owned().venue._saved
                        assert saved_b is not None
                        (engine_b,) = saved_b.transition.state.engines
                        assert engine_b.quantity == cover_b.trade.open_quantity
                        (order_b,) = tuple(
                            row
                            for row in engine_b.orders
                            if row.request.client_id == primary_b.client_id
                        )
                        assert order_b.status is OrderStatus.FILLED
                        assert order_b.executed_quantity == cover_b.trade.filled_quantity
                        assert await recovery_cases._core_latest(owner, reference_a) == pending_a
                        recovery.release.set()
                        submitted = await submission
                        assert submitted.report.status is ExecStatus.RECORDED
                        await asyncio.wait_for(
                            binding.opened.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
                        )
                        (opened_b,) = binding.records
                        assert opened_b.record.trade.trade_ref == cover_b.trade.trade_id
                        await binding_cases._assert_frozen_entry(owner, entry_b, cover_b, opened_b)
                    finally:
                        recovery.release.set()
                        # Collect the exact retained public call, including a
                        # physical failure; never replace it with a new call.
                        await asyncio.shield(submission)
                restored_a = await recovery_cases._core_latest(owner, reference_a)
                assert restored_a.closed
                assert restored_a.remaining_quantity == 0
                assert not restored_a.pending
                assert command.intent.intent_id in restored_a.completed_ids
                assert restored_a.trade == opened.trade
                assert len(closed.commands) == 1

    asyncio.run(scenario())


def test_closed_tp_debt_keeps_its_original_scoped_recovery_index(tmp_path: Path) -> None:
    # The existing control uses strict declared manager DATA and actual Core FULL;
    # it does not invent a TP on the genuinely MANAGEMENT_CLOSE-filled A above.
    debt_cases.test_closed_tp_debt_is_recovered_only_for_its_actual_paper_listing_scope(tmp_path)
