"""Warm actual raw history before fresh original RuleBook/CRP3 materialization."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.lab import FAMILY, make_candle, make_job
from tests.unit.lab.test_rule_prepare import RULE_BYTES, ObservedCoverage
from tests.unit.learn.test_adapt import changed, manifest, version
from tests.unit.trigger.support.plans import SYMBOL, spec
from trader.learn.lab.prepare import prepare_backtest_rule
from trader.plans.rules import RuleBook
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.learn_adapt import AdaptationSet, ParamValue
from trader_domain.plan_eval import AdaptCell, BarUpdate, CellState, CoverageFacts, PlanContext, Tri
from trader_domain.plan_records import RuleRecord, RuleRequest
from trader_domain.plan_vocab import BarFrame, PlanOrigin
from trader_domain.replay_events import BarClosed, CandleData
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.rule_specs import CRP3_LINEAGE, Crp3RuleSpec, crp3_k_f_spec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.venues import InstrumentKey
from trader_lab.plan_source import NativeReferenceBinding, PreparedCrp3Binding, RawPlanSource

HOURS = 61
MINUTES = HOURS * Timeframe.H1.one_minute_bars
KEY = InstrumentKey(ContractVenue.USD_M, SYMBOL)


def warmed_rule_source() -> tuple[RawPlanSource, JobSpec, AdaptationSet, RuleRequest, RuleBook]:
    registration = crp3_k_f_spec(frequency_proxy=False)
    selected = changed(
        version(),
        lineage_id=CRP3_LINEAGE,
        params=(
            ParamValue(name="k_f", value=Decimal("0.25")),
            ParamValue(name="n", value=Decimal(20)),
        ),
    )
    original_manifest = manifest()
    adaptation = changed(
        original_manifest,
        champions=(changed(original_manifest.champions[0], lineage_id=CRP3_LINEAGE),),
        cells=(
            changed(
                original_manifest.cells[0],
                cell=changed(original_manifest.cells[0].cell, lineage_id=CRP3_LINEAGE),
            ),
        ),
    )
    available_ms = HOURS * Timeframe.H1.milliseconds
    request = RuleRequest(
        origin_id="synthetic-original-setup-after-history",
        book=RiskBook.BACKTEST,
        plan=replace(
            spec(
                origin=PlanOrigin.RULE,
                created=available_ms,
                activated=available_ms,
                until=available_ms + Timeframe.H1.milliseconds,
            ),
            lineage_id=CRP3_LINEAGE,
            rv=selected.rule_version_id,
        ),
        version=selected,
        registrations=(registration,),
        cell=adaptation.cells[0].cell,
        family="CRYPTO",
        cluster="L1",
    )
    base = make_job()
    job = changed(
        base,
        parameters_sha256=content_hash(selected.params),
        experiment=changed(
            base.experiment,
            rule_spec_sha256=sha256(RULE_BYTES).hexdigest(),
            param_spec_sha256=content_hash(request.registrations),
            window=TimeWindow(
                start_ns=0,
                end_ns=(available_ms + 2 * Timeframe.H1.milliseconds) * NS_PER_MS,
            ),
        ),
    )
    clock = ReplayClock(0)
    source = RawPlanSource(
        job,
        clock,
        bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars,
        plans=(),
        contexts={},
        bindings=(NativeReferenceBinding(KEY, SYMBOL, (Timeframe.H1,)),),
        features=(),
        max_events=MINUTES,
        # One native projection per minute, one per completed original hour, one clock admission.
        max_projections=MINUTES + HOURS + 1,
        max_rule_observations=1,
        max_plans=1,
        checkpoint=lambda: None,
    )
    bars: list[BarClosed] = []
    for index in range(MINUTES):
        opening = index * Timeframe.M1.milliseconds
        final = index == MINUTES - 1
        candle = replace(
            make_candle(),
            symbol=SYMBOL,
            open_time_ms=opening,
            close_time_ms=opening + Timeframe.M1.milliseconds - 1,
            high=Decimal(103) if final else Decimal(101),
            low=Decimal(99),
            close=Decimal("101.55") if final else Decimal(100),
        )
        bars.append(
            BarClosed(
                exchange_ns=candle.close_time_ms * NS_PER_MS,
                available_ns=(candle.close_time_ms + 1) * NS_PER_MS,
                key=KEY,
                family=FAMILY,
                epoch_id="synthetic-original-epoch",
                source_ref="synthetic-original-minute-bars",
                seq=index,
                candle=CandleData.from_candle(candle),
            )
        )
    for event in ReplayLoop((bars,), clock):
        source.step(event)
    book = RuleBook(
        coverage=ObservedCoverage(),
        max_records=1,
        registrations={CRP3_LINEAGE: request.registrations},
    )
    return source, job, adaptation, request, book


def actual_prepared(
    source: RawPlanSource,
    job: JobSpec,
    adaptation: AdaptationSet,
    request: RuleRequest,
    book: RuleBook,
) -> tuple[PreparedCrp3Binding, PlanContext]:
    record = prepare_backtest_rule(
        job,
        request,
        rule_spec=RULE_BYTES,
        manifest=adaptation,
        clock=source.clock,
        prepare_rule=book.prepare,
        checkpoint=source.checkpoint,
    )
    assert isinstance(record, RuleRecord)
    bound = PreparedCrp3Binding(
        KEY,
        record,
        Crp3RuleSpec(
            plan=record.admitted.spec,
            version=request.version,
            registration=request.registrations[0],
            timeframe=Timeframe.H1,
            tick=Decimal("0.01"),
        ),
    )
    context = PlanContext(
        cell=AdaptCell(CellState.ON, adaptation.adapt_set_id),
        cost=None,
        coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
    )
    return bound, context


def test_actual_warmup_precedes_fresh_rule_materialization_and_public_crp3_observation() -> None:
    source, job, adaptation, request, book = warmed_rule_source()
    warm = source.snapshot()
    assert not source.plans
    assert not warm.rule_records
    assert not warm.fires
    hourly = tuple(
        row
        for row in warm.projections
        if isinstance(row.trigger, BarUpdate) and row.trigger.frame is BarFrame.H1
    )
    assert len(hourly) == HOURS
    bound, context = actual_prepared(source, job, adaptation, request, book)
    source.add_prepared_rule(bound, context)
    result = source.finish()
    assert result.events_consumed == MINUTES
    assert result.rule_records == (book.records()[0],)
    assert result.rule_records[0].prepared_at_ms == HOURS * Timeframe.H1.milliseconds
    assert result.rule_records[0].prepared_at_ms == request.plan.created_at_ms
    clause = result.rule_clauses[0]
    bars = source.facts.closed_candles(
        KEY, CandleKind.TRADE, Timeframe.H1, ATR_WINDOW_BARS + 1, source.clock.now_utc_ns()
    )
    assert clause.channel is Tri.TRUE
    assert clause.channel is bound.rule.evaluate_closed_bar(bars, clause.evaluated_open_ms)
    assert clause.available_ns == source.clock.now_utc_ns()
    assert clause.source_event_ref == hourly[-1].raw_event.digest()
    assert len(result.projections) == MINUTES + HOURS + 1
    # Original channel DATA does not manufacture a price cross, quality guard or live grant.
    assert not result.fires


def test_completed_original_rule_and_clause_survive_checkpoint_error() -> None:
    source, job, adaptation, request, book = warmed_rule_source()
    bound, context = actual_prepared(source, job, adaptation, request, book)

    def fail_after_clause() -> None:
        if source.snapshot().rule_clauses:
            raise ValueError("synthetic caller processing failure after original clause")

    source.checkpoint = fail_after_clause
    with pytest.raises(ValueError, match="processing failure"):
        source.add_prepared_rule(bound, context)
    retained = source.snapshot()
    assert retained.rule_records == (book.records()[0],)
    assert len(retained.rule_clauses) == 1
    assert retained.rule_clauses[0].channel is Tri.TRUE
    assert retained.events_consumed == MINUTES
    assert not retained.fires
