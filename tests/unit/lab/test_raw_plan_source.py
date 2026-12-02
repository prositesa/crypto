"""Generate FIRE from actual raw events and original features, without saved risk cases."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_recorded_job import decode, packet
from tests.unit.trigger.support.plans import pred, spec
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.plan_eval import (
    DecisionKind,
    Evaluation,
    FactName,
    FactUpdate,
    GuardUpdate,
    PlanContext,
    PlanState,
    TriggerEvent,
    TriggerTape,
    evaluate,
    run_plans,
)
from trader_domain.plan_vocab import (
    AdmittedPlan,
    BarFrame,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
    admit_plan,
)
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_lab import plan_source as source_module
from trader_lab.plan_source import (
    NativeReferenceBinding,
    OriginalFeatureAtBoundary,
    RawPlanSource,
    replay_raw_plan_sources,
)
from trader_lab.runner import BacktestMode, BacktestRunner, RunnerDeadlineError


def source_case(
    *, features: bool = True
) -> tuple[RawPlanSource, BacktestRunner, tuple[tuple[ReplayEvent, ...], ...]]:
    value, operands = packet()
    original = decode(value)
    assert operands.intent.sizing is not None
    runner = BacktestRunner(
        value.job,
        BacktestMode.REFERENCE,
        ManualClock(0),
        bar_capacity=60,
        reference_risk_fraction=Decimal(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
    )
    first = original.streams[0][0]
    original_features = (
        tuple(
            OriginalFeatureAtBoundary(
                event_order_key(first),
                f"synthetic-original-feature-{event.seq}",
                event.receipt_ms * NS_PER_MS,
                event,
            )
            for event in original.triggers
            if isinstance(event, GuardUpdate) and event.receipt_ms is not None
        )
        if features
        else ()
    )
    source = RawPlanSource(
        value.job,
        runner.clock,
        bar_capacity=60,
        plans=original.plans,
        contexts=original.contexts,
        bindings=(NativeReferenceBinding(first.key, original.plans[0].spec.symbol),),
        features=original_features,
        max_events=2,
        max_projections=16,
        checkpoint=runner.checkpoint,
    )
    # The source takes only raw streams plus original feature/context operands.
    # No recorded FIRE, risk case, expected answer or prebuilt TradeIntent enters it.
    return source, runner, original.streams


def test_raw_source_derives_real_fire_and_preserves_native_identity_and_clock_domains() -> None:
    source, _, streams = source_case()
    result = replay_raw_plan_sources(source, streams)
    assert result.events_consumed == 2
    assert len(result.fires) == 1
    fire = result.fires[0]
    raw = streams[0][-1]
    assert fire.projection.raw_event == raw
    assert fire.projection.original_feature is None
    assert fire.projection.replay_boundary == event_order_key(raw)
    assert fire.projection.trigger.exch_ms == raw.exchange_ns // NS_PER_MS
    assert fire.projection.trigger.receipt_ms == raw.available_ns // NS_PER_MS
    assert fire.occurrence == 1
    assert result.decisions == run_plans(
        source.plans,
        (row.trigger for row in result.projections),
        source.contexts,
    )
    assert tuple(row.trigger.seq for row in result.projections) == tuple(
        range(len(result.projections))
    )


def test_missing_quality_features_keep_original_guard_unknown_without_fabricating_fire() -> None:
    source, _, streams = source_case(features=False)
    result = replay_raw_plan_sources(source, streams)
    assert not result.fires
    assert not any(row.kind is DecisionKind.FIRE for row in result.decisions)
    assert all(row.original_feature is None for row in result.projections)


def test_processing_expiry_after_actual_evaluation_retains_its_completed_generated_fire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, runner, streams = source_case()

    def after_evaluate(
        plan: AdmittedPlan,
        state: PlanState,
        tape: TriggerTape,
        event: TriggerEvent,
        context: PlanContext,
    ) -> Evaluation:
        actual = evaluate(plan, state, tape, event, context)
        if any(row.kind is DecisionKind.FIRE for row in actual.decisions):
            assert isinstance(runner.processing_clock, ManualClock)
            runner.processing_clock.advance_ns(PROCESSING_DEADLINE)
        return actual

    monkeypatch.setattr(source_module, "evaluate", after_evaluate)
    with pytest.raises(RunnerDeadlineError):
        replay_raw_plan_sources(source, streams)
    retained = source.snapshot()
    assert len(retained.fires) == 1
    assert retained.fires[0].decision.kind is DecisionKind.FIRE
    assert retained.events_consumed == 2


def test_late_feature_cannot_fire_after_exclusive_expiry_by_reusing_its_old_receipt() -> None:
    value, operands = packet()
    original = decode(value)
    base = original.streams[0][-1]
    assert isinstance(base, AggTradePrint)
    expires_ms = base.available_ns // NS_PER_MS + 10_000
    plan = admit_plan(
        replace(
            spec(
                (
                    pred(
                        PredicateKind.RETURN,
                        PredicateOp.GE,
                        "100",
                        PredicateUnit.BPS,
                        source=PriceSource.LAST,
                        window_s=1,
                    ),
                    pred(PredicateKind.OI_CHANGE, PredicateOp.GE, "0.5", PredicateUnit.FRACTION),
                ),
                created=expires_ms - 60_000,
                activated=expires_ms - 60_000,
                until=expires_ms,
            ),
            symbol=original.plans[0].spec.symbol,
        )
    )
    assert isinstance(plan, AdmittedPlan)
    raw = tuple(
        base.model_copy(
            update={
                "seq": index + 1,
                "trade_id": f"synthetic-late-publication-{index}",
                "exchange_ns": stamp * NS_PER_MS,
                "available_ns": stamp * NS_PER_MS,
                "price": base.price if index < 2 else base.price * Decimal("1.02"),
            }
        )
        for index, stamp in enumerate(
            (expires_ms - 3000, expires_ms - 2000, expires_ms - 1000, expires_ms + 1)
        )
    )
    guards = tuple(
        OriginalFeatureAtBoundary(
            event_order_key(raw[0]),
            f"synthetic-native-guard-{event.seq}",
            raw[0].available_ns,
            replace(event, exch_ms=expires_ms - 3000, receipt_ms=expires_ms - 3000),
        )
        for event in original.triggers
        if isinstance(event, GuardUpdate)
    )
    false_fact = FactUpdate(
        100,
        expires_ms - 3000,
        expires_ms - 3000,
        plan.spec.symbol,
        FactName.OI_CHANGE,
        BarFrame.NONE,
        0,
        Decimal(0),
        PredicateUnit.FRACTION,
    )
    late_fact = replace(
        false_fact,
        seq=101,
        exch_ms=expires_ms - 1000,
        receipt_ms=expires_ms - 1000,
        value=Decimal(1),
    )
    assert operands.intent.sizing is not None
    runner = BacktestRunner(
        value.job,
        BacktestMode.REFERENCE,
        ManualClock(0),
        bar_capacity=60,
        reference_risk_fraction=Decimal(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
    )
    source = RawPlanSource(
        value.job,
        runner.clock,
        bar_capacity=60,
        plans=(plan,),
        contexts={plan.plan_id: original.contexts[original.plans[0].plan_id]},
        bindings=(NativeReferenceBinding(base.key, plan.spec.symbol),),
        features=(
            *guards,
            OriginalFeatureAtBoundary(
                event_order_key(raw[0]),
                "synthetic-native-false-fact",
                raw[0].available_ns,
                false_fact,
            ),
            OriginalFeatureAtBoundary(
                event_order_key(raw[-1]),
                "synthetic-late-native-fact",
                raw[-1].available_ns,
                late_fact,
            ),
        ),
        max_events=4,
        max_projections=16,
        checkpoint=runner.checkpoint,
    )
    result = replay_raw_plan_sources(source, (raw,))
    assert not result.fires
    assert any(row.kind is DecisionKind.EXPIRE for row in result.decisions)
    projected = next(row for row in result.projections if row.original_feature == late_fact)
    assert projected.trigger.receipt_ms == late_fact.receipt_ms
    assert projected.trigger.exch_ms == late_fact.exch_ms
    timer = next(row for row in result.projections if row.source_kind == "REPLAY_CLOCK")
    assert timer.trigger.exch_ms == raw[-1].available_ns // NS_PER_MS
    assert timer.trigger.receipt_ms is None
    # The original evaluator demonstrates the measured old dispatch ordering:
    # absent the current-clock publication, the late fact can create the edge.
    control = run_plans(
        (plan,),
        (row.trigger for row in result.projections if row.source_kind != "REPLAY_CLOCK"),
        source.contexts,
    )
    assert any(row.kind is DecisionKind.FIRE for row in control)
