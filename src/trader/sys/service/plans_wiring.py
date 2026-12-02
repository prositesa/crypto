"""Carry a typed P10 fire batch into the original NativePaperService TX1.

No alternate engine, entry intake, false binding flag or separate FIRE journal
lives here. Actual native service errors/UNKNOWN stay visible to the owner.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.plans.trigger import PlanDispatchResult
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.plan_records import PendingPlanFire
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer


class NativePaperPlanExecutor:
    def __init__(
        self,
        service: NativePaperService,
        *,
        current_utc_ns: Callable[[], int],
        monotonic_ns: Callable[[], int],
    ) -> None:
        self._service, self._now, self._mono = service, current_utc_ns, monotonic_ns

    async def submit(self, pending: PendingPlanFire, *, deadline_ns: int) -> PlanDispatchResult:
        intent = pending.intent
        if intent.book is not RiskBook.PAPER:
            raise ValueError("P10 conditional executor is PAPER only")
        if self._now() >= pending.primary.not_after_utc_ns or self._mono() >= deadline_ns:
            return PlanDispatchResult(
                intent_id=intent.intent_id, submitted=False, code="PLAN_EXPIRED", status="NOT_SENT"
            )
        report = await self._service.submit(
            intent, deadline_ns=deadline_ns, pending_plan_fire=pending
        )
        if report.intent_id != intent.intent_id:
            raise ValueError("the original PAPER report belongs to another intent")
        code = report.status.value if report.code is None else report.code.value
        return PlanDispatchResult(
            intent_id=report.intent_id, submitted=True, code=code, status=report.status.value
        )

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        preview = self._service.preview_inputs
        if preview is None:
            raise RuntimeError("the original PAPER preview inputs are not started")
        return await preview.risk.dry_run(intent)
