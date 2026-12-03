"""Read an original accepted HUMAN act and recheck its exact current applicability.

CURRENT here means the durably accepted act still matches the original current
proposal/state/policy/evidence. It asserts no fresh device pairing, clock health,
TTL, financial permission or LIVE readiness. Only the native issuer publishes
the original act; no browser admission, actor flag or UID is accepted here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.learn.promote.approval_effect import approved_effect_operation_id
from trader.learn.promote.desk import _target
from trader.learn.promote.desk_sources import (
    ApprovalAssessment,
    CurrentOwnerReceipt,
    HumanPromotionApproval,
    MissingOwner,
)
from trader.learn.promote.models import CoreAuditOwnerSource, SourceKind
from trader.store.audit_db import AuditIntegrityError
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.promo_stage import Stage
from trader_domain.promotion_approval import ApprovalIntent

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from trader.learn.promote.approval_proposal import ApprovalProposalSource
    from trader.learn.promote.models import PromotionCommand, SourceReference
    from trader.store.connection import WriterConnection
    from trader.store.repos.promotion_approval import PromotionApprovalRepository
    from trader_domain.promotion_approval import ApprovalArtifact, ApprovalProposal, ApprovalReceipt

_MISSING = "HUMAN_PROMOTION_APPROVAL_OWNER"
_CURRENT_KINDS = frozenset(
    {SourceKind.RISK, SourceKind.LIVE_AUTHORITY, SourceKind.HUMAN_APPROVAL, SourceKind.MONITOR}
)


def _evidence(command: PromotionCommand) -> tuple[SourceReference, ...]:
    return tuple(
        sorted(
            (source for source in command.sources if source.kind not in _CURRENT_KINDS),
            key=lambda source: (source.kind.value, source.audit_sequence, source.artifact_id),
        )
    )


def _same_command(original: PromotionCommand, current: PromotionCommand) -> bool:
    # The effect has a new as-of time and new current-owner observations. Its
    # original route, roster, static evidence and every other command field stay.
    def stable(command: PromotionCommand) -> dict[str, object]:
        data = command.model_dump(mode="python")
        data.pop("recorded_ns")
        data["sources"] = tuple(source.model_dump(mode="python") for source in _evidence(command))
        return data

    return stable(original) == stable(current)


def _assessment(
    proposal: ApprovalProposal, evidence: tuple[SourceReference, ...]
) -> ApprovalAssessment:
    binding = proposal.binding
    return ApprovalAssessment(
        record_id=binding.assessment_record_id,
        audit_sequence=binding.assessment_audit_sequence,
        payload_sha256=binding.assessment_payload_sha256,
        operation_id=binding.operation_id,
        version_id=binding.version_id,
        niche_id=binding.niche_id,
        target=Stage(binding.target),
        policy_ref=binding.policy_ref,
        evidence_references=evidence,
        expected_revision=binding.expected_revision,
        expected_niche_revision=binding.expected_niche_revision,
        display_sha256=proposal.displayed_sha256,
    )


class ApprovalOwnerSource:
    def __init__(
        self, approvals: PromotionApprovalRepository, proposals: ApprovalProposalSource
    ) -> None:
        if approvals.owner is not proposals.owner or approvals.clock is not proposals.clock:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_SHARED_CORE_OWNER_REQUIRED")
        self.approvals, self.proposals = approvals, proposals
        self.owner, self.clock = approvals.owner, approvals.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_ENDED")

    def _check(self, writer: WriterConnection, deadline_ns: int) -> None:
        writer.check_read_budget()
        self._deadline(deadline_ns)

    def _budget(self, writer: WriterConnection, deadline_ns: int) -> AbstractContextManager[None]:
        if writer._active_read_budget() is not None:  # noqa: SLF001 -- Retain the admitted original caller's physical lease.
            return writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
        return writer.read_budget(lambda: self._deadline(deadline_ns))

    def _publication(
        self,
        writer: WriterConnection,
        reference: SourceReference,
        operation_id: str,
        recorded_ns: int,
        deadline_ns: int,
    ) -> tuple[ApprovalArtifact, ApprovalReceipt, int] | None:
        saved = self.approvals.read_pending(
            writer, reference.audit_sequence, deadline_ns=deadline_ns
        )
        if saved is None:
            self._check(writer, deadline_ns)
            return None
        artifact, receipt = saved
        if (
            receipt.artifact_id != reference.artifact_id
            or receipt.audit_sequence != reference.audit_sequence
            or receipt.payload_sha256 != reference.payload_sha256
            or operation_id != approved_effect_operation_id(receipt)
        ):
            self._check(writer, deadline_ns)
            return None
        header = writer.query(
            "SELECT ts_utc_ns FROM audit_log WHERE seq=? AND database_name='core.db' "
            "AND action='PROMOTION_APPROVED_V1' AND actor='HUMAN' "
            "AND component='admin.promotion' AND input_ref=? AND decision='APPROVED' LIMIT 1",
            (receipt.audit_sequence, artifact.proposal.artifact_id),
        )
        if (
            len(header) != 1
            or type(header[0][0]) is not int
            or not 0 <= header[0][0] <= (1 << 63) - 1
        ):
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_PUBLICATION_HEADER_REQUIRED")
        if header[0][0] > recorded_ns:
            # The command's immutable historical cut cannot include a later
            # original publication. This is not a clock-health or TTL verdict.
            self._check(writer, deadline_ns)
            return None
        self._check(writer, deadline_ns)
        return artifact, receipt, header[0][0]

    def read_pending(
        self,
        writer: WriterConnection,
        request: PromotionCommand,
        *,
        operation_id: str,
        deadline_ns: int,
    ) -> HumanPromotionApproval | MissingOwner:
        """Actual original HUMAN source on the same caller FULL; no job or write."""
        self._check(writer, deadline_ns)
        self.approvals._owned(writer)  # noqa: SLF001 -- Reuse the original P16 native repository ownership check even for missing DATA.
        if not writer.transaction_active:
            raise ValueError("PROMOTION_APPROVAL_CALLER_FULL_REQUIRED")
        references = tuple(
            source for source in request.sources if source.kind is SourceKind.HUMAN_APPROVAL
        )
        if len(references) != 1:
            self._check(writer, deadline_ns)
            return MissingOwner(_MISSING)
        reference = references[0]
        with self._budget(writer, deadline_ns):
            saved = self._publication(
                writer, reference, operation_id, request.recorded_ns, deadline_ns
            )
            if saved is None:
                self._check(writer, deadline_ns)
                return MissingOwner(_MISSING)
            artifact, receipt, published_utc_ns = saved
            approved = artifact.proposal
            binding = approved.binding
            intent = ApprovalIntent(
                assessment_audit_sequence=binding.assessment_audit_sequence,
                assessment_payload_sha256=binding.assessment_payload_sha256,
                proposal_id=approved.artifact_id,
                displayed_sha256=approved.displayed_sha256,
            )
            current = self.proposals.pending(writer, intent, deadline_ns=deadline_ns)
            if current is None or current != approved:
                self._check(writer, deadline_ns)
                return MissingOwner(_MISSING)
            # Reuse the original native assessment decoder for its typed input,
            # rather than reconstructing source references from display JSON.
            original = self.proposals.promotions.approval_assessment_pending(
                writer,
                audit_sequence=binding.assessment_audit_sequence,
                payload_sha256=binding.assessment_payload_sha256,
                deadline_ns=deadline_ns,
            )
            if original is None or (
                not _same_command(original.request, request)
                or request.version_id != binding.version_id
                or request.niche_id != binding.niche_id
                or _target(request).value != binding.target
                or request.policy_ref != binding.policy_ref
                or original.result.operation_id != binding.operation_id
                or original.request.input_id != binding.evidence_input_id
                or original.request.digest() != binding.evidence_sha256
                or original.snapshot.revision != binding.expected_revision
                or original.snapshot.niche_revision != binding.expected_niche_revision
            ):
                self._check(writer, deadline_ns)
                return MissingOwner(_MISSING)
            approved_assessment = _assessment(approved, _evidence(original.request))
            current_assessment = _assessment(current, _evidence(request))
            if current_assessment != approved_assessment:
                self._check(writer, deadline_ns)
                return MissingOwner(_MISSING)
            projection = {
                "native_receipt": receipt.model_dump(mode="python"),
                "approved_proposal_id": approved.artifact_id,
                "current_proposal_id": current.artifact_id,
                "displayed_sha256": current.displayed_sha256,
                "original_binding": binding.model_dump(mode="python"),
                "effect_operation_id": operation_id,
                "effect_input_id": request.input_id,
                "effect_input_sha256": request.digest(),
                "accepted_utc_ns": artifact.admission.accepted_utc_ns,
                "published_utc_ns": published_utc_ns,
            }
            raw_projection = canonical_bytes(projection)
            observed_utc_ns = self.clock.now_utc_ns()
            self._check(writer, deadline_ns)
            return HumanPromotionApproval(
                receipt=CurrentOwnerReceipt(
                    source=CoreAuditOwnerSource(reference=reference),
                    rechecked_utc_ns=observed_utc_ns,
                    deadline_ns=deadline_ns,
                    freshness="CURRENT",
                    source_clock_ref=(
                        f"core.db:audit:{receipt.audit_sequence}:{receipt.payload_sha256}:"
                        f"admission.utc_ns:{artifact.admission.accepted_utc_ns}"
                    ),
                    original_projection_json=raw_projection.decode("ascii"),
                    original_projection_sha256=canonical_sha256(projection),
                ),
                current_assessment=current_assessment,
                approved_assessment=approved_assessment,
                outcome="APPROVED",
                native_receipt=receipt,
            )
