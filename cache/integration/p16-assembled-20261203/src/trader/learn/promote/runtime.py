"""Configure the original promotion components on one already-owned Core writer.

Construction performs no Store operation or admission. Native repository objects
retain their own public status/read/publish boundaries and caller deadlines.
Current Risk/authority/HUMAN pairing producers remain explicit owner ports.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from trader.learn.promote.approval_owner import ApprovalOwnerSource
from trader.learn.promote.approval_proposal import ApprovalProposalSource
from trader.learn.promote.catalogue_port import OriginalPromotionCatalogue
from trader.learn.promote.desk import CorePromotionDesk
from trader.learn.promote.desk_sources import UnwiredPromotionOwners
from trader.learn.promote.original_owners import OriginalPromotionOwners
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.promotion_approval import PromotionApprovalRepository

if TYPE_CHECKING:
    from trader.learn.promote.desk_sources import DeskOwnerFacts, PromotionOwnerPorts
    from trader.learn.promote.models import (
        PromotionCommand,
        PromotionSnapshot,
        SourceDocument,
    )
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


class _CurrentOwners:
    def __init__(self, original: PromotionOwnerPorts, approval: ApprovalOwnerSource) -> None:
        self.original, self.approval = original, approval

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
        facts = self.original.read(
            writer,
            snapshot,
            request,
            sources,
            operation_id=operation_id,
            deadline_ns=deadline_ns,
        )
        approval = self.approval.read_pending(
            writer, request, operation_id=operation_id, deadline_ns=deadline_ns
        )
        return replace(facts, approval=approval)


class PromotionRuntime:
    """Own the concrete Desk, derived proposals and original HUMAN DATA publisher.

    Status is read through desk.repository, proposals and approvals directly.
    The caller owns the supplied writer's open/close lifetime and all operations.
    """

    def __init__(
        self,
        owner: WriterThread,
        *,
        max_definition_bytes: int,
        max_audit_rows: int,
        max_origin_records: int,
        max_origin_bytes: int,
        remaining_original_current_ports: PromotionOwnerPorts | None = None,
    ) -> None:
        self.owner, self.clock = owner, owner.clock
        owners = OriginalPromotionOwners(
            owner,
            max_definition_bytes=max_definition_bytes,
            max_audit_rows=max_audit_rows,
            max_origin_records=max_origin_records,
            max_origin_bytes=max_origin_bytes,
        )
        promotions = PromotionRepository(owner, strategies=owners.strategies)
        self.catalogue = OriginalPromotionCatalogue(promotions)
        self.proposals = ApprovalProposalSource(promotions, owners.policies)
        self.approvals = PromotionApprovalRepository(owner, self.proposals)
        self.approval_owner = ApprovalOwnerSource(self.approvals, self.proposals)
        original = (
            UnwiredPromotionOwners()
            if remaining_original_current_ports is None
            else remaining_original_current_ports
        )
        owners.remaining = _CurrentOwners(original, self.approval_owner)
        self.desk = CorePromotionDesk(promotions, owners)
