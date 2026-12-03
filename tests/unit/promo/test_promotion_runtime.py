"""Concrete native promotion composition DATA; no pairing or LIVE acceptance."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_original_bootstrap import counts, effects
from tests.unit.promo.test_original_owners import BOUND, WAIT_NS, case, runtime
from tests.unit.promo.test_promotion_policy import _config
from trader.learn.promote.desk_sources import MissingOwner, UnwiredPromotionOwners
from trader.learn.promote.models import CorePromotionEvaluation, ObserveStartResult
from trader.learn.promote.original_owners import OriginalPromotionOwners
from trader.learn.promote.runtime import PromotionRuntime
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from trader.learn.promote.desk_sources import DeskOwnerFacts, PromotionOwnerPorts
    from trader.learn.promote.models import PromotionCommand, PromotionSnapshot, SourceDocument
    from trader.store.connection import WriterConnection

__all__ = ["runtime"]


def composition(
    store: ExecutionStoreRuntime,
    *,
    current: PromotionOwnerPorts | None = None,
    owner: WriterThread | None = None,
) -> PromotionRuntime:
    return PromotionRuntime(
        store.core_writer if owner is None else owner,
        max_definition_bytes=BOUND,
        max_audit_rows=4096,
        max_origin_records=64,
        max_origin_bytes=BOUND,
        remaining_original_current_ports=current,
    )


def payload_hash(store: ExecutionStoreRuntime, sequence: int) -> str:
    ((digest,),) = store.core_writer.call(
        lambda writer: writer.query("SELECT payload_hash FROM audit_log WHERE seq=?", (sequence,)),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    return digest


class CurrentMissingSources:
    """Explicit unit current-port DATA; no owner/clock attribute or healthy default."""

    def __init__(self) -> None:
        self.calls = 0
        self.facts: DeskOwnerFacts | None = None

    def read(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionCommand,
        sources: tuple[SourceDocument, ...],
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> DeskOwnerFacts:
        assert writer.transaction_active
        self.calls += 1
        self.facts = replace(
            UnwiredPromotionOwners().read(
                writer,
                snapshot,
                request,
                sources,
                operation_id=operation_id,
                deadline_ns=deadline_ns,
            ),
            readiness=MissingOwner("ORIGINAL_READINESS_UNAVAILABLE"),
            risk=MissingOwner("ORIGINAL_P6_RISK_UNAVAILABLE"),
            authority=MissingOwner("ORIGINAL_LIVE_AUTHORITY_UNAVAILABLE"),
            probation=MissingOwner("ORIGINAL_PROBATION_UNAVAILABLE"),
            approval=MissingOwner("UNRESOLVED_EXTERNAL_APPROVAL"),
        )
        return self.facts


async def _case_test_constructor_only_composes_same_original_objects_without_writer_job_or_effect(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await case(runtime)
    before, financial = counts(runtime), effects(runtime)
    owner = runtime.core_writer

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("PromotionRuntime construction opened a Store job")

    with monkeypatch.context() as patch:
        patch.setattr(WriterThread, "call", forbidden)
        patch.setattr(WriterThread, "run", forbidden)
        composed = composition(runtime, owner=owner)
    owners = composed.desk.owners
    assert isinstance(owners, OriginalPromotionOwners)
    assert composed.owner is composed.desk.repository.owner is runtime.core_writer
    assert composed.clock is owners.clock is composed.proposals.clock is composed.approvals.clock
    assert composed.proposals.promotions is composed.desk.repository
    assert composed.catalogue.repository is composed.desk.repository
    assert composed.desk.repository.strategies is owners.strategies
    assert composed.proposals.policies is owners.policies
    assert composed.approvals.proposals is composed.proposals
    assert composed.approval_owner.proposals is composed.proposals
    assert composed.approval_owner.approvals is composed.approvals
    assert counts(runtime) == before
    assert effects(runtime) == financial


def test_constructor_only_composes_same_original_objects_without_writer_job_or_effect(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_constructor_only_composes_same_original_objects_without_writer_job_or_effect(
            runtime, monkeypatch
        )
    )


async def _case_test_public_composed_desk_bootstrap_and_original_status_reopen_without_orders(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    composed = composition(runtime)
    result = await composed.desk.start_observe(
        original.request,
        operation_id="composed-original-bootstrap",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert result.decision.record.verdict is DeskVerdict.PROMOTE
    assert result.decision.state.stage is Stage.OBSERVE
    assert result.decision.state.allocation_applied is None
    assert result.decision.state.alloc_policy_in_force is None
    cut = await composed.desk.repository.stage_assignment(
        original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
    )
    assert cut is not None
    assert cut.original_audit_sequence == result.audit_sequence
    assert cut.stage_entered_ns == original.request.recorded_ns
    before = counts(runtime)
    page = loads_strict(
        await composed.catalogue.read_catalogue(
            cursor=None, limit=1, max_bytes=BOUND, deadline_ns=WAIT_NS
        )
    )
    assert isinstance(page, dict)
    assert len(page["items"]) == 1
    assert page["items"][0]["registration"]["strategy_version_id"] in original.request.candidate_ids
    assert counts(runtime) == before
    assert (
        await composed.desk.start_observe(
            original.request,
            operation_id="composed-original-bootstrap",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
        == result
    )
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)
    settings, clock = runtime.core_writer.settings, runtime.clock
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        recovered = composition(reopened)
        assert (
            await recovered.desk.repository.operation(
                "composed-original-bootstrap", deadline_ns=WAIT_NS
            )
            == result
        )
        assignment = await recovered.desk.repository.stage_assignment(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        assert assignment is not None
        assert assignment.stage_entered_ns == cut.stage_entered_ns
        assert assignment.original_audit_sequence == cut.original_audit_sequence
        assert effects(reopened) == ((0,) * 9,)
    finally:
        reopened.close()


def test_public_composed_desk_bootstrap_and_original_status_reopen_without_orders(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_public_composed_desk_bootstrap_and_original_status_reopen_without_orders(runtime)
    )


async def _case_composed_approval_required_hold_has_original_proposal_but_no_human_applicability(
    runtime: ExecutionStoreRuntime,
) -> None:
    _config(runtime, "promo.require_user_approval", "true")
    original = await case(runtime)
    composed = composition(runtime)
    held = await composed.desk.start_observe(
        original.request,
        operation_id="composed-approval-hold",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(held, ObserveStartResult)
    assert held.decision.record.reason == "APPROVAL_PENDING"
    assert held.decision.state.stage is Stage.LAB
    assert held.decision.state.allocation_applied is None
    digest = payload_hash(runtime, held.audit_sequence)
    before = counts(runtime)
    proposal = await composed.proposals.read(
        audit_sequence=held.audit_sequence, payload_sha256=digest, deadline_ns=WAIT_NS
    )
    assert proposal is not None
    assert proposal.binding.operation_id == held.operation_id
    assert proposal.binding.assessment_record_id == held.decision.record.record_id
    assert proposal.binding.expected_revision == held.revision
    assert proposal.binding.expected_niche_revision == held.niche_revision
    assert proposal.binding.policy_sha256 == original.policy.artifact.semantic.policy_sha256
    assert await composed.approvals.read_at(held.audit_sequence, deadline_ns=WAIT_NS) is None

    def applicability(writer: WriterConnection) -> MissingOwner:
        with writer.transaction():
            missing = composed.approval_owner.read_pending(
                writer,
                original.request,
                operation_id="composed-without-human-act",
                deadline_ns=WAIT_NS,
            )
            assert isinstance(missing, MissingOwner)
            return missing

    missing = runtime.core_writer.call(applicability, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert missing.name == "HUMAN_PROMOTION_APPROVAL_OWNER"
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_composed_approval_required_hold_has_original_proposal_but_no_human_applicability(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_composed_approval_required_hold_has_original_proposal_but_no_human_applicability(
            runtime
        )
    )


async def _case_test_current_ports_survive_and_native_approval_applicability_is_read_on_same_full(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = await case(runtime)
    current = CurrentMissingSources()
    composed = composition(runtime, current=current)
    owners = composed.desk.owners
    assert isinstance(owners, OriginalPromotionOwners)
    before = counts(runtime)

    def admitted(writer: WriterConnection) -> DeskOwnerFacts:
        with writer.transaction():
            snapshot = composed.desk.repository.capture_pending(
                writer, original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
            )

            def forbidden(*_args: object, **_kwargs: object) -> None:
                pytest.fail("current owner/approval composition opened a nested Writer job")

            with monkeypatch.context() as patch:
                patch.setattr(WriterThread, "call", forbidden)
                patch.setattr(WriterThread, "run", forbidden)
                return owners.remaining.read(
                    writer,
                    snapshot,
                    original.request,
                    original.documents,
                    operation_id="composed-current-read",
                    deadline_ns=WAIT_NS,
                )

    facts = runtime.core_writer.call(admitted, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert current.calls == 1
    assert current.facts is not None
    assert facts.risk is current.facts.risk
    assert facts.authority is current.facts.authority
    assert facts.probation is current.facts.probation
    assert facts.readiness is current.facts.readiness
    assert isinstance(facts.approval, MissingOwner)
    assert facts.approval.name == "HUMAN_PROMOTION_APPROVAL_OWNER"
    assert counts(runtime) == before
    result = await composed.desk.start_observe(
        original.request,
        operation_id="composed-current-bootstrap",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert result.decision.state.stage is Stage.OBSERVE
    assert isinstance(result.decision.record, CorePromotionEvaluation)
    missing = result.decision.record.context.missing_owners
    assert "ORIGINAL_P6_RISK_UNAVAILABLE" in missing
    assert "ORIGINAL_LIVE_AUTHORITY_UNAVAILABLE" in missing
    assert "ORIGINAL_PROBATION_UNAVAILABLE" in missing
    assert "HUMAN_PROMOTION_APPROVAL_OWNER" in missing
    assert "UNRESOLVED_EXTERNAL_APPROVAL" not in missing
    assert effects(runtime) == ((0,) * 9,)


def test_current_ports_survive_and_native_approval_applicability_is_read_on_same_full(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_current_ports_survive_and_native_approval_applicability_is_read_on_same_full(
            runtime, monkeypatch
        )
    )
