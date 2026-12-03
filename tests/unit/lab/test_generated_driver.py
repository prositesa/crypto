"""Real independent replay/finance worlds and causal generated-prefix controls.

Registry, source files and allocations are explicit synthetic fixture DATA. The
no-signal replay does not prove a generated risk approval, FAST accounting, actual
registry admission, worker isolation or whole-runtime acceptance.
"""

# ruff: noqa: ARG002 -- Original factual-port signatures; absent calls deliberately raise.

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import FEATURE_FLAGS, HOURS, MINUTES, composer_case
from tests.unit.lab.test_generated_intent import declared_strategy, family_bytes, fresh_facts_at
from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_plan_intent import fresh_intent_case
from tests.unit.trigger.support.bridge import PASSING_COST
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.candles import Candle, Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.crp3_economics import Crp3Economics
from trader_domain.crp3_plan import Crp3Setup
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile, UniverseRecord
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_input import GeneratedContextPublication
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.latency_model import Profile
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CoverageFacts,
    DecisionKind,
    GuardName,
    GuardUpdate,
    PlanContext,
    StateUpdate,
    TriggerEvent,
    VirtualRuleAuthority,
    intent_of_plan,
)
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentSeed
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS, AdmittedPlan, BarFrame, PredicateKind
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import RiskState
from trader_domain.rule_specs import CRP3_LINEAGE
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeSourcePin
from trader_domain.virtual_account import VirtualAccountConfig, VirtualSeedOrigin
from trader_lab.finance import ReferenceProfilePosition
from trader_lab.generate import FreshKernelFacts, ProducedPlanIntent
from trader_lab.generated_driver import (
    GeneratedAllocation,
    GeneratedCaseDriver,
    GeneratedDriverSnapshot,
    GeneratedSetupInputs,
    profile_position_publication,
)
from trader_lab.plan_source import GeneratedPlanFire, OriginalFeatureAtBoundary, RawPlanSource
from trader_lab.risk_source import CausalRiskSource
from trader_lab.runner import (
    AddressedCase,
    BacktestMode,
    BacktestRunner,
    RunnerBinding,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

# Independent product-contract pins for the original fixture operands.
assert RULE_PLAN_MAX_LIFE_MS == 3_600_000


class NoSignalInputs:
    """Factual-port control: a native print alone never needs setup/intent operands."""

    risk: CausalRiskSource

<<<<<<< HEAD
    def context_publication(self, event: ReplayEvent) -> GeneratedContextPublication | None:
        return None

=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    def economics_for(self, profile: Profile, plan_id: str) -> Crp3Economics | None:
        raise AssertionError("no accepted entry needs original exit economics")

    def publications(
        self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
    ) -> tuple[OriginalFeatureAtBoundary, ...]:
        return ()

    def setup_inputs(
        self,
        profile: Profile,
        event: ReplayEvent,
        candle: Candle,
        position: ReferenceProfilePosition,
    ) -> GeneratedSetupInputs:
        raise AssertionError("one native print has no closed-bar setup")

    def context(
        self,
        profile: Profile,
        plan: AdmittedPlan,
        event: ReplayEvent,
        position: ReferenceProfilePosition,
    ) -> PlanContext:
        raise AssertionError("no plan was materialized")

    def ids(self, profile: Profile, fire: GeneratedPlanFire) -> PlanIntentIds:
        raise AssertionError("no actual FIRE needs an identity")

    def seed(
        self,
        profile: Profile,
        fire: GeneratedPlanFire,
        position: ReferenceProfilePosition,
        *,
        setup: Crp3Setup | None = None,
    ) -> PlanIntentSeed:
        raise AssertionError("no actual FIRE needs economics")

    def kernel(
        self, profile: Profile, produced: ProducedPlanIntent, position: ReferenceProfilePosition
    ) -> FreshKernelFacts:
        raise AssertionError("no actual intent needs risk facts")


@dataclass(frozen=True, slots=True)
class DriverCase:
    driver: GeneratedCaseDriver
    event: AggTradePrint
    processing: ManualClock


def source_manifest(job: JobSpec, events: tuple[ReplayEvent, ...]) -> DataManifest:
    """Declare the exact synthetic stream's supplied bytes, never real archive provenance."""
    event = events[0]
    raw = b"".join(row.canonical_bytes() + b"\n" for row in events)
    start, end = job.experiment.window.start_ns, job.experiment.window.end_ns
    return DataManifest(
        epochs=(
            InstrumentEpoch(
                key=event.key,
                family=event.family,
                epoch_id=event.epoch_id,
                listed_from_ns=start,
                listed_to_ns=end,
                contract_multiplier=Decimal(1),
                source_ref="synthetic-original-driver-epoch",
                source_sha256=sha256(raw).hexdigest(),
            ),
        ),
        files=(
            ManifestFile(
                name="native/print.jsonl",
                sha256=sha256(raw).hexdigest(),
                size_bytes=len(raw),
                epoch_ids=(event.epoch_id,),
                start_ns=event.available_ns,
                end_ns=events[-1].available_ns + 1,
            ),
        ),
        universes=(
            UniverseRecord(
                timestamp_ns=start,
                epoch_ids=(event.epoch_id,),
                complete=True,
                source_ref="synthetic-original-driver-universe",
                source_sha256=sha256(raw).hexdigest(),
            ),
        ),
        labels=(),
    )


def no_signal_case(
    bindings: NoSignalInputs | None = None,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> DriverCase:
    job, event, operands, original = finance_case()
    manifest = source_manifest(job, (event,))
    (version,), specs, adaptation = crp3_catalogue_genesis(
        **registration(frequency_proxy=FEATURE_FLAGS)
    )
    definition = rule_definition(
        version,
        specs,
        strategy_id="synthetic_driver_strategy",
        major=1,
        minor=0,
        source_pins=(CodeSourcePin(path="src/trader_domain/rule_specs.py", sha256="a" * 64),),
        n=20,
        timeframe=Timeframe.H1,
        side=PositionDirection.LONG,
    )
    family = family_bytes(definition)
    job = changed(
        job,
        parameters_sha256=content_hash(definition.param_values),
        experiment=changed(
            job.experiment,
            rule_spec_sha256=sha256(family).hexdigest(),
            param_spec_sha256=content_hash(definition.param_specs),
        ),
        context=changed(job.context, data_manifest_hash=manifest.data_manifest_hash),
    )
    processing = ManualClock(0)
    assert operands.intent.sizing is not None
    bounded = BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        processing,
        bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars,
        reference_risk_fraction=Decimal(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        cancelled=cancelled,
        finance=original,
        # Each world observes the book, then the same event's native trade.
        financial_boundary_limit=4,
    )
    return DriverCase(
        GeneratedCaseDriver(
            bounded,
            definition,
            version,
            adaptation,
            manifest,
            NoSignalInputs() if bindings is None else bindings,
            key=event.key,
            allocation=GeneratedAllocation(
                max_events=1,
                max_projections=2,
                max_plans=1,
                max_rule_observations=1,
                max_setups=1,
                max_cases=1,
            ),
            family_rule_spec=family,
            strategy=declared_strategy(job, definition),
        ),
        event,
        processing,
    )


def test_actual_single_ingest_fans_out_to_two_independent_no_signal_worlds() -> None:
    case = no_signal_case()
    result = case.driver.execute(((case.event,),))
    assert result.replay.events_consumed == result.generated.events_consumed == 1
    assert not result.replay.cases
    assert not result.generated.intents
    assert not result.generated.decision_pairs
    assert RunnerBinding.PLAN_TO_INTENT in result.replay.remaining_bindings
    assert RunnerBinding.FINANCIAL_UPDATES in result.replay.remaining_bindings
    assert case.driver.runner.facts.last_order_key == event_order_key(case.event)
    for _, source in result.generated.profiles:
        assert source.events_consumed == 1
        assert not source.fires
        assert len(source.projections) == 2
        actual = source.projections[0]
        assert actual.source_ref.startswith("ephemeral-position:")
        assert isinstance(actual.original_feature, GuardUpdate)
        assert actual.original_feature.guard is GuardName.FLAT
        assert actual.original_feature.holds
    assert all(row.engine.quantity == 0 for row in result.replay.financial)
    assert all(len(row.boundaries) == 2 for row in result.replay.financial)


def test_ordinary_factual_input_failure_retains_completed_base_and_both_actual_books() -> None:
    class FailingStress(NoSignalInputs):
        def publications(
            self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
        ) -> tuple[OriginalFeatureAtBoundary, ...]:
            if profile is Profile.STRESS:
                raise LookupError("original STRESS publication unavailable")
            return ()

    case = no_signal_case(FailingStress())
    with pytest.raises(RunnerExecutionError) as caught:
        case.driver.execute(((case.event,),))
    error = caught.value
    assert isinstance(error.cause, LookupError)
    assert str(error.cause) == "original STRESS publication unavailable"
    assert not error.completed
    assert isinstance(error.generated, GeneratedDriverSnapshot)
    assert tuple(row.events_consumed for _, row in error.generated.profiles) == (1, 0)
    assert all(len(row.boundaries) == 2 for row in error.finance)
    assert all(row.engine.frame is not None for row in error.finance)


@pytest.mark.parametrize("stop", ["deadline", "cancel"])
def test_stop_after_actual_base_step_preserves_that_source_without_running_stress(
    monkeypatch: pytest.MonkeyPatch, stop: str
) -> None:
    cancelled = False
    case = no_signal_case(cancelled=lambda: cancelled)
    original = RawPlanSource.step
    calls: list[RawPlanSource] = []

    def step(
        self: RawPlanSource,
        event: ReplayEvent,
        *,
        publications: tuple[OriginalFeatureAtBoundary, ...] = (),
    ) -> tuple[GeneratedPlanFire, ...]:
        nonlocal cancelled
        result = original(self, event, publications=publications)
        calls.append(self)
        if stop == "deadline":
            case.processing.advance_ns(PROCESSING_DEADLINE)
        else:
            cancelled = True
        return result

    monkeypatch.setattr(RawPlanSource, "step", step)
    expected = RunnerDeadlineError if stop == "deadline" else RunnerCancelledError
    with pytest.raises(expected) as caught:
        case.driver.execute(((case.event,),))
    error = caught.value
    assert isinstance(error, (RunnerDeadlineError, RunnerCancelledError))
    assert len(calls) == 1
    assert isinstance(error.generated, GeneratedDriverSnapshot)
    assert tuple(row.events_consumed for _, row in error.generated.profiles) == (1, 0)
    assert not error.generated.intents
    assert not error.generated.decision_pairs
    assert all(len(row.boundaries) == 2 for row in error.finance)
    assert case.driver.runner.clock.now_utc_ns() == case.event.available_ns
    if stop == "cancel":
        assert case.processing.monotonic_ns() == 0


def test_actual_t2_fill_and_pending_order_publish_different_g3_facts() -> None:
    job, event, operands, original = finance_case(stress_latency_ns=2 * NS_PER_S)
    following, _ = next_case(event, operands)
    bounded = runner(job, operands, original)
    result = bounded.replay(
        ((event, following),), (AddressedCase(event_order_key(event), operands),)
    )
    assert bounded.finance is not None
    base = profile_position_publication(
        bounded.finance, Profile.BASE, following, reference_symbol=event.key.symbol, sequence=0
    )
    stress = profile_position_publication(
        bounded.finance, Profile.STRESS, following, reference_symbol=event.key.symbol, sequence=0
    )
    assert isinstance(base.event, GuardUpdate)
    assert isinstance(stress.event, GuardUpdate)
    assert not base.event.holds
    assert stress.event.holds
    assert base.source_ref != stress.source_ref
    assert bounded.finance.position(Profile.BASE).working_entry_count == 0
    assert bounded.finance.position(Profile.STRESS).working_entry_count == 1
    assert result.financial[0].engine.fills
    assert not result.financial[1].engine.fills


def test_incoming_flatness_cannot_replace_actual_financial_profile_fact() -> None:
    class SharedFlatness(NoSignalInputs):
        def publications(
            self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
        ) -> tuple[OriginalFeatureAtBoundary, ...]:
            return (
                OriginalFeatureAtBoundary(
                    event_order_key(event),
                    "synthetic-shared-flatness",
                    event.available_ns,
                    GuardUpdate(
                        0,
                        event.exchange_ns // NS_PER_MS,
                        event.available_ns // NS_PER_MS,
                        event.key.symbol,
                        GuardName.FLAT,
                        holds=True,
                    ),
                ),
            )

    case = no_signal_case(SharedFlatness())
    with pytest.raises(RunnerExecutionError, match="G3 comes only") as caught:
        case.driver.execute(((case.event,),))
    assert isinstance(caught.value.generated, GeneratedDriverSnapshot)
    assert tuple(row.events_consumed for _, row in caught.value.generated.profiles) == (0, 0)


def assert_actual_generated_prefix(
    error: RunnerExecutionError | RunnerDeadlineError | RunnerCancelledError,
    authority: PlanAuthority,
    event_count: int,
    crossing: AggTradePrint,
) -> None:
    snapshot = error.generated
    assert isinstance(snapshot, GeneratedDriverSnapshot)
    assert snapshot.events_consumed == event_count
    assert tuple(len(rows) for _, rows in snapshot.records) == (1, 1)
    assert tuple(len(row.fires) for _, row in snapshot.profiles) == (1, 0)
    assert len(snapshot.intents) == 1
    profile, produced = snapshot.intents[0]
    assert profile is Profile.BASE
    assert produced.fire.decision.kind is DecisionKind.FIRE
    assert produced.intent == intent_of_plan(
        produced.fire.plan, authority, produced.seed, produced.ids
    )
    assert produced.intent.created_utc_ns == crossing.available_ns
    assert produced.intent.fast_budget
    assert not error.completed
    assert len(snapshot.decision_pairs) == 1
    assert snapshot.decision_pairs[0].profiles == (Profile.BASE,)
    assert snapshot.decision_pairs[0].missing_profiles == (Profile.STRESS,)


@pytest.mark.parametrize("stop", ["ordinary", "deadline", "cancel"])
def test_single_pass_retains_real_generated_fire_and_original_intent_before_input_failure(
    stop: str,
) -> None:
    original = composer_case(warm=False)
    assert original.clock.now_utc_ns() == 0
    assert original.facts.last_order_key is None
    last = original.events[-1]
    available_ms = last.available_ns // NS_PER_MS
    until_ms = available_ms + RULE_PLAN_MAX_LIFE_MS
    _, grant, economic, ids = fresh_intent_case(
        book=RiskBook.BACKTEST, kind=AuthorityKind.LAB_ASSUMED_ARMED
    )
    authority = grant.model_copy(
        update={
            "registered": replace(
                grant.registered,
                symbols=(last.key.symbol,),
                valid_until_utc_ns=until_ms * NS_PER_MS,
            ),
            "scope": grant.scope.model_copy(update={"symbols": (last.key.symbol,)}),
        }
    )
    prints = tuple(
        AggTradePrint(
            exchange_ns=(available_ms + offset + 1) * NS_PER_MS,
            available_ns=(available_ms + offset + 1) * NS_PER_MS,
            key=last.key,
            family=last.family,
            epoch_id=last.epoch_id,
            source_ref="synthetic-original-driver-crossing",
            seq=MINUTES + offset + 1,
            trade_id=f"synthetic-original-driver-print-{offset}",
            price=price,
            quantity=Decimal(1),
            buyer_maker=False,
        )
        for offset, price in enumerate((Decimal("103.00"), Decimal("103.02")))
    )
    events = (*original.events, *prints)
    prior_job, _, operands, finance = finance_case()
    assert isinstance(operands.limits, RiskLimitSet)
    limits = operands.limits
    assert finance.seed.starting_equity_usd is not None
    # This is a new declared synthetic BACKTEST genesis, not a retimed capture.
    finance = replace(
        finance,
        seed=VirtualAccountConfig(
            book=RiskBook.BACKTEST,
            starting_equity_usd=finance.seed.starting_equity_usd,
            origin=VirtualSeedOrigin(
                key="synthetic.driver.genesis",
                version=1,
                source="CONFIG_ROW",
                row_timestamp_utc_ns=0,
                actor_kind="SYSTEM",
            ),
        ),
        initial_state=RiskState.start(
            book=RiskBook.BACKTEST,
            scope=finance.initial_state.scope,
            equity=finance.seed.starting_equity_usd,
            durable=False,
            now_ns=0,
        ),
        books=(),
    )
    job = changed(
        prior_job,
        experiment=changed(
            prior_job.experiment,
            window=TimeWindow(start_ns=0, end_ns=until_ms * NS_PER_MS),
            rule_spec_sha256=sha256(family_bytes(original.definition)).hexdigest(),
            param_spec_sha256=content_hash(original.definition.param_specs),
        ),
        parameters_sha256=content_hash(original.definition.param_values),
    )
    manifest = source_manifest(job, events)
    job = changed(
        job,
        context=changed(
            job.context,
            data_manifest_hash=manifest.data_manifest_hash,
            limit_set_hash=limits.content_hash,
        ),
    )
    namespace = declared_strategy(job, original.definition)
    context = PlanContext(
        cell=AdaptCell(CellState.ON, original.adaptation.adapt_set_id),
        cost=PASSING_COST,
        coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
        virtual_rule_authority=VirtualRuleAuthority(
            book=RiskBook.BACKTEST,
            kind=AuthorityKind.LAB_ASSUMED_ARMED,
            authority=authority,
            key=last.key,
            family=last.family,
        ),
    )
    publication_ms = prints[0].available_ns // NS_PER_MS
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (last.key.symbol, GuardName.DATA_OK),
        (last.key.symbol, GuardName.EXEC_OK),
        (last.key.symbol, GuardName.LIQ_OK),
        (last.key.symbol, GuardName.TF_OK),
    )
    features: tuple[TriggerEvent, ...] = (
        *(
            GuardUpdate(seq, available_ms, publication_ms, symbol, guard, holds=True)
            for seq, (symbol, guard) in enumerate(guards)
        ),
        StateUpdate(
            len(guards),
            available_ms,
            publication_ms,
            last.key.symbol,
            PredicateKind.REGIME_IS,
            BarFrame.NONE,
            "TREND_UP",
        ),
        StateUpdate(
            len(guards) + 1,
            available_ms,
            publication_ms,
            "GLOBAL",
            PredicateKind.BTC_SHOCK,
            BarFrame.NONE,
            "NORMAL",
        ),
    )

    processing = ManualClock(0)
    cancelled = False

    class FreshInputs(NoSignalInputs):
        def publications(
            self, profile: Profile, event: ReplayEvent, position: ReferenceProfilePosition
        ) -> tuple[OriginalFeatureAtBoundary, ...]:
            if event_order_key(event) != event_order_key(prints[0]):
                return ()
            return tuple(
                OriginalFeatureAtBoundary(
                    event_order_key(event),
                    f"synthetic-original-driver-feature-{feature.seq}",
                    event.available_ns,
                    feature,
                )
                for feature in features
            )

        def setup_inputs(
            self,
            profile: Profile,
            event: ReplayEvent,
            candle: Candle,
            position: ReferenceProfilePosition,
        ) -> GeneratedSetupInputs:
            return GeneratedSetupInputs(
                f"synthetic-original-{profile.value}-{candle.open_time_ms}",
                original.adaptation.cells[0].cell,
                "CRYPTO",
                "L1",
                context,
                until_ms,
            )

        def context(
            self,
            profile: Profile,
            plan: AdmittedPlan,
            event: ReplayEvent,
            position: ReferenceProfilePosition,
        ) -> PlanContext:
            return context

        def ids(self, profile: Profile, fire: GeneratedPlanFire) -> PlanIntentIds:
            return ids.model_copy(
                update={
                    "occurrence": fire.occurrence,
                    "strategy_version_id": namespace.strategy_version_id,
                }
            )

        def seed(
            self,
            profile: Profile,
            fire: GeneratedPlanFire,
            position: ReferenceProfilePosition,
            *,
            setup: Crp3Setup | None = None,
        ) -> PlanIntentSeed:
            return replace(
                economic,
                instrument=last.key,
                now_utc_ns=position.at_ns,
                fire_ref_price=prints[1].price,
                adapt_set_id=fire.decision.adapt_set_id,
                authority_margin_ns=0,
                economics={
                    **economic.economics,
                    "entry_price": "103.00",
                    "protection": {
                        "stop": {"trigger_price": "100", "working_type": "MARK_PRICE"},
                        "take_profits": [],
                        "trailing": None,
                    },
                    "invalidation_price": "99",
                },
            )

        def kernel(
            self, profile: Profile, produced: ProducedPlanIntent, position: ReferenceProfilePosition
        ) -> FreshKernelFacts:
            nonlocal cancelled
            if stop == "ordinary":
                raise LookupError("actual current risk publisher is deliberately absent")
            facts = fresh_facts_at(bounded.clock, produced.seed, limits, produced)
            if stop == "deadline":
                processing.advance_ns(PROCESSING_DEADLINE)
            else:
                cancelled = True
            return facts

    bounded = BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        processing,
        bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars,
        reference_risk_fraction=Decimal("0.005"),
        deadline_mono_ns=PROCESSING_DEADLINE,
        cancelled=lambda: cancelled,
        finance=finance,
        financial_boundary_limit=1,
    )
    driver = GeneratedCaseDriver(
        bounded,
        original.definition,
        original.version,
        original.adaptation,
        manifest,
        FreshInputs(),
        key=last.key,
        allocation=GeneratedAllocation(
            max_events=len(events),
            max_projections=2 * len(events) + HOURS + len(features) + 1,
            max_plans=1,
            max_rule_observations=1,
            max_setups=2 * HOURS,
            max_cases=2,
        ),
        family_rule_spec=family_bytes(original.definition),
        strategy=namespace,
    )
    expected = {
        "ordinary": RunnerExecutionError,
        "deadline": RunnerDeadlineError,
        "cancel": RunnerCancelledError,
    }[stop]
    with pytest.raises(expected) as caught:
        driver.execute((events,))
    error = caught.value
    assert isinstance(error, (RunnerExecutionError, RunnerDeadlineError, RunnerCancelledError))
    if stop == "ordinary":
        assert isinstance(error, RunnerExecutionError)
        assert isinstance(error.cause, LookupError)
        assert str(error.cause) == "actual current risk publisher is deliberately absent"
    elif stop == "cancel":
        assert processing.monotonic_ns() == 0
    assert_actual_generated_prefix(error, authority, len(events), prints[1])
