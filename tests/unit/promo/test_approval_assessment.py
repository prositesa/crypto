"""Original FULL HOLD/read/restart controls, never native HUMAN or gate acceptance.

The original repository commits controlled local HOLD/DATA decisions below.
Their actual audit, input, revisions and state are the subject of the read;
no fixture supplies an approval, native issuer or production admission fact.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_promotion_repository import _hold, _source, runtime
from trader.learn.promote.models import (
    MAX_SOURCES,
    CoreAuditOwnerSource,
    CoreEvaluationContext,
    CorePromotionEvaluation,
    CurrentOwnerEvidence,
    PromotionDecision,
    PromotionInput,
    PromotionResult,
    PromotionUnavailable,
    SourceKind,
    SourceReference,
    decode_promotion_input,
    decode_promotion_result,
)
from trader.store import core_database_settings
from trader.store.audit_db import (
    AuditContext,
    AuditLog,
)
from trader.store.connection import WriterConnection
from trader.store.repos import promotion as repository_module
from trader.store.repos.promotion import (
    PromotionEvaluator,
    PromotionRepository,
    PromotionStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.promote.models import (
        PromotionCommand,
        PromotionSnapshot,
        SourceDocument,
        StoredPromotionResult,
    )
    from trader.store.connection import Params, Row
    from trader.store.repos.promotion import PromotionApprovalAssessment

__all__ = ["runtime"]
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def _approval_hold(
    writer: WriterConnection,
    snapshot: PromotionSnapshot,
    request: PromotionInput,
    sources: tuple[SourceDocument, ...],
) -> PromotionDecision:
    original = _hold(writer, snapshot, request, sources)
    return PromotionDecision(
        state=original.state,
        niche=original.niche,
        record=original.record.model_copy(update={"reason": "APPROVAL_PENDING"}),
    )


async def _pending_hold(
    runtime: ExecutionStoreRuntime,
    request: PromotionInput | None = None,
    *,
    evaluator: PromotionEvaluator = _approval_hold,
) -> tuple[PromotionInput, PromotionResult, str]:
    request = _source(runtime) if request is None else request
    result = await PromotionRepository(runtime.core_writer).evaluate(
        request,
        operation_id="assessment:original",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=evaluator,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(result, PromotionResult)
    ((digest,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    return request, result, digest


def _counts(runtime: ExecutionStoreRuntime) -> list[Row]:
    return runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT (SELECT COUNT(*) FROM audit_log),(SELECT COUNT(*) FROM promotion_record),"
            "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_niche),"
            "(SELECT COUNT(*) FROM stage_history),(SELECT COUNT(*) FROM event_outbox)"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


async def _case_test_assessment_reads_original_post_hold_cut_without_writing_or_approving(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, original, digest = await _pending_hold(runtime)
    runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "UNRELATED_APPROVAL_READ_COMPONENT", {}, AuditContext("SYSTEM", "component.fixture")
        )
    )
    before = _counts(runtime)
    receipt = await PromotionRepository(runtime.core_writer).approval_assessment(
        audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
    )
    assert receipt is not None
    assert receipt.request == request
    assert receipt.result.canonical_bytes() == original.canonical_bytes()
    assert receipt.snapshot.state == original.decision.state
    assert receipt.snapshot.niche == original.decision.niche
    assert receipt.snapshot.revision == original.revision == 1
    assert receipt.snapshot.niche_revision == original.niche_revision == 1
    assert receipt.result.operation_id == "assessment:original"
    assert receipt.result.decision.record.reason == "APPROVAL_PENDING"
    assert receipt.result.decision.record.verdict is DeskVerdict.HOLD
    assert receipt.audit_sequence == original.audit_sequence
    assert receipt.payload_sha256 == digest
    assert receipt.database_name == "core.db"
    assert _counts(runtime) == before


def test_assessment_reads_original_post_hold_cut_without_writing_or_approving(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_assessment_reads_original_post_hold_cut_without_writing_or_approving(runtime)
    )


async def _case_test_file_restart_recovers_exact_assessment_despite_legitimate_new_startup_row(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    repository = PromotionRepository(runtime.core_writer)
    first = await repository.approval_assessment(
        audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
    )
    runtime.close()
    restarted = ExecutionStoreRuntime(
        ManualClock(1_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        restarted.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        assert (
            await PromotionRepository(restarted.core_writer).approval_assessment(
                audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
            )
            == first
        )
        assert restarted.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE seq>? ORDER BY seq", (original.audit_sequence,)
            )
        ) == [("SQLITE_STARTUP_GRADE",)]
    finally:
        restarted.close()


def test_file_restart_recovers_exact_assessment_despite_legitimate_new_startup_row(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    run_case(
        _case_test_file_restart_recovers_exact_assessment_despite_legitimate_new_startup_row(
            runtime, tmp_path
        )
    )


async def _case_test_original_assessment_becomes_stale_after_a_real_store_stage_move(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, original, digest = await _pending_hold(runtime)
    repository = PromotionRepository(runtime.core_writer)

    def demote(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        command: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        held = _hold(writer, snapshot, command, sources)
        return PromotionDecision(
            state=held.state.model_copy(update={"stage": Stage.OBSERVE}),
            niche=held.niche,
            record=held.record.model_copy(
                update={
                    "stage_after": Stage.OBSERVE,
                    "verdict": DeskVerdict.DEMOTE,
                    "reason": "COMPONENT_DEMOTION",
                }
            ),
        )

    moved = await repository.evaluate(
        request,
        operation_id="assessment:later-move",
        expected_revision=original.revision,
        expected_niche_revision=original.niche_revision,
        evaluator=demote,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(moved, PromotionResult)
    assert moved.decision.state.stage is Stage.OBSERVE
    before = _counts(runtime)
    assert (
        await repository.approval_assessment(
            audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert await repository.operation(original.operation_id, deadline_ns=_WAIT_NS) == original
    assert _counts(runtime) == before


def test_original_assessment_becomes_stale_after_a_real_store_stage_move(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_assessment_becomes_stale_after_a_real_store_stage_move(runtime))


async def _case_test_niche_revision_change_by_another_version_invalidates_unchanged_version_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, original, digest = await _pending_hold(runtime)
    other_id = "other@v1.0#98765432"
    other = PromotionInput.model_validate(
        {
            **request.model_dump(mode="python"),
            "version_id": other_id,
            "candidate_ids": (other_id,),
        }
    )
    repository = PromotionRepository(runtime.core_writer)
    later = await repository.evaluate(
        other,
        operation_id="assessment:other-version",
        expected_revision=0,
        expected_niche_revision=1,
        evaluator=_approval_hold,
        deadline_ns=_WAIT_NS,
    )
    assert isinstance(later, PromotionResult)
    assert later.niche_revision == 2
    current = await repository.capture(request.version_id, request.niche_id, deadline_ns=_WAIT_NS)
    assert current.revision == original.revision
    assert current.state == original.decision.state
    assert (
        await repository.approval_assessment(
            audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
        is None
    )


def test_niche_revision_change_by_another_version_invalidates_unchanged_version_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_niche_revision_change_by_another_version_invalidates_unchanged_version_cut(
            runtime
        )
    )


async def _case_test_missing_sequence_wrong_hash_and_nonapproval_hold_have_no_assessment(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)
    repository = PromotionRepository(runtime.core_writer)
    result = await repository.evaluate(
        request,
        operation_id="assessment:ordinary-hold",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_hold,
        deadline_ns=_WAIT_NS,
    )
    ((digest,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        )
    )
    assert type(digest) is str
    before = _counts(runtime)
    assert (
        await repository.approval_assessment(
            audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert (
        await repository.approval_assessment(
            audit_sequence=result.audit_sequence, payload_sha256="0" * 64, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert (
        await repository.approval_assessment(
            audit_sequence=result.audit_sequence + 1, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert _counts(runtime) == before


def test_missing_sequence_wrong_hash_and_nonapproval_hold_have_no_assessment(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_missing_sequence_wrong_hash_and_nonapproval_hold_have_no_assessment(runtime)
    )


async def _case_test_uninitialized_approval_reason_never_invents_a_current_state(
    runtime: ExecutionStoreRuntime,
) -> None:
    request = _source(runtime)

    def missing(
        _writer: WriterConnection,
        _snapshot: PromotionSnapshot,
        _request: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionUnavailable:
        return PromotionUnavailable(reason="APPROVAL_PENDING", missing_owners=("ACTUAL_STATE",))

    repository = PromotionRepository(runtime.core_writer)
    result = await repository.evaluate(
        request,
        operation_id="assessment:uninitialized",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=missing,
        deadline_ns=_WAIT_NS,
    )
    ((digest,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        )
    )
    assert type(digest) is str
    assert (
        await repository.approval_assessment(
            audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
        is None
    )


def test_uninitialized_approval_reason_never_invents_a_current_state(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_uninitialized_approval_reason_never_invents_a_current_state(runtime))


async def _case_test_pending_assessment_preserves_same_full_and_existing_physical_read_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    repository = PromotionRepository(runtime.core_writer)
    checks: list[int] = []
    before = _counts(runtime)

    def pending(writer: WriterConnection) -> PromotionApprovalAssessment | None:
        with writer.transaction(), writer.read_budget(lambda: checks.append(1)):
            receipt = repository.approval_assessment_pending(
                writer,
                audit_sequence=original.audit_sequence,
                payload_sha256=digest,
                deadline_ns=_WAIT_NS,
            )
            assert writer.transaction_active
            assert writer.query("SELECT 1") == [(1,)]
            return receipt

    receipt = runtime.core_writer.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert receipt is not None
    assert checks
    assert _counts(runtime) == before
    with pytest.raises(PromotionStoreError, match="CALLER_FULL_TRANSACTION_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: repository.approval_assessment_pending(
                writer,
                audit_sequence=original.audit_sequence,
                payload_sha256=digest,
                deadline_ns=_WAIT_NS,
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_pending_assessment_preserves_same_full_and_existing_physical_read_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_pending_assessment_preserves_same_full_and_existing_physical_read_lease(runtime)
    )


async def _case_test_pending_assessment_refuses_a_different_actual_core_writer(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    directory = tmp_path / "another-core"
    directory.mkdir()
    foreign = ExecutionStoreRuntime(
        ManualClock(1_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    repository = PromotionRepository(runtime.core_writer)
    try:
        foreign.open_writer(core_database_settings(directory), wait_for_dead_holder=True)

        def pending(writer: WriterConnection) -> None:
            with writer.transaction():
                repository.approval_assessment_pending(
                    writer,
                    audit_sequence=original.audit_sequence,
                    payload_sha256=digest,
                    deadline_ns=_WAIT_NS,
                )

        with pytest.raises(PromotionStoreError, match="WRITER_NOT_OWNED"):
            foreign.core_writer.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        foreign.close()


def test_pending_assessment_refuses_a_different_actual_core_writer(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    run_case(
        _case_test_pending_assessment_refuses_a_different_actual_core_writer(runtime, tmp_path)
    )


async def _case_test_original_deadline_is_not_renewed_inside_the_selected_original_read(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    query = WriterConnection.query
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    reached: list[str] = []

    def expire(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if "FROM promotion_record AS r " in sql:
            reached.append(sql)
            clock.advance_ns(_WAIT_NS - clock.monotonic_ns())
        return query(writer, sql, params)

    before = _counts(runtime)
    monkeypatch.setattr(WriterConnection, "query", expire)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await PromotionRepository(runtime.core_writer).approval_assessment(
            audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
        )
    assert reached
    assert clock.monotonic_ns() == _WAIT_NS
    assert _counts(runtime) == before


def test_original_deadline_is_not_renewed_inside_the_selected_original_read(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_original_deadline_is_not_renewed_inside_the_selected_original_read(
            runtime, monkeypatch
        )
    )


async def _case_test_original_input_and_result_are_decoded_once_and_reused_for_current_capture(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, original, digest = await _pending_hold(runtime)
    input_decoder = decode_promotion_input
    result_decoder = decode_promotion_result
    calls: list[str] = []

    def input_once(raw: bytes) -> PromotionCommand:
        calls.append("input")
        return input_decoder(raw)

    def result_once(raw: bytes) -> StoredPromotionResult:
        calls.append("result")
        return result_decoder(raw)

    monkeypatch.setattr(repository_module, "decode_promotion_input", input_once)
    monkeypatch.setattr(repository_module, "decode_promotion_result", result_once)
    receipt = await PromotionRepository(runtime.core_writer).approval_assessment(
        audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
    )
    assert receipt is not None
    assert calls == ["result", "input"]


def test_original_input_and_result_are_decoded_once_and_reused_for_current_capture(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_original_input_and_result_are_decoded_once_and_reused_for_current_capture(
            runtime, monkeypatch
        )
    )


async def _case_test_valid_combined_audit_envelope_may_exceed_one_document_cap(
    runtime: ExecutionStoreRuntime,
) -> None:
    base = _source(runtime)
    owner = runtime.core_writer
    # Native IDs retain their 128-character limit. These original UNKNOWN
    # storage-DATA rows and projection do not supply a financial fact.
    projection = {
        "synthetic_storage_current_source": "UNKNOWN",
        "boundary_data": "x" * (3 * 262_144 // 4),
    }

    def publish(
        writer: WriterConnection,
    ) -> tuple[tuple[SourceReference, ...], SourceReference]:
        with writer.transaction():
            audit = AuditLog(writer, runtime.clock)
            references = []
            for index in range(MAX_SOURCES - len(base.sources)):
                payload = {"synthetic_storage_source": "UNKNOWN", "index": index}
                head = audit.append_pending(
                    "PROMOTION_SYNTHETIC_BOUNDARY_SOURCE",
                    payload,
                    AuditContext("SYSTEM", "storage.fixture"),
                )
                references.append(
                    SourceReference(
                        kind=SourceKind.RISK,
                        artifact_id=f"envelope{index:04d}".ljust(200, "x"),
                        audit_sequence=head.sequence,
                        payload_sha256=canonical_sha256(payload),
                    )
                )
            head = audit.append_pending(
                "PROMOTION_SYNTHETIC_CURRENT_SOURCE",
                projection,
                AuditContext("SYSTEM", "storage.fixture"),
            )
            current = SourceReference(
                kind=SourceKind.RISK,
                artifact_id="envelope_current_risk_unknown",
                audit_sequence=head.sequence,
                payload_sha256=canonical_sha256(projection),
            )
            return tuple(references), current

    references, current_source = owner.call(publish, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    request = PromotionInput.model_validate(
        {**base.model_dump(mode="python"), "sources": (*base.sources, *references)}
    )
    assert request.version_id == base.version_id
    context = CoreEvaluationContext(
        rechecked_utc_ns=runtime.clock.now_utc_ns(),
        deadline_ns=_WAIT_NS,
        current_owners=(
            CurrentOwnerEvidence(
                owner="RISK",
                source=CoreAuditOwnerSource(reference=current_source),
                freshness="UNKNOWN",
                source_clock_ref=None,
                rechecked_utc_ns=runtime.clock.now_utc_ns(),
                deadline_ns=_WAIT_NS,
                projection_json=canonical_bytes(projection).decode("ascii"),
                projection_sha256=canonical_sha256(projection),
            ),
        ),
        missing_owners=(
            "HUMAN_PROMOTION_APPROVAL_OWNER",
            "LIVE_AUTHORITY_OWNER",
            "PROBATION_OUTCOMES_OWNER",
        ),
        allocation=None,
    )

    def evaluate(
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        command: PromotionInput,
        sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        held = _approval_hold(writer, snapshot, command, sources)
        record = CorePromotionEvaluation.model_validate(
            {
                **held.record.model_dump(mode="python"),
                "kind": "CORE_EVALUATION_V2",
                "context": context,
            }
        )
        return PromotionDecision(state=held.state, niche=held.niche, record=record)

    _, original, digest = await _pending_hold(runtime, request, evaluator=evaluate)
    input_bytes, result_bytes = request.canonical_bytes(), original.canonical_bytes()
    assert len(input_bytes) <= 262_144
    assert len(result_bytes) <= 262_144
    assert len(input_bytes) + len(result_bytes) > 262_144
    receipt = await PromotionRepository(owner).approval_assessment(
        audit_sequence=original.audit_sequence, payload_sha256=digest, deadline_ns=_WAIT_NS
    )
    assert receipt is not None
    assert receipt.request.canonical_bytes() == input_bytes
    assert receipt.result.canonical_bytes() == result_bytes


def test_valid_combined_audit_envelope_may_exceed_one_document_cap(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_valid_combined_audit_envelope_may_exceed_one_document_cap(runtime))
