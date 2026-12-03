"""BT12's bound kernel shell: actual production operands, decisions and clock domains.

These tests prove the available composition, not the missing strategy-input,
financial-update, complete protection, supervisor or whole-phase bindings.
"""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.lab import make_candle, make_job
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.input_support import make_position
from tests.unit.risk.support import TRADE_ID, make_intent
from tests.unit.trigger.support.plans import SYMBOL, T0, cross_up, spec
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_plan import DispatchPlan, PlanFacts, RemainderPolicy, plan_dispatch
from trader_domain.fill_model import (
    ExecutionCosts,
    FillPolicy,
    MarketableOrder,
    marketable_entry_t0,
)
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.lab_vocab import LabLabel
from trader_domain.latency_model import Profile, WritePath, planned_budget
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    DecisionKind,
    LastTrade,
    PlanContext,
    evaluate,
    run_plans,
)
from trader_domain.plan_vocab import AdmittedPlan, PlanAction, admit_plan
from trader_domain.replay_events import AggTradePrint, CandleData, event_order_key
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import AggregateContext, decide
from trader_domain.risk_intent import RiskBook, TimeInForce
from trader_domain.risk_limits import LockScope
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import (
    CapabilityStatus,
    ConditionalStore,
    Tif,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venues import VenueId, venue_of
from trader_lab import runner as runner_module
from trader_lab.job import run_bound_kernels
from trader_lab.runner import (
    AddressedCase,
    BacktestMode,
    BacktestRunner,
    FillWindow,
    KernelOperands,
    ReplayResult,
    RunnerBinding,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

D = Decimal
PROCESSING_DEADLINE = 100


def sample() -> tuple[JobSpec, AggTradePrint, KernelOperands]:
    intent, inputs, limits, state, derived, policy = on_book(entry_case(), RiskBook.BACKTEST)
    intent = intent.model_copy(update={"time_in_force": TimeInForce.IOC})
    now = inputs.now_utc_ns
    job = make_job()
    experiment = job.experiment.model_copy(
        update={"window": TimeWindow(start_ns=now - NS_PER_S, end_ns=now + 3 * 60 * NS_PER_S)}
    )
    job = job.model_copy(update={"experiment": experiment})
    key = intent.instrument_key
    market = inputs.markets[0]
    assert market.last_price is not None
    event = AggTradePrint(
        exchange_ns=now,
        available_ns=now,
        key=key,
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="synthetic-epoch",
        source_ref="synthetic-current-trade",
        seq=1,
        trade_id="original-print-1",
        price=market.last_price,
        quantity=D(1),
        buyer_maker=False,
    )
    scope = VenueScope(book=RiskBook.BACKTEST, venue_id=venue_of(key.segment), segment=key.segment)
    execution = PlanFacts(
        scope=scope,
        capabilities=VenueCapabilities(
            scope=scope,
            gtd=True,
            post_only_tif=Tif.GTX,
            close_position_stop=CapabilityStatus.VERIFIED,
            algo_params_verified=True,
            conditional_store=ConditionalStore.SEPARATE_ALGO,
        ),
        dispatch_key=DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        role=ClientIdRole.MAN,
        revision=0,
        reference_price=market.last_price,
        mark_price=market.last_price,
        liquidation_price=None,
        best_opposite=market.last_price,
        max_slippage_bps=policy.entry_slippage_bps,
        now_utc_ns=now,
        now_mono_ns=NS_PER_S,
        gtd_s=900,
        gtx_ttl_s=900,
        resting_allowed=True,
        remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
        protection_deadline_mono_ns=2 * NS_PER_S,
    )
    return (
        job,
        event,
        KernelOperands(
            intent=intent,
            inputs=inputs,
            limits=limits,
            state=state,
            derived=derived,
            policy=policy,
            aggregate=None,
            execution=execution,
            fill=None,
            deadline_mono_ns=PROCESSING_DEADLINE,
        ),
    )


def shell(
    job: JobSpec,
    operands: KernelOperands,
    *,
    mode: BacktestMode = BacktestMode.REFERENCE,
    processing_clock: ManualClock | None = None,
    cancelled: Callable[[], bool] | None = None,
    deadline_utc_ns: int | None = None,
    bar_capacity: int = 60,
) -> BacktestRunner:
    assert operands.intent.sizing is not None
    return BacktestRunner(
        job,
        mode,
        ManualClock(0) if processing_clock is None else processing_clock,
        bar_capacity=bar_capacity,
        reference_risk_fraction=D(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        cancelled=cancelled,
        deadline_utc_ns=deadline_utc_ns,
    )


def execute(job: JobSpec, event: AggTradePrint, operands: KernelOperands) -> ReplayResult:
    return run_bound_kernels(
        shell(job, operands), ((event,),), (AddressedCase(event_order_key(event), operands),)
    )


def window(operands: KernelOperands, price: Decimal) -> FillWindow:
    minute_ns = 60 * NS_PER_S
    opened_ns = (operands.inputs.now_utc_ns // minute_ns + 1) * minute_ns
    candle = replace(
        make_candle(),
        open_time_ms=opened_ns // NS_PER_MS,
        close_time_ms=(opened_ns + minute_ns) // NS_PER_MS - 1,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=D(100),
        quote_volume=price * D(100),
        taker_buy_volume=D(50),
        taker_buy_quote_volume=price * D(50),
    )
    from trader_domain.fill_model import Listing  # noqa: PLC0415 -- Fixture construction only.

    return FillWindow(
        trades=(CandleData.from_candle(candle),),
        prints=(),
        listing=Listing(0, None),
        costs=ExecutionCosts(D(0), D(0), D(0)),
        policy=FillPolicy(
            D("0.01"),
            1,
            2,
            planned_budget(version="latency-v1", profile=Profile.BASE, path=WritePath.FRESH),
            planned_budget(version="latency-v1", profile=Profile.STRESS, path=WritePath.FRESH),
        ),
        impact_bps=None,
    )


def test_bound_shell_preserves_real_risk_dispatch_and_fill_kernel_results() -> None:
    job, event, operands = sample()
    future = window(operands, event.price)
    operands = replace(operands, fill=future)
    expected = decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )
    assert expected.approval is not None
    expected_dispatch = plan_dispatch(
        expected.approval,
        operands.inputs.instruments[0],
        replace(
            operands.execution,
            liquidation_price=expected.verdict.liq_price_estimate,
            liquidation_status=LiquidationStatus.NONE
            if expected.verdict.liq_price_estimate is None
            else LiquidationStatus.PRICE,
        ),
    )
    assert isinstance(expected_dispatch, DispatchPlan)
    expected_fill = marketable_entry_t0(
        MarketableOrder(
            expected_dispatch.request.side,
            expected_dispatch.request.quantity,
            event.available_ns,
            operands.execution.reference_price,
        ),
        trades=future.trades,
        listing=future.listing,
        costs=future.costs,
        policy=future.policy,
    )
    result = execute(job, event, operands)
    assert result.cases[0].answer == expected
    assert result.cases[0].dispatch == expected_dispatch
    assert result.cases[0].entry_match == expected_fill
    assert result.cases[0].entry_match is not None
    assert result.cases[0].entry_match.base.fills[0].price == event.price
    assert result.cases[0].entry_match.base.fills[0].match_ns > event.available_ns
    assert RunnerBinding.FINANCIAL_UPDATES in result.remaining_bindings
    assert RunnerBinding.PLAN_TO_INTENT in result.remaining_bindings


def test_future_execution_prices_cannot_change_the_current_risk_size() -> None:
    job, event, operands = sample()
    ordinary = execute(job, event, replace(operands, fill=window(operands, event.price)))
    gap = execute(job, event, replace(operands, fill=window(operands, event.price * 2)))
    assert ordinary.cases[0].answer.approval is not None
    assert ordinary.cases[0].answer == gap.cases[0].answer
    assert ordinary.cases[0].entry_match is not None
    assert gap.cases[0].entry_match is None
    assert gap.cases[0].execution_gap == "FM2_DISPATCH_LIMIT_BINDING_MISSING"


def test_risk_refusal_cannot_reach_dispatch_or_the_matcher() -> None:
    job, event, operands = sample()
    result = execute(job, event, replace(operands, limits=None, fill=window(operands, event.price)))
    assert result.cases[0].answer.verdict.decision is VerdictDecision.REJECTED
    assert result.cases[0].answer.approval is None
    assert result.cases[0].dispatch is None
    assert result.cases[0].entry_match is None


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.LIVE, RiskBook.SIMULATION])
def test_kernel_shell_rejects_an_external_book(book: RiskBook) -> None:
    job, event, operands = sample()
    external = replace(operands, intent=operands.intent.model_copy(update={"book": book}))
    with pytest.raises(ValueError, match="BACKTEST only"):
        execute(job, event, external)


def test_future_account_equity_and_durable_history_are_refused() -> None:
    job, event, operands = sample()
    account = operands.inputs.accounts[0]
    for update in ({"as_of_utc_ns": event.available_ns + 1}, {"durable": True}):
        inputs = operands.inputs.model_copy(
            update={"accounts": (account.model_copy(update=update),)}
        )
        with pytest.raises(ValueError, match="EPHEMERAL"):
            execute(job, event, replace(operands, inputs=inputs))


def test_reference_mode_preserves_its_configured_fraction_and_isolated_book() -> None:
    job, event, operands = sample()
    configured = BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        ManualClock(0),
        bar_capacity=60,
        reference_risk_fraction=D("0.5"),
        deadline_mono_ns=PROCESSING_DEADLINE,
    )
    with pytest.raises(ValueError, match="configured reference"):
        configured.replay(((event,),), (AddressedCase(event_order_key(event), operands),))
    position = make_position(symbol="ETHUSDT")
    account = operands.inputs.accounts[0].model_copy(update={"positions": (position,)})
    inputs = operands.inputs.model_copy(update={"accounts": (account,)})
    with pytest.raises(ValueError, match="isolated instrument"):
        execute(job, event, replace(operands, inputs=inputs))


def test_book_mode_uses_original_aggregate_operands_in_the_real_risk_engine() -> None:
    job, event, operands = sample()
    assert operands.state is not None
    aggregate = AggregateContext(
        policy=AggregatePolicy(
            one_venue_per_underlying=True,
            lock_scope=LockScope.UNDERLYING,
            trading_enabled=dict.fromkeys(VenueId, True),
        ),
        venues=(VenueId.BINANCE,),
        states=(
            operands.state,
            RiskState.start(
                book=RiskBook.BACKTEST,
                scope=RiskScope.aggregate(),
                equity=D(10_000),
                durable=False,
                now_ns=event.available_ns,
            ),
        ),
    )
    operands = replace(operands, aggregate=aggregate)
    expected = decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
        aggregate=aggregate,
    )
    actual = shell(job, operands, mode=BacktestMode.BOOK).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    assert actual.cases[0].answer == expected
    assert RunnerBinding.BOOK_RANKING in actual.remaining_bindings
    with pytest.raises(ValueError, match="aggregate risk context"):
        shell(job, operands, mode=BacktestMode.BOOK).replay(
            ((event,),), (AddressedCase(event_order_key(event), replace(operands, aggregate=None)),)
        )


def test_original_exchange_and_monotonic_coordinates_are_required() -> None:
    job, event, operands = sample()
    wrong = replace(operands.execution, now_mono_ns=operands.execution.now_mono_ns + 1)
    with pytest.raises(ValueError, match="original clock domains"):
        execute(job, event, replace(operands, execution=wrong))
    wrong_inputs = operands.inputs.model_copy(update={"now_utc_ns": event.available_ns + 1})
    with pytest.raises(ValueError, match="original current replay"):
        execute(job, event, replace(operands, inputs=wrong_inputs))


def test_deadline_retains_a_completed_real_risk_result_and_stops_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands = sample()
    processing = ManualClock(0)
    original = decide

    def complete_then_expire(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        processing.advance_ns(PROCESSING_DEADLINE)
        return result

    monkeypatch.setattr(runner_module, "decide", complete_then_expire)
    with pytest.raises(RunnerDeadlineError) as caught:
        shell(job, operands, processing_clock=processing).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )
    assert len(caught.value.completed) == 1
    assert caught.value.completed[0].answer.approval is not None
    assert caught.value.completed[0].dispatch is None


def test_recorded_plan_replay_uses_the_original_expiry_and_decision_kernel() -> None:
    job, _, operands = sample()
    admitted = admit_plan(spec((cross_up("2000"),), action=PlanAction.REDUCE))
    assert isinstance(admitted, AdmittedPlan)
    context = PlanContext(
        AdaptCell(CellState.ON, "synthetic-adapt"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    ordinary = (
        LastTrade(0, T0, T0, SYMBOL, D(1999)),
        LastTrade(1, T0 + 1, T0 + 1, SYMBOL, D(2001)),
    )
    contexts = {admitted.plan_id: context}
    replayed = shell(job, operands).replay_recorded_plans((admitted,), ordinary, contexts)
    assert replayed.label == "PLAN_REPLAY"
    assert replayed.decisions == run_plans((admitted,), ordinary, contexts)
    assert replayed.decisions[-1].kind is DecisionKind.FIRE
    until = admitted.spec.valid_until_ms
    expired = (*ordinary[:1], LastTrade(1, until - 1, until, SYMBOL, D(2001)))
    replayed = shell(job, operands).replay_recorded_plans((admitted,), expired, contexts)
    assert tuple(row.kind for row in replayed.decisions) == (DecisionKind.EXPIRE,)


def test_recorded_event_stream_stops_at_the_next_expired_processing_boundary() -> None:
    job, _, operands = sample()
    processing = ManualClock(0)
    pulled: list[int] = []

    def events() -> Any:
        for sequence in range(3):
            pulled.append(sequence)
            yield LastTrade(sequence, T0 + sequence, T0 + sequence, SYMBOL, D(1999))
            processing.advance_ns(PROCESSING_DEADLINE)

    with pytest.raises(RunnerDeadlineError):
        shell(job, operands, processing_clock=processing).replay_recorded_plans((), events(), {})
    # A producer can advance time while next() is in progress. Its returned
    # event is rejected before the production kernel sees it; no third pull.
    assert pulled == [0, 1]


def test_recorded_stream_expiry_retains_a_genuine_completed_fire() -> None:
    job, _, operands = sample()
    processing = ManualClock(0)
    admitted = admit_plan(spec((cross_up("2000"),), action=PlanAction.REDUCE))
    assert isinstance(admitted, AdmittedPlan)
    context = PlanContext(
        AdaptCell(CellState.ON, "synthetic-adapt"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    prefix = (
        LastTrade(0, T0, T0, SYMBOL, D(1999)),
        LastTrade(1, T0 + 1, T0 + 1, SYMBOL, D(2001)),
    )
    contexts = {admitted.plan_id: context}
    expected = run_plans((admitted,), prefix, contexts)
    assert tuple(row.kind for row in expected) == (DecisionKind.FIRE,)
    pulled: list[int] = []

    def events() -> Any:
        for event in prefix:
            pulled.append(event.seq)
            yield event
        processing.advance_ns(PROCESSING_DEADLINE)
        pulled.append(2)
        yield LastTrade(2, T0 + 2, T0 + 2, SYMBOL, D(2002))
        pulled.append(3)
        yield LastTrade(3, T0 + 3, T0 + 3, SYMBOL, D(2003))

    with pytest.raises(RunnerDeadlineError) as caught:
        shell(job, operands, processing_clock=processing).replay_recorded_plans(
            (admitted,), events(), contexts
        )
    assert caught.value.recorded is not None
    assert caught.value.recorded.label == "PLAN_REPLAY"
    assert caught.value.recorded.decisions == expected
    assert pulled == [0, 1, 2]


def test_recorded_evaluation_expiry_keeps_completed_decision_before_the_next_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, _, operands = sample()
    processing = ManualClock(0)
    base = spec((cross_up("2000"),), action=PlanAction.REDUCE)
    admitted = (admit_plan(base), admit_plan(replace(base, lineage_id="lin_other")))
    assert all(isinstance(plan, AdmittedPlan) for plan in admitted)
    plans = tuple(
        sorted(
            (plan for plan in admitted if isinstance(plan, AdmittedPlan)),
            key=lambda plan: plan.plan_id,
        )
    )
    context = PlanContext(
        AdaptCell(CellState.ON, "synthetic-adapt"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    contexts = {plan.plan_id: context for plan in plans}
    events = (
        LastTrade(0, T0, T0, SYMBOL, D(1999)),
        LastTrade(1, T0 + 1, T0 + 1, SYMBOL, D(2001)),
    )
    expected = run_plans(plans[:1], events, contexts)
    assert tuple(row.kind for row in expected) == (DecisionKind.FIRE,)
    evaluated: list[tuple[int, str]] = []

    def evaluate_then_expire(*args: Any, **kwargs: Any) -> Any:
        result = evaluate(*args, **kwargs)
        evaluated.append((args[3].seq, args[0].plan_id))
        if result.outcome is DecisionKind.FIRE:
            processing.advance_ns(PROCESSING_DEADLINE)
        return result

    monkeypatch.setattr(runner_module, "evaluate", evaluate_then_expire)
    with pytest.raises(RunnerDeadlineError) as caught:
        shell(job, operands, processing_clock=processing).replay_recorded_plans(
            plans, events, contexts
        )
    assert caught.value.recorded is not None
    assert caught.value.recorded.decisions == expected
    assert evaluated == [(0, plans[0].plan_id), (0, plans[1].plan_id), (1, plans[0].plan_id)]


def test_final_unaddressed_ingestion_cannot_return_success_after_processing_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands = sample()
    processing = ManualClock(0)
    original = ReplayMarketFacts.ingest

    def ingest_then_expire(self: Any, value: Any) -> None:
        original(self, value)
        processing.advance_ns(PROCESSING_DEADLINE)

    monkeypatch.setattr(ReplayMarketFacts, "ingest", ingest_then_expire)
    with pytest.raises(RunnerDeadlineError) as caught:
        shell(job, operands, processing_clock=processing).replay(((event,),), ())
    assert caught.value.completed == ()


def test_final_unaddressed_ingestion_retains_an_earlier_completed_kernel_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands = sample()
    processing = ManualClock(0)
    final = event.model_copy(
        update={
            "seq": event.seq + 1,
            "exchange_ns": event.exchange_ns + 1,
            "available_ns": event.available_ns + 1,
        }
    )
    original = ReplayMarketFacts.ingest

    def ingest_then_expire(self: Any, value: Any) -> None:
        original(self, value)
        if value.seq == final.seq:
            processing.advance_ns(PROCESSING_DEADLINE)

    monkeypatch.setattr(ReplayMarketFacts, "ingest", ingest_then_expire)
    with pytest.raises(RunnerDeadlineError) as caught:
        shell(job, operands, processing_clock=processing).replay(
            ((event, final),), (AddressedCase(event_order_key(event), operands),)
        )
    assert len(caught.value.completed) == 1
    assert caught.value.completed[0].event_key == event_order_key(event)
    assert caught.value.completed[0].answer == decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )


def test_real_cancellation_preserves_completed_result_without_changing_a_clock() -> None:
    job, event, operands = sample()
    processing = ManualClock(0)
    requested = False
    pulled: list[int] = []

    def events() -> Any:
        nonlocal requested
        pulled.append(event.seq)
        yield event
        requested = True
        pulled.append(event.seq + 1)
        yield event.model_copy(
            update={
                "seq": event.seq + 1,
                "exchange_ns": event.exchange_ns + 1,
                "available_ns": event.available_ns + 1,
            }
        )
        pulled.append(event.seq + 2)

    with pytest.raises(RunnerCancelledError) as caught:
        shell(job, operands, processing_clock=processing, cancelled=lambda: requested).replay(
            (events(),), (AddressedCase(event_order_key(event), operands),)
        )
    assert processing.monotonic_ns() == 0
    assert len(caught.value.completed) == 1
    assert caught.value.completed[0].event_key == event_order_key(event)
    assert pulled == [event.seq, event.seq + 1]


def test_ordinary_source_failure_keeps_completed_result_and_original_exception() -> None:
    job, event, operands = sample()
    cause = OSError("recorded source became unavailable")

    def events() -> Any:
        yield event
        raise cause

    with pytest.raises(RunnerExecutionError) as caught:
        shell(job, operands).replay((events(),), (AddressedCase(event_order_key(event), operands),))
    assert caught.value.cause is cause
    assert caught.value.__cause__ is cause
    assert len(caught.value.completed) == 1
    assert caught.value.completed[0].event_key == event_order_key(event)


def test_dispatch_failure_retains_the_actual_completed_risk_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands = sample()
    cause = OSError("dispatch projection unavailable")

    def fail_dispatch(*_args: Any, **_kwargs: Any) -> Any:
        raise cause

    monkeypatch.setattr(runner_module, "plan_dispatch", fail_dispatch)
    with pytest.raises(RunnerExecutionError) as caught:
        execute(job, event, operands)
    assert caught.value.cause is cause
    assert caught.value.__cause__ is cause
    assert len(caught.value.completed) == 1
    assert caught.value.completed[0].answer == decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )
    assert caught.value.completed[0].dispatch is None


def test_recorded_source_failure_retains_actual_fire_and_original_exception() -> None:
    job, _, operands = sample()
    admitted = admit_plan(spec((cross_up("2000"),), action=PlanAction.REDUCE))
    assert isinstance(admitted, AdmittedPlan)
    context = PlanContext(
        AdaptCell(CellState.ON, "synthetic-adapt"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    prefix = (
        LastTrade(0, T0, T0, SYMBOL, D(1999)),
        LastTrade(1, T0 + 1, T0 + 1, SYMBOL, D(2001)),
    )
    cause = OSError("recorded trigger stream unavailable")

    def events() -> Any:
        yield from prefix
        raise cause

    with pytest.raises(RunnerExecutionError) as caught:
        shell(job, operands).replay_recorded_plans(
            (admitted,), events(), {admitted.plan_id: context}
        )
    assert caught.value.cause is cause
    assert caught.value.recorded is not None
    assert caught.value.recorded.decisions == run_plans(
        (admitted,), prefix, {admitted.plan_id: context}
    )
    assert caught.value.recorded.decisions[-1].kind is DecisionKind.FIRE


def test_recorded_cancellation_retains_actual_fire_without_a_timeout() -> None:
    job, _, operands = sample()
    processing = ManualClock(0)
    requested = False
    admitted = admit_plan(spec((cross_up("2000"),), action=PlanAction.REDUCE))
    assert isinstance(admitted, AdmittedPlan)
    context = PlanContext(
        AdaptCell(CellState.ON, "synthetic-adapt"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    prefix = (
        LastTrade(0, T0, T0, SYMBOL, D(1999)),
        LastTrade(1, T0 + 1, T0 + 1, SYMBOL, D(2001)),
    )

    def events() -> Any:
        nonlocal requested
        yield from prefix
        requested = True
        yield LastTrade(2, T0 + 2, T0 + 2, SYMBOL, D(2002))

    with pytest.raises(RunnerCancelledError) as caught:
        shell(
            job, operands, processing_clock=processing, cancelled=lambda: requested
        ).replay_recorded_plans((admitted,), events(), {admitted.plan_id: context})
    assert processing.monotonic_ns() == 0
    assert caught.value.recorded is not None
    assert caught.value.recorded.decisions == run_plans(
        (admitted,), prefix, {admitted.plan_id: context}
    )
    assert caught.value.recorded.decisions[-1].kind is DecisionKind.FIRE


@pytest.mark.parametrize("clock_step", ["UTC_FORWARD", "UTC_BACKWARD_MONO_EXPIRED"])
def test_original_utc_lifetime_and_current_monotonic_budget_both_retain_results(
    clock_step: str,
) -> None:
    job, event, operands = sample()
    processing = ManualClock(0)
    original_utc_deadline = 2 * PROCESSING_DEADLINE

    def events() -> Any:
        yield event
        if clock_step == "UTC_FORWARD":
            processing.step_utc_ns(original_utc_deadline)
        else:
            processing.advance_ns(PROCESSING_DEADLINE)
            processing.step_utc_ns(-PROCESSING_DEADLINE)
        yield event.model_copy(
            update={
                "seq": event.seq + 1,
                "exchange_ns": event.exchange_ns + 1,
                "available_ns": event.available_ns + 1,
            }
        )

    runner = shell(
        job, operands, processing_clock=processing, deadline_utc_ns=original_utc_deadline
    )
    with pytest.raises(RunnerDeadlineError) as caught:
        runner.replay((events(),), (AddressedCase(event_order_key(event), operands),))
    assert runner.deadline_utc_ns == original_utc_deadline
    assert runner.deadline_mono_ns == PROCESSING_DEADLINE
    assert len(caught.value.completed) == 1


def test_replay_consumes_real_addressed_events_once_and_keeps_missing_bindings_open() -> None:
    job, event, operands = sample()
    native = shell(job, operands)
    result = native.replay(((event,),), (AddressedCase(event_order_key(event), operands),))
    assert result.events_consumed == 1
    assert native.clock.now_utc_ns() == event.available_ns
    assert result.cases[0].event_key == event_order_key(event)
    assert result.remaining_bindings == (
        RunnerBinding.PLAN_TO_INTENT,
        RunnerBinding.REPLAY_STATISTICS,
        RunnerBinding.FINANCIAL_UPDATES,
        RunnerBinding.FULL_FM2,
    )
    with pytest.raises(ValueError, match="single-use"):
        native.replay(((event,),), ())


def test_proxy_assumption_labels_are_not_silently_dropped() -> None:
    job, event, operands = sample()
    from trader_domain.risk_inputs import LiquiditySource  # noqa: PLC0415 -- One input variation.

    market = operands.inputs.markets[0]
    liquidity = market.liquidity.model_copy(update={"source": LiquiditySource.LIQUIDITY_PROXY})
    inputs = operands.inputs.model_copy(
        update={"markets": (market.model_copy(update={"liquidity": liquidity}),)}
    )
    with pytest.raises(ValueError, match="explicit result-context labels"):
        execute(job, event, replace(operands, inputs=inputs))
    context = job.context.model_copy(
        update={"labels": (LabLabel.ESTIMATE, LabLabel.LIQUIDITY_PROXY)}
    )
    result = execute(
        job.model_copy(update={"context": context}), event, replace(operands, inputs=inputs)
    )
    assert result.cases[0].labels == (LabLabel.LIQUIDITY_PROXY,)


def test_losing_add_is_refused_by_the_existing_no_martingale_engine() -> None:
    job, event, operands = sample()
    intent = make_intent(
        book="BACKTEST",
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        action="ADD",
        trade_ref=TRADE_ID,
        leg=1,
        time_in_force="IOC",
        sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
    )
    account = operands.inputs.accounts[0].model_copy(update={"positions": (make_position(),)})
    inputs = operands.inputs.model_copy(update={"accounts": (account,)})
    operands = replace(
        operands,
        intent=intent,
        inputs=inputs,
        execution=replace(
            operands.execution,
            dispatch_key=DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        ),
    )
    result = execute(job, event, operands)
    assert result.cases[0].answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.INV_NO_MARTINGALE in result.cases[0].answer.verdict.reason_codes
    assert result.cases[0].entry_match is None
