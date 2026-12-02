"""One evaluator-driven PAPER fire path; the existing P5 service owns intake/OMS.

Typed input producers remain the service owner's responsibility. There is no
replacement feed, timer or private queue. Overlapping deliveries are refused so
the producer can preserve/report its actual continuity rather than silently drop.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.plans.book import PlanBook, PlanBusyError
from trader_domain.plan_eval import PlanContext, TriggerEvent, TriggerTape, evaluate
from trader_domain.plan_records import ExecutionPlanRecord, ExecutionPlanStatus

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.plan_intent import PlanIntentInputs


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanDispatchResult:
    intent_id: str
    submitted: bool
    code: str


class PlanExecutor(Protocol):
    async def submit(
        self, record: ExecutionPlanRecord, *, deadline_ns: int
    ) -> PlanDispatchResult: ...


class TriggerEngine:
    def __init__(
        self,
        *,
        book: PlanBook,
        executor: PlanExecutor,
        context: Callable[[ExecutionPlanRecord], PlanContext],
        inputs: Callable[[ExecutionPlanRecord, TriggerEvent], PlanIntentInputs],
        current_utc_ns: Callable[[], int],
    ) -> None:
        self._book, self._executor = book, executor
        self._context, self._inputs, self._now = context, inputs, current_utc_ns
        self._tape = TriggerTape()
        self._last: TriggerEvent | None = None
        self._pending: asyncio.Task[tuple[PlanDispatchResult, ...]] | None = None
        self._closed = False

    async def process(
        self, event: TriggerEvent, *, deadline_ns: int
    ) -> tuple[PlanDispatchResult, ...]:
        if self._closed:
            raise RuntimeError("trigger engine is closed")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("the existing monotonic handoff deadline is required")
        pending = self._pending
        if pending is not None:
            if not pending.done():
                raise PlanBusyError("prior delivery still owns its actual fire work")
            pending.result()
            self._pending = None
        if self._last is not None and event.seq <= self._last.seq:
            if event == self._last:
                return ()
            raise ValueError("delivery sequence is conflicting or out of order")
        task = asyncio.create_task(self._process(event, deadline_ns))
        self._pending = task
        task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        result = await asyncio.shield(task)
        if self._pending is task:
            self._pending = None
        return result

    async def _process(
        self, event: TriggerEvent, deadline_ns: int
    ) -> tuple[PlanDispatchResult, ...]:
        self._tape.ingest(event)
        self._last = event
        results: list[PlanDispatchResult] = []
        for candidate in self._book.records():
            if candidate.status is not ExecutionPlanStatus.ARMED:
                continue
            current = await self._book.refresh(candidate.plan_id, now_utc_ns=self._now())
            if current.status is not ExecutionPlanStatus.ARMED:
                continue
            context = self._context(current)
            inputs = self._inputs(current, event)
            evaluation = evaluate(
                current.request.admitted, current.evaluator_state, self._tape, event, context
            )
            record = await self._book.evaluated(current.plan_id, evaluation, inputs=inputs)
            if record.status is not ExecutionPlanStatus.TRIGGERED:
                continue
            # This call is the single P10 entry effect. The service already calls
            # Intake then ExecEngine; do not pre-evaluate/reserve here again.
            outcome = await self._executor.submit(record, deadline_ns=deadline_ns)
            if record.intent is None or outcome.intent_id != record.intent.intent_id:
                raise ValueError("dispatch outcome belongs to another intent")
            results.append(outcome)
            await self._book.complete(record.plan_id, reason=outcome.code, now_utc_ns=self._now())
        return tuple(results)

    async def close(self) -> None:
        self._closed = True
        pending = self._pending
        try:
            if pending is not None:
                await asyncio.shield(pending)
        finally:
            if pending is None or pending.done():
                self._pending = None
        await self._book.close()
