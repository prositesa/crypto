"""Real evaluator events through the book; journal/risk/executor are unit doubles.

These tests prove P10 dispatch routing and refusal, never native PAPER acceptance.
"""

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.plans.test_book import (
    AuthorityReader,
    PreviewRisk,
    RecordingJournal,
    ResourceReader,
    book_case,
)
from tests.unit.plans.test_plan_intent import NOW_NS, intent_case
from trader.plans.book import PlanBook, PlanBusyError
from trader.plans.trigger import PlanDispatchResult, TriggerEngine
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    GuardName,
    GuardUpdate,
    LastTrade,
    PlanContext,
    StateUpdate,
    StreamGap,
    TriggerEvent,
)
from trader_domain.plan_intent import PlanIntentInputs
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
    PendingPlanFire,
)
from trader_domain.plan_vocab import BarFrame, PlanOrigin, PredicateKind, PriceSource

EVENT_AT_MS = NOW_NS // 1_000_000
DEADLINE_NS = 90_000_000_000


class RecordingExecutor:
    """A labelled unit boundary; no Intake, reservation, OMS or PaperVenue."""

    def __init__(self, journal: RecordingJournal) -> None:
        self.journal = journal
        self.calls: list[tuple[PendingPlanFire, int]] = []
        self.status = "RECORDED"
        self.commit = True

    async def submit(self, pending: PendingPlanFire, *, deadline_ns: int) -> PlanDispatchResult:
        # Nothing separately journalled FIRE/OCO before this original consumer.
        assert not any(r == t.record for r in self.journal.rows for t in pending.transitions)
        self.calls.append((pending, deadline_ns))
        if self.commit:
            self.journal.commit_batch(pending)
        return PlanDispatchResult(
            intent_id=pending.intent.intent_id, submitted=True, code=self.status, status=self.status
        )


@dataclass
class TriggerCase:
    engine: TriggerEngine
    book: PlanBook
    journal: RecordingJournal
    authorities: AuthorityReader
    resources: ResourceReader
    risk: PreviewRisk
    executor: RecordingExecutor
    request: ExecutionPlanRequest
    inputs: PlanIntentInputs
    contexts: list[PlanContext]


def trigger_case() -> TriggerCase:
    """BRAIN_PLAN avoids manufacturing an evaluator's independent arming source."""
    book, journal, authorities, resources, risk, _rule_inputs = book_case()
    plan, authority, inputs, ids = intent_case(origin=PlanOrigin.BRAIN_PLAN)
    authorities.value = authority
    request = ExecutionPlanRequest(
        plan=plan.spec,
        template=inputs.template,
        ids=ids,
        family="CRYPTO",
        cluster="L1",
        adapt_set_id="ads_01JC0000000000000000000000",
    )
    contexts = [
        PlanContext(
            cell=AdaptCell(CellState.ON, "ads_01JC0000000000000000000000"),
            cost=CostFacts(Decimal("0.02"), Decimal("0.001"), Decimal("0.05")),
            coverage=CoverageFacts((), frozenset({"lin_test"}), "CRYPTO", "L1"),
        )
    ]
    executor = RecordingExecutor(journal)

    def event_inputs(_record: ExecutionPlanRecord, event: TriggerEvent) -> PlanIntentInputs:
        observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
        return PlanIntentInputs(
            template=inputs.template,
            now_utc_ns=observed * 1_000_000,
            fire_ref_price=Decimal(2000),
            adapt_set_id="ads_01JC0000000000000000000000",
            authority_margin_ns=inputs.authority_margin_ns,
        )

    engine = TriggerEngine(
        book=book,
        executor=executor,
        context=lambda _record: contexts[0],
        inputs=event_inputs,
        current_utc_ns=lambda: NOW_NS,
    )
    return TriggerCase(
        engine, book, journal, authorities, resources, risk, executor, request, inputs, contexts
    )


def healthy_events() -> tuple[TriggerEvent, ...]:
    """Actual guard/state event DTOs, with explicit original timestamps."""
    rows: list[TriggerEvent] = [
        GuardUpdate(1, EVENT_AT_MS, EVENT_AT_MS, "GLOBAL", GuardName.DATA_OK, holds=True),
        StateUpdate(
            2, EVENT_AT_MS, EVENT_AT_MS, "GLOBAL", PredicateKind.BTC_SHOCK, BarFrame.NONE, "NORMAL"
        ),
    ]
    for guard in (
        GuardName.DATA_OK,
        GuardName.EXEC_OK,
        GuardName.FLAT,
        GuardName.LIQ_OK,
        GuardName.TF_OK,
    ):
        rows.append(
            GuardUpdate(len(rows) + 1, EVENT_AT_MS, EVENT_AT_MS, "ETHUSDT", guard, holds=True)
        )
    return tuple(rows)


async def arm_trigger(case: TriggerCase) -> None:
    record = await case.book.admit(case.request, inputs=case.inputs)
    armed = await case.book.arm(record.plan_id, now_utc_ns=NOW_NS)
    assert armed.status is ExecutionPlanStatus.ARMED
    for event in healthy_events():
        assert await case.engine.process(event, deadline_ns=DEADLINE_NS) == ()


def test_false_then_cross_commits_one_batch_through_original_consumer_without_second_intake() -> (
    None
):
    async def scenario() -> None:
        case = trigger_case()
        try:
            await arm_trigger(case)
            below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
            above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
            assert await case.engine.process(below, deadline_ns=DEADLINE_NS) == ()
            (result,) = await case.engine.process(above, deadline_ns=DEADLINE_NS)
            assert result.code == "RECORDED"
            assert result.submitted is True
            assert len(case.executor.calls) == 1
            pending, deadline = case.executor.calls[0]
            sent = pending.primary
            assert sent.fire_seq == 9
            assert deadline == DEADLINE_NS
            assert sent.intent is not None
            assert sent.intent.trigger_ref == f"{sent.plan_id}#7"
            assert len(case.risk.calls) == 1  # Admission preview, never a second intake here.
            assert [row.status.value for row in case.journal.rows][-2:] == [
                "TRIGGERED",
                "COMPLETED",
            ]
            assert await case.engine.process(above, deadline_ns=DEADLINE_NS) == ()
            assert len(case.executor.calls) == 1
            with pytest.raises(ValueError, match="conflicting or out of order"):
                await case.engine.process(
                    replace(above, price=Decimal(2002)), deadline_ns=DEADLINE_NS
                )
        finally:
            await case.engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("problem", ["clock", "btc", "stale_btc", "data", "gap", "cost"])
def test_unknown_stale_gap_or_unhealthy_data_never_dispatches(problem: str) -> None:
    async def scenario() -> None:
        case = trigger_case()
        try:
            await arm_trigger(case)
            below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
            assert await case.engine.process(below, deadline_ns=DEADLINE_NS) == ()
            moment = EVENT_AT_MS + 3
            receipt: int | None = moment
            if problem == "clock":
                receipt = None
            elif problem == "stale_btc":
                moment = EVENT_AT_MS + 70_001
                receipt = moment
            elif problem == "btc":
                event = StateUpdate(
                    9,
                    moment - 1,
                    moment - 1,
                    "GLOBAL",
                    PredicateKind.BTC_SHOCK,
                    BarFrame.NONE,
                    "UNKNOWN",
                )
                assert await case.engine.process(event, deadline_ns=DEADLINE_NS) == ()
            elif problem == "data":
                bad = GuardUpdate(
                    9, moment - 1, moment - 1, "ETHUSDT", GuardName.DATA_OK, holds=False
                )
                assert await case.engine.process(bad, deadline_ns=DEADLINE_NS) == ()
            elif problem == "gap":
                gap = StreamGap(9, moment - 1, moment - 1, "ETHUSDT", frozenset({PriceSource.LAST}))
                assert await case.engine.process(gap, deadline_ns=DEADLINE_NS) == ()
            elif problem == "cost":
                case.contexts[0] = replace(case.contexts[0], cost=None)
            above = LastTrade(10, moment, receipt, "ETHUSDT", Decimal(2001))
            assert await case.engine.process(above, deadline_ns=DEADLINE_NS) == ()
            assert case.executor.calls == []
            assert len(case.risk.calls) == 1
            assert all(row.status is not ExecutionPlanStatus.TRIGGERED for row in case.journal.rows)
        finally:
            await case.engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("state", ["UNKNOWN_OUTCOME", "unconfirmed"])
def test_physical_unknown_or_missing_actual_rows_retains_pending_without_resend(state: str) -> None:
    async def scenario() -> None:
        case = trigger_case()
        case.executor.status = "UNKNOWN_OUTCOME" if state == "UNKNOWN_OUTCOME" else "RECORDED"
        case.executor.commit = state == "UNKNOWN_OUTCOME"
        await arm_trigger(case)
        below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
        above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
        await case.engine.process(below, deadline_ns=DEADLINE_NS)
        await case.engine.process(above, deadline_ns=DEADLINE_NS)
        assert len(case.executor.calls) == 1
        assert len(case.book.pending_fires()) == 1
        assert case.book.get(case.request.admitted.plan_id).status is ExecutionPlanStatus.ARMED
        assert await case.engine.process(above, deadline_ns=DEADLINE_NS) == ()
        later = replace(above, seq=10, exch_ms=EVENT_AT_MS + 3, receipt_ms=EVENT_AT_MS + 3)
        assert await case.engine.process(later, deadline_ns=DEADLINE_NS) == ()
        assert len(case.executor.calls) == 1
        with pytest.raises(PlanBusyError, match="retain"):
            await case.engine.close()
        assert case.resources.pins

    asyncio.run(scenario())


def test_cancelled_observer_keeps_original_pending_work_until_actual_batch_finishes() -> None:
    async def scenario() -> None:
        case = trigger_case()
        started, release = asyncio.Event(), asyncio.Event()

        class PausedExecutor(RecordingExecutor):
            async def submit(
                self, pending: PendingPlanFire, *, deadline_ns: int
            ) -> PlanDispatchResult:
                started.set()
                await asyncio.wait_for(release.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                return await super().submit(pending, deadline_ns=deadline_ns)

        paused = PausedExecutor(case.journal)
        case.executor = paused
        case.engine = TriggerEngine(
            book=case.book,
            executor=paused,
            context=lambda _r: case.contexts[0],
            inputs=lambda _r, event: PlanIntentInputs(
                template=case.inputs.template,
                now_utc_ns=(event.exch_ms if event.receipt_ms is None else event.receipt_ms)
                * 1_000_000,
                fire_ref_price=Decimal(2000),
                adapt_set_id=case.inputs.adapt_set_id,
                authority_margin_ns=case.inputs.authority_margin_ns,
            ),
            current_utc_ns=lambda: NOW_NS,
        )
        await arm_trigger(case)
        below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
        above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
        await case.engine.process(below, deadline_ns=DEADLINE_NS)
        observer = asyncio.create_task(case.engine.process(above, deadline_ns=DEADLINE_NS))
        try:
            await asyncio.wait_for(started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            assert len(case.book.pending_fires()) == 1
            assert case.book.get(case.request.admitted.plan_id).status is ExecutionPlanStatus.ARMED
        finally:
            release.set()
            await asyncio.wait_for(case.engine.close(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert len(paused.calls) == 1
        assert case.book.pending_fires() == ()
        assert case.book.get(case.request.admitted.plan_id).status is ExecutionPlanStatus.COMPLETED

    asyncio.run(scenario())
