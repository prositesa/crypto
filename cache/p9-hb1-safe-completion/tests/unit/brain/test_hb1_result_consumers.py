"""Closed Core refusals through actual completion and existing consumers; unit DATA only."""

import asyncio
import hashlib
import json
from contextlib import closing
from pathlib import Path

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_result_completion import physical_journal
from tests.unit.brain.test_management_results import DurableIntakeFixture
from tests.unit.brain.test_management_runtime import (
    WAIT_S,
    ManagementRig,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.brain.test_original_timing_consumers import final_entries, performance
from tests.unit.brain.test_original_timing_runtime import ready
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Real STATUS file-custody fixture.
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection, ReadViewRefusedError
from trader.agent.brain.runtime import (
    BrainJob,
    CallReceipt,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader_domain.brain_ensemble import NoDecisionReason, OutcomeKind
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    AiInvocationRecord,
    DecisionRecordV3,
    JournalEntry,
    OutcomeView,
    RecordKind,
)
from trader_domain.brain_wire import BrainReason, ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

CANARY = "tvk1:not-a-key"


async def complete_management_refusal(rig: ManagementRig) -> tuple[BrainJob, CallReceipt]:
    job = management_job(rig.clock, rig.connected.account)
    assert isinstance(job.request, ManagementCallRequest)
    future = rig.runtime.submit_management_review_job(job)
    await rig.frame()
    document = json.loads(management_reply(job.request.pack_ref))
    document["untrusted_note"] = CANARY
    text = json.dumps(document)
    native = rig.answer(job, text)
    receipt = rig.runtime.receive(rig.connected.session, native)
    assert receipt is await asyncio.wait_for(future, WAIT_S)
    assert receipt is not None
    assert receipt.result == native
    return job, receipt


def test_management_core_refusal_replays_once_into_the_existing_durable_intake(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            rig.result_event.clear()
            job, receipt = await complete_management_refusal(rig)
            assert isinstance(job.request, ManagementCallRequest)
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.answer is None
            assert delivery.refusal_reason is BrainReason.INVALID_OUTPUT
            assert delivery.scope == job.request.scope
            assert delivery.result_record_hash == receipt.journal_hash
            assert rig.result_event.is_set()
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert CANARY.encode() not in physical_journal(tmp_path / "journal")
            before = rig.journal.replay()
            with pytest.raises(RuntimeRefusedError) as refused:
                rig.runtime.submit_management_review_job(job)
            assert refused.value.code == "MANAGEMENT_OUTPUT_REFUSED"
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()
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
            try:
                assert event.is_set()
                before = journal.replay()
                with pytest.raises(RuntimeRefusedError) as refused:
                    runtime.submit_management_review_job(job)
                assert refused.value.code == "MANAGEMENT_OUTPUT_REFUSED"
                assert journal.replay() == before
                assert runtime.budget.view(P).hour == 2
                assert runtime.budget.view(P).in_flight == 0
                with closing(
                    DurableIntakeFixture(tmp_path / "intake.sqlite", clock, delivery)
                ) as sink:
                    await asyncio.gather(results.drain(sink), results.drain(sink))
                    (row,) = sink.rows()
                    assert row[:3] == (
                        delivery.delivery_ref,
                        delivery.result_record_hash,
                        job.request.request_id,
                    )
                    assert row[4] == "REFUSED"
                assert results.pending() == (delivery,)
                assert CANARY.encode() not in physical_journal(tmp_path / "journal")
            finally:
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("broken", ["dispatch_hash", "invocation_scope", "deadline", "duplicate"])
def test_management_refusal_requires_its_actual_debit_invocation_and_unique_completion(
    tmp_path: Path, owned_status_files: Path, broken: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            _job, _receipt = await complete_management_refusal(rig)
            entries, clock = rig.journal.replay(), rig.clock
        directory = tmp_path / "broken-journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            completion: AiCallRecordV4 | None = None
            for entry in entries:
                row = entry.record
                if row.kind in {RecordKind.DAY_ANCHOR, RecordKind.CHECKPOINT}:
                    continue
                if isinstance(row, AiCallRecordV4):
                    completion = row
                    if broken == "dispatch_hash":
                        document = row.model_dump(mode="json")
                        document["dispatch_record_hash"] = "f" * 64
                        row = AiCallRecordV4.model_validate_json(
                            canonical_bytes(document), strict=True
                        )
                elif isinstance(row, AiInvocationRecord) and row.context.episode_id is not None:
                    document = row.model_dump(mode="json")
                    context = document["context"]
                    assert isinstance(context, dict)
                    if broken == "invocation_scope":
                        context["scope_record_hash"] = "f" * 64
                    elif broken == "deadline":
                        context["deadline_utc_ns"] = row.context.deadline_utc_ns + 1
                    row = AiInvocationRecord.model_validate_json(
                        canonical_bytes(document), strict=True
                    )
                journal.append(row)
            if broken == "duplicate":
                assert completion is not None
                journal.append(completion)
            with pytest.raises(JournalBrokenError):
                ManagementReviewResults(journal).pending()

    asyncio.run(run())


@pytest.mark.parametrize("unknown", [False, True])
def test_actual_ordinary_core_refusal_is_a_timed_call_count_without_answer_vote_or_latency(
    tmp_path: Path, owned_status_files: Path, unknown: bool
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            assert job.pack is not None
            assert job.plan is not None
            prefix = rig.journal.replay()
            view = BrainReadProjection(prefix)
            future = rig.runtime.submit(job)
            await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            rig.observations.unavailable = unknown
            document = packs.forecast_answer(job.pack)
            forecasts = document["forecasts"]
            assert isinstance(forecasts, list)
            first = forecasts[0]
            assert isinstance(first, dict)
            first["rationale"] = CANARY
            text = json.dumps(document)
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
            receipt = rig.runtime.receive(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            entries = rig.journal.replay()
            completion = next(e.record for e in entries if e.record_hash == receipt.journal_hash)
            assert isinstance(completion, AiCallRecordV4)
            cutoff = completion.received.exchange_ms
            as_of = job.plan.original_deadline.deadline_exch_ms if cutoff is None else cutoff
            result = performance(entries, as_of)
            if unknown:
                assert result.calls == ()
            else:
                assert cutoff is not None
                assert performance(entries, cutoff - 1).calls == ()
                (counter,) = result.calls
                assert counter.calls == 1
                assert counter.answered == 0
                assert counter.parsed == 0
                assert counter.latency is None
                assert counter.failures == ()
                assert counter.check_refusals == ((BrainReason.INVALID_OUTPUT, 1),)
            assert result.rows == ()
            view.extend(entries[len(prefix) :])
            restored = BrainReadProjection(entries)
            assert view.log_view(as_of_ms=as_of) == restored.log_view(as_of_ms=as_of)
            assert view.log_view(as_of_ms=as_of).rows == ()
            assert view.scoreboard_view(as_of_ms=as_of) == restored.scoreboard_view(as_of_ms=as_of)
            assert CANARY.encode() not in physical_journal(tmp_path / "journal")

    asyncio.run(run())


def final_refusal_entries(
    *, unknown: bool = False, wrong_hash: bool = False, keep_vote: bool = False
) -> tuple[JournalEntry, ...]:
    """Strict compiler/ensemble codec DATA; no production charter or native authority."""
    entries = final_entries(unknown_receipt=unknown)
    call, debit, decision = entries[-2].record, entries[-3].record, entries[-1].record
    assert isinstance(call, AiCallRecordV3)
    assert isinstance(debit, AiDispatchRecordV3)
    assert isinstance(decision, DecisionRecordV3)
    assert call.result.output_sha256 is not None
    refused = AiCallRecordV4(
        at_utc_ns=call.at_utc_ns,
        request_id=call.request_id,
        dispatch_record_hash="f" * 64 if wrong_hash else entries[-3].record_hash,
        dispatch=debit,
        core_received_utc_ns=call.at_utc_ns,
        received=call.received,
        result_started_utc_ns=call.result.started_utc_ns,
        result_received_utc_ns=call.result.received_utc_ns,
        output_sha256=call.result.output_sha256,
        native_result_sha256=canonical_sha256(call.result.model_dump(mode="python")),
    )
    prefix = [*entries[:-2], JournalEntry.seal(entries[-3].record_hash, refused)]
    document = decision.model_dump(mode="json")
    if not keep_vote:
        outcome = OutcomeView(
            pack_ref=decision.outcome.pack_ref,
            symbol=decision.outcome.symbol,
            kind=OutcomeKind.NO_DECISION,
            action=None,
            source=None,
            reason=NoDecisionReason.MALFORMED_AI_RESPONSE,
            final=None,
            votes=(),
            blocking=(),
            relieved_by=None,
        )
        document["outcome"] = outcome.model_dump(mode="json")
        document["outcome_sha256"] = canonical_sha256(outcome.model_dump(mode="python"))
    document["final_call_record_hash"] = prefix[-1].record_hash
    decision = DecisionRecordV3.model_validate_json(canonical_bytes(document), strict=True)
    prefix.append(JournalEntry.seal(prefix[-1].record_hash, decision))
    return tuple(prefix)


@pytest.mark.parametrize("unknown", [False, True])
def test_final_core_refusal_tail_and_restart_show_only_bound_no_decision(unknown: bool) -> None:
    entries = final_refusal_entries(unknown=unknown)
    decision = entries[-1].record
    assert isinstance(decision, DecisionRecordV3)
    assert decision.published.exchange_ms is not None
    as_of = decision.published.exchange_ms
    projection = BrainReadProjection(entries[:-1])
    projection.extend(entries[-1:])
    restored = BrainReadProjection(entries)
    view = projection.log_view(as_of_ms=as_of)
    assert view == restored.log_view(as_of_ms=as_of)
    if unknown:
        assert view.rows == ()
    else:
        (row,) = view.rows
        assert isinstance(row.record, DecisionRecordV3)
        assert row.record.outcome.kind is OutcomeKind.NO_DECISION
        assert row.record.outcome.final is None
    assert projection.entry_count == len(entries)


@pytest.mark.parametrize("broken", ["dispatch_hash", "usable_final"])
def test_final_refusal_never_licenses_a_foreign_debit_or_usable_final(broken: str) -> None:
    entries = final_refusal_entries(
        wrong_hash=broken == "dispatch_hash", keep_vote=broken == "usable_final"
    )
    decision = entries[-1].record
    assert isinstance(decision, DecisionRecordV3)
    assert decision.published.exchange_ms is not None
    with pytest.raises(ReadViewRefusedError) as refused:
        BrainReadProjection(entries).log_view(as_of_ms=decision.published.exchange_ms)
    assert refused.value.code == "READ_DECISION_BINDING_REFUSED"
