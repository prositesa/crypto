"""Actual child evidence into one ordinary coordinator; explicit keyless unit DATA.

Uses the existing real queue/journal/publisher and owned STATUS/file fixtures.
START, clock/domain, channel and native answers are declared DATA, not proof of
native execution, market source custody, a completed ForecastPool, extra votes,
readiness or financial authority. Historical child evidence cannot restore a
current coordinator admission. No existing fixture or WORK test is modified.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing_data
from tests.unit.brain import test_work_pipeline as work_data
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_management_completion_receipt import BracketClockData
from tests.unit.brain.test_native_charter_binding_contracts import charter_invocation
from tests.unit.brain.test_original_timing_runtime import (
    WAIT_S,
    Channel,
    Rig,
    frame_before_terminal,
)
from tests.unit.brain.test_runtime import TREE
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in owned-file DATA mechanics.
from tests.unit.service.test_brain_account_context import IdentityData
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import compile_forecast_call, compile_work_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CallReceipt,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import CALL_EXPORT_MAX_LIFETIME_NS, InvocationIntent
from trader_domain.brain_outputs import ForecastV1, Parsed, structured_view
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiCallRecordV5,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CheckStatus,
    CoordinatorWorkEvidenceV1,
    CycleStartedRecordV3,
    JournalEntry,
    RecordKind,
    WorkCheckedCompletionV1,
    WorkDeclaredRecordV1,
    WorkRefusedCompletionV1,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainInvocationV2,
    LinkFrame,
    LinkVerb,
    WorkCallRequestV2,
    WorkInvocationV2,
    encode_frame,
    raw_call_bytes,
)
from trader_domain.brain_work import (
    WorkDefinitionV1,
    WorkGraphV1,
    WorkItemV1,
    work_graph_sha256,
    work_id_of,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class ChildRun:
    evidence: CoordinatorWorkEvidenceV1
    frames: tuple[WorkInvocationV2, ...]
    receipts: tuple[CallReceipt, ...]


async def complete_children(
    rig: Rig,
    declared: work_data.DeclaredWork,
    *,
    final_child: Literal["normal", "secret"] = "normal",
) -> ChildRun:
    """Drive the real finite caller and respond only to its actually emitted frames."""
    original = declared.requests[0]

    def prepare(item: WorkItemV1, evidence: CoordinatorWorkEvidenceV1) -> WorkCallRequestV2:
        assert item.work_id != declared.graph.coordinator_work_id
        assert evidence.declaration_record_hash == declared.declaration.record_hash
        return compile_work_call(
            item,
            declared.declaration.record_hash,
            declared.pack,
            model_id=original.model_id,
            output_schema_id=original.output_schema_id,
            work_evidence=evidence,
        )

    running = asyncio.create_task(
        rig.runtime.run_work(
            declared.graph,
            declaration_record_hash=declared.declaration.record_hash,
            prepare=prepare,
            pack=declared.pack,
            invocation=lambda _item: InvocationIntent.forecast(),
        )
    )
    frames: list[WorkInvocationV2] = []
    receipts: list[CallReceipt] = []
    members = tuple(
        i for i in declared.graph.items if i.work_id != declared.graph.coordinator_work_id
    )
    try:
        for index in range(len(members)):
            sent = await frame_before_terminal(rig.channel.sent, running)
            assert sent.verb is LinkVerb.WORK_INVOKE_V2
            assert isinstance(sent.body, WorkInvocationV2)
            frame = sent.body
            assert frame.request.binding.definition.work in members
            assert all(
                frame.request.request_id != previous.request.request_id for previous in frames
            )
            mode = final_child if index == len(members) - 1 else "normal"
            native = work_data.answer(rig, frame, declared.pack, mode=mode)
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is not None
            frames.append(frame)
            receipts.append(receipt)
        evidence = await asyncio.wait_for(running, WAIT_S)
        return ChildRun(evidence, tuple(frames), tuple(receipts))
    finally:
        if not running.done():
            running.cancel()
            with suppress(asyncio.CancelledError):
                await running


def coordinator_job(
    rig: Rig, declared: work_data.DeclaredWork, evidence: CoordinatorWorkEvidenceV1
) -> BrainJob:
    assert isinstance(declared.source.record, CycleStartedRecordV3)
    source = declared.source.record
    route = rig.runtime.forecast_routes()[0]
    compiled = compile_forecast_call(
        route,
        source.cycle_id,
        declared.pack,
        source.forecast_deadline.deadline_utc_ns,
        0,
        None,
        work_evidence=evidence,
    )
    plan = compiled.plan(
        provider_id=P,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=declared.source.record_hash,
        episode_opened_record_hash=None,
        original_deadline=source.forecast_deadline,
        at_utc_ns=rig.clock.now_utc_ns(),
    )
    assert plan.coordinator_work == evidence
    return BrainJob(
        P,
        plan.request,
        None,
        None,
        0,
        0,
        declared.pack,
        None,
        invocation=InvocationIntent.forecast(),
        plan=plan,
    )


def assert_actual_evidence(rig: Rig, declared: work_data.DeclaredWork, actual: ChildRun) -> None:
    evidence = actual.evidence
    assert evidence.declaration_record_hash == declared.declaration.record_hash
    assert evidence.coordinator_work_id == declared.graph.coordinator_work_id
    assert evidence == rig.runtime.work_evidence(declared.declaration.record_hash)
    material = loads_strict(evidence.material_document.encode("ascii"))
    expected_material = []
    expected_refs = {}
    for frame, receipt in sorted(
        zip(actual.frames, actual.receipts, strict=True),
        key=lambda pair: pair[0].request.binding.definition.work.work_id,
    ):
        assert isinstance(receipt.parsed, Parsed)
        assert isinstance(receipt.parsed.answer, ForecastV1)
        definition = frame.request.binding.definition.work.definition
        structured = structured_view(receipt.parsed.answer)
        expected_material.append(
            {"role": definition.role.value, "specialty": definition.specialty, "answer": structured}
        )
        expected_refs[frame.request.binding.definition.work.work_id] = (
            receipt.journal_hash,
            canonical_sha256(structured),
        )
    assert material == {"workers": expected_material}
    assert canonical_bytes(material).decode("ascii") == evidence.material_document
    assert hashlib.sha256(canonical_bytes(material)).hexdigest() == evidence.material_sha256
    assert {
        ref.work_id: (ref.call_record_hash, ref.structured_sha256) for ref in evidence.children
    } == expected_refs


def coordinator_export(
    rig: Rig,
    declared: work_data.DeclaredWork,
    actual: ChildRun,
    frame: BrainInvocationV2,
    context_root: Path,
) -> JournalEntry:
    """Check the original coordinator's actual plan/debit/context and protected export."""
    original_id = frame.request.request_id
    assert frame.context.work_declared_record_hash is None
    assert frame.context.coordinator_declared_record_hash == declared.declaration.record_hash
    assert frame.context.scope_record_hash == declared.source.record_hash
    entries = rig.journal.replay()
    debit = next(
        e
        for e in entries
        if isinstance(e.record, AiDispatchRecordV3) and e.record.request_id == original_id
    )
    invoked = next(
        e
        for e in entries
        if isinstance(e.record, AiInvocationRecordV3) and e.record.request_id == original_id
    )
    assert isinstance(debit.record, AiDispatchRecordV3)
    assert isinstance(invoked.record, AiInvocationRecordV3)
    assert isinstance(declared.declaration.record, WorkDeclaredRecordV1)
    assert debit.record.coordinator_call_window is not None
    assert debit.record.coordinator_call_window == invoked.record.coordinator_call_window
    window = debit.record.coordinator_call_window
    assert window.expires_mono_ns <= declared.declaration.record.operation_window.expires_mono_ns
    assert window.expires_mono_ns - window.issued_mono_ns <= CALL_EXPORT_MAX_LIFETIME_NS
    plan = next(e for e in entries if e.record_hash == debit.record.planned_record_hash)
    assert isinstance(plan.record, AiCallPlannedRecord)
    assert plan.record.coordinator_work == actual.evidence
    assert entries.index(plan) < entries.index(debit) < entries.index(invoked)
    payload_sha = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
    raw = (context_root / "calls" / f"{frame.context.call_id}.{payload_sha}.json").read_bytes()
    publication = rig.runtime._pending[original_id].publication
    assert publication is not None
    assert publication.context_sha256 == hashlib.sha256(raw).hexdigest()
    assert publication.call_payload_sha256 == payload_sha
    assert publication.dispatch_record_hash == debit.record_hash
    assert publication.invocation_record_hash == invoked.record_hash
    return debit


def test_actual_children_feed_one_original_coordinator_call_and_original_journal_reopens(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)
    saved: tuple[JournalEntry, ...] = ()

    async def run() -> None:
        nonlocal saved
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = work_data.declare(rig, child=True)
            actual = await complete_children(rig, declared)
            assert_actual_evidence(rig, declared, actual)
            assert len(work_data.work_rows(rig)) == len(actual.frames) == 2
            job = coordinator_job(rig, declared, actual.evidence)
            original_id = request_id_of(job.request.cycle_id, Role.FORECASTER, P, 0)
            assert job.request.request_id == original_id
            assert original_id.startswith("req_")
            assert all(f.request.request_id.startswith("req2_") for f in actual.frames)
            user = loads_strict(job.request.user_text.encode("ascii"))
            assert isinstance(user, dict)
            assert user["work_evidence"] == loads_strict(
                actual.evidence.material_document.encode("ascii")
            )
            for ref in actual.evidence.children:
                assert ref.call_record_hash not in job.request.user_text
                assert ref.structured_sha256 not in job.request.user_text
            future = rig.runtime.submit(job)
            sent = await frame_before_terminal(rig.channel.sent, future)
            assert sent.verb is LinkVerb.CALL_INVOKE_V2
            assert isinstance(sent.body, BrainInvocationV2)
            frame = sent.body
            assert frame.request == job.request
            debit = coordinator_export(rig, declared, actual, frame, owned_status_files)
            text = json.dumps(packs.forecast_answer(declared.pack))
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            root_calls = [
                e
                for e in rig.journal.replay()
                if isinstance(e.record, AiCallRecordV3) and e.record.request_id == original_id
            ]
            assert len(root_calls) == 1
            assert isinstance(root_calls[0].record, AiCallRecordV3)
            assert root_calls[0].record.result == native
            assert root_calls[0].record.dispatch_record_hash == debit.record_hash
            assert (
                len([e for e in rig.journal.replay() if isinstance(e.record, AiCallRecordV5)]) == 2
            )
            assert not any(
                e.record.kind in {RecordKind.PREDICTION, RecordKind.POOL, RecordKind.DECISION}
                for e in rig.journal.replay()
            )
            assert (
                rig.runtime.budget.view(P).hour == 4
            )  # One real setup PROBE, two children, one root.
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.channel.sent.empty()
            saved = rig.journal.replay()
        with BrainJournal.open(
            tmp_path / "journal", rig.clock, state_digest=provider_state_digest
        ) as reopened:
            restored = {e.record_hash: e.line() for e in reopened.replay()}
            assert all(restored[e.record_hash] == e.line() for e in saved)

    asyncio.run(run())


def test_reopened_completed_children_supply_only_evidence_without_recall_or_readiness(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = work_data.declare(rig, child=True)
            actual = await complete_children(rig, declared)
            assert_actual_evidence(rig, declared, actual)
            clock, hello, uid = (
                rig.clock,
                rig.connected.session.hello,
                rig.connected.session.peer_uid,
            )
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            restarted = BrainRuntime(
                journal,
                clock,
                policy(),
                {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
                {(P, "forecaster"): old.MODEL},
                prompt_guard=looks_like_prompt_secret,
                output_guard=brain_output_has_secret,
                charter_hash=lambda: "c" * 64,
            )
            publisher = AccountContextPublisher(journal, clock, IdentityData())
            restarted.bind_invocations(CoreInvocationProducer(journal, clock, publisher=publisher))
            channel = Channel(journal)
            restarted.attach(uid, hello, channel)

            def no_prepare(
                _item: WorkItemV1, _evidence: CoordinatorWorkEvidenceV1
            ) -> WorkCallRequestV2:
                pytest.fail("completed original child was recalled")

            try:
                before = journal.replay()
                assert restarted.work_evidence(declared.declaration.record_hash) == actual.evidence
                recovered = await restarted.run_work(
                    declared.graph,
                    declaration_record_hash=declared.declaration.record_hash,
                    prepare=no_prepare,
                    pack=declared.pack,
                    invocation=lambda _item: InvocationIntent.forecast(),
                )
                assert recovered == actual.evidence
                assert journal.replay() == before
                assert not restarted._pending
                assert channel.sent.empty()
                assert restarted.forecast_routes() == ()
            finally:
                await restarted.close()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["call_hash", "root"])
def test_external_evidence_binding_is_refused_before_the_original_root_debit(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = work_data.declare(rig)
            actual = await complete_children(rig, declared)
            fields = actual.evidence.model_dump(mode="python")
            if changed == "call_hash":
                fields["children"] = tuple(
                    type(ref).model_validate(
                        {**ref.model_dump(mode="python"), "call_record_hash": "e" * 64}, strict=True
                    )
                    for ref in actual.evidence.children
                )
            else:
                fields["coordinator_work_id"] = actual.evidence.children[0].work_id
            supplied = CoordinatorWorkEvidenceV1.model_validate(fields, strict=True)
            assert supplied != actual.evidence
            call_kinds = {
                RecordKind.AI_CALL_PLANNED,
                RecordKind.AI_DISPATCH,
                RecordKind.AI_INVOCATION,
                RecordKind.AI_CALL,
            }
            before = tuple(e for e in rig.journal.replay() if e.record.kind in call_kinds)
            job = coordinator_job(rig, declared, supplied)
            with pytest.raises(RuntimeRefusedError, match="WORK_COORDINATOR_BINDING_REFUSED"):
                rig.runtime.submit(job)
            assert tuple(e for e in rig.journal.replay() if e.record.kind in call_kinds) == before
            assert len(work_data.work_rows(rig)) == 1
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.channel.sent.empty()
            with pytest.raises(ValidationError):
                CoordinatorWorkEvidenceV1.model_validate(
                    {**actual.evidence.model_dump(mode="python"), "material_sha256": "0" * 64},
                    strict=True,
                )

    asyncio.run(run())


def test_an_unusable_actual_child_prevents_coordinator_evidence_and_any_root_call(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = work_data.declare(rig, child=True)
            with pytest.raises(RuntimeRefusedError, match="WORK_MEMBER_UNUSABLE"):
                await complete_children(rig, declared, final_child="secret")
            calls = [e.record for e in rig.journal.replay() if isinstance(e.record, AiCallRecordV5)]
            assert len(calls) == 2
            assert (
                sum(
                    isinstance(call.completion, WorkCheckedCompletionV1)
                    and call.completion.check is CheckStatus.PARSED
                    for call in calls
                )
                == 1
            )
            assert sum(isinstance(call.completion, WorkRefusedCompletionV1) for call in calls) == 1
            with pytest.raises(RuntimeRefusedError, match="WORK_MEMBER_UNUSABLE"):
                rig.runtime.work_evidence(declared.declaration.record_hash)
            assert not any(isinstance(e.record, AiCallRecordV3) for e in rig.journal.replay())
            assert all(b"tvk1-public-work-canary" not in e.line() for e in rig.journal.replay())
            assert len(work_data.work_rows(rig)) == 2
            assert rig.runtime.budget.view(P).hour == 3
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_one_hundred_declared_workers_have_distinct_ids_without_extra_execution_or_limits(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """100 declared, zero executed: no account/native/quota admission is inferred."""
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            original = work_data.declare(rig)
            scope = original.graph.items[0].definition.scope
            definition = WorkDefinitionV1(
                v=1,
                scope=scope,
                parent_work_id=None,
                role=Role.FORECASTER,
                specialty="coordinator_many",
            )
            root = WorkItemV1(v=1, work_id=work_id_of(definition), definition=definition)
            children = []
            for index in range(100):
                child_definition = WorkDefinitionV1(
                    v=1,
                    scope=scope,
                    parent_work_id=root.work_id,
                    role=Role.SCREENER,
                    specialty=f"worker_{index}",
                )
                children.append(
                    WorkItemV1(
                        v=1, work_id=work_id_of(child_definition), definition=child_definition
                    )
                )
            graph = WorkGraphV1(v=1, coordinator_work_id=root.work_id, items=(root, *children))
            call_kinds = {
                RecordKind.AI_CALL_PLANNED,
                RecordKind.AI_DISPATCH,
                RecordKind.AI_INVOCATION,
                RecordKind.AI_CALL,
            }
            before_calls = tuple(e for e in rig.journal.replay() if e.record.kind in call_kinds)
            before_budget = rig.runtime.budget.view(P)
            declared = rig.runtime.declare_work(
                graph, source_record_hash=original.source.record_hash
            )
            assert isinstance(declared.record, WorkDeclaredRecordV1)
            assert declared.record.graph == graph
            assert len(children) == len({i.work_id for i in children}) == 100
            reversed_graph = WorkGraphV1(
                v=1, coordinator_work_id=root.work_id, items=tuple(reversed(graph.items))
            )
            assert work_graph_sha256(reversed_graph) == work_graph_sha256(graph)
            before_duplicate = rig.journal.replay()
            assert (
                rig.runtime.declare_work(
                    reversed_graph, source_record_hash=original.source.record_hash
                )
                == declared
            )
            assert rig.journal.replay() == before_duplicate
            requests = tuple(
                compile_work_call(
                    item,
                    declared.record_hash,
                    original.pack,
                    model_id=original.requests[0].model_id,
                    output_schema_id=original.requests[0].output_schema_id,
                )
                for item in children
            )
            assert len({request.request_id for request in requests}) == 100
            assert all(
                (
                    request.role,
                    request.account_id,
                    request.model_id,
                    request.binding.definition.work.definition.scope.provider_id,
                    request.binding.definition.round_no,
                    request.binding.definition.attempt,
                )
                == (Role.SCREENER, scope.account_id, original.requests[0].model_id, P, 0, 0)
                for request in requests
            )
            assert (
                tuple(e for e in rig.journal.replay() if e.record.kind in call_kinds)
                == before_calls
            )
            assert rig.runtime.budget.view(P) == before_budget
            assert rig.channel.sent.empty()
            with pytest.raises(RuntimeRefusedError, match="WORK_MEMBER_UNFINISHED"):
                rig.runtime.work_evidence(declared.record_hash)

    asyncio.run(run())


def test_omitted_work_fields_and_explicit_none_preserve_existing_record_and_frame_bytes() -> None:
    """Existing strict DATA fixtures retain the default wire spelling and historical payloads."""
    samples = old.sample_records()
    planned = samples[RecordKind.AI_CALL_PLANNED]
    assert isinstance(planned, AiCallPlannedRecord)
    explicit_plan = AiCallPlannedRecord.model_validate(
        {**planned.body(), "coordinator_work": None}, strict=True
    )
    assert canonical_bytes(explicit_plan.body()) == canonical_bytes(planned.body())
    assert b'"coordinator_work"' not in canonical_bytes(planned.body())
    dispatched = old.timing_records()[RecordKind.AI_DISPATCH]
    assert isinstance(dispatched, AiDispatchRecordV3)
    explicit_dispatch = AiDispatchRecordV3.model_validate(
        {**dispatched.body(), "coordinator_call_window": None}, strict=True
    )
    assert canonical_bytes(explicit_dispatch.body()) == canonical_bytes(dispatched.body())
    assert b'"coordinator_call_window"' not in canonical_bytes(dispatched.body())
    original = charter_invocation()
    explicit_frame = BrainInvocationV2.model_validate(
        {
            **original.model_dump(mode="python"),
            "context": {
                **original.context.model_dump(mode="python"),
                "work_declared_record_hash": None,
                "coordinator_declared_record_hash": None,
            },
        },
        strict=True,
    )
    encoded = encode_frame(LinkFrame(LinkVerb.CALL_INVOKE_V2, original))
    assert encode_frame(LinkFrame(LinkVerb.CALL_INVOKE_V2, explicit_frame)) == encoded
    assert b'"work_declared_record_hash"' not in encoded
    assert b'"coordinator_declared_record_hash"' not in encoded
