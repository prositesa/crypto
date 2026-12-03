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
from trader_domain.plan_eval import DecisionKind, PlanContext, TriggerEvent, TriggerTape, evaluate
from trader_domain.plan_records import ExecutionPlanRecord, ExecutionPlanStatus, PendingPlanFire

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.plan_eval import Decision
    from trader_domain.plan_intent import PlanIntentInputs, PlanIntentSeed


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanDispatchResult:
    intent_id: str
    submitted: bool
    code: str
    status: str


class PlanExecutor(Protocol):
    async def submit(self, pending: PendingPlanFire, *, deadline_ns: int) -> PlanDispatchResult: ...


class TriggerEngine:
    def __init__(
        self,
        *,
        book: PlanBook,
        executor: PlanExecutor,
        context: Callable[[ExecutionPlanRecord], PlanContext],
        inputs: Callable[[ExecutionPlanRecord, TriggerEvent], PlanIntentInputs] | None,
        current_utc_ns: Callable[[], int],
        fire_inputs: Callable[[ExecutionPlanRecord, TriggerEvent, Decision], PlanIntentSeed]
        | None = None,
    ) -> None:
        if inputs is None and fire_inputs is None:
            raise ValueError("the original event or FIRE economic producer is required")
        self._book, self._executor = book, executor
        self._context, self._inputs, self._now = context, inputs, current_utc_ns
        self._fire_inputs = fire_inputs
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

    async def _evaluated(
        self, current: ExecutionPlanRecord, event: TriggerEvent
    ) -> ExecutionPlanRecord | PendingPlanFire:
        context = self._context(current)
        fire_inputs = self._fire_inputs
        legacy_inputs = None
        if fire_inputs is None:
            if self._inputs is None:
                raise RuntimeError("the original event input producer is unavailable")
            legacy_inputs = self._inputs(current, event)
        evaluation = evaluate(
            current.request.admitted, current.evaluator_state, self._tape, event, context
        )
        if fire_inputs is None:
            if legacy_inputs is None:
                raise RuntimeError("the original event economic input is unavailable")
            prepared = await self._book.evaluated(current.plan_id, evaluation, inputs=legacy_inputs)
        else:
            fire = next(
                (
                    decision
                    for decision in evaluation.decisions
                    if decision.kind is DecisionKind.FIRE
                ),
                None,
            )
            if fire is None:
                prepared = await self._book.observed(
                    current.plan_id, evaluation, now_utc_ns=self._now()
                )
            else:
                # The same public evaluator alone decides FIRE. Capture the
                # actual immutable economics once, without requiring a BBO
                # for unrelated guard/clock/invalidation events.
                inputs = fire_inputs(current, event, fire)
                prepared = await self._book.evaluated(current.plan_id, evaluation, inputs=inputs)
        return prepared

    async def _process(
        self, event: TriggerEvent, deadline_ns: int
    ) -> tuple[PlanDispatchResult, ...]:
        self._tape.ingest(event)
        self._last = event
        results: list[PlanDispatchResult] = []
        for candidate in self._book.records():
            if (
                candidate.status is not ExecutionPlanStatus.ARMED
                or candidate.plan_id in self._book.pending_member_ids()
            ):
                continue
            current = await self._book.refresh(candidate.plan_id, now_utc_ns=self._now())
            if current.status is not ExecutionPlanStatus.ARMED:
                continue
            prepared = await self._evaluated(current, event)
            if not isinstance(prepared, PendingPlanFire):
                continue
            # Native PAPER carries this same immutable batch into original TX1.
            # No separate FIRE/OCO publication or second intake happens here.
            outcome = await self._executor.submit(prepared, deadline_ns=deadline_ns)
            if outcome.intent_id != prepared.intent.intent_id:
                raise ValueError("dispatch outcome belongs to another intent")
            results.append(outcome)
            if not outcome.submitted:
                await self._book.cancel_pending_fire(
                    prepared, reason=outcome.code, now_utc_ns=self._now()
                )
                continue
            if outcome.status == "UNKNOWN_OUTCOME":
                # Retain the batch/members/pins. Its genuine physical owner and
                # later Store readback resolve it; never resend on this answer.
                continue
            confirmed = await self._book.reconcile_fire(prepared)
            if confirmed is None and outcome.status in {"REFUSED", "NOT_SENT"}:
                await self._book.cancel_pending_fire(
                    prepared, reason=outcome.code, now_utc_ns=self._now()
                )
            if confirmed is not None:
                await self._book.complete(
                    prepared.plan_id, reason=outcome.code, now_utc_ns=self._now()
                )
        return tuple(results)

    async def close(self) -> None:
        self._closed = True
        pending = self._pending
        failure: BaseException | None = None
        try:
            if pending is not None:
                await asyncio.shield(pending)
        except BaseException as error:
            if pending is None or not pending.done():
                # An observer's cancellation is not physical completion. Keep
                # the actual delivery and its pins until its terminal result.
                raise
            failure = error
        finally:
            if pending is None or pending.done():
                self._pending = None
        try:
            await self._book.close()
        except BaseException as cleanup_error:
            if failure is not None:
                raise BaseExceptionGroup(
                    "plan delivery and cleanup failures", [failure, cleanup_error]
                ) from None
            raise
        if failure is not None:
            raise failure
