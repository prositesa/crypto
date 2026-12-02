"""OP16 exit-scenario goldens through PositionManager's real Protocol ports.

Every golden drives ``PositionManager`` with the in-memory journal, execution and risk doubles of
``test_manager_runtime`` and the manual exchange clock, then asserts the journalled
``ManagementRecord`` and the exact ``ManagementRequest`` that reached the execution port. Each
golden is a plain function, so its mutant test can run the SAME body against one in-test mutant
of the subject (the OP16 mutation list) and show it turns RED. Nothing here is a SimExchange, a
real ExecEngine, a replace-gap campaign or native evidence: those stay blocked on P5/OP11.

Items of the OP16 list already proven with the same oracle in ``test_manager_runtime`` and not
repeated here: a stale ``expected_state_ver`` is refused with no dispatch
(``test_only_shorter_deadline_and_event_current_version_are_accepted``) and a Guard-owned symbol
has no dispatch on an event (``test_guard_owned_symbol_has_no_manager_dispatch``,
``test_protection_failure_stands_down_for_guard_even_if_event_says_active``). The Guard golden
below covers only the recovery path those tests do not reach. All numbers are SYNTHETIC.
"""

import asyncio
import dataclasses
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pytest

from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    HOUR_NS,
    funding,
    make_profile,
    reading,
)
from tests.unit.position.test_manager_runtime import (
    INTERVAL_NS,
    _Clock,
    _event,
    _Execution,
    _Journal,
    _Risk,
    _runtime,
    _trade,
)
from tests.unit.risk.support import TRADE_ID, make_verdict
from trader.positions import manager as manager_module
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain import manage_eval, risk_evaluate
from trader_domain.clock import NS_PER_S
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    REASON_CATEGORY,
    STYLE_OF,
    BreakEvenSpec,
    EvidenceKind,
    ExitCategory,
    ExitProfile,
    HoldNote,
    ManageAction,
    ManageDecision,
    ManageReason,
    ManageState,
    ManageStep,
    ReviewDirective,
    ReviewOutcome,
    SessionPolicy,
    TimeStopSpec,
    TrailSpec,
    Truth,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentAction, IntentEffect, OrderKind, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import FeasibilityAnswer, VerdictDecision

D = Decimal
Runtime = tuple[PositionManager, _Clock, _Risk, _Execution, _Journal]

FUNDING_NS = FILL_NS + HOUR_NS + 1000 * NS_PER_S
"""T_f: inside the first two hours, so the soft time stop (rho H = 2 h) is never the cause."""
LEAD_NS = 600 * NS_PER_S
"""tau_f, the plan default manage.funding.tau_s."""
INTERVALS_NS = (HOUR_NS, 4 * HOUR_NS, 8 * HOUR_NS)
BREAK_EVEN = D("100.27")
"""P_e (1 + c_rt + 0.1 ATR / P_e) = 100 x 1.0027 for the support long (PM-2)."""
QUIET = TrailSpec(exchange_trail=False)
LATE_BREAK_EVEN = BreakEvenSpec(trigger_r=D(2))
"""Moves the PM-2 trigger away from +1R so a +1R tightening is the cluster rule's alone."""


def _run(scenario: Callable[[], Any]) -> None:
    asyncio.run(scenario())


def _with(event: ManagementEvent, **facts: Any) -> ManagementEvent:
    return replace(event, facts=replace(event.facts, **facts))


def _profiled(**changes: Any) -> ManagedTrade:
    return replace(_trade(), profile=make_profile(**{"trail": QUIET, **changes}))


async def _opened(trade: ManagedTrade | None = None) -> Runtime:
    runtime = _runtime()
    await runtime[0].open(trade or _trade())
    return runtime


def _journalled(runtime: Runtime, record: ManagementRecord, event: ManagementEvent) -> None:
    """The returned snapshot is the committed journal row of exactly this event."""
    assert runtime[4].rows[TRADE_ID] == record
    assert record.event_sequence == event.sequence
    assert record.event_ref == event.event_ref


def _held(record: ManagementRecord, runtime: Runtime) -> None:
    """HOLD: a journalled decision without steps and nothing sent to risk or execution."""
    assert record.decision is not None
    assert record.decision.steps == ()
    assert not record.pending
    assert not runtime[2].calls
    assert not runtime[3].calls


def _exit_request(
    command: ManagementRequest,
    record: ManagementRecord,
    *,
    action: ManageAction,
    reason: ManageReason,
    quantity: Decimal,
    state_ver: int,
) -> None:
    """One reduce-only SYSTEM exit: the real classifier calls it RISK_REDUCING, it sizes nothing,
    carries no stop and no authority, and is journalled before it is sent."""
    intent = command.intent
    assert command.source == "SYSTEM"
    assert command.state_ver == state_ver
    assert command.step.action is action
    assert command.step.reason is reason
    assert command.step.category is REASON_CATEGORY[reason]
    assert command.step.quantity == quantity
    assert command.step.stop is None
    assert intent.action is INTENT_ACTION_OF[action]
    assert intent.order_kind is OrderKind.MARKET
    assert intent.sizing is None
    assert intent.entry_price is None
    assert intent.protection is None
    assert intent.authority_ref is None
    assert intent.authority_kind is None
    assert intent.decision_id == _trade().entry.decision_id
    assert command.parent_decision_id == _trade().entry.decision_id
    assert intent.trade_ref == TRADE_ID
    assert intent.trigger_ref == command.event_ref == record.event_ref
    assert (
        risk_evaluate.classify_effect(intent, cast("RiskInputs", None))
        is IntentEffect.RISK_REDUCING
    )
    assert not record.closed
    assert [p.command.intent.intent_id for p in record.pending] == [intent.intent_id]
    assert record.pending[0].state is DispatchState.ACKNOWLEDGED


def _stop_request(
    command: ManagementRequest, *, reason: ManageReason, stop: Decimal, state_ver: int
) -> None:
    """One protective tightening: the new fixed stop, on the quantity held, never an exit."""
    intent = command.intent
    assert command.source == "SYSTEM"
    assert command.state_ver == state_ver
    assert command.step.action is ManageAction.TIGHTEN_STOP
    assert command.step.reason is reason
    assert command.step.stop == stop
    assert command.step.quantity == D(10)
    assert intent.action is IntentAction.MOVE_PROTECTION
    assert intent.order_kind is None
    assert intent.reduce_fraction is None
    assert intent.protection is not None
    assert intent.protection.stop is not None
    assert intent.protection.stop.trigger_price == stop
    assert intent.protection.trailing is None


# ---------------------------------------------------------------------------------------------
# (1) Funding window over 1 h, 4 h and 8 h intervals (PM-6, discrete)
# ---------------------------------------------------------------------------------------------


async def _funding_case(*, now_ns: int, rate: str, interval_ns: int) -> tuple[Runtime, Any, Any]:
    runtime = await _opened()
    runtime[1].now = now_ns
    event = _with(
        _event(kind=EventKind.FUNDING, mark="100"),
        funding=funding(rate, at_ns=FUNDING_NS, following_ns=FUNDING_NS + interval_ns),
    )
    return runtime, await runtime[0].handle(event), event


def _golden_funding_window() -> None:
    """R_usd = 10 x 2 = 20, so phi_hard R = 5 and phi R = 2; F = rate x 10 x 100."""

    async def scenario() -> None:
        window = (FUNDING_NS - LEAD_NS, FUNDING_NS - 1)
        outside = (FUNDING_NS - LEAD_NS - 1, FUNDING_NS)
        for interval_ns in INTERVALS_NS:
            for now_ns in window:
                runtime, record, event = await _funding_case(
                    now_ns=now_ns, rate="0.005", interval_ns=interval_ns
                )
                _journalled(runtime, record, event)
                assert len(runtime[3].calls) == len(runtime[2].calls) == 1
                _exit_request(
                    runtime[3].calls[0],
                    record,
                    action=ManageAction.CLOSE,
                    reason=ManageReason.FUNDING_AVOIDANCE,
                    quantity=D(10),
                    state_ver=0,
                )
                assert runtime[3].calls[0].created_ns == now_ns
                assert record.decision is not None
                assert record.decision.cover_quantity == 0
                assert record.decision.stop_after == D(98)
                # Just under phi R: HOLD whatever the interval.
                runtime, record, event = await _funding_case(
                    now_ns=now_ns, rate="0.0019", interval_ns=interval_ns
                )
                _journalled(runtime, record, event)
                _held(record, runtime)
                # The receiving side never closes, however large the rate.
                runtime, record, _ = await _funding_case(
                    now_ns=now_ns, rate="-0.05", interval_ns=interval_ns
                )
                _held(record, runtime)
                # phi R <= F < phi_hard R closes only when the hard deadline (fill + 4 h) comes
                # before the funding after T_f: the 4 h and 8 h intervals, not the 1 h one.
                runtime, record, _ = await _funding_case(
                    now_ns=now_ns, rate="0.002", interval_ns=interval_ns
                )
                due = FUNDING_NS + interval_ns > FILL_NS + HOLD_NS
                assert due is (interval_ns != HOUR_NS)
                assert len(runtime[3].calls) == (1 if due else 0)
                assert (ManageAction.CLOSE in record.decision.action_set()) is due
            for now_ns in outside:
                runtime, record, event = await _funding_case(
                    now_ns=now_ns, rate="0.05", interval_ns=interval_ns
                )
                _journalled(runtime, record, event)
                _held(record, runtime)

    _run(scenario)


def test_funding_window_closes_the_paying_side_inside_the_lead_for_every_interval() -> None:
    _golden_funding_window()


def test_mutant_inverted_funding_sign_turns_the_funding_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = manage_eval.funding_payment

    def inverted(*args: Any) -> Fraction:
        return -original(*args)

    monkeypatch.setattr(manage_eval, "funding_payment", inverted)
    with pytest.raises(AssertionError):
        _golden_funding_window()


# ---------------------------------------------------------------------------------------------
# (2) TradFi pre-close and the delivery-day close (PM-4), on the exchange clock
# ---------------------------------------------------------------------------------------------

SESSION_CLOSE_NS = FILL_NS + HOUR_NS + 2000 * NS_PER_S
PRE_CLOSE_S = 900
PRE_CLOSE_NS = PRE_CLOSE_S * NS_PER_S
EXPIRY_NS = FILL_NS + HOUR_NS + 1800 * NS_PER_S


async def _session_case(
    *, now_ns: int, weekend: bool, weekend_hold: bool, close_ns: int | None = SESSION_CLOSE_NS
) -> tuple[Runtime, Any, Any]:
    policy = SessionPolicy(pre_close_s=PRE_CLOSE_S, weekend_hold=weekend_hold)
    runtime = await _opened(_profiled(session=policy))
    runtime[1].now = now_ns
    event = _with(
        _event(kind=EventKind.DEADLINE, mark="100"),
        session_close_ns=close_ns,
        session_close_weekend=weekend,
    )
    return runtime, await runtime[0].handle(event), event


def _golden_tradfi_pre_close() -> None:
    async def scenario() -> None:
        due_ns = SESSION_CLOSE_NS - PRE_CLOSE_NS
        runtime, record, event = await _session_case(
            now_ns=due_ns - 1, weekend=False, weekend_hold=False
        )
        _journalled(runtime, record, event)
        _held(record, runtime)
        for weekend, weekend_hold in [(False, False), (True, False), (False, True)]:
            runtime, record, event = await _session_case(
                now_ns=due_ns, weekend=weekend, weekend_hold=weekend_hold
            )
            _journalled(runtime, record, event)
            assert len(runtime[3].calls) == 1
            _exit_request(
                runtime[3].calls[0],
                record,
                action=ManageAction.CLOSE,
                reason=ManageReason.TRADFI_SESSION_CLOSE,
                quantity=D(10),
                state_ver=0,
            )
            assert runtime[3].calls[0].step.category is ExitCategory.LIQUIDITY_CHANGE
        # A close that starts a weekend is held through only when weekend holding is allowed.
        runtime, record, _ = await _session_case(now_ns=due_ns, weekend=True, weekend_hold=True)
        _held(record, runtime)
        # No session close ahead: nothing to close for.
        runtime, record, _ = await _session_case(
            now_ns=due_ns, weekend=False, weekend_hold=False, close_ns=None
        )
        _held(record, runtime)

    _run(scenario)


async def _expiry_case(*, now_ns: int, expiry_ns: int | None) -> tuple[Runtime, Any, Any]:
    spec = TimeStopSpec(
        hard_hold_ns=HOLD_NS, soft_fraction=D("0.5"), soft_mfe_r=D("0.5"), expiry_close_ns=expiry_ns
    )
    runtime = await _opened(_profiled(time_stop=spec))
    runtime[1].now = now_ns
    event = _event(kind=EventKind.DEADLINE, mark="100")
    return runtime, await runtime[0].handle(event), event


def _golden_delivery_day_close() -> None:
    async def scenario() -> None:
        runtime, record, event = await _expiry_case(now_ns=EXPIRY_NS - 1, expiry_ns=EXPIRY_NS)
        _journalled(runtime, record, event)
        _held(record, runtime)
        assert record.decision is not None
        assert record.decision.hard_deadline_ns == EXPIRY_NS
        runtime, record, event = await _expiry_case(now_ns=EXPIRY_NS, expiry_ns=EXPIRY_NS)
        _journalled(runtime, record, event)
        assert len(runtime[3].calls) == 1
        _exit_request(
            runtime[3].calls[0],
            record,
            action=ManageAction.CLOSE,
            reason=ManageReason.TIME_STOP_HIT,
            quantity=D(10),
            state_ver=0,
        )
        assert runtime[3].calls[0].created_ns == EXPIRY_NS
        # The same instant on a perpetual (no expiry) is an ordinary HOLD: the expiry is the cause.
        runtime, record, _ = await _expiry_case(now_ns=EXPIRY_NS, expiry_ns=None)
        _held(record, runtime)
        assert record.decision is not None
        assert record.decision.hard_deadline_ns == FILL_NS + HOLD_NS

    _run(scenario)


def test_tradfi_pre_close_respects_the_lead_and_weekend_holding() -> None:
    _golden_tradfi_pre_close()


def test_delivery_day_close_fires_at_the_expiry_deadline_on_the_exchange_clock() -> None:
    _golden_delivery_day_close()


@contextmanager
def _host_clock_mutant(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Mutant: the evaluation time is a host clock running ten hours ahead of the exchange
    clock, not ExchangeClock.corrected_utc_ns()."""

    def host(value: Any, /, **changes: Any) -> Any:
        if type(value).__name__ == "ManageFacts" and "now_ns" in changes:
            changes["now_ns"] += 10 * HOUR_NS
        return dataclasses.replace(value, **changes)

    with monkeypatch.context() as patch:
        patch.setattr(manager_module, "replace", host)
        yield


@pytest.mark.parametrize("golden", [_golden_tradfi_pre_close, _golden_delivery_day_close])
def test_mutant_time_on_the_host_clock_turns_the_time_goldens_red(
    golden: Callable[[], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    with _host_clock_mutant(monkeypatch), pytest.raises(AssertionError):
        golden()


# ---------------------------------------------------------------------------------------------
# (3) BTC SHOCK_DOWN with at least two cluster longs: break-even at +1R, never a widening
# ---------------------------------------------------------------------------------------------


async def _shock_case(*, mark: str, shock: bool = True, longs: int = 2) -> tuple[Runtime, Any, Any]:
    runtime = await _opened(_profiled(break_even=LATE_BREAK_EVEN))
    event = _with(_event(mark=mark), btc_shock_down=shock, cluster_longs=longs)
    return runtime, await runtime[0].handle(event), event


def _golden_btc_shock_break_even() -> None:
    async def scenario() -> None:
        runtime, record, event = await _shock_case(mark="102")
        _journalled(runtime, record, event)
        assert len(runtime[3].calls) == 1
        _stop_request(
            runtime[3].calls[0],
            reason=ManageReason.BTC_SHOCK_TIGHTEN,
            stop=BREAK_EVEN,
            state_ver=0,
        )
        assert record.decision is not None
        assert record.decision.stop_after == BREAK_EVEN
        assert record.decision.action_set() == {ManageAction.TIGHTEN_STOP}
        assert record.state.stop == D(98)  # an ACK is not a moved stop
        # One long in the cluster, below +1R, or no shock: nothing.
        for mark, shock, longs in [("102", True, 1), ("101.99", True, 2), ("102", False, 2)]:
            runtime, record, _ = await _shock_case(mark=mark, shock=shock, longs=longs)
            _held(record, runtime)
        # Never a widening: with the fixed stop already confirmed above break-even (the 101.50
        # chandelier of a closed bar at 106), the shock moves nothing.
        manager, clock, _, execution, _ = runtime = await _opened(
            _profiled(break_even=LATE_BREAK_EVEN)
        )
        await manager.handle(_event(kind=EventKind.CLOSED_BAR, mark="106"))
        assert [c.step.stop for c in execution.calls] == [D("101.50")]
        await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=execution.calls[0].intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_stop=D("101.50"),
            ),
        )
        clock.now += INTERVAL_NS + NS_PER_S  # past the stop-move rate limit
        event = _with(
            _event(sequence=1, mark="104", version=1), btc_shock_down=True, cluster_longs=2
        )
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        assert len(execution.calls) == 1
        assert record.decision is not None
        assert record.decision.steps == ()
        assert record.decision.stop_after == D("101.50")
        assert record.state.stop == D("101.50")

    _run(scenario)


def test_btc_shock_moves_a_long_at_one_r_to_break_even_and_never_widens() -> None:
    _golden_btc_shock_break_even()


def test_mutant_accepted_loosening_turns_the_shock_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def loosening(
        ctx: Any, reason: ManageReason, steps: list[ManageStep], _notes: set[HoldNote]
    ) -> None:
        level = manage_eval.break_even_level(
            ctx.profile, cost_rt=ctx.facts.cost_rt, atr=ctx.facts.atr, tick=ctx.filters.tick
        )
        steps.append(manage_eval._stop_step(ctx, reason, level, REASON_CATEGORY.get(reason)))

    monkeypatch.setattr(manage_eval, "_break_even_candidate", loosening)
    with pytest.raises(AssertionError):
        _golden_btc_shock_break_even()


# ---------------------------------------------------------------------------------------------
# (4) K19 cluster drift: a review request and break-even only, no automatic REDUCE
# ---------------------------------------------------------------------------------------------


def _golden_cluster_drift_review_only() -> None:
    async def scenario() -> None:
        trade = _profiled(break_even=LATE_BREAK_EVEN)
        runtime = await _opened(trade)
        event = _with(_event(mark="102"), cluster_cap_drift=True)
        record = await runtime[0].handle(event)
        _journalled(runtime, record, event)
        assert record.decision is not None
        assert record.decision.review_requested is ExitCategory.PORTFOLIO_RISK
        assert record.decision.action_set() == {ManageAction.TIGHTEN_STOP}
        assert record.decision.cover_quantity == D(10)
        assert len(runtime[3].calls) == 1
        _stop_request(
            runtime[3].calls[0],
            reason=ManageReason.CLUSTER_DRIFT_TIGHTEN,
            stop=BREAK_EVEN,
            state_ver=0,
        )
        assert record.remaining_quantity == D(10)
        # Below +1R the drift asks for the review and moves nothing.
        runtime = await _opened(trade)
        event = _with(_event(mark="100"), cluster_cap_drift=True)
        record = await runtime[0].handle(event)
        _journalled(runtime, record, event)
        _held(record, runtime)
        assert record.decision is not None
        assert record.decision.review_requested is ExitCategory.PORTFOLIO_RISK

    _run(scenario)


def test_cluster_drift_requests_a_review_and_break_even_without_reducing() -> None:
    _golden_cluster_drift_review_only()


# ---------------------------------------------------------------------------------------------
# (5) A DATA invalidation fires once and closes the FULL remaining quantity
# ---------------------------------------------------------------------------------------------


def _invalidated(sequence: int, version: int) -> ManagementEvent:
    return _with(
        _event(sequence=sequence, mark="100", version=version),
        invalidation=(reading(Truth.TRUE, EvidenceKind.DATA),),
    )


def _golden_invalidation_once_full_quantity() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, _ = runtime = await _opened()
        partial = await manager.filled(TRADE_ID, sequence=0, event_ref="fill:tp", quantity=D(3))
        assert partial.remaining_quantity == D(7)
        assert partial.state.state_ver == 1
        event = _invalidated(1, 1)
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        assert len(execution.calls) == len(risk.calls) == 1
        _exit_request(
            execution.calls[0],
            record,
            action=ManageAction.CLOSE,
            reason=ManageReason.PLAN_INVALIDATED,
            quantity=D(7),
            state_ver=1,
        )
        assert execution.calls[0].step.category is ExitCategory.THESIS_INVALIDATED
        assert record.decision is not None
        assert record.decision.cover_quantity == 0
        # The predicate stays TRUE on the next deliveries: one close, never a second.
        again = _invalidated(2, 1)
        record = await manager.handle(again)
        _journalled(runtime, record, again)
        assert await manager.handle(again) == record
        assert len(execution.calls) == len(risk.calls) == 1
        assert [p.command.step.quantity for p in record.pending] == [D(7)]
        closed = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=execution.calls[0].intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                cumulative_filled=D(7),
            ),
        )
        assert closed.closed
        assert closed.remaining_quantity == 0
        assert await manager.handle(_invalidated(3, closed.state.state_ver)) == closed
        assert len(execution.calls) == len(risk.calls) == 1

    _run(scenario)


def test_data_invalidation_fires_once_and_closes_the_full_remaining_quantity() -> None:
    _golden_invalidation_once_full_quantity()


def test_mutant_forgotten_pending_close_turns_the_invalidation_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = PositionManager._prepare

    def forgetful(
        self: PositionManager, record: ManagementRecord, *rest: Any
    ) -> list[manager_module.PendingAction]:
        return original(self, replace(record, pending=()), *rest)

    monkeypatch.setattr(PositionManager, "_prepare", forgetful)
    with pytest.raises(AssertionError):
        _golden_invalidation_once_full_quantity()


# ---------------------------------------------------------------------------------------------
# (6) KS-01 inverse: a trip that stops entries never blocks a REDUCE or a CLOSE
# ---------------------------------------------------------------------------------------------


class _TripGate:
    """A RiskGate double with the kill switch engaged: it classifies each intent with the REAL
    ``risk_evaluate.classify_effect`` and refuses every risk-increasing one with
    RISK.KILL_SWITCH_ACTIVE; reductions pass (INV-20). It is no risk engine and no evidence of
    the engine's own trip handling (that is tests/unit/risk/test_kill_switch.py)."""

    def __init__(self) -> None:
        self.answers: list[GateAnswer] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        effect = risk_evaluate.classify_effect(intent, cast("RiskInputs", None))
        blocked = effect is not IntentEffect.RISK_REDUCING
        verdict = make_verdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=effect,
            decision=VerdictDecision.REJECTED if blocked else VerdictDecision.APPROVED,
            reason_codes=(RiskCode.KILL_SWITCH_ACTIVE,) if blocked else (),
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            reservation_id=None,
        )
        answer = GateAnswer(verdict=verdict, approval=None)
        self.answers.append(answer)
        return answer

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        return await self.evaluate(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        assert prior.verdict.intent_id == intent.intent_id
        return await self.evaluate(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        return FeasibilityAnswer.of((await self.evaluate(intent)).verdict)


async def _tripped() -> tuple[PositionManager, _Clock, _TripGate, _Execution, _Journal]:
    clock, journal, gate = _Clock(), _Journal(), _TripGate()
    execution = _Execution(journal)
    manager = PositionManager(
        clock=clock, risk=gate, execution=execution, journal=journal, stop_interval_ns=INTERVAL_NS
    )
    await manager.open(_trade())
    return manager, clock, gate, execution, journal


def _golden_trip_never_blocks_reductions() -> None:
    async def scenario() -> None:
        # Control: the trip is engaged, the entry of this very trade is refused by the gate.
        manager, clock, gate, execution, journal = await _tripped()
        refused = (await gate.evaluate(_trade().entry)).verdict
        assert refused.decision is VerdictDecision.REJECTED
        assert refused.reason_codes == (RiskCode.KILL_SWITCH_ACTIVE,)
        # CLOSE (the hard time stop) is dispatched while the trip stands.
        clock.now = FILL_NS + HOLD_NS
        record = await manager.handle(_event(kind=EventKind.DEADLINE, mark="100"))
        assert journal.rows[TRADE_ID] == record
        assert len(execution.calls) == 1
        _exit_request(
            execution.calls[0],
            record,
            action=ManageAction.CLOSE,
            reason=ManageReason.TIME_STOP_HIT,
            quantity=D(10),
            state_ver=0,
        )
        assert gate.answers[-1].verdict.decision is VerdictDecision.APPROVED
        assert gate.answers[-1].verdict.effect is IntentEffect.RISK_REDUCING
        # REDUCE (a merged THESIS_INVALIDATED review) is dispatched while the trip stands.
        manager, _, gate, execution, journal = await _tripped()
        directive = ReviewDirective(
            action=ManageAction.REDUCE,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=0,
            stop=None,
            reduce_fraction=D("0.3"),
        )
        record = await manager.handle(
            replace(_event(mark="100"), kind=EventKind.REVIEW, review=directive)
        )
        assert journal.rows[TRADE_ID] == record
        assert len(execution.calls) == 1
        _exit_request(
            execution.calls[0],
            record,
            action=ManageAction.REDUCE,
            reason=ManageReason.REVIEW_INVALIDATED,
            quantity=D(3),
            state_ver=0,
        )
        assert execution.calls[0].intent.reduce_fraction == D("0.3")
        assert gate.answers[-1].verdict.decision is VerdictDecision.APPROVED

    _run(scenario)


def test_engaged_trip_refuses_the_entry_and_never_blocks_a_close_or_a_reduction() -> None:
    _golden_trip_never_blocks_reductions()


def test_mutant_trip_applied_to_reductions_turns_the_ks01_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutant of the classifier: CLOSE and REDUCE count as risk-increasing, so the trip refuses
    them; the manager then refuses the answer (it does not bind a reducing intent) and nothing
    is dispatched."""

    def increasing(_intent: TradeIntent, _inputs: RiskInputs) -> IntentEffect:
        return IntentEffect.RISK_INCREASING

    monkeypatch.setattr(risk_evaluate, "classify_effect", increasing)
    with pytest.raises(ValueError, match="bind this reducing intent"):
        _golden_trip_never_blocks_reductions()


def _golden_refused_close_is_retried_not_latched() -> None:
    """Measured contract of ``_submit``: the only REJECTED the real gate gives a reduction is
    RISK.REDUCE_ONLY_REQUIRED (no valid position to reduce, risk_evaluate.evaluate). The manager
    journals it as terminal without a dispatch and the NEXT event prepares a fresh close."""

    async def scenario() -> None:
        manager, clock, risk, execution, _ = runtime = await _opened()
        clock.now = FILL_NS + HOLD_NS
        risk.reject = True
        event = _event(kind=EventKind.DEADLINE, mark="100")
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        refused_id = risk.calls[0].intent_id
        assert risk.calls[0].action is IntentAction.CLOSE
        assert not execution.calls
        assert not record.pending
        assert record.completed_ids == (refused_id,)
        assert not record.closed
        assert record.remaining_quantity == D(10)
        risk.reject = False
        event = _event(sequence=1, kind=EventKind.DEADLINE, mark="100")
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        assert len(execution.calls) == 1
        assert execution.calls[0].intent.intent_id != refused_id
        _exit_request(
            execution.calls[0],
            record,
            action=ManageAction.CLOSE,
            reason=ManageReason.TIME_STOP_HIT,
            quantity=D(10),
            state_ver=0,
        )

    _run(scenario)


def test_gate_refused_close_is_terminal_without_dispatch_and_retried_on_the_next_event() -> None:
    _golden_refused_close_is_retried_not_latched()


def test_mutant_refused_close_kept_in_flight_turns_the_retry_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = PositionManager._apply

    def latched(
        self: PositionManager, record: ManagementRecord, progress: ExecutionProgress, **rest: Any
    ) -> ManagementRecord:
        if progress.state is DispatchState.REJECTED:
            progress = replace(progress, state=DispatchState.ACKNOWLEDGED)
        return original(self, record, progress, **rest)

    monkeypatch.setattr(PositionManager, "_apply", latched)
    with pytest.raises(AssertionError):
        _golden_refused_close_is_retried_not_latched()


# ---------------------------------------------------------------------------------------------
# (7) AI_NONE: with no review ever delivered, the code exits still dispatch
# ---------------------------------------------------------------------------------------------


def _golden_code_exits_without_any_review() -> None:
    async def scenario() -> None:
        soft_ns = FILL_NS + HOLD_NS // 2
        cases: list[tuple[int, ManagementEvent, ManageReason]] = [
            (soft_ns, _event(kind=EventKind.DEADLINE, mark="100"), ManageReason.TIME_STOP_HIT),
            (
                FUNDING_NS - 1,
                _with(
                    _event(kind=EventKind.FUNDING, mark="100"),
                    funding=funding("0.005", at_ns=FUNDING_NS, following_ns=FUNDING_NS + HOUR_NS),
                ),
                ManageReason.FUNDING_AVOIDANCE,
            ),
            (FILL_NS + HOUR_NS, _invalidated(0, 0), ManageReason.PLAN_INVALIDATED),
        ]
        for now_ns, event, reason in cases:
            assert event.review is None
            runtime = await _opened()
            runtime[1].now = now_ns
            record = await runtime[0].handle(event)
            _journalled(runtime, record, event)
            assert record.decision is not None
            assert record.decision.review is ReviewOutcome.NONE
            assert record.decision.review_requested is None
            assert len(runtime[3].calls) == 1
            _exit_request(
                runtime[3].calls[0],
                record,
                action=ManageAction.CLOSE,
                reason=reason,
                quantity=D(10),
                state_ver=0,
            )
        # The soft time stop is the cause of the first case: one nanosecond earlier it holds.
        runtime = await _opened()
        runtime[1].now = soft_ns - 1
        record = await runtime[0].handle(_event(kind=EventKind.DEADLINE, mark="100"))
        _held(record, runtime)

    _run(scenario)


def test_code_exits_dispatch_when_no_review_is_ever_delivered() -> None:
    _golden_code_exits_without_any_review()


def test_mutant_exit_waiting_for_a_review_turns_the_ai_none_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = PositionManager._prepare

    def waiting(
        self: PositionManager,
        record: ManagementRecord,
        state: ManageState,
        event: ManagementEvent,
        *rest: Any,
    ) -> list[manager_module.PendingAction]:
        return [] if event.review is None else original(self, record, state, event, *rest)

    monkeypatch.setattr(PositionManager, "_prepare", waiting)
    with pytest.raises(AssertionError):
        _golden_code_exits_without_any_review()


# ---------------------------------------------------------------------------------------------
# (9) The exchange trailing order is additional: the fixed stop stays
# ---------------------------------------------------------------------------------------------


def _golden_trail_is_additional_to_the_fixed_stop() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = runtime = await _opened(
            replace(_trade(), profile=make_profile())
        )
        event = _event(mark="100")
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        assert record.decision is not None
        assert record.decision.action_set() == {ManageAction.ADD_TRAIL}
        assert record.decision.stop_after == D(98)  # the decision names the fixed stop
        assert record.decision.cover_quantity == D(10)
        assert len(execution.calls) == 1
        trail = execution.calls[0]
        assert trail.step.action is ManageAction.ADD_TRAIL
        assert trail.step.reason is ManageReason.TRAIL_ADDED
        assert trail.step.stop is None
        assert trail.step.quantity == D(10)
        assert trail.step.activate_price is not None
        assert trail.state_ver == 0
        assert trail.intent.action is IntentAction.MOVE_PROTECTION
        protection = trail.intent.protection
        assert protection is not None
        assert protection.stop is not None
        assert protection.stop.trigger_price == D(98)  # sent WITH the fixed stop, not instead
        assert protection.trailing is not None
        assert protection.trailing.callback_rate == trail.step.callback_rate
        assert protection.trailing.activation_price == trail.step.activate_price
        placed = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=trail.intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_trail=True,
            ),
        )
        assert placed.state.exchange_trail_placed
        assert placed.state.stop == D(98)
        assert placed.trade.profile.stop == D(98)
        # The fixed stop keeps its own life: break-even at 102.5 is a separate request, and the
        # one trailing order is not placed again.
        event = _event(sequence=1, mark="102.5", version=placed.state.state_ver)
        record = await manager.handle(event)
        _journalled(runtime, record, event)
        assert len(execution.calls) == 2
        _stop_request(
            execution.calls[1],
            reason=ManageReason.BREAK_EVEN,
            stop=BREAK_EVEN,
            state_ver=placed.state.state_ver,
        )
        assert execution.calls[1].intent.intent_id != trail.intent.intent_id
        moved = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=execution.calls[1].intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_stop=BREAK_EVEN,
            ),
        )
        assert moved.state.stop == BREAK_EVEN
        assert moved.state.exchange_trail_placed

    _run(scenario)


def test_trailing_order_is_additional_and_the_fixed_stop_stays() -> None:
    _golden_trail_is_additional_to_the_fixed_stop()


def test_mutant_trail_replacing_the_fixed_stop_turns_the_trail_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = manage_eval.trail_placed

    def replacing(state: ManageState) -> ManageState:
        return replace(original(state), stop=D("99.00"))

    monkeypatch.setattr(manager_module, "trail_placed", replacing)
    with pytest.raises(AssertionError):
        _golden_trail_is_additional_to_the_fixed_stop()


# ---------------------------------------------------------------------------------------------
# (10) Guard-owned availability: recovery never retries while Guard owns the symbol
# ---------------------------------------------------------------------------------------------


def _golden_recovery_stands_down_while_guard_owns_the_symbol() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, journal = await _opened()
        execution.lost = True
        with pytest.raises(OSError, match="lost response"):
            await manager.handle(_event())
        command = execution.calls[0]
        intent_id = command.intent.intent_id
        prepared = journal.rows[TRADE_ID].pending[0]
        _stop_request(command, reason=ManageReason.BREAK_EVEN, stop=BREAK_EVEN, state_ver=0)
        execution.lost = False
        owned = await manager.handle(_event(sequence=1, kind=EventKind.PROTECTION_MISSING))
        assert owned.availability is ExecutionAvailability.EMERGENCY
        assert owned.decision is None
        execution.reply = ExecutionProgress(
            intent_id=intent_id, sequence=1, state=DispatchState.NOT_SENT
        )
        # Proven NOT_SENT would allow the same-id retry, but Guard owns the symbol: no dispatch.
        held = await manager.recover(TRADE_ID)
        assert execution.queries == [intent_id]
        assert len(execution.calls) == len(risk.calls) == 1
        assert [p.state for p in held.pending] == [DispatchState.PREPARED]
        assert held.pending == (prepared,)
        assert journal.rows[TRADE_ID] == held
        assert held.availability is ExecutionAvailability.EMERGENCY
        # Guard hands the symbol back: the journalled request is retried once, with its own id.
        back = await manager.handle(_event(sequence=2))
        assert back.availability is ExecutionAvailability.ACTIVE
        assert len(execution.calls) == 1
        current = await manager.recover(TRADE_ID)
        assert execution.queries == [intent_id, intent_id]
        assert execution.calls == [command, command]
        assert risk.calls == [command.intent, command.intent]
        # The same installed reply also answers submit NOT_SENT. It reports no venue effect,
        # so the still-useful decided stop remains durable for explicit later recovery.
        assert current.pending == (
            replace(
                prepared,
                state=DispatchState.NOT_SENT,
                cumulative_filled=D(0),
                progress_sequence=1,
            ),
        )
        assert current.completed_ids == ()
        assert current.state.stop == D(98)
        assert current.remaining_quantity == D(10)
        assert not current.closed
        assert journal.rows[TRADE_ID] == current
        # A separate confirmed protection observation is completion; NOT_SENT alone is not.
        confirmed = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=intent_id,
                sequence=2,
                state=DispatchState.COMPLETED,
                confirmed_stop=BREAK_EVEN,
            ),
        )
        assert confirmed.pending == ()
        assert confirmed.completed_ids == (intent_id,)
        assert confirmed.state.stop == BREAK_EVEN
        assert confirmed.state.state_ver == current.state.state_ver + 1
        assert confirmed.remaining_quantity == D(10)
        assert not confirmed.closed
        assert journal.rows[TRADE_ID] == confirmed
        assert execution.calls == [command, command]
        assert risk.calls == [command.intent, command.intent]

    _run(scenario)


def test_recovery_never_retries_a_request_while_guard_owns_the_symbol() -> None:
    _golden_recovery_stands_down_while_guard_owns_the_symbol()


def test_mutant_acting_during_a_guard_emergency_turns_the_recovery_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = PositionManager._load

    def unaware(self: PositionManager, trade_ref: str) -> ManagementRecord:
        return replace(original(self, trade_ref), availability=ExecutionAvailability.ACTIVE)

    monkeypatch.setattr(PositionManager, "_load", unaware)
    with pytest.raises(AssertionError):
        _golden_recovery_stands_down_while_guard_owns_the_symbol()


# ---------------------------------------------------------------------------------------------
# Must NOT widen: a review's loosening is refused by the merge, never dispatched
# ---------------------------------------------------------------------------------------------


def _golden_review_widening_is_refused_by_the_merge() -> None:
    async def scenario() -> None:
        runtime = await _opened()
        directive = ReviewDirective(
            action=ManageAction.TIGHTEN_STOP,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=0,
            stop=D(97),
            reduce_fraction=None,
        )
        event = replace(_event(mark="100"), kind=EventKind.REVIEW, review=directive)
        record = await runtime[0].handle(event)
        _journalled(runtime, record, event)
        assert record.decision is not None
        assert record.decision.review is ReviewOutcome.NOT_TIGHTER
        assert record.decision.stop_after == D(98)
        _held(record, runtime)
        assert record.state.stop == D(98)

    _run(scenario)


def test_review_widening_is_refused_by_the_merge_and_never_dispatched() -> None:
    _golden_review_widening_is_refused_by_the_merge()


def test_mutant_review_applied_without_merge_turns_the_widening_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unmerged(
        code: ManageDecision,
        review: ReviewDirective | None,
        *,
        profile: ExitProfile,
        state: ManageState,
        **_rest: Any,
    ) -> ManageDecision:
        assert profile.stop == D(98)
        if review is None or review.stop is None:
            return code
        step = ManageStep(
            action=ManageAction.TIGHTEN_STOP,
            reason=ManageReason.REVIEW_TIGHTEN,
            category=review.category,
            style=STYLE_OF[ManageAction.TIGHTEN_STOP],
            stop=review.stop,
            quantity=state.quantity,
            activate_price=None,
            callback_rate=None,
        )
        return replace(
            code, steps=(*code.steps, step), stop_after=review.stop, review=ReviewOutcome.APPLIED
        )

    monkeypatch.setattr(manager_module, "manage_merge", unmerged)
    with pytest.raises(AssertionError):
        _golden_review_widening_is_refused_by_the_merge()


def test_kill_switch_wire_reason_is_explicit() -> None:
    expected: str = "RISK.KILL_SWITCH_ACTIVE"
    assert expected == RiskCode.KILL_SWITCH_ACTIVE
