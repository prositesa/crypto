"""Original native management caps survive wall-only Core clock steps.

These are declared unit DATA through the actual STATUS/canary, queue, journal,
native export, result and management replay owners. No native provider runs and
no position, clock-source, charter-store or financial authority is supplied.
Native UTC/result bytes are captured before a Core step and never rewritten.
The current result codec has no Core monotonic-receipt field; these controls
never invent one to make the requested durable replay succeed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_management_horizon import BOOT, DOMAIN, horizon_for, with_horizon
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    ManagementRig,
    management_job,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Actual owned-file unit DATA fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewDelivery, ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service.brain_account_context import raw_call_bytes
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    CheckStatus,
    JournalEntry,
    ManagementReviewRecordV2,
)
from trader_domain.brain_wire import BrainInvocationV2, ManagementCallRequest, request_sha256
from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import BrainJob, CallReceipt
    from trader_domain.brain_wire import BrainCallResult, NativeBrainInvocation
    from trader_domain.clock import ManualClock
    from trader_domain.management_horizon import ManagementOperationHorizonV1


async def physical_frame(
    rig: ManagementRig, future: asyncio.Future[CallReceipt]
) -> NativeBrainInvocation:
    """Expose a real refusal promptly; always retire the owned queue waiter."""
    waiting = asyncio.create_task(rig.frame())
    try:
        done, _ = await asyncio.wait(
            (waiting, future), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        if future in done:
            future.result()  # A real Runtime refusal must remain the first cause.
            pytest.fail("management completed before its physical native frame")
        assert waiting in done, "management produced neither a frame nor a terminal future"
        return waiting.result()
    finally:
        if not waiting.done():
            waiting.cancel()
            with suppress(asyncio.CancelledError):
                await waiting


async def retire_unfinished(
    rig: ManagementRig, job: BrainJob, future: asyncio.Future[CallReceipt]
) -> None:
    """Cancel only this test's unfinished call; real channel/owner cleanup still runs."""
    if not future.done():
        future.cancel()
        await rig.runtime.cancel(job.request.request_id)


def original_lineage(
    rig: ManagementRig,
    job: BrainJob,
    frame: NativeBrainInvocation,
    horizon: ManagementOperationHorizonV1,
) -> tuple[JournalEntry, JournalEntry, JournalEntry]:
    assert isinstance(frame, BrainInvocationV2)
    assert frame.request == job.request
    original = rig.runtime.management_review_submission(job.request.request_id)
    assert original is not None
    assert isinstance(original.record, ManagementReviewRecordV2)
    assert original.record.operation_horizon == horizon
    assert original.record.scope.deadline_utc_ns == job.request.deadline_utc_ns
    assert original.record.request_sha256 == request_sha256(job.request)
    dispatched = tuple(
        e
        for e in rig.journal.replay()
        if isinstance(e.record, AiDispatchRecordV2)
        and e.record.request_id == job.request.request_id
    )
    invoked = tuple(
        e
        for e in rig.journal.replay()
        if isinstance(e.record, AiInvocationRecordV3)
        and e.record.request_id == job.request.request_id
    )
    assert len(dispatched) == len(invoked) == 1
    debit, invocation = dispatched[0], invoked[0]
    assert isinstance(debit.record, AiDispatchRecordV2)
    assert isinstance(invocation.record, AiInvocationRecordV3)
    assert frame.context == invocation.record.context
    assert frame.context.scope_record_hash == original.record_hash
    assert frame.context.dispatch_record_hash == debit.record_hash
    assert frame.context.expected_charter_sha256 == debit.record.charter_sha256
    assert frame.context.request_sha256 == original.record.request_sha256
    (export,) = tuple((rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json"))
    document = json.loads(export.read_bytes())
    payload_sha256 = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
    assert document["call_payload_sha256"] == payload_sha256
    assert export.name == f"{frame.context.call_id}.{payload_sha256}.json"
    assert (
        document["provider_id"],
        document["account_id"],
        document["model"],
        document["start_nonce"],
    ) == (
        job.provider_id.value,
        job.request.account_id,
        job.request.model_id,
        frame.context.start_nonce,
    )
    assert document["expires_mono_ns"] == horizon.deadline_mono_ns
    assert document["boot_id"] == horizon.boot_id == BOOT
    assert document["time_namespace"] == horizon.time_namespace == DOMAIN
    assert document["request_sha256"] == original.record.request_sha256
    assert document["dispatch_record_hash"] == debit.record_hash
    assert horizon.issued_mono_ns <= document["issued_mono_ns"] < horizon.deadline_mono_ns
    return original, debit, invocation


def accepted_delivery(
    rig: ManagementRig,
    job: BrainJob,
    native: BrainCallResult,
    receipt: CallReceipt,
    horizon: ManagementOperationHorizonV1,
    lineage: tuple[JournalEntry, JournalEntry, JournalEntry],
) -> tuple[ManagementReviewDelivery, tuple[JournalEntry, ...]]:
    assert receipt.result == native
    assert isinstance(receipt.parsed, Parsed)
    assert native.output_json is not None
    assert native.output_sha256 == hashlib.sha256(native.output_json.encode("utf-8")).hexdigest()
    calls = tuple(
        e
        for e in rig.journal.replay()
        if isinstance(e.record, AiCallRecordV2) and e.record.request_id == job.request.request_id
    )
    assert len(calls) == 1
    completed = calls[0]
    assert isinstance(completed.record, AiCallRecordV2)
    assert completed.record.result == native
    assert completed.record.check is CheckStatus.PARSED
    assert completed.record.deadline_utc_ns == horizon.deadline_utc_ns
    assert completed.record_hash == receipt.journal_hash
    (delivery,) = ManagementReviewResults(rig.journal).pending()
    assert delivery.operation_horizon == horizon
    assert delivery.request_record_hash == lineage[0].record_hash
    assert delivery.dispatch_record_hash == lineage[1].record_hash
    assert delivery.invocation_record_hash == lineage[2].record_hash
    assert delivery.result_record_hash == completed.record_hash
    assert delivery.answer is not None
    assert delivery.refusal_reason is None
    physical = rig.journal.replay()
    invoked_index = physical.index(lineage[2])
    original_debits = {
        e.record_hash
        for e in physical[: invoked_index + 1]
        if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
    }
    assert {
        e.record_hash
        for e in physical
        if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
    } == original_debits
    assert rig.channel.sent.empty()
    return delivery, (*lineage, completed)


def unchanged_replay(
    directory: Path,
    clock: ManualClock,
    delivery: ManagementReviewDelivery,
    entries: tuple[JournalEntry, ...],
) -> None:
    with BrainJournal.open(
        directory / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        before = journal.replay()
        assert ManagementReviewResults(journal).pending() == (delivery,)
        restored = {entry.record_hash: entry.line() for entry in journal.replay()}
        assert all(restored[entry.record_hash] == entry.line() for entry in entries)
        assert journal.replay() == before


def test_valid_original_monotonic_cap_dispatches_after_forward_utc_before_submission(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            original_request = job.request
            original_mono = rig.clock.monotonic_ns()
            step = job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
            assert step == CALL_WINDOW_NS + 1
            rig.clock.step_utc_ns(step)
            assert rig.clock.monotonic_ns() == original_mono
            assert (
                horizon.remaining_ns(
                    monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                )
                == horizon.deadline_mono_ns - original_mono
            )
            assert rig.clock.now_utc_ns() > original_request.deadline_utc_ns
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                original_lineage(rig, job, frame, horizon)
                assert frame.request == original_request
                assert rig.runtime.budget.view(job.provider_id).hour == 2
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


@pytest.mark.parametrize("step_direction", ["forward", "backward"])
def test_captured_native_result_keeps_original_cap_after_core_utc_step(
    tmp_path: Path, owned_status_files: Path, step_direction: Literal["forward", "backward"]
) -> None:
    retained: list[tuple[ManualClock, ManagementReviewDelivery, tuple[JournalEntry, ...]]] = []

    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                lineage = original_lineage(rig, job, frame, horizon)
                native = rig.answer(job, management_reply(job.request.pack_ref))
                original_bytes = native.model_dump_json()
                original_mono = rig.clock.monotonic_ns()
                step = job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
                assert step == CALL_WINDOW_NS + 1
                rig.clock.step_utc_ns(step if step_direction == "forward" else -step)
                assert rig.clock.monotonic_ns() == original_mono
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                    )
                    == horizon.deadline_mono_ns - original_mono
                )
                receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None, (
                    "captured native result was rejected after Core UTC step"
                )
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert native.model_dump_json() == original_bytes
                delivery, physical = accepted_delivery(rig, job, native, receipt, horizon, lineage)
                retained.append((rig.clock, delivery, physical))
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
    clock, delivery, entries = retained[0]
    unchanged_replay(tmp_path, clock, delivery, entries)


def test_expired_original_monotonic_cap_stays_refused_after_utc_rollback(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            original_debits = {
                e.record_hash
                for e in rig.journal.replay()
                if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
            }
            elapsed = horizon.deadline_mono_ns - rig.clock.monotonic_ns() + 1
            rig.clock.advance_ns(elapsed)
            rig.clock.step_utc_ns(-elapsed)
            assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
            assert (
                horizon.remaining_ns(
                    monotonic_ns=rig.clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
                )
                is None
            )
            with pytest.raises(RuntimeRefusedError) as refused:
                rig.runtime.submit_management_review_job(job)
            assert refused.value.code == "MANAGEMENT_HORIZON_REFUSED"
            assert rig.channel.sent.empty()
            assert {
                e.record_hash
                for e in rig.journal.replay()
                if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
            } == original_debits
            assert not any(
                isinstance(entry.record, AiDispatchRecordV2)
                and entry.record.request_id == job.request.request_id
                for entry in rig.journal.replay()
            )

    asyncio.run(run())


def test_unchanged_clock_original_cap_keeps_real_result_and_replay_identity(
    tmp_path: Path, owned_status_files: Path
) -> None:
    retained: list[tuple[ManualClock, ManagementReviewDelivery, tuple[JournalEntry, ...]]] = []

    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                lineage = original_lineage(rig, job, frame, horizon)
                native = rig.answer(job, management_reply(job.request.pack_ref))
                receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                delivery, physical = accepted_delivery(rig, job, native, receipt, horizon, lineage)
                retained.append((rig.clock, delivery, physical))
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
    clock, delivery, entries = retained[0]
    unchanged_replay(tmp_path, clock, delivery, entries)


def test_charged_result_utc_deadline_crossing_inside_budget_stability_allowance(
    tmp_path: Path, owned_status_files: Path
) -> None:
    """AAL stability accepts the actual step; the unchanged native cap stays live.

    This witnesses already charged completion, never admission after an unstable
    150s wall step or proof that a UTC-based pending-slot projection is correct.
    """
    retained: list[tuple[ManualClock, ManagementReviewDelivery, tuple[JournalEntry, ...]]] = []

    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock, cap_ns=CALL_WINDOW_NS)
            job = with_horizon(job, horizon)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                lineage = original_lineage(rig, job, frame, horizon)
                advance = (
                    horizon.deadline_mono_ns - rig.clock.monotonic_ns() - WALL_CLOCK_ALLOWANCE_NS
                )
                assert advance > 0
                rig.clock.advance_ns(advance)
                remaining = horizon.deadline_mono_ns - rig.clock.monotonic_ns()
                assert remaining == WALL_CLOCK_ALLOWANCE_NS
                native = rig.answer(job, management_reply(job.request.pack_ref))
                original_bytes = native.model_dump_json()
                before = rig.runtime.budget.view(job.provider_id)
                assert before.hour == 2
                assert before.in_flight == 1
                step = job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
                elapsed = rig.clock.monotonic_ns() - horizon.issued_mono_ns
                allowance = (
                    WALL_CLOCK_ALLOWANCE_NS + elapsed * DEFAULT_DRIFT_BOUND_PPM // PPM_DIVISOR
                )
                assert step == remaining + 1
                assert step <= allowance
                original_mono = rig.clock.monotonic_ns()
                rig.clock.step_utc_ns(step)
                assert rig.clock.monotonic_ns() == original_mono
                assert rig.clock.now_utc_ns() == job.request.deadline_utc_ns + 1
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                    )
                    == remaining
                )
                after = rig.runtime.budget.view(job.provider_id)
                # Actual _now/_ledger acceptance, not a slot-eligibility claim.
                assert after.hour == before.hour
                receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert native.model_dump_json() == original_bytes
                delivery, physical = accepted_delivery(rig, job, native, receipt, horizon, lineage)
                retained.append((rig.clock, delivery, physical))
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
    clock, delivery, entries = retained[0]
    unchanged_replay(tmp_path, clock, delivery, entries)
