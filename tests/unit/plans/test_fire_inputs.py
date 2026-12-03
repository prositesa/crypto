"""Original evaluator/seed routing; labelled unit ports are not native financial evidence."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.plans.test_plan_intent import NOW_NS
from tests.unit.plans.test_trigger import (
    DEADLINE_NS,
    EVENT_AT_MS,
    arm_trigger,
    healthy_events,
    trigger_case,
)
from trader.plans.trigger import TriggerEngine
from trader_domain.clock import NS_PER_MS
from trader_domain.plan_eval import LastTrade, TriggerTape, evaluate
from trader_domain.plan_intent import PLAN_ECONOMIC_FIELDS, PlanIntentSeed
from trader_domain.plan_records import ExecutionPlanStatus, PendingPlanFire

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.plans.test_trigger import TriggerCase
    from trader_domain.plan_eval import Decision, Evaluation, TriggerEvent
    from trader_domain.plan_records import ExecutionPlanRecord


def _seed(case: TriggerCase, event: LastTrade, *, entry_price: Decimal) -> PlanIntentSeed:
    original = case.inputs.template
    body = original.model_dump(mode="python")
    # These are consumed original fixture operands, not an expected-value oracle
    # or a new financial constructor. Only the supplied current quote differs.
    economics = {name: body[name] for name in PLAN_ECONOMIC_FIELDS if name in body}
    economics["entry_price"] = entry_price
    observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
    return PlanIntentSeed(
        book=original.book,
        instrument=original.instrument_key,
        authority_kind=case.request.plan.authority,
        economics=economics,
        now_utc_ns=observed * NS_PER_MS,
        fire_ref_price=event.price,
        adapt_set_id=case.inputs.adapt_set_id,
        authority_margin_ns=case.inputs.authority_margin_ns,
    )


def _evaluation(case: TriggerCase, above: LastTrade) -> Evaluation:
    tape = TriggerTape()
    for event in (
        *healthy_events(),
        LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999)),
        above,
    ):
        tape.ingest(event)
    current = case.book.get(case.request.admitted.plan_id)
    return evaluate(case.request.admitted, current.evaluator_state, tape, above, case.contexts[0])


def _lazy_engine(
    case: TriggerCase,
    factory: Callable[[ExecutionPlanRecord, TriggerEvent, Decision], PlanIntentSeed],
    *,
    now: Callable[[], int] = lambda: NOW_NS,
) -> None:
    # trigger_case's controller has never started work or acquired resources;
    # the existing labelled ports/Book now serve this one active controller.
    case.engine = TriggerEngine(
        book=case.book,
        executor=case.executor,
        context=lambda _record: case.contexts[0],
        inputs=None,
        fire_inputs=factory,
        current_utc_ns=now,
    )


def test_actual_fire_requires_economics_and_accepts_original_fresh_seed() -> None:
    async def scenario() -> None:
        case = trigger_case()
        try:
            await arm_trigger(case)
            below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
            above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
            assert await case.engine.process(below, deadline_ns=DEADLINE_NS) == ()
            result = _evaluation(case, above)
            assert result.outcome.value == "FIRE"
            with pytest.raises(ValueError, match="FIRE requires"):
                await case.book.observed(case.request.admitted.plan_id, result, now_utc_ns=NOW_NS)
            assert case.book.pending_fires() == ()
            pending = await case.book.evaluated(
                case.request.admitted.plan_id,
                result,
                inputs=_seed(case, above, entry_price=Decimal("1999.50")),
            )
            assert isinstance(pending, PendingPlanFire)
            assert pending.intent.entry_price == Decimal("1999.50")
            assert case.request.template.entry_price == Decimal(2000)
            assert pending.intent.time_in_force is not None
            assert pending.intent.time_in_force.value == "GTX"
            assert pending.intent.strategy_version_id == case.request.ids.strategy_version_id
            assert len(case.risk.calls) == 1
            assert not any(row.status is ExecutionPlanStatus.TRIGGERED for row in case.journal.rows)
            case.journal.commit_batch(pending)
            assert await case.book.reconcile_fire(pending) is not None
            await case.book.complete(pending.plan_id, reason="UNIT_RECORDED", now_utc_ns=NOW_NS)
        finally:
            await case.engine.close()

    asyncio.run(scenario())


def test_fresh_economics_are_captured_only_at_real_fire_and_never_repriced() -> None:
    async def scenario() -> None:
        case = trigger_case()
        captured: list[int] = []

        def factory(
            _record: ExecutionPlanRecord, event: TriggerEvent, decision: Decision
        ) -> PlanIntentSeed:
            assert isinstance(event, LastTrade)
            captured.append(decision.seq)
            return _seed(case, event, entry_price=Decimal("1999.50"))

        _lazy_engine(case, factory)
        try:
            await arm_trigger(case)
            below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
            above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
            assert await case.engine.process(below, deadline_ns=DEADLINE_NS) == ()
            assert captured == []
            (sent,) = await case.engine.process(above, deadline_ns=DEADLINE_NS)
            assert sent.submitted
            assert captured == [9]
            assert len(case.executor.calls) == 1
            pending, horizon = case.executor.calls[0]
            assert pending.intent.entry_price == Decimal("1999.50")
            assert horizon == DEADLINE_NS
            assert len(case.risk.calls) == 1
            assert await case.engine.process(above, deadline_ns=DEADLINE_NS) == ()
            assert (
                await case.engine.process(
                    LastTrade(10, EVENT_AT_MS + 3, EVENT_AT_MS + 3, "ETHUSDT", Decimal(2005)),
                    deadline_ns=DEADLINE_NS,
                )
                == ()
            )
            assert captured == [9]
            assert len(case.executor.calls) == 1
            assert pending.intent.entry_price == Decimal("1999.50")
        finally:
            await case.engine.close()

    asyncio.run(scenario())


def test_nonfire_and_real_expiry_do_not_need_any_economic_publication() -> None:
    async def scenario() -> None:
        case = trigger_case()
        current = [NOW_NS]

        def unavailable(
            _record: ExecutionPlanRecord, _event: TriggerEvent, _decision: Decision
        ) -> PlanIntentSeed:
            raise AssertionError("no economic publication exists for this non-FIRE event")

        _lazy_engine(case, unavailable, now=lambda: current[0])
        try:
            await arm_trigger(case)
            assert (
                await case.engine.process(
                    LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999)),
                    deadline_ns=DEADLINE_NS,
                )
                == ()
            )
            current[0] = case.request.plan.valid_until_ms * NS_PER_MS + 1
            assert (
                await case.engine.process(
                    LastTrade(
                        9,
                        current[0] // NS_PER_MS,
                        current[0] // NS_PER_MS,
                        "ETHUSDT",
                        Decimal(1999),
                    ),
                    deadline_ns=DEADLINE_NS,
                )
                == ()
            )
            assert (
                case.book.get(case.request.admitted.plan_id).status is ExecutionPlanStatus.EXPIRED
            )
            assert case.executor.calls == []
        finally:
            await case.engine.close()

    asyncio.run(scenario())
