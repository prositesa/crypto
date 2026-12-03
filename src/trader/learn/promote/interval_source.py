"""Genuine per-version EVAL DATA on original schedule/policy/promotion owners.

This creates no scheduler, timer, queue, writer or policy default. The original
P14 reader owns interval bytes/outbox/audit validation. Current public native
readers supply the whole policy/lane and matching snapshot projections; missing
facts never become a persistence count or financial authority.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.learn.promote.desk_sources import MissingOwner
from trader.learn.promote.operations import promotion_event_operation_id
from trader.store.audit_db import AuditIntegrityError
from trader.store.migrate import require_full
from trader.store.promotion_policy_records import PolicyLaneIdentity, PolicyLaneProof, PolicyMember
from trader.store.repos.learn_schedule import (
    INTERVAL_KIND,
    LearningScheduleError,
    LearnScheduleRepository,
    StoredEvaluationInterval,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.promo_desk import EvaluationTrigger
from trader_domain.promo_stage import Stage
from trader_domain.promotion_models import (
    INT64_MAX,
    ObserveStartInput,
    PolicyEntry,
    PromotionInput,
    PromotionSnapshot,
    SourceKind,
    SourceReference,
)

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.promotion import CurrentPromotionCommand

_LANES = TypeAdapter(tuple[PolicyLaneIdentity, ...])
_PROOFS = TypeAdapter(tuple[PolicyLaneProof, ...])


@dataclass(frozen=True, slots=True)
class PromotionIntervalContext:
    interval: StoredEvaluationInterval
    command: CurrentPromotionCommand
    member: PolicyMember
    policy_reference: SourceReference


@dataclass(frozen=True, slots=True)
class VerifiedPromotionInterval:
    """Original captured UTC for this one source-bound operation, not a grant."""

    captured_utc_ns: int
    interval_s: Decimal


class PromotionIntervalSource:
    def __init__(
        self,
        schedules: LearnScheduleRepository,
        *,
        max_origin_records: int,
        max_origin_bytes: int,
    ) -> None:
        if not isinstance(schedules, LearnScheduleRepository):
            raise TypeError("PROMOTION_ORIGINAL_INTERVAL_REPOSITORY_REQUIRED")
        if (
            type(max_origin_records) is not int
            or not 0 <= max_origin_records <= INT64_MAX
            or type(max_origin_bytes) is not int
            or not 1 <= max_origin_bytes <= INT64_MAX
        ):
            raise ValueError("PROMOTION_INTERVAL_ORIGIN_ALLOCATIONS_REQUIRED")
        self.schedules, self.policies = schedules, schedules.policies
        self.promotions, self.owner, self.clock = (
            self.policies.promotions,
            schedules.owner,
            schedules.clock,
        )
        if self.promotions.owner is not self.owner or self.promotions.clock is not self.clock:
            raise ValueError("PROMOTION_INTERVAL_SAME_NATIVE_OWNERS_REQUIRED")
        self.max_origin_records, self.max_origin_bytes = max_origin_records, max_origin_bytes

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PROMOTION_INTERVAL_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_INTERVAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _owned(self, writer: WriterConnection, deadline_ns: int) -> None:
        self._check(writer, deadline_ns)
        if not self.owner.audit_connection_is_owned(writer) or not writer.transaction_active:
            raise ValueError("PROMOTION_INTERVAL_CALLER_FULL_REQUIRED")
        require_full(writer)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Narrow the actual caller lease, never replace it.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _source_allocation(self, writer: WriterConnection) -> None:
        ((size,),) = writer.query(
            "SELECT COALESCE(SUM(length(CAST(state_json AS BLOB))),0) FROM promotion_state"
        )
        if type(size) is not int or size < 0:
            raise AuditIntegrityError("PROMOTION_INTERVAL_SOURCE_SIZE_INVALID")
        if size > self.schedules.max_source_bytes:
            raise LearningScheduleError("LEARNING_SCHEDULE_SOURCE_ALLOCATION_LIMIT")

    @staticmethod
    def _state_projection(snapshot: PromotionSnapshot) -> tuple[object, ...]:
        return snapshot.revision, snapshot.niche_revision, snapshot.state, snapshot.niche

    def _current_pending(
        self, writer: WriterConnection, saved: StoredEvaluationInterval, deadline_ns: int
    ) -> PromotionIntervalContext | MissingOwner:
        payload = saved.event.payload
        member = PolicyMember.model_validate_json(canonical_bytes(payload["member"]), strict=True)
        reference = SourceReference.model_validate_json(
            canonical_bytes(payload["policy_source"]), strict=True
        )
        if reference.kind is not SourceKind.POLICY:
            raise AuditIntegrityError("PROMOTION_INTERVAL_ORIGINAL_POLICY_REFERENCE_REQUIRED")
        published = PromotionSnapshot.model_validate_json(
            canonical_bytes(payload["snapshot"]), strict=True
        )
        published_lanes = _LANES.validate_json(
            canonical_bytes(payload["policy_members"]), strict=True
        )
        published_proofs = _PROOFS.validate_json(
            canonical_bytes(payload["current_lane_proofs"]), strict=True
        )
        self._source_allocation(writer)
        current = self.policies.current_pending(
            writer, reference=reference, member=member, deadline_ns=deadline_ns
        )
        if current is None:
            return MissingOwner("CURRENT_EVAL_INTERVAL_POLICY")
        identities = tuple(
            PolicyMember(version_id=lane.version_id, niche_id=lane.niche_id)
            for lane in current.stored.artifact.semantic.lanes
        )
        fresh = self.policies.capture_pending(writer, members=identities, deadline_ns=deadline_ns)
        if (
            fresh.semantic != current.stored.artifact.semantic
            or published_lanes != current.stored.artifact.semantic.lanes
            or published_proofs != fresh.lane_proofs
        ):
            return MissingOwner("CURRENT_EVAL_INTERVAL_WHOLE_POLICY")
        native = self.promotions.capture_pending(
            writer, member.version_id, member.niche_id, deadline_ns=deadline_ns
        )
        if native != published or native.state is None or native.state.stage is Stage.RETIRED:
            return MissingOwner("CURRENT_EVAL_INTERVAL_STATE")
        return self._command_pending(
            writer, saved, member, reference, native, current.producer_values, deadline_ns
        )

    def _command_pending(
        self,
        writer: WriterConnection,
        saved: StoredEvaluationInterval,
        member: PolicyMember,
        reference: SourceReference,
        native: PromotionSnapshot,
        producer_values: tuple[PolicyEntry, ...],
        deadline_ns: int,
    ) -> PromotionIntervalContext | MissingOwner:
        command = self.promotions.current_command_pending(
            writer,
            member.version_id,
            member.niche_id,
            max_origin_records=self.max_origin_records,
            max_origin_bytes=self.max_origin_bytes,
            deadline_ns=deadline_ns,
        )
        if command is None or command.command_origin is None:
            return MissingOwner("ORIGINAL_CURRENT_PROMOTION_COMMAND")
        if self._state_projection(command.snapshot) != self._state_projection(native):
            return MissingOwner("CURRENT_EVAL_INTERVAL_COMMAND_STATE")
        original = command.command_origin.request
        if not isinstance(original, (ObserveStartInput, PromotionInput)) or (
            original.policy_ref != reference.artifact_id
        ):
            return MissingOwner("CURRENT_PROMOTION_COMMAND_POLICY")
        values = {entry.key: entry.native() for entry in producer_values}
        interval = values.get("promo.eval_interval_s")
        if type(interval) is not Decimal or self._interval(saved).interval_s != interval:
            return MissingOwner("CURRENT_EVAL_INTERVAL_DURATION")
        self._check(writer, deadline_ns)
        return PromotionIntervalContext(saved, command, member, reference)

    def context_pending(
        self, writer: WriterConnection, event: OutboxEvent, *, deadline_ns: int
    ) -> PromotionIntervalContext | MissingOwner:
        self._owned(writer, deadline_ns)
        if event.kind != INTERVAL_KIND:
            return MissingOwner("ORIGINAL_EVAL_INTERVAL_PRODUCER")
        with self._budget(writer, deadline_ns):
            saved = self.schedules.read_pending(writer, event=event, deadline_ns=deadline_ns)
            if saved is None:
                return MissingOwner("ORIGINAL_EVAL_INTERVAL_PRODUCER")
            return self._current_pending(writer, saved, deadline_ns)

    @staticmethod
    def references(context: PromotionIntervalContext) -> tuple[SourceReference, ...]:
        origin = context.command.command_origin
        if origin is None:
            raise ValueError("PROMOTION_INTERVAL_ORIGINAL_COMMAND_REQUIRED")
        sources = tuple(
            context.policy_reference if ref.kind is SourceKind.POLICY else ref
            for ref in origin.request.sources
            if ref.kind is not SourceKind.EVAL_INTERVAL
        )
        saved = context.interval
        return (
            *sources,
            SourceReference(
                kind=SourceKind.EVAL_INTERVAL,
                artifact_id=saved.artifact_id,
                audit_sequence=saved.audit.sequence,
                payload_sha256=saved.payload_sha256,
            ),
        )

    def verify_pending(
        self,
        writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionInput,
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> VerifiedPromotionInterval | MissingOwner:
        self._owned(writer, deadline_ns)
        references = tuple(ref for ref in request.sources if ref.kind is SourceKind.EVAL_INTERVAL)
        if request.trigger is not EvaluationTrigger.EVAL_INTERVAL or len(references) != 1:
            return MissingOwner("ORIGINAL_EVAL_INTERVAL_PRODUCER")
        ref = references[0]
        with self._budget(writer, deadline_ns):
            saved = self.schedules.read_at_pending(
                writer, audit_sequence=ref.audit_sequence, deadline_ns=deadline_ns
            )
            if saved is None:
                return MissingOwner("ORIGINAL_EVAL_INTERVAL_PRODUCER")
            if (
                ref.artifact_id != saved.artifact_id
                or ref.payload_sha256 != saved.payload_sha256
                or request.recorded_ns != saved.recorded_utc_ns
                or operation_id != promotion_event_operation_id("core.db", saved.event)
            ):
                return MissingOwner("ORIGINAL_EVAL_INTERVAL_BINDING")
            context = self._current_pending(writer, saved, deadline_ns)
            if isinstance(context, MissingOwner):
                return context
            origin = context.command.command_origin
            if origin is None:
                raise AuditIntegrityError("PROMOTION_INTERVAL_VERIFIED_CONTEXT_MISSING")
            original = origin.request
            if (
                self._state_projection(snapshot) != self._state_projection(context.command.snapshot)
                or request.version_id != context.member.version_id
                or request.niche_id != context.member.niche_id
                or not isinstance(original, (PromotionInput, ObserveStartInput))
                or request.family_id != original.family_id
                or request.candidate_ids != original.candidate_ids
                or request.policy_ref != context.policy_reference.artifact_id
                or request.sources != self.references(context)
            ):
                return MissingOwner("CURRENT_EVAL_INTERVAL_COMMAND_BINDING")
            self._check(writer, deadline_ns)
            return self._interval(saved)

    @staticmethod
    def _interval(saved: StoredEvaluationInterval) -> VerifiedPromotionInterval:
        captured, interval = (
            saved.event.payload.get("captured_utc_ns"),
            saved.event.payload.get("interval_s"),
        )
        if type(captured) is not int or type(interval) is not str:
            raise AuditIntegrityError("PROMOTION_INTERVAL_ORIGINAL_TIME_TYPES_REQUIRED")
        return VerifiedPromotionInterval(captured, Decimal(interval))

    def historical_pending(
        self, writer: WriterConnection, request: PromotionInput, *, deadline_ns: int
    ) -> MissingOwner | None:
        """Validate static native evidence after the desk proved original approval.

        This deliberately returns no counted interval. The original accepted act
        remains bound by the actual approval owner to its post-HOLD assessment;
        the old publication is not required to describe the now newer HOLD cut.
        """
        self._owned(writer, deadline_ns)
        references = tuple(ref for ref in request.sources if ref.kind is SourceKind.EVAL_INTERVAL)
        if len(references) != 1:
            return MissingOwner("ORIGINAL_APPROVED_EVAL_INTERVAL")
        reference = references[0]
        with self._budget(writer, deadline_ns):
            saved = self.schedules.read_at_pending(
                writer, audit_sequence=reference.audit_sequence, deadline_ns=deadline_ns
            )
            if saved is None or (
                reference.artifact_id != saved.artifact_id
                or reference.payload_sha256 != saved.payload_sha256
                or request.recorded_ns < saved.recorded_utc_ns
                or saved.event.payload.get("member")
                != {"version_id": request.version_id, "niche_id": request.niche_id}
            ):
                return MissingOwner("ORIGINAL_APPROVED_EVAL_INTERVAL")
            self._check(writer, deadline_ns)
            return None

    async def prepare(
        self, event: OutboxEvent, *, deadline_ns: int
    ) -> PromotionIntervalContext | MissingOwner:
        def operation(writer: WriterConnection) -> PromotionIntervalContext | MissingOwner:
            self._deadline(deadline_ns)
            with writer.transaction():
                result = self.context_pending(writer, event, deadline_ns=deadline_ns)
                self._check(writer, deadline_ns)
            return result

        task = asyncio.create_task(self.owner.run(operation))
        cancelled = False
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError:
                if task.cancelled():
                    raise
                cancelled = True
            else:
                if cancelled:
                    raise asyncio.CancelledError
                self._deadline(deadline_ns)
                return result
