"""Actual native producer/queue/budget over declared keyless unit identity DATA.

These controls prove original journal/window consumption, not OS identity,
provider execution, native retirement or financial authority. No model is called.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit keyless directory custody profile.
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.runtime import BrainJob, RuntimeRefusedError
from trader.agent.brain.timing import deadline_at_exchange
from trader.sys.service.brain_account_context import ContextIdentity
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
)
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import OriginalDeadlineV1


def planned(rig: timing.Rig, *, parent_deadline_ms: int | None = None) -> BrainJob:
    """Capture and save the actual original owner pair before compiling one call."""
    pack = packs.evidence_pack()
    producer = rig.runtime._invocations
    assert producer is not None
    deadline: OriginalDeadlineV1 | None = None

    def create() -> OriginalDeadlineV1:
        nonlocal deadline
        deadline = deadline_at_exchange(rig.runtime.observe_timing(), packs.AS_OF_MS + 150_000)
        return (
            deadline
            if parent_deadline_ms is None
            else deadline_at_exchange(deadline.origin, parent_deadline_ms)
        )

    _outer, window = producer.capture_original_call_window(
        create, observe=rig.runtime.observe_timing
    )
    assert deadline is not None
    start = rig.journal.append(
        CycleStartedRecordV3(
            at_utc_ns=rig.clock.now_utc_ns(),
            cycle_id=packs.CYCLE,
            boundary_exch_ms=packs.AS_OF_MS,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=tuple(sorted(pack.symbol_names())),
            providers=(P,),
            horizons_s=(3600, 14400),
            pool_min_ok=1,
            started=deadline.origin,
            forecast_deadline=deadline,
            original_call_window=window,
            original_cycle_policy=CyclePolicySnapshotV1(
                enabled=True,
                symbols=tuple(sorted(pack.symbol_names())),
                cycle_offset_s=30,
                forecast_deadline_s=120,
                horizons_s=(3600, 14400),
                max_repair=1,
            ),
        )
    )
    compiled = compile_forecast_call(
        rig.runtime.forecast_routes()[0], packs.CYCLE, pack, deadline.deadline_utc_ns, 0, None
    )
    plan = compiled.plan(
        provider_id=P,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=rig.clock.now_utc_ns(),
    )
    return BrainJob(
        P, plan.request, None, None, 0, 0, pack, None, InvocationIntent.forecast(), plan=plan
    )


def test_old_start_without_original_window_holds_before_plan_append(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            _compiled, original = rig.compiled()
            job = replace(original, invocation=InvocationIntent.forecast())
            before, budget = rig.journal.replay(), rig.runtime.budget.view(P)
            with pytest.raises(RuntimeRefusedError, match="ORIGINAL_CALL_WINDOW_UNAVAILABLE"):
                rig.runtime.submit(job)
            assert rig.journal.replay() == before
            assert rig.runtime.budget.view(P) == budget
            assert rig.channel.sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace"])
def test_saved_original_window_rejects_current_domain_change_before_queue(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
            before = rig.journal.replay()
            actual = status_data._IdentityData().measure()
            replacement = ContextIdentity(
                "11234567-0123-4567-89ab-0123456789ab" if changed == "boot" else actual.boot_id,
                "time:[7]" if changed == "namespace" else actual.time_namespace,
            )
            with monkeypatch.context() as source:
                source.setattr(status_data._IdentityData, "measure", lambda _self: replacement)
                with pytest.raises(RuntimeRefusedError, match="ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE"):
                    rig.runtime.submit(job)
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_expired_original_mono_is_not_renewed_by_wall_rollback(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
            assert job.plan is not None
            before = rig.journal.replay()
            origin = job.plan.original_deadline.origin.observation
            assert origin is not None
            duration = job.request.deadline_utc_ns - origin.host_utc_ns
            rig.clock.advance_ns(duration + NS_PER_MS)
            rig.clock.step_utc_ns(-2 * NS_PER_MS)
            with pytest.raises(RuntimeRefusedError, match="DEADLINE_ELAPSED"):
                rig.runtime.submit(job)
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_forward_corrected_receipt_keeps_original_native_call_and_parsed_answer(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
            assert job.plan is not None
            assert job.pack is not None
            future = rig.runtime.submit(job)
            await timing.frame_before_terminal(rig.channel.sent, future)
            origin = job.plan.original_deadline.origin.observation
            assert origin is not None
            original_end = origin.monotonic_ns + job.request.deadline_utc_ns - origin.host_utc_ns
            rig.clock.advance_ns(original_end - rig.clock.monotonic_ns() - 100 * NS_PER_MS)
            rig.observations.offset_ns = 200 * NS_PER_MS
            observed = rig.runtime.observe_timing()
            assert observed.exchange_ms is not None
            assert observed.exchange_ms > job.plan.original_deadline.deadline_exch_ms
            text = json.dumps(packs.forecast_answer(job.pack))
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, timing.WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            saved = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
            assert isinstance(saved.record, AiCallRecordV3)
            assert saved.record.result == native
            assert saved.record.received == observed
            assert rig.runtime.budget.view(P).in_flight == 0

    asyncio.run(run())


def test_forward_wall_label_does_not_retire_original_inflight_slot(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
            assert job.plan is not None
            future = rig.runtime.submit(job)
            await timing.frame_before_terminal(rig.channel.sent, future)
            debit = next(
                e.record for e in rig.journal.replay() if isinstance(e.record, AiDispatchRecordV3)
            )
            assert rig.runtime.budget.view(P).in_flight == 1
            rig.clock.advance_ns(job.request.deadline_utc_ns - rig.clock.now_utc_ns() - NS_PER_MS)
            rig.clock.step_utc_ns(2 * NS_PER_MS)
            assert rig.clock.now_utc_ns() > debit.deadline_utc_ns
            assert rig.runtime.budget.view(P).in_flight == 1
            # This control stops observing the result; the existing owner still
            # performs its original pending-call cancellation during close.
            future.cancel()

    asyncio.run(run())
