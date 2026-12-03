"""Native Store pending controls using explicit controlled owner DATA only.

The unit owners publish/read original Core audit rows and run original P14 L0
codecs/reducer. They are not production policy/HUMAN/freshness/effect producers.
Actual bootstrap is through the existing real Store composition. No test grants
LIVE, places an order, invents an effect receipt or claims monitor runtime acceptance.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING, Literal

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_learn_monitor_policy import major, rollback
from tests.unit.learn import test_learn_rollback as original
from tests.unit.learn.runtime.test_major_inputs import source as major_source
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_monitor_registration import original_header, promoted
from tests.unit.promo.test_original_bootstrap import counts, effects, startup_baseline
from tests.unit.promo.test_original_owners import WAIT_NS, case, runtime
from tests.unit.promo.test_promotion_runtime import composition
from trader.learn.gate.actions import MonitorObservation, MonitorUnavailable
from trader.learn.gate.major import OriginalMajorSource, evaluate_major
from trader.learn.promote.desk_sources import MissingOwner
from trader.learn.promote.models import (
    CoreAuditOwnerSource,
    PolicyPin,
    PromotionEvaluation,
    PromotionInput,
    PromotionMonitorInput,
    PromotionMonitorRegistration,
    PromotionMonitorResult,
    PromotionMonitorUninitializedResult,
    PromotionResult,
    PromotionState,
    SourceKind,
    SourceReference,
    decode_promotion_input,
    decode_promotion_result,
)
from trader.learn.promote.monitor import OriginalMonitorObservation, PromotionMonitor
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.promotion import (
    PromotionConflictError,
    PromotionRepository,
    PromotionStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.learn_monitor_policy import (
    MonitorPolicyPacket,
    MonitorPolicySourceRef,
    freeze_monitor_policy,
)
from trader_domain.learn_rollback import MajorPolicy, RollbackAction, RollbackPolicy
from trader_domain.learn_vocab import Direction, LearnLayer
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import LiveSubState, Stage

if TYPE_CHECKING:
    from trader.learn.promote.models import PromotionSnapshot
    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion import PromotionMonitorEnrollment

__all__ = ["runtime"]
_ROLLBACK, _MAJOR = TypeAdapter(RollbackPolicy), TypeAdapter(MajorPolicy)
_UNIT = AuditContext("SYSTEM", "unit.promotion.monitor")


def publish(
    store: ExecutionStoreRuntime, event_id: str, body: dict[str, object]
) -> SourceReference:
    """An original audited unit-DATA publication, never a native producer receipt."""
    sequence = store.core_writer.call(
        lambda writer: (
            AuditLog(writer, store.clock).append("UNIT_MONITOR_DATA", body, _UNIT).sequence
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    digest, _row_hash, _utc = original_header(store, sequence)
    return SourceReference(
        kind=SourceKind.MONITOR,
        artifact_id=event_id,
        audit_sequence=sequence,
        payload_sha256=digest,
    )


class UnitPolicy:
    """Controlled policy DATA loaded from its actual original audited row each read."""

    def __init__(self, store: ExecutionStoreRuntime) -> None:
        self.store, self.calls, self.missing = store, 0, False
        self.pins_seen: list[tuple[PolicyPin, ...]] = []
        self.replace()

    def replace(self, cost: str = "1.500") -> None:
        policy = replace(rollback(), cost_ratio_max=Decimal(cost))
        self.reference = publish(
            self.store,
            "unit:policy:" + cost,
            {
                "rollback": _ROLLBACK.dump_python(policy, mode="json"),
                "major": _MAJOR.dump_python(major(), mode="json"),
            },
        )

    def read_pending(
        self,
        writer: WriterConnection,
        enrollment: PromotionMonitorEnrollment,
        snapshot: PromotionSnapshot,
        *,
        deadline_ns: int,
    ) -> MonitorPolicyPacket | MissingOwner:
        assert writer.transaction_active
        assert snapshot.state is not None
        assert enrollment.request.version_id == snapshot.state.version_id
        assert self.store.clock.monotonic_ns() < deadline_ns
        self.calls += 1
        self.pins_seen.append(snapshot.state.pins)
        if self.missing:
            return MissingOwner("UNIT_EFFECTIVE_POLICY_NOT_AVAILABLE")
        payload = AuditLog(writer, self.store.clock).payload(self.reference.audit_sequence)
        policy = _ROLLBACK.validate_json(canonical_bytes(payload["rollback"]), strict=True)
        native_major = _MAJOR.validate_json(canonical_bytes(payload["major"]), strict=True)
        ((row_hash,),) = writer.query(
            "SELECT row_hash FROM audit_log WHERE seq=?", (self.reference.audit_sequence,)
        )
        assert type(row_hash) is str
        return freeze_monitor_policy(
            policy,
            native_major,
            sources=(
                MonitorPolicySourceRef(
                    source_ref=self.reference.artifact_id,
                    source_sha256=self.reference.payload_sha256,
                    database_name="core.db",
                    audit_sequence=self.reference.audit_sequence,
                    audit_record_hash=row_hash,
                    source_revision=None,
                ),
            ),
        )


class UnitObservations:
    """Original native L0 decisions from controlled stored source documents, never effects."""

    def __init__(self, store: ExecutionStoreRuntime) -> None:
        self.store = store
        self.references: dict[str, SourceReference] = {}
        self.calls = 0

    def publish(
        self, event_id: str, registration: object, *, failed: bool, partial: bool = False
    ) -> None:
        # The actual native model is read before fixtures; no verdict is patched.
        assert isinstance(registration, PromotionResult)
        registered = registration.decision.state.monitor_registration
        assert registered is not None
        utc = self.store.clock.now_utc_ns()
        payloads: tuple[dict[str, object], ...] = (
            {"kind": "PROTECTION", "condition": "FAILED" if failed else "CLEAR"},
            {
                "kind": "EXECUTION",
                "coverage": "COMPLETE",
                "window_start_ns": 0,
                "window_end_ns": utc,
                "last_incident_ns": None,
            },
            {"kind": "ROLE_QUORUM", "condition": "NOT_APPLICABLE", "since_ns": None},
            {"kind": "DATA_QUALITY", "condition": "CLEAR", "since_ns": None},
        )
        documents = tuple(
            major_source(
                payload,
                source_ref=event_id + ":" + str(index),
                change_ref=registered.prm_record_id,
                version_ref=registered.version_id,
                observed_ns=utc,
                available_ns=utc,
            )
            for index, payload in enumerate(payloads[:1] if partial else payloads)
        )
        self.references[event_id] = publish(
            self.store,
            event_id,
            {
                "input_id": event_id + ":input",
                "source_event_id": event_id,
                "documents": tuple(
                    {
                        "ref": item.source_ref,
                        "sha256": item.source_sha256,
                        "wire": item.document.decode("ascii"),
                    }
                    for item in documents
                ),
            },
        )

    def read_pending(
        self,
        writer: WriterConnection,
        registration: object,
        policy: MonitorPolicyPacket,
        snapshot: PromotionSnapshot,
        observation_ref: str,
        *,
        deadline_ns: int,
    ) -> OriginalMonitorObservation:
        assert isinstance(registration, PromotionMonitorRegistration)
        assert snapshot.state is not None
        assert self.store.clock.monotonic_ns() < deadline_ns
        reference = self.references[observation_ref]
        payload = AuditLog(writer, self.store.clock).payload(reference.audit_sequence)
        rows = payload["documents"]
        assert isinstance(rows, list)
        documents = []
        for row in rows:
            assert isinstance(row, dict)
            ref, digest, raw = row["ref"], row["sha256"], row["wire"]
            assert type(ref) is str
            assert type(digest) is str
            assert type(raw) is str
            documents.append(OriginalMajorSource(ref, digest, raw.encode("ascii")))
        ((timestamp,),) = writer.query(
            "SELECT ts_utc_ns FROM audit_log WHERE seq=?", (reference.audit_sequence,)
        )
        assert type(timestamp) is int
        facts = original.facts(
            layer=LearnLayer.STRATEGY_VERSION,
            direction=Direction.NEUTRAL,
            change_ref=registration.prm_record_id,
            in_probation=snapshot.state.sub_state is LiveSubState.PROBATION,
            scope_probation_loosens=(),
            all_probation_loosens=(),
            execution_changes_in_probation=(),
        )
        decision = evaluate_major(
            facts,
            originals=tuple(documents),
            version_ref=registration.version_id,
            as_of_ns=timestamp,
            policy=policy.rollback,
            major_policy=policy.major,
        )
        self.calls += 1
        return OriginalMonitorObservation(
            MonitorObservation(
                input_id=observation_ref + ":input",
                source_event_id=observation_ref,
                source_sha256=reference.payload_sha256,
                recorded_ns=timestamp,
                decision=decision,
            ),
            CoreAuditOwnerSource(reference=reference),
        )


def command(
    store: ExecutionStoreRuntime,
    source: PromotionResult,
    operation: Literal["REGISTER", "OBSERVE", "ACK"] = "REGISTER",
    *,
    observation: str | None = None,
    pending: str | None = None,
) -> PromotionMonitorInput:
    return PromotionMonitorInput(
        operation=operation,
        version_id=source.decision.state.version_id,
        niche_id=source.decision.state.niche_id,
        policy_ref=source.decision.state.policy_ref,
        recorded_ns=store.clock.now_utc_ns(),
        promotion_operation_id=source.operation_id,
        observation_ref=observation,
        pending_input_id=pending,
    )


async def register(
    store: ExecutionStoreRuntime,
) -> tuple[PromotionResult, PromotionMonitorResult, PromotionMonitor, UnitPolicy, UnitObservations]:
    _original, source, repo = await promoted(store)
    policies, observations = UnitPolicy(store), UnitObservations(store)
    monitor = PromotionMonitor(repo, policy_owner=policies, observation_owner=observations)
    registered = await monitor.execute(
        command(store, source),
        operation_id="unit:register",
        expected_revision=source.revision,
        expected_niche_revision=source.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(registered, PromotionMonitorResult)
    return source, registered, monitor, policies, observations


async def observe(
    store: ExecutionStoreRuntime,
    source: PromotionResult,
    previous: PromotionResult,
    monitor: PromotionMonitor,
    event_id: str,
    *,
    operation_id: str | None = None,
) -> PromotionMonitorResult:
    result = await monitor.execute(
        command(store, source, "OBSERVE", observation=event_id),
        operation_id=event_id + ":operation" if operation_id is None else operation_id,
        expected_revision=previous.revision,
        expected_niche_revision=previous.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, PromotionMonitorResult)
    return result


async def _case_test_unwired_and_cold_registration_remain_honest_holds(
    runtime: ExecutionStoreRuntime,
) -> None:
    original_case = await case(runtime)
    empty = PromotionMonitor(PromotionRepository(runtime.core_writer))
    request = PromotionMonitorInput(
        operation="REGISTER",
        version_id=original_case.request.version_id,
        niche_id=original_case.request.niche_id,
        policy_ref=original_case.request.policy_ref,
        recorded_ns=runtime.clock.now_utc_ns(),
        promotion_operation_id="missing",
    )
    cold = await empty.execute(
        request,
        operation_id="cold:monitor",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(cold, PromotionMonitorUninitializedResult)
    assert cold.revision == 0
    assert counts(runtime)[0][2:4] == (0, 0)
    assert await empty.repository.operation(cold.operation_id, deadline_ns=WAIT_NS) == cold
    # The existing real public bootstrap still requires no monitor/readiness policy.
    source = await composition(runtime).desk.start_observe(
        original_case.request,
        operation_id="source:bootstrap",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(source, PromotionResult)
    held = await empty.execute(
        command(runtime, source),
        operation_id="unwired:monitor",
        expected_revision=source.revision,
        expected_niche_revision=source.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(held, PromotionMonitorResult)
    assert held.decision.record.verdict is DeskVerdict.HOLD
    assert held.decision.state.monitor_registration is None
    assert held.decision.state.pending_effects == ()
    assert held.decision.record.monitor is not None
    assert held.decision.record.monitor.missing_owners == ("MONITOR_POLICY_OWNER",)
    assert effects(runtime) == ((0,) * 9,)


def test_unwired_and_cold_registration_remain_honest_holds(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_unwired_and_cold_registration_remain_honest_holds(runtime))


async def _case_test_postappend_registration_source_replay_and_native_reopen(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, policies, _observations = await register(runtime)
    registration = registered.decision.state.monitor_registration
    assert registration is not None
    digest, row_hash, timestamp = original_header(runtime, source.audit_sequence)
    assert (
        registration.audit_sequence,
        registration.payload_sha256,
        registration.audit_record_hash,
        registration.promoted_utc_ns,
    ) == (source.audit_sequence, digest, row_hash, timestamp)
    assert registration.registered_version_revision == source.revision
    assert registration.registered_niche_revision == source.niche_revision
    assert registration.prm_record_id == source.decision.record.record_id
    assert registration.promotion_input_id == source.input_id
    assert registration.promotion_operation_id == source.operation_id
    assert registered.audit_sequence > registration.audit_sequence
    assert registered.decision.state.stage is Stage.OBSERVE
    assert registered.decision.state.stage_entered_ns == source.decision.state.stage_entered_ns
    assert registered.decision.state.allocation_applied is None
    assert policies.calls == 1
    before = counts(runtime)
    assert (
        await monitor.execute(
            command(runtime, source),
            operation_id=registered.operation_id,
            expected_revision=source.revision,
            expected_niche_revision=source.niche_revision,
            deadline_ns=WAIT_NS,
        )
        == registered
    )
    assert policies.calls == 1
    assert counts(runtime) == before
    assert decode_promotion_result(registered.canonical_bytes()) == registered
    settings, clock = runtime.core_writer.settings, runtime.clock
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        baseline = startup_baseline(reopened, before)
        repo = PromotionRepository(reopened.core_writer)
        assert await repo.operation(registered.operation_id, deadline_ns=WAIT_NS) == registered
        assignment = await repo.stage_assignment(
            source.decision.state.version_id, source.decision.state.niche_id, deadline_ns=WAIT_NS
        )
        assert assignment is not None
        assert assignment.stage_entered_ns == source.decision.state.stage_entered_ns
        assert assignment.stage is Stage.OBSERVE
        assert assignment.original_audit_sequence == registered.audit_sequence
        assert assignment.prm_record_id == registered.decision.record.record_id
        assert counts(reopened) == baseline
        assert effects(reopened) == ((0,) * 9,)
    finally:
        reopened.close()


def test_postappend_registration_source_replay_and_native_reopen(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_postappend_registration_source_replay_and_native_reopen(runtime))


async def _case_test_original_observation_absence_keeps_native_missing_names(
    runtime: ExecutionStoreRuntime,
    kind: str,
) -> None:
    source, registered, monitor, _policies, _observations = await register(runtime)

    class AbsentOwner:
        def read_pending(
            self,
            writer: WriterConnection,
            registration: PromotionMonitorRegistration,
            policy: MonitorPolicyPacket,
            snapshot: PromotionSnapshot,
            observation_ref: str,
            *,
            deadline_ns: int,
        ) -> MonitorUnavailable | None:
            assert writer.transaction_active
            assert snapshot.state is not None
            assert registration.version_id == snapshot.state.version_id
            assert policy.sources
            assert runtime.clock.monotonic_ns() < deadline_ns
            assert observation_ref == "native/observation@v2#missing"
            return (
                None
                if kind == "NONE"
                else MonitorUnavailable(missing_sources=("native/source@v2#missing",))
            )

    monitor.observation_owner = AbsentOwner()
    result = await observe(
        runtime,
        source,
        registered,
        monitor,
        "native/observation@v2#missing",
        operation_id="unit:missing-observation",
    )
    assert result.decision.state == registered.decision.state
    metadata = result.decision.record.monitor
    assert metadata is not None
    assert metadata.observation is None
    assert metadata.source is None
    assert metadata.missing_owners == (
        "MONITOR_OBSERVATION_OWNER" if kind == "NONE" else "native/source@v2#missing",
    )
    assert effects(runtime) == ((0,) * 9,)


@pytest.mark.parametrize("kind", ["NONE", "MISSING"])
def test_original_observation_absence_keeps_native_missing_names(
    runtime: ExecutionStoreRuntime,
    kind: str,
) -> None:
    run_case(_case_test_original_observation_absence_keeps_native_missing_names(runtime, kind))


async def _case_test_observation_uses_current_policy_and_retains_partial_native_unknown(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, policies, observations = await register(runtime)
    registration = registered.decision.state.monitor_registration
    assert registration is not None
    policies.replace("1.600")
    observations.publish("unit:partial", registered, failed=True, partial=True)
    result = await observe(runtime, source, registered, monitor, "unit:partial")
    metadata = result.decision.record.monitor
    assert metadata is not None
    assert metadata.policy_packet is not None
    assert metadata.observation is not None
    assert metadata.policy_packet.content_sha256 != registration.policy_packet.content_sha256
    assert metadata.observation.decision.policy_hash == metadata.policy_packet.content_sha256
    assert metadata.observation.decision.component_action is RollbackAction.OFF
    assert metadata.observation.decision.missing
    assert len(result.decision.state.pending_effects) == 1
    pending = result.decision.state.pending_effects[0]
    assert pending.policy_packet_sha256 == metadata.policy_packet.content_sha256
    assert pending.action.canonical_bytes() == metadata.observation.canonical_bytes()
    assert pending.source == metadata.source
    assert result.decision.state.monitor_registration == registration
    policies.missing = True
    held = await monitor.execute(
        command(runtime, source, "OBSERVE", observation="unit:partial"),
        operation_id="unit:missing-current-policy",
        expected_revision=result.revision,
        expected_niche_revision=result.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(held, PromotionMonitorResult)
    assert held.decision.state.pending_effects == result.decision.state.pending_effects
    assert observations.calls == 1
    assert held.decision.record.monitor is not None
    assert held.decision.record.monitor.policy_packet is None
    assert held.decision.record.monitor.missing_owners == ("UNIT_EFFECTIVE_POLICY_NOT_AVAILABLE",)
    assert policies.calls == 3
    assert effects(runtime) == ((0,) * 9,)


def test_observation_uses_current_policy_and_retains_partial_native_unknown(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_observation_uses_current_policy_and_retains_partial_native_unknown(runtime))


async def _case_test_duplicate_and_actual_clear_never_ack_original_pending(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, _policies, observations = await register(runtime)
    observations.publish("unit:first", registered, failed=True)
    first = await observe(runtime, source, registered, monitor, "unit:first")
    assert first.decision.state.pending_effects
    original_pending = first.decision.state.pending_effects
    observations.publish("unit:duplicate", registered, failed=True)
    duplicate = await observe(runtime, source, first, monitor, "unit:duplicate")
    assert duplicate.decision.state.pending_effects == original_pending
    observations.publish("unit:clear", registered, failed=False)
    clear = await observe(runtime, source, duplicate, monitor, "unit:clear")
    assert clear.decision.record.monitor is not None
    action = clear.decision.record.monitor.observation
    assert action is not None
    assert action.decision.complete
    assert action.decision.component_action is RollbackAction.NONE
    assert clear.decision.state.pending_effects == original_pending
    assert clear.decision.record.reason == "MONITOR_PENDING"
    acked = await monitor.execute(
        command(runtime, source, "ACK", pending=original_pending[0].action.input_id),
        operation_id="unit:unwired-ack",
        expected_revision=clear.revision,
        expected_niche_revision=clear.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(acked, PromotionMonitorResult)
    assert acked.decision.state.pending_effects == original_pending
    assert acked.decision.record.reason == "MONITOR_EFFECT_UNAVAILABLE"
    assert acked.decision.record.monitor is not None
    assert acked.decision.record.monitor.missing_owners == ("VERSION_EFFECT_OWNER",)
    assert acked.decision.state.stage is Stage.OBSERVE
    assert acked.decision.state.allocation_applied is None
    assert effects(runtime) == ((0,) * 9,)


def test_duplicate_and_actual_clear_never_ack_original_pending(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_duplicate_and_actual_clear_never_ack_original_pending(runtime))


async def _case_test_queued_native_monitor_keeps_original_utc_through_wall_clock_backstep(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, _policies, observations = await register(runtime)
    observations.publish("unit:before-backstep", registered, failed=True)
    first = await observe(runtime, source, registered, monitor, "unit:before-backstep")
    observations.publish("unit:retained-original-cut", registered, failed=True)
    request = command(runtime, source, "OBSERVE", observation="unit:retained-original-cut")
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    original_monotonic = clock.monotonic_ns()
    clock.step_utc_ns(-1)
    assert request.recorded_ns > clock.now_utc_ns()
    result = await monitor.execute(
        request,
        operation_id="unit:actual-backstep",
        expected_revision=first.revision,
        expected_niche_revision=first.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, PromotionMonitorResult)
    assert result.decision.state.pending_effects == first.decision.state.pending_effects
    assert result.decision.state.stage_entered_ns == registered.decision.state.stage_entered_ns
    assert result.decision.state.stage_entered_ns > clock.now_utc_ns()
    metadata = result.decision.record.monitor
    assert metadata is not None
    assert metadata.observation is not None
    assert metadata.observation.recorded_ns > clock.now_utc_ns()
    assert clock.monotonic_ns() == original_monotonic
    assert await monitor.repository.operation(result.operation_id, deadline_ns=WAIT_NS) == result
    assert effects(runtime) == ((0,) * 9,)


def test_queued_native_monitor_keeps_original_utc_through_wall_clock_backstep(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_queued_native_monitor_keeps_original_utc_through_wall_clock_backstep(runtime)
    )


async def _case_test_original_public_desk_hold_preserves_all_pending_sources(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, _policies, observations = await register(runtime)
    observations.publish("unit:before-desk", registered, failed=True)
    pending = await observe(runtime, source, registered, monitor, "unit:before-desk")
    enrollment = await monitor.repository.enrollment(source.operation_id, deadline_ns=WAIT_NS)
    assert enrollment is not None
    original_request = enrollment.request
    assert original_request.family_id is not None
    request = PromotionInput(
        version_id=original_request.version_id,
        niche_id=original_request.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref=original_request.policy_ref,
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id=original_request.family_id,
        candidate_ids=original_request.candidate_ids,
        sources=original_request.sources,
    )
    held = await composition(runtime).desk.evaluate(
        request,
        operation_id="unit:actual-desk-hold",
        expected_revision=pending.revision,
        expected_niche_revision=pending.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(held, PromotionResult)
    assert held.decision.record.verdict is DeskVerdict.HOLD
    assert held.decision.state.pending_effects == pending.decision.state.pending_effects
    assert (
        held.decision.state.monitor_registration == registered.decision.state.monitor_registration
    )
    assert held.decision.record.monitor is None
    assert effects(runtime) == ((0,) * 9,)


def test_original_public_desk_hold_preserves_all_pending_sources(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_public_desk_hold_preserves_all_pending_sources(runtime))


def test_old_state_wire_and_new_input_forbid_caller_decisions_or_packets() -> None:
    old = canonical_bytes(
        {
            "version_id": "strategy@v1.0#01234567",
            "niche_id": "niche:one",
            "stage": "OBSERVE",
            "stage_entered_ns": 10000,
            "policy_ref": "policy:one",
            "allocation_applied": None,
            "alloc_policy_in_force": None,
            "persistence_count": 0,
            "previous_counted_ns": None,
            "last_demotion_ns": None,
            "sub_state": None,
            "pins": [],
        }
    )
    state = PromotionState.from_bytes(old)
    assert state.monitor_registration is None
    assert state.pending_effects == ()
    assert state.canonical_bytes() == old
    legacy_record = {
        "version_id": state.version_id,
        "from_stage": "LAB",
        "requested_stage": "OBSERVE",
        "stage_after": "OBSERVE",
        "trigger": "STRATEGY_EVALUATION",
        "policy_ref": state.policy_ref,
        "evidence_snapshot_id": "evs:legacy",
        "rows": [],
        "verdict": "PROMOTE",
        "reason": "OBSERVE_STARTED",
        "actor": "SYSTEM",
        "pins_used": [],
        "overridden_keys": [],
        "waivers": [],
    }
    assert PromotionEvaluation.from_bytes(
        canonical_bytes(legacy_record)
    ).canonical_bytes() == canonical_bytes(legacy_record)
    old_result = canonical_bytes(
        {
            "operation_id": "legacy:published",
            "input_id": "pmi:legacy",
            "revision": 1,
            "niche_revision": 1,
            "audit_sequence": 1,
            "decision": {
                "state": loads_strict(old),
                "niche": {"niche_id": state.niche_id, "champion_id": None, "challenger_ids": []},
                "record": legacy_record,
            },
        }
    )
    assert decode_promotion_result(old_result).canonical_bytes() == old_result
    request = PromotionMonitorInput(
        operation="REGISTER",
        version_id=state.version_id,
        niche_id=state.niche_id,
        policy_ref=state.policy_ref,
        recorded_ns=10000,
        promotion_operation_id="actual:source",
    )
    assert not {"gate", "family_id", "packet", "decision"} & request.model_dump().keys()
    opaque = PromotionMonitorInput(
        operation="OBSERVE",
        version_id=state.version_id,
        niche_id=state.niche_id,
        policy_ref=state.policy_ref,
        recorded_ns=10000,
        promotion_operation_id="actual:source",
        observation_ref="native/observation@v2#original",
    )
    assert (
        PromotionMonitorInput.from_bytes(opaque.canonical_bytes()).observation_ref
        == opaque.observation_ref
    )
    with pytest.raises(ValueError, match="INPUT_KIND_REFUSED"):
        decode_promotion_input(request.canonical_bytes())
    fields = loads_strict(request.canonical_bytes())
    assert isinstance(fields, dict)
    for key in ("packet", "decision", "applied", "receipt"):
        with pytest.raises(ValidationError, match="extra_forbidden"):
            PromotionMonitorInput.model_validate(fields | {key: True}, strict=True)


async def _case_test_real_cas_and_operation_source_conflicts_preserve_original_pending(
    runtime: ExecutionStoreRuntime,
) -> None:
    source, registered, monitor, _policies, observations = await register(runtime)
    observations.publish("unit:cas", registered, failed=True)
    result = await observe(runtime, source, registered, monitor, "unit:cas")
    before = counts(runtime)
    with pytest.raises(PromotionConflictError, match="VERSION_OR_NICHE_CHANGED"):
        await monitor.execute(
            command(runtime, source, "OBSERVE", observation="unit:cas"),
            operation_id="unit:stale-cas",
            expected_revision=registered.revision,
            expected_niche_revision=registered.niche_revision,
            deadline_ns=WAIT_NS,
        )
    with pytest.raises(PromotionConflictError, match="OPERATION_INPUT_CHANGED"):
        await monitor.execute(
            command(runtime, source, "OBSERVE", observation="unit:other"),
            operation_id=result.operation_id,
            expected_revision=registered.revision,
            expected_niche_revision=registered.niche_revision,
            deadline_ns=WAIT_NS,
        )
    wrong = command(runtime, source).model_copy(update={"policy_ref": "actual:other-policy"})
    with pytest.raises(PromotionStoreError, match="CURRENT_POLICY_REF_MISMATCH"):
        await monitor.execute(
            wrong,
            operation_id="unit:wrong-policy",
            expected_revision=result.revision,
            expected_niche_revision=result.niche_revision,
            deadline_ns=WAIT_NS,
        )
    assert counts(runtime) == before
    capture = await monitor.repository.capture(
        source.decision.state.version_id, source.decision.state.niche_id, deadline_ns=WAIT_NS
    )
    assert capture.state == result.decision.state


def test_real_cas_and_operation_source_conflicts_preserve_original_pending(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_real_cas_and_operation_source_conflicts_preserve_original_pending(runtime))


async def _case_test_same_full_pending_rolls_back_without_nested_job(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _original, source, repo = await promoted(runtime)
    policies = UnitPolicy(runtime)
    monitor = PromotionMonitor(repo, policy_owner=policies)
    before = counts(runtime)
    request = command(runtime, source)

    def call(writer: WriterConnection) -> None:
        with writer.transaction():

            def forbidden(*_args: object, **_kwargs: object) -> None:
                pytest.fail("monitor_pending opened a second writer job")

            with monkeypatch.context() as patch:
                patch.setattr(WriterThread, "call", forbidden)
                patch.setattr(WriterThread, "run", forbidden)
                result = monitor.execute_pending(
                    writer,
                    request,
                    operation_id="unit:caller-rollback",
                    expected_revision=source.revision,
                    expected_niche_revision=source.niche_revision,
                    deadline_ns=WAIT_NS,
                )
                assert isinstance(result, PromotionMonitorResult)
                assert result.decision.state.monitor_registration is not None
                assert writer.transaction_active
            raise RuntimeError("original FULL caller rollback")

    with pytest.raises(RuntimeError, match="original FULL caller rollback"):
        runtime.core_writer.call(call, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert counts(runtime) == before
    assert await repo.operation("unit:caller-rollback", deadline_ns=WAIT_NS) is None
    with pytest.raises(PromotionStoreError, match="CALLER_FULL_TRANSACTION_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: monitor.execute_pending(
                writer,
                request,
                operation_id="unit:no-full",
                expected_revision=source.revision,
                expected_niche_revision=source.niche_revision,
                deadline_ns=WAIT_NS,
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_same_full_pending_rolls_back_without_nested_job(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(_case_test_same_full_pending_rolls_back_without_nested_job(runtime, monkeypatch))


async def _case_test_policy_read_expiry_rolls_back_original_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    _original, source, repo = await promoted(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)

    class ExpiringPolicy(UnitPolicy):
        def read_pending(
            self,
            writer: WriterConnection,
            enrollment: PromotionMonitorEnrollment,
            snapshot: PromotionSnapshot,
            *,
            deadline_ns: int,
        ) -> MonitorPolicyPacket | MissingOwner:
            packet = super().read_pending(writer, enrollment, snapshot, deadline_ns=deadline_ns)
            assert isinstance(clock, ManualClock)
            clock.advance_ns(max(0, deadline_ns - clock.monotonic_ns()))
            return packet

    monitor = PromotionMonitor(repo, policy_owner=ExpiringPolicy(runtime))
    before = counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await monitor.execute(
            command(runtime, source),
            operation_id="unit:expired",
            expected_revision=source.revision,
            expected_niche_revision=source.niche_revision,
            deadline_ns=WAIT_NS,
        )
    assert counts(runtime) == before


def test_policy_read_expiry_rolls_back_original_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_policy_read_expiry_rolls_back_original_operation(runtime))


async def _case_test_cancelled_monitor_retains_completed_native_result(
    runtime: ExecutionStoreRuntime,
) -> None:
    _original, source, repo = await promoted(runtime)
    entered, release = Event(), Event()

    class PausedPolicy(UnitPolicy):
        def read_pending(
            self,
            writer: WriterConnection,
            enrollment: PromotionMonitorEnrollment,
            snapshot: PromotionSnapshot,
            *,
            deadline_ns: int,
        ) -> MonitorPolicyPacket | MissingOwner:
            packet = super().read_pending(writer, enrollment, snapshot, deadline_ns=deadline_ns)
            entered.set()
            if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("functional monitor release missing")
            return packet

    monitor = PromotionMonitor(repo, policy_owner=PausedPolicy(runtime))
    task = asyncio.create_task(
        monitor.execute(
            command(runtime, source),
            operation_id="unit:cancelled",
            expected_revision=source.revision,
            expected_niche_revision=source.niche_revision,
            deadline_ns=WAIT_NS,
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        result = await repo.operation("unit:cancelled", deadline_ns=WAIT_NS)
        assert isinstance(result, PromotionMonitorResult)
        assert result.decision.state.monitor_registration is not None
        assert effects(runtime) == ((0,) * 9,)
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def test_cancelled_monitor_retains_completed_native_result(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_cancelled_monitor_retains_completed_native_result(runtime))
