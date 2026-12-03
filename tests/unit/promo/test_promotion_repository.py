"""Synthetic native storage controls; these callbacks establish no actual gate acceptance."""

import asyncio
import threading
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from trader.learn.promote.models import (
    AllocationPolicy,
    CoreAllocationData,
    CoreAuditOwnerSource,
    CoreEvaluationContext,
    CorePromotionEvaluation,
    CorePromotionUnavailable,
    CoreUninitializedPromotionResult,
    CurrentOwnerEvidence,
    NativeOwnerSource,
    ObserveStartInput,
    ObserveStartResult,
    PolicyPin,
    PromotionBundleDecision,
    PromotionBundleResult,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionNiche,
    PromotionParticipantChange,
    PromotionResult,
    PromotionSnapshot,
    PromotionStageAssignment,
    PromotionState,
    PromotionUnavailable,
    SourceDocument,
    SourceKind,
    SourceReference,
    UninitializedPromotionResult,
    decode_promotion_input,
    decode_promotion_result,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.events import Outbox
from trader.store.repos.promotion import (
    PromotionConflictError,
    PromotionEvaluator,
    PromotionRepository,
    PromotionStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_pin import demotion_pin, effective_values
from trader_domain.promo_stage import LiveSubState, Stage

_NOW = 1_000_000_000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_POLICY = AllocationPolicy(
    controlled_live_cap=Decimal("0.1"),
    full_live_cap=Decimal(1),
    champion_share=Decimal("0.5"),
    max_concurrent_challengers=3,
)


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    store = ExecutionStoreRuntime(ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def _source(runtime: ExecutionStoreRuntime) -> PromotionInput:
    payload = {"synthetic_fixture": "repository-only", "family": "family1"}
    sequence = runtime.core_writer.call(
        lambda writer: (
            AuditLog(writer, runtime.clock)
            .append(
                "PROMOTION_SYNTHETIC_SOURCE", payload, AuditContext("SYSTEM", "storage.fixture")
            )
            .sequence
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    return PromotionInput(
        version_id="strategy@v1.0#01234567",
        niche_id="niche1",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref="policy1",
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id="family1",
        candidate_ids=("strategy@v1.0#01234567",),
        sources=(
            SourceReference(
                kind=SourceKind.FAMILY,
                artifact_id="family1",
                audit_sequence=sequence,
                payload_sha256=canonical_sha256(payload),
            ),
        ),
    )


def _hold(
    _writer: WriterConnection,
    snapshot: PromotionSnapshot,
    request: PromotionInput,
    sources: tuple[SourceDocument, ...],
) -> PromotionDecision:
    assert sources[0].action == "PROMOTION_SYNTHETIC_SOURCE"
    state = snapshot.state or PromotionState(
        version_id=request.version_id,
        niche_id=request.niche_id,
        stage=Stage.PAPER,
        stage_entered_ns=request.recorded_ns,
        policy_ref=request.policy_ref,
        allocation_applied=Decimal(1),
        alloc_policy_in_force=_POLICY,
    )
    return PromotionDecision(
        state=state,
        niche=snapshot.niche or PromotionNiche(niche_id=request.niche_id),
        record=PromotionEvaluation(
            version_id=request.version_id,
            from_stage=state.stage,
            requested_stage=Stage.SHADOW,
            stage_after=state.stage,
            trigger=request.trigger,
            policy_ref=request.policy_ref,
            evidence_snapshot_id=request.evidence_snapshot_id,
            rows=(),
            verdict=DeskVerdict.HOLD,
            reason="SYNTHETIC_STORAGE_CONTROL",
        ),
    )


async def _evaluate(
    repository: PromotionRepository,
    request: PromotionInput,
    operation_id: str = "operation1",
) -> PromotionResult:
    result = await repository.evaluate(
        request,
        operation_id=operation_id,
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_hold,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )
    assert isinstance(result, PromotionResult)
    return result


async def _case_test_actual_full_commit_replay_and_new_repository_recovery(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    first = await _evaluate(repository, request)
    assert first.revision == first.niche_revision == 1
    assert first.decision.record.verdict is DeskVerdict.HOLD
    assert await _evaluate(repository, request) == first
    recovered = PromotionRepository(runtime.core_writer)
    assert await recovered.operation("operation1", deadline_ns=_WAIT_NS) == first
    snapshot = await recovered.capture("strategy@v1.0#01234567", "niche1", deadline_ns=_WAIT_NS)
    assert snapshot.state == first.decision.state
    assert snapshot.revision == snapshot.niche_revision == 1
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM promotion_record"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(1,)]
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(0,)]


def test_actual_full_commit_replay_and_new_repository_recovery(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_full_commit_replay_and_new_repository_recovery(runtime))


async def _case_test_stage_assignment_reads_original_stage_and_record_without_writing(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    first = await _evaluate(repository, request)
    before, payload_hash = runtime.core_writer.call(
        lambda writer: (
            AuditLog(writer, runtime.clock).head(),
            writer.query("SELECT payload_hash FROM audit_log WHERE seq=?", (first.audit_sequence,)),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assignment = await repository.stage_assignment(
        request.version_id, "niche1", deadline_ns=_WAIT_NS
    )
    assert assignment is not None
    assert assignment.version_id == first.decision.state.version_id
    assert assignment.niche_id == first.decision.state.niche_id
    assert assignment.stage is Stage.PAPER
    assert assignment.stage_entered_ns == first.decision.state.stage_entered_ns
    assert assignment.revision == first.revision
    assert assignment.current_niche_revision == first.niche_revision
    assert assignment.original_audit_sequence == first.audit_sequence
    assert assignment.payload_sha256 == payload_hash[0][0]
    assert assignment.prm_record_id == first.decision.record.record_id
    assert assignment.observed_utc_ns == _NOW
    assert PromotionStageAssignment.from_bytes(assignment.canonical_bytes()) == assignment
    after = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert after == before


def test_stage_assignment_reads_original_stage_and_record_without_writing(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_stage_assignment_reads_original_stage_and_record_without_writing(runtime))


async def _case_test_stage_assignment_missing_version_has_no_default_or_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository = PromotionRepository(runtime.core_writer)
    before = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert (
        await repository.stage_assignment("missing@v1.0#11111111", "niche1", deadline_ns=_WAIT_NS)
        is None
    )
    after = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert before == after


def test_stage_assignment_missing_version_has_no_default_or_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_stage_assignment_missing_version_has_no_default_or_effect(runtime))


async def _case_test_stage_assignment_joins_latest_niche_to_the_versions_original_record(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    first = await _evaluate(repository, request)
    second_request = request.model_copy(
        update={
            "version_id": "peer@v1.0#22222222",
            "candidate_ids": ("peer@v1.0#22222222", request.version_id),
        }
    )
    second = await repository.evaluate(
        second_request,
        operation_id="peer-operation",
        expected_revision=0,
        expected_niche_revision=1,
        evaluator=_hold,
        deadline_ns=_WAIT_NS,
    )
    assignment = await repository.stage_assignment(
        request.version_id, "niche1", deadline_ns=_WAIT_NS
    )
    assert assignment is not None
    assert assignment.revision == first.revision
    assert assignment.current_niche_revision == second.niche_revision
    assert assignment.original_audit_sequence == first.audit_sequence
    assert assignment.prm_record_id == first.decision.record.record_id


def test_stage_assignment_joins_latest_niche_to_the_versions_original_record(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_stage_assignment_joins_latest_niche_to_the_versions_original_record(runtime)
    )


async def _case_test_stage_assignment_refuses_contradictory_original_metadata(
    runtime: ExecutionStoreRuntime, missing: str
) -> None:
    """Native malformed-row fixture; no in-process publisher or authority is fabricated."""
    request = _source(runtime)

    def seed(writer: WriterConnection) -> None:
        with writer.transaction():
            audit = AuditLog(writer, runtime.clock)
            document = SourceDocument(
                reference=request.sources[0],
                action="PROMOTION_SYNTHETIC_SOURCE",
                actor="SYSTEM",
                payload_json=canonical_bytes(
                    audit.payload(request.sources[0].audit_sequence)
                ).decode("ascii"),
            )
            decision = _hold(
                writer,
                PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None),
                request,
                (document,),
            )
            result = PromotionResult(
                operation_id="malformed-storage-fixture",
                input_id=request.input_id,
                revision=1,
                niche_revision=1,
                decision=decision,
                audit_sequence=audit.head().sequence + 1,
            )
            head = audit.append_pending(
                "PROMOTION_EVALUATED",
                {
                    "promotion_input": request.model_dump(mode="python"),
                    "promotion_result": result.model_dump(mode="python"),
                },
                AuditContext("SYSTEM", "PromotionDesk"),
            )
            writer.execute(
                "INSERT INTO promotion_state(version_id,revision,state_json,audit_seq) "
                "VALUES(?,?,?,?)",
                (
                    request.version_id,
                    1,
                    decision.state.canonical_bytes().decode("ascii"),
                    head.sequence,
                ),
            )
            if missing != "niche":
                writer.execute(
                    "INSERT INTO promotion_niche(niche_id,revision,niche_json,audit_seq) "
                    "VALUES(?,?,?,?)",
                    (
                        request.niche_id,
                        1,
                        decision.niche.canonical_bytes().decode("ascii"),
                        head.sequence,
                    ),
                )
            if missing != "record":
                record_id = (
                    "prm_00000000000000000000000000"
                    if missing == "record_binding"
                    else decision.record.record_id
                )
                assert record_id != decision.record.record_id or missing != "record_binding"
                writer.execute(
                    "INSERT INTO promotion_record(operation_id,record_id,version_id,request_sha256,"
                    "input_json,result_json,audit_seq) VALUES(?,?,?,?,?,?,?)",
                    (
                        result.operation_id,
                        record_id,
                        request.version_id,
                        canonical_sha256({"synthetic_fixture": "malformed-metadata"}),
                        request.canonical_bytes().decode("ascii"),
                        result.canonical_bytes().decode("ascii"),
                        head.sequence,
                    ),
                )

    runtime.core_writer.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    repository = PromotionRepository(runtime.core_writer)
    before = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    with pytest.raises(AuditIntegrityError, match="PROMOTION_ASSIGNMENT"):
        await repository.stage_assignment(
            request.version_id, request.niche_id, deadline_ns=_WAIT_NS
        )
    after = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert after == before


@pytest.mark.parametrize("missing", ["record", "niche", "record_binding"])
def test_stage_assignment_refuses_contradictory_original_metadata(
    runtime: ExecutionStoreRuntime, missing: str
) -> None:
    run_case(_case_test_stage_assignment_refuses_contradictory_original_metadata(runtime, missing))


async def _case_test_stage_assignment_rechecks_the_original_deadline_after_the_clock_read(
    tmp_path: Path,
) -> None:
    class ExpiresAtReceiptClock(ManualClock):
        expire_on_read = False

        def now_utc_ns(self) -> int:
            if self.expire_on_read:
                self.advance_ns(_WAIT_NS)
            return super().now_utc_ns()

    clock = ExpiresAtReceiptClock(_NOW)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    await asyncio.to_thread(
        store.open_writer, core_database_settings(tmp_path), wait_for_dead_holder=True
    )
    try:
        request = _source(store)
        repository = PromotionRepository(store.core_writer)
        await _evaluate(repository, request)
        before = store.core_writer.call(
            lambda writer: AuditLog(writer, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        clock.expire_on_read = True
        with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            await repository.stage_assignment(
                request.version_id, request.niche_id, deadline_ns=_WAIT_NS
            )
        clock.expire_on_read = False
        after = store.core_writer.call(
            lambda writer: AuditLog(writer, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert before == after
    finally:
        clock.expire_on_read = False
        await asyncio.to_thread(store.close)


def test_stage_assignment_rechecks_the_original_deadline_after_the_clock_read(
    tmp_path: Path,
) -> None:
    run_case(
        _case_test_stage_assignment_rechecks_the_original_deadline_after_the_clock_read(tmp_path)
    )


async def _case_test_original_core_file_reopen_recovers_the_same_operation(tmp_path: Path) -> None:
    def opened() -> ExecutionStoreRuntime:
        store = ExecutionStoreRuntime(
            ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        except BaseException:
            store.close()
            raise
        return store

    first_runtime = await asyncio.to_thread(opened)
    try:
        request = _source(first_runtime)
        first = await _evaluate(PromotionRepository(first_runtime.core_writer), request)
    finally:
        await asyncio.to_thread(first_runtime.close)
    restarted = await asyncio.to_thread(opened)
    try:
        repository = PromotionRepository(restarted.core_writer)
        assert await repository.operation("operation1", deadline_ns=_WAIT_NS) == first
        assert await _evaluate(repository, request) == first
        original, later = restarted.core_writer.call(
            lambda writer: (
                AuditLog(writer, restarted.clock).payload(first.audit_sequence),
                writer.query(
                    "SELECT action,component FROM audit_log WHERE seq>? ORDER BY seq LIMIT 2",
                    (first.audit_sequence,),
                ),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert canonical_bytes(original["promotion_result"]) == first.canonical_bytes()
        assert later == [("SQLITE_STARTUP_GRADE", "execution.store.startup")]
        assignment = await repository.stage_assignment(
            request.version_id, "niche1", deadline_ns=_WAIT_NS
        )
        assert assignment is not None
        assert assignment.stage is first.decision.state.stage
        assert assignment.original_audit_sequence == first.audit_sequence
        assert assignment.prm_record_id == first.decision.record.record_id
    finally:
        await asyncio.to_thread(restarted.close)


def test_original_core_file_reopen_recovers_the_same_operation(tmp_path: Path) -> None:
    run_case(_case_test_original_core_file_reopen_recovers_the_same_operation(tmp_path))


async def _case_test_reopened_legacy_live_alias_keeps_original_bytes_and_has_no_extra_transition(
    tmp_path: Path,
) -> None:
    def opened() -> ExecutionStoreRuntime:
        store = ExecutionStoreRuntime(
            ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        except BaseException:
            store.close()
            raise
        return store

    def legacy(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        held = _hold(writer, snapshot, original, sources)
        return PromotionDecision(
            state=held.state.model_copy(
                update={
                    "stage": Stage.FULL_LIVE,
                    "sub_state": LiveSubState.ACTIVE,
                    "stage_entered_ns": _NOW - 1,
                    "persistence_count": 3,
                    "previous_counted_ns": _NOW - 1,
                }
            ),
            niche=held.niche,
            record=held.record.model_copy(
                update={
                    "from_stage": Stage.FULL_LIVE,
                    "requested_stage": Stage.FULL_LIVE,
                    "stage_after": Stage.FULL_LIVE,
                }
            ),
        )

    first_runtime = await asyncio.to_thread(opened)
    try:
        request = _source(first_runtime)
        first = await PromotionRepository(first_runtime.core_writer).evaluate(
            request,
            operation_id="legacy",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=legacy,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(first, PromotionResult)
        original_bytes = first.canonical_bytes()
    finally:
        await asyncio.to_thread(first_runtime.close)
    restarted = await asyncio.to_thread(opened)
    try:
        repository = PromotionRepository(restarted.core_writer)
        recovered = await repository.operation("legacy", deadline_ns=_WAIT_NS)
        assert isinstance(recovered, PromotionResult)
        assert recovered.canonical_bytes() == original_bytes
        assert recovered.decision.state.stage is Stage.FULL_LIVE
        assignment = await repository.stage_assignment(
            request.version_id, "niche1", deadline_ns=_WAIT_NS
        )
        assert assignment is not None
        assert assignment.stage is Stage.FULL_LIVE
        assert assignment.stage_entered_ns == first.decision.state.stage_entered_ns

        def normalized(
            _writer: WriterConnection,
            snapshot: PromotionSnapshot,
            original: PromotionInput,
            _sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision:
            assert snapshot.state is not None
            assert snapshot.niche is not None
            return PromotionDecision(
                state=snapshot.state.model_copy(update={"stage": Stage.CONTROLLED_LIVE}),
                niche=snapshot.niche,
                record=first.decision.record.model_copy(
                    update={
                        "from_stage": Stage.CONTROLLED_LIVE,
                        "stage_after": Stage.CONTROLLED_LIVE,
                        "requested_stage": Stage.CONTROLLED_LIVE,
                        "evidence_snapshot_id": original.evidence_snapshot_id,
                    }
                ),
            )

        derived = await repository.evaluate(
            request,
            operation_id="canonical-hold",
            expected_revision=1,
            expected_niche_revision=1,
            evaluator=normalized,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(derived, PromotionResult)
        state = derived.decision.state
        assert derived.decision.record.verdict is DeskVerdict.HOLD
        assert state.stage is Stage.CONTROLLED_LIVE
        assert state.sub_state is LiveSubState.ACTIVE
        assert state.stage_entered_ns == state.previous_counted_ns == _NOW - 1
        assert state.persistence_count == 3
        assert state.allocation_applied == first.decision.state.allocation_applied
        assert restarted.core_writer.call(
            lambda writer: writer.query(
                "SELECT operation_id FROM stage_history ORDER BY audit_seq"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [("legacy",)]
        assert Outbox(restarted.core_writer).read(after=0, limit=1) == ()
        again = await repository.operation("legacy", deadline_ns=_WAIT_NS)
        assert again is not None
        assert again.canonical_bytes() == original_bytes
    finally:
        await asyncio.to_thread(restarted.close)


def test_reopened_legacy_live_alias_keeps_original_bytes_and_has_no_extra_transition(
    tmp_path: Path,
) -> None:
    run_case(
        _case_test_reopened_legacy_live_alias_keeps_original_bytes_and_has_no_extra_transition(
            tmp_path
        )
    )


async def _case_test_typed_notice_is_bound_to_its_own_original_audit_and_emitted_once(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)

    def promoted(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        held = _hold(writer, snapshot, original, sources)
        return PromotionDecision(
            state=held.state.model_copy(update={"stage": Stage.SHADOW}),
            niche=held.niche,
            record=held.record.model_copy(
                update={"stage_after": Stage.SHADOW, "verdict": DeskVerdict.PROMOTE}
            ),
        )

    async def consume() -> PromotionResult:
        result = await repository.evaluate(
            request,
            operation_id="operation1",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=promoted,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(result, PromotionResult)
        return result

    result = await consume()
    assert await consume() == result
    events = Outbox(runtime.core_writer).read(after=0, limit=1)
    assert len(events) == 1
    assert events[0].kind == "STRATEGY_PROMOTION"
    assert events[0].payload["template_id"] == "notify.strategy_promotion.ar"
    notice_fields = events[0].payload["fields"]
    assert isinstance(notice_fields, dict)
    assert notice_fields["strategy_id"] == "strategy"
    assert result.decision.state.version_id == "strategy@v1.0#01234567"
    assert events[0].audit_sequence == result.audit_sequence + 1


def test_typed_notice_is_bound_to_its_own_original_audit_and_emitted_once(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_typed_notice_is_bound_to_its_own_original_audit_and_emitted_once(runtime))


async def _case_test_exact_operation_replay_refuses_changed_input_and_both_stale_revisions(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    await _evaluate(repository, request)
    changed = request.model_copy(update={"policy_ref": "policy2"})
    with pytest.raises(PromotionConflictError, match="OPERATION_INPUT_CHANGED"):
        await _evaluate(repository, changed)
    with pytest.raises(PromotionConflictError, match="VERSION_OR_NICHE_CHANGED"):
        await _evaluate(repository, request, "operation2")
    with pytest.raises(PromotionConflictError, match="VERSION_OR_NICHE_CHANGED"):
        await repository.evaluate(
            request,
            operation_id="operation2",
            expected_revision=1,
            expected_niche_revision=0,
            evaluator=_hold,
            deadline_ns=_WAIT_NS,
        )


def test_exact_operation_replay_refuses_changed_input_and_both_stale_revisions(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_exact_operation_replay_refuses_changed_input_and_both_stale_revisions(runtime)
    )


async def _case_test_original_source_hash_and_as_of_are_required_before_evaluation(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    source = request.sources[0]
    bad = source.model_copy(update={"payload_sha256": "0" * 64})
    repository = PromotionRepository(runtime.core_writer)
    with pytest.raises(AuditIntegrityError, match="ORIGINAL_SOURCE_HASH_MISMATCH"):
        await _evaluate(repository, request.model_copy(update={"sources": (bad,)}))
    earlier = request.model_copy(update={"recorded_ns": request.recorded_ns - 1})
    with pytest.raises(PromotionStoreError, match="SOURCE_NOT_AVAILABLE_AS_OF"):
        await _evaluate(repository, earlier)
    assert await repository.capture("strategy@v1.0#01234567", "niche1", deadline_ns=_WAIT_NS) == (
        PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )


def test_original_source_hash_and_as_of_are_required_before_evaluation(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_source_hash_and_as_of_are_required_before_evaluation(runtime))


async def _case_test_oversized_original_artifact_is_refused_before_source_decoding(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    payload = {"synthetic_fixture": "x" * 262_144}
    sequence = runtime.core_writer.call(
        lambda writer: (
            AuditLog(writer, runtime.clock)
            .append(
                "PROMOTION_SYNTHETIC_SOURCE", payload, AuditContext("SYSTEM", "storage.fixture")
            )
            .sequence
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    oversized = request.model_copy(
        update={
            "sources": (
                SourceReference(
                    kind=SourceKind.FAMILY,
                    artifact_id="family1",
                    audit_sequence=sequence,
                    payload_sha256=canonical_sha256(payload),
                ),
            )
        }
    )
    repository = PromotionRepository(runtime.core_writer)
    with pytest.raises(PromotionStoreError, match="ORIGINAL_SOURCE_SIZE_REFUSED"):
        await _evaluate(repository, oversized)


def test_oversized_original_artifact_is_refused_before_source_decoding(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_oversized_original_artifact_is_refused_before_source_decoding(runtime))


async def _case_test_existing_deadline_aborts_unverified_audit_history(
    tmp_path: Path, entry_point: str
) -> None:
    class ProgressClock(ManualClock):
        """Synthetic work clock; each budget observation advances one nanosecond."""

        armed = False

        def monotonic_ns(self) -> int:
            if self.armed:
                self.advance_ns(1)
            return super().monotonic_ns()

    clock = ProgressClock(_NOW)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    await asyncio.to_thread(
        runtime.open_writer, core_database_settings(tmp_path), wait_for_dead_holder=True
    )
    try:
        request = _source(runtime)

        def append_history(writer: WriterConnection) -> None:
            with writer.transaction():
                for index in range(24):
                    AuditLog(writer, clock).append_pending(
                        "PROMOTION_SYNTHETIC_HISTORY",
                        {"index": index},
                        AuditContext("SYSTEM", "storage.fixture"),
                    )

        runtime.core_writer.call(append_history, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        repository = PromotionRepository(runtime.core_writer)

        async def consume() -> None:
            if entry_point == "capture":
                await repository.capture("strategy@v1.0#01234567", "niche1", deadline_ns=16)
            elif entry_point == "stage_assignment":
                await repository.stage_assignment(
                    "strategy@v1.0#01234567", "niche1", deadline_ns=16
                )
            elif entry_point == "operation":
                await repository.operation("operation1", deadline_ns=16)
            else:
                await repository.evaluate(
                    request,
                    operation_id="operation1",
                    expected_revision=0,
                    expected_niche_revision=0,
                    evaluator=_hold,
                    deadline_ns=16,
                )

        clock.armed = True
        with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            await consume()
        assert clock.monotonic_ns() < 24
        clock.armed = False
        assert await repository.operation("operation1", deadline_ns=_WAIT_NS) is None
    finally:
        await asyncio.to_thread(runtime.close)


@pytest.mark.parametrize("entry_point", ["capture", "operation", "evaluate", "stage_assignment"])
def test_existing_deadline_aborts_unverified_audit_history(
    tmp_path: Path, entry_point: str
) -> None:
    run_case(_case_test_existing_deadline_aborts_unverified_audit_history(tmp_path, entry_point))


async def _case_test_deadline_after_evaluation_rolls_back_all_records_and_audit(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    before = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).verify(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )

    def expire(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _hold(writer, snapshot, original, sources)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_WAIT_NS)
        return decision

    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await repository.evaluate(
            request,
            operation_id="operation1",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=expire,
            deadline_ns=_WAIT_NS,
        )
    after = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).verify(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert before == after
    assert await repository.operation("operation1", deadline_ns=_WAIT_NS * 2) is None


def test_deadline_after_evaluation_rolls_back_all_records_and_audit(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_deadline_after_evaluation_rolls_back_all_records_and_audit(runtime))


async def _case_test_cancellation_drains_the_original_commit_and_recovery_keeps_its_result(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    entered, release = threading.Event(), threading.Event()

    def held(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        return _hold(writer, snapshot, original, sources)

    task = asyncio.create_task(
        repository.evaluate(
            request,
            operation_id="operation1",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=held,
            deadline_ns=_WAIT_NS,
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    result = await repository.operation("operation1", deadline_ns=_WAIT_NS)
    assert isinstance(result, PromotionResult)
    assert result.decision.record.verdict is DeskVerdict.HOLD


def test_cancellation_drains_the_original_commit_and_recovery_keeps_its_result(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_cancellation_drains_the_original_commit_and_recovery_keeps_its_result(runtime)
    )


def test_codec_refuses_duplicate_json_extra_members_and_incomplete_family() -> None:
    with pytest.raises(ValueError, match="key occurs twice"):
        PromotionSnapshot.from_bytes(b'{"revision":0,"revision":0}')
    with pytest.raises(ValidationError):
        PromotionSnapshot.from_bytes(
            canonical_bytes(
                {"revision": 0, "niche_revision": 0, "state": None, "niche": None, "accepted": True}
            )
        )
    with pytest.raises(ValidationError, match="CANDIDATE_NOT_REGISTERED"):
        PromotionInput(
            version_id="missing@v1.0#11111111",
            niche_id="niche1",
            trigger=EvaluationTrigger.EVAL_INTERVAL,
            gate=Gate.PAPER_TO_SHADOW,
            policy_ref="policy1",
            recorded_ns=_NOW,
            family_id="family1",
            candidate_ids=("other@v1.0#22222222",),
            sources=(
                SourceReference(
                    kind=SourceKind.FAMILY,
                    artifact_id="family1",
                    audit_sequence=1,
                    payload_sha256="0" * 64,
                ),
            ),
        )


def test_promotion_niche_preserves_original_strategy_version_id_grammar() -> None:
    niche = PromotionNiche(
        niche_id="niche1",
        champion_id="strategy@v1.0#01234567",
        challenger_ids=("challenger@v2.1#abcdef01",),
    )
    restored = PromotionNiche.from_bytes(niche.canonical_bytes())
    assert restored.champion_id == "strategy@v1.0#01234567"
    assert restored.challenger_ids == ("challenger@v2.1#abcdef01",)
    with pytest.raises(ValidationError, match="strategy version id"):
        PromotionNiche(niche_id="niche1", champion_id="version1")


def _observe_source(
    runtime: ExecutionStoreRuntime, kind: SourceKind, artifact_id: str
) -> SourceReference:
    payload = {"synthetic_storage_source": kind.value, "artifact_id": artifact_id}

    def append(writer: WriterConnection) -> int:
        return (
            AuditLog(writer, runtime.clock)
            .append(
                "PROMOTION_SYNTHETIC_SOURCE", payload, AuditContext("SYSTEM", "storage.fixture")
            )
            .sequence
        )

    sequence = runtime.core_writer.call(append, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    return SourceReference(
        kind=kind,
        artifact_id=artifact_id,
        audit_sequence=sequence,
        payload_sha256=canonical_sha256(payload),
    )


def _observe_request(runtime: ExecutionStoreRuntime, *, complete: bool) -> ObserveStartInput:
    base = _source(runtime) if complete else None
    sources = [] if base is None else list(base.sources)
    if complete:
        for kind, artifact_id in (
            (SourceKind.STRATEGY, "strategy@v1.0#01234567"),
            (SourceKind.POLICY, "policy1"),
            (SourceKind.OBSERVE_READINESS, "readiness1"),
        ):
            sources.append(_observe_source(runtime, kind, artifact_id))
    return ObserveStartInput(
        version_id="strategy@v1.0#01234567",
        niche_id="niche1",
        policy_ref="policy1",
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id="family1" if complete else None,
        candidate_ids=("strategy@v1.0#01234567",),
        registration_ref="strategy@v1.0#01234567" if complete else None,
        readiness_ref="readiness1" if complete else None,
        sources=tuple(sources),
    )


def _start_observe(
    _writer: WriterConnection,
    snapshot: PromotionSnapshot,
    request: ObserveStartInput,
    sources: tuple[SourceDocument, ...],
) -> PromotionDecision:
    # Storage-only synthetic documents. The actual Core desk owns their real codecs/admission.
    assert snapshot.state is None
    assert {source.reference.kind for source in sources} == {
        SourceKind.FAMILY,
        SourceKind.STRATEGY,
        SourceKind.POLICY,
        SourceKind.OBSERVE_READINESS,
    }
    state = PromotionState(
        version_id=request.version_id,
        niche_id=request.niche_id,
        stage=Stage.OBSERVE,
        stage_entered_ns=request.recorded_ns,
        policy_ref=request.policy_ref,
        allocation_applied=Decimal(1),
        alloc_policy_in_force=_POLICY,
    )
    return PromotionDecision(
        state=state,
        niche=PromotionNiche(niche_id=request.niche_id),
        record=PromotionEvaluation(
            version_id=request.version_id,
            from_stage=Stage.LAB,
            requested_stage=Stage.OBSERVE,
            stage_after=Stage.OBSERVE,
            trigger=request.trigger,
            policy_ref=request.policy_ref,
            evidence_snapshot_id=request.evidence_snapshot_id,
            rows=(),
            verdict=DeskVerdict.PROMOTE,
            reason="SYNTHETIC_OBSERVE_STORAGE_CONTROL",
        ),
    )


async def _case_test_start_observe_persists_a_distinct_real_entry_cut_and_original_receipts(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _observe_request(runtime, complete=True)
    repository = PromotionRepository(runtime.core_writer)
    result = await repository.start_observe(
        request,
        operation_id="observe-start",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_start_observe,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert result.kind == "START_OBSERVE"
    assert result.decision.state.stage is Stage.OBSERVE
    assert result.decision.state.stage_entered_ns == _NOW
    assert result.decision.record.rows == ()  # Bootstrap created no statistical gate PASS.
    assert "gate" not in request.model_dump()
    assert decode_promotion_input(request.canonical_bytes()).canonical_bytes() == (
        request.canonical_bytes()
    )
    assert decode_promotion_result(result.canonical_bytes()).canonical_bytes() == (
        result.canonical_bytes()
    )
    assert (
        await repository.start_observe(
            request,
            operation_id="observe-start",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=_start_observe,
            deadline_ns=_WAIT_NS,
        )
        == result
    )
    assignment = await repository.stage_assignment(
        request.version_id, "niche1", deadline_ns=_WAIT_NS
    )
    assert assignment is not None
    assert assignment.stage is Stage.OBSERVE
    assert assignment.stage_entered_ns == _NOW
    assert assignment.original_audit_sequence == result.audit_sequence
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT from_stage,to_stage FROM stage_history"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [("LAB", "OBSERVE")]


def test_start_observe_persists_a_distinct_real_entry_cut_and_original_receipts(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_start_observe_persists_a_distinct_real_entry_cut_and_original_receipts(runtime)
    )


async def _case_test_uninitialized_hold_is_durable_without_any_invented_state_or_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _observe_request(runtime, complete=False)
    repository = PromotionRepository(runtime.core_writer)

    def unavailable(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        _request: ObserveStartInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionUnavailable:
        assert snapshot.state is None
        assert snapshot.niche is None
        assert not sources
        return PromotionUnavailable(
            reason="ORIGINAL_OWNERS_UNAVAILABLE",
            missing_owners=("family", "policy", "readiness", "registry"),
        )

    result = await repository.start_observe(
        request,
        operation_id="observe-unavailable",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=unavailable,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, UninitializedPromotionResult)
    assert result.revision == result.niche_revision == 0
    assert result.verdict is DeskVerdict.HOLD
    assert result.missing_owners == ("family", "policy", "readiness", "registry")
    assert not {"stage", "state", "decision", "allocation_applied"} & result.model_dump().keys()
    assert runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT (SELECT COUNT(*) FROM promotion_record),"
            "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_niche),"
            "(SELECT COUNT(*) FROM stage_history),(SELECT COUNT(*) FROM evidence_snapshot),"
            "(SELECT COUNT(*) FROM demotion_pin),(SELECT COUNT(*) FROM event_outbox)"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(1, 0, 0, 0, 0, 0, 0)]
    assert await repository.capture(request.version_id, "niche1", deadline_ns=_WAIT_NS) == (
        PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )
    assert (
        await repository.stage_assignment(request.version_id, "niche1", deadline_ns=_WAIT_NS)
        is None
    )
    recovered = PromotionRepository(runtime.core_writer)
    assert await recovered.operation("observe-unavailable", deadline_ns=_WAIT_NS) == result
    assert (
        await recovered.start_observe(
            request,
            operation_id="observe-unavailable",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=unavailable,
            deadline_ns=_WAIT_NS,
        )
        == result
    )
    assert decode_promotion_result(result.canonical_bytes()).canonical_bytes() == (
        result.canonical_bytes()
    )


def test_uninitialized_hold_is_durable_without_any_invented_state_or_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_uninitialized_hold_is_durable_without_any_invented_state_or_effect(runtime))


async def _case_test_start_observe_refuses_a_backdated_assignment_without_partial_records(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _observe_request(runtime, complete=True)
    repository = PromotionRepository(runtime.core_writer)

    def backdated(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: ObserveStartInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _start_observe(writer, snapshot, original, sources)
        return decision.model_copy(
            update={"state": decision.state.model_copy(update={"stage_entered_ns": _NOW - 1})}
        )

    with pytest.raises(PromotionStoreError, match="OBSERVE_ENTRY_CUT_MUST_BE_ACTUAL"):
        await repository.start_observe(
            request,
            operation_id="backdated-observe",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=backdated,
            deadline_ns=_WAIT_NS,
        )
    assert await repository.operation("backdated-observe", deadline_ns=_WAIT_NS) is None
    assert (
        await repository.stage_assignment(request.version_id, "niche1", deadline_ns=_WAIT_NS)
        is None
    )


def test_start_observe_refuses_a_backdated_assignment_without_partial_records(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_start_observe_refuses_a_backdated_assignment_without_partial_records(runtime)
    )


async def _case_test_unavailable_new_policy_preserves_actual_old_state_and_only_resets_persistence(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)

    def prior_passes(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _hold(writer, snapshot, original, sources)
        return decision.model_copy(
            update={"state": decision.state.model_copy(update={"persistence_count": 3})}
        )

    first = await repository.evaluate(
        request,
        operation_id="prior-policy-passes",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=prior_passes,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(first, PromotionResult)
    assert first.decision.state.persistence_count == 3
    changed = request.model_copy(update={"policy_ref": "policy2"})

    def held_new_policy(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        assert snapshot.state is not None
        assert snapshot.niche is not None
        return PromotionDecision(
            state=snapshot.state.model_copy(update={"persistence_count": 0}),
            niche=snapshot.niche,
            record=first.decision.record.model_copy(
                update={
                    "policy_ref": original.policy_ref,
                    "evidence_snapshot_id": original.evidence_snapshot_id,
                    "reason": "CURRENT_POLICY_OWNER_UNAVAILABLE",
                }
            ),
        )

    held = await repository.evaluate(
        changed,
        operation_id="new-policy-unavailable",
        expected_revision=1,
        expected_niche_revision=1,
        evaluator=held_new_policy,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(held, PromotionResult)
    assert held.decision.record.policy_ref == "policy2"
    assert held.decision.state == first.decision.state.model_copy(update={"persistence_count": 0})
    assert held.decision.state.policy_ref == "policy1"
    assert held.decision.niche == first.decision.niche


def test_unavailable_new_policy_preserves_actual_old_state_and_only_resets_persistence(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_unavailable_new_policy_preserves_actual_old_state_and_only_resets_persistence(
            runtime
        )
    )


_CHAMPION = "champion@v1.0#abcdef01"
_CANDIDATE = "strategy@v1.0#01234567"


async def _handover_fixture(
    runtime: ExecutionStoreRuntime,
) -> tuple[PromotionRepository, PromotionInput]:
    repository = PromotionRepository(runtime.core_writer)
    request = _source(runtime).model_copy(update={"candidate_ids": (_CHAMPION, _CANDIDATE)})
    champion_request = request.model_copy(update={"version_id": _CHAMPION})

    def champion(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _hold(writer, snapshot, original, sources)
        state = decision.state.model_copy(
            update={
                "stage": Stage.CONTROLLED_LIVE,
                "sub_state": LiveSubState.ACTIVE,
                "allocation_applied": Decimal("0.1"),
            }
        )
        return PromotionDecision(
            state=state,
            niche=PromotionNiche(niche_id="niche1", champion_id=_CHAMPION),
            record=decision.record.model_copy(
                update={
                    "from_stage": Stage.SHADOW,
                    "requested_stage": state.stage,
                    "stage_after": state.stage,
                    "verdict": DeskVerdict.PROMOTE,
                }
            ),
        )

    await repository.evaluate(
        champion_request,
        operation_id="synthetic-champion-seed",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=champion,
        deadline_ns=_WAIT_NS,
    )

    def challenger(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _hold(writer, snapshot, original, sources)
        return PromotionDecision(
            state=decision.state.model_copy(update={"stage": Stage.SHADOW}),
            niche=decision.niche,
            record=decision.record.model_copy(
                update={
                    "from_stage": Stage.SHADOW,
                    "requested_stage": Stage.CONTROLLED_LIVE,
                    "stage_after": Stage.SHADOW,
                }
            ),
        )

    await repository.evaluate(
        request,
        operation_id="synthetic-challenger-seed",
        expected_revision=0,
        expected_niche_revision=1,
        evaluator=challenger,
        deadline_ns=_WAIT_NS,
    )
    return repository, request


def _handover(
    _writer: WriterConnection,
    snapshot: PromotionSnapshot,
    request: PromotionInput,
    _sources: tuple[SourceDocument, ...],
) -> PromotionBundleDecision:
    assert snapshot.state is not None
    assert snapshot.niche is not None
    assert len(snapshot.participants) == 1
    participant = snapshot.participants[0]
    assert participant.version_id == _CHAMPION
    assert participant.state is not None
    pin = PolicyPin.of(
        demotion_pin(
            "policy1",
            {
                "promo.cooldown_s.after_demotion": Decimal(2),
                "promo.min_dwell_s.SHADOW": Decimal(4),
                "promo.gate.paper_to_shadow.min_trades": Decimal(30),
            },
            request.recorded_ns,
            "SHADOW",
        )
    )
    return PromotionBundleDecision(
        state=snapshot.state.model_copy(
            update={
                "stage": Stage.CONTROLLED_LIVE,
                "sub_state": LiveSubState.ACTIVE,
                "allocation_applied": Decimal("0.1"),
            }
        ),
        niche=PromotionNiche(niche_id="niche1", champion_id=_CANDIDATE),
        record=PromotionEvaluation(
            version_id=request.version_id,
            from_stage=Stage.SHADOW,
            requested_stage=Stage.CONTROLLED_LIVE,
            stage_after=Stage.CONTROLLED_LIVE,
            trigger=request.trigger,
            policy_ref=request.policy_ref,
            evidence_snapshot_id=request.evidence_snapshot_id,
            rows=(),
            verdict=DeskVerdict.PROMOTE,
            reason="SYNTHETIC_ATOMIC_HANDOVER",
        ),
        participants=(
            PromotionParticipantChange(
                expected_revision=participant.revision,
                state=participant.state.model_copy(
                    update={
                        "stage": Stage.SHADOW,
                        "sub_state": None,
                        "allocation_applied": Decimal(1),
                        "stage_entered_ns": request.recorded_ns,
                        "last_demotion_ns": request.recorded_ns,
                        "pins": (*participant.state.pins, pin),
                    }
                ),
                verdict=DeskVerdict.DEMOTE,
                reason="SYNTHETIC_CHAMPION_REPLACED",
            ),
        ),
    )


async def _case_test_participant_handover_is_one_original_audit_cas_and_recoverable_stage_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, request = await _handover_fixture(runtime)
    result = await repository.evaluate(
        request,
        operation_id="atomic-handover",
        expected_revision=1,
        expected_niche_revision=2,
        evaluator=_handover,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, PromotionBundleResult)
    assert result.revision == 2
    assert result.niche_revision == 3
    assert result.decision.participants[0].revision == 2
    assert result.decision.niche.champion_id == _CANDIDATE
    assert decode_promotion_result(result.canonical_bytes()) == result
    assert runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT version_id,from_stage,to_stage,audit_seq FROM stage_history "
            "WHERE operation_id=? ORDER BY version_id",
            ("atomic-handover",),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [
        (_CHAMPION, "CONTROLLED_LIVE", "SHADOW", result.audit_sequence),
        (_CANDIDATE, "SHADOW", "CONTROLLED_LIVE", result.audit_sequence),
    ]
    recovered = PromotionRepository(runtime.core_writer)
    old = await recovered.capture(_CHAMPION, "niche1", deadline_ns=_WAIT_NS)
    assert old.revision == 2
    assert old.state == result.decision.participants[0].state
    assert old.state is not None
    assert old.state.pins
    assert old.state.pins[0].native().policy_ref == "policy1"
    assert old.niche == result.decision.niche
    for version_id, stage in ((_CHAMPION, Stage.SHADOW), (_CANDIDATE, Stage.CONTROLLED_LIVE)):
        assignment = await recovered.stage_assignment(version_id, "niche1", deadline_ns=_WAIT_NS)
        assert assignment is not None
        assert assignment.stage is stage
        assert assignment.revision == 2
        assert assignment.original_audit_sequence == result.audit_sequence
        assert assignment.prm_record_id == result.decision.record.record_id
    assert await recovered.operation("atomic-handover", deadline_ns=_WAIT_NS) == result
    assert (
        await recovered.evaluate(
            request,
            operation_id="atomic-handover",
            expected_revision=1,
            expected_niche_revision=2,
            evaluator=_handover,
            deadline_ns=_WAIT_NS,
        )
        == result
    )


def test_participant_handover_is_one_original_audit_cas_and_recoverable_stage_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_participant_handover_is_one_original_audit_cas_and_recoverable_stage_cut(runtime)
    )


async def _case_test_stale_participant_cas_refuses_the_whole_bundle_without_partial_effects(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, request = await _handover_fixture(runtime)
    before = await repository.capture(_CANDIDATE, "niche1", deadline_ns=_WAIT_NS)

    def stale(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionBundleDecision:
        decision = _handover(writer, snapshot, original, sources)
        return decision.model_copy(
            update={
                "participants": (
                    decision.participants[0].model_copy(update={"expected_revision": 2}),
                )
            }
        )

    with pytest.raises(PromotionConflictError, match="PARTICIPANT_CHANGED"):
        await repository.evaluate(
            request,
            operation_id="stale-participant",
            expected_revision=1,
            expected_niche_revision=2,
            evaluator=stale,
            deadline_ns=_WAIT_NS,
        )
    assert await repository.capture(_CANDIDATE, "niche1", deadline_ns=_WAIT_NS) == before
    assert await repository.operation("stale-participant", deadline_ns=_WAIT_NS) is None
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM promotion_record"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(2,)]


def test_stale_participant_cas_refuses_the_whole_bundle_without_partial_effects(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_stale_participant_cas_refuses_the_whole_bundle_without_partial_effects(runtime)
    )


def test_legacy_gate_records_keep_their_original_canonical_shape_and_identity() -> None:
    payload = {"synthetic_fixture": "legacy-codec"}
    request = PromotionInput(
        version_id=_CANDIDATE,
        niche_id="niche1",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.LAB_TO_PAPER,
        policy_ref="policy1",
        recorded_ns=_NOW,
        family_id="family1",
        candidate_ids=(_CANDIDATE,),
        sources=(
            SourceReference(
                kind=SourceKind.FAMILY,
                artifact_id="family1",
                audit_sequence=1,
                payload_sha256=canonical_sha256(payload),
            ),
        ),
    )
    raw = request.canonical_bytes()
    assert "kind" not in request.model_dump()
    assert decode_promotion_input(raw).canonical_bytes() == raw
    assert decode_promotion_input(raw).input_id == request.input_id
    # Keeping this historical gate label neither creates an OBSERVE assignment nor permits a skip.
    state = PromotionState(
        version_id=_CANDIDATE,
        niche_id="niche1",
        stage=Stage.FULL_LIVE,
        stage_entered_ns=_NOW,
        policy_ref="policy1",
        allocation_applied=Decimal("0.1"),
        alloc_policy_in_force=_POLICY,
        sub_state=LiveSubState.ACTIVE,
    )
    result = PromotionResult(
        operation_id="historical-gate-operation",
        input_id=request.input_id,
        revision=1,
        niche_revision=1,
        audit_sequence=2,
        decision=PromotionDecision(
            state=state,
            niche=PromotionNiche(niche_id="niche1", champion_id=_CANDIDATE),
            record=PromotionEvaluation(
                version_id=_CANDIDATE,
                from_stage=Stage.SHADOW,
                requested_stage=Stage.FULL_LIVE,
                stage_after=Stage.FULL_LIVE,
                trigger=request.trigger,
                policy_ref="policy1",
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.PROMOTE,
                reason="SYNTHETIC_HISTORICAL_CODEC",
            ),
        ),
    )
    stored = result.canonical_bytes()
    restored = decode_promotion_result(stored)
    assert isinstance(restored, PromotionResult)
    assert restored.canonical_bytes() == stored
    assert restored.decision.state.stage is Stage.FULL_LIVE
    assert restored.decision.record.record_id == result.decision.record.record_id
    assert "kind" not in restored.model_dump()
    assert "participants" not in restored.decision.model_dump()


def test_native_strategy_reference_is_scoped_to_its_original_source_kind() -> None:
    source = SourceReference(
        kind=SourceKind.STRATEGY,
        artifact_id=_CANDIDATE,
        audit_sequence=1,
        payload_sha256="0" * 64,
    )
    assert SourceReference.from_bytes(source.canonical_bytes()).artifact_id == _CANDIDATE
    request = ObserveStartInput(
        version_id=_CANDIDATE,
        niche_id="niche1",
        policy_ref="policy1",
        recorded_ns=_NOW,
        family_id=None,
        candidate_ids=(_CANDIDATE,),
        registration_ref=_CANDIDATE,
        readiness_ref=None,
        sources=(source,),
    )
    assert ObserveStartInput.from_bytes(request.canonical_bytes()).registration_ref == _CANDIDATE
    with pytest.raises(ValidationError):
        SourceReference(
            kind=SourceKind.POLICY,
            artifact_id=_CANDIDATE,
            audit_sequence=1,
            payload_sha256="0" * 64,
        )
    with pytest.raises(ValidationError):
        ObserveStartInput(
            version_id=_CANDIDATE,
            niche_id="niche1",
            policy_ref=_CANDIDATE,
            recorded_ns=_NOW,
            family_id=None,
            candidate_ids=(_CANDIDATE,),
            registration_ref=_CANDIDATE,
            readiness_ref=None,
            sources=(source,),
        )


async def _case_test_participant_new_pin_still_requires_its_own_demote_verdict(
    runtime: ExecutionStoreRuntime,
) -> None:
    repository, request = await _handover_fixture(runtime)
    before = await repository.capture(_CANDIDATE, "niche1", deadline_ns=_WAIT_NS)

    def false_effect(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        original: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionBundleDecision:
        decision = _handover(writer, snapshot, original, sources)
        prior = snapshot.participants[0].state
        assert prior is not None
        change = decision.participants[0]
        return decision.model_copy(
            update={
                "participants": (
                    change.model_copy(
                        update={
                            "verdict": DeskVerdict.HOLD,
                            "state": prior.model_copy(
                                update={
                                    "pins": change.state.pins,
                                    "last_demotion_ns": request.recorded_ns,
                                }
                            ),
                        }
                    ),
                )
            }
        )

    with pytest.raises(PromotionStoreError, match="NEW_PIN_REQUIRES_DEMOTION"):
        await repository.evaluate(
            request,
            operation_id="false-participant-effect",
            expected_revision=1,
            expected_niche_revision=2,
            evaluator=false_effect,
            deadline_ns=_WAIT_NS,
        )
    assert await repository.capture(_CANDIDATE, "niche1", deadline_ns=_WAIT_NS) == before
    assert await repository.operation("false-participant-effect", deadline_ns=_WAIT_NS) is None
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM demotion_pin"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [(0,)]


def test_participant_new_pin_still_requires_its_own_demote_verdict(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_participant_new_pin_still_requires_its_own_demote_verdict(runtime))


async def _case_test_file_restart_recovers_participant_pin_and_preserves_it_at_next_paper_demotion(
    tmp_path: Path,
) -> None:
    store = ExecutionStoreRuntime(ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        repository, request = await _handover_fixture(store)
        original = await repository.evaluate(
            request,
            operation_id="restart-handover",
            expected_revision=1,
            expected_niche_revision=2,
            evaluator=_handover,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(original, PromotionBundleResult)
    finally:
        store.close()
    reopened = ExecutionStoreRuntime(
        ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        reopened.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        repository = PromotionRepository(reopened.core_writer)
        assert await repository.operation("restart-handover", deadline_ns=_WAIT_NS) == original
        restored = await repository.capture(_CHAMPION, "niche1", deadline_ns=_WAIT_NS)
        assert restored.state == original.decision.participants[0].state
        assert restored.state is not None
        pinned = restored.state.pins[0]
        assert effective_values(
            {"promo.gate.paper_to_shadow.min_trades": Decimal(10)}, pinned.native(), _NOW
        ).values["promo.gate.paper_to_shadow.min_trades"] == Decimal(30)
        request = request.model_copy(update={"version_id": _CHAMPION, "policy_ref": "policy2"})

        def demote_paper(
            _writer: WriterConnection,
            snapshot: PromotionSnapshot,
            native: PromotionInput,
            _sources: tuple[SourceDocument, ...],
        ) -> PromotionDecision:
            assert snapshot.state is not None
            assert snapshot.niche is not None
            new_pin = PolicyPin.of(
                demotion_pin(
                    native.policy_ref,
                    {
                        "promo.cooldown_s.after_demotion": Decimal(3),
                        "promo.min_dwell_s.PAPER": Decimal(5),
                        "promo.gate.paper_to_shadow.min_trades": Decimal(20),
                    },
                    native.recorded_ns,
                    "PAPER",
                )
            )
            return PromotionDecision(
                state=snapshot.state.model_copy(
                    update={
                        "stage": Stage.PAPER,
                        "stage_entered_ns": native.recorded_ns,
                        "policy_ref": native.policy_ref,
                        "last_demotion_ns": native.recorded_ns,
                        "persistence_count": 0,
                        "pins": (*snapshot.state.pins, new_pin),
                    }
                ),
                niche=snapshot.niche,
                record=PromotionEvaluation(
                    version_id=native.version_id,
                    from_stage=Stage.SHADOW,
                    requested_stage=Stage.PAPER,
                    stage_after=Stage.PAPER,
                    trigger=native.trigger,
                    policy_ref=native.policy_ref,
                    evidence_snapshot_id=native.evidence_snapshot_id,
                    rows=(),
                    verdict=DeskVerdict.DEMOTE,
                    reason="SYNTHETIC_SECOND_PAPER_DEMOTION",
                ),
            )

        demoted = await repository.evaluate(
            request,
            operation_id="after-restart-paper-demotion",
            expected_revision=2,
            expected_niche_revision=3,
            evaluator=demote_paper,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(demoted, PromotionResult)
        assert demoted.decision.state.stage is Stage.PAPER
        assert demoted.decision.state.pins[0] == pinned
        assert len(demoted.decision.state.pins) == 2
        assert effective_values(
            {"promo.gate.paper_to_shadow.min_trades": Decimal(10)},
            tuple(pin.native() for pin in demoted.decision.state.pins),
            _NOW,
        ).values["promo.gate.paper_to_shadow.min_trades"] == Decimal(30)
        assert reopened.core_writer.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM demotion_pin WHERE version_id=?", (_CHAMPION,)
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(2,)]
        assignment = await repository.stage_assignment(_CHAMPION, "niche1", deadline_ns=_WAIT_NS)
        assert assignment is not None
        assert assignment.stage is Stage.PAPER
        assert assignment.original_audit_sequence == demoted.audit_sequence
    finally:
        reopened.close()


def test_file_restart_recovers_participant_pin_and_preserves_it_at_next_paper_demotion(
    tmp_path: Path,
) -> None:
    run_case(
        _case_test_file_restart_recovers_participant_pin_and_preserves_it_at_next_paper_demotion(
            tmp_path
        )
    )


async def _case_test_same_rung_participant_hold_can_reduce_allocation_but_cannot_raise_it(
    runtime: ExecutionStoreRuntime,
    allocation: Decimal,
) -> None:
    repository, request = await _handover_fixture(runtime)

    def change_allocation(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        native: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionBundleDecision:
        decision = _handover(writer, snapshot, native, sources)
        prior = snapshot.participants[0].state
        assert prior is not None
        return decision.model_copy(
            update={
                "niche": PromotionNiche(
                    niche_id="niche1",
                    champion_id=_CHAMPION,
                    challenger_ids=(_CANDIDATE,),
                ),
                "participants": (
                    PromotionParticipantChange(
                        expected_revision=snapshot.participants[0].revision,
                        state=prior.model_copy(update={"allocation_applied": allocation}),
                        verdict=DeskVerdict.HOLD,
                        reason="SYNTHETIC_PROTECTIVE_ALLOCATION",
                    ),
                ),
            }
        )

    if allocation > Decimal("0.1"):
        with pytest.raises(PromotionStoreError, match="HELD_PARTICIPANT_ALLOCATION_RAISED"):
            await repository.evaluate(
                request,
                operation_id="participant-hold-allocation",
                expected_revision=1,
                expected_niche_revision=2,
                evaluator=change_allocation,
                deadline_ns=_WAIT_NS,
            )
        assert (
            await repository.operation("participant-hold-allocation", deadline_ns=_WAIT_NS) is None
        )
    else:
        result = await repository.evaluate(
            request,
            operation_id="participant-hold-allocation",
            expected_revision=1,
            expected_niche_revision=2,
            evaluator=change_allocation,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(result, PromotionBundleResult)
        participant = result.decision.participants[0]
        assert participant.verdict is DeskVerdict.HOLD
        assert participant.state.stage is Stage.CONTROLLED_LIVE
        assert participant.state.allocation_applied == allocation
        assert participant.state.pins == ()
        assert participant.state.last_demotion_ns is None


@pytest.mark.parametrize("allocation", [Decimal("0.05"), Decimal("0.2")])
def test_same_rung_participant_hold_can_reduce_allocation_but_cannot_raise_it(
    runtime: ExecutionStoreRuntime,
    allocation: Decimal,
) -> None:
    run_case(
        _case_test_same_rung_participant_hold_can_reduce_allocation_but_cannot_raise_it(
            runtime, allocation
        )
    )


def _current_context(runtime: ExecutionStoreRuntime, *, native: bool) -> CoreEvaluationContext:
    """Original UNKNOWN storage DATA only; no concrete native producer/admission is asserted."""
    allocation = CoreAllocationData(
        purpose="ENTER_PROBATION",
        version_id=_CANDIDATE,
        niche_id="niche1",
        policy_ref="policy1",
        champion_id=None,
        account_rung_ref="synthetic_rung",
        strategy_share=Decimal("0.1"),
        champion_share=None,
    )
    projection = {"status": "UNKNOWN", "allocation": allocation.model_dump(mode="python")}
    source: CoreAuditOwnerSource | NativeOwnerSource
    if native:
        receipt = {"synthetic_storage_receipt": "UNKNOWN", "original_coordinate": 7}
        source = NativeOwnerSource(
            namespace="synthetic-storage-control",
            source_kind="SyntheticUnknownReceipt",
            receipt_json=canonical_bytes(receipt).decode("ascii"),
            receipt_sha256=canonical_sha256(receipt),
        )
    else:
        payload = {"synthetic_storage_current_source": "UNKNOWN"}
        sequence = runtime.core_writer.call(
            lambda writer: (
                AuditLog(writer, runtime.clock)
                .append(
                    "PROMOTION_SYNTHETIC_CURRENT_SOURCE",
                    payload,
                    AuditContext("SYSTEM", "storage.fixture"),
                )
                .sequence
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        source = CoreAuditOwnerSource(
            reference=SourceReference(
                kind=SourceKind.RISK,
                artifact_id="synthetic_current_risk",
                audit_sequence=sequence,
                payload_sha256=canonical_sha256(payload),
            )
        )
    current = CurrentOwnerEvidence(
        owner="RISK",
        source=source,
        freshness="UNKNOWN",
        source_clock_ref=None,
        rechecked_utc_ns=runtime.clock.now_utc_ns(),
        deadline_ns=_WAIT_NS,
        projection_json=canonical_bytes(projection).decode("ascii"),
        projection_sha256=canonical_sha256(projection),
    )
    return CoreEvaluationContext(
        rechecked_utc_ns=runtime.clock.now_utc_ns(),
        deadline_ns=_WAIT_NS,
        current_owners=(current,),
        missing_owners=(
            "HUMAN_PROMOTION_APPROVAL_OWNER",
            "LIVE_AUTHORITY_OWNER",
            "PROBATION_OUTCOMES_OWNER",
        ),
        allocation=allocation,
    )


def _context_hold(context: CoreEvaluationContext) -> PromotionEvaluator:
    def hold(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        decision = _hold(writer, snapshot, request, sources)
        record = CorePromotionEvaluation.model_validate(
            {
                **decision.record.model_dump(mode="python"),
                "kind": "CORE_EVALUATION_V2",
                "context": context,
            }
        )
        return PromotionDecision(state=decision.state, niche=decision.niche, record=record)

    return hold


async def _case_file_restart_preserves_current_owner_context_and_cold_hold_without_legacy_defaults(
    tmp_path: Path,
    native: bool,
) -> None:
    store = ExecutionStoreRuntime(ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        request = _source(store)
        context = _current_context(store, native=native)
        repository = PromotionRepository(store.core_writer)
        result = await repository.evaluate(
            request,
            operation_id="core-current-context",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=_context_hold(context),
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(result, PromotionResult)
        assert isinstance(result.decision.record, CorePromotionEvaluation)
        assert result.decision.record.context == context
        assert result.decision.record.verdict is DeskVerdict.HOLD
        assert result.decision.record.context.current_owners[0].freshness == "UNKNOWN"
        source = context.current_owners[0].source
        if isinstance(source, CoreAuditOwnerSource):
            assert source.reference not in request.sources
            assert context.current_owners[0].projection_sha256 != source.reference.payload_sha256
        cold_request = _observe_request(store, complete=False).model_copy(
            update={
                "version_id": "cold@v1.0#abcdef01",
                "candidate_ids": ("cold@v1.0#abcdef01",),
                "niche_id": "cold_niche",
            }
        )
        cold_context = context.model_copy(
            update={
                "missing_owners": tuple(sorted((*context.missing_owners, "policy", "registry"))),
            }
        )

        def unavailable(
            _writer: WriterConnection,
            _snapshot: PromotionSnapshot,
            _request: ObserveStartInput,
            _sources: tuple[SourceDocument, ...],
        ) -> CorePromotionUnavailable:
            return CorePromotionUnavailable(
                reason="ORIGINAL_OWNERS_UNAVAILABLE",
                missing_owners=("policy", "registry"),
                context=cold_context,
            )

        cold = await repository.start_observe(
            cold_request,
            operation_id="core-cold-context",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=unavailable,
            deadline_ns=_WAIT_NS,
        )
        assert isinstance(cold, CoreUninitializedPromotionResult)
        assert cold.kind == "CORE_UNINITIALIZED_HOLD_V2"
        assert cold.context == cold_context
        assert cold.revision == 0
    finally:
        store.close()
    reopened = ExecutionStoreRuntime(
        ManualClock(_NOW), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        reopened.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        repository = PromotionRepository(reopened.core_writer)
        restored = await repository.operation("core-current-context", deadline_ns=_WAIT_NS)
        assert isinstance(restored, PromotionResult)
        assert isinstance(restored.decision.record, CorePromotionEvaluation)
        assert restored.decision.record.context.canonical_bytes() == context.canonical_bytes()
        assert restored.canonical_bytes() == result.canonical_bytes()
        restored_cold = await repository.operation("core-cold-context", deadline_ns=_WAIT_NS)
        assert isinstance(restored_cold, CoreUninitializedPromotionResult)
        assert restored_cold.canonical_bytes() == cold.canonical_bytes()
        assert (
            await repository.stage_assignment(
                cold_request.version_id,
                cold_request.niche_id,
                deadline_ns=_WAIT_NS,
            )
            is None
        )
        assert reopened.core_writer.call(
            lambda writer: writer.query(
                "SELECT (SELECT COUNT(*) FROM promotion_record),"
                "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_niche)"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(2, 1, 1)]
    finally:
        reopened.close()


@pytest.mark.parametrize("native", [False, True])
def test_file_restart_preserves_current_owner_context_and_cold_hold_without_legacy_defaults(
    tmp_path: Path,
    native: bool,
) -> None:
    run_case(
        _case_file_restart_preserves_current_owner_context_and_cold_hold_without_legacy_defaults(
            tmp_path, native
        )
    )


async def _case_test_public_pending_reads_reuse_the_same_original_caller_full_job_and_transaction(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    result = await _evaluate(repository, request)
    owner = repository.owner
    deadline = runtime.clock.monotonic_ns() + _WAIT_NS

    def pending(writer: WriterConnection) -> None:
        with writer.transaction():
            assert owner.audit_connection_is_owned(writer)
            before = AuditLog(writer, runtime.clock).head()
            snapshot = repository.capture_pending(
                writer,
                request.version_id,
                request.niche_id,
                deadline_ns=deadline,
            )
            original = repository.operation_pending(writer, "operation1", deadline_ns=deadline)
            assert isinstance(snapshot, PromotionSnapshot)
            assert snapshot.state == result.decision.state
            assert original == result
            assert (
                writer.transaction_active
            )  # No nested transaction was opened or caller commit ended.
            assert AuditLog(writer, runtime.clock).head() == before

    owner.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    with pytest.raises(PromotionStoreError, match="CALLER_FULL_TRANSACTION_REQUIRED"):
        owner.call(
            lambda writer: repository.capture_pending(
                writer,
                request.version_id,
                request.niche_id,
                deadline_ns=deadline,
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

    expired_deadline = runtime.clock.monotonic_ns()

    def expired(writer: WriterConnection) -> None:
        with writer.transaction():
            repository.operation_pending(
                writer,
                "operation1",
                deadline_ns=expired_deadline,
            )

    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        owner.call(expired, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_public_pending_reads_reuse_the_same_original_caller_full_job_and_transaction(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_public_pending_reads_reuse_the_same_original_caller_full_job_and_transaction(
            runtime
        )
    )


async def _case_current_core_source_association_and_original_deadline_are_checked_before_effects(
    runtime: ExecutionStoreRuntime,
    mismatch: str,
) -> None:
    request = _source(runtime)
    context = _current_context(runtime, native=False)
    current = context.current_owners[0]
    assert isinstance(current.source, CoreAuditOwnerSource)
    reference = current.source.reference
    if mismatch == "missing_original":
        reference = reference.model_copy(update={"audit_sequence": reference.audit_sequence + 1})
    elif mismatch == "original_hash":
        reference = reference.model_copy(update={"payload_sha256": "f" * 64})
    if mismatch != "deadline":
        current = current.model_copy(update={"source": CoreAuditOwnerSource(reference=reference)})
        context = context.model_copy(update={"current_owners": (current,)})
    repository = PromotionRepository(runtime.core_writer)
    if mismatch == "deadline":
        with pytest.raises(ValidationError, match="PROMOTION_CURRENT_OWNER_DEADLINE_MISMATCH"):
            CoreEvaluationContext.model_validate(
                {**context.model_dump(mode="python"), "deadline_ns": _WAIT_NS + 1}
            )
    else:
        expected = AuditIntegrityError if mismatch == "original_hash" else PromotionStoreError
        with pytest.raises(expected, match=r"CURRENT_OWNER_ORIGINAL|CONTEXT_DEADLINE"):
            await repository.evaluate(
                request,
                operation_id="unbound-current-context",
                expected_revision=0,
                expected_niche_revision=0,
                evaluator=_context_hold(context),
                deadline_ns=_WAIT_NS,
            )
    assert await repository.operation("unbound-current-context", deadline_ns=_WAIT_NS) is None
    assert await repository.capture(request.version_id, request.niche_id, deadline_ns=_WAIT_NS) == (
        PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )


@pytest.mark.parametrize("mismatch", ["missing_original", "original_hash", "deadline"])
def test_current_core_source_association_and_original_deadline_are_checked_before_effects(
    runtime: ExecutionStoreRuntime,
    mismatch: str,
) -> None:
    run_case(
        _case_current_core_source_association_and_original_deadline_are_checked_before_effects(
            runtime, mismatch
        )
    )
