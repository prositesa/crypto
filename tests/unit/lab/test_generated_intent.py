"""Actual raw-source FIRE -> original fresh intent -> concrete post-constructor risk case.

Registry identities, economic terms and feature publications are explicit synthetic
fixture DATA. UNKNOWN risk operands stay UNKNOWN: no real registry/quality, P4
approval, dispatch, financial outcome or whole-runtime acceptance is claimed here.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.lab import FAMILY, KEY, make_job
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import HOURS, MINUTES, composer_case
from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_plan_intent import fresh_intent_case
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.support import make_limits
from tests.unit.trigger.support.bridge import PASSING_COST
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_plan import compose_crp3_plan
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.guard_wire import GlobalSteps
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.market_quality import GlobalState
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
    TriggerParams,
    VirtualRuleAuthority,
    intent_of_plan,
)
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentSeed
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS, BarFrame, PredicateKind
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_ceilings import PaperAccount, PaperSteps, paper_guard_snapshot
from trader_domain.risk_inputs import CanarySource, GlobalQuality, OperatingFacts, RiskInputs
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_specs import CRP3_LINEAGE, K_F, Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venues import venue_of
from trader_lab.generate import (
    FreshKernelFacts,
    ProducedPlanIntent,
    address_generated_intent,
    produce_generated_intent,
)
from trader_lab.plan_source import (
    GeneratedPlanFire,
    NativeReferenceBinding,
    OriginalFeatureAtBoundary,
    PreparedCrp3Binding,
    RawPlanSource,
)
from trader_lab.runner import AddressedCase

# Independent product-contract pins for the original fixture operands.
assert RULE_PLAN_MAX_LIFE_MS == 3_600_000


@dataclass(frozen=True, slots=True)
class DeclaredRegistration:
    kind: str
    ref: str
    document_json: str
    sha256: str


@dataclass(frozen=True, slots=True)
class DeclaredStrategy:
    """Synthetic original namespace fields; no actual Core registrar acceptance claim."""

    strategy_version_id: str
    definition_sha256: str
    job_sha256: str
    registration: DeclaredRegistration


def family_bytes(definition: CodeRuleDefinition) -> bytes:
    return definition.content_bytes()


def declared_strategy(job: JobSpec, definition: CodeRuleDefinition) -> DeclaredStrategy:
    # Actual production uses the sole Core registrar's receipt; this fixture
    # supplies only declared namespace DATA with the same existing field contract.
    digest = definition.content_sha256()
    identity = f"{definition.strategy_id}@v{definition.major}.{definition.minor}#{digest[:8]}"
    raw = canonical_bytes(
        {
            "strategy_version_id": identity,
            "content_sha256": digest,
            "strategy_id": definition.strategy_id,
            "major": definition.major,
            "minor": definition.minor,
            "origin_stage": "LAB",
        }
    )
    return DeclaredStrategy(
        identity,
        digest,
        job.digest(),
        DeclaredRegistration(
            "STRATEGY_REGISTRATION", identity, raw.decode("ascii"), sha256(raw).hexdigest()
        ),
    )


@dataclass(frozen=True, slots=True)
class GeneratedCase:
    source: RawPlanSource
    fire: GeneratedPlanFire
    definition: CodeRuleDefinition
    authority: PlanAuthority
    seed: PlanIntentSeed
    ids: PlanIntentIds
    tail: AggTradePrint
    limits: RiskLimitSet
    family_rule_spec: bytes
    strategy: DeclaredStrategy


def generated_case(*, rule_hash: str | None = None, second_plan: bool = False) -> GeneratedCase:
    original = composer_case()
    plan_count = 2 if second_plan else 1
    definition, version = original.definition, original.version
    available_ns = original.events[-1].available_ns
    available_ms = available_ns // NS_PER_MS
    until_ms = available_ms + RULE_PLAN_MAX_LIFE_MS
    # These original owner helper values are synthetic registry/economic DATA.
    _, prior_authority, economic_seed, prior_ids = fresh_intent_case(
        book=RiskBook.BACKTEST, kind=AuthorityKind.LAB_ASSUMED_ARMED
    )
    scope = prior_authority.scope.model_copy(update={"symbols": (KEY.symbol,)})
    authority = PlanAuthority(
        reference=prior_authority.reference,
        registered=replace(
            prior_authority.registered,
            symbols=(KEY.symbol,),
            valid_until_utc_ns=until_ms * NS_PER_MS,
        ),
        scope=scope,
        coverage=None,
    )
    raw = tuple(
        AggTradePrint(
            exchange_ns=(available_ms + offset + 1) * NS_PER_MS,
            available_ns=(available_ms + offset + 1) * NS_PER_MS,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref="synthetic-original-generated-crossing",
            seq=MINUTES + offset + 1,
            trade_id=f"synthetic-original-generated-print-{offset}",
            price=price,
            quantity=Decimal(1),
            buyer_maker=False,
        )
        for offset, price in enumerate((Decimal("103.00"), Decimal("103.02"), Decimal("103.02")))
    )
    publication_ms = raw[0].available_ns // NS_PER_MS
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (KEY.symbol, GuardName.DATA_OK),
        (KEY.symbol, GuardName.EXEC_OK),
        (KEY.symbol, GuardName.FLAT),
        (KEY.symbol, GuardName.LIQ_OK),
        (KEY.symbol, GuardName.TF_OK),
    )
    features: list[TriggerEvent] = [
        GuardUpdate(index, available_ms, publication_ms, symbol, guard, holds=True)
        for index, (symbol, guard) in enumerate(guards)
    ]
    features.extend(
        (
            StateUpdate(
                len(features),
                available_ms,
                publication_ms,
                KEY.symbol,
                PredicateKind.REGIME_IS,
                BarFrame.NONE,
                "TREND_UP",
            ),
            StateUpdate(
                len(features) + 1,
                available_ms,
                publication_ms,
                "GLOBAL",
                PredicateKind.BTC_SHOCK,
                BarFrame.NONE,
                "NORMAL",
            ),
        )
    )
    limits = make_limits()
    base = make_job()
    job = changed(
        base,
        parameters_sha256=content_hash(definition.param_values),
        experiment=changed(
            base.experiment,
            rule_spec_sha256=sha256(family_bytes(definition)).hexdigest()
            if rule_hash is None
            else rule_hash,
            param_spec_sha256=content_hash(definition.param_specs),
            window=TimeWindow(start_ns=0, end_ns=until_ms * NS_PER_MS),
        ),
        context=changed(base.context, limit_set_hash=limits.content_hash),
    )
    source = RawPlanSource(
        job,
        ReplayClock(0),
        bar_capacity=(ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars,
        plans=(),
        contexts={},
        bindings=(NativeReferenceBinding(KEY, KEY.symbol, (Timeframe.H1,)),),
        features=tuple(
            OriginalFeatureAtBoundary(
                event_order_key(raw[0]),
                f"synthetic-original-generated-feature-{event.seq}",
                raw[0].available_ns,
                event,
            )
            for event in features
        ),
        max_events=len(original.events) + len(raw),
        # Native minutes + closed hours + features + each admission clock + native prints.
        max_projections=MINUTES + HOURS + len(features) + plan_count + len(raw),
        checkpoint=lambda: None,
        max_rule_observations=plan_count,
        max_plans=plan_count,
    )
    for event in ReplayLoop((original.events,), source.clock):
        source.step(event)
    setup = compose_crp3_plan(
        definition,
        version,
        key=KEY,
        facts=source.facts,
        clock=source.clock,
        origin_id="synthetic-original-generated-setup",
        cell=original.adaptation.cells[0].cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=until_ms,
        params=TriggerParams(),
    )
    assert setup.request is not None
    prepared = prepare_rule(
        setup.request,
        manifest=original.adaptation,
        now_exch_ms=available_ms,
        registrations=definition.param_specs,
        existing=None,
        records=(),
        max_records=plan_count,
    )
    assert prepared.stored is not None
    record = prepared.stored
    assert record.adapt_set_id is not None
    context = PlanContext(
        cell=AdaptCell(CellState.ON, record.adapt_set_id),
        cost=PASSING_COST,
        coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
        virtual_rule_authority=VirtualRuleAuthority(
            book=RiskBook.BACKTEST,
            kind=AuthorityKind.LAB_ASSUMED_ARMED,
            authority=authority,
            key=KEY,
            family=FAMILY,
        ),
    )
    source.add_prepared_rule(
        PreparedCrp3Binding(
            KEY,
            record,
            Crp3RuleSpec(
                plan=record.admitted.spec,
                version=version,
                registration=next(spec for spec in definition.param_specs if spec.name == K_F),
                timeframe=Timeframe.H1,
                tick=Decimal("0.01"),
            ),
        ),
        context,
    )
    if second_plan:
        other_setup = compose_crp3_plan(
            definition,
            version,
            key=KEY,
            facts=source.facts,
            clock=source.clock,
            origin_id="synthetic-original-second-generated-setup",
            cell=original.adaptation.cells[0].cell,
            family="CRYPTO",
            cluster="L1",
            valid_until_ms=until_ms - 1,
            params=TriggerParams(),
        )
        assert other_setup.request is not None
        other_prepared = prepare_rule(
            other_setup.request,
            manifest=original.adaptation,
            now_exch_ms=available_ms,
            registrations=definition.param_specs,
            existing=None,
            records=(record,),
            max_records=plan_count,
        )
        other_record = other_prepared.stored
        assert other_record is not None
        assert other_record.admitted.plan_id != record.admitted.plan_id
        source.add_prepared_rule(
            PreparedCrp3Binding(
                KEY,
                other_record,
                Crp3RuleSpec(
                    plan=other_record.admitted.spec,
                    version=version,
                    registration=next(spec for spec in definition.param_specs if spec.name == K_F),
                    timeframe=Timeframe.H1,
                    tick=Decimal("0.01"),
                ),
            ),
            context,
        )
    observed: list[GeneratedPlanFire] = []
    for event in ReplayLoop((raw[:2],), source.clock):
        observed.extend(source.step(event))
    assert len(observed) == plan_count
    fire = observed[0]
    assert fire.decision.kind is DecisionKind.FIRE
    assert source.fire(fire.plan.plan_id, fire.decision.seq, fire.occurrence) == fire
    seed = replace(
        economic_seed,
        instrument=KEY,
        economics={
            **economic_seed.economics,
            "entry_price": "103.00",
            "protection": {
                "stop": {"trigger_price": "100", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
            "invalidation_price": "99",
        },
        now_utc_ns=raw[1].available_ns,
        fire_ref_price=raw[1].price,
        adapt_set_id=fire.decision.adapt_set_id,
        authority_margin_ns=0,
    )
    strategy = declared_strategy(job, definition)
    ids = PlanIntentIds(
        **{
            **prior_ids.model_dump(),
            "occurrence": fire.occurrence,
            "strategy_version_id": strategy.strategy_version_id,
            "decision_id": authority.reference,
            "opportunity_id": None,
        }
    )
    return GeneratedCase(
        source,
        fire,
        definition,
        authority,
        seed,
        ids,
        raw[2],
        limits,
        family_bytes(definition),
        strategy,
    )


def produce(case: GeneratedCase) -> ProducedPlanIntent:
    return produce_generated_intent(
        case.source,
        case.fire,
        definition=case.definition,
        family_rule_spec=case.family_rule_spec,
        strategy=case.strategy,
        authority=case.authority,
        seed=case.seed,
        ids=case.ids,
    )


def fresh_facts(case: GeneratedCase, produced: ProducedPlanIntent) -> FreshKernelFacts:
    """Build current UNKNOWN operands after the intent; no captured facts are retimed."""
    return fresh_facts_at(case.source.clock, case.seed, case.limits, produced)


def fresh_facts_at(
    clock: ReplayClock, seed: PlanIntentSeed, limits: RiskLimitSet, produced: ProducedPlanIntent
) -> FreshKernelFacts:
    """Fresh declared UNKNOWN fixture inputs at this original replay clock boundary."""
    now = clock.now_utc_ns()
    mono = clock.monotonic_ns()
    _, _, _, _, _, original_policy = entry_case()
    assert original_policy.ceiling is not None
    guard, origin = paper_guard_snapshot(
        PaperAccount(
            book=RiskBook.BACKTEST,
            venues=(),
            as_of_ns=now,
            facts_seq=1,
            registered_authorities={produced.authority.reference: produced.authority.registered},
        ),
        original_policy.ceiling,
        PaperSteps(venues={}, fast=GlobalSteps(fast=Decimal(0), last_up_ns=None)),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    policy = replace(
        original_policy,
        guard=guard,
        guard_origin=origin,
        guard_leverage=None,
        funding=(),
        fast=produced.intent.fast_budget,
    )
    inputs = RiskInputs(
        book=RiskBook.BACKTEST,
        now_utc_ns=now,
        accounts=(),
        operating=OperatingFacts(
            as_of_utc_ns=now,
            ai_available=None,
            db_ok=None,
            audit_ok=None,
            malformed_ai_response=None,
        ),
        venue_operating=(),
        venue_authorizations=(),
        global_quality=GlobalQuality(state=GlobalState.UNKNOWN, ntc_codes=(), as_of_utc_ns=now),
        instruments=(),
        brackets=(),
        fees=(),
        markets=(),
        reservations=(),
        outcomes=(),
        live_authorization=None,
        venue_activations=(),
        coin_mappings=(),
    )
    scope = VenueScope(book=RiskBook.BACKTEST, venue_id=venue_of(KEY.segment), segment=KEY.segment)
    execution = PlanFacts(
        scope=scope,
        capabilities=VenueCapabilities(scope=scope),
        dispatch_key=DispatchKey(produced.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        role=ClientIdRole.ENT,
        revision=0,
        reference_price=seed.fire_ref_price,
        mark_price=Decimal("102.90"),
        liquidation_price=None,
        best_opposite=Decimal("103.04"),
        max_slippage_bps=policy.entry_slippage_bps,
        now_utc_ns=now,
        now_mono_ns=mono,
        gtd_s=900,
        gtx_ttl_s=900,
        resting_allowed=False,
        remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
        protection_deadline_mono_ns=mono,
    )
    return FreshKernelFacts(
        inputs=inputs,
        limits=limits,
        state=None,
        derived=None,
        policy=policy,
        aggregate=None,
        execution=execution,
        fill=None,
        deadline_mono_ns=PROCESSING_DEADLINE,
    )


def test_completed_raw_fire_constructs_original_intent_and_concrete_case() -> None:
    case = generated_case()
    produced = produce(case)
    expected = intent_of_plan(case.fire.plan, case.authority, case.seed, case.ids)
    assert produced.intent == expected
    assert produced.intent.intent_id == expected.intent_id
    assert produced.intent.plan_id == case.fire.plan.plan_id
    assert produced.intent.trigger_ref == f"{case.fire.plan.plan_id}#{case.fire.occurrence}"
    assert produced.fire == case.source.snapshot().fires[0]
    facts = fresh_facts(case, produced)
    addressed = address_generated_intent(case.source, produced, facts)
    assert isinstance(addressed, AddressedCase)
    assert addressed.event_key == case.fire.projection.replay_boundary
    assert addressed.operands.intent is produced.intent
    assert addressed.operands.execution.dispatch_key.intent_id == produced.intent.intent_id
    assert addressed.operands.execution.now_mono_ns == case.source.clock.monotonic_ns()
    assert addressed.operands.inputs.global_quality.state is GlobalState.UNKNOWN
    assert addressed.operands.inputs.accounts == ()
    assert addressed.operands.policy is not None
    assert addressed.operands.policy.guard is not None
    assert addressed.operands.policy.guard.total_latch
    assert addressed.operands.policy.fast


def test_two_actual_plans_fire_on_one_event_with_distinct_native_intents_and_dispatch_keys() -> (
    None
):
    case = generated_case(second_plan=True)
    fires = case.source.snapshot().fires
    assert len(fires) == 2
    assert len({fire.plan.plan_id for fire in fires}) == 2
    assert fires[0].projection.replay_boundary == fires[1].projection.replay_boundary
    assert fires[0].decision.seq == fires[1].decision.seq
    assert tuple(fire.occurrence for fire in fires) == (1, 1)
    produced = tuple(produce(replace(case, fire=fire)) for fire in fires)
    for fire, result in zip(fires, produced, strict=True):
        assert case.source.fire(fire.plan.plan_id, fire.decision.seq, fire.occurrence) == fire
        assert result.intent == intent_of_plan(fire.plan, case.authority, case.seed, case.ids)
        assert result.intent.plan_id == fire.plan.plan_id
        assert result.intent.trigger_ref == f"{fire.plan.plan_id}#1"
        assert result.intent.opportunity_id is None
        assert result.intent.decision_id == case.authority.reference
        assert result.intent.strategy_version_id == case.strategy.strategy_version_id
        assert case.ids.occurrence == fire.occurrence == 1
    assert produced[0].intent.intent_id != produced[1].intent.intent_id
    keys = tuple(
        DispatchKey(row.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0) for row in produced
    )
    assert keys[0] != keys[1]


def test_job_semantic_hash_mismatch_does_not_rebind_an_actual_completed_fire() -> None:
    case = generated_case(rule_hash="c" * 64)
    assert case.source.fire(case.fire.plan.plan_id, case.fire.decision.seq, case.fire.occurrence)
    with pytest.raises(ValueError, match="family, selected candidate and registered job"):
        produce(case)


def test_later_native_boundary_retains_fire_and_refuses_its_old_clock() -> None:
    case = generated_case()
    for event in ReplayLoop(((case.tail,),), case.source.clock):
        case.source.step(event)
    assert case.source.fire(
        case.fire.plan.plan_id, case.fire.decision.seq, case.fire.occurrence
    ) == (case.fire)
    with pytest.raises(ValueError, match="actual completed FIRE and current native clock"):
        produce(case)


@pytest.mark.parametrize("fault", ["occurrence", "seed_clock", "seed_price"])
def test_fresh_inputs_keep_the_original_fire_occurrence_clock_and_price(fault: str) -> None:
    case = generated_case()
    if fault == "occurrence":
        case = replace(
            case, ids=case.ids.model_copy(update={"occurrence": case.ids.occurrence + 1})
        )
    elif fault == "seed_clock":
        case = replace(case, seed=replace(case.seed, now_utc_ns=case.seed.now_utc_ns + 1))
    else:
        case = replace(case, seed=replace(case.seed, fire_ref_price=Decimal("103.03")))
    with pytest.raises(ValueError, match="job, registration, virtual grant and FIRE inputs"):
        produce(case)


@pytest.mark.parametrize("fault", ["guard", "dispatch", "execution_clock", "fast"])
def test_addressed_case_rejects_unbound_original_guard_dispatch_clock_or_budget(fault: str) -> None:
    case = generated_case()
    produced = produce(case)
    facts = fresh_facts(case, produced)
    if fault == "guard":
        assert facts.policy.guard is not None
        facts = replace(
            facts,
            policy=replace(
                facts.policy, guard=replace(facts.policy.guard, registered_authorities={})
            ),
        )
    elif fault == "dispatch":
        # A different actual original-factory intent supplies this negative dispatch identity.
        other = intent_of_plan(
            case.fire.plan,
            case.authority,
            case.seed,
            case.ids.model_copy(update={"occurrence": case.ids.occurrence + 1}),
        )
        assert other.intent_id != produced.intent.intent_id
        facts = replace(
            facts,
            execution=replace(
                facts.execution,
                dispatch_key=replace(facts.execution.dispatch_key, intent_id=other.intent_id),
            ),
        )
    elif fault == "execution_clock":
        facts = replace(
            facts,
            execution=replace(facts.execution, now_mono_ns=facts.execution.now_mono_ns + 1),
        )
    else:
        facts = replace(facts, policy=replace(facts.policy, fast=False))
    with pytest.raises(ValueError, match="original guard, limits, clocks and dispatch identity"):
        address_generated_intent(case.source, produced, facts)
