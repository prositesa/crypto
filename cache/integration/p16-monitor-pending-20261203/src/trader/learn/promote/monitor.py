"""Native monitor metadata on the original Core writer; no financial effect authority.

Policy and observation ports must perform their actual original source joins under
this caller FULL and deadline. Their constructors, references and hashes grant no
policy or effect. Unwired producers remain HOLD; ACK has no positive implementation
until the original VersionRestriction/Risk consumer supplies its native receipt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.learn.gate.actions import (
    MonitorObservation,
    MonitorUnavailable,
    action_from_observation,
    merge_pending_actions,
    monitor_status,
)
from trader.learn.promote.desk_sources import MissingOwner
from trader.learn.promote.models import (
    CoreAuditOwnerSource,
    NativeOwnerSource,
    PromotionDecision,
    PromotionEvaluation,
    PromotionMonitorInput,
    PromotionMonitorMetadata,
    PromotionMonitorRegistration,
    PromotionMonitorResult,
    PromotionPendingEffect,
    PromotionUnavailable,
    SourceKind,
)
from trader.store.repos.promotion import PromotionStoreError
from trader_domain.promo_desk import DeskVerdict

if TYPE_CHECKING:
    from trader.learn.promote.models import PromotionSnapshot, PromotionState, StoredPromotionResult
    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion import PromotionMonitorEnrollment, PromotionRepository
    from trader_domain.learn_monitor_policy import MonitorPolicyPacket


@dataclass(frozen=True, slots=True)
class OriginalMonitorObservation:
    """The native observation and its independently loaded original source coordinate."""

    observation: MonitorObservation
    source: CoreAuditOwnerSource | NativeOwnerSource


class MonitorPolicyOwner(Protocol):
    def read_pending(
        self,
        writer: WriterConnection,
        enrollment: PromotionMonitorEnrollment,
        snapshot: PromotionSnapshot,
        *,
        deadline_ns: int,
    ) -> MonitorPolicyPacket | MissingOwner | None:
        """Join actual current effective/pinned policy, never substitute a frozen hash."""
        ...


class OriginalMonitorOwner(Protocol):
    def read_pending(
        self,
        writer: WriterConnection,
        registration: PromotionMonitorRegistration,
        policy: MonitorPolicyPacket,
        snapshot: PromotionSnapshot,
        observation_ref: str,
        *,
        deadline_ns: int,
    ) -> OriginalMonitorObservation | MonitorUnavailable | None:
        """Load the actual native source, layer/version/prm/clock cut and shared decision."""
        ...


class PromotionMonitor:
    """Synchronous owner joins inside one native repository command, never a ticker."""

    def __init__(
        self,
        repository: PromotionRepository,
        *,
        policy_owner: MonitorPolicyOwner | None = None,
        observation_owner: OriginalMonitorOwner | None = None,
    ) -> None:
        self.repository = repository
        self.policy_owner, self.observation_owner = policy_owner, observation_owner

    async def execute(
        self,
        request: PromotionMonitorInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        def evaluate(
            writer: WriterConnection, snapshot: PromotionSnapshot, command: PromotionMonitorInput
        ) -> PromotionDecision | PromotionUnavailable:
            return self.decide(writer, snapshot, command, operation_id, deadline_ns)

        return await self.repository.monitor(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=evaluate,
            deadline_ns=deadline_ns,
        )

    def execute_pending(
        self,
        writer: WriterConnection,
        request: PromotionMonitorInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        def evaluate(
            admitted: WriterConnection, snapshot: PromotionSnapshot, command: PromotionMonitorInput
        ) -> PromotionDecision | PromotionUnavailable:
            return self.decide(admitted, snapshot, command, operation_id, deadline_ns)

        return self.repository.monitor_pending(
            writer,
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            evaluator=evaluate,
            deadline_ns=deadline_ns,
        )

    def decide(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionMonitorInput,
        operation_id: str,
        deadline_ns: int,
    ) -> PromotionDecision | PromotionUnavailable:
        state = snapshot.state
        if state is None:
            return PromotionUnavailable(
                reason="MONITOR_STATE_UNAVAILABLE", missing_owners=("PROMOTION_STATE",)
            )
        if request.policy_ref != state.policy_ref:
            raise PromotionStoreError("PROMOTION_MONITOR_CURRENT_POLICY_REF_MISMATCH")
        enrollment = self.repository.enrollment_pending(
            writer, request.promotion_operation_id, deadline_ns=deadline_ns
        )
        if enrollment is None:
            return self._record(
                snapshot, request, "MONITOR_PROMOTION_UNAVAILABLE", ("PROMOTION_SOURCE",)
            )
        if (enrollment.request.version_id, enrollment.request.niche_id) != (
            request.version_id,
            request.niche_id,
        ):
            raise PromotionStoreError("PROMOTION_MONITOR_PROMOTION_IDENTITY_MISMATCH")
        if request.operation == "ACK":
            return self._ack(writer, snapshot, request, deadline_ns)
        policy = self._policy(writer, enrollment, snapshot, deadline_ns)
        if isinstance(policy, MissingOwner):
            return self._record(snapshot, request, "MONITOR_POLICY_UNAVAILABLE", (policy.name,))
        if request.operation == "REGISTER":
            registration = PromotionMonitorRegistration(
                operation_id=operation_id,
                promotion_operation_id=enrollment.result.operation_id,
                promotion_input_id=enrollment.result.input_id,
                prm_record_id=enrollment.result.decision.record.record_id,
                version_id=enrollment.request.version_id,
                niche_id=enrollment.request.niche_id,
                promotion_policy_ref=enrollment.request.policy_ref,
                registered_version_revision=enrollment.result.revision,
                registered_niche_revision=enrollment.result.niche_revision,
                audit_sequence=enrollment.audit_sequence,
                payload_sha256=enrollment.payload_sha256,
                audit_record_hash=enrollment.audit_record_hash,
                promoted_utc_ns=enrollment.promoted_utc_ns,
                policy_packet=policy,
                pins=state.pins,
            )
            return self._record(
                snapshot,
                request,
                "MONITOR_REGISTERED",
                (),
                policy=policy,
                state=state.model_copy(update={"monitor_registration": registration}),
            )
        return self._observe(writer, snapshot, request, operation_id, deadline_ns, policy)

    def _policy(
        self,
        writer: WriterConnection,
        enrollment: PromotionMonitorEnrollment,
        snapshot: PromotionSnapshot,
        deadline_ns: int,
    ) -> MonitorPolicyPacket | MissingOwner:
        if self.policy_owner is None:
            return MissingOwner("MONITOR_POLICY_OWNER")
        policy = self.policy_owner.read_pending(
            writer, enrollment, snapshot, deadline_ns=deadline_ns
        )
        return MissingOwner("MONITOR_POLICY_OWNER") if policy is None else policy

    def _observe(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionMonitorInput,
        operation_id: str,
        deadline_ns: int,
        policy: MonitorPolicyPacket,
    ) -> PromotionDecision:
        state = snapshot.state
        if state is None or request.observation_ref is None:
            raise PromotionStoreError("PROMOTION_MONITOR_ORIGINAL_STATE_REQUIRED")
        registration = state.monitor_registration
        if registration is None:
            return self._record(
                snapshot,
                request,
                "MONITOR_REGISTRATION_UNAVAILABLE",
                ("MONITOR_REGISTRATION",),
                policy=policy,
            )
        if registration.promotion_operation_id != request.promotion_operation_id:
            raise PromotionStoreError("PROMOTION_MONITOR_REGISTRATION_OPERATION_MISMATCH")
        if self.observation_owner is None:
            return self._record(
                snapshot,
                request,
                "MONITOR_OBSERVATION_UNAVAILABLE",
                ("MONITOR_OBSERVATION_OWNER",),
                policy=policy,
            )
        original = self.observation_owner.read_pending(
            writer, registration, policy, snapshot, request.observation_ref, deadline_ns=deadline_ns
        )
        if original is None:
            return self._record(
                snapshot,
                request,
                "MONITOR_OBSERVATION_UNAVAILABLE",
                ("MONITOR_OBSERVATION_OWNER",),
                policy=policy,
            )
        if isinstance(original, MonitorUnavailable):
            return self._record(
                snapshot,
                request,
                "MONITOR_OBSERVATION_UNAVAILABLE",
                original.missing_sources,
                policy=policy,
            )
        observation = original.observation
        if (
            observation.decision.change_ref != registration.prm_record_id
            or observation.decision.policy_hash != policy.content_sha256
            or (
                isinstance(original.source, CoreAuditOwnerSource)
                and original.source.reference.kind is not SourceKind.MONITOR
            )
        ):
            raise PromotionStoreError("PROMOTION_MONITOR_OBSERVATION_BINDING_MISMATCH")
        retained = merge_pending_actions(
            tuple(item.action for item in state.pending_effects),
            action_from_observation(observation),
        )
        identities = tuple(item.input_id for item in retained)
        if len(set(identities)) != len(identities):
            raise PromotionStoreError("PROMOTION_MONITOR_INPUT_ID_REUSED")
        previous = {item.action.input_id: item for item in state.pending_effects}
        pending = tuple(
            previous[item.input_id]
            if item.input_id in previous
            else PromotionPendingEffect(
                monitor_operation_id=operation_id,
                registration_operation_id=registration.operation_id,
                policy_packet_sha256=policy.content_sha256,
                source=original.source,
                action=item,
            )
            for item in retained
        )
        return self._record(
            snapshot,
            request,
            "MONITOR_PENDING" if pending else "MONITOR_" + monitor_status(observation.decision),
            (),
            policy=policy,
            original=original,
            state=state.model_copy(update={"pending_effects": pending}),
        )

    def _ack(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionMonitorInput,
        deadline_ns: int,
    ) -> PromotionDecision:
        state = snapshot.state
        if state is None:
            raise PromotionStoreError("PROMOTION_MONITOR_ORIGINAL_STATE_REQUIRED")
        pending = next(
            (
                item
                for item in state.pending_effects
                if item.action.input_id == request.pending_input_id
            ),
            None,
        )
        if pending is None:
            return self._record(
                snapshot, request, "MONITOR_PENDING_UNAVAILABLE", ("PENDING_MONITOR_ACTION",)
            )
        registered = self.repository.operation_pending(
            writer, pending.registration_operation_id, deadline_ns=deadline_ns
        )
        if not isinstance(registered, PromotionMonitorResult):
            raise PromotionStoreError("PROMOTION_MONITOR_ORIGINAL_REGISTRATION_REQUIRED")
        registration = registered.decision.state.monitor_registration
        if (
            registration is None
            or registration.operation_id != registered.operation_id
            or registration.operation_id != pending.registration_operation_id
            or registration.promotion_operation_id != request.promotion_operation_id
            or registered.decision.record.monitor is None
            or registered.decision.record.monitor.operation != "REGISTER"
        ):
            raise PromotionStoreError("PROMOTION_MONITOR_ACK_REGISTRATION_MISMATCH")
        return self._record(
            snapshot, request, "MONITOR_EFFECT_UNAVAILABLE", ("VERSION_EFFECT_OWNER",)
        )

    @staticmethod
    def _record(
        snapshot: PromotionSnapshot,
        request: PromotionMonitorInput,
        reason: str,
        missing: tuple[str, ...],
        *,
        policy: MonitorPolicyPacket | None = None,
        original: OriginalMonitorObservation | None = None,
        state: PromotionState | None = None,
    ) -> PromotionDecision:
        current = snapshot.state
        if current is None or snapshot.niche is None:
            raise PromotionStoreError("PROMOTION_MONITOR_ORIGINAL_STATE_REQUIRED")
        after = current if state is None else state
        return PromotionDecision(
            state=after,
            niche=snapshot.niche,
            record=PromotionEvaluation(
                version_id=request.version_id,
                from_stage=current.stage,
                requested_stage=current.stage,
                stage_after=after.stage,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.HOLD,
                reason=reason,
                monitor=PromotionMonitorMetadata(
                    operation=request.operation,
                    missing_owners=tuple(sorted(set(missing))),
                    policy_packet=policy,
                    observation=None if original is None else original.observation,
                    source=None if original is None else original.source,
                ),
            ),
        )
