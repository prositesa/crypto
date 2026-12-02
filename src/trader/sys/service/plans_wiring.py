"""P10 conditional PAPER adapter into the existing NativePaperService.

This is an actual consumer adapter, not an installed app lifetime. Original
attested ARMING publication, owned Store integration and joint TX1 plan expiry
remain owner-return obligations. Missing TX1 binding refuses before submit.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from trader.plans.trigger import PlanDispatchResult
from trader_domain.plan_records import ExecutionPlanRecord, ExecutionPlanStatus
from trader_domain.risk_intent import RiskBook, TradeIntent

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.risk_ports import GateAnswer


class Tx1PlanBinding(Protocol):
    """Owned consumer binding, not a Boolean claiming that TX1 is healthy.

    The implementation must bind the original not_after/factor/fire record into
    P5's actual admission/TX1. It returns a TradeIntent understood by that exact
    consumer, or refuses. P10 supplies no pretend implementation/default pass.
    """

    def bind(self, record: ExecutionPlanRecord) -> TradeIntent: ...


class NativePaperPlanExecutor:
    def __init__(
        self,
        service: NativePaperService,
        *,
        tx1: Tx1PlanBinding | None,
        current_utc_ns: Callable[[], int],
        monotonic_ns: Callable[[], int],
    ) -> None:
        self._service, self._tx1 = service, tx1
        self._now, self._mono = current_utc_ns, monotonic_ns

    async def submit(self, record: ExecutionPlanRecord, *, deadline_ns: int) -> PlanDispatchResult:
        intent = record.intent
        if record.status is not ExecutionPlanStatus.TRIGGERED or intent is None:
            raise ValueError("only the retained original FIRE may reach PAPER submit")
        if intent.book is not RiskBook.PAPER:
            raise ValueError("P10 conditional executor is PAPER only")
        if self._now() >= record.not_after_utc_ns or self._mono() >= deadline_ns:
            return PlanDispatchResult(
                intent_id=intent.intent_id, submitted=False, code="PLAN_EXPIRED"
            )
        tx1 = self._tx1
        if tx1 is None:
            return PlanDispatchResult(
                intent_id=intent.intent_id, submitted=False, code="TX1_PLAN_BINDING_UNAVAILABLE"
            )
        bound = tx1.bind(record)
        if bound != intent:
            raise ValueError(
                "TX1 binding must preserve the original intent/authority identity and facts"
            )
        # The builder already binds every OP2 fact. TX1 binds the actual journal
        # operation, never rewrites the immutable financial request or deadline.
        if self._now() >= record.not_after_utc_ns or self._mono() >= deadline_ns:
            return PlanDispatchResult(
                intent_id=intent.intent_id, submitted=False, code="PLAN_EXPIRED"
            )
        report = await self._service.submit(bound, deadline_ns=deadline_ns)
        code = report.status.value if report.code is None else report.code.value
        return PlanDispatchResult(intent_id=report.intent_id, submitted=True, code=code)

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        preview = self._service.preview_inputs
        if preview is None:
            raise RuntimeError("the original PAPER preview inputs are not started")
        return await preview.risk.dry_run(intent)
