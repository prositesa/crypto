"""One E18 router over the existing book owner, never a second execution engine."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.execution.engine import ExecStatus, ExecutionReport
from trader.sys.service.paper_execution import NativePaperExecutionUnavailable
from trader.sys.service.paper_service import NativePaperServiceUnavailableError
from trader.sys.service.runtime_inputs import (
    RuntimeInputsPendingError,
    RuntimeInputsUnavailableError,
)
from trader.sys.service.tool_simulation import (
    SimulationProtectionHeldError,
    SimulationRequestRefusedError,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.tool_wire import (
    MAX_TOOL_FEE_ASSETS,
    ToolErrorCode,
    ToolExecStatus,
    ToolExecution,
    ToolExecutionSummary,
    ToolExecutionV2,
    ToolFee,
    ToolReply,
    ToolReplyV2,
    ToolRequest,
    ToolResponse,
    ToolRisk,
)

if TYPE_CHECKING:
    from decimal import Decimal
    from typing import Literal

    from trader.execution.summary import ExecutionSummary
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.clock import Clock
    from trader_domain.risk_verdict import RiskVerdict


def _amount(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _summary_of(summary: ExecutionSummary | None) -> ToolExecutionSummary | None:
    if summary is None:
        return None
    omitted = max(0, len(summary.fees) - MAX_TOOL_FEE_ASSETS)
    reasons = summary.incomplete_reasons
    if omitted:
        reasons = (*reasons, "FEE_DETAILS_TRUNCATED")
    return ToolExecutionSummary(
        book=summary.book,
        venue_id=summary.key.venue,
        segment=summary.key.segment,
        symbol=summary.key.symbol,
        quantity_unit=summary.quantity_unit,
        requested_quantity=_amount(summary.requested_quantity),
        confirmed_filled_quantity=_amount(summary.confirmed_filled_quantity),
        remaining_quantity=_amount(summary.remaining_quantity),
        completion_fraction=_amount(summary.completion_fraction),
        weighted_average_price=_amount(summary.weighted_average_price),
        fees=tuple(
            ToolFee(asset=fee.asset, amount=str(fee.amount))
            for fee in summary.fees[:MAX_TOOL_FEE_ASSETS]
        ),
        fees_complete=summary.fees_complete and not omitted,
        fee_convention=summary.fee_convention,
        omitted_fee_assets=omitted,
        child_count=len(summary.children),
        incomplete_reasons=reasons,
        audit_sequence=summary.audit_sequence,
        read_error_type=summary.read_error_type,
    )


@dataclass(frozen=True, slots=True)
class ToolSubmission:
    verdict: RiskVerdict | None
    report: ExecutionReport


class ToolQuota:
    """One monotonic service window; a new connection/intent cannot reset it."""

    def __init__(self, clock: Clock, maximum: int) -> None:
        if type(maximum) is not int or maximum <= 0:
            raise ValueError("positive configured intake quota required")
        self._clock, self._maximum = clock, maximum
        self._times: deque[int] = deque()
        self._last = -1

    def take(self) -> bool:
        now = self._clock.monotonic_ns()
        if now < self._last:
            raise ValueError("monotonic intake clock reversed")
        self._last = now
        while self._times and self._times[0] <= now - 60_000_000_000:
            self._times.popleft()
        if len(self._times) >= self._maximum:
            return False
        self._times.append(now)
        return True


def reply_of(
    request_id: str, result: ToolSubmission, *, version: Literal[1, 2] = 1
) -> ToolResponse:
    verdict, report = result.verdict, result.report
    reply = ToolReply(
        request_id=request_id,
        error=None,
        risk=None
        if verdict is None
        else ToolRisk(
            decision=verdict.decision,
            reason_codes=verdict.reason_codes,
            verdict_hash=verdict.verdict_hash,
        ),
        execution=ToolExecution(
            intent_id=report.intent_id,
            status=ToolExecStatus(report.status.value),
            client_id=report.client_id,
            order_state=report.order_state,
            code=report.code,
        ),
    )
    if version == 1:
        return reply
    return ToolReplyV2(
        request_id=reply.request_id,
        error=reply.error,
        risk=reply.risk,
        execution=ToolExecutionV2(
            intent_id=report.intent_id,
            status=ToolExecStatus(report.status.value),
            client_id=report.client_id,
            order_state=report.order_state,
            code=report.code,
            summary=_summary_of(report.summary),
        ),
    )


class ToolIntake:
    def __init__(
        self,
        bootstrap: ProductionExecutionBootstrap,
        clock: Clock,
        *,
        maximum_per_minute: int,
        report_wait_ms: int,
    ) -> None:
        if type(report_wait_ms) is not int or report_wait_ms <= 0:
            raise ValueError("configured report wait required")
        self._bootstrap, self._clock = bootstrap, clock
        self._quota = ToolQuota(clock, maximum_per_minute)
        self._wait_ns = report_wait_ms * 1_000_000
        self._closed = False

    def close(self) -> None:
        self._closed = True

    async def handle(self, request: ToolRequest) -> ToolResponse:  # noqa: PLR0911 -- Keep closed LIVE/origin/action/quota/unavailable refusals before dispatch.
        intent = request.intent
        if intent.book is RiskBook.LIVE:
            return reply_of(
                request.request_id,
                ToolSubmission(
                    None,
                    ExecutionReport(
                        intent.intent_id, ExecStatus.REFUSED, code=RiskCode.LIVE_NOT_AUTHORIZED
                    ),
                ),
                version=request.version,
            )
        if intent.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.BOOK_REFUSED,
                risk=None,
                execution=None,
            )
        if intent.origin is not IntentOrigin.AI:
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.ORIGIN_REQUIRED,
                risk=None,
                execution=None,
            )
        if self._closed:
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.UNAVAILABLE,
                risk=None,
                execution=None,
            )
        if not self._quota.take():
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.RATE_LIMITED,
                risk=None,
                execution=None,
            )
        deadline = self._clock.monotonic_ns() + self._wait_ns
        try:
            result = await self._bootstrap.submit_tool(intent, deadline_ns=deadline)
        except SimulationRequestRefusedError:
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.ACTION_REFUSED,
                risk=None,
                execution=None,
            )
        except (
            RuntimeInputsPendingError,
            RuntimeInputsUnavailableError,
            NativePaperExecutionUnavailable,
            NativePaperServiceUnavailableError,
            SimulationProtectionHeldError,
            TimeoutError,
        ):
            return ToolReply(
                request_id=request.request_id,
                error=ToolErrorCode.UNAVAILABLE,
                risk=None,
                execution=None,
            )
        return reply_of(request.request_id, result, version=request.version)
