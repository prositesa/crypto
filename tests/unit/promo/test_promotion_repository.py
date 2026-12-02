"""Synthetic native storage controls; these callbacks establish no actual gate acceptance."""

import asyncio
import threading
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.learn.promote.models import (
    AllocationPolicy,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionNiche,
    PromotionResult,
    PromotionSnapshot,
    PromotionState,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.events import Outbox
from trader.store.repos.promotion import (
    PromotionConflictError,
    PromotionRepository,
    PromotionStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import Stage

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
        version_id="version1",
        niche_id="niche1",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref="policy1",
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id="family1",
        candidate_ids=("version1",),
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
    return await repository.evaluate(
        request,
        operation_id=operation_id,
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_hold,
        deadline_ns=repository.clock.monotonic_ns() + _WAIT_NS,
    )


async def test_actual_full_commit_replay_and_new_repository_recovery(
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
    snapshot = await recovered.capture("version1", "niche1", deadline_ns=_WAIT_NS)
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


async def test_original_core_file_reopen_recovers_the_same_operation(tmp_path: Path) -> None:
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
        assert (
            restarted.core_writer.call(
                lambda writer: AuditLog(writer, restarted.clock).verify().sequence,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == first.audit_sequence
        )
    finally:
        await asyncio.to_thread(restarted.close)


async def test_typed_notice_is_bound_to_its_own_original_audit_and_emitted_once(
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
        return await repository.evaluate(
            request,
            operation_id="operation1",
            expected_revision=0,
            expected_niche_revision=0,
            evaluator=promoted,
            deadline_ns=_WAIT_NS,
        )

    result = await consume()
    assert await consume() == result
    events = Outbox(runtime.core_writer).read(after=0, limit=1)
    assert len(events) == 1
    assert events[0].kind == "STRATEGY_PROMOTION"
    assert events[0].payload["template_id"] == "notify.strategy_promotion.ar"
    assert events[0].audit_sequence == result.audit_sequence + 1


async def test_exact_operation_replay_refuses_changed_input_and_both_stale_revisions(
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


async def test_original_source_hash_and_as_of_are_required_before_evaluation(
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
    assert await repository.capture("version1", "niche1", deadline_ns=_WAIT_NS) == (
        PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )


async def test_deadline_after_evaluation_rolls_back_all_records_and_audit(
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


async def test_cancellation_drains_the_original_commit_and_recovery_keeps_its_result(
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
    assert result is not None
    assert result.decision.record.verdict is DeskVerdict.HOLD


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
            version_id="missing",
            niche_id="niche1",
            trigger=EvaluationTrigger.EVAL_INTERVAL,
            gate=Gate.PAPER_TO_SHADOW,
            policy_ref="policy1",
            recorded_ns=_NOW,
            family_id="family1",
            candidate_ids=("other",),
            sources=(
                SourceReference(
                    kind=SourceKind.FAMILY,
                    artifact_id="family1",
                    audit_sequence=1,
                    payload_sha256="0" * 64,
                ),
            ),
        )
