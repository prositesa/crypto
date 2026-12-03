"""Closed approval DATA on the original Core FULL writer and original assessment.

Only the live native issuer supplies AdmittedPromotionRequest. A browser record,
UID, actor string, boolean or serialized admission is not this entry point. The
proposal reader must recover the exact original assessment/current revisions;
missing original state is HOLD, and this writer creates no trading authority.
Each actual paired confirmation is a distinct audited HUMAN act. Its native
issuer is one-use; the original promotion operation, rather than this DATA
artifact, owns at-most-once stage effects. No global audit scan/index is needed.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.promotion_approval import (
    AdmittedPromotionRequest,
    ApprovalArtifact,
    ApprovalIntent,
    ApprovalProposal,
    ApprovalReceipt,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

_ACTION = "PROMOTION_APPROVED_V1"
_COMPONENT = "admin.promotion"


class ApprovalSourceChangedError(ValueError):
    def __init__(self) -> None:
        super().__init__("PROMOTION_ORIGINAL_APPROVAL_SOURCE_CHANGED")


class ApprovalProposalSource(Protocol):
    @property
    def owner(self) -> WriterThread: ...

    def pending(
        self, writer: WriterConnection, intent: ApprovalIntent, *, deadline_ns: int
    ) -> ApprovalProposal | None:
        """Original assessment and current exact version/niche state in caller FULL.

        It must use the original owner decoder, not a request-supplied display or
        criterion set. No second writer, job, transaction or network call opens.
        A proposal is a derived read view; GET never has to create an audit row.
        """
        ...


class PromotionApprovalRepository:
    def __init__(self, owner: WriterThread, proposals: ApprovalProposalSource) -> None:
        if owner.schema.database_name != "core.db" or proposals.owner is not owner:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_CORE_OWNER_REQUIRED")
        self.owner, self.clock, self.proposals = owner, owner.clock, proposals

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_REQUIRED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("PROMOTION_APPROVAL_ORIGINAL_DEADLINE_ENDED")

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer):
            raise ValueError("PROMOTION_APPROVAL_WRITER_NOT_OWNED")
        require_full(writer)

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

    def _read(
        self, writer: WriterConnection, sequence: int, deadline_ns: int
    ) -> tuple[ApprovalArtifact, ApprovalReceipt] | None:
        self._deadline(deadline_ns)
        rows = writer.query(
            "SELECT action,actor,component,payload_hash,"
            "CASE WHEN typeof(payload_json)='text' "
            "AND length(CAST(payload_json AS BLOB)) BETWEEN 1 AND ? THEN 1 ELSE 0 END "
            "FROM audit_log WHERE seq=? LIMIT 1",
            (MAX_FRAME_BYTES, sequence),
        )
        if not rows:
            return None
        action, actor, component, payload_hash, bounded = rows[0]
        if action != _ACTION:
            return None
        if (actor, component, bounded) != ("HUMAN", _COMPONENT, 1):
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_RECORD_REFUSED")
        audit = AuditLog(writer, self.clock, abort_check=lambda: self._deadline(deadline_ns))
        audit.verify_new()
        payload = audit.payload(sequence)
        artifact = ApprovalArtifact.model_validate(payload, strict=True)
        original_bytes = canonical_bytes(payload)
        if (
            canonical_sha256(payload) != payload_hash
            or artifact.canonical_bytes() != original_bytes
        ):
            raise AuditIntegrityError("PROMOTION_APPROVAL_ORIGINAL_PAYLOAD_MISMATCH")
        self._deadline(deadline_ns)
        return artifact, ApprovalReceipt(
            artifact_id=artifact.artifact_id,
            audit_sequence=sequence,
            payload_sha256=canonical_sha256(payload),
        )

    def read_pending(
        self, writer: WriterConnection, sequence: int, *, deadline_ns: int
    ) -> tuple[ApprovalArtifact, ApprovalReceipt] | None:
        """Original native approval DATA on caller FULL; no job, transaction or write."""
        self._deadline(deadline_ns)
        self._owned(writer)
        if not writer.transaction_active:
            raise ValueError("PROMOTION_APPROVAL_CALLER_FULL_REQUIRED")
        if type(sequence) is not int or not 1 <= sequence <= (1 << 63) - 1:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_SEQUENCE_REQUIRED")
        budget = (
            writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
            if writer._active_read_budget() is not None  # noqa: SLF001 -- Keep the original caller's physical lease/admission.
            else writer.read_budget(lambda: self._deadline(deadline_ns))
        )
        with budget:
            writer.check_read_budget()
            result = self._read(writer, sequence, deadline_ns)
            writer.check_read_budget()
            self._deadline(deadline_ns)
            return result

    async def read_at(
        self, sequence: int, *, deadline_ns: int
    ) -> tuple[ApprovalArtifact, ApprovalReceipt] | None:
        """Original historical DATA only; private HTTP reads keep their own admission."""
        if type(sequence) is not int or sequence < 1:
            raise ValueError("PROMOTION_APPROVAL_ORIGINAL_SEQUENCE_REQUIRED")

        def operation(writer: WriterConnection) -> tuple[ApprovalArtifact, ApprovalReceipt] | None:
            self._deadline(deadline_ns)
            self._owned(writer)
            with writer.transaction(), writer.read_budget(lambda: self._deadline(deadline_ns)):
                return self._read(writer, sequence, deadline_ns)

        return await self._run(operation)

    async def publish(self, source: AdmittedPromotionRequest) -> ApprovalReceipt | None:
        """Consume the live original issuer; append before returning the durable ACK."""
        source.recheck()
        intent, deadline_ns = source.intent, source.deadline_ns

        def check() -> None:
            source.recheck()
            self._deadline(deadline_ns)

        def operation(writer: WriterConnection) -> ApprovalReceipt | None:
            check()
            self._owned(writer)
            with writer.transaction():
                with writer.read_budget(check):
                    proposal = self.proposals.pending(writer, intent, deadline_ns=deadline_ns)
                    check()
                    if proposal is None:
                        return None
                    binding = proposal.binding
                    if (
                        binding.assessment_audit_sequence != intent.assessment_audit_sequence
                        or binding.assessment_payload_sha256 != intent.assessment_payload_sha256
                        or proposal.artifact_id != intent.proposal_id
                        or proposal.displayed_sha256 != intent.displayed_sha256
                    ):
                        raise ApprovalSourceChangedError
                # The caller's native source is checked at the original FULL's
                # actual effect point. No read lease is retained across writes.
                check()
                admission = source.observed()
                if admission.intent_sha256 != intent.body_sha256:
                    raise ApprovalSourceChangedError
                content = {
                    "proposal": proposal.model_dump(mode="python"),
                    "admission": admission.model_dump(mode="python"),
                }
                artifact = ApprovalArtifact(
                    action="PROMOTION_APPROVED_V1",
                    artifact_id=canonical_sha256(content),
                    proposal=proposal,
                    admission=admission,
                )
                payload = artifact.model_dump(mode="python")
                artifact.canonical_bytes()
                audit = AuditLog(writer, self.clock, abort_check=check)
                audit.verify_new()
                head = audit.append_pending(
                    _ACTION,
                    payload,
                    AuditContext("HUMAN", _COMPONENT),
                    input_ref=proposal.artifact_id,
                    decision="APPROVED",
                )
                check()
                return ApprovalReceipt(
                    artifact_id=artifact.artifact_id,
                    audit_sequence=head.sequence,
                    payload_sha256=canonical_sha256(payload),
                )

        return await self._run(operation)
