"""Original charged-completion causals on fa34; declared unit DATA only.

The actual owned STATUS/Core/debit/INV3/export/result/journal fixtures supply
all correlation. No provider, native clock/charter custody or financial grant is
claimed. ClockBracketRead is made only from this test clock's live three reads;
no frozen fields, native timestamps, original horizons or raw results are edited.
Production and old43 codec/legacy/PROBE bytes remain unchanged for this baseline.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import TYPE_CHECKING, Literal, Protocol, cast

import pytest

from tests.unit.brain import test_management_runtime as management_data
from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.brain.test_management_slot_publication import (
    BOOT,
    DOMAIN,
    IdentityData,
    horizon_for,
    long_job,
    original_lineage,
    physical_frame,
    retire_unfinished,
    with_horizon,
)
from tests.unit.brain.test_management_v4_union import actual_rows
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit owned-file unit DATA fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV2,
    CheckStatus,
)
from trader_domain.brain_wire import BrainReason, CallCancel, LinkVerb, ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockBracketRead,
    ManualClock,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_management_runtime import ManagementRig
    from trader.agent.brain.management import ManagementReviewDelivery
    from trader.agent.brain.runtime import BrainJob, BrainRuntime, CallReceipt, Session
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import BrainCallResult
    from trader_domain.management_horizon import ManagementOperationHorizonV1


class BracketClockData(ManualClock):
    """A declared clock port over the same live ManualClock, not a native proof."""

    def read_bracket(self) -> ClockBracketRead:
        before = self.monotonic_ns()
        utc = self.now_utc_ns()
        after = self.monotonic_ns()
        return ClockBracketRead(
            monotonic_before_ns=before, host_utc_ns=utc, monotonic_after_ns=after
        )


@pytest.fixture(autouse=True)
def bracket_clock_data(monkeypatch: pytest.MonkeyPatch) -> None:
    # Reuse the complete original rig; only its explicit unit clock constructor
    # supplies the additive real-read method. Production Clock stays untouched.
    monkeypatch.setattr(management_data, "ManualClock", BracketClockData)


class AsyncCompletionPort(Protocol):
    async def receive_completion(
        self, session: Session, result: BrainCallResult
    ) -> CallReceipt | None: ...


async def actual_completion(
    runtime: BrainRuntime, session: Session, result: BrainCallResult
) -> CallReceipt | None:
    """Keep the real original boundary until the additive async audit port exists.

    This selects the actual production boundary, never an admission or result
    substitute. Original source reaches receive and its measured causal assertion.
    """
    if getattr(runtime, "receive_completion", None) is None:
        return runtime.receive(session, result)
    return await cast("AsyncCompletionPort", runtime).receive_completion(session, result)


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


def test_pump_expiry_removes_pending_but_actual_late_result_keeps_one_durable_refusal(
    tmp_path: Path, owned_status_files: Path
) -> None:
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
                debits = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                )
                rig.clock.advance_ns(horizon.deadline_mono_ns - rig.clock.monotonic_ns() + 1)
                # The live injected clock has advanced; wake the original actor,
                # then await its actual Future terminal rather than polling it.
                rig.runtime._wake.set()
                with pytest.raises(RuntimeRefusedError) as expired:
                    await asyncio.wait_for(future, WAIT_S)
                assert expired.value.code in {"MANAGEMENT_HORIZON_REFUSED", "DEADLINE_ELAPSED"}
                assert job.request.request_id not in rig.runtime._pending
                receipt = await actual_completion(rig.runtime, rig.connected.session, native)
                assert receipt is not None, (
                    "actual late result lost its durable correlation after pump expiry"
                )
                assert receipt.result == native
                assert native.model_dump_json() == original_bytes
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.LATE
                (completion,) = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiCallRecordV2)
                    and e.record.request_id == job.request.request_id
                )
                assert completion.record_hash == receipt.journal_hash
                assert isinstance(completion.record, AiCallRecordV2)
                assert completion.record.check is CheckStatus.ABSTAIN
                assert completion.record.body().get("completion_receipt") is not None
                assert (
                    tuple(
                        e
                        for e in rig.journal.replay()
                        if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                    )
                    == debits
                )
                (delivery,) = ManagementReviewResults(rig.journal).pending()
                assert delivery.answer is None
                assert delivery.refusal_reason is BrainReason.LATE
                assert delivery.request_record_hash == lineage[0].record_hash
                assert delivery.dispatch_record_hash == lineage[1].record_hash
                assert delivery.invocation_record_hash == lineage[2].record_hash
                assert delivery.operation_horizon == horizon
                assert rig.channel.sent.empty()
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


def late_delivery(
    journal: BrainJournal,
    job: BrainJob,
    horizon: ManagementOperationHorizonV1,
    lineage: tuple[JournalEntry, JournalEntry, JournalEntry],
    receipt: CallReceipt,
) -> None:
    assert isinstance(receipt.parsed, Abstain)
    assert receipt.parsed.reason is BrainReason.LATE
    (completion,) = tuple(
        e
        for e in journal.replay()
        if isinstance(e.record, AiCallRecordV2) and e.record.request_id == job.request.request_id
    )
    assert completion.record_hash == receipt.journal_hash
    assert completion.record.body().get("completion_receipt") is not None
    (delivery,) = ManagementReviewResults(journal).pending()
    assert delivery.answer is None
    assert delivery.refusal_reason is BrainReason.LATE
    assert delivery.operation_horizon == horizon
    assert delivery.request_record_hash == lineage[0].record_hash
    assert delivery.dispatch_record_hash == lineage[1].record_hash
    assert delivery.invocation_record_hash == lineage[2].record_hash


def test_restart_original_export_is_a_terminal_audit_without_pending_or_recall(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = long_job(rig, 600)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                lineage = actual_rows(rig.journal, job.request.request_id)
                native = rig.answer(job, management_reply(job.request.pack_ref))
                original_native = native.model_dump_json()
                (export,) = tuple(
                    (rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json")
                )
                original_export = export.read_bytes()
                publication = json.loads(original_export)
                assert publication["expires_mono_ns"] < horizon.deadline_mono_ns
                hello, peer_uid = rig.connected.session.hello, rig.connected.session.peer_uid
                clock = rig.clock
            finally:
                await retire_unfinished(rig, job, future)
        clock.advance_ns(publication["expires_mono_ns"] - clock.monotonic_ns() + 1)
        assert (
            horizon.remaining_ns(
                monotonic_ns=clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
            )
            is not None
        )
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            restored = management_owner(journal, clock)
            publisher = AccountContextPublisher(journal, clock, IdentityData())
            restored.bind_invocations(CoreInvocationProducer(journal, clock, publisher=publisher))
            channel = Channel(journal)
            session = restored.attach(peer_uid, hello, channel)
            before = journal.replay()
            try:
                assert not restored._pending
                assert export.read_bytes() == original_export
                assert native.model_dump_json() == original_native
                receipt = await actual_completion(restored, session, native)
                assert receipt is not None, (
                    "authenticated late result with original export was lost after restart"
                )
                assert receipt.result == native
                late_delivery(journal, job, horizon, lineage, receipt)
                assert native.model_dump_json() == original_native
                assert export.read_bytes() == original_export
                assert channel.sent.empty()
                assert tuple(
                    e
                    for e in journal.replay()
                    if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                ) == tuple(
                    e
                    for e in before
                    if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV2))
                )
            finally:
                await restored.close()

    asyncio.run(run())


def test_public_secret_after_core_utc_rollback_keeps_raw_free_actual_completion(
    tmp_path: Path, owned_status_files: Path
) -> None:
    canary = "tvk1.receipt-public-synthetic"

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
                document = loads_strict(management_reply(job.request.pack_ref).encode("ascii"))
                assert isinstance(document, dict)
                text = canonical_bytes({**document, "provider_note": canary}).decode("ascii")
                native = rig.answer(job, text)
                original_native = native.model_dump_json()
                original_sha = canonical_sha256(native.model_dump(mode="python"))
                mono = rig.clock.monotonic_ns()
                rig.clock.step_utc_ns(-(CALL_WINDOW_NS + 1))
                assert rig.clock.monotonic_ns() == mono
                receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None, (
                    "secret result lost safe terminal completion after Core UTC rollback"
                )
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert receipt.result == native
                assert native.model_dump_json() == original_native
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
                assert receipt.parsed.message == "SECRET_IN_OUTPUT"
                (completion,) = tuple(
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiCallRecordV4)
                    and e.record.request_id == job.request.request_id
                )
                assert completion.record_hash == receipt.journal_hash
                assert isinstance(completion.record, AiCallRecordV4)
                assert completion.record.native_result_sha256 == original_sha
                assert completion.record.output_sha256 == native.output_sha256
                assert completion.record.body().get("completion_receipt") is not None
                assert (
                    not {"result", "output_json", "check_message"} & completion.record.body().keys()
                )
                physical = b"".join(
                    path.read_bytes() for path in (tmp_path / "journal").glob("*.jsonl")
                )
                assert canary.encode("ascii") not in physical
                assert canonical_bytes(text) not in physical
                (delivery,) = ManagementReviewResults(rig.journal).pending()
                assert delivery.answer is None
                assert delivery.refusal_reason is BrainReason.INVALID_OUTPUT
                assert delivery.request_record_hash == lineage[0].record_hash
                assert delivery.dispatch_record_hash == lineage[1].record_hash
                assert delivery.invocation_record_hash == lineage[2].record_hash
                assert delivery.operation_horizon == horizon
                assert rig.channel.sent.empty()
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


async def pump_checkpoint(runtime: BrainRuntime) -> None:
    """Wake the actual actor and cross one owned event-loop checkpoint, no polling."""
    runtime._wake.set()
    checkpoint: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    asyncio.get_running_loop().call_soon(checkpoint.set_result, None)
    await asyncio.wait_for(checkpoint, WAIT_S)
    assert not runtime._wake.is_set()


def test_pump_retires_the_original_export_cap_while_operation_horizon_is_still_live(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = long_job(rig, 600)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                pending = rig.runtime._pending[job.request.request_id]
                publication = pending.publication
                assert publication is not None
                assert pending.invocation is frame
                exported = rig.context_root / publication.context_ref
                original_export = exported.read_bytes()
                document = json.loads(original_export)
                assert publication.expires_mono_ns == document["expires_mono_ns"]
                assert publication.context_sha256 == hashlib.sha256(original_export).hexdigest()
                assert publication.expires_mono_ns < horizon.deadline_mono_ns
                before = rig.journal.replay()
                rig.clock.advance_ns(publication.expires_mono_ns - rig.clock.monotonic_ns() + 1)
                assert (
                    horizon.remaining_ns(
                        monotonic_ns=rig.clock.monotonic_ns(), boot_id=BOOT, time_namespace=DOMAIN
                    )
                    is not None
                )
                assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
                await pump_checkpoint(rig.runtime)
                assert future.done(), (
                    "original exported call cap expired but pump kept its Future alive until H"
                )
                with pytest.raises(RuntimeRefusedError) as expired:
                    await future
                assert expired.value.code in {"MANAGEMENT_HORIZON_REFUSED", "DEADLINE_ELAPSED"}
                assert job.request.request_id not in rig.runtime._pending
                assert rig.journal.replay() == before
                assert exported.read_bytes() == original_export
                if not rig.channel.sent.empty():
                    cancellation = rig.channel.sent.get_nowait()
                    assert cancellation.verb is LinkVerb.CALL_CANCEL
                    assert isinstance(cancellation.body, CallCancel)
                    assert cancellation.body.request_id == job.request.request_id
                assert rig.channel.sent.empty()
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


def test_live_original_export_survives_utc_pump_before_receipt_inside_aal_allowance(
    tmp_path: Path, owned_status_files: Path
) -> None:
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
                publication = rig.runtime._pending[job.request.request_id].publication
                assert publication is not None
                advance = (
                    publication.expires_mono_ns - rig.clock.monotonic_ns() - WALL_CLOCK_ALLOWANCE_NS
                )
                assert advance > 0
                rig.clock.advance_ns(advance)
                remaining = publication.expires_mono_ns - rig.clock.monotonic_ns()
                assert remaining == WALL_CLOCK_ALLOWANCE_NS
                native = rig.answer(job, management_reply(job.request.pack_ref))
                original_native = native.model_dump_json()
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
                rig.clock.step_utc_ns(step)
                assert rig.clock.monotonic_ns() < publication.expires_mono_ns
                assert rig.runtime.budget.view(job.provider_id).hour == before.hour
                await pump_checkpoint(rig.runtime)
                assert not future.done(), (
                    "UTC pump retired an actual mono-live call inside AAL stability",
                    None if future.cancelled() else future.exception(),
                )
                assert job.request.request_id in rig.runtime._pending
                assert rig.runtime._pending[job.request.request_id].publication is publication
                receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert native.model_dump_json() == original_native
                delivery, physical = accepted_delivery(rig, job, native, receipt, horizon, lineage)
                retained.append((rig.clock, delivery, physical))
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
    clock, delivery, entries = retained[0]
    unchanged_replay(tmp_path, clock, delivery, entries)
