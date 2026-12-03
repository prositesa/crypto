"""One recipe joins original CRP3 FIRE, native publications and actual finance.

The archive, registry receipt, entry policy and incident observations are
explicit synthetic DATA. The native risk publication deliberately retains
UNKNOWN/missing facts. These tests prove supplier binding, not risk approval,
Core UID isolation, financial acceptance or whole-runtime qualification.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import HOURS, MINUTES, ComposerCase, composer_case
from tests.unit.lab.test_generated_driver import source_manifest
from tests.unit.lab.test_generated_intent import declared_strategy, family_bytes
from tests.unit.lab.test_reference_finance import finance_case
from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_plan_intent import fresh_intent_case
from tests.unit.trigger.support.bridge import PASSING_COST
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.crp3_plan import compose_crp3_plan
from trader_domain.lab_input import (
    GeneratedContextPublication,
    GeneratedEconomicPublication,
    GeneratedExecutionSeed,
    GeneratedFeaturePublication,
    GeneratedJobInput,
    GeneratedMarketBinding,
    GeneratedStrategyNamespace,
    RiskSourcePublication,
)
from trader_domain.lab_spec import RegistrationSource, TimeWindow
from trader_domain.latency_model import Profile
from trader_domain.learn_adapt import CellKey
from trader_domain.market_quality import DataState, GlobalState
from trader_domain.native_wire import native_wire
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
)
from trader_domain.plan_intent import PlanAuthority
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS, BarFrame, PredicateKind
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_inputs import (
    GlobalQuality,
    LiquidityFacts,
    LiquiditySource,
    MarketFacts,
    MarkSample,
    OperatingFacts,
    RiskInputs,
    SymbolQuality,
    TopSample,
)
from trader_domain.risk_intent import (
    AuthorityKind,
    ProtectionSpec,
    RiskBook,
    SizingSpec,
    TakeProfitSpec,
    TrailingSpec,
)
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import RiskObservation, RiskState
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_specs import K_F, Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.virtual_account import VirtualAccountConfig, VirtualSeedOrigin
from trader_lab.generate import produce_generated_intent
from trader_lab.generated_driver import profile_position_publication
from trader_lab.generated_inputs import (
    GeneratedInputsUnavailableError,
    RecipeGeneratedInputs,
    bind_generated_inputs,
)
from trader_lab.plan_source import NativeReferenceBinding, PreparedCrp3Binding, RawPlanSource
from trader_lab.risk_source import RiskSourceUnavailableError
from trader_lab.runner import BacktestMode, BacktestRunner

if TYPE_CHECKING:
    from trader_domain.crp3_plan import Crp3Setup
    from trader_domain.data_manifest import DataManifest
    from trader_lab.generate import ProducedPlanIntent
    from trader_lab.plan_source import GeneratedPlanFire
    from trader_lab.runner import KernelOperands


@dataclass(frozen=True, slots=True)
class OriginalSources:
    original: ComposerCase
    runner: BacktestRunner
    manifest: DataManifest
    raw: tuple[AggTradePrint, ...]
    operands: KernelOperands
    authority: PlanAuthority
    context: PlanContext
    economics_json: str


@dataclass(frozen=True, slots=True)
class NativeCase:
    sources: OriginalSources
    packet: GeneratedJobInput
    bindings: RecipeGeneratedInputs
    source: RawPlanSource
    setup: Crp3Setup
    fire: GeneratedPlanFire


def original_runner(
    original: ComposerCase, events: tuple[ReplayEvent, ...]
) -> tuple[BacktestRunner, DataManifest, KernelOperands]:
    prior_job, _, operands, prior_finance = finance_case()
    assert operands.limits is not None
    assert prior_finance.base.key == events[0].key
    equity = prior_finance.seed.starting_equity_usd
    assert equity is not None
    # A new declared genesis at the actual job origin; no old state is retimed.
    finance = replace(
        prior_finance,
        seed=VirtualAccountConfig(
            book=RiskBook.BACKTEST,
            starting_equity_usd=equity,
            origin=VirtualSeedOrigin(
                key="synthetic.generated-inputs.genesis",
                version=1,
                source="CONFIG_ROW",
                row_timestamp_utc_ns=0,
                actor_kind="SYSTEM",
            ),
        ),
        initial_state=RiskState.start(
            book=RiskBook.BACKTEST,
            scope=prior_finance.initial_state.scope,
            equity=equity,
            durable=False,
            now_ns=0,
        ),
        books=(),
    )
    job = changed(
        prior_job,
        experiment=changed(
            prior_job.experiment,
            window=TimeWindow(
                start_ns=0,
                end_ns=events[-1].available_ns + RULE_PLAN_MAX_LIFE_MS * NS_PER_MS,
            ),
            rule_spec_sha256=sha256(family_bytes(original.definition)).hexdigest(),
            param_spec_sha256=content_hash(original.definition.param_specs),
        ),
        parameters_sha256=content_hash(original.definition.param_values),
        context=changed(prior_job.context, limit_set_hash=operands.limits.content_hash),
    )
    manifest = source_manifest(job, events)
    job = changed(job, context=changed(job.context, data_manifest_hash=manifest.data_manifest_hash))
    return (
        BacktestRunner(
            job,
            BacktestMode.REFERENCE,
            ManualClock(0),
            bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars,
            reference_risk_fraction=Decimal("0.005"),
            deadline_mono_ns=PROCESSING_DEADLINE,
            finance=finance,
            financial_boundary_limit=1,
        ),
        manifest,
        operands,
    )


def original_sources() -> OriginalSources:
    original = composer_case(warm=False)
    last = original.events[-1]
    available_ms = last.available_ns // NS_PER_MS
    raw = tuple(
        AggTradePrint(
            exchange_ns=(available_ms + offset + 1) * NS_PER_MS,
            available_ns=(available_ms + offset + 1) * NS_PER_MS,
            key=last.key,
            family=last.family,
            epoch_id=last.epoch_id,
            source_ref="synthetic-generated-inputs-native-crossing",
            seq=MINUTES + offset + 1,
            trade_id=f"synthetic-generated-inputs-print-{offset}",
            price=price,
            quantity=Decimal(1),
            buyer_maker=False,
        )
        for offset, price in enumerate((Decimal(103), Decimal("103.02")))
    )
    runner, manifest, operands = original_runner(original, (*original.events, *raw))
    _, prior, economic_seed, _ = fresh_intent_case(
        book=RiskBook.BACKTEST, kind=AuthorityKind.LAB_ASSUMED_ARMED
    )
    authority = PlanAuthority(
        reference=prior.reference,
        registered=replace(
            prior.registered,
            symbols=(last.key.symbol,),
            valid_until_utc_ns=runner.job.experiment.window.end_ns,
        ),
        scope=changed(prior.scope, symbols=(last.key.symbol,)),
        coverage=None,
    )
    context = PlanContext(
        cell=AdaptCell(CellState.ON, original.adaptation.adapt_set_id),
        cost=PASSING_COST,
        coverage=CoverageFacts((), frozenset({original.definition.lineage_id}), "CRYPTO", "L1"),
        virtual_rule_authority=VirtualRuleAuthority(
            book=RiskBook.BACKTEST,
            kind=AuthorityKind.LAB_ASSUMED_ARMED,
            authority=authority,
            key=last.key,
            family=last.family,
        ),
    )
    fields = dict(economic_seed.economics) | {
        "entry_price": "103",
        "protection": {
            "stop": {"trigger_price": "100", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
        "invalidation_price": "99",
    }
    return OriginalSources(
        original,
        runner,
        manifest,
        raw,
        operands,
        authority,
        context,
        canonical_bytes(fields).decode("ascii"),
    )


def native_risk_inputs(event: AggTradePrint) -> RiskInputs:
    """Independent synthetic current mark/touch; every unobserved risk source stays missing."""
    quality = SymbolQuality(
        symbol=event.key.symbol,
        venue=event.key.segment,
        state=DataState.UNKNOWN,
        excluded=False,
        provisional=False,
        gate_open=False,
        book_judged=False,
        ntc_codes=(),
        as_of_utc_ns=event.available_ns,
    )
    market = MarketFacts(
        symbol=event.key.symbol,
        venue=event.key.segment,
        mark=MarkSample(
            mark_price=Decimal("103.01"),
            index_price=Decimal("103.01"),
            funding_rate=None,
            next_funding_ms=0,
            as_of_utc_ns=event.available_ns,
        ),
        last_price=event.price,
        last_price_as_of_utc_ns=event.available_ns,
        quality=quality,
        liquidity=LiquidityFacts(
            symbol=event.key.symbol,
            source=LiquiditySource.MARKET_VIEW,
            volume=None,
            depth=None,
            impact=None,
            top=TopSample(
                best_bid=Decimal(103),
                best_ask=Decimal("103.04"),
                as_of_utc_ns=event.available_ns,
            ),
        ),
        series=None,
        sessions=None,
        sessions_as_of_utc_ns=None,
        integrity=None,
    )
    return RiskInputs(
        book=RiskBook.BACKTEST,
        now_utc_ns=event.available_ns,
        accounts=(),
        operating=OperatingFacts(
            as_of_utc_ns=event.available_ns,
            ai_available=None,
            db_ok=None,
            audit_ok=None,
            malformed_ai_response=None,
        ),
        venue_operating=(),
        venue_authorizations=(),
        global_quality=GlobalQuality(
            state=GlobalState.UNKNOWN,
            ntc_codes=(),
            as_of_utc_ns=event.available_ns,
        ),
        instruments=(),
        brackets=(),
        fees=(),
        markets=(market,),
        reservations=(),
        outcomes=(),
        live_authorization=None,
        venue_activations=(),
        coin_mappings=(),
    )


def risk_publication(sources: OriginalSources) -> RiskSourcePublication:
    event = sources.raw[-1]
    finance, policy = sources.runner.finance, sources.operands.policy
    assert finance is not None
    assert policy is not None
    equity = finance.original.seed.starting_equity_usd
    assert equity is not None
    # Preserve static policy configuration, with no imported future guard/funding.
    policy = replace(
        policy,
        funding=(),
        ceiling=None,
        guard=None,
        guard_leverage=None,
        guard_origin=None,
        paper_fee_selection=None,
        paper_fee_effective_at_utc_ns=None,
        settlement_limits=None,
        settlement_total_loss_fraction=None,
    )
    observation = RiskObservation(
        now_ns=event.available_ns,
        equity=equity,
        closed_equity=None,
        flow=Decimal(0),
        reference_flow=None,
        flow_id=None,
        positions_open=False,
        data_bad=True,
        no_brain=True,
        exchange_fault=False,
        active_conditions=(),
        faults=(),
        outcomes=(),
        estimated=True,
        clock_usable=True,
        reconciled=False,
        brain_delay=True,
    )
    return RiskSourcePublication.capture(
        before_event=event_order_key(event),
        source_ref="synthetic-current-native-risk",
        available_ns=event.available_ns,
        inputs=native_risk_inputs(event),
        policy=policy,
        observation=observation,
        derived=None,
        aggregate=None,
    )


def feature_publications(sources: OriginalSources) -> tuple[GeneratedFeaturePublication, ...]:
    event = sources.raw[0]
    before_ms = sources.original.events[-1].available_ns // NS_PER_MS
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (event.key.symbol, GuardName.DATA_OK),
        (event.key.symbol, GuardName.EXEC_OK),
        (event.key.symbol, GuardName.LIQ_OK),
        (event.key.symbol, GuardName.TF_OK),
    )
    features: tuple[TriggerEvent, ...] = (
        *(
            GuardUpdate(
                index, before_ms, event.available_ns // NS_PER_MS, symbol, guard, holds=True
            )
            for index, (symbol, guard) in enumerate(guards)
        ),
        StateUpdate(
            len(guards),
            before_ms,
            event.available_ns // NS_PER_MS,
            event.key.symbol,
            PredicateKind.REGIME_IS,
            BarFrame.NONE,
            "TREND_UP",
        ),
        StateUpdate(
            len(guards) + 1,
            before_ms,
            event.available_ns // NS_PER_MS,
            "GLOBAL",
            PredicateKind.BTC_SHOCK,
            BarFrame.NONE,
            "NORMAL",
        ),
    )
    return tuple(
        GeneratedFeaturePublication.capture(
            before_event=event_order_key(event),
            source_ref=f"synthetic-native-feature-{row.seq}",
            available_ns=event.available_ns,
            event=row,
        )
        for row in features
    )


def recipe(sources: OriginalSources) -> GeneratedJobInput:
    job, original, event = sources.runner.job, sources.original, sources.raw[-1]
    assert sources.operands.limits is not None
    namespace = declared_strategy(job, original.definition)
    publication = risk_publication(sources)
    execution = sources.operands.execution
    assert execution is not None
    policy = sources.operands.policy
    assert policy is not None
    file = sources.manifest.files[0]
    line_bytes = max(len(row.canonical_bytes()) + 1 for row in (*original.events, *sources.raw))
    return GeneratedJobInput(
        registered_batch_id=sha256(b"synthetic direct generated-inputs batch").hexdigest(),
        job=job,
        definition=original.definition,
        rule_version=original.version,
        family_rule_spec=RegistrationSource(
            kind="CODE_RULE_DEFINITION",
            ref=original.definition.lineage_id,
            document_json=family_bytes(original.definition).decode("ascii"),
            sha256=job.experiment.rule_spec_sha256,
        ),
        strategy=GeneratedStrategyNamespace(
            strategy_version_id=namespace.strategy_version_id,
            definition_sha256=namespace.definition_sha256,
            job_sha256=namespace.job_sha256,
            registration=RegistrationSource(
                kind=namespace.registration.kind,
                ref=namespace.registration.ref,
                document_json=namespace.registration.document_json,
                sha256=namespace.registration.sha256,
            ),
        ),
        adaptation=original.adaptation,
        selected_cell=CellKey(
            lineage_id=original.definition.lineage_id,
            family=event.family,
            regime_bucket=RegimeBucket.UP_NORMAL,
        ),
        manifest=sources.manifest,
        files=(),
        event_files=(file,),
        event_streams=((file.name,),),
        chunk_catalog_json='{"fixture":"direct original native event stream"}',
        archive_cache_bytes=file.size_bytes,
        archive_max_file_bytes=file.size_bytes,
        archive_max_line_bytes=line_bytes,
        max_projections=2 * (len(original.events) + len(sources.raw)) + HOURS + 8,
        max_plans=1,
        max_rule_observations=1,
        max_setups=2 * HOURS,
        max_risk_publications=1,
        max_risk_publication_bytes=len(publication.canonical_bytes()),
        markets=(
            GeneratedMarketBinding(
                key=event.key,
                reference_symbol=event.key.symbol,
                timeframes=(Timeframe.H1,),
            ),
        ),
        authority=sources.authority,
        economics_json=sources.economics_json,
        finance_json='{"fixture":"original typed ReferenceFinanceInput supplied directly"}',
        risk_limit_set_json=canonical_bytes(sources.operands.limits.to_record()).decode("ascii"),
        plan_context_json=native_wire(TypeAdapter(PlanContext), sources.context),
        context_publications=tuple(
            GeneratedContextPublication.capture(
                before_event=event_order_key(row),
                source_ref=f"synthetic-context-{row.seq}",
                available_ns=row.available_ns,
                context=sources.context,
            )
            for row in (original.events[-1], *sources.raw)
        ),
        economic_publications=(
            GeneratedEconomicPublication(
                before_event=event_order_key(event),
                source_ref="synthetic-original-entry-policy",
                available_ns=event.available_ns,
                entry_anchor=Decimal(103),
                economics_json=sources.economics_json,
            ),
        ),
        feature_publications=feature_publications(sources),
        risk_publications=(publication,),
        execution_seed=GeneratedExecutionSeed(
            source_ref="synthetic-original-execution-config",
            scope=execution.scope,
            capabilities=execution.capabilities,
            max_slippage_bps=policy.entry_slippage_bps,
            gtd_s=execution.gtd_s,
            gtx_ttl_s=execution.gtx_ttl_s,
            resting_allowed=execution.resting_allowed,
            remainder_policy=execution.remainder_policy,
            protection_window_ns=10,
            attempt=0,
            slice=0,
            revision=0,
        ),
        clock_origin_ns=job.experiment.window.start_ns,
    )


def prepare_source(sources: OriginalSources, packet: GeneratedJobInput) -> RawPlanSource:
    return RawPlanSource(
        packet.job,
        sources.runner.clock,
        bar_capacity=sources.runner.facts.bar_capacity,
        plans=(),
        contexts={},
        bindings=(
            NativeReferenceBinding(sources.raw[0].key, sources.raw[0].key.symbol, (Timeframe.H1,)),
        ),
        features=(),
        max_events=len(sources.original.events) + len(sources.raw),
        max_projections=packet.max_projections,
        checkpoint=sources.runner.checkpoint,
        max_rule_observations=packet.max_rule_observations,
        max_plans=packet.max_plans,
        facts=sources.runner.facts,
    )


def original_setup(
    sources: OriginalSources,
    packet: GeneratedJobInput,
    bindings: RecipeGeneratedInputs,
    source: RawPlanSource,
) -> Crp3Setup:
    runner, event = sources.runner, sources.original.events[-1]
    assert runner.finance is not None
    candle = runner.facts.stamped_candles(
        event.key, CandleKind.TRADE, Timeframe.H1, 1, event.available_ns
    )[-1].candle
    inputs = bindings.setup_inputs(
        Profile.BASE, event, candle, runner.finance.position(Profile.BASE)
    )
    setup = compose_crp3_plan(
        packet.definition,
        packet.rule_version,
        key=event.key,
        facts=runner.facts,
        clock=runner.clock,
        origin_id=inputs.origin_id,
        cell=inputs.cell,
        family=inputs.family,
        cluster=inputs.cluster,
        valid_until_ms=inputs.valid_until_ms,
        params=inputs.context.params,
    )
    assert setup.request is not None
    prepared = prepare_rule(
        setup.request,
        manifest=packet.adaptation,
        now_exch_ms=event.available_ns // NS_PER_MS,
        registrations=packet.definition.param_specs,
        existing=None,
        records=(),
        max_records=1,
    )
    assert prepared.stored is not None
    record = prepared.stored
    source.add_prepared_rule(
        PreparedCrp3Binding(
            event.key,
            record,
            Crp3RuleSpec(
                plan=record.admitted.spec,
                version=packet.rule_version,
                registration=next(row for row in packet.definition.param_specs if row.name == K_F),
                timeframe=Timeframe.H1,
                tick=Decimal("0.01"),
            ),
        ),
        sources.context,
    )
    return setup


@pytest.fixture(scope="module")
def case() -> NativeCase:
    sources = original_sources()
    packet = recipe(sources)
    runner = sources.runner
    bindings = RecipeGeneratedInputs(packet, runner, checkpoint=runner.checkpoint)
    source = prepare_source(sources, packet)
    runner.begin_generated()
    for event in ReplayLoop((sources.original.events,), runner.clock):
        runner.ingest_replay_event(event, ())
        source.step(event)
    setup = original_setup(sources, packet, bindings, source)
    assert runner.finance is not None
    fires: list[GeneratedPlanFire] = []
    for event in ReplayLoop((sources.raw,), runner.clock):
        runner.ingest_replay_event(event, ())
        position = runner.finance.position(Profile.BASE)
        publications = bindings.publications(Profile.BASE, event, position)
        flat = profile_position_publication(
            runner.finance,
            Profile.BASE,
            event,
            reference_symbol=event.key.symbol,
            sequence=event.seq,
        )
        fires.extend(source.step(event, publications=(*publications, flat)))
    assert len(fires) == 1
    assert fires[0].decision.kind is DecisionKind.FIRE
    return NativeCase(sources, packet, bindings, source, setup, fires[0])


def produced(case: NativeCase) -> ProducedPlanIntent:
    runner = case.sources.runner
    assert runner.finance is not None
    seed = case.bindings.seed(
        Profile.BASE, case.fire, runner.finance.position(Profile.BASE), setup=case.setup
    )
    return produce_generated_intent(
        case.source,
        case.fire,
        definition=case.packet.definition,
        family_rule_spec=case.packet.family_rule_spec.document_json.encode("ascii"),
        strategy=case.packet.strategy,
        authority=case.packet.authority,
        seed=seed,
        ids=case.bindings.ids(Profile.BASE, case.fire),
    )


def test_recipe_matches_original_job_manifest_and_native_fired_setup(case: NativeCase) -> None:
    assert case.source.job == case.packet.job == case.sources.runner.job
    assert case.packet.manifest.data_manifest_hash == case.packet.job.context.data_manifest_hash
    assert case.packet.strategy.job_sha256 == case.packet.job.digest()
    assert case.setup.definition_sha256 == case.packet.definition.content_sha256()
    assert case.setup.request is not None
    assert case.setup.request.version == case.packet.rule_version
    assert case.setup.request.cell == case.packet.selected_cell
    assert isinstance(
        bind_generated_inputs(
            case.packet, case.sources.runner, checkpoint=case.sources.runner.checkpoint
        ),
        RecipeGeneratedInputs,
    )


def test_exact_boundary_context_and_original_feature_clocks_survive_decode(
    case: NativeCase,
) -> None:
    runner, event = case.sources.runner, case.sources.raw[0]
    assert runner.finance is not None
    position = runner.finance.position(Profile.BASE)
    decoded = case.bindings.context(Profile.BASE, case.fire.plan, event, position)
    assert decoded.cost == case.sources.context.cost
    assert decoded.coverage == case.sources.context.coverage
    assert decoded.virtual_rule_authority == case.sources.context.virtual_rule_authority
    publications = case.bindings.publications(Profile.BASE, event, position)
    assert len(publications) == 7
    assert all(row.before_event == event_order_key(event) for row in publications)
    assert all(row.available_ns == event.available_ns for row in publications)
    assert all(
        row.event.exch_ms == case.sources.original.events[-1].available_ns // NS_PER_MS
        for row in publications
    )
    assert case.bindings.publications(Profile.BASE, case.sources.raw[-1], position) == ()


@pytest.mark.parametrize("source", ["empty", "older-boundary", "not-yet-available"])
def test_missing_or_other_boundary_context_never_becomes_current(
    case: NativeCase, source: str
) -> None:
    runner, event = case.sources.runner, case.sources.raw[-1]
    assert runner.finance is not None
    original = case.packet.context_publications[-1]
    rows = (
        ()
        if source == "empty"
        else (
            changed(
                original,
                before_event=(
                    event_order_key(case.sources.raw[0])
                    if source == "older-boundary"
                    else original.before_event
                ),
                available_ns=(
                    event.available_ns + 1
                    if source == "not-yet-available"
                    else case.sources.raw[0].available_ns
                ),
            ),
        )
    )
    bindings = RecipeGeneratedInputs(
        changed(case.packet, context_publications=rows), runner, checkpoint=runner.checkpoint
    )
    assert bindings.context_publication(event) is None
    with pytest.raises(GeneratedInputsUnavailableError, match="CURRENT_PLAN_CONTEXT_UNAVAILABLE"):
        bindings.context(Profile.BASE, case.fire.plan, event, runner.finance.position(Profile.BASE))


def test_current_context_publication_returns_original_bytes_without_another_decode(
    case: NativeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    event = case.sources.raw[0]
    original = next(
        row
        for row in case.packet.context_publications
        if row.before_event == event_order_key(event)
    )

    def unexpected_decode(*_args: object, **_kwargs: object) -> None:
        pytest.fail("the current publication already retains its original typed source")

    monkeypatch.setattr("trader_lab.generated_inputs.decode_native_wire", unexpected_decode)
    publication = case.bindings.context_publication(event)
    assert publication == original
    assert publication is not None
    assert publication.context_json == original.context_json
    assert publication.available_ns == event.available_ns
    assert case.sources.runner.finance is not None
    position = case.sources.runner.finance.position(Profile.BASE)
    context = case.bindings.context(Profile.BASE, case.fire.plan, event, position)
    assert context.cost == case.sources.context.cost
    assert context.coverage == case.sources.context.coverage


def test_profile_scoped_setups_keep_original_null_opportunity_ids(case: NativeCase) -> None:
    runner, event = case.sources.runner, case.sources.raw[-1]
    assert runner.finance is not None
    assert case.setup.candle is not None
    setups = tuple(
        case.bindings.setup_inputs(
            profile, event, case.setup.candle, runner.finance.position(profile)
        )
        for profile in (Profile.BASE, Profile.STRESS)
    )
    base, stress = (
        case.bindings.ids(profile, case.fire) for profile in (Profile.BASE, Profile.STRESS)
    )
    assert setups[0].origin_id != setups[1].origin_id
    assert setups[0].cell == setups[1].cell == case.packet.selected_cell
    assert base.opportunity_id is None
    assert stress.opportunity_id is None
    assert base.decision_id == stress.decision_id == case.packet.authority.reference
    assert (
        base.strategy_version_id
        == stress.strategy_version_id
        == (case.packet.strategy.strategy_version_id)
    )
    assert base.occurrence == stress.occurrence == case.fire.occurrence
    assert base == stress
    assert base == case.bindings.ids(Profile.BASE, case.fire)


def test_actual_fired_setup_and_original_anchor_produce_native_atr_stop_seed(
    case: NativeCase,
) -> None:
    result = produced(case)
    economics = case.bindings.economics_for(Profile.BASE, case.fire.plan.plan_id)
    assert economics is not None
    assert economics.atr_ref == Fraction(2)
    assert economics.entry_anchor == Decimal(103)
    assert economics.policy_source_ref == "synthetic-original-entry-policy"
    assert economics.protection.stop is not None
    assert economics.protection.stop.model_dump(mode="json")["trigger_price"] == "99"
    original_sizing = SizingSpec.model_validate_json(
        canonical_bytes(case.packet.economic_fields()["sizing"]), strict=True
    )
    assert economics.sizing == original_sizing
    assert result.intent.protection == economics.protection
    assert result.intent.sizing == original_sizing
    assert result.intent.authority_ref == case.packet.authority.reference
    assert result.ids.decision_id == case.packet.authority.reference
    assert result.seed.now_utc_ns == case.fire.projection.raw_event.available_ns
    event = case.fire.projection.raw_event
    assert isinstance(event, AggTradePrint)
    snapshot = case.bindings.risk.at(event_order_key(event), event.available_ns)
    market = snapshot.inputs.market(event.key)
    assert market is not None
    assert market.liquidity.top is not None
    assert economics.entry_anchor == market.liquidity.top.best_bid
    assert economics.entry_anchor != event.price
    assert economics.entry_anchor != market.liquidity.top.best_ask
    assert Decimal(str(result.seed.economics["entry_price"])) == market.liquidity.top.best_bid
    assert result.seed.fire_ref_price == event.price
    assert case.bindings.economics_for(Profile.STRESS, case.fire.plan.plan_id) is None


@pytest.mark.parametrize("legacy_anchor", [None, Decimal(97)])
def test_current_bid_replaces_old_header_prices_without_changing_original_policy_terms(
    case: NativeCase, legacy_anchor: Decimal | None
) -> None:
    runner = case.sources.runner
    assert runner.finance is not None
    row = case.packet.economic_publications[0]
    fields = row.economic_fields()
    prior = ProtectionSpec.model_validate_json(canonical_bytes(fields["protection"]), strict=True)
    protection = ProtectionSpec(
        stop=prior.stop,
        take_profits=(
            TakeProfitSpec.model_validate({"trigger_price": "110", "fraction_of_position": "0.5"}),
        ),
        trailing=TrailingSpec.model_validate({"activation_price": "108", "callback_rate": "0.01"}),
    )
    fields.update(entry_price="97", protection=protection.model_dump(mode="json"))
    old_policy = canonical_bytes(fields).decode("ascii")
    publication = changed(row, entry_anchor=legacy_anchor, economics_json=old_policy)
    packet = changed(case.packet, economics_json=old_policy, economic_publications=(publication,))
    original_bytes = packet.canonical_bytes()
    bindings = RecipeGeneratedInputs(packet, runner, checkpoint=runner.checkpoint)
    seed = bindings.seed(
        Profile.BASE, case.fire, runner.finance.position(Profile.BASE), setup=case.setup
    )
    economics = bindings.economics_for(Profile.BASE, case.fire.plan.plan_id)
    assert economics is not None
    assert economics.entry_anchor == Decimal(103)
    assert Decimal(str(seed.economics["entry_price"])) == Decimal(103)
    assert economics.policy_source_ref == row.source_ref
    assert economics.protection.stop is not None
    assert prior.stop is not None
    assert economics.protection.stop.working_type is prior.stop.working_type
    assert economics.protection.stop.trigger_price == Decimal(99)
    assert economics.protection.take_profits == protection.take_profits
    assert economics.protection.trailing == protection.trailing
    assert seed.economics["sizing"] == fields["sizing"]
    assert seed.economics["invalidation_price"] == fields["invalidation_price"]
    assert packet.canonical_bytes() == original_bytes
    assert publication.economic_fields()["entry_price"] == "97"
    assert publication.entry_anchor == legacy_anchor


def bindings_with_original_native_inputs(
    case: NativeCase, inputs: RiskInputs
) -> RecipeGeneratedInputs:
    event = case.sources.raw[-1]
    snapshot = case.bindings.risk.at(event_order_key(event), event.available_ns)
    original = snapshot.publication
    publication = RiskSourcePublication.capture(
        before_event=original.before_event,
        source_ref=original.source_ref,
        available_ns=original.available_ns,
        inputs=inputs,
        policy=snapshot.policy,
        observation=snapshot.observation,
        derived=snapshot.derived,
        aggregate=snapshot.aggregate,
    )
    packet = changed(
        case.packet,
        risk_publications=(publication,),
        max_risk_publication_bytes=len(publication.canonical_bytes()),
    )
    runner = case.sources.runner
    return RecipeGeneratedInputs(packet, runner, checkpoint=runner.checkpoint)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("market", "MARKET_MISSING"),
        ("top", "TOP_MISSING"),
        ("stale", "TOP_STALE"),
        ("future", "TOP_FUTURE"),
        ("proxy", "BBO_PROXY"),
    ],
)
def test_actual_fire_requires_a_usable_original_measured_bid(
    case: NativeCase, fault: str, reason: str
) -> None:
    runner, event = case.sources.runner, case.sources.raw[-1]
    assert runner.finance is not None
    snapshot = case.bindings.risk.at(event_order_key(event), event.available_ns)
    market = snapshot.inputs.market(event.key)
    assert market is not None
    top = market.liquidity.top
    assert top is not None
    maximum = snapshot.policy.book_terms.max_price_age_ns
    assert maximum is not None
    if fault == "market":
        inputs = changed(snapshot.inputs, markets=())
    else:
        if fault == "top":
            liquidity = changed(market.liquidity, top=None)
        elif fault == "proxy":
            liquidity = changed(market.liquidity, source=LiquiditySource.LIQUIDITY_PROXY)
        else:
            at_ns = (
                event.available_ns + 1 if fault == "future" else event.available_ns - maximum - 1
            )
            liquidity = changed(market.liquidity, top=changed(top, as_of_utc_ns=at_ns))
        inputs = changed(snapshot.inputs, markets=(changed(market, liquidity=liquidity),))
    bindings = bindings_with_original_native_inputs(case, inputs)
    with pytest.raises(
        GeneratedInputsUnavailableError,
        match="GENERATED_ORIGINAL_ENTRY_QUOTE_UNAVAILABLE:" + reason,
    ):
        bindings.seed(
            Profile.BASE, case.fire, runner.finance.position(Profile.BASE), setup=case.setup
        )


@pytest.mark.parametrize("source", ["missing", "missing-terms", "future"])
def test_absent_current_economics_never_defaults_to_prior_entry_policy(
    case: NativeCase, source: str
) -> None:
    runner = case.sources.runner
    assert runner.finance is not None
    row = case.packet.economic_publications[0]
    rows = (
        ()
        if source == "missing"
        else (
            changed(
                row,
                economics_json='{"entry_price":"103"}'
                if source == "missing-terms"
                else row.economics_json,
                available_ns=row.available_ns + 1 if source == "future" else row.available_ns,
            ),
        )
    )
    bindings = RecipeGeneratedInputs(
        changed(case.packet, economic_publications=rows), runner, checkpoint=runner.checkpoint
    )
    expected = (
        "FINANCIAL_TERMS_REQUIRED" if source == "missing-terms" else "ENTRY_POLICY_UNAVAILABLE"
    )
    with pytest.raises(GeneratedInputsUnavailableError, match=expected):
        bindings.seed(
            Profile.BASE, case.fire, runner.finance.position(Profile.BASE), setup=case.setup
        )


def test_seed_requires_original_completed_setup(case: NativeCase) -> None:
    runner = case.sources.runner
    assert runner.finance is not None
    with pytest.raises(GeneratedInputsUnavailableError, match="ORIGINAL_FIRED_SETUP_REQUIRED"):
        case.bindings.seed(Profile.BASE, case.fire, runner.finance.position(Profile.BASE))


def test_kernel_uses_actual_profile_finance_and_current_native_incident(case: NativeCase) -> None:
    runner = case.sources.runner
    assert runner.finance is not None
    result = produced(case)
    facts = case.bindings.kernel(Profile.BASE, result, runner.finance.position(Profile.BASE))
    assert facts.state == runner.finance.state(Profile.BASE)
    assert facts.state is not None
    assert not facts.state.durable
    assert facts.observation is not None
    assert facts.observation.now_ns == case.sources.raw[-1].available_ns
    assert not facts.observation.reconciled
    assert facts.observation.data_bad
    assert facts.policy is not None
    assert facts.policy.guard is None
    assert facts.policy.funding == ()
    assert facts.inputs.accounts == ()
    assert facts.inputs.instruments == ()
    assert facts.inputs.fees == ()
    assert facts.inputs.global_quality.state is GlobalState.UNKNOWN
    assert facts.inputs.operating.ai_available is None
    assert facts.execution is not None
    assert facts.execution.reference_price == case.sources.raw[-1].price
    assert facts.execution.mark_price == Decimal("103.01")
    assert facts.execution.best_opposite == Decimal("103.04")
    assert facts.execution.now_utc_ns == runner.clock.now_utc_ns()
    assert facts.deadline_mono_ns == PROCESSING_DEADLINE
    assert facts.fill is None
    assert facts.statistics is None


@pytest.mark.parametrize("source", ["missing", "no-incident", "older-incident"])
def test_kernel_retains_missing_or_old_incident_source_errors(
    case: NativeCase, source: str
) -> None:
    runner = case.sources.runner
    assert runner.finance is not None
    row = case.packet.risk_publications[0]
    old_observation = RiskObservation(
        now_ns=case.sources.raw[-1].available_ns - 1,
        equity=Decimal(10_000),
        data_bad=True,
        no_brain=True,
        reconciled=False,
    )
    rows = (
        ()
        if source == "missing"
        else (
            changed(
                row,
                observation_json=(
                    None
                    if source == "no-incident"
                    else canonical_bytes(old_observation.model_dump()).decode("ascii")
                ),
            ),
        )
    )
    bindings = RecipeGeneratedInputs(
        changed(case.packet, risk_publications=rows), runner, checkpoint=runner.checkpoint
    )
    expected = {
        "missing": "RISK_PUBLICATION_UNAVAILABLE_AT_REPLAY_PREFIX",
        "no-incident": "CURRENT_INCIDENT_SOURCE_REQUIRED",
        "older-incident": "CURRENT_RISK_OBSERVATION_UNAVAILABLE",
    }[source]
    error = (
        GeneratedInputsUnavailableError if source == "no-incident" else RiskSourceUnavailableError
    )
    with pytest.raises(error, match=expected):
        bindings.kernel(Profile.BASE, produced(case), runner.finance.position(Profile.BASE))


def test_future_feature_availability_is_not_renewed_by_the_recipe(case: NativeCase) -> None:
    runner, event = case.sources.runner, case.sources.raw[0]
    assert runner.finance is not None
    original = case.packet.feature_publications[0]
    future = changed(original, available_ns=event.available_ns + 1)
    bindings = RecipeGeneratedInputs(
        changed(case.packet, feature_publications=(future,)), runner, checkpoint=runner.checkpoint
    )
    publications = bindings.publications(Profile.BASE, event, runner.finance.position(Profile.BASE))
    assert publications[0].available_ns == event.available_ns + 1
    assert publications[0].event.receipt_ms == event.available_ns // NS_PER_MS
    clock = ReplayClock(case.packet.job.experiment.window.start_ns)
    source = RawPlanSource(
        case.packet.job,
        clock,
        bar_capacity=60,
        plans=(),
        contexts={},
        bindings=(NativeReferenceBinding(event.key, event.key.symbol, (Timeframe.H1,)),),
        features=(),
        max_events=1,
        max_projections=2,
        checkpoint=runner.checkpoint,
    )
    for current in ReplayLoop(((event,),), clock):
        with pytest.raises(ValueError, match="must be available at its real boundary"):
            source.step(current, publications=publications)


@pytest.mark.parametrize(
    "quote", ["missing-market", "missing-mark", "missing-top", "future", "old"]
)
def test_native_execution_quotes_are_neither_defaulted_nor_refreshed(
    case: NativeCase, quote: str
) -> None:
    runner, event = case.sources.runner, case.sources.raw[-1]
    assert runner.finance is not None
    inputs = native_risk_inputs(event)
    market = inputs.markets[0]
    assert market.mark is not None
    assert market.liquidity.top is not None
    mark, top = market.mark, market.liquidity.top
    if quote in {"future", "old"}:
        captured = event.available_ns + 1 if quote == "future" else event.available_ns - 1
        mark = changed(mark, as_of_utc_ns=captured)
        top = changed(top, as_of_utc_ns=captured)
    market = changed(
        market,
        mark=None if quote == "missing-mark" else mark,
        liquidity=changed(market.liquidity, top=None if quote == "missing-top" else top),
    )
    inputs = changed(inputs, markets=() if quote == "missing-market" else (market,))
    publication = changed(
        case.packet.risk_publications[0],
        inputs_json=canonical_bytes(inputs.model_dump()).decode("ascii"),
    )
    bindings = RecipeGeneratedInputs(
        changed(case.packet, risk_publications=(publication,)), runner, checkpoint=runner.checkpoint
    )
    intent = produced(case)
    if quote == "old":
        facts = bindings.kernel(Profile.BASE, intent, runner.finance.position(Profile.BASE))
        retained = facts.inputs.markets[0]
        assert retained.mark is not None
        assert retained.liquidity.top is not None
        assert retained.mark.as_of_utc_ns == event.available_ns - 1
        assert retained.liquidity.top.as_of_utc_ns == event.available_ns - 1
        assert retained.mark.mark_price == Decimal("103.01")
        return
    expected = (
        "EXECUTION_QUOTE_NOT_YET_AVAILABLE"
        if quote == "future"
        else "MARK_OR_OPPOSITE_QUOTE_UNAVAILABLE"
    )
    with pytest.raises(RiskSourceUnavailableError, match=expected):
        bindings.kernel(Profile.BASE, intent, runner.finance.position(Profile.BASE))
