"""Original Cycle window persistence over the actual unit publisher/queue/journal.

The existing directory, peer and reply DATA fixtures prove no native custody,
provider execution, retirement or financial authority. No model is called.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_native_completion_bridge import completion_data
from tests.unit.brain.test_original_window_producer import BracketClock, cycle
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in actual file/owner fixture.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleStartedRecordV3,
)
from trader_domain.brain_wire import BrainCallResult, BrainInvocationV2, LinkVerb

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import JournalEntry


def _original_native_chain(
    rig: timing.Rig, frame_body: BrainInvocationV2
) -> tuple[JournalEntry, AiCallPlannedRecord, OriginalCallWindowV1]:
    request = frame_body.request
    entries = rig.journal.replay()
    (start,) = (e for e in entries if isinstance(e.record, CycleStartedRecordV3))
    assert isinstance(start.record, CycleStartedRecordV3)
    window = start.record.original_call_window
    assert window is not None
    origin = start.record.forecast_deadline.origin.observation
    assert origin is not None
    assert window.issued_mono_ns == origin.monotonic_ns
    assert window.expires_mono_ns == (
        origin.monotonic_ns + start.record.forecast_deadline.deadline_utc_ns - origin.host_utc_ns
    )
    (plan,) = (
        e
        for e in entries
        if isinstance(e.record, AiCallPlannedRecord)
        and e.record.request.request_id == request.request_id
    )
    assert isinstance(plan.record, AiCallPlannedRecord)
    assert plan.record.started_record_hash == start.record_hash
    (debit,) = (
        e
        for e in entries
        if isinstance(e.record, AiDispatchRecordV3) and e.record.request_id == request.request_id
    )
    assert isinstance(debit.record, AiDispatchRecordV3)
    assert debit.record.planned_record_hash == plan.record_hash
    (invocation,) = (
        e
        for e in entries
        if isinstance(e.record, AiInvocationRecordV3) and e.record.request_id == request.request_id
    )
    assert isinstance(invocation.record, AiInvocationRecordV3)
    assert invocation.record.context == frame_body.context
    assert frame_body.context.dispatch_record_hash == debit.record_hash
    assert entries.index(start) < entries.index(plan) < entries.index(debit)
    assert entries.index(debit) < entries.index(invocation)
    return start, plan.record, window


async def _saved_cycle_does_not_recapture(rig: timing.Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    before = rig.journal.replay()
    replayed, _policy = cycle(rig)
    replayed.bind_original_timing()
    attempted: list[int] = []

    def unavailable_bracket() -> None:
        attempted.append(rig.clock.monotonic_ns())
        raise OSError("declared unavailable clock bracket DATA")

    try:
        with monkeypatch.context() as blocked:
            blocked.setattr(rig.clock, "read_bracket", unavailable_bracket)
            repeated = await replayed.run_boundary(packs.AS_OF_MS)
        assert repeated.state == "ALREADY_RECORDED"
        assert attempted == []
        assert rig.journal.replay() == before
        assert rig.channel.sent.empty()
    finally:
        await replayed.close()


def test_actual_cycle_window_precedes_native_dispatch_and_survives_reopen(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await timing.frame_before_terminal(rig.channel.sent, task)
                assert frame.verb is LinkVerb.CALL_INVOKE_V2
                assert isinstance(frame.body, BrainInvocationV2)
                request = frame.body.request
                start, plan, window = _original_native_chain(rig, frame.body)
                pack = packs.evidence_pack()
                job = BrainJob(P, request, None, None, 0, 0, pack, None, plan=plan)
                text = json.dumps(packs.forecast_answer(pack))
                result = rig.connected.answer(
                    rig.clock,
                    job,
                    output_json=text,
                    output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                )
                # Direct unit response DATA, not authenticated Root retirement.
                result = BrainCallResult.model_validate(
                    {**dict(result), "native_completion": completion_data(frame.body)}, strict=True
                )
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                call = next(
                    e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(call.record, AiCallRecordV3)
                assert call.record.dispatch_record_hash == frame.body.context.dispatch_record_hash
                outcome = await asyncio.wait_for(task, timing.WAIT_S)
                assert outcome.cycle_id == packs.CYCLE
                await _saved_cycle_does_not_recapture(rig, monkeypatch)
            finally:
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                await engine.close()
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            original = next(e for e in reopened.replay() if e.record_hash == start.record_hash)
            assert isinstance(original.record, CycleStartedRecordV3)
            assert original.record.original_call_window == window

    asyncio.run(run())


def test_existing_start_without_window_never_creates_a_new_operation(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            _compiled, _job = rig.compiled()
            before = rig.journal.replay()
            (start,) = (e for e in before if isinstance(e.record, CycleStartedRecordV3))
            assert isinstance(start.record, CycleStartedRecordV3)
            assert start.record.original_call_window is None
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            attempted: list[int] = []

            def unavailable_bracket() -> None:
                attempted.append(rig.clock.monotonic_ns())
                raise OSError("declared unavailable clock bracket DATA")

            try:
                with monkeypatch.context() as blocked:
                    blocked.setattr(rig.clock, "read_bracket", unavailable_bracket)
                    result = await engine.run_boundary(packs.AS_OF_MS)
                assert result.state == "ALREADY_RECORDED"
                assert attempted == []
                assert rig.journal.replay() == before
                assert rig.channel.sent.empty()
            finally:
                await engine.close()

    asyncio.run(run())
