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

from tests.unit.brain.test_budget import debit as ledger_debit_data
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    ManagementRig,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Actual owned-file unit DATA fixture.
)
from trader.agent.brain.budget import BudgetRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import (
    AccountContextPublisher,
    ContextIdentity,
    raw_call_bytes,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import management_request_id_of, request_id_of
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_records import (
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    JournalEntry,
    ManagementReviewRecordV2,
)
from trader_domain.brain_wire import (
    BrainInvocationV2,
    BrainReason,
    LinkVerb,
    ManagementCallRequest,
    request_sha256,
)
from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    NS_PER_S,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import BrainJob, CallReceipt, InvocationPublication
    from trader.sys.service.brain_account_context import PublishedContext
    from trader_domain.brain_wire import LinkFrame, NativeBrainInvocation
    from trader_domain.clock import ManualClock

BOOT = "01234567-0123-4567-89ab-0123456789ab"
DOMAIN = "kernel-global"
EXISTING_EXPORT_CAP_NS = 300 * NS_PER_S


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


def long_job(rig: ManagementRig, cap_s: int) -> tuple[BrainJob, ManagementOperationHorizonV1]:
    """Reuse the existing400/600s original-H versus300s export contract DATA."""
    job = management_job(rig.clock, rig.connected.account)
    assert job.management is not None
    assert isinstance(job.request, ManagementCallRequest)
    scope = management_scope_of(
        job.management.pack,
        original_request_ref=job.request.scope.original_request_ref,
        deadline_utc_ns=rig.clock.now_utc_ns() + 600 * NS_PER_S,
    )
    request = ManagementCallRequest.model_validate(
        {
            **job.request.model_dump(),
            "scope": scope,
            "cycle_id": scope.review_id,
            "request_id": management_request_id_of(scope.review_id, job.provider_id),
            "deadline_utc_ns": scope.deadline_utc_ns,
        },
        strict=True,
    )
    job = replace(
        job,
        request=request,
        episode_id=scope.episode_id,
        management=PreparedManagementContext(request, job.management.pack),
    )
    horizon = horizon_for(job, rig.clock, cap_ns=cap_s * NS_PER_S)
    return with_horizon(job, horizon), horizon


@pytest.mark.parametrize("cap_s", [400, 600])
def test_successful_publication_is_retained_before_send_with_its_shorter_original_cap(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, cap_s: int
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = long_job(rig, cap_s)
            publications: list[InvocationPublication] = []
            sent: list[NativeBrainInvocation] = []
            publish = AccountContextPublisher.publish_invocation
            send = rig.channel.send

            def observed_publish(
                owner: AccountContextPublisher,
                frame: NativeBrainInvocation,
                dispatch: JournalEntry,
                invocation: JournalEntry,
            ) -> InvocationPublication:
                actual = publish(owner, frame, dispatch, invocation)
                publications.append(actual)
                return actual

            async def observed_send(frame: LinkFrame) -> None:
                if frame.verb is LinkVerb.CALL_INVOKE_V2:
                    assert isinstance(frame.body, BrainInvocationV2)
                    pending = rig.runtime._pending[job.request.request_id]
                    assert pending.invocation is frame.body
                    assert pending.publication is publications[0]
                    sent.append(frame.body)
                await send(frame)

            monkeypatch.setattr(AccountContextPublisher, "publish_invocation", observed_publish)
            monkeypatch.setattr(rig.channel, "send", observed_send)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                assert sent == [frame]
                (publication,) = publications
                exported = (rig.context_root / publication.context_ref).read_bytes()
                doc = json.loads(exported)
                assert publication.context_sha256 == hashlib.sha256(exported).hexdigest()
                assert (
                    publication.call_payload_sha256
                    == hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                )
                assert publication.dispatch_record_hash == frame.context.dispatch_record_hash
                assert publication.invocation_record_hash == next(
                    e.record_hash
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiInvocationRecordV3)
                    and e.record.request_id == job.request.request_id
                )
                assert (publication.boot_id, publication.time_namespace) == (BOOT, DOMAIN)
                assert publication.issued_mono_ns == doc["issued_mono_ns"]
                assert publication.expires_mono_ns == doc["expires_mono_ns"]
                assert (
                    publication.expires_mono_ns - publication.issued_mono_ns
                    == EXISTING_EXPORT_CAP_NS
                )
                assert publication.expires_mono_ns < horizon.deadline_mono_ns
                assert rig.runtime.budget.view(job.provider_id).in_flight == 1
                rig.clock.advance_ns(publication.expires_mono_ns - rig.clock.monotonic_ns())
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=rig.clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
                    )
                    is not None
                )
                assert not future.done()
                assert rig.runtime.budget.view(job.provider_id).in_flight == 0
                assert rig.runtime.budget.view(job.provider_id).hour == 2
                assert (rig.context_root / publication.context_ref).read_bytes() == exported
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


@pytest.mark.parametrize("transition", ["cancel", "detach", "close"])
def test_local_lifetime_end_does_not_release_an_unfinished_original_management_debit(
    tmp_path: Path, owned_status_files: Path, transition: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            future = rig.runtime.submit_management_review_job(job)
            try:
                await physical_frame(rig, future)
                entries = rig.journal.replay()
                if transition == "cancel":
                    await rig.runtime.cancel(job.request.request_id)
                elif transition == "detach":
                    rig.runtime.detach(rig.connected.session)
                else:
                    await rig.runtime.close()
                if transition != "detach":
                    with pytest.raises(RuntimeRefusedError) as refused:
                        await future
                    assert refused.value.code == "CANCEL_REQUESTED"
                else:
                    assert not future.done()
                assert rig.runtime.budget.view(job.provider_id).in_flight == 1
                assert rig.runtime.budget.view(job.provider_id).hour == 2
                assert rig.journal.replay() == entries
                rig.clock.advance_ns(horizon.deadline_mono_ns - rig.clock.monotonic_ns())
                assert rig.runtime.budget.view(job.provider_id).in_flight == 0
                assert rig.runtime.budget.view(job.provider_id).hour == 2
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


class IdentityData:
    """Explicit boot/namespace measurement DATA; no native identity qualification."""

    def __init__(self) -> None:
        self.current = ContextIdentity(BOOT, DOMAIN)
        self.unavailable = False

    def measure(self) -> ContextIdentity:
        if self.unavailable:
            raise OSError("declared unit identity source unavailable")
        return self.current


@pytest.mark.parametrize("fault", ["none", "boot", "namespace", "unavailable", "unbound"])
def test_reopen_without_retained_publication_holds_only_original_horizon_occupation(
    tmp_path: Path, owned_status_files: Path, fault: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = long_job(rig, 600)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                (export,) = tuple(
                    (rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json")
                )
                original_export = export.read_bytes()
                clock = rig.clock
            finally:
                await retire_unfinished(rig, job, future)
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            restored = management_owner(journal, clock)
            identity = IdentityData()
            publisher = AccountContextPublisher(journal, clock, identity)
            restored.bind_invocations(
                CoreInvocationProducer(
                    journal, clock, publisher=None if fault == "unbound" else publisher
                )
            )
            try:
                original = restored.management_review_submission(job.request.request_id)
                assert original is not None
                assert isinstance(original.record, ManagementReviewRecordV2)
                assert original.record.operation_horizon == horizon
                entries = journal.replay()
                clock.advance_ns(EXISTING_EXPORT_CAP_NS)
                assert restored.budget.view(job.provider_id).in_flight == 1
                assert restored.budget.view(job.provider_id).hour == 2
                assert export.read_bytes() == original_export
                with pytest.raises(RuntimeRefusedError) as refused:
                    restored.submit_management_review_job(job)
                assert refused.value.code == "MANAGEMENT_DELIVERY_UNCERTAIN"
                assert journal.replay() == entries
                clock.advance_ns(horizon.deadline_mono_ns - clock.monotonic_ns())
                if fault == "boot":
                    identity.current = ContextIdentity(
                        "11234567-0123-4567-89ab-0123456789ab", DOMAIN
                    )
                elif fault == "namespace":
                    identity.current = ContextIdentity(BOOT, "time:[99]")
                elif fault == "unavailable":
                    identity.unavailable = True
                expected = 0 if fault == "none" else 1
                assert restored.budget.view(job.provider_id).in_flight == expected
                assert restored.budget.view(job.provider_id).hour == 2
                assert journal.replay() == entries
                if fault != "unbound":
                    identity.current, identity.unavailable = ContextIdentity(BOOT, DOMAIN), False
                    assert restored.budget.view(job.provider_id).in_flight == 0
            finally:
                await restored.close()

    asyncio.run(run())


def test_failed_export_keeps_original_charge_without_fabricating_publication(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            publish = AccountContextPublisher._publish

            def unavailable(
                owner: AccountContextPublisher, category: str, name: str, value: dict[str, object]
            ) -> PublishedContext:
                if category == "calls":
                    raise OSError("declared publication failure after original debit/invocation")
                return publish(owner, category, name, value)

            with monkeypatch.context() as patch:
                patch.setattr(AccountContextPublisher, "_publish", unavailable)
                future = rig.runtime.submit_management_review_job(job)
                with pytest.raises(RuntimeRefusedError) as refused:
                    await asyncio.wait_for(future, WAIT_S)
                assert refused.value.code == "DELIVERY_UNCERTAIN"
            pending = rig.runtime._pending[job.request.request_id]
            assert pending.invocation is None
            assert pending.publication is None
            assert rig.channel.sent.empty()
            entries = rig.journal.replay()
            assert len([e for e in entries if isinstance(e.record, AiDispatchRecordV2)]) == 1
            assert (
                len(
                    [
                        e
                        for e in entries
                        if isinstance(e.record, AiInvocationRecordV3)
                        and e.record.request_id == job.request.request_id
                    ]
                )
                == 1
            )
            assert rig.runtime.budget.view(job.provider_id).in_flight == 1
            assert rig.runtime.budget.view(job.provider_id).hour == 2
            rig.clock.advance_ns(horizon.deadline_mono_ns - rig.clock.monotonic_ns())
            assert rig.runtime.budget.view(job.provider_id).in_flight == 0
            assert rig.journal.replay() == entries

    asyncio.run(run())


def test_native_slot_busy_is_terminal_without_a_past_utc_retry_or_another_send(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            first = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(first, rig.clock, cap_ns=CALL_WINDOW_NS)
            first = with_horizon(first, horizon)
            future = rig.runtime.submit_management_review_job(first)
            second_future: asyncio.Future[CallReceipt] | None = None
            second: BrainJob | None = None
            try:
                await physical_frame(rig, future)
                rig.clock.advance_ns(CALL_WINDOW_NS - WALL_CLOCK_ALLOWANCE_NS)
                rig.clock.step_utc_ns(WALL_CLOCK_ALLOWANCE_NS + 1)
                before = rig.runtime.budget.view(first.provider_id)
                assert before.hour == 2
                assert before.in_flight == 1
                with pytest.raises(BudgetRefusedError) as busy:
                    rig.runtime.budget.check_probe_availability(
                        first.provider_id, first.request.account_id
                    )
                assert busy.value.reason is BrainReason.SLOT_BUSY
                assert busy.value.retry_utc_ns is None
                original_debits = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                )
                second = management_job(
                    rig.clock, rig.connected.account, request_ref="recover:17:review:2"
                )
                second = with_horizon(second, horizon_for(second, rig.clock))
                second_future = rig.runtime.submit_management_review_job(second)
                with pytest.raises(RuntimeRefusedError) as denied:
                    await asyncio.wait_for(second_future, WAIT_S)
                assert denied.value.code == BrainReason.SLOT_BUSY.value
                assert second.request.request_id not in rig.runtime._queued
                assert second.request.request_id not in rig.runtime._pending
                assert rig.channel.sent.empty()
                assert (
                    tuple(
                        e
                        for e in rig.journal.replay()
                        if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                    )
                    == original_debits
                )
            finally:
                if second is not None and second_future is not None:
                    await retire_unfinished(rig, second, second_future)
                if future.done() and not future.cancelled():
                    # The unchanged Runtime UTC pump may retire this Future.
                    # That is not native retirement and must not release its debit.
                    original_error = future.exception()
                    assert isinstance(original_error, RuntimeRefusedError)
                    assert original_error.code == "DEADLINE_ELAPSED"
                await retire_unfinished(rig, first, future)

    asyncio.run(run())


def test_unrelated_native_occupation_does_not_remove_a_legacy_provider_retry(
    tmp_path: Path, owned_status_files: Path
) -> None:
    """The second provider row is strict ledger DATA, not a native call/admission."""

    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = long_job(rig, 600)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                (export,) = tuple(
                    (rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json")
                )
                original_export = export.read_bytes()
                publication = json.loads(original_export)
                other = ProviderId.CODEX_CLI
                settings = rig.runtime.settings
                rig.runtime.budget.configure(replace(settings, enabled=settings.enabled | {other}))
                legacy = ledger_debit_data(rig.clock)
                legacy = AiDispatchRecord.model_validate(
                    {
                        **legacy.model_dump(),
                        "provider_id": other,
                        "request_id": request_id_of(
                            legacy.cycle_id, legacy.role, other, legacy.attempt
                        ),
                        "deadline_utc_ns": job.request.deadline_utc_ns,
                    },
                    strict=True,
                )
                rig.journal.append(legacy)
                # Preserve the already composed full registry and its real Q
                # limits. Wait its existing min-gap before the slot verdict.
                gap = settings.budget(other).min_gap_s * NS_PER_S
                assert 0 < gap < publication["expires_mono_ns"] - rig.clock.monotonic_ns()
                rig.clock.advance_ns(gap)
                assert export.read_bytes() == original_export
                assert publication["expires_mono_ns"] < horizon.deadline_mono_ns
                assert rig.clock.monotonic_ns() < publication["expires_mono_ns"]
                native = rig.runtime.budget.view(job.provider_id)
                other_view = rig.runtime.budget.view(other)
                assert native.in_flight == other_view.in_flight == 1
                assert native.in_flight + other_view.in_flight < settings.max_concurrent_calls
                with pytest.raises(BudgetRefusedError) as busy:
                    rig.runtime.budget.check_probe_availability(other, legacy.account_id)
                assert busy.value.reason is BrainReason.SLOT_BUSY
                assert busy.value.retry_utc_ns == legacy.deadline_utc_ns + 1
                assert busy.value.retry_utc_ns > rig.clock.now_utc_ns()
                assert rig.channel.sent.empty()
            finally:
                rig.runtime.budget.configure(rig.runtime.settings)
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
