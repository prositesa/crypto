"""Actual timed admission through existing declared unit producer inputs.

STATUS/canary, queue, plan, debit, native invocation and result owners are real
code. Market/clock/provider replies remain public unit DATA, with no native
provider, Root custody, calibration or financial authority. No dispatch,
invocation or prediction is manually appended. This leaf is frozen first on
the unchanged d52 production BEFORE, before the local admission guard exists.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import test_hb1_actual_producers as producer_fixture
from tests.unit.brain import test_original_timing_runtime as timing_world
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_actual_producers import native_answer, world
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual owned-file fixture.
from trader.agent.brain.runtime import RuntimeRefusedError
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleFinishedRecord,
    CycleRequestState,
    PoolRecord,
    PredictionRecord,
)
from trader_domain.brain_wire import BrainCallRequest, LinkVerb

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.cycle import CycleRun
    from trader.agent.brain.journal import BrainJournal
    from trader_domain.clock import ManualClock
    from trader_domain.clock_service import OwnedExchangeObservation


class OneDispatchObservations(timing_world.Observations):
    """One declared source input, bound by the real fixture before activity."""

    def __init__(
        self, clock: ManualClock, missing: Literal["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"]
    ) -> None:
        super().__init__(clock)
        self.missing = missing
        self.journal: BrainJournal | None = None
        self.injected = False

    def observe(self) -> OwnedExchangeObservation:
        # Cycle origin/start observations precede its plans. The next observer
        # call is the actual _prepare dispatch capture; receipt reads then use
        # the same restored underlying source, never a fabricated result point.
        if (
            self.journal is not None
            and not self.injected
            and any(
                isinstance(entry.record, AiCallPlannedRecord) for entry in self.journal.replay()
            )
        ):
            self.injected = True
            if self.missing == "SOURCE_UNAVAILABLE":
                raise OSError("declared unit clock source unavailable")
            self.unavailable = True
            try:
                return super().observe()
            finally:
                self.unavailable = False
        return super().observe()


@pytest.mark.parametrize("missing", ["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"])
def test_missing_dispatch_capture_preserves_other_provider_and_healthy_pool(  # noqa: PLR0915 -- One actual two-provider cycle and its complete cleanup.
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing: Literal["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"],
) -> None:
    sources: list[OneDispatchObservations] = []

    def source_data(clock: ManualClock) -> OneDispatchObservations:
        source = OneDispatchObservations(clock, missing)
        sources.append(source)
        return source

    # A typed adaptation of the declared unit input constructor, before the
    # existing world binds its sole observation owner. Never rebind Runtime.
    monkeypatch.setattr(producer_fixture, "Observations", source_data)

    async def run() -> None:  # noqa: PLR0915 -- One actual cycle, independent provider evidence and cleanup.
        async with world(tmp_path, owned_status_files, mixed=True) as given:
            (source,) = sources
            assert given.observations is source
            source.journal = given.journal
            before = {
                provider: given.runtime.budget.view(provider).hour for provider in given.channels
            }
            task = asyncio.create_task(given.cycle.run_boundary(packs.AS_OF_MS))
            waiting = {
                asyncio.create_task(channel.sent.get()): provider
                for provider, channel in given.channels.items()
            }
            result: CycleRun | None = None
            try:
                while True:
                    done, _ = await asyncio.wait(
                        (task, *waiting),
                        timeout=timing_world.WAIT_S,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    assert done, "cycle produced neither a frame nor its actual terminal"
                    for child in tuple(waiting):
                        if child not in done:
                            continue
                        provider = waiting.pop(child)
                        frame = child.result()
                        assert frame.verb is LinkVerb.CALL_REQUEST
                        assert isinstance(frame.body, BrainCallRequest)
                        raw = json.dumps(packs.forecast_answer(given.pack))
                        receipt = given.runtime.receive(
                            given.sessions[provider],
                            native_answer(given, provider, frame.body, raw),
                        )
                        assert receipt is not None
                        assert isinstance(receipt.parsed, Parsed)
                        call = next(
                            entry.record
                            for entry in given.journal.replay()
                            if entry.record_hash == receipt.journal_hash
                        )
                        assert isinstance(call, AiCallRecordV3)
                        assert call.received.exchange_ms is not None
                        waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
                    if task in done:
                        result = task.result()  # Preserve any actual Pool/producer failure.
                        break
                assert source.injected
                assert result is not None
                assert result.state == "COMPLETE"
                entries = given.journal.replay()
                (finish,) = (
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, CycleFinishedRecord)
                    and entry.record.cycle_id == result.cycle_id
                )
                (refused,) = (
                    row for row in finish.requests if row.state is CycleRequestState.LOCAL_REFUSAL
                )
                healthy = set(given.channels) - {refused.provider_id}
                assert len(healthy) == 1
                assert not any(
                    isinstance(entry.record, (AiDispatchRecordV3, AiInvocationRecordV3))
                    and entry.record.request_id == refused.request_id
                    for entry in entries
                )
                assert (
                    given.runtime.budget.view(refused.provider_id).hour
                    == before[refused.provider_id]
                )
                predictions = [
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, PredictionRecord)
                    and entry.record.cycle_id == result.cycle_id
                ]
                assert predictions
                assert {row.provider for row in predictions} == healthy
                pooled = [
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, PoolRecord)
                    and entry.record.cycle_id == result.cycle_id
                ]
                assert pooled
                assert all(
                    {member.provider for member in row.pool.members} == healthy for row in pooled
                )
                for provider in healthy:
                    assert given.runtime.budget.view(provider).hour == before[provider] + 1
            finally:
                for child in waiting:
                    child.cancel()
                if not task.done():
                    task.cancel()
                for retired in (*waiting, task):
                    with suppress(asyncio.CancelledError):
                        await retired

    asyncio.run(run())


def test_native_timed_dispatch_unknown_never_debits_invokes_or_sends(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing_world.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            _compiled, job = rig.compiled()
            job = replace(job, invocation=InvocationIntent.forecast())
            before = rig.runtime.budget.view(P).hour
            rig.observations.unavailable = True
            future = rig.runtime.submit(job)
            waiting = asyncio.create_task(rig.channel.sent.get())
            try:
                done, _ = await asyncio.wait(
                    (waiting, future),
                    timeout=timing_world.WAIT_S,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                assert future in done, "unknown dispatch source reached the native transport"
                with pytest.raises(RuntimeRefusedError) as refused:
                    future.result()
                assert refused.value.code == "ORIGINAL_DISPATCH_TIMING_UNAVAILABLE"
                assert waiting not in done
                assert not any(
                    isinstance(entry.record, (AiDispatchRecordV3, AiInvocationRecordV3))
                    and entry.record.request_id == job.request.request_id
                    for entry in rig.journal.replay()
                )
                assert rig.runtime.budget.view(P).hour == before
            finally:
                rig.observations.unavailable = False
                if not waiting.done():
                    waiting.cancel()
                with suppress(asyncio.CancelledError):
                    await waiting
                if not future.done():
                    future.cancel()
                    await rig.runtime.cancel(job.request.request_id)

    asyncio.run(run())
