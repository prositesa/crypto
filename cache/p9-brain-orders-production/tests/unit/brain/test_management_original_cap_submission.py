"""Actual Core submission controls over declared short-cap unit DATA.

The original scope/request/cap are compiled once before any management I/O.
Existing owned STATUS/canary/journal/export fixtures supply the actual Core
path; synthetic replies and identity DATA grant no native/provider, financial,
position, clock-source or production-custody authority. The production source
is the immutable 61e264 BEFORE, with no time-guard or budget relaxation.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.management_builders import management_pack, management_request
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_runtime import ManagementRig, management_runtime
from tests.unit.brain.test_management_slot_publication import (
    BOOT,
    DOMAIN,
    horizon_for,
    original_lineage,
    physical_frame,
    retire_unfinished,
    with_horizon,
)
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Same actual owned-file fixture.
)
from trader.agent.brain.runtime import BrainJob, RuntimeRefusedError
from trader.sys.service.brain_account_context import ContextIdentity
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_records import AiInvocationRecordV3, ManagementReviewRecordV2
from trader_domain.brain_wire import BrainInvocationV2, ManagementCallRequest, request_sha256
from trader_domain.clock import WALL_CLOCK_ALLOWANCE_NS

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.management_horizon import ManagementOperationHorizonV1


def short_original_job(
    rig: ManagementRig,
) -> tuple[BrainJob, ManagementOperationHorizonV1]:
    """Compile one original DATA request; this is no production timeout default."""
    cap_ns = WALL_CLOCK_ALLOWANCE_NS // 2
    assert 0 < cap_ns < WALL_CLOCK_ALLOWANCE_NS
    pack = management_pack(as_of_ns=rig.clock.now_utc_ns())
    scope = management_scope_of(
        pack,
        original_request_ref="recover:original-short-cap:1",
        deadline_utc_ns=rig.clock.now_utc_ns() + cap_ns,
    )
    request = management_request(
        pack,
        scope=scope,
        cycle_id=scope.review_id,
        request_id=management_request_id_of(scope.review_id, P),
        deadline_utc_ns=scope.deadline_utc_ns,
        account_id=rig.connected.account,
        model_id=old.MODEL,
    )
    job = BrainJob(
        P,
        request,
        scope.episode_id,
        None,
        0,
        0,
        None,
        None,
        InvocationIntent(InvocationKind.FINAL, probe_only=False),
        PreparedManagementContext(request, pack),
    )
    horizon = horizon_for(job, rig.clock, cap_ns=cap_ns)
    return with_horizon(job, horizon), horizon


def test_submit_forward_utc_inside_aal_keeps_original_cap_and_owned_export(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = short_original_job(rig)
            original_request = job.request
            assert isinstance(original_request, ManagementCallRequest)
            original_request_sha = request_sha256(original_request)
            original_mono = rig.clock.monotonic_ns()
            before = rig.runtime.budget.view(P)
            assert (before.hour, before.in_flight) == (1, 0)
            step = original_request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
            assert 0 < step <= WALL_CLOCK_ALLOWANCE_NS
            rig.clock.step_utc_ns(step)
            assert rig.clock.monotonic_ns() == original_mono
            assert rig.clock.now_utc_ns() > original_request.deadline_utc_ns
            assert (
                horizon.remaining_ns(
                    monotonic_ns=original_mono, boot_id=BOOT, time_namespace=DOMAIN
                )
                == horizon.deadline_mono_ns - original_mono
            )
            # The actual _now/_ledger guards accept this original prefix. This
            # is deliberately narrower than the preserved 150s+1ns RED witness.
            current = rig.runtime.budget.view(P)
            assert (current.hour, current.in_flight) == (before.hour, before.in_flight)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                original, debit, invocation = original_lineage(rig, job, frame, horizon)
                assert isinstance(frame, BrainInvocationV2)
                assert frame.request == original_request
                assert request_sha256(frame.request) == original_request_sha
                assert isinstance(original.record, ManagementReviewRecordV2)
                assert original.record.scope == original_request.scope
                assert original.record.operation_horizon == horizon
                assert original.record.at_utc_ns == rig.clock.now_utc_ns()
                assert isinstance(invocation.record, AiInvocationRecordV3)
                assert frame.context == invocation.record.context
                assert frame.context.deadline_utc_ns == original_request.deadline_utc_ns
                assert frame.context.dispatch_record_hash == debit.record_hash
                after = rig.runtime.budget.view(P)
                assert (after.hour, after.in_flight) == (before.hour + 1, 1)
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


@pytest.mark.parametrize("invalid", ["expired", "reboot"])
def test_invalid_original_domain_leaves_no_scope_record_or_debit(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    invalid: Literal["expired", "reboot"],
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = short_original_job(rig)
            before = rig.journal.replay()
            before_budget = rig.runtime.budget.view(P)
            if invalid == "expired":
                elapsed = horizon.deadline_mono_ns - rig.clock.monotonic_ns() + 1
                assert 0 < elapsed <= WALL_CLOCK_ALLOWANCE_NS
                rig.clock.advance_ns(elapsed)
                rig.clock.step_utc_ns(-elapsed)
                assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
            else:
                # Replace only the declared current external identity reading;
                # the retained original cap and actual publisher stay intact.
                def new_boot(_reader: status_data._IdentityData) -> ContextIdentity:
                    return ContextIdentity("11234567-0123-4567-89ab-0123456789ab", DOMAIN)

                monkeypatch.setattr(status_data._IdentityData, "measure", new_boot)
            current_budget = rig.runtime.budget.view(P)
            assert (current_budget.hour, current_budget.in_flight) == (
                before_budget.hour,
                before_budget.in_flight,
            )
            with pytest.raises(RuntimeRefusedError) as refused:
                rig.runtime.submit_management_review_job(job)
            assert refused.value.code == "MANAGEMENT_HORIZON_REFUSED"
            assert rig.channel.sent.empty()
            # A failed identity/cap check must precede its original scope fsync,
            # not merely precede the debit or transport notification.
            assert rig.journal.replay() == before
            assert rig.runtime.management_review_submission(job.request.request_id) is None
            assert (rig.runtime.budget.view(P).hour, rig.runtime.budget.view(P).in_flight) == (
                before_budget.hour,
                before_budget.in_flight,
            )

    asyncio.run(run())
