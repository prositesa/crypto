"""Original management slot lifetime through actual Core/export/journal unit DATA.

No provider/native clock/charter-store or financial authority is supplied. The
original measured6b33 witness is retained with its same body and actual fixtures;
only absent helper imports are localized on the closed reader10 union baseline.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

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
from trader.sys.service.brain_account_context import raw_call_bytes
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_records import (
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    JournalEntry,
    ManagementReviewRecordV2,
)
from trader_domain.brain_wire import BrainInvocationV2, ManagementCallRequest, request_sha256
from trader_domain.clock import DEFAULT_DRIFT_BOUND_PPM, PPM_DIVISOR, WALL_CLOCK_ALLOWANCE_NS
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import BrainJob, CallReceipt
    from trader_domain.brain_wire import NativeBrainInvocation
    from trader_domain.clock import ManualClock

BOOT = "01234567-0123-4567-89ab-0123456789ab"
DOMAIN = "kernel-global"


def horizon_for(
    job: BrainJob, clock: ManualClock, *, cap_ns: int = CALL_WINDOW_NS // 2
) -> ManagementOperationHorizonV1:
    request = job.request
    assert isinstance(request, ManagementCallRequest)
    return ManagementOperationHorizonV1(
        original_request_ref=request.scope.original_request_ref,
        issued_utc_ns=clock.now_utc_ns(),
        deadline_utc_ns=request.deadline_utc_ns,
        issued_mono_ns=clock.monotonic_ns(),
        deadline_mono_ns=clock.monotonic_ns() + cap_ns,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )


def with_horizon(job: BrainJob, horizon: ManagementOperationHorizonV1) -> BrainJob:
    assert isinstance(job.request, ManagementCallRequest)
    assert job.management is not None
    return replace(
        job,
        management=PreparedManagementContext(
            job.request, job.management.pack, operation_horizon=horizon
        ),
    )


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


def test_original_management_slot_stays_charged_until_actual_monotonic_cap(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock, cap_ns=CALL_WINDOW_NS)
            job = with_horizon(job, horizon)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                _, debit, _ = original_lineage(rig, job, frame, horizon)
                original_debits = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
                )
                assert tuple(
                    e
                    for e in original_debits
                    if isinstance(e.record, AiDispatchRecordV2)
                    and e.record.request_id == job.request.request_id
                ) == (debit,)
                (export,) = tuple(
                    (rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json")
                )
                original_export = export.read_bytes()
                document = json.loads(original_export)
                advance = (
                    horizon.deadline_mono_ns - rig.clock.monotonic_ns() - WALL_CLOCK_ALLOWANCE_NS
                )
                assert advance > 0
                rig.clock.advance_ns(advance)
                remaining = horizon.deadline_mono_ns - rig.clock.monotonic_ns()
                assert remaining == WALL_CLOCK_ALLOWANCE_NS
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
                assert export.read_bytes() == original_export
                assert document["boot_id"] == horizon.boot_id == BOOT
                assert document["time_namespace"] == horizon.time_namespace == DOMAIN
                assert document["expires_mono_ns"] == horizon.deadline_mono_ns
                assert document["issued_mono_ns"] <= original_mono < document["expires_mono_ns"]
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                    )
                    == remaining
                )
                after = rig.runtime.budget.view(job.provider_id)
                assert after.hour == before.hour
                assert (
                    tuple(
                        e
                        for e in rig.journal.replay()
                        if isinstance(e.record, AiDispatchRecord | AiDispatchRecordV2)
                    )
                    == original_debits
                )
                assert rig.channel.sent.empty()
                assert not future.done()
                assert after.in_flight == 1, (
                    "UTC deadline released an original monotonic-live management slot"
                )
                rig.clock.advance_ns(remaining)
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=rig.clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
                    )
                    is None
                )
                assert rig.runtime.budget.view(job.provider_id).in_flight == 0
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
