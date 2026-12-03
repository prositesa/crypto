"""Closed ARMING on the original journal/queue using explicit synthetic unit DATA.

The real local journal, publisher files and parser are exercised. No provider is
called and no receipt here claims authenticated Root, financial authority or an
ArmingSheet. Legacy helpers and their defaults are unchanged.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_native_completion_bridge import completion_data
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.brain.test_runtime import TREE
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Explicit original file-custody fixture; no default change.
from trader.agent.brain.budget import ArmingQuota, BudgetRefusedError, CallBudget
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.completion import arming_plan_operation, ordinary_native_binding
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.agent.brain.timing import deadline_at_exchange, deadline_within
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader_domain.arming_output import ArmingOutput, ArmingOutputContext
from trader_domain.brain_arming import ArmingCall, prepare_arming_call
from trader_domain.brain_arming_scope import ArmingBookSelection, ArmingCallScope
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import RoleRouting
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind, read_call_export
from trader_domain.brain_outputs import Abstain, AdvisorV1, Parsed, SchemaMode
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    ArmingOperationRecordV1,
    CheckStatus,
    OriginalDeadlineV1,
    RoutingSnapshotV1,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV2,
    BrainReason,
    CallPurpose,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry

AT = packs.AS_OF_MS * NS_PER_MS + 20 * NS_PER_S


def selection(generation: int = 7) -> ArmingBookSelection:
    return ArmingBookSelection(
        book=RiskBook.PAPER,
        settings_generation=generation,
        settings_record_hash="7" * 64,
        settings_sha256="8" * 64,
    )


def arming_call(
    role: Role = Role.RISK,
    *,
    pack: EvidencePack | None = None,
    account: str = packs.ACCOUNT,
    deadline: int = AT + 150 * NS_PER_S,
    section: dict[str, object] | None = None,
) -> ArmingCall:
    pack = packs.evidence_pack() if pack is None else pack
    request = BrainCallRequest(
        request_id=request_id_of(packs.CYCLE, role, P, 0),
        cycle_id=packs.CYCLE,
        role=role,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.advisor.v1" if role is Role.RISK else "arming.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        system_text="charter",
        user_text="literal original USER",
        model_id=old.MODEL,
        account_id=account,
        deadline_utc_ns=deadline,
    )
    return prepare_arming_call(
        request,
        provider_id=P,
        book=RiskBook.PAPER,
        pack=pack,
        arming_section_document=canonical_bytes(
            {"market": "actual unit DATA"} if section is None else section
        ),
        output_context=ArmingOutputContext(
            pack.pack_ref,
            frozenset({"crp3_breakout_volume"}),
            frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT"}),
            frozenset({"market"}),
        ),
    )


def result(call: ArmingCall, raw: str) -> BrainCallResult:
    return old.call_result(
        request_id=call.request.request_id,
        account_id=call.request.account_id,
        model=call.request.model_id,
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=AT,
        received_utc_ns=AT,
        latency_ms=0,
    )


def final_text(pack: EvidencePack) -> str:
    return json.dumps(
        {
            "schema": "arming.v1",
            "pack_ref": pack.pack_ref,
            "entries": [],
            "excluded": [],
            "disarm_all": True,
            "note": "ملاحظة café",
        },
        ensure_ascii=False,
    )


def test_arming_risk_uses_original_advisor_pack_membership_without_candidate_episode() -> None:
    call = arming_call()
    clock = ManualClock(AT)
    checker = OutputCheck(call.request, call.pack, clock, provider=P, arming=call)
    answer = packs.advisor_answer(call.pack, "RISK")
    parsed = checker.check(result(call, packs.text(answer)))
    assert isinstance(parsed, Parsed)
    assert isinstance(parsed.answer, AdvisorV1)
    assert parsed.answer.symbol == "BTCUSDT"
    assert call.request.role is Role.RISK
    assert call.logical_purpose == "ARMING"


def test_arming_risk_still_rejects_a_symbol_outside_the_actual_market_pack() -> None:
    call = arming_call()
    answer = packs.advisor_answer(call.pack, "RISK")
    answer["symbol"] = "SOLUSDT"  # Present in annex universe, absent from the original market pack.
    checked = OutputCheck(call.request, call.pack, ManualClock(AT), provider=P, arming=call).check(
        result(call, packs.text(answer))
    )
    assert isinstance(checked, Abstain)
    assert checked.reason is BrainReason.INVALID_OUTPUT


def test_only_the_explicit_arming_final_uses_the_closed_parser_and_preserves_utf8_notes() -> None:
    call = arming_call(Role.FINAL)
    parsed = OutputCheck(call.request, call.pack, ManualClock(AT), provider=P, arming=call).check(
        result(call, final_text(call.pack))
    )
    assert isinstance(parsed, ArmingOutput)
    assert parsed.note == "ملاحظة café"
    assert parsed.disarm_all
    with pytest.raises(ValueError, match=r"arming\.v1"):
        OutputCheck(call.request, call.pack, ManualClock(AT), provider=P, symbol="BTCUSDT")


def test_copied_valid_persisted_scope_restores_the_same_original_request() -> None:
    call = arming_call()
    scope = ArmingCallScope.from_call(call, operation_record_hash="a" * 64, selection=selection())
    copied = ArmingCallScope.model_validate_json(scope.model_dump_json(), strict=True)
    restored = copied.restore_call(call.request, provider=P, pack=call.pack)
    assert restored == call
    assert restored.request_sha256 == request_sha256(call.request)
    assert copied.risk_call_record_hash is None
    assert "risk_call_record_hash" not in copied.model_dump(mode="json")


@pytest.mark.parametrize("change", ["provider", "pack", "annex"])
def test_persisted_scope_rejects_a_different_actual_call(change: str) -> None:
    call = arming_call()
    scope = ArmingCallScope.from_call(call, operation_record_hash="a" * 64, selection=selection())
    provider = P
    pack = call.pack
    fields = {name: getattr(call.request, name) for name in BrainCallRequest.model_fields}
    if change == "provider":
        provider = ProviderId.CODEX_CLI
    elif change == "pack":
        pack = packs.evidence_pack(packs.symbol_facts("ETHUSDT", "2500"))
    elif change == "annex":
        fields["user_text"] = "a different original request"
    with pytest.raises(ValueError, match="ARMING_"):
        scope.restore_call(
            BrainCallRequest.model_validate(fields, strict=True), provider=provider, pack=pack
        )


@pytest.mark.parametrize("quota", [ArmingQuota(0, 0), ArmingQuota(6, 2)])
def test_arming_policy_is_explicit_and_does_not_replace_the_original_provider_budget(
    tmp_path: Path, quota: ArmingQuota
) -> None:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "budget"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        missing = CallBudget(journal, clock, policy())
        with pytest.raises(BudgetRefusedError):
            missing.require_arming_policy(P)
        native = CallBudget(journal, clock, policy(), arming_budget={P: quota})
        assert native.require_arming_policy(P) == quota
        assert native.view(P) == missing.view(P)
        assert journal.replay() == ()


@asynccontextmanager
async def ready_arming(
    tmp_path: Path, context_root: Path, current: list[ArmingBookSelection | None]
) -> AsyncIterator[timing.Rig]:
    clock = BracketClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, "forecaster"): old.MODEL, (P, "advisor"): old.MODEL, (P, "final"): old.MODEL},
            prompt_guard=looks_like_prompt_secret,
            output_guard=brain_output_has_secret,
            charter_hash=lambda: "c" * 64,
            arming_selection_reader=lambda: current[0],
            arming_budget={P: ArmingQuota(6, 2)},
        )
        observations = timing.Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            runtime.bind_invocations(
                CoreInvocationProducer(journal, clock, publisher=owner.publisher)
            )
            channel = timing.Channel(journal)
            connected = await owner.connect(channel)
            try:
                await runtime.start()
                probe = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(probe)
                await timing.frame_before_terminal(channel.sent, future)
                runtime.receive(connected.session, connected.answer(clock, probe))
                await asyncio.wait_for(future, timing.WAIT_S)
                yield timing.Rig(runtime, journal, clock, channel, connected, observations)
            finally:
                await runtime.close()


def operation(rig: timing.Rig) -> JournalEntry:
    producer = rig.runtime._invocations
    assert producer is not None
    end = rig.clock.now_utc_ns() // NS_PER_MS + 300_000
    final, window = producer.capture_original_call_window(
        lambda: deadline_at_exchange(rig.runtime.observe_timing(), end),
        observe=rig.runtime.observe_timing,
    )
    pack = packs.evidence_pack()
    return rig.runtime.declare_arming_operation(
        ArmingOperationRecordV1(
            at_utc_ns=rig.clock.now_utc_ns(),
            operation_id=packs.CYCLE,
            selection=selection(),
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            original_call_window=window,
            risk_deadline=deadline_within(final, end - 150_000),
            final_deadline=final,
            original_routing=RoutingSnapshotV1.from_routing(
                RoleRouting({Role.RISK: (P,), Role.FINAL: (P,)})
            ),
        )
    )


def arming_job(
    rig: timing.Rig, opened: JournalEntry, role: Role, risk: JournalEntry | None = None
) -> BrainJob:
    record = opened.record
    assert isinstance(record, ArmingOperationRecordV1)
    deadline = record.risk_deadline if role is Role.RISK else record.final_deadline
    section: dict[str, object] = {"market": "actual unit DATA"}
    if risk is not None:
        assert isinstance(risk.record, AiCallRecordV3)
        section["risk"] = {
            "call_record_hash": risk.record_hash,
            "output_json": risk.record.result.output_json,
        }
    call = arming_call(
        role, account=rig.connected.account, deadline=deadline.deadline_utc_ns, section=section
    )
    scope = ArmingCallScope.from_call(
        call,
        operation_record_hash=opened.record_hash,
        selection=record.selection,
        risk_call_record_hash=None if risk is None else risk.record_hash,
    )
    document = pack_bytes(call.pack)
    plan = AiCallPlannedRecord(
        at_utc_ns=rig.clock.now_utc_ns(),
        provider_id=P,
        request=call.request,
        request_sha256=call.request_sha256,
        prompt_sha256=canonical_sha256((call.request.system_text, call.request.user_text)),
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=opened.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        pack_document=document.decode("ascii"),
        pack_document_sha256=hashlib.sha256(document).hexdigest(),
        material_document=None,
        material_sha256=None,
        schema_mode=SchemaMode.NATIVE,
        max_entry_deviation=Decimal("0.03"),
        arming=scope,
    )
    kind = InvocationKind.RISK if role is Role.RISK else InvocationKind.ARMING
    return BrainJob(
        P,
        call.request,
        None,
        None,
        0,
        0,
        call.pack,
        None,
        invocation=InvocationIntent(kind, probe_only=False),
        plan=plan,
        arming=call,
    )


async def complete(rig: timing.Rig, job: BrainJob, raw: str, context_root: Path) -> JournalEntry:
    future = rig.runtime.submit_arming_job(job)
    frame = await timing.frame_before_terminal(rig.channel.sent, future)
    assert isinstance(frame.body, BrainInvocationV2)
    assert job.plan is not None
    assert job.plan.arming is not None
    raw_payload_sha = hashlib.sha256(raw_call_bytes(frame.body)).hexdigest()
    publication = rig.runtime._pending[job.request.request_id].publication
    assert publication is not None
    assert publication.call_payload_sha256 == raw_payload_sha
    assert publication.context_ref == f"calls/{frame.body.context.call_id}.{raw_payload_sha}.json"
    published = read_call_export((context_root / publication.context_ref).read_bytes())
    assert published["format"] == "brain.account-arming-call-context.v1"
    assert published["arming_operation_record_hash"] == job.plan.arming.operation_record_hash
    planned = next(e for e in rig.journal.replay() if e.record == job.plan)
    assert published["planned_record_hash"] == planned.record_hash
    assert published["request_id"] == job.request.request_id
    assert frame.body.context.arming_operation_record_hash == job.plan.arming.operation_record_hash
    answer = rig.connected.answer(
        rig.clock,
        job,
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    )
    fields = {name: getattr(answer, name) for name in BrainCallResult.model_fields}
    fields["native_completion"] = completion_data(frame.body)
    receipt = rig.runtime.receive(
        rig.connected.session, BrainCallResult.model_validate(fields, strict=True)
    )
    assert receipt is not None
    assert receipt is await asyncio.wait_for(future, timing.WAIT_S)
    row = next(e for e in rig.journal.replay() if e.record_hash == receipt.journal_hash)
    assert isinstance(row.record, AiCallRecordV3)
    assert row.record.result.native_completion is not None
    return row


def test_original_queue_retains_risk_then_final_without_episode_or_decision_substitution(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        current: list[ArmingBookSelection | None] = [selection()]
        async with ready_arming(tmp_path, owned_status_files, current) as rig:
            opened = operation(rig)
            risk_job = arming_job(rig, opened, Role.RISK)
            assert risk_job.pack is not None
            risk = await complete(
                rig,
                risk_job,
                packs.text(packs.advisor_answer(risk_job.pack, "RISK")),
                owned_status_files,
            )
            assert isinstance(risk.record, AiCallRecordV3)
            assert risk.record.check is CheckStatus.PARSED
            final_job = arming_job(rig, opened, Role.FINAL, risk)
            assert final_job.plan is not None
            assert arming_plan_operation(rig.journal.replay(), final_job.plan) == opened.record
            assert final_job.pack is not None
            final = await complete(rig, final_job, final_text(final_job.pack), owned_status_files)
            assert isinstance(final.record, AiCallRecordV3)
            assert final.record.check is CheckStatus.PARSED
            assert final.record.arming is not None
            assert final.record.arming.risk_call_record_hash == risk.record_hash
            debits = [e for e in rig.journal.replay() if isinstance(e.record, AiDispatchRecordV3)]
            assert [e.record.role for e in debits if isinstance(e.record, AiDispatchRecordV3)] == [
                Role.RISK,
                Role.FINAL,
            ]
            for entry in debits:
                assert isinstance(entry.record, AiDispatchRecordV3)
                assert entry.record.episode_id is None
                assert ordinary_native_binding(rig.journal.replay(), entry.record) is not None
            assert rig.runtime.budget.view(P).in_flight == 0

    asyncio.run(run())


@pytest.mark.parametrize("changed", [None, selection(8)])
def test_actual_selection_change_holds_before_any_new_debit_or_send(
    tmp_path: Path, owned_status_files: Path, changed: ArmingBookSelection | None
) -> None:
    async def run() -> None:
        current: list[ArmingBookSelection | None] = [selection()]
        async with ready_arming(tmp_path, owned_status_files, current) as rig:
            opened = operation(rig)
            job = arming_job(rig, opened, Role.RISK)
            before = rig.journal.replay()
            current[0] = changed
            with pytest.raises(RuntimeRefusedError, match="ARMING_HUMAN_SELECTION_CHANGED"):
                rig.runtime.submit_arming_job(job)
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_final_cannot_skip_the_actual_risk_result_or_manufacture_its_reference(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        current: list[ArmingBookSelection | None] = [selection()]
        async with ready_arming(tmp_path, owned_status_files, current) as rig:
            opened = operation(rig)
            before = rig.journal.replay()
            with pytest.raises(ValueError, match="ARMING FINAL needs its actual RISK answer"):
                arming_job(rig, opened, Role.FINAL)
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_original_operation_deadline_cannot_be_renewed_by_another_valid_request(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        current: list[ArmingBookSelection | None] = [selection()]
        async with ready_arming(tmp_path, owned_status_files, current) as rig:
            opened = operation(rig)
            job = arming_job(rig, opened, Role.RISK)
            assert job.plan is not None
            assert job.plan.arming is not None
            old_deadline = job.plan.original_deadline
            extended = OriginalDeadlineV1(
                deadline_utc_ns=old_deadline.deadline_utc_ns + NS_PER_MS,
                deadline_exch_ms=old_deadline.deadline_exch_ms + 1,
                origin=old_deadline.origin,
            )
            call = arming_call(account=rig.connected.account, deadline=extended.deadline_utc_ns)
            scope = ArmingCallScope.from_call(
                call, operation_record_hash=opened.record_hash, selection=selection()
            )
            fields = {name: getattr(job.plan, name) for name in AiCallPlannedRecord.model_fields}
            fields.update(
                request=call.request,
                request_sha256=call.request_sha256,
                prompt_sha256=canonical_sha256((call.request.system_text, call.request.user_text)),
                original_deadline=extended,
                arming=scope,
            )
            plan = AiCallPlannedRecord.model_validate(fields, strict=True)
            before = rig.journal.replay()
            with pytest.raises(RuntimeRefusedError, match="PLANNED_ARMING_OPERATION_REFUSED"):
                rig.runtime.submit_arming_job(
                    replace(job, request=call.request, plan=plan, arming=call)
                )
            assert rig.journal.replay() == before
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_original_eight_symbol_pack_is_not_widened_by_the_larger_arming_universe() -> None:
    symbols = (
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
        "BNBUSDT",
        "XRPUSDT",
        "ADAUSDT",
        "DOGEUSDT",
        "AVAXUSDT",
    )
    pack = packs.evidence_pack(*(packs.symbol_facts(symbol) for symbol in symbols))
    base = arming_call(Role.FINAL, pack=pack)
    fields = {name: getattr(base.request, name) for name in BrainCallRequest.model_fields}
    fields["user_text"] = "literal original USER"
    context = ArmingOutputContext(
        pack.pack_ref,
        frozenset({"crp3_breakout_volume"}),
        frozenset((*symbols, "LTCUSDT", "TRXUSDT")),
        frozenset({"market"}),
    )
    captured = prepare_arming_call(
        BrainCallRequest.model_validate(fields, strict=True),
        provider_id=P,
        book=RiskBook.PAPER,
        pack=pack,
        arming_section_document=canonical_bytes({"market": "actual universe DATA"}),
        output_context=context,
    )
    assert len(captured.pack.symbols) == 8
    assert len(captured.output_context.universe_symbols) == 10
    assert captured.pack.content_sha256() == pack.content_sha256()
    assert captured.request.pack_ref == pack.pack_ref


def test_external_scope_canonical_resource_bound_is_exact_and_never_truncated() -> None:
    limit = 16 * 1024
    overhead = len(canonical_bytes({"padding": ""}))
    document = canonical_bytes({"padding": "x" * (limit - overhead)})
    scope = ArmingCallScope(
        operation_record_hash="a" * 64,
        selection=selection(),
        annex_document=document.decode("ascii"),
    )
    assert len(scope.annex_document.encode("ascii")) == limit
    larger = canonical_bytes({"padding": "x" * (limit - overhead + 1)})
    with pytest.raises(ValueError, match="ARMING_ANNEX_TOO_LARGE"):
        ArmingCallScope(
            operation_record_hash="a" * 64,
            selection=selection(),
            annex_document=larger.decode("ascii"),
        )
