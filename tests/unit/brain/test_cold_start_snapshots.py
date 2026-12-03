"""Cold first forecast through the actual daily and cycle owners.

The original STATUS/PROBE, Core publication, queue and journal are exercised.
Market, model transport and clock inputs are declared unit DATA. No test inserts
a prediction or weight/calibration snapshot, and no native/PAPER grant follows.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_actual_producers import ProducerWorld, native_answer, world
from tests.unit.brain.test_original_timing_runtime import WAIT_S, frame_before_terminal
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit unit STATUS custody fixture.
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.daily_snapshots import eligible_snapshot_entries
from trader.sys.service.brain_snapshots import daily_score_policy, production_daily_snapshots
from trader_domain.brain_calibration import CalibrationSource
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CheckStatus,
    CycleStartedRecordV3,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PoolRecord,
    PredictionRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_wire import BrainCallRequest, BrainInvocationV2, LinkVerb

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry


_SNAPSHOTS = (
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
)


async def _complete_first_forecast(
    given: ProducerWorld, *, boundary_ms: int = packs.AS_OF_MS
) -> BrainCallRequest:
    task = asyncio.create_task(given.cycle.run_boundary(boundary_ms))
    try:
        frame = await frame_before_terminal(given.channels[P].sent, task)
        assert frame.verb is LinkVerb.CALL_INVOKE_V2
        assert isinstance(frame.body, BrainInvocationV2)
        request = frame.body.request
        assert isinstance(request, BrainCallRequest)
        assert request.role is Role.FORECASTER
        assert frame.body.context.provider_id is P
        entries = given.journal.replay()
        by_hash = {entry.record_hash: entry for entry in entries}
        debit = by_hash[frame.body.context.dispatch_record_hash]
        assert isinstance(debit.record, AiDispatchRecordV3)
        plan = by_hash[debit.record.planned_record_hash]
        assert isinstance(plan.record, AiCallPlannedRecord)
        assert plan.record.request == request
        (invocation,) = (
            entry
            for entry in entries
            if isinstance(entry.record, AiInvocationRecordV3)
            and entry.record.request_id == request.request_id
        )
        assert isinstance(invocation.record, AiInvocationRecordV3)
        assert invocation.record.context == frame.body.context
        assert entries.index(plan) < entries.index(debit) < entries.index(invocation)
        receipt = given.runtime.receive(
            given.sessions[P],
            native_answer(given, P, request, json.dumps(packs.forecast_answer(given.pack))),
        )
        assert receipt is not None
        assert isinstance(receipt.parsed, Parsed)
        call = next(
            entry for entry in given.journal.replay() if entry.record_hash == receipt.journal_hash
        )
        assert isinstance(call.record, AiCallRecordV3)
        assert call.record.check is CheckStatus.PARSED
        assert call.record.dispatch_record_hash == debit.record_hash
        result = await asyncio.wait_for(task, WAIT_S)
        assert result.state == "COMPLETE"
        assert len(result.prediction_ids) == len(given.pack.symbol_names())
        return request
    finally:
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def _assert_zero_history_snapshots(
    given: ProducerWorld, prefix: tuple[JournalEntry, ...], request: BrainCallRequest
) -> None:
    policy = daily_score_policy(given.files)
    selected = eligible_snapshot_entries(prefix, as_of_ms=given.pack.as_of_exch_ms)
    weights = [
        entry.record.snapshot
        for entry in selected
        if isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
    ]
    maps = [
        entry.record.snapshot
        for entry in selected
        if isinstance(entry.record, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2))
    ]
    assert {row.horizon_s for row in weights} == {3600, 14400}
    assert len(maps) == 1
    for row in weights:
        assert row.w_clim == policy.weights.w_clim_initial
        assert row.parent == policy.parent
        (member,) = row.members
        assert (member.provider, member.model_id) == (P, request.model_id)
        assert member.n_eff == 0
        assert member.weight == Decimal(1)
        assert not member.excluded
    assert {row.cell.horizon_s for row in maps[0].cells} == {3600, 14400}
    for cell in maps[0].cells:
        assert (cell.cell.provider, cell.cell.model_id, cell.cell.role) == (
            P,
            request.model_id,
            Role.FORECASTER,
        )
        assert cell.source is CalibrationSource.IDENTITY
        assert cell.a == Decimal(1)
        assert cell.n_eff == Decimal(0)
        assert (cell.rows, cell.eval_rows) == (0, 0)
        assert cell.gain_nats is None


def test_first_cold_forecast_pools_from_original_zero_history_publication(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as given:
            initial = given.journal.replay()
            assert not any(
                isinstance(entry.record, (*_SNAPSHOTS, PredictionRecord)) for entry in initial
            )
            assert tuple(route.provider_id for route in given.runtime.forecast_routes()) == (P,)
            daily = production_daily_snapshots(
                given.runtime, given.files, given.store, UnitObservedTime(given.clock)
            )
            first_publication = daily.tick()
            assert first_publication.state == "COMPLETE"
            request = await _complete_first_forecast(given)
            entries = given.journal.replay()
            (start,) = (
                entry for entry in entries if isinstance(entry.record, CycleStartedRecordV3)
            )
            assert not any(
                isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
                for entry in entries
            )
            assert daily.tick().plan_record_hash == first_publication.plan_record_hash
            # First actual failure must retain the real pool's cause after its
            # original forecast/result/finish, not synthetic prerequisite rows.
            assert given.pool.last_refusal is None, given.pool.last_refusal
            _assert_zero_history_snapshots(given, entries[: entries.index(start)], request)
            pooled = [entry for entry in entries if isinstance(entry.record, PoolRecord)]
            assert len(pooled) == len(given.pack.symbol_names()) * 2

    asyncio.run(run())
