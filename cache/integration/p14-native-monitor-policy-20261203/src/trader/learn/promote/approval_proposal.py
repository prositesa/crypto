"""Derived approval display from an original current HOLD and native policy DATA.

GET creates no record, nonce, approval or mode assignment. The browser can only
refer to this derived display. Native admission and durable HUMAN publication
remain with their original issuer; current financial checks remain with Core.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

from trader.learn.promote.desk import _target
from trader.learn.promote.models import SourceKind
from trader.learn.promote.policy_source import PolicyMember
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.promo_stage import Stage, canonical_stage
from trader_domain.promotion_approval import ApprovalBinding, ApprovalIntent, ApprovalProposal

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion import PromotionApprovalAssessment, PromotionRepository
    from trader.store.repos.promotion_policy import (
        CurrentPromotionPolicy,
        PromotionPolicyRepository,
    )
    from trader.store.writer_thread import WriterThread
    from trader_domain.promotion_approval import Target


class ApprovalProposalSource:
    """Structural implementation of the native approval writer's pending port."""

    def __init__(
        self, promotions: PromotionRepository, policies: PromotionPolicyRepository
    ) -> None:
        if promotions.owner is not policies.owner or promotions.clock is not policies.clock:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_SHARED_CORE_OWNER_REQUIRED")
        self.promotions, self.policies = promotions, policies
        self.owner: WriterThread = promotions.owner
        self.clock = promotions.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Preserve the original caller's physical lease/admission.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    @staticmethod
    def _proposal(
        assessment: PromotionApprovalAssessment, policy: CurrentPromotionPolicy
    ) -> ApprovalProposal | None:
        request, result = assessment.request, assessment.result
        record, state = result.decision.record, result.decision.state
        target = canonical_stage(record.requested_stage)
        if target not in (
            Stage.OBSERVE,
            Stage.PAPER,
            Stage.SHADOW,
            Stage.CONTROLLED_LIVE,
        ) or target is not _target(request):
            return None
        semantic = policy.stored.artifact.semantic
        binding = ApprovalBinding(
            operation_id=result.operation_id,
            version_id=request.version_id,
            niche_id=request.niche_id,
            target=cast("Target", target.value),
            policy_ref=request.policy_ref,
            policy_sha256=semantic.policy_sha256,
            evidence_input_id=request.input_id,
            evidence_sha256=request.digest(),
            expected_revision=result.revision,
            expected_niche_revision=result.niche_revision,
            assessment_record_id=record.record_id,
            assessment_audit_sequence=assessment.audit_sequence,
            assessment_payload_sha256=assessment.payload_sha256,
        )
        # Every value is an original decoder field or the actual pinned policy
        # projection. Fresh read clocks/deadlines never enter display identity.
        display = {
            "binding": binding.model_dump(mode="python"),
            "recorded_stage": state.stage.value,
            "recorded_state_policy_ref": state.policy_ref,
            "recorded_allocation_applied": state.allocation_applied,
            "recorded_state_sha256": state.digest(),
            "family_id": request.family_id,
            "candidate_ids": request.candidate_ids,
            "evidence_references": tuple(
                source.model_dump(mode="python")
                for source in sorted(
                    request.sources,
                    key=lambda source: (
                        source.kind.value,
                        source.audit_sequence,
                        source.artifact_id,
                    ),
                )
            ),
            "criterion_rows": tuple(row.model_dump(mode="python") for row in record.rows),
            "waivers": record.waivers,
            "pins_used": record.pins_used,
            "overridden_keys": record.overridden_keys,
            "producer_policy_values": tuple(
                entry.model_dump(mode="python") for entry in policy.producer_values
            ),
            "min_n_floor": semantic.min_n_floor,
        }
        proposal = ApprovalProposal(
            action="PROMOTION_APPROVAL_REQUESTED_V1",
            artifact_id=canonical_sha256(
                {"binding": binding.model_dump(mode="python"), "displayed": display}
            ),
            binding=binding,
            displayed_json=canonical_bytes(display).decode("ascii"),
            displayed_sha256=canonical_sha256(display),
        )
        # Original wire budget; never clip or replace a too-large original view.
        proposal.canonical_bytes()
        return proposal

    def read_pending(
        self,
        writer: WriterConnection,
        *,
        audit_sequence: int,
        payload_sha256: str,
        deadline_ns: int,
    ) -> ApprovalProposal | None:
        """Actual read for GET in caller FULL; no job, transaction or write."""
        self._check(writer, deadline_ns)
        with self._budget(writer, deadline_ns):
            assessment = self.promotions.approval_assessment_pending(
                writer,
                audit_sequence=audit_sequence,
                payload_sha256=payload_sha256,
                deadline_ns=deadline_ns,
            )
            if assessment is None:
                self._check(writer, deadline_ns)
                return None
            request = assessment.request
            references = tuple(
                source for source in request.sources if source.kind is SourceKind.POLICY
            )
            if len(references) != 1 or references[0].artifact_id != request.policy_ref:
                self._check(writer, deadline_ns)
                return None
            policy = self.policies.current_pending(
                writer,
                reference=references[0],
                member=PolicyMember(version_id=request.version_id, niche_id=request.niche_id),
                deadline_ns=deadline_ns,
            )
            if policy is None:
                self._check(writer, deadline_ns)
                return None
            proposal = self._proposal(assessment, policy)
            self._check(writer, deadline_ns)
            return proposal

    def pending(
        self, writer: WriterConnection, intent: ApprovalIntent, *, deadline_ns: int
    ) -> ApprovalProposal | None:
        """Re-derive exactly what the native issuer says the browser displayed."""
        if type(intent) is not ApprovalIntent:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_INTENT_REQUIRED")
        proposal = self.read_pending(
            writer,
            audit_sequence=intent.assessment_audit_sequence,
            payload_sha256=intent.assessment_payload_sha256,
            deadline_ns=deadline_ns,
        )
        self._check(writer, deadline_ns)
        if proposal is None or (
            proposal.artifact_id != intent.proposal_id
            or proposal.displayed_sha256 != intent.displayed_sha256
        ):
            return None
        return proposal

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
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
                return result

    async def read(
        self, *, audit_sequence: int, payload_sha256: str, deadline_ns: int
    ) -> ApprovalProposal | None:
        """Outer GET boundary: one retained original read job and FULL snapshot."""

        def operation(writer: WriterConnection) -> ApprovalProposal | None:
            self._check(writer, deadline_ns)
            with writer.transaction():
                return self.read_pending(
                    writer,
                    audit_sequence=audit_sequence,
                    payload_sha256=payload_sha256,
                    deadline_ns=deadline_ns,
                )

        return await self._run(operation)
