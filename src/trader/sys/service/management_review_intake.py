"""Normal known-entry Review2 intake on the SAME Core journal/manager.

Only actual owned facts/evidence can enter the atomic Writer callback. The
normal production producer is not implemented on this base; None stays HOLD.
Normalized advice never fabricates a Risk answer, original horizon or profile.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.plans.review import ReviewUnavailableError
from trader.positions.native_journal import ManagementJournalConflictError
from trader.sys.service.management_review_receipt import (
    IntakeDisposition,
    IntakeHold,
    ManagementReviewIntakePosition,
    ManagementReviewIntakeReceipt,
)
from trader.sys.service.management_runtime import _governing
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ManageAction, ReviewDirective
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.agent.brain.management import ManagementReviewDelivery
    from trader.positions.manager import ExecutionAvailability, ManagementRecord
    from trader.store.connection import WriterConnection
    from trader_domain.brain_management import ManagementScopeV1
    from trader_domain.manage_vocab import ManageFacts


def normal_review_directive(answer: ReviewV2Position) -> ReviewDirective:
    """Adapt actual normalized V2 advice to the shared L0 rule input, no V1 parser.

    The SAME manage_merge still enforces THESIS, MFE and stop/quantity policy.
    RE_STUDY is never collapsed to HOLD; SET_TRAIL remains code-only.
    """
    if type(answer) is not ReviewV2Position:
        raise TypeError("actual normalized review.v2 position required")
    actions = {
        ReviewV2Action.HOLD: None,
        ReviewV2Action.CLOSE: ManageAction.CLOSE,
        ReviewV2Action.REDUCE: ManageAction.REDUCE,
        ReviewV2Action.TIGHTEN_STOP: ManageAction.TIGHTEN_STOP,
    }
    if answer.action not in actions:
        raise ReviewUnavailableError("actual study producer or code-only trail path required")
    return ReviewDirective(
        action=actions[answer.action],
        category=answer.reason,
        state_ver=answer.state_ver,
        stop=answer.stop_price,
        reduce_fraction=answer.reduce_fraction,
    )


def require_normal_review_governing(
    original: ManagementRecord, current: ManagementRecord, *, state_ver: int
) -> None:
    """Compare actual resolved Core origins inside the original Writer callback.

    The native caller must resolve the supplied references in actual AuditLog
    history first. A price/time/extreme alone is not governing-version drift.
    This pure check is not evidence resolution or financial send authority.
    """
    if (
        original.trade != current.trade
        or current.trade.entry.book is not RiskBook.PAPER
        or original.state.state_ver != state_ver
        or current.state.state_ver != state_ver
        or _governing(original) != _governing(current)
    ):
        raise ManagementJournalConflictError("NORMAL_REVIEW_GOVERNING_STATE_CHANGED")


@dataclass(frozen=True, slots=True)
class NormalManagementFacts:
    """One owned capture, never a request/scope DTO or freshness boolean.

    Each Core reference must resolve to an actual audited original record. The
    original source additionally resolves its opaque scope evidence INSIDE the
    Core transaction, without filesystem, market, Paper or provider I/O.
    """

    exchange_now_ns: int
    positions: tuple[tuple[str, str, ManageFacts, ExecutionAvailability], ...]


class OwnedNormalManagementFacts(Protocol):
    async def capture(self, delivery: ManagementReviewDelivery) -> NormalManagementFacts | None:
        """Capture actual current facts outside TX; join/reap owned I/O before return/raise."""
        ...

    def require_evidence(
        self,
        writer: WriterConnection,
        scope: ManagementScopeV1,
        capture: NormalManagementFacts,
        records: tuple[ManagementRecord, ...],
    ) -> None:
        """Resolve actual producer/evidence/source ownership on original DB only.

        This is an owner implementation seam, not a boolean supplied by advice.
        A production implementation is currently missing and must not be replaced
        with a no-op, queue id, timestamp comparison or fabricated source root.
        """
        ...


def held_review_receipt(
    delivery: ManagementReviewDelivery, reason: IntakeHold
) -> ManagementReviewIntakeReceipt:
    """Explicit durable-intake HOLD DATA; no management/effect refs are invented."""
    if reason is IntakeHold.NONE:
        raise ValueError("an actual HOLD reason is required")
    return ManagementReviewIntakeReceipt(
        delivery_ref=delivery.delivery_ref,
        request_id=delivery.request_id,
        request_record_hash=delivery.request_record_hash,
        dispatch_record_hash=delivery.dispatch_record_hash,
        invocation_record_hash=delivery.invocation_record_hash,
        result_record_hash=delivery.result_record_hash,
        scope=delivery.scope,
        operation_horizon=delivery.operation_horizon,
        positions=tuple(
            ManagementReviewIntakePosition(
                trade_ref=row.trade_ref,
                state_ver=row.state_ver,
                disposition=IntakeDisposition.HELD,
                hold=reason,
                before_record_ref=None,
                after_record_ref=None,
                pending_ids=(),
            )
            for row in delivery.scope.positions
        ),
    )
