"""Actual Core/Settings DATA controls; no authenticated HUMAN or financial proof.

Original P14 component publications and the native registrar supply real stored
versions. Selected configuration fixtures preserve original audited ConfigRows;
they do not exercise or claim the production HUMAN ingress. Synthetic promotion
callbacks below establish storage/pin history only, never a gate acceptance.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import SYSTEM, row
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_promotion_repository import _source as storage_source
from tests.unit.promo.test_strategy_registration import _definition, _rule
from tests.unit.store.test_native_configuration import _seed_data
from trader.config.errors import ConfigError
from trader.config.keys import default_registry
from trader.learn.promote.desk import (
    CoreDeskSourceError,
    CorePromotionDesk,
    _Evaluation,
    _Operation,
    _receipt,
)
from trader.learn.promote.desk_sources import UnwiredPromotionOwners
from trader.learn.promote.models import (
    ObserveStartInput,
    PolicyPin,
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
from trader.learn.promote.policy_source import (
    POLICY_ACTION,
    PolicyMember,
    PromotionPolicyArtifact,
    PromotionPolicySource,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import promotion_policy as policy_repository_module
from trader.store.repos.configuration import _original_row as original_config_row
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.promotion_policy import PromotionPolicyError, PromotionPolicyRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_pin import (
    DemotionPin,
    demotion_pin,
)
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_BOUND = 262_144
_AUDIT_ROWS = 4096  # Explicit fixture work allocation, never a product timeout/default.


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    store = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def _repo(
    store: ExecutionStoreRuntime, *, audit_rows: int = _AUDIT_ROWS
) -> PromotionPolicyRepository:
    return PromotionPolicyRepository(
        store.core_writer, max_definition_bytes=_BOUND, max_audit_rows=audit_rows
    )


def _deadline(store: ExecutionStoreRuntime) -> int:
    return store.clock.monotonic_ns() + _WAIT_NS


async def _members(store: ExecutionStoreRuntime, *, count: int = 1) -> tuple[PolicyMember, ...]:
    rule = _rule()
    _publish(store.core_writer, genesis(), (rule,))
    strategies = StrategyRepository(store.core_writer, max_definition_bytes=_BOUND)
    found = []
    for index in range(count):
        registered = await strategies.register(
            _definition(rule, operation=f"operation:policy-component:{index}"),
            adapt_set_id=genesis().adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=_deadline(store),
        )
        found.append(
            PolicyMember(
                version_id=registered.registration.strategy_version_id,
                niche_id="niche:policy-component",
            )
        )
    return tuple(sorted(found, key=lambda member: (member.version_id, member.niche_id)))


def _counts(store: ExecutionStoreRuntime) -> tuple[int, int, int]:
    def read(writer: WriterConnection) -> tuple[int, int, int]:
        ((audits, configs, states),) = writer.query(
            "SELECT (SELECT COUNT(*) FROM audit_log),(SELECT COUNT(*) FROM config),"
            "(SELECT COUNT(*) FROM promotion_state)"
        )
        assert type(audits) is type(configs) is type(states) is int
        return audits, configs, states

    return store.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _config(
    store: ExecutionStoreRuntime,
    name: str,
    value_json: str,
    *,
    version: int = 1,
    system: bool = False,
) -> None:
    key = default_registry().resolve(name)
    document = row(key, value_json, version=version)
    if system:
        document = document.model_copy(
            update={
                "actor": SYSTEM,
                "rationale": "component DATA, no activation/approval claim",
                "evidence_refs": ("prp_component",),
            }
        )
    store.core_writer.call(
        lambda writer: _seed_data(writer, document, store.clock),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _next_config_version(store: ExecutionStoreRuntime, name: str) -> int:
    ((version,),) = store.core_writer.call(
        lambda writer: writer.query("SELECT MAX(version) FROM config WHERE key=?", (name,)),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(version) is int
    assert version >= 1
    return version + 1


async def _hold(
    store: ExecutionStoreRuntime,
    member: PolicyMember,
    operation: str,
) -> PromotionResult:
    repository = PromotionRepository(store.core_writer)
    snapshot = await repository.capture(
        member.version_id, member.niche_id, deadline_ns=_deadline(store)
    )
    source = storage_source(store)
    request = PromotionInput(
        version_id=member.version_id,
        niche_id=member.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref="policy:synthetic-storage-only",
        recorded_ns=store.clock.now_utc_ns(),
        family_id=source.family_id,
        candidate_ids=(member.version_id,),
        sources=source.sources,
    )

    def evaluate(
        _writer: WriterConnection,
        captured: PromotionSnapshot,
        command: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        state = captured.state or PromotionState(
            version_id=member.version_id,
            niche_id=member.niche_id,
            stage=Stage.LAB,
            stage_entered_ns=100,
            policy_ref=command.policy_ref,
            allocation_applied=None,
            alloc_policy_in_force=None,
        )
        return PromotionDecision(
            state=state,
            niche=captured.niche or PromotionNiche(niche_id=member.niche_id),
            record=PromotionEvaluation(
                version_id=member.version_id,
                from_stage=state.stage,
                requested_stage=Stage.OBSERVE,
                stage_after=state.stage,
                trigger=command.trigger,
                policy_ref=command.policy_ref,
                evidence_snapshot_id=command.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.HOLD,
                reason="SYNTHETIC_STORAGE_CONTROL",
            ),
        )

    result = await repository.evaluate(
        request,
        operation_id=operation,
        expected_revision=snapshot.revision,
        expected_niche_revision=snapshot.niche_revision,
        evaluator=evaluate,
        deadline_ns=_deadline(store),
    )
    assert isinstance(result, PromotionResult)
    return result


async def _case_test_empty_config_uses_original_defaults_without_cap_or_permission_rows(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    # Registration already retains the original adapt.active_set S row.
    before = _counts(runtime)
    saved = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert _counts(runtime) == (before[0] + 1, before[1], before[2])
    semantic = saved.artifact.semantic
    assert "promo.alloc.live.cap_fraction" not in {entry.key for entry in semantic.settings_values}
    assert all(source.version == 0 for source in saved.artifact.configuration)
    assert all(source.audit_sequence is None for source in saved.artifact.configuration)
    assert semantic.min_n_floor == 30
    current = await _repo(runtime).current(
        reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
    )
    assert current is not None
    assert current.stored == saved
    values = {entry.key: entry.native() for entry in current.producer_values}
    assert values["promo.max_concurrent_challengers"] == 3
    assert "promo.alloc.CONTROLLED_LIVE.cap_fraction" not in values
    assert "promo.alloc.FULL_LIVE.cap_fraction" not in values
    assert "promo.alloc.live.cap_fraction" not in values
    assert _counts(runtime) == (before[0] + 1, before[1], before[2])


def test_empty_config_uses_original_defaults_without_cap_or_permission_rows(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_empty_config_uses_original_defaults_without_cap_or_permission_rows(runtime))


async def _case_test_selected_original_row_changes_identity_and_invalidates_old_binding(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    first = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    _config(runtime, "promo.paper.min_trades", "120")
    assert (
        await _repo(runtime).current(
            reference=first.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        is None
    )
    second = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert second.artifact.semantic.policy_sha256 != first.artifact.semantic.policy_sha256
    source = next(
        item for item in second.artifact.configuration if item.key == "promo.paper.min_trades"
    )
    assert source.version == 1
    assert source.audit_sequence is not None
    values = {entry.key: entry.native() for entry in second.artifact.semantic.settings_values}
    assert values["promo.paper.min_trades"] == 120
    assert (
        await _repo(runtime).read(reference=first.reference, deadline_ns=_deadline(runtime))
        == first
    )


def test_selected_original_row_changes_identity_and_invalidates_old_binding(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_selected_original_row_changes_identity_and_invalidates_old_binding(runtime))


async def _case_test_unrelated_original_s_update_does_not_invalidate_selected_policy(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    saved = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    _config(
        runtime,
        "adapt.active_set",
        canonical_bytes(genesis().adapt_set_id).decode(),
        version=_next_config_version(runtime, "adapt.active_set"),
        system=True,
    )
    current = await _repo(runtime).current(
        reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
    )
    assert current is not None
    assert current.stored == saved
    assert await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime)) == saved


def test_unrelated_original_s_update_does_not_invalidate_selected_policy(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_unrelated_original_s_update_does_not_invalidate_selected_policy(runtime))


async def _case_test_current_read_is_same_full_read_only_and_preserves_original_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    repository = _repo(runtime)
    saved = await repository.publish(members=members, deadline_ns=_deadline(runtime))
    before = _counts(runtime)
    deadline = _deadline(runtime)

    def read(writer: WriterConnection) -> None:
        with writer.transaction(), writer.read_budget(lambda: repository._deadline(deadline)):
            current = repository.current_pending(
                writer, reference=saved.reference, member=members[0], deadline_ns=deadline
            )
            assert current is not None
            assert current.stored == saved
            assert writer.transaction_active

    runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


def test_current_read_is_same_full_read_only_and_preserves_original_lease(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_current_read_is_same_full_read_only_and_preserves_original_lease(runtime))


async def _case_test_same_semantic_retry_retains_original_snapshot_after_hold_and_wall_clock_move(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    first = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    await _hold(runtime, members[0], "storage:hold:one")
    cast("ManualClock", runtime.clock).step_utc_ns(1_000_000_000)
    second = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert second == first
    current = await _repo(runtime).current(
        reference=first.reference, member=members[0], deadline_ns=_deadline(runtime)
    )
    assert current is not None
    assert current.stored == first
    assert current.observed_utc_ns > first.artifact.captured_utc_ns


def test_same_semantic_retry_retains_original_snapshot_after_hold_and_wall_clock_move(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_same_semantic_retry_retains_original_snapshot_after_hold_and_wall_clock_move(
            runtime
        )
    )


async def _case_test_original_publication_is_available_before_request_with_later_current_recheck(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    saved = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    clock = cast("ManualClock", runtime.clock)
    clock.step_utc_ns(100)
    request = ObserveStartInput(
        version_id=members[0].version_id,
        niche_id=members[0].niche_id,
        policy_ref=saved.reference.artifact_id,
        recorded_ns=clock.now_utc_ns(),
        family_id=None,
        candidate_ids=(members[0].version_id,),
        registration_ref=None,
        readiness_ref=None,
        sources=(saved.reference,),
    )
    clock.step_utc_ns(100)
    current = await _repo(runtime).current(
        reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
    )
    assert current is not None
    effective = PromotionPolicySource.effective(current)
    assert effective.receipt.observed_utc_ns == saved.published_utc_ns
    assert effective.receipt.observed_utc_ns <= request.recorded_ns
    assert current.observed_utc_ns > request.recorded_ns
    source = SourceDocument(
        reference=saved.reference,
        action=POLICY_ACTION,
        actor="SYSTEM",
        payload_json=saved.artifact.canonical_bytes().decode("ascii"),
    )
    repository = PromotionRepository(runtime.core_writer)
    owners = UnwiredPromotionOwners()
    desk = CorePromotionDesk(repository, owners)
    deadline = _deadline(runtime)

    def read(writer: WriterConnection) -> None:
        with writer.transaction():
            snapshot = repository.capture_pending(
                writer, request.version_id, request.niche_id, deadline_ns=deadline
            )
            facts = owners.read(
                writer,
                snapshot,
                request,
                (source,),
                operation_id="component:availability-only",
                deadline_ns=deadline,
            )
            evaluation = _Evaluation(
                request,
                snapshot,
                (source,),
                facts,
                current.observed_utc_ns,
                _Operation(desk, "component:availability-only", deadline),
            )
            _receipt(effective.receipt, SourceKind.POLICY, evaluation)
            with pytest.raises(CoreDeskSourceError, match="NOT_AVAILABLE_AS_OF"):
                _receipt(
                    replace(effective.receipt, observed_utc_ns=current.observed_utc_ns),
                    SourceKind.POLICY,
                    evaluation,
                )

    before = _counts(runtime)
    runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before


def test_original_publication_is_available_before_request_with_later_current_recheck(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_original_publication_is_available_before_request_with_later_current_recheck(
            runtime
        )
    )


async def _demote_with_original_pin(
    store: ExecutionStoreRuntime, members: tuple[PolicyMember, ...]
) -> DemotionPin:
    member = members[0]
    owner = store.core_writer
    repository, policies = PromotionRepository(owner), _repo(store)
    source = storage_source(store)
    historical = await policies.publish(members=members, deadline_ns=_deadline(store))

    def command(reference: SourceReference) -> PromotionInput:
        return PromotionInput.model_validate(
            {
                **source.model_dump(mode="python"),
                "version_id": member.version_id,
                "niche_id": member.niche_id,
                "policy_ref": reference.artifact_id,
                "candidate_ids": (member.version_id,),
                "sources": (*source.sources, reference),
            }
        )

    def prior_shadow(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        # Explicit component storage genesis, with no gate/financial acceptance.
        assert snapshot.state is None
        state = PromotionState(
            version_id=member.version_id,
            niche_id=member.niche_id,
            stage=Stage.SHADOW,
            stage_entered_ns=request.recorded_ns,
            policy_ref=request.policy_ref,
            allocation_applied=Decimal(1),
            alloc_policy_in_force=None,
        )
        return PromotionDecision(
            state=state,
            niche=snapshot.niche or PromotionNiche(niche_id=member.niche_id),
            record=PromotionEvaluation(
                version_id=member.version_id,
                from_stage=Stage.SHADOW,
                requested_stage=Stage.SHADOW,
                stage_after=Stage.SHADOW,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.HOLD,
                reason="SYNTHETIC_STORAGE_SHADOW",
            ),
        )

    snapshot = await repository.capture(
        member.version_id, member.niche_id, deadline_ns=_deadline(store)
    )
    await repository.evaluate(
        command(historical.reference),
        operation_id="storage:shadow:before-pin",
        expected_revision=snapshot.revision,
        expected_niche_revision=snapshot.niche_revision,
        evaluator=prior_shadow,
        deadline_ns=_deadline(store),
    )
    active = await policies.publish(members=members, deadline_ns=_deadline(store))
    current = await policies.current(
        reference=active.reference, member=member, deadline_ns=_deadline(store)
    )
    assert current is not None
    now_ns = store.clock.now_utc_ns()
    pin = demotion_pin(
        current.stored.artifact.semantic.policy_ref,
        {entry.key: entry.native() for entry in current.producer_values},
        now_ns,
        Stage.PAPER.value,
    )

    def demote(
        _writer: WriterConnection,
        captured: PromotionSnapshot,
        request: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        assert captured.state is not None
        assert captured.state.stage is Stage.SHADOW
        state = PromotionState.model_validate(
            {
                **captured.state.model_dump(mode="python"),
                "stage": Stage.PAPER,
                "stage_entered_ns": now_ns,
                "policy_ref": request.policy_ref,
                "last_demotion_ns": now_ns,
                "pins": (*captured.state.pins, PolicyPin.of(pin)),
            }
        )
        assert captured.niche is not None
        return PromotionDecision(
            state=state,
            niche=captured.niche,
            record=PromotionEvaluation(
                version_id=member.version_id,
                from_stage=Stage.SHADOW,
                requested_stage=Stage.PAPER,
                stage_after=Stage.PAPER,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.DEMOTE,
                reason="SYNTHETIC_STORAGE_LR44_DEMOTION",
            ),
        )

    snapshot = await repository.capture(
        member.version_id, member.niche_id, deadline_ns=_deadline(store)
    )
    result = await repository.evaluate(
        command(active.reference),
        operation_id="storage:pin:one",
        expected_revision=snapshot.revision,
        expected_niche_revision=snapshot.niche_revision,
        evaluator=demote,
        deadline_ns=_deadline(store),
    )
    assert isinstance(result, PromotionResult)
    assert result.decision.record.verdict is DeskVerdict.DEMOTE
    assert result.decision.state.stage is Stage.PAPER
    assert result.decision.state.pins == (PolicyPin.of(pin),)
    return pin


async def _case_test_heterogeneous_original_pins_share_bundle_hash_and_keep_distinct_lanes(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime, count=2)
    _config(runtime, "promo.paper.min_trades", "250")
    _config(runtime, "promo.probation.min_trades", "300")
    pin = await _demote_with_original_pin(runtime, members)
    _config(
        runtime,
        "promo.paper.min_trades",
        "100",
        version=_next_config_version(runtime, "promo.paper.min_trades"),
    )
    _config(
        runtime,
        "promo.probation.min_trades",
        "100",
        version=_next_config_version(runtime, "promo.probation.min_trades"),
    )
    saved = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    lanes = saved.artifact.semantic.lanes
    assert lanes[0].effective_values_sha256 != lanes[1].effective_values_sha256
    current = tuple(
        [
            await _repo(runtime).current(
                reference=saved.reference, member=member, deadline_ns=_deadline(runtime)
            )
            for member in members
        ]
    )
    assert all(item is not None for item in current)
    first, second = current
    assert first is not None
    assert second is not None
    effective = PromotionPolicySource.effective(first)
    assert effective.probation is not None
    assert effective.probation.min_trades == 300
    assert effective.min_n_floor == saved.artifact.semantic.min_n_floor
    assert (
        first.stored.artifact.semantic.policy_sha256
        == second.stored.artifact.semantic.policy_sha256
    )
    assert {entry.key: entry.native() for entry in first.producer_values}[
        "promo.paper.min_trades"
    ] == 250
    assert {entry.key: entry.native() for entry in second.producer_values}[
        "promo.paper.min_trades"
    ] == 100
    assert all(
        "promo.alloc.CONTROLLED_LIVE.cap_fraction"
        not in {entry.key for entry in item.producer_values}
        for item in (first, second)
    )
    cast("ManualClock", runtime.clock).step_utc_ns(pin.horizon_ns - runtime.clock.now_utc_ns() + 1)
    assert (
        await _repo(runtime).current(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        is None
    )


def test_heterogeneous_original_pins_share_bundle_hash_and_keep_distinct_lanes(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_heterogeneous_original_pins_share_bundle_hash_and_keep_distinct_lanes(runtime)
    )


async def _case_test_actual_optional_relative_coefficient_is_semantic_without_account_binding(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    first = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    _config(runtime, "promo.alloc.live.cap_fraction", '"0.4"')
    second = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert second.artifact.semantic.policy_sha256 != first.artifact.semantic.policy_sha256
    current = await _repo(runtime).current(
        reference=second.reference, member=members[0], deadline_ns=_deadline(runtime)
    )
    assert current is not None
    values = {entry.key: entry.native() for entry in current.producer_values}
    assert values["promo.alloc.live.cap_fraction"] == Decimal("0.4")
    assert "promo.alloc.CONTROLLED_LIVE.cap_fraction" not in values


def test_actual_optional_relative_coefficient_is_semantic_without_account_binding(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_actual_optional_relative_coefficient_is_semantic_without_account_binding(runtime)
    )


async def _case_test_floor_row_and_system_h_row_keep_original_settings_refusals(
    runtime: ExecutionStoreRuntime, name: str, value: str
) -> None:
    members = await _members(runtime)
    _config(runtime, name, value, system=True)
    before = _counts(runtime)
    with pytest.raises(ConfigError):
        await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert _counts(runtime) == before


@pytest.mark.parametrize(
    ("name", "value"), [("inv.evidence.min_n_floor", "31"), ("promo.paper.min_trades", "120")]
)
def test_floor_row_and_system_h_row_keep_original_settings_refusals(
    runtime: ExecutionStoreRuntime, name: str, value: str
) -> None:
    run_case(
        _case_test_floor_row_and_system_h_row_keep_original_settings_refusals(runtime, name, value)
    )


async def _case_test_reopen_recovers_original_snapshot_and_exact_codec(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    members = await _members(runtime)
    first = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    original = first.artifact.canonical_bytes()
    runtime.close()
    restarted = ExecutionStoreRuntime(
        ManualClock(200), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        restarted.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        restored = await _repo(restarted).publish(members=members, deadline_ns=_deadline(restarted))
        assert restored == first
        assert PromotionPolicyArtifact.from_bytes(original).canonical_bytes() == original
        document = SourceDocument(
            reference=restored.reference,
            action=POLICY_ACTION,
            actor="SYSTEM",
            payload_json=original.decode("ascii"),
        )
        assert PromotionPolicySource.decode(document) == first.artifact
        assert restarted.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE seq>? ORDER BY seq", (first.audit.sequence,)
            )
        ) == [("SQLITE_STARTUP_GRADE",)]
    finally:
        restarted.close()


def test_reopen_recovers_original_snapshot_and_exact_codec(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    run_case(_case_test_reopen_recovers_original_snapshot_and_exact_codec(runtime, tmp_path))


async def _case_test_deadline_and_bounded_search_refuse_without_policy_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    before = _counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await _repo(runtime).publish(members=members, deadline_ns=runtime.clock.monotonic_ns())
    with pytest.raises(PromotionPolicyError, match="SEARCH_ALLOCATION_EXHAUSTED"):
        await _repo(runtime, audit_rows=1).publish(members=members, deadline_ns=_deadline(runtime))
    assert _counts(runtime) == before


def test_deadline_and_bounded_search_refuse_without_policy_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_deadline_and_bounded_search_refuse_without_policy_publication(runtime))


async def _case_test_original_deadline_is_rechecked_after_actual_selected_row_decode(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    members = await _members(runtime)
    _config(runtime, "promo.paper.min_trades", "120")
    before = _counts(runtime)
    original = original_config_row

    def delayed(
        writer: WriterConnection, key: str, version: int, sequence: int, clock: Clock
    ) -> bytes:
        raw = original(writer, key, version, sequence, clock)
        cast("ManualClock", runtime.clock).advance_ns(_WAIT_NS)
        return raw

    monkeypatch.setattr(policy_repository_module, "_original_row", delayed)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    assert _counts(runtime) == before


def test_original_deadline_is_rechecked_after_actual_selected_row_decode(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_original_deadline_is_rechecked_after_actual_selected_row_decode(
            runtime, monkeypatch
        )
    )


async def _case_test_pending_publication_rollback_leaves_no_snapshot_then_retries_original_owner(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    repository, deadline = _repo(runtime), _deadline(runtime)
    before = _counts(runtime)

    def roll_back(writer: WriterConnection) -> None:
        with writer.transaction():
            repository.publish_pending(writer, members=members, deadline_ns=deadline)
            raise RuntimeError("COMPONENT_ROLLBACK")

    with pytest.raises(RuntimeError, match="COMPONENT_ROLLBACK"):
        runtime.core_writer.call(roll_back, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _counts(runtime) == before
    saved = await repository.publish(members=members, deadline_ns=_deadline(runtime))
    assert saved.audit.sequence == before[0] + 1


def test_pending_publication_rollback_leaves_no_snapshot_then_retries_original_owner(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_pending_publication_rollback_leaves_no_snapshot_then_retries_original_owner(
            runtime
        )
    )


async def _case_test_roster_change_changes_common_identity_without_claiming_family_completeness(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime, count=2)
    whole = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    subset = await _repo(runtime).publish(members=members[:1], deadline_ns=_deadline(runtime))
    assert whole.artifact.semantic.policy_sha256 != subset.artifact.semantic.policy_sha256
    assert len(whole.artifact.semantic.lanes) == 2
    assert len(subset.artifact.semantic.lanes) == 1


def test_roster_change_changes_common_identity_without_claiming_family_completeness(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_roster_change_changes_common_identity_without_claiming_family_completeness(
            runtime
        )
    )


async def _case_test_cancellation_drains_single_admitted_full_publication_and_replay(
    runtime: ExecutionStoreRuntime,
) -> None:
    members = await _members(runtime)
    owner, repository = runtime.core_writer, _repo(runtime)
    entered, release = Event(), Event()

    def occupy(_writer: WriterConnection) -> None:
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    blocker = asyncio.create_task(owner.run(occupy))
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task = asyncio.create_task(
            repository.publish(members=members, deadline_ns=_deadline(runtime))
        )
        await asyncio.sleep(0)  # Yield once so the retained original writer job is created.
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        release.set()
        await blocker
    saved = await repository.publish(members=members, deadline_ns=_deadline(runtime))
    assert owner.call(
        lambda writer: writer.query(
            "SELECT COUNT(*) FROM audit_log WHERE action=?", (POLICY_ACTION,)
        )
    ) == [(1,)]
    assert await repository.read(reference=saved.reference, deadline_ns=_deadline(runtime)) == saved


def test_cancellation_drains_single_admitted_full_publication_and_replay(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_cancellation_drains_single_admitted_full_publication_and_replay(runtime))


async def _case_test_native_registration_and_original_receipt_are_mandatory(
    runtime: ExecutionStoreRuntime,
) -> None:
    missing = PolicyMember(version_id="missing@v1.0#01234567", niche_id="niche:missing")
    before = _counts(runtime)
    with pytest.raises(PromotionPolicyError, match="NATIVE_REGISTRATION_REQUIRED"):
        await _repo(runtime).publish(members=(missing,), deadline_ns=_deadline(runtime))
    assert _counts(runtime) == before
    members = await _members(runtime)
    first = await _repo(runtime).publish(members=members, deadline_ns=_deadline(runtime))
    with pytest.raises(AuditIntegrityError, match="ORIGINAL_REFERENCE_MISMATCH"):
        await _repo(runtime).read(
            reference=first.reference.model_copy(update={"payload_sha256": "0" * 64}),
            deadline_ns=_deadline(runtime),
        )
    assert replace(first, payload_sha256="0" * 64).reference != first.reference


def test_native_registration_and_original_receipt_are_mandatory(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_native_registration_and_original_receipt_are_mandatory(runtime))
