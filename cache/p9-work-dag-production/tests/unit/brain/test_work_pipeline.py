"""Actual Core WORK pipeline over explicit keyless unit DATA.

The existing STATUS/admin/AccountBook/queue/debit/publisher/journal owners run
normally. The source START, boot/domain, clock, runner channel and runner result
are declared unit DATA, not native custody, provider execution, a market Cycle
producer, charter approval, readiness, a vote or financial authority. Real test
files/stat/fsync use the existing owned-directory fixture. No protected HOME,
credential or bootstrap file is accessed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing_data
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_management_completion_receipt import BracketClockData
from tests.unit.brain.test_original_timing_runtime import (
    WAIT_S,
    Channel,
    Rig,
    frame_before_terminal,
)
from tests.unit.brain.test_runtime import TREE
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in real-file mechanics with declared unit custody.
from tests.unit.service.test_brain_account_context import IdentityData
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer, RuntimeRefusedError
from trader.agent.brain.timing import deadline_at_exchange
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader_domain.brain_catalog import Role
from trader_domain.brain_invocation import (
    CALL_EXPORT_MAX_LIFETIME_NS,
    InvocationIntent,
    read_call_export,
)
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecordV2,
    AiCallRecordV5,
    AiDispatchRecordV4,
    AiInvocationRecordV4,
    CheckStatus,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
    JournalEntry,
    RecordKind,
    WorkCheckedCompletionV1,
    WorkDeclaredRecordV1,
    WorkRefusedCompletionV1,
    read_entry,
    work_call_export,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
    LinkFrame,
    LinkVerb,
    WorkCallCancelV2,
    WorkCallRequestV2,
    WorkCallResultV2,
    WorkInvocationV2,
    decode_frame,
    encode_frame,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.brain_work import (
    DispatchBindingV2,
    DispatchDefinitionV2,
    WorkDefinitionV1,
    WorkGraphV1,
    WorkItemV1,
    dispatch_id_of,
    work_id_of,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import WALL_CLOCK_ALLOWANCE_NS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_pack import EvidencePack


@dataclass(frozen=True)
class DeclaredWork:
    pack: EvidencePack
    source: JournalEntry
    graph: WorkGraphV1
    declaration: JournalEntry
    requests: tuple[WorkCallRequestV2, ...]


def declare(
    rig: Rig, *, child: bool = False, original_remaining_ns: int | None = None
) -> DeclaredWork:
    """Use actual owned observation plus one explicit existing 600s policy DATA cut."""
    pack = packs.evidence_pack()
    route = rig.runtime.forecast_routes()[0]
    origin = rig.runtime.observe_timing()
    assert origin.exchange_ms is not None
    cycle_policy = CyclePolicySnapshotV1(
        enabled=True,
        symbols=tuple(sorted(row.symbol for row in pack.symbols)),
        cycle_offset_s=30,
        forecast_deadline_s=600,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    deadline = deadline_at_exchange(
        origin, origin.exchange_ms + cycle_policy.forecast_deadline_s * 1000
    )
    source = rig.journal.append(
        CycleStartedRecordV3(
            at_utc_ns=rig.clock.now_utc_ns(),
            cycle_id=packs.CYCLE,
            boundary_exch_ms=packs.AS_OF_MS,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=cycle_policy.symbols,
            providers=(P,),
            horizons_s=cycle_policy.horizons_s,
            pool_min_ok=1,
            started=origin,
            forecast_deadline=deadline,
            original_cycle_policy=cycle_policy,
        )
    )
    scope_deadline = (
        deadline.deadline_utc_ns
        if original_remaining_ns is None
        else rig.clock.now_utc_ns() + original_remaining_ns
    )
    compiled = compile_forecast_call(route, packs.CYCLE, pack, scope_deadline, 0, None)
    original_request = compiled.prepared.outbound_request()
    scope = rig.runtime.capture_work_scope(
        P,
        Role.FORECASTER,
        source_record_hash=source.record_hash,
        deadline_utc_ns=scope_deadline,
    )
    root_definition = WorkDefinitionV1(
        v=1, scope=scope, parent_work_id=None, role=Role.FORECASTER, specialty="coordinator"
    )
    root = WorkItemV1(v=1, work_id=work_id_of(root_definition), definition=root_definition)
    items: tuple[WorkItemV1, ...] = (root,)
    for specialty in ("liquidity", "volume") if child else ("liquidity",):
        worker_definition = WorkDefinitionV1(
            v=1,
            scope=scope,
            parent_work_id=root.work_id,
            role=Role.SCREENER,
            specialty=specialty,
        )
        items += (
            WorkItemV1(v=1, work_id=work_id_of(worker_definition), definition=worker_definition),
        )
    graph = WorkGraphV1(v=1, coordinator_work_id=root.work_id, items=items)
    declaration = rig.runtime.declare_work(graph, source_record_hash=source.record_hash)
    requests = []
    for item in items[1:]:
        call_definition = DispatchDefinitionV2(
            v=2,
            work=item,
            model_id=original_request.model_id,
            output_schema_id=original_request.output_schema_id,
            prompt_sha256=canonical_sha256(
                (original_request.system_text, original_request.user_text)
            ),
            round_no=0,
            attempt=0,
        )
        binding = DispatchBindingV2(
            v=2, request_id=dispatch_id_of(call_definition), definition=call_definition
        )
        requests.append(
            WorkCallRequestV2(
                scope_kind="WORK",
                declaration_record_hash=declaration.record_hash,
                binding=binding,
                request_id=binding.request_id,
                cycle_id=scope.cycle_id,
                role=item.definition.role,
                purpose=CallPurpose.DECISION,
                output_schema_id=call_definition.output_schema_id,
                pack_sha256=pack.content_sha256(),
                pack_ref=pack.pack_ref,
                system_text=original_request.system_text,
                user_text=original_request.user_text,
                model_id=call_definition.model_id,
                account_id=scope.account_id,
                deadline_utc_ns=scope.deadline_utc_ns,
            )
        )
    return DeclaredWork(pack, source, graph, declaration, tuple(requests))


async def issued(
    rig: Rig, declared: DeclaredWork, request: WorkCallRequestV2
) -> tuple[asyncio.Future[CallReceipt], WorkInvocationV2]:
    future = rig.runtime.submit_v2(
        declared.graph,
        request.binding,
        request=request,
        pack=declared.pack,
        invocation=InvocationIntent.forecast(),
    )
    planned = [
        e
        for e in rig.journal.replay()
        if isinstance(e.record, AiCallPlannedRecordV2)
        and e.record.request.request_id == request.request_id
    ]
    assert len(planned) == 1
    assert isinstance(planned[0].record, AiCallPlannedRecordV2)
    assert planned[0].record.request == request
    frame = await frame_before_terminal(rig.channel.sent, future)
    assert frame.verb is LinkVerb.WORK_INVOKE_V2
    assert isinstance(frame.body, WorkInvocationV2)
    assert frame.body.request == request
    return future, frame.body


def answer(
    rig: Rig,
    frame: WorkInvocationV2,
    pack: EvidencePack,
    *,
    mode: Literal["normal", "secret", "cancelled"] = "normal",
) -> WorkCallResultV2:
    """Construct external runner-result DATA with exact actual frame/account/hash bindings."""
    text = json.dumps(packs.forecast_answer(pack))
    if mode == "secret":
        text = json.dumps({"comment": "tvk1-public-work-canary"})
    cancelled = mode == "cancelled"
    return WorkCallResultV2(
        request_id=frame.request.request_id,
        scope_kind="WORK",
        context=frame.context,
        outcome=CallOutcome.ABSTAIN if cancelled else CallOutcome.OK,
        reason=BrainReason.CANCELLED if cancelled else None,
        detail_code=None,
        provider_id=P,
        account_id=frame.request.account_id,
        model=frame.request.model_id,
        model_reported=frame.request.model_id,
        cli_version=rig.connected.session.hello.cli_version,
        output_json=None if cancelled else text,
        output_sha256=None if cancelled else hashlib.sha256(text.encode()).hexdigest(),
        started_utc_ns=rig.clock.now_utc_ns(),
        received_utc_ns=rig.clock.now_utc_ns(),
        latency_ms=0,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=None,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )


def work_rows(rig: Rig) -> tuple[JournalEntry, ...]:
    return tuple(e for e in rig.journal.replay() if isinstance(e.record, AiDispatchRecordV4))


def rebound(
    request: WorkCallRequestV2, *, work: WorkItemV1 | None = None, user_text: str | None = None
) -> WorkCallRequestV2:
    text = request.user_text if user_text is None else user_text
    member = request.binding.definition.work if work is None else work
    definition = DispatchDefinitionV2.model_validate(
        {
            **request.binding.definition.model_dump(mode="python"),
            "work": member,
            "prompt_sha256": canonical_sha256((request.system_text, text)),
        },
        strict=True,
    )
    binding = DispatchBindingV2(v=2, request_id=dispatch_id_of(definition), definition=definition)
    return WorkCallRequestV2.model_validate(
        {
            **request.model_dump(mode="python"),
            "request_id": binding.request_id,
            "binding": binding,
            "role": member.definition.role,
            "user_text": text,
        },
        strict=True,
    )


def original_export(
    rig: Rig, declared: DeclaredWork, frame: WorkInvocationV2, context_root: Path
) -> tuple[JournalEntry, JournalEntry]:
    """Read the real published file and check its actual original graph/plan/debit joins."""
    request = frame.request
    entries = rig.journal.replay()
    debit = next(
        e
        for e in entries
        if isinstance(e.record, AiDispatchRecordV4) and e.record.request_id == request.request_id
    )
    invoked = next(
        e
        for e in entries
        if isinstance(e.record, AiInvocationRecordV4) and e.record.request_id == request.request_id
    )
    assert isinstance(debit.record, AiDispatchRecordV4)
    assert isinstance(invoked.record, AiInvocationRecordV4)
    assert isinstance(declared.declaration.record, WorkDeclaredRecordV1)
    assert debit.record.call_window == frame.call_window == invoked.record.call_window
    assert debit.record.declaration_record_hash == declared.declaration.record_hash
    assert frame.context.work_declared_record_hash == declared.declaration.record_hash
    assert frame.context.request_sha256 == request_sha256(request)
    assert frame.context.expected_charter_sha256 == debit.record.charter_sha256
    assert (
        frame.call_window.expires_mono_ns
        <= declared.declaration.record.operation_window.expires_mono_ns
    )
    planned = next(e for e in entries if e.record_hash == debit.record.planned_record_hash)
    assert isinstance(planned.record, AiCallPlannedRecordV2)
    assert planned.record.request == request
    assert (
        entries.index(declared.declaration)
        < entries.index(planned)
        < entries.index(debit)
        < entries.index(invoked)
    )
    digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
    raw = (context_root / "calls" / f"{frame.context.call_id}.{digest}.json").read_bytes()
    document = read_call_export(raw)
    publication = rig.runtime._pending[request.request_id].publication
    assert publication is not None
    assert document == work_call_export(declared.declaration, debit, invoked, publication)
    assert document["request_id"] == request.request_id
    assert publication.context_sha256 == hashlib.sha256(raw).hexdigest()
    return debit, invoked


def test_actual_declared_members_use_one_original_queue_debit_export_and_no_votes(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)
    saved: tuple[JournalEntry, ...] = ()

    async def run() -> None:
        nonlocal saved
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig, child=True)
            assert rig.channel.sent.empty()
            assert isinstance(declared.declaration.record, WorkDeclaredRecordV1)
            original = declared.declaration.record
            assert (
                original.operation_window.expires_mono_ns - original.operation_window.issued_mono_ns
                > CALL_EXPORT_MAX_LIFETIME_NS
            )
            assert (
                WorkGraphV1.model_validate_json(declared.graph.model_dump_json()) == declared.graph
            )
            for request in declared.requests:
                future, frame = await issued(rig, declared, request)
                debit, invoked = original_export(rig, declared, frame, owned_status_files)
                native = answer(rig, frame, declared.pack)
                receipt = await rig.runtime.receive_completion(rig.connected.session, native)
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                completed = next(
                    e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(completed.record, AiCallRecordV5)
                assert completed.record.invocation_record_hash == invoked.record_hash
                assert completed.record.dispatch_record_hash == debit.record_hash
                assert isinstance(completed.record.completion, WorkCheckedCompletionV1)
                assert completed.record.completion.check is CheckStatus.PARSED
                assert completed.record.completion.result == native
                assert read_entry(completed.line()) == completed
                before_duplicate = rig.journal.replay()
                assert await rig.runtime.receive_completion(rig.connected.session, native) is None
                assert rig.journal.replay() == before_duplicate
                with pytest.raises(RuntimeRefusedError, match="WORK_REQUEST_ALREADY_EXISTS"):
                    rig.runtime.submit_v2(
                        declared.graph,
                        request.binding,
                        request=request,
                        pack=declared.pack,
                        invocation=InvocationIntent.forecast(),
                    )
            assert len(work_rows(rig)) == len(declared.requests)
            assert (
                rig.runtime.budget.view(P).hour == len(declared.requests) + 1
            )  # Existing real PROBE.
            assert rig.runtime.budget.view(P).in_flight == 0
            assert not any(
                e.record.kind
                in {
                    RecordKind.PREDICTION,
                    RecordKind.POOL,
                    RecordKind.CANDIDATE,
                    RecordKind.DECISION,
                }
                for e in rig.journal.replay()
            )
            before_repeat = rig.journal.replay()
            assert (
                rig.runtime.declare_work(
                    declared.graph, source_record_hash=declared.source.record_hash
                )
                == declared.declaration
            )
            assert rig.journal.replay() == before_repeat
            assert rig.channel.sent.empty()
            saved = rig.journal.replay()
        with BrainJournal.open(
            tmp_path / "journal", rig.clock, state_digest=provider_state_digest
        ) as reopened:
            restored = {e.record_hash: e.line() for e in reopened.replay()}
            for entry in saved:
                assert restored[entry.record_hash] == entry.line()

    asyncio.run(run())


def test_work_member_dispatch_is_once_and_the_root_requires_its_ordinary_call(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            root = next(
                i for i in declared.graph.items if i.work_id == declared.graph.coordinator_work_id
            )
            root_request = rebound(declared.requests[0], work=root)
            before_root = rig.journal.replay()
            with pytest.raises(RuntimeRefusedError, match="WORK_COORDINATOR_ORDINARY_REQUIRED"):
                rig.runtime.submit_v2(
                    declared.graph,
                    root_request.binding,
                    request=root_request,
                    pack=declared.pack,
                    invocation=InvocationIntent.forecast(),
                )
            assert rig.journal.replay() == before_root
            future, frame = await issued(rig, declared, declared.requests[0])
            changed = rebound(
                frame.request, user_text=frame.request.user_text + "\nExtra public evidence request"
            )
            assert changed.request_id != frame.request.request_id
            before_changed = rig.journal.replay()
            with pytest.raises(RuntimeRefusedError, match="WORK_REQUEST_ALREADY_EXISTS"):
                rig.runtime.submit_v2(
                    declared.graph,
                    changed.binding,
                    request=changed,
                    pack=declared.pack,
                    invocation=InvocationIntent.forecast(),
                )
            assert rig.journal.replay() == before_changed
            assert len(work_rows(rig)) == 1
            native = answer(rig, frame, declared.pack)
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            assert rig.runtime.budget.view(P).hour == 2

    asyncio.run(run())


@pytest.mark.parametrize("movement", ["forward", "rollback"])
def test_original_work_receipt_survives_core_wall_step_after_the_actual_call_frame(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, movement: str
) -> None:
    """Core-only original receipt proof; independent budget/native UTC guards are not waived."""
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            native = answer(rig, frame, declared.pack)
            original_rows = work_rows(rig)
            delta = (
                frame.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
                if movement == "forward"
                else -1
            )
            rig.clock.step_utc_ns(delta)
            assert (
                frame.call_window.issued_mono_ns
                <= rig.clock.monotonic_ns()
                < frame.call_window.expires_mono_ns
            )
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            completed = next(
                e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed, AiCallRecordV5)
            assert isinstance(completed.completion, WorkCheckedCompletionV1)
            assert completed.completion.result == native
            assert completed.completion_receipt.received.host_utc_ns == rig.clock.now_utc_ns()
            assert (
                completed.completion_receipt.publication.expires_mono_ns
                == frame.call_window.expires_mono_ns
            )
            assert work_rows(rig) == original_rows
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_work_dispatch_crosses_original_utc_deadline_only_with_the_original_live_window(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Short Core DATA cap isolates UTC expiry inside actual AAL stability allowance.

    It is not a native/provider minimum-duration or successful execution claim.
    """
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig, original_remaining_ns=WALL_CLOCK_ALLOWANCE_NS // 2)
            request = declared.requests[0]
            assert rig.runtime.budget.view(P).hour == 1
            delta = request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
            assert delta <= WALL_CLOCK_ALLOWANCE_NS
            rig.clock.step_utc_ns(delta)
            assert rig.runtime.budget.view(P).hour == 1
            future, frame = await issued(rig, declared, request)
            assert frame.context.issued_utc_ns == rig.clock.now_utc_ns()
            assert frame.context.issued_utc_ns > frame.context.deadline_utc_ns
            assert frame.context.work_declared_record_hash == declared.declaration.record_hash
            native = answer(rig, frame, declared.pack)
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert len(work_rows(rig)) == 1

    asyncio.run(run())


def test_public_secret_work_completion_is_raw_free_and_does_not_recall(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            native = answer(rig, frame, declared.pack, mode="secret")
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Abstain)
            completed = next(
                e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed, AiCallRecordV5)
            assert isinstance(completed.completion, WorkRefusedCompletionV1)
            assert completed.completion.output_sha256 == native.output_sha256
            assert completed.completion.native_result_sha256 == canonical_sha256(
                native.model_dump(mode="python")
            )
            assert all(b"tvk1-public-work-canary" not in e.line() for e in rig.journal.replay())
            assert len(work_rows(rig)) == 1
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.runtime.forecast_routes() == ()
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_original_call_cap_expires_before_operation_and_late_result_is_terminal_only(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            native = answer(rig, frame, declared.pack)
            assert isinstance(declared.declaration.record, WorkDeclaredRecordV1)
            operation = declared.declaration.record.operation_window
            rig.clock.advance_ns(frame.call_window.expires_mono_ns - rig.clock.monotonic_ns() + 1)
            assert rig.clock.monotonic_ns() < operation.expires_mono_ns
            rig.runtime._wake.set()
            with pytest.raises(RuntimeRefusedError, match="DEADLINE_ELAPSED"):
                await asyncio.wait_for(future, WAIT_S)
            assert frame.request.request_id not in rig.runtime._pending
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is not None
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.LATE
            completed = next(
                e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed, AiCallRecordV5)
            assert isinstance(completed.completion, WorkCheckedCompletionV1)
            assert completed.completion.check is CheckStatus.ABSTAIN
            assert completed.completion.check_reason is BrainReason.LATE
            assert (
                completed.completion_receipt.publication.expires_mono_ns
                == frame.call_window.expires_mono_ns
            )
            before_duplicate = rig.journal.replay()
            assert await rig.runtime.receive_completion(rig.connected.session, native) is None
            assert rig.journal.replay() == before_duplicate
            assert len(work_rows(rig)) == 1
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_reopened_original_export_is_a_terminal_refusal_without_reconstructed_semantics(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            native = answer(rig, frame, declared.pack)
            clock, hello, uid = (
                rig.clock,
                rig.connected.session.hello,
                rig.connected.session.peer_uid,
            )
            debit_hashes = tuple(e.record_hash for e in work_rows(rig))
            await rig.runtime.close()
            with pytest.raises(RuntimeRefusedError, match="CANCEL_REQUESTED"):
                await future
            assert not rig.runtime._pending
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
            session = restarted.attach(uid, hello, channel)
            try:
                assert not restarted._pending
                receipt = await restarted.receive_completion(session, native)
                assert receipt is not None
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.STALE_RESPONSE
                completed = next(
                    e.record for e in journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(completed, AiCallRecordV5)
                assert isinstance(completed.completion, WorkCheckedCompletionV1)
                assert completed.completion.check is CheckStatus.ABSTAIN
                assert completed.completion.result == native
                assert (
                    tuple(
                        e.record_hash
                        for e in journal.replay()
                        if isinstance(e.record, AiDispatchRecordV4)
                    )
                    == debit_hashes
                )
                assert not restarted._pending
                assert channel.sent.empty()
                assert restarted.forecast_routes() == ()
                before_duplicate = journal.replay()
                assert await restarted.receive_completion(session, native) is None
                assert journal.replay() == before_duplicate
            finally:
                await restarted.close()

    asyncio.run(run())


def test_work_cancel_binds_the_actual_call_and_completion_releases_only_its_slot(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            await rig.runtime.cancel(frame.request.request_id)
            cancellation = await asyncio.wait_for(rig.channel.sent.get(), WAIT_S)
            assert cancellation.verb is LinkVerb.WORK_CANCEL_V2
            assert isinstance(cancellation.body, WorkCallCancelV2)
            assert (
                cancellation.body.request_id,
                cancellation.body.declaration_record_hash,
                cancellation.body.call_id,
            ) == (frame.request.request_id, declared.declaration.record_hash, frame.context.call_id)
            with pytest.raises(RuntimeRefusedError, match="CANCEL_REQUESTED"):
                await future
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 1
            native = answer(rig, frame, declared.pack, mode="cancelled")
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is not None
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.CANCELLED
            completed = next(
                e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed, AiCallRecordV5)
            assert isinstance(completed.completion, WorkCheckedCompletionV1)
            assert completed.completion.check is CheckStatus.NOT_CHECKED
            assert completed.completion.result.reason is BrainReason.CANCELLED
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert len(work_rows(rig)) == 1
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_work_external_context_and_closed_verbs_preserve_original_pending_until_matching_result(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            future, frame = await issued(rig, declared, declared.requests[0])
            native = answer(rig, frame, declared.pack)
            encoded = encode_frame(LinkFrame(LinkVerb.WORK_RESULT_V2, native))
            decoded = decode_frame(encoded, accept=frozenset({LinkVerb.WORK_RESULT_V2}))
            assert decoded.body == native
            assert encode_frame(decoded) == encoded
            with pytest.raises(ValueError, match="body is not the model"):
                LinkFrame(LinkVerb.CALL_RESULT, native)
            with pytest.raises(ValidationError):
                BrainCallResult.model_validate_json(native.model_dump_json())
            fields = native.model_dump(mode="python")
            fields["context"] = type(frame.context).model_validate(
                {**frame.context.model_dump(mode="python"), "start_nonce": "f" * 32}, strict=True
            )
            foreign = WorkCallResultV2.model_validate(fields, strict=True)
            assert await rig.runtime.receive_completion(rig.connected.session, foreign) is None
            assert not future.done()
            assert frame.request.request_id in rig.runtime._pending
            assert not any(isinstance(e.record, AiCallRecordV5) for e in rig.journal.replay())
            receipt = await rig.runtime.receive_completion(rig.connected.session, native)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            assert len(work_rows(rig)) == 1

    asyncio.run(run())


def test_missing_actual_bracket_holds_before_work_declaration_or_debit(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            before = rig.runtime.budget.view(P).hour
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                declare(rig)
            assert not any(
                isinstance(
                    e.record,
                    (
                        WorkDeclaredRecordV1,
                        AiCallPlannedRecordV2,
                        AiDispatchRecordV4,
                        AiInvocationRecordV4,
                        AiCallRecordV5,
                    ),
                )
                for e in rig.journal.replay()
            )
            assert rig.runtime.budget.view(P).hour == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_real_prompt_guard_refuses_work_canary_before_raw_plan_and_debit(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = declare(rig)
            request = declared.requests[0]
            text = request.user_text + "\nPublic canary tvk1-work-prompt-only"
            refused = rebound(request, user_text=text)
            before = rig.runtime.budget.view(P).hour
            with pytest.raises(RuntimeRefusedError, match="PROMPT_REFUSED"):
                rig.runtime.submit_v2(
                    declared.graph,
                    refused.binding,
                    request=refused,
                    pack=declared.pack,
                    invocation=InvocationIntent.forecast(),
                )
            assert not work_rows(rig)
            assert not any(
                isinstance(e.record, AiCallPlannedRecordV2) for e in rig.journal.replay()
            )
            assert all(b"tvk1-work-prompt-only" not in e.line() for e in rig.journal.replay())
            assert rig.runtime.budget.view(P).hour == before
            assert rig.channel.sent.empty()

    asyncio.run(run())
