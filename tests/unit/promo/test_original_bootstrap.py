"""Public native DATA bootstrap: real Core owners, with no trading/health acceptance."""

from __future__ import annotations

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_original_owners import WAIT_NS, adapter, case, runtime
from tests.unit.promo.test_promotion_policy import _config
from trader.learn.promote.desk import CorePromotionDesk
from trader.learn.promote.models import (
    ObserveStartInput,
    ObserveStartResult,
    PromotionInput,
    PromotionResult,
    SourceKind,
    decode_promotion_result,
)
from trader.learn.promote.original_owners import OriginalOwnersError
from trader.store.repos.promotion import PromotionConflictError, PromotionRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import Stage

__all__ = ["runtime"]


def desk(store: ExecutionStoreRuntime) -> CorePromotionDesk:
    return CorePromotionDesk(PromotionRepository(store.core_writer), adapter(store))


def effects(store: ExecutionStoreRuntime) -> tuple[tuple[object, ...], ...]:
    return tuple(
        store.core_writer.call(
            lambda writer: writer.query(
                "SELECT (SELECT COUNT(*) FROM trade_intent),(SELECT COUNT(*) FROM dispatch),"
                '(SELECT COUNT(*) FROM "order"),(SELECT COUNT(*) FROM order_event),'
                "(SELECT COUNT(*) FROM fill),(SELECT COUNT(*) FROM position),"
                "(SELECT COUNT(*) FROM trade),(SELECT COUNT(*) FROM risk_reservation),"
                "(SELECT COUNT(*) FROM live_authorization)"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    )


def counts(store: ExecutionStoreRuntime) -> tuple[tuple[object, ...], ...]:
    return tuple(
        store.core_writer.call(
            lambda writer: writer.query(
                "SELECT (SELECT COUNT(*) FROM audit_log),(SELECT COUNT(*) FROM promotion_record),"
                "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_niche),"
                "(SELECT COUNT(*) FROM evidence_snapshot),(SELECT COUNT(*) FROM stage_history)"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    )


def startup_baseline(
    store: ExecutionStoreRuntime, previous: tuple[tuple[object, ...], ...]
) -> tuple[tuple[object, ...], ...]:
    """Opening the original runtime appends its actual startup grade, independently."""
    current = counts(store)
    previous_audits, current_audits = previous[0][0], current[0][0]
    assert type(previous_audits) is type(current_audits) is int
    assert current_audits > previous_audits
    assert current[0][1:] == previous[0][1:]
    ((action, actor, component),) = store.core_writer.call(
        lambda writer: writer.query(
            "SELECT action,actor,component FROM audit_log ORDER BY seq DESC LIMIT 1"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert action == "SQLITE_STARTUP_GRADE"
    assert actor == "SYSTEM"
    assert component == "execution.store.startup"
    return current


def assert_observe_assignment(result: ObserveStartResult, recorded_ns: int) -> None:
    assert result.decision.record.verdict is DeskVerdict.PROMOTE
    assert result.decision.record.reason == "OBSERVE_STARTED"
    assert result.decision.state.stage is Stage.OBSERVE
    assert result.decision.state.stage_entered_ns == recorded_ns
    assert result.decision.state.allocation_applied is None
    assert result.decision.state.alloc_policy_in_force is None
    assert not any(row.name == "observe_readiness" for row in result.decision.record.rows)


async def _case_test_public_default_policy_bootstrap_creates_original_observe_cut_and_recovers(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    assert original.policy.artifact.semantic.active_values()["promo.require_user_approval"] is False
    assert not any(
        source.reference.kind is SourceKind.OBSERVE_READINESS for source in original.documents
    )
    assert original.request.readiness_ref is None
    assert not {"gate", "target"} & original.request.model_dump().keys()
    before = effects(runtime)
    assert before == ((0,) * 9,)
    consumer = desk(runtime)
    result = await consumer.start_observe(
        original.request,
        operation_id="original-bootstrap",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert_observe_assignment(result, original.request.recorded_ns)
    assert (
        decode_promotion_result(result.canonical_bytes()).canonical_bytes()
        == result.canonical_bytes()
    )
    repository = consumer.repository
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(10)
    assignment = await repository.stage_assignment(
        original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
    )
    assert assignment is not None
    assert assignment.stage is Stage.OBSERVE
    assert assignment.stage_entered_ns == original.request.recorded_ns
    assert assignment.stage_entered_ns < clock.now_utc_ns()
    assert assignment.original_audit_sequence == result.audit_sequence
    assert assignment.prm_record_id == result.decision.record.record_id
    assert assignment.revision == result.revision == 1
    assert assignment.current_niche_revision == result.niche_revision == 1
    ((digest,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert assignment.payload_sha256 == digest
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT from_stage,to_stage FROM stage_history"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [("LAB", "OBSERVE")]
    settings, committed = runtime.core_writer.settings, counts(runtime)
    assert (
        await consumer.start_observe(
            original.request,
            operation_id="original-bootstrap",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
        == result
    )
    assert counts(runtime) == committed
    assert effects(runtime) == before
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        committed = startup_baseline(reopened, committed)
        recovered = desk(reopened)
        assert (
            await recovered.repository.operation("original-bootstrap", deadline_ns=WAIT_NS)
            == result
        )
        assert (
            await recovered.start_observe(
                original.request,
                operation_id="original-bootstrap",
                expected_revision=0,
                expected_niche_revision=0,
                deadline_ns=WAIT_NS,
            )
            == result
        )
        original_cut = await recovered.repository.stage_assignment(
            original.request.version_id, original.request.niche_id, deadline_ns=WAIT_NS
        )
        assert original_cut is not None
        assert original_cut.stage_entered_ns == assignment.stage_entered_ns
        assert original_cut.original_audit_sequence == assignment.original_audit_sequence
        assert original_cut.payload_sha256 == assignment.payload_sha256
        assert counts(reopened) == committed
        assert effects(reopened) == before
    finally:
        reopened.close()


def test_public_default_policy_bootstrap_creates_original_observe_cut_and_recovers(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_public_default_policy_bootstrap_creates_original_observe_cut_and_recovers(
            runtime
        )
    )


async def _case_public_bootstrap_original_approval_switch_holds_lab_assessment_without_human_port(
    runtime: ExecutionStoreRuntime,
) -> None:
    # Original audited Settings-row DATA fixture, never a production HUMAN receipt.
    _config(runtime, "promo.require_user_approval", "true")
    original = await case(runtime)
    assert original.policy.artifact.semantic.active_values()["promo.require_user_approval"] is True
    consumer = desk(runtime)
    result = await consumer.start_observe(
        original.request,
        operation_id="original-bootstrap-approval",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert result.decision.record.verdict is DeskVerdict.HOLD
    assert result.decision.record.reason == "APPROVAL_PENDING"
    assert result.decision.state.stage is Stage.LAB
    assert result.decision.state.allocation_applied is None
    assert result.decision.state.alloc_policy_in_force is None
    assert result.revision == result.niche_revision == 1
    ((digest,),) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    committed = counts(runtime)
    assessment = await consumer.repository.approval_assessment(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=WAIT_NS
    )
    assert assessment is not None
    assert assessment.request == original.request
    assert assessment.result == result
    assert assessment.snapshot.state == result.decision.state
    assert (
        await consumer.start_observe(
            original.request,
            operation_id="original-bootstrap-approval",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
        == result
    )
    assert counts(runtime) == committed
    assert effects(runtime) == ((0,) * 9,)


def test_public_bootstrap_original_approval_switch_holds_lab_assessment_without_human_port(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_public_bootstrap_original_approval_switch_holds_lab_assessment_without_human_port(
            runtime
        )
    )


async def _case_test_actual_wrong_registration_is_rejected_by_original_typed_command_boundary(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    other = next(
        version
        for version in original.request.candidate_ids
        if version != original.request.version_id
    )
    before = counts(runtime)
    with pytest.raises(ValueError, match="BOOTSTRAP_STRATEGY_REFERENCE_MISMATCH"):
        await desk(runtime).start_observe(
            ObserveStartInput.model_validate(
                {**dict(original.request), "registration_ref": other}, strict=True
            ),
            operation_id="wrong-original-registration",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_actual_wrong_registration_is_rejected_by_original_typed_command_boundary(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_actual_wrong_registration_is_rejected_by_original_typed_command_boundary(runtime)
    )


async def _case_test_public_bootstrap_rejects_a_subset_of_the_actual_whole_family(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    request = ObserveStartInput.model_validate(
        {**dict(original.request), "candidate_ids": (original.request.version_id,)}, strict=True
    )
    before = counts(runtime)
    with pytest.raises(OriginalOwnersError, match="COHORT_ASSOCIATION_MISMATCH"):
        await desk(runtime).start_observe(
            request,
            operation_id="wrong-original-family",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=WAIT_NS,
        )
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_public_bootstrap_rejects_a_subset_of_the_actual_whole_family(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_public_bootstrap_rejects_a_subset_of_the_actual_whole_family(runtime))


async def _case_test_public_bootstrap_preserves_native_candidate_and_niche_cas(
    runtime: ExecutionStoreRuntime,
    revision: int,
    niche_revision: int,
) -> None:
    original = await case(runtime)
    before = counts(runtime)
    with pytest.raises(PromotionConflictError, match="VERSION_OR_NICHE_CHANGED"):
        await desk(runtime).start_observe(
            original.request,
            operation_id="wrong-original-cas",
            expected_revision=revision,
            expected_niche_revision=niche_revision,
            deadline_ns=WAIT_NS,
        )
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


@pytest.mark.parametrize(("revision", "niche_revision"), [(1, 0), (0, 1)])
def test_public_bootstrap_preserves_native_candidate_and_niche_cas(
    runtime: ExecutionStoreRuntime,
    revision: int,
    niche_revision: int,
) -> None:
    run_case(
        _case_test_public_bootstrap_preserves_native_candidate_and_niche_cas(
            runtime, revision, niche_revision
        )
    )


async def _case_public_observe_bootstrap_does_not_skip_paper_or_shadow_with_missing_owner_ports(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    started = await consumer.start_observe(
        original.request,
        operation_id="original-no-skip",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(started, ObserveStartResult)
    assert started.decision.state.stage is Stage.OBSERVE
    revision, niche_revision = started.revision, started.niche_revision
    for gate in (Gate.LAB_TO_PAPER, Gate.PAPER_TO_SHADOW, Gate.SHADOW_TO_CONTROLLED_LIVE):
        request = PromotionInput(
            version_id=original.request.version_id,
            niche_id=original.request.niche_id,
            trigger=EvaluationTrigger.STRATEGY_EVALUATION,
            gate=gate,
            policy_ref=original.request.policy_ref,
            recorded_ns=runtime.clock.now_utc_ns(),
            family_id=original.family.artifact.family_id,
            candidate_ids=original.request.candidate_ids,
            sources=original.request.sources,
        )
        held = await consumer.evaluate(
            request,
            operation_id=f"original-no-skip:{gate.value}",
            expected_revision=revision,
            expected_niche_revision=niche_revision,
            deadline_ns=WAIT_NS,
        )
        assert isinstance(held, PromotionResult)
        assert held.decision.record.verdict is DeskVerdict.HOLD
        assert held.decision.state.stage is Stage.OBSERVE
        assert held.decision.state.allocation_applied is None
        assert held.decision.state.alloc_policy_in_force is None
        revision, niche_revision = held.revision, held.niche_revision
    assert runtime.core_writer.call(
        lambda writer: writer.query("SELECT from_stage,to_stage FROM stage_history"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [("LAB", "OBSERVE")]
    assert effects(runtime) == ((0,) * 9,)


def test_public_observe_bootstrap_does_not_skip_paper_or_shadow_with_missing_owner_ports(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_public_observe_bootstrap_does_not_skip_paper_or_shadow_with_missing_owner_ports(
            runtime
        )
    )
