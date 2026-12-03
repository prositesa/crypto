"""Concrete P16 monitor owner; the original publisher remains a separate operation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.learn.promote.desk_sources import MissingOwner
from trader.store.promotion_policy_records import PolicyMember

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_monitor_policy import LearnMonitorPolicyRepository
    from trader.store.repos.promotion import PromotionMonitorEnrollment
    from trader_domain.learn_monitor_policy import MonitorPolicyPacket
    from trader_domain.promotion_models import PromotionSnapshot


class NativeMonitorPolicyOwner:
    def __init__(self, repository: LearnMonitorPolicyRepository) -> None:
        self.repository = repository

    def read_pending(
        self,
        writer: WriterConnection,
        enrollment: PromotionMonitorEnrollment,
        snapshot: PromotionSnapshot,
        *,
        deadline_ns: int,
    ) -> MonitorPolicyPacket | MissingOwner:
        member = PolicyMember(
            version_id=enrollment.request.version_id, niche_id=enrollment.request.niche_id
        )
        state = snapshot.state
        if state is None or (state.version_id, state.niche_id) != (
            member.version_id,
            member.niche_id,
        ):
            return MissingOwner("MONITOR_POLICY_ORIGINAL_MEMBER")
        stored = self.repository.current_pending(writer, member=member, deadline_ns=deadline_ns)
        if stored is None:
            return MissingOwner("MONITOR_POLICY_CURRENT_PUBLICATION")
        return stored.publication.packet
