"""Actual Core management producer/replay with synthetic STATUS/channel/identity DATA.

No native runner spawn, account sign-in, charter custody or Risk/OMS effect is
claimed. Request/debit/invocation/result rows below come from actual Runtime.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_journal import path_of
from tests.unit.brain.test_management_results import DurableIntakeFixture
from tests.unit.brain.test_management_runtime import (
    WAIT_S,
    ManagementRig,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as canary_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in unit file-custody fixture.
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader_domain import brain_adminwire as aw
from trader_domain import brain_records as r
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    ManagementCallRequest,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import WALL_CLOCK_ALLOWANCE_NS
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from pathlib import Path


def retained_job(rig: ManagementRig) -> tuple[BrainJob, ManagementOperationHorizonV1]:
    job = management_job(rig.clock, rig.connected.account)
    assert isinstance(job.request, ManagementCallRequest)
    assert job.management is not None
    identity = status_data._IdentityData().measure()
    utc, mono = rig.clock.now_utc_ns(), rig.clock.monotonic_ns()
    horizon = ManagementOperationHorizonV1(
        original_request_ref=job.request.scope.original_request_ref,
        issued_utc_ns=utc,
        deadline_utc_ns=job.request.deadline_utc_ns,
        issued_mono_ns=mono,
        deadline_mono_ns=mono + job.request.deadline_utc_ns - utc,
        boot_id=identity.boot_id,
        time_namespace=identity.time_namespace,
    )
    return replace(
        job,
        management=PreparedManagementContext(
            job.request, job.management.pack, operation_horizon=horizon
        ),
    ), horizon


def actual_rows(
    journal: BrainJournal, request_id: str
) -> tuple[r.JournalEntry, r.JournalEntry, r.JournalEntry]:
    entries = journal.replay()
    original = next(
        e
        for e in entries
        if isinstance(e.record, r.ManagementReviewRecordV2) and e.record.request_id == request_id
    )
    debit = next(
        e
        for e in entries
        if isinstance(e.record, r.AiDispatchRecordV2) and e.record.request_id == request_id
    )
    invocation = next(
        e
        for e in entries
        if isinstance(e.record, r.AiInvocationRecordV3) and e.record.request_id == request_id
    )
    assert entries.index(original) < entries.index(debit) < entries.index(invocation)
    return original, debit, invocation


@pytest.mark.parametrize("secret", [None, "tvk1.union-public-synthetic", "same_charter_hash"])
def test_actual_horizon_invocation_completion_and_restart_delivery_are_one_original_call(  # noqa: PLR0915 -- One actual call's durable dispatch/completion/reopen/intake witness.
    tmp_path: Path, owned_status_files: Path, secret: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Deferred reuse avoids the existing completion module -> actual_rows import
    # cycle. These are live unit clock reads, never a receipt/history backfill.
    from tests.unit.brain import test_management_runtime as management_data  # noqa: PLC0415
    from tests.unit.brain.test_management_completion_receipt import BracketClockData  # noqa: PLC0415

    monkeypatch.setattr(management_data, "ManualClock", BracketClockData)

    async def run() -> None:  # noqa: PLR0915 -- Keep the complete same-call lifetime and its cleanup observable together.
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = retained_job(rig)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            assert isinstance(frame, BrainInvocationV2)
            original, debit, invocation = actual_rows(rig.journal, request.request_id)
            assert isinstance(original.record, r.ManagementReviewRecordV2)
            assert isinstance(debit.record, r.AiDispatchRecordV2)
            assert isinstance(invocation.record, r.AiInvocationRecordV3)
            assert original.record.operation_horizon == horizon
            assert frame.request == request
            assert frame.context == invocation.record.context
            assert frame.context.start_nonce == rig.connected.session.hello.start_nonce
            assert frame.context.scope_record_hash == original.record_hash
            assert frame.context.dispatch_record_hash == debit.record_hash
            assert frame.context.expected_charter_sha256 == debit.record.charter_sha256
            assert rig.runtime.budget.view(P).hour == 2
            text = management_reply(request.pack_ref)
            canary = (
                frame.context.expected_charter_sha256 if secret == "same_charter_hash" else secret
            )
            if canary is not None:
                document = loads_strict(text.encode("ascii"))
                assert isinstance(document, dict)
                text = canonical_bytes({**document, "provider_note": canary}).decode("ascii")
            native = rig.answer(job, text)
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert receipt.result == native
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.result_event.is_set()
            completed = next(
                e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            if canary is None:
                assert isinstance(completed.record, r.AiCallRecordV2)
                assert isinstance(receipt.parsed, Parsed)
            else:
                assert isinstance(completed.record, r.AiCallRecordV4)
                assert completed.record.dispatch == debit.record
                assert completed.record.dispatch_record_hash == debit.record_hash
                assert completed.record.output_sha256 == native.output_sha256
                assert completed.record.native_result_sha256 == canonical_sha256(
                    native.model_dump(mode="python")
                )
                assert completed.record.received.exchange_ms is None
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
                assert receipt.parsed.message == "SECRET_IN_OUTPUT"
                assert rig.runtime.forecast_routes() == ()
                physical = b"".join(
                    path.read_bytes() for path in (tmp_path / "journal").glob("*.jsonl")
                )
                assert canonical_bytes(text) not in physical
                if secret != "same_charter_hash":
                    assert canary.encode("ascii") not in physical
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.request_record_hash == original.record_hash
            assert delivery.dispatch_record_hash == debit.record_hash
            assert delivery.invocation_record_hash == invocation.record_hash
            assert delivery.result_record_hash == receipt.journal_hash
            assert delivery.operation_horizon == horizon
            assert (delivery.answer is None) == (canary is not None)
            assert delivery.refusal_reason is (
                BrainReason.INVALID_OUTPUT if canary is not None else None
            )
            clock = rig.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            results = ManagementReviewResults(journal)
            assert results.pending() == (delivery,)
            runtime = management_owner(journal, clock)
            runtime.bind_invocations(CoreInvocationProducer(journal, clock))
            event = asyncio.Event()
            runtime.bind_management_result_event(event)
            before = journal.replay()
            try:
                assert event.is_set()
                assert runtime.forecast_routes() == ()
                if secret is None:
                    replay = await runtime.submit_management_review_job(job)
                    assert replay.journal_hash == delivery.result_record_hash
                else:
                    with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_OUTPUT_REFUSED"):
                        runtime.submit_management_review_job(job)
                assert journal.replay() == before
                assert runtime.budget.view(P).hour == 2
                assert runtime.budget.view(P).in_flight == 0
                sink = DurableIntakeFixture(tmp_path / "intake.sqlite", clock, delivery)
                try:
                    await results.drain(sink)
                    await results.drain(sink)
                    assert len(sink.rows()) == 1
                    assert sink.rows()[0][0:3] == (
                        delivery.delivery_ref,
                        delivery.result_record_hash,
                        delivery.request_id,
                    )
                    assert sink.rows()[0][-1] == ("REFUSED" if secret is not None else "RE_STUDY")
                finally:
                    sink.close()
            finally:
                await runtime.close()

    asyncio.run(run())


def test_actual_human_secret_probe_retires_only_its_local_index_before_deadline(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with canary_data.rig(tmp_path, owned_status_files) as rig:
            reply = rig.admin.handle(canary_data.canary_request(rig))
            assert isinstance(reply, aw.AdminStateV2)
            assert reply.state == "APPLIED"
            frame = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            assert isinstance(frame.body, BrainInvocationV1)
            issued = rig.owner._calls[canary_data.P]
            assert frame.body.request == issued.job.request
            ordinary = canary_data.answer(rig, frame)
            text = canonical_bytes(
                {"ok": True, "echo": issued.job.probe_echo, "note": "tvk1.human-public-synthetic"}
            ).decode("ascii")
            native = BrainCallResult.model_validate(
                {
                    **ordinary.model_dump(mode="python"),
                    "output_json": text,
                    "output_sha256": hashlib.sha256(text.encode("ascii")).hexdigest(),
                },
                strict=True,
            )
            receipt = rig.runtime.receive(rig.session, native)
            assert receipt is await asyncio.wait_for(issued.future, WAIT_S)
            assert receipt is not None
            assert receipt.result == native
            entries = rig.journal.replay()
            completion = next(e for e in entries if e.record_hash == receipt.journal_hash)
            assert isinstance(completion.record, r.AiCallRecordV4)
            assert completion.record.dispatch.request_id == issued.job.request.request_id
            verdicts = [e.record for e in entries if isinstance(e.record, r.CanaryVerdictRecordV1)]
            assert len(verdicts) == 1
            assert verdicts[0].verdict is r.CanaryVerdict.REJECTED
            assert verdicts[0].call_record_hash == completion.record_hash
            assert rig.clock.now_utc_ns() < issued.job.request.deadline_utc_ns
            target = rig.owner.prepare(canary_data.P)
            assert target.account_id == rig.account
            assert canary_data.P not in rig.owner._calls
            assert rig.journal.replay() == entries
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(canary_data.P).hour == 1
            assert rig.runtime.budget.view(canary_data.P).in_flight == 0
            assert (canary_data.P, rig.account, canary_data.MODEL) not in rig.runtime._canaries
            assert rig.runtime.forecast_routes() == ()
            state = rig.runtime.book.state_record(canary_data.P, rig.account)
            assert state is not None
            assert state.state is r.ProviderBookState.CHECKING

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["boot", "namespace", "elapsed_monotonic"])
def test_actual_clock_owner_refuses_changed_or_elapsed_original_horizon_before_debit(
    tmp_path: Path, owned_status_files: Path, fault: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, horizon = retained_job(rig)
            assert job.management is not None
            assert isinstance(job.request, ManagementCallRequest)
            fields = horizon.model_dump(mode="python")
            if fault == "boot":
                fields["boot_id"] = "11234567-0123-4567-89ab-0123456789ab"
            elif fault == "namespace":
                fields["time_namespace"] = "time:[99]"
            else:
                elapsed = WALL_CLOCK_ALLOWANCE_NS // 2
                fields["deadline_mono_ns"] = horizon.issued_mono_ns + elapsed
                rig.clock.advance_ns(elapsed)
                rig.clock.step_utc_ns(-elapsed)
                assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
            changed = ManagementOperationHorizonV1.model_validate(fields, strict=True)
            held = replace(
                job,
                management=PreparedManagementContext(
                    job.request, job.management.pack, operation_horizon=changed
                ),
            )
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HORIZON_REFUSED"):
                rig.runtime.submit_management_review_job(held)
            assert rig.runtime.budget.view(P).hour == 1
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.channel.sent.empty()
            assert not any(isinstance(e.record, r.AiDispatchRecordV2) for e in rig.journal.replay())
            assert not any(
                isinstance(e.record, r.AiInvocationRecordV3) for e in rig.journal.replay()
            )

    asyncio.run(run())


@pytest.mark.parametrize("unsafe", ["result", "check_message", "output_json"])
def test_actual_core_refusal_codec_has_no_unsafe_model_text_extension(
    tmp_path: Path, owned_status_files: Path, unsafe: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, _ = retained_job(rig)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            native = rig.answer(job, '{"provider_note":"tvk1.union-public-synthetic"}')
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            entry = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
            assert isinstance(entry.record, r.AiCallRecordV4)
            raw = {
                "prev_hash": entry.prev_hash,
                "record_hash": entry.record_hash,
                "record": {**entry.record.body(), unsafe: "public synthetic extra"},
            }
            with pytest.raises(r.ChainError) as refused:
                r.read_entry(canonical_bytes(raw))
            assert refused.value.fault is r.ChainFault.BAD_RECORD

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing_invocation", "charter", "scope", "nonce"])
def test_actual_delivery_requires_its_original_invocation_and_strict_native_context(
    tmp_path: Path, owned_status_files: Path, fault: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, _ = retained_job(rig)
            request_id = job.request.request_id
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            receipt = rig.runtime.receive(
                rig.connected.session,
                rig.answer(job, '{"provider_note":"tvk1.union-public-synthetic"}'),
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert len(ManagementReviewResults(rig.journal).pending()) == 1
            original, debit, invoked = actual_rows(rig.journal, request_id)
            assert isinstance(invoked.record, r.AiInvocationRecordV3)
            context = invoked.record.context.model_dump(mode="python")
            if fault == "nonce":
                raw = {
                    "prev_hash": invoked.prev_hash,
                    "record_hash": invoked.record_hash,
                    "record": {
                        **invoked.record.body(),
                        "context": {**context, "start_nonce": "not-native"},
                    },
                }
                with pytest.raises(r.ChainError) as refused:
                    r.read_entry(canonical_bytes(raw))
                assert refused.value.fault is r.ChainFault.BAD_RECORD
                return
            context["expected_charter_sha256" if fault == "charter" else "scope_record_hash"] = (
                "d" * 64 if fault == "charter" else debit.record_hash
            )
            # External damaged history is test DATA, never a dispatch producer.
            records: list[r.JournalRecord] = []
            for entry in rig.journal.replay():
                row: r.JournalRecord
                if entry.record_hash == invoked.record_hash:
                    if fault == "missing_invocation":
                        continue
                    row = r.AiInvocationRecordV3.model_validate(
                        {**entry.record.body(), "context": context}, strict=True
                    )
                else:
                    row = entry.record
                records.append(row)
            changed: list[r.JournalEntry] = []
            previous = r.GENESIS_HASH
            for row in records:
                entry = r.JournalEntry.seal(previous, row)
                changed.append(entry)
                previous = entry.record_hash
            history_bytes = b"".join(entry.line() + b"\n" for entry in changed)
            assert r.verify_chain(history_bytes.splitlines())
            directory = tmp_path / "external-history"
            directory.mkdir(mode=0o700)
            path = path_of(directory, rig.clock)
            path.write_bytes(history_bytes)
            path.chmod(0o600)
            with (
                BrainJournal.open(
                    directory, rig.clock, state_digest=provider_state_digest
                ) as damaged,
                pytest.raises(JournalBrokenError, match="JOURNAL_BROKEN"),
            ):
                ManagementReviewResults(damaged).pending()
            assert original.record_hash != debit.record_hash

    asyncio.run(run())
