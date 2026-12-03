"""Original Core read-view DATA; no native HUMAN or economic admission proof.

The fixture stores a controlled local APPROVAL_PENDING HOLD through the original
repository. It uses actual native registered versions and selected Settings
policy publications, but supplies no readiness/gate/financial/approval owner.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_approval_assessment import _counts
from tests.unit.promo.test_promotion_policy import _config, _deadline, _members, _repo, runtime
from trader.learn.promote.approval_proposal import ApprovalProposalSource
from trader.learn.promote.models import (
    ObserveStartInput,
    PromotionDecision,
    PromotionEvaluation,
    PromotionNiche,
    PromotionResult,
    PromotionState,
    SourceKind,
    SourceReference,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.promotion import PromotionRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage
from trader_domain.promotion_approval import ApprovalIntent, ApprovalProposal

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.promote.models import PromotionSnapshot, SourceDocument
    from trader.learn.promote.policy_source import PolicyMember, StoredPromotionPolicy
    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion_policy import CurrentPromotionPolicy

__all__ = ["runtime"]


def _source(store: ExecutionStoreRuntime) -> ApprovalProposalSource:
    return ApprovalProposalSource(PromotionRepository(store.core_writer), _repo(store))


def _intent(proposal: ApprovalProposal) -> ApprovalIntent:
    return ApprovalIntent(
        assessment_audit_sequence=proposal.binding.assessment_audit_sequence,
        assessment_payload_sha256=proposal.binding.assessment_payload_sha256,
        proposal_id=proposal.artifact_id,
        displayed_sha256=proposal.displayed_sha256,
    )


def _hold(
    _writer: WriterConnection,
    snapshot: PromotionSnapshot,
    request: ObserveStartInput,
    _sources: tuple[SourceDocument, ...],
) -> PromotionDecision:
    state = snapshot.state or PromotionState(
        version_id=request.version_id,
        niche_id=request.niche_id,
        stage=Stage.LAB,
        stage_entered_ns=request.recorded_ns,
        policy_ref=request.policy_ref,
        allocation_applied=None,
        alloc_policy_in_force=None,
    )
    return PromotionDecision(
        state=state,
        niche=snapshot.niche or PromotionNiche(niche_id=request.niche_id),
        record=PromotionEvaluation(
            version_id=request.version_id,
            from_stage=state.stage,
            requested_stage=Stage.OBSERVE,
            stage_after=state.stage,
            trigger=request.trigger,
            policy_ref=request.policy_ref,
            evidence_snapshot_id=request.evidence_snapshot_id,
            rows=(),
            verdict=DeskVerdict.HOLD,
            reason="APPROVAL_PENDING",
        ),
    )


def _payload_hash(store: ExecutionStoreRuntime, sequence: int) -> str:
    ((digest,),) = store.core_writer.call(
        lambda writer: writer.query("SELECT payload_hash FROM audit_log WHERE seq=?", (sequence,)),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    return digest


async def _assessment(
    store: ExecutionStoreRuntime, *, include_policy: bool = True
) -> tuple[ObserveStartInput, PromotionResult, str, StoredPromotionPolicy]:
    members = await _members(store)
    _config(store, "promo.require_user_approval", "true")
    policy = await _repo(store).publish(members=members, deadline_ns=_deadline(store))
    request = ObserveStartInput(
        version_id=members[0].version_id,
        niche_id=members[0].niche_id,
        policy_ref=policy.artifact.semantic.policy_ref,
        recorded_ns=store.clock.now_utc_ns(),
        family_id=None,
        candidate_ids=(members[0].version_id,),
        registration_ref=None,
        readiness_ref=None,
        sources=(policy.reference,) if include_policy else (),
    )
    result = await PromotionRepository(store.core_writer).start_observe(
        request,
        operation_id="assessment:proposal-original",
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_hold,
        deadline_ns=_deadline(store),
    )
    assert isinstance(result, PromotionResult)
    return request, result, _payload_hash(store, result.audit_sequence), policy


async def _case_test_get_derives_original_binding_and_display_without_writes_or_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, result, digest, policy = await _assessment(runtime)
    before = _counts(runtime)
    proposal = await _source(runtime).read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(runtime)
    )
    assert proposal is not None
    binding = proposal.binding
    assert binding.operation_id == result.operation_id
    assert binding.version_id == request.version_id
    assert binding.niche_id == request.niche_id
    assert binding.target == "OBSERVE"
    assert binding.policy_ref == request.policy_ref
    assert binding.policy_sha256 == policy.artifact.semantic.policy_sha256
    assert binding.evidence_input_id == request.input_id
    assert binding.evidence_sha256 == request.digest()
    assert binding.expected_revision == result.revision == 1
    assert binding.expected_niche_revision == result.niche_revision == 1
    assert binding.assessment_record_id == result.decision.record.record_id
    assert binding.assessment_audit_sequence == result.audit_sequence
    assert binding.assessment_payload_sha256 == digest
    display = loads_strict(proposal.displayed_json.encode("ascii"))
    assert type(display) is dict
    assert display["recorded_stage"] == "LAB"
    assert display["recorded_allocation_applied"] is None
    assert display["evidence_references"] == [policy.reference.model_dump(mode="python")]
    assert "deadline_ns" not in display
    assert "observed_utc_ns" not in display
    assert ApprovalProposal.from_bytes(proposal.canonical_bytes()) == proposal
    assert _counts(runtime) == before
    assert (
        runtime.core_writer.call(
            lambda writer: writer.query(
                "SELECT seq FROM audit_log WHERE actor='HUMAN' AND action=?",
                ("PROMOTION_APPROVED_V1",),
            )
        )
        == []
    )


def test_get_derives_original_binding_and_display_without_writes_or_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_get_derives_original_binding_and_display_without_writes_or_approval(runtime)
    )


async def _case_test_native_pending_protocol_reuses_same_full_caller_lease_and_exact_intent(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, result, digest, _ = await _assessment(runtime)
    source, deadline = _source(runtime), _deadline(runtime)
    proposal = await source.read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=deadline
    )
    assert proposal is not None
    before = _counts(runtime)

    def pending(writer: WriterConnection) -> ApprovalProposal | None:
        with writer.transaction(), writer.read_budget(lambda: source._deadline(deadline)):
            found = source.pending(writer, _intent(proposal), deadline_ns=deadline)
            assert writer.transaction_active
            return found

    assert runtime.core_writer.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == proposal
    assert source.owner is runtime.core_writer
    assert _counts(runtime) == before


def test_native_pending_protocol_reuses_same_full_caller_lease_and_exact_intent(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_native_pending_protocol_reuses_same_full_caller_lease_and_exact_intent(runtime)
    )


async def _case_test_recheck_clock_and_unrelated_hold_publication_do_not_change_derived_display(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, result, digest, _ = await _assessment(runtime)
    first = await _source(runtime).read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(runtime)
    )
    cast("ManualClock", runtime.clock).step_utc_ns(1_000_000)
    runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "UNRELATED_HOLD_COMPONENT_DATA", {}, AuditContext("SYSTEM", "component.fixture")
        )
    )
    replay = await PromotionRepository(runtime.core_writer).start_observe(
        request,
        operation_id=result.operation_id,
        expected_revision=0,
        expected_niche_revision=0,
        evaluator=_hold,
        deadline_ns=_deadline(runtime),
    )
    assert replay == result
    assert (
        await _source(runtime).read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(runtime),
        )
        == first
    )


def test_recheck_clock_and_unrelated_hold_publication_do_not_change_derived_display(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_recheck_clock_and_unrelated_hold_publication_do_not_change_derived_display(
            runtime
        )
    )


async def _case_test_actual_selected_policy_change_refuses_old_proposal(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, result, digest, _ = await _assessment(runtime)
    original = await _source(runtime).read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(runtime)
    )
    assert original is not None
    _config(runtime, "promo.paper.min_trades", "130")
    before = _counts(runtime)
    assert (
        await _source(runtime).read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(runtime),
        )
        is None
    )
    assert _counts(runtime) == before


def test_actual_selected_policy_change_refuses_old_proposal(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_selected_policy_change_refuses_old_proposal(runtime))


async def _case_test_new_original_hold_revisions_and_evidence_refuse_old_intent(
    runtime: ExecutionStoreRuntime,
) -> None:
    request, first_result, digest, _ = await _assessment(runtime)
    first = await _source(runtime).read(
        audit_sequence=first_result.audit_sequence,
        payload_sha256=digest,
        deadline_ns=_deadline(runtime),
    )
    assert first is not None
    payload = {"component": "additional original evidence DATA; no verdict"}
    head = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "OBSERVE_COMPONENT_DATA", payload, AuditContext("SYSTEM", "component.fixture")
        )
    )
    extra = SourceReference(
        kind=SourceKind.OBSERVE,
        artifact_id="observe:component-additional",
        audit_sequence=head.sequence,
        payload_sha256=canonical_sha256(payload),
    )
    changed = ObserveStartInput.model_validate(
        {**request.model_dump(mode="python"), "sources": (*request.sources, extra)}, strict=True
    )
    later = await PromotionRepository(runtime.core_writer).start_observe(
        changed,
        operation_id="assessment:proposal-later",
        expected_revision=first_result.revision,
        expected_niche_revision=first_result.niche_revision,
        evaluator=_hold,
        deadline_ns=_deadline(runtime),
    )
    assert isinstance(later, PromotionResult)
    assert (
        await _source(runtime).read(
            audit_sequence=first_result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(runtime),
        )
        is None
    )
    new_proposal = await _source(runtime).read(
        audit_sequence=later.audit_sequence,
        payload_sha256=_payload_hash(runtime, later.audit_sequence),
        deadline_ns=_deadline(runtime),
    )
    assert new_proposal is not None
    assert new_proposal.binding.expected_revision == later.revision == 2
    assert new_proposal.binding.evidence_sha256 != first.binding.evidence_sha256
    assert new_proposal.displayed_sha256 != first.displayed_sha256
    assert new_proposal.artifact_id != first.artifact_id


def test_new_original_hold_revisions_and_evidence_refuse_old_intent(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_new_original_hold_revisions_and_evidence_refuse_old_intent(runtime))


async def _case_test_browser_original_reference_or_display_mismatch_never_becomes_approval(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    _, result, digest, _ = await _assessment(runtime)
    source = _source(runtime)
    proposal = await source.read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(runtime)
    )
    assert proposal is not None
    intent = _intent(proposal).model_copy(update={field: "0" * 64})
    before, deadline = _counts(runtime), _deadline(runtime)

    def pending(writer: WriterConnection) -> ApprovalProposal | None:
        with writer.transaction():
            return source.pending(writer, intent, deadline_ns=deadline)

    assert runtime.core_writer.call(pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) is None
    assert _counts(runtime) == before


@pytest.mark.parametrize("field", ["proposal_id", "displayed_sha256", "assessment_payload_sha256"])
def test_browser_original_reference_or_display_mismatch_never_becomes_approval(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    run_case(
        _case_test_browser_original_reference_or_display_mismatch_never_becomes_approval(
            runtime, field
        )
    )


async def _case_test_missing_original_policy_source_stays_unavailable_without_get_write(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, result, digest, _ = await _assessment(runtime, include_policy=False)
    before = _counts(runtime)
    assert (
        await _source(runtime).read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(runtime),
        )
        is None
    )
    assert _counts(runtime) == before


def test_missing_original_policy_source_stays_unavailable_without_get_write(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_missing_original_policy_source_stays_unavailable_without_get_write(runtime))


async def _case_test_actual_reopen_preserves_original_proposal_bytes_and_assessment_identity(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    _, result, digest, _ = await _assessment(runtime)
    original = await _source(runtime).read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(runtime)
    )
    assert original is not None
    runtime.close()
    restarted = ExecutionStoreRuntime(
        ManualClock(1000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        restarted.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        restored = await _source(restarted).read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(restarted),
        )
        assert restored is not None
        assert restored.canonical_bytes() == original.canonical_bytes()
        assert restored.binding.operation_id == result.operation_id
    finally:
        restarted.close()


def test_actual_reopen_preserves_original_proposal_bytes_and_assessment_identity(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    run_case(
        _case_test_actual_reopen_preserves_original_proposal_bytes_and_assessment_identity(
            runtime, tmp_path
        )
    )


async def _case_test_original_deadline_before_and_after_native_policy_read(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, result, digest, _ = await _assessment(runtime)
    source = _source(runtime)
    before = _counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await source.read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=runtime.clock.monotonic_ns(),
        )
    original = source.policies.current_pending

    def delayed(
        writer: WriterConnection,
        *,
        reference: SourceReference,
        member: PolicyMember,
        deadline_ns: int,
    ) -> CurrentPromotionPolicy | None:
        found = original(writer, reference=reference, member=member, deadline_ns=deadline_ns)
        cast("ManualClock", runtime.clock).advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000)
        return found

    monkeypatch.setattr(source.policies, "current_pending", delayed)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await source.read(
            audit_sequence=result.audit_sequence,
            payload_sha256=digest,
            deadline_ns=_deadline(runtime),
        )
    assert _counts(runtime) == before


def test_original_deadline_before_and_after_native_policy_read(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(_case_test_original_deadline_before_and_after_native_policy_read(runtime, monkeypatch))
