"""Controlled issuer DATA mechanics; never real paired/native HUMAN acceptance.

The original native repository publishes a component admission record through a
deliberately controlled issuer below. Its PID/UID/device values are fixture DATA,
not native OS/portal observations or permission. These controls exercise stored
act applicability and the Core predicate only. Every financial/readiness owner
stays unwired, and no test performs a promotion or claims actual HUMAN admission.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_approval_assessment import _counts
from tests.unit.promo.test_approval_proposal import _assessment, _hold, _intent, _source, runtime
from tests.unit.promo.test_promotion_policy import _config, _deadline
from trader.learn.promote.approval_effect import approved_effect_operation_id
from trader.learn.promote.approval_owner import ApprovalOwnerSource
from trader.learn.promote.desk import CorePromotionDesk, _Evaluation, _Operation
from trader.learn.promote.desk_sources import (
    HumanPromotionApproval,
    MissingOwner,
    UnwiredPromotionOwners,
)
from trader.learn.promote.models import (
    ObserveStartInput,
    PromotionResult,
    SourceKind,
    SourceReference,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.promotion_approval import PromotionApprovalRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage
from trader_domain.promotion_approval import ApprovalAdmissionRecord, ApprovalIntent

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.promotion_approval import ApprovalArtifact, ApprovalProposal, ApprovalReceipt

__all__ = ["runtime"]


class ControlledIssuerData:
    """Component protocol fixture, with no native ingress or authentication claim."""

    def __init__(self, store: ExecutionStoreRuntime, intent: ApprovalIntent) -> None:
        self.clock, self.intent = store.clock, intent
        self.deadline_ns = _deadline(store)
        self.used = False

    def recheck(self) -> None:
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise TimeoutError("CONTROLLED_COMPONENT_DEADLINE")

    def observed(self) -> ApprovalAdmissionRecord:
        self.recheck()
        assert not self.used
        self.used = True
        return ApprovalAdmissionRecord(
            session_id="1" * 32,
            intent_sha256=self.intent.body_sha256,
            peer_pid=11,
            peer_uid=22,
            peer_gid=33,
            device_digest="2" * 64,
            method="POST",
            accepted_utc_ns=self.clock.now_utc_ns(),
        )


def _owner(store: ExecutionStoreRuntime) -> ApprovalOwnerSource:
    proposals = _source(store)
    return ApprovalOwnerSource(PromotionApprovalRepository(store.core_writer, proposals), proposals)


async def _accepted_data(
    store: ExecutionStoreRuntime,
) -> tuple[
    ObserveStartInput, PromotionResult, ApprovalArtifact, ApprovalReceipt, ObserveStartInput
]:
    original, result, digest, _ = await _assessment(store)
    owner = _owner(store)
    proposal = await owner.proposals.read(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(store)
    )
    assert proposal is not None
    issuer = ControlledIssuerData(store, _intent(proposal))
    receipt = await owner.approvals.publish(issuer)
    assert receipt is not None
    saved = await owner.approvals.read_at(receipt.audit_sequence, deadline_ns=_deadline(store))
    assert saved is not None
    artifact, original_receipt = saved
    assert original_receipt == receipt
    cast("ManualClock", store.clock).step_utc_ns(100)
    reference = SourceReference(
        kind=SourceKind.HUMAN_APPROVAL,
        artifact_id=receipt.artifact_id,
        audit_sequence=receipt.audit_sequence,
        payload_sha256=receipt.payload_sha256,
    )
    effect = ObserveStartInput.model_validate(
        {
            **original.model_dump(mode="python"),
            "recorded_ns": store.clock.now_utc_ns(),
            "sources": (*original.sources, reference),
        },
        strict=True,
    )
    return original, result, artifact, receipt, effect


def _read(
    store: ExecutionStoreRuntime,
    request: ObserveStartInput,
    operation_id: str,
    *,
    owner: ApprovalOwnerSource | None = None,
) -> HumanPromotionApproval | MissingOwner:
    owner = _owner(store) if owner is None else owner
    deadline = _deadline(store)

    def read(writer: WriterConnection) -> HumanPromotionApproval | MissingOwner:
        with writer.transaction(), writer.read_budget(lambda: owner._deadline(deadline)):
            return owner.read_pending(
                writer, request, operation_id=operation_id, deadline_ns=deadline
            )

    return store.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _case_controlled_published_data_binds_original_assessment_and_new_effect_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, held, artifact, native, effect = await _accepted_data(runtime)
    before = _counts(runtime)
    operation = approved_effect_operation_id(native)
    found = _read(runtime, effect, operation)
    assert isinstance(found, HumanPromotionApproval)
    assert found.current_assessment == found.approved_assessment
    assert found.current_assessment.operation_id == held.operation_id
    assert found.current_assessment.expected_revision == held.revision
    assert found.current_assessment.expected_niche_revision == held.niche_revision
    assert found.current_assessment.evidence_references == original.sources
    assert found.native_receipt == native
    assert found.receipt.freshness == "CURRENT"
    assert found.receipt.rechecked_utc_ns == runtime.clock.now_utc_ns()
    assert found.receipt.source_clock_ref is not None
    assert str(native.audit_sequence) in found.receipt.source_clock_ref
    assert native.payload_sha256 in found.receipt.source_clock_ref
    assert str(artifact.admission.accepted_utc_ns) in found.receipt.source_clock_ref
    assert artifact.proposal.binding.evidence_sha256 == original.digest()
    assert effect.digest() != original.digest()
    projection = loads_strict(found.receipt.original_projection_json.encode("ascii"))
    assert type(projection) is dict
    assert projection["effect_operation_id"] == operation
    assert projection["effect_input_sha256"] == effect.digest()
    assert projection["accepted_utc_ns"] == artifact.admission.accepted_utc_ns
    assert "peer_uid" not in projection
    assert "pairing_healthy" not in projection
    assert _counts(runtime) == before
    assert held.decision.state.stage is Stage.LAB
    assert held.decision.record.verdict is DeskVerdict.HOLD
    assert (
        await PromotionRepository(runtime.core_writer).operation(
            held.operation_id, deadline_ns=_deadline(runtime)
        )
        == held
    )
    assert (
        await PromotionRepository(runtime.core_writer).operation(
            operation, deadline_ns=_deadline(runtime)
        )
        is None
    )


def test_controlled_published_data_binds_original_assessment_and_new_effect_without_writes(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_controlled_published_data_binds_original_assessment_and_new_effect_without_writes(
            runtime
        )
    )


async def _case_test_controlled_applicability_matches_core_approval_with_other_owners_missing(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, held, _, native, effect = await _accepted_data(runtime)
    source, deadline = _owner(runtime), _deadline(runtime)
    operation = approved_effect_operation_id(native)
    repository = PromotionRepository(runtime.core_writer)
    owner = repository.owner

    def read(writer: WriterConnection) -> None:
        with writer.transaction():
            found = source.read_pending(
                writer, effect, operation_id=operation, deadline_ns=deadline
            )
            assert isinstance(found, HumanPromotionApproval)
            snapshot = repository.capture_pending(
                writer, effect.version_id, effect.niche_id, deadline_ns=deadline
            )
            ports = UnwiredPromotionOwners()
            facts = ports.read(
                writer, snapshot, effect, (), operation_id=operation, deadline_ns=deadline
            )
            assert isinstance(facts.risk, MissingOwner)
            assert isinstance(facts.authority, MissingOwner)
            desk = CorePromotionDesk(repository, ports)
            evaluation = _Evaluation(
                effect,
                snapshot,
                (),
                replace(facts, approval=found),
                runtime.clock.now_utc_ns(),
                _Operation(desk, operation, deadline),
            )
            assert CorePromotionDesk._approval(evaluation)
            wrong = replace(evaluation, operation=_Operation(desk, held.operation_id, deadline))
            assert not CorePromotionDesk._approval(wrong)

    before = _counts(runtime)
    owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


def test_controlled_applicability_matches_core_approval_with_other_owners_missing(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_controlled_applicability_matches_core_approval_with_other_owners_missing(runtime)
    )


async def _case_test_only_exact_receipt_derived_effect_operation_can_consume_applicability(
    runtime: ExecutionStoreRuntime, old_operation: bool
) -> None:
    _, held, _, _, effect = await _accepted_data(runtime)
    assert isinstance(
        _read(runtime, effect, held.operation_id if old_operation else "unrelated:effect"),
        MissingOwner,
    )


@pytest.mark.parametrize("old_operation", [True, False])
def test_only_exact_receipt_derived_effect_operation_can_consume_applicability(
    runtime: ExecutionStoreRuntime, old_operation: bool
) -> None:
    run_case(
        _case_test_only_exact_receipt_derived_effect_operation_can_consume_applicability(
            runtime, old_operation
        )
    )


async def _case_test_current_command_must_reference_original_native_publication_coordinates(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    _, held, _, native, effect = await _accepted_data(runtime)
    human = next(source for source in effect.sources if source.kind is SourceKind.HUMAN_APPROVAL)
    changed_ref = human.model_copy(
        update={field: held.audit_sequence if field == "audit_sequence" else "0" * 64}
    )
    changed = effect.model_copy(
        update={
            "sources": tuple(
                changed_ref if source == human else source for source in effect.sources
            )
        }
    )
    assert isinstance(_read(runtime, changed, approved_effect_operation_id(native)), MissingOwner)


@pytest.mark.parametrize("field", ["artifact_id", "payload_sha256", "audit_sequence"])
def test_current_command_must_reference_original_native_publication_coordinates(
    runtime: ExecutionStoreRuntime, field: str
) -> None:
    run_case(
        _case_test_current_command_must_reference_original_native_publication_coordinates(
            runtime, field
        )
    )


async def _case_test_current_selected_policy_change_refuses_recorded_approval_applicability(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, _, _, native, effect = await _accepted_data(runtime)
    _config(runtime, "promo.paper.min_trades", "180")
    before = _counts(runtime)
    assert isinstance(_read(runtime, effect, approved_effect_operation_id(native)), MissingOwner)
    assert _counts(runtime) == before


def test_current_selected_policy_change_refuses_recorded_approval_applicability(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_current_selected_policy_change_refuses_recorded_approval_applicability(runtime)
    )


async def _case_test_original_human_publication_must_be_available_at_immutable_effect_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, _, _, native, effect = await _accepted_data(runtime)
    before_act = effect.model_copy(update={"recorded_ns": 0})
    before = _counts(runtime)
    assert isinstance(
        _read(runtime, before_act, approved_effect_operation_id(native)), MissingOwner
    )
    assert isinstance(
        _read(runtime, effect, approved_effect_operation_id(native)), HumanPromotionApproval
    )
    assert _counts(runtime) == before


def test_original_human_publication_must_be_available_at_immutable_effect_cut(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_original_human_publication_must_be_available_at_immutable_effect_cut(runtime)
    )


async def _case_test_later_original_hold_revision_refuses_old_approval_without_rewriting_it(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, held, _, native, effect = await _accepted_data(runtime)
    later = await PromotionRepository(runtime.core_writer).start_observe(
        original,
        operation_id="assessment:owner-later",
        expected_revision=held.revision,
        expected_niche_revision=held.niche_revision,
        evaluator=_hold,
        deadline_ns=_deadline(runtime),
    )
    assert isinstance(later, PromotionResult)
    assert later.revision == held.revision + 1
    assert isinstance(_read(runtime, effect, approved_effect_operation_id(native)), MissingOwner)
    assert (
        await PromotionRepository(runtime.core_writer).operation(
            held.operation_id, deadline_ns=_deadline(runtime)
        )
        == held
    )


def test_later_original_hold_revision_refuses_old_approval_without_rewriting_it(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_later_original_hold_revision_refuses_old_approval_without_rewriting_it(runtime)
    )


async def _case_test_fresh_owner_refs_are_not_static_evidence_or_financial_permission(
    runtime: ExecutionStoreRuntime, kind: SourceKind
) -> None:
    _, _, _, native, effect = await _accepted_data(runtime)
    payload = {"component": "new current observation DATA only", "kind": kind.value}
    head = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "CURRENT_OWNER_COMPONENT_DATA", payload, AuditContext("SYSTEM", "component.fixture")
        )
    )
    current = SourceReference(
        kind=kind,
        artifact_id="component:current",
        audit_sequence=head.sequence,
        payload_sha256=canonical_sha256(payload),
    )
    updated = effect.model_copy(update={"sources": (*effect.sources, current)})
    assert isinstance(
        _read(runtime, updated, approved_effect_operation_id(native)), HumanPromotionApproval
    )


@pytest.mark.parametrize("kind", [SourceKind.RISK, SourceKind.LIVE_AUTHORITY, SourceKind.MONITOR])
def test_fresh_owner_refs_are_not_static_evidence_or_financial_permission(
    runtime: ExecutionStoreRuntime, kind: SourceKind
) -> None:
    run_case(
        _case_test_fresh_owner_refs_are_not_static_evidence_or_financial_permission(runtime, kind)
    )


async def _case_test_static_evidence_change_is_not_covered_by_recorded_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    _, _, _, native, effect = await _accepted_data(runtime)
    payload = {"component": "different immutable static observation"}
    head = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).append(
            "STATIC_OWNER_COMPONENT_DATA", payload, AuditContext("SYSTEM", "component.fixture")
        )
    )
    extra = SourceReference(
        kind=SourceKind.OBSERVE,
        artifact_id="component:static",
        audit_sequence=head.sequence,
        payload_sha256=canonical_sha256(payload),
    )
    changed = effect.model_copy(update={"sources": (*effect.sources, extra)})
    assert isinstance(_read(runtime, changed, approved_effect_operation_id(native)), MissingOwner)


def test_static_evidence_change_is_not_covered_by_recorded_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_static_evidence_change_is_not_covered_by_recorded_approval(runtime))


async def _case_test_original_pending_read_and_owner_recover_after_restart(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    _, _, artifact, native, effect = await _accepted_data(runtime)
    runtime.close()
    restarted = ExecutionStoreRuntime(
        ManualClock(1000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        restarted.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = _owner(restarted)
        deadline = _deadline(restarted)

        def read(writer: WriterConnection) -> None:
            with writer.transaction(), writer.read_budget(lambda: owner._deadline(deadline)):
                assert owner.approvals.read_pending(
                    writer, native.audit_sequence, deadline_ns=deadline
                ) == (artifact, native)
                found = owner.read_pending(
                    writer,
                    effect,
                    operation_id=approved_effect_operation_id(native),
                    deadline_ns=deadline,
                )
                assert isinstance(found, HumanPromotionApproval)
                assert found.native_receipt == native
                assert found.receipt.rechecked_utc_ns == restarted.clock.now_utc_ns()
                assert found.receipt.source_clock_ref is not None
                assert str(artifact.admission.accepted_utc_ns) in found.receipt.source_clock_ref

        before = _counts(restarted)
        restarted.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert _counts(restarted) == before
    finally:
        restarted.close()


def test_original_pending_read_and_owner_recover_after_restart(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    run_case(_case_test_original_pending_read_and_owner_recover_after_restart(runtime, tmp_path))


async def _case_test_missing_source_and_missing_caller_full_never_return_applicable_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, _, _, native, effect = await _accepted_data(runtime)
    assert isinstance(_read(runtime, original, approved_effect_operation_id(native)), MissingOwner)
    owner = _owner(runtime)
    with pytest.raises(ValueError, match="CALLER_FULL_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: owner.read_pending(
                writer,
                effect,
                operation_id=approved_effect_operation_id(native),
                deadline_ns=_deadline(runtime),
            )
        )


def test_missing_source_and_missing_caller_full_never_return_applicable_approval(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_missing_source_and_missing_caller_full_never_return_applicable_approval(runtime)
    )


async def _case_test_deadline_is_retained_before_and_after_actual_native_proposal_read(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, _, native, effect = await _accepted_data(runtime)
    owner = _owner(runtime)
    before = _counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        runtime.core_writer.call(
            lambda writer: owner.read_pending(
                writer,
                effect,
                operation_id=approved_effect_operation_id(native),
                deadline_ns=runtime.clock.monotonic_ns(),
            )
        )
    original = owner.proposals.pending

    def delayed(
        writer: WriterConnection, intent: ApprovalIntent, *, deadline_ns: int
    ) -> ApprovalProposal | None:
        proposal = original(writer, intent, deadline_ns=deadline_ns)
        cast("ManualClock", runtime.clock).advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000)
        return proposal

    monkeypatch.setattr(owner.proposals, "pending", delayed)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        _read(runtime, effect, approved_effect_operation_id(native), owner=owner)
    assert _counts(runtime) == before


def test_deadline_is_retained_before_and_after_actual_native_proposal_read(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_deadline_is_retained_before_and_after_actual_native_proposal_read(
            runtime, monkeypatch
        )
    )
