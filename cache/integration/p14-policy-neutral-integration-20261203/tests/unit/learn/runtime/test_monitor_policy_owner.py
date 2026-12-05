"""The concrete monitor policy owner reads actual Core publications.

P16's original bootstrap supplies its real registered cohort and PROMOTE audit;
component configuration fixtures remain DATA and authenticate no HUMAN. No test
substitutes a policy-owner callback, stage effect or successful financial ACK.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.test_monitor_registration import promoted
from tests.unit.promo.test_original_owners import runtime
from tests.unit.promo.test_promotion_policy import _config, _counts, _deadline
from tests.unit.store.test_learn_monitor_policy import repository
from trader.learn.gate.monitor_policy import NativeMonitorPolicyOwner
from trader.learn.promote.desk_sources import MissingOwner
from trader.learn.promote.models import PromotionSnapshot
from trader.learn.promote.policy_source import PolicyMember

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.learn_monitor_policy import MonitorPolicyPacket

__all__ = ["runtime"]


def test_original_promote_requires_real_packet_then_joins_fresh_current_policy(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        original, promoted_result, promotion = await promoted(runtime)
        enrollment = await promotion.enrollment(
            promoted_result.operation_id, deadline_ns=_deadline(runtime)
        )
        assert enrollment is not None
        member = PolicyMember(
            version_id=original.request.version_id, niche_id=original.request.niche_id
        )
        native = repository(runtime)
        owner = NativeMonitorPolicyOwner(native)

        def read(writer: WriterConnection) -> MonitorPolicyPacket | MissingOwner:
            with writer.transaction():
                return owner.read_pending(
                    writer, enrollment, enrollment.current, deadline_ns=_deadline(runtime)
                )

        before = _counts(runtime)
        assert isinstance(
            runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), MissingOwner
        )
        assert _counts(runtime) == before
        published = await native.publish(
            request_ref="source:monitor-owner:original",
            promotion_reference=original.policy.reference,
            member=member,
            deadline_ns=_deadline(runtime),
        )
        before = _counts(runtime)
        assert (
            runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            == published.publication.packet
        )
        assert _counts(runtime) == before
        _config(runtime, "learn.rb.cost_ratio", '"1.6"')
        assert isinstance(
            runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), MissingOwner
        )
        fresh = await native.publish(
            request_ref="source:monitor-owner:fresh",
            promotion_reference=original.policy.reference,
            member=member,
            deadline_ns=_deadline(runtime),
        )
        assert fresh.publication.packet.rollback.cost_ratio_max == Decimal("1.6")
        assert published.publication.packet.rollback.cost_ratio_max == Decimal("1.5")
        assert (
            runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            == fresh.publication.packet
        )
        # Historical enrollment/promotion policy stays original; fresh monitor
        # criteria do not overwrite its stored registered source or revisions.
        assert enrollment.result == promoted_result
        assert enrollment.request.policy_ref == original.request.policy_ref

    asyncio.run(case())


def test_missing_or_foreign_current_state_is_not_a_policy_owner_grant(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        original, result, promotion = await promoted(runtime)
        enrollment = await promotion.enrollment(result.operation_id, deadline_ns=_deadline(runtime))
        assert enrollment is not None
        native = repository(runtime)
        owner = NativeMonitorPolicyOwner(native)
        state = enrollment.current.state
        assert state is not None
        foreign = enrollment.current.model_copy(
            update={"state": state.model_copy(update={"version_id": "strategy@v1.0#01234567"})}
        )
        missing = PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)

        def read(
            writer: WriterConnection, snapshot: PromotionSnapshot
        ) -> MonitorPolicyPacket | MissingOwner:
            with writer.transaction():
                return owner.read_pending(
                    writer, enrollment, snapshot, deadline_ns=_deadline(runtime)
                )

        assert isinstance(
            runtime.core_writer.call(
                lambda writer: read(writer, foreign), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ),
            MissingOwner,
        )
        assert isinstance(
            runtime.core_writer.call(
                lambda writer: read(writer, missing), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ),
            MissingOwner,
        )
        assert original.request.version_id == result.decision.state.version_id

    asyncio.run(case())
