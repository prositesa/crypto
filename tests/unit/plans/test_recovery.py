"""Original evaluator/OCO recovery controls using labelled unit journal/resource doubles.

No test here claims a native FULL transaction, S11, market readiness or financial
admission. The persisted peer comes from the real book/evaluator fire batch;
no Evaluation, PlanState or sealed financial answer is fabricated.
"""

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.plans.test_book import (
    AuthorityReader,
    PreviewRisk,
    RecordingJournal,
    ResourceReader,
)
from tests.unit.plans.test_plan_intent import NOW_NS, intent_case
from tests.unit.plans.test_trigger import DEADLINE_NS, RecordingExecutor, healthy_events
from tests.unit.trigger.support.plans import cross_up, pred
from trader.plans.book import PlanBook, PlanBookLimits
from trader.plans.trigger import PlanDispatchResult, TriggerEngine
from trader_domain.clock import NS_PER_MS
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
    Tri,
    TriggerEvent,
)
from trader_domain.plan_intent import PlanIntentInputs
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
)
from trader_domain.plan_vocab import BarFrame, PlanOrigin, PredicateKind, PredicateOp, PredicateUnit

if TYPE_CHECKING:
    from trader_domain.risk_ports import RiskGate

D = Decimal
MINUTE_MS = 60_000
FIRST_CLOSE_MS = (NOW_NS // NS_PER_MS // MINUTE_MS + 1) * MINUTE_MS
RESTART_MS = FIRST_CLOSE_MS + MINUTE_MS


@dataclass
class RecoveryRig:
    book: PlanBook
    engine: TriggerEngine
    journal: RecordingJournal
    authorities: AuthorityReader
    resources: ResourceReader
    risk: PreviewRisk
    executor: RecordingExecutor
    request: ExecutionPlanRequest
    inputs: PlanIntentInputs
    context: PlanContext
    clock: list[int]
    seq: int = 0


def recovery_rig(
    *,
    journal: RecordingJournal | None = None,
    clock_at_ns: int = NOW_NS,
) -> RecoveryRig:
    plan, authority, inputs, ids = intent_case(origin=PlanOrigin.BRAIN_PLAN)
    actual_journal = RecordingJournal() if journal is None else journal
    authorities, resources, risk = AuthorityReader(authority), ResourceReader(), PreviewRisk()
    clock = [clock_at_ns]
    book = PlanBook(
        journal=actual_journal,
        authorities=authorities,
        risk=cast("RiskGate", risk),
        resources=resources,
        limits=PlanBookLimits(max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5),
        current_utc_ns=lambda: clock[0],
    )
    request = ExecutionPlanRequest(
        plan=plan.spec,
        template=inputs.template,
        ids=ids,
        family="CRYPTO",
        cluster="L1",
        adapt_set_id=inputs.adapt_set_id,
    )
    context = PlanContext(
        cell=AdaptCell(CellState.ON, inputs.adapt_set_id),
        cost=CostFacts(D("0.02"), D("0.001"), D("0.05")),
        coverage=CoverageFacts((), frozenset({"lin_test", "lin_recovery"}), "CRYPTO", "L1"),
    )
    executor = RecordingExecutor(actual_journal)

    def event_inputs(record: ExecutionPlanRecord, event: TriggerEvent) -> PlanIntentInputs:
        observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
        return PlanIntentInputs(
            template=record.request.template,
            now_utc_ns=observed * NS_PER_MS,
            fire_ref_price=inputs.fire_ref_price,
            adapt_set_id=inputs.adapt_set_id,
            authority_margin_ns=inputs.authority_margin_ns,
        )

    engine = TriggerEngine(
        book=book,
        executor=executor,
        context=lambda _record: context,
        inputs=event_inputs,
        current_utc_ns=lambda: clock[0],
    )
    return RecoveryRig(
        book,
        engine,
        actual_journal,
        authorities,
        resources,
        risk,
        executor,
        request,
        inputs,
        context,
        clock,
    )


async def deliver(rig: RecoveryRig, event: TriggerEvent) -> tuple[PlanDispatchResult, ...]:
    observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
    rig.clock[0] = observed * NS_PER_MS
    rig.seq = event.seq
    return await rig.engine.process(event, deadline_ns=DEADLINE_NS)


async def fresh_guards(rig: RecoveryRig, *, at_ms: int) -> None:
    # New explicitly supplied unit observations, never restamped native producer facts.
    for event in healthy_events():
        assert (
            await deliver(rig, replace(event, seq=rig.seq + 1, exch_ms=at_ms, receipt_ms=at_ms))
            == ()
        )


async def trade(rig: RecoveryRig, *, at_ms: int, price: str) -> tuple[PlanDispatchResult, ...]:
    return await deliver(rig, LastTrade(rig.seq + 1, at_ms, at_ms, "ETHUSDT", D(price)))


async def closed_s5(rig: RecoveryRig, *, at_ms: int, token: str) -> tuple[PlanDispatchResult, ...]:
    assert at_ms % MINUTE_MS == 0
    return await deliver(
        rig,
        StateUpdate(
            rig.seq + 1,
            at_ms,
            at_ms,
            "ETHUSDT",
            PredicateKind.DONCHIAN_BREAK,
            BarFrame.M1,
            token,
        ),
    )


async def persisted_oco_peer() -> tuple[RecordingJournal, ExecutionPlanRecord, str]:
    old = recovery_rig()
    try:
        primary = await old.book.admit(old.request, inputs=old.inputs)
        await old.book.arm(primary.plan_id, now_utc_ns=NOW_NS)
        # A standing DATA trigger, with a distinct real ARM cross/window. S5 is
        # mandatory DATA, unlike a PRICE_LEVEL-only invalid trigger fixture.
        peer_request = ExecutionPlanRequest(
            plan=replace(
                old.request.plan,
                lineage_id="lin_recovery",
                arm=(cross_up("1998"),),
                arm_window_s=120,
                trigger_all=(
                    pred(
                        PredicateKind.DONCHIAN_BREAK,
                        PredicateOp.IS,
                        "1",
                        PredicateUnit.STATE,
                        tf=BarFrame.M1,
                        ref="UP",
                    ),
                ),
            ),
            template=old.request.template,
            ids=old.request.ids,
            family=old.request.family,
            cluster=old.request.cluster,
            adapt_set_id=old.request.adapt_set_id,
        )
        peer = await old.book.admit(peer_request, inputs=old.inputs)
        await old.book.arm(peer.plan_id, now_utc_ns=NOW_NS)
        await fresh_guards(old, at_ms=FIRST_CLOSE_MS)
        assert await closed_s5(old, at_ms=FIRST_CLOSE_MS, token="INSIDE") == ()
        assert await trade(old, at_ms=FIRST_CLOSE_MS + 1, price="1997") == ()
        assert await trade(old, at_ms=FIRST_CLOSE_MS + 2, price="1999") == ()
        waiting = old.book.get(peer.plan_id)
        assert waiting.evaluator_state.previous is Tri.FALSE
        assert waiting.evaluator_state.crosses
        assert waiting.evaluator_state.arm_until_ms is not None
        (sent,) = await trade(old, at_ms=FIRST_CLOSE_MS + 3, price="2001")
        assert sent.submitted
        (pending, _deadline) = old.executor.calls[0]
        assert pending.plan_id == primary.plan_id
        saved = next(r for r in await old.journal.load(max_records=20) if r.plan_id == peer.plan_id)
        assert saved.status is ExecutionPlanStatus.SUSPENDED
        assert saved.reason == "OCO_UNTIL_FLAT"
        assert saved.evaluator_state.previous is Tri.FALSE
        assert any(memory.consumed > 0 for memory in saved.evaluator_state.crosses)
        assert ExecutionPlanRecord.from_bytes(saved.canonical_bytes()) == saved
        return old.journal, saved, primary.plan_id
    finally:
        await old.engine.close()


def test_restore_preserves_actual_oco_peer_barrier_until_flat() -> None:
    async def scenario() -> None:
        journal, saved, _primary_id = await persisted_oco_peer()
        current = recovery_rig(journal=journal, clock_at_ns=RESTART_MS * NS_PER_MS)
        try:
            await current.book.restore(now_utc_ns=RESTART_MS * NS_PER_MS, restart_gap_ms=MINUTE_MS)
            assert current.resources.flat is False
            held = await current.book.arm(saved.plan_id, now_utc_ns=RESTART_MS * NS_PER_MS)
            assert held.status is ExecutionPlanStatus.SUSPENDED
            assert held.reason == "OCO_UNTIL_FLAT"
            assert current.executor.calls == []
        finally:
            await current.engine.close()

    asyncio.run(scenario())


def test_short_restart_waits_for_new_arm_and_fresh_false_true_before_one_fire() -> None:
    async def scenario() -> None:
        journal, saved, primary_id = await persisted_oco_peer()
        current = recovery_rig(journal=journal, clock_at_ns=RESTART_MS * NS_PER_MS)
        try:
            await current.book.restore(now_utc_ns=RESTART_MS * NS_PER_MS, restart_gap_ms=MINUTE_MS)
            assert current.book.get(primary_id).status is ExecutionPlanStatus.COMPLETED
            await fresh_guards(current, at_ms=RESTART_MS)
            assert await closed_s5(current, at_ms=RESTART_MS, token="UP") == ()
            current.resources.flat = True
            armed = await current.book.arm(saved.plan_id, now_utc_ns=RESTART_MS * NS_PER_MS)
            assert armed.status is ExecutionPlanStatus.ARMED
            # First post-arm evaluation sees TRUE. Old FALSE/window/tape counters
            # cannot create an edge in this new source/evaluator lifetime.
            assert (
                await deliver(
                    current,
                    GuardUpdate(
                        current.seq + 1,
                        RESTART_MS + 1,
                        RESTART_MS + 1,
                        "GLOBAL",
                        GuardName.DATA_OK,
                        holds=True,
                    ),
                )
                == ()
            )
            assert current.executor.calls == []
            assert await trade(current, at_ms=RESTART_MS + 2, price="1997") == ()
            assert await trade(current, at_ms=RESTART_MS + 3, price="1999") == ()
            # Newly opened ARM while S5 is already TRUE still waits for FALSE.
            assert current.executor.calls == []
            await fresh_guards(current, at_ms=RESTART_MS + MINUTE_MS)
            assert await closed_s5(current, at_ms=RESTART_MS + MINUTE_MS, token="INSIDE") == ()
            await fresh_guards(current, at_ms=RESTART_MS + 2 * MINUTE_MS)
            (sent,) = await closed_s5(current, at_ms=RESTART_MS + 2 * MINUTE_MS, token="UP")
            assert sent.submitted
            assert len(current.executor.calls) == 1
            pending, _deadline = current.executor.calls[0]
            assert pending.plan_id == saved.plan_id
            assert pending.primary.not_after_utc_ns == saved.not_after_utc_ns
            assert pending.primary.evaluator_state.entries == saved.evaluator_state.entries + 1
            assert len(current.risk.calls) == 0  # Restore/rearm never repeats admission.
        finally:
            await current.engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("gap", [None, True, -1])
def test_unknown_or_invalid_restart_gap_is_refused_without_loading(gap: object) -> None:
    async def scenario() -> None:
        current = recovery_rig()
        try:
            with pytest.raises(ValueError, match="explicit nonnegative gap"):
                await current.book.restore(now_utc_ns=NOW_NS, restart_gap_ms=gap)  # type: ignore[arg-type]
            assert current.book.records() == ()
            assert current.executor.calls == []
            assert current.journal.rows == []
        finally:
            await current.engine.close()

    asyncio.run(scenario())


def test_initial_readiness_hold_preserves_the_first_genuine_activation_side_cross() -> None:
    async def scenario() -> None:
        current = recovery_rig()
        try:
            admitted = await current.book.admit(current.request, inputs=current.inputs)
            current.resources.problem = "STRICT_TOP_UNAVAILABLE"
            suspended = await current.book.arm(admitted.plan_id, now_utc_ns=NOW_NS)
            assert suspended.status is ExecutionPlanStatus.SUSPENDED
            assert suspended.reason == "STRICT_TOP_UNAVAILABLE"
            now_ms = NOW_NS // NS_PER_MS
            await fresh_guards(current, at_ms=now_ms)
            # A genuine known side at activation, received during the readiness
            # hold. No evaluator has run, and this original tape is continuous.
            assert (
                await deliver(
                    current,
                    LastTrade(
                        current.seq + 1,
                        current.request.plan.activated_at_ms,
                        now_ms,
                        "ETHUSDT",
                        D("1999"),
                    ),
                )
                == ()
            )
            assert current.executor.calls == []
            current.resources.problem = None
            armed = await current.book.arm(admitted.plan_id, now_utc_ns=NOW_NS)
            assert armed.status is ExecutionPlanStatus.ARMED
            (sent,) = await trade(current, at_ms=now_ms + 1, price="2001")
            assert sent.submitted
            assert len(current.executor.calls) == 1
            pending, _deadline = current.executor.calls[0]
            assert pending.plan_id == admitted.plan_id
            assert pending.primary.not_after_utc_ns == admitted.not_after_utc_ns
            assert len(current.risk.calls) == 1
        finally:
            await current.engine.close()

    asyncio.run(scenario())
