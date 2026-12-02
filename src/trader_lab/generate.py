"""Bind a real raw-source FIRE to the single original fresh intent/risk path.

Core supplies its actual registered identities, economic seed and current risk /
execution operands. These two stages create the intent before PlanFacts needs its
intent_id; no prior TradeIntent, placeholder dispatch identity or approval callback
is an input. Original decide/dispatch/financial kernels remain the executor.
"""

from dataclasses import dataclass

from trader_domain.clock import NS_PER_MS
from trader_domain.exec_plan import PlanFacts
from trader_domain.plan_eval import DecisionKind, LastTrade, intent_of_plan
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentSeed
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.risk_evaluate import AggregateContext, DerivedInputs, EvaluationPolicy
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import AuthorityKind, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import RiskObservation, RiskState
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_lab.plan_source import GeneratedPlanFire, RawPlanSource
from trader_lab.runner import AddressedCase, FillWindow, KernelOperands, ReplayStatisticsRequest


@dataclass(frozen=True, slots=True)
class ProducedPlanIntent:
    fire: GeneratedPlanFire
    authority: PlanAuthority
    seed: PlanIntentSeed
    ids: PlanIntentIds
    intent: TradeIntent


@dataclass(frozen=True, slots=True, kw_only=True)
class FreshKernelFacts:
    """Original kernel operand types, built after the real fresh intent exists."""

    inputs: RiskInputs
    limits: RiskLimitSet
    state: RiskState | None
    derived: DerivedInputs | None
    policy: EvaluationPolicy
    aggregate: AggregateContext | None
    execution: PlanFacts
    fill: FillWindow | None
    deadline_mono_ns: int
    statistics: ReplayStatisticsRequest | None = None
    observation: RiskObservation | None = None


def _current_fire(source: RawPlanSource, fire: GeneratedPlanFire) -> AggTradePrint:
    projection, decision = fire.projection, fire.decision
    event, trigger = projection.raw_event, projection.trigger
    if not isinstance(event, AggTradePrint) or not isinstance(trigger, LastTrade):
        raise TypeError("fresh P1 binding requires its actual native trade-print crossing")
    if (
        source.fire(fire.plan.plan_id, decision.seq, fire.occurrence) != fire
        or decision.kind is not DecisionKind.FIRE
        or decision.plan_id != fire.plan.plan_id
        or decision.rv != fire.plan.spec.rv
        or projection.job_sha256 != source.job_sha256
        or projection.replay_boundary != event_order_key(event)
        or trigger.seq != decision.seq
        or trigger.exch_ms != event.exchange_ns // NS_PER_MS
        or trigger.receipt_ms != event.available_ns // NS_PER_MS
        or trigger.symbol != fire.plan.spec.symbol
        or trigger.price != event.price
        or source.clock.now_utc_ns() != event.available_ns
    ):
        raise ValueError(
            "fresh intent joins the actual completed FIRE and current native clock/price"
        )
    return event


def produce_generated_intent(
    source: RawPlanSource,
    fire: GeneratedPlanFire,
    *,
    definition: CodeRuleDefinition,
    authority: PlanAuthority,
    seed: PlanIntentSeed,
    ids: PlanIntentIds,
) -> ProducedPlanIntent:
    """Call original intent_of_plan on a completed raw-source decision.

    The StrategyVersionId in ids comes from Core's actual registry lookup. No
    rv_ parsing, registry minting or assertion of issuer authenticity occurs here.
    The current bounded path uses native reference prices; nonidentity reference
    translation needs its original CoinMap binding rather than ticker/price guesses.
    """
    source.checkpoint()
    event = _current_fire(source, fire)
    job = source.job
    context = source.contexts[fire.plan.plan_id]
    virtual = context.virtual_rule_authority
    if (
        job.context.book is not RiskBook.BACKTEST
        or job.experiment.rule_spec_sha256 != definition.content_sha256()
        or job.experiment.param_spec_sha256 != content_hash(definition.param_specs)
        or job.parameters_sha256 != content_hash(definition.param_values)
        or definition.rule_version_id != fire.plan.spec.rv
        or definition.lineage_id != fire.plan.spec.lineage_id
        or definition.side is not fire.plan.spec.side
        or virtual is None
        or virtual.authority != authority
        or virtual.key != event.key
        or seed.book is not job.context.book
        or seed.authority_kind is not AuthorityKind.LAB_ASSUMED_ARMED
        or seed.instrument != event.key
        or seed.now_utc_ns != event.available_ns
        or seed.fire_ref_price != event.price
        or seed.adapt_set_id != fire.decision.adapt_set_id
        or ids.occurrence != fire.occurrence
    ):
        raise ValueError(
            "fresh producer retains actual job, registration, virtual grant and FIRE inputs"
        )
    intent = intent_of_plan(fire.plan, authority, seed, ids)
    # The caller retains this concrete result before doing subsequent work. A
    # post-constructor deadline belongs at that caller's next immutable checkpoint.
    return ProducedPlanIntent(fire, authority, seed, ids, intent)


def address_generated_intent(
    source: RawPlanSource,
    produced: ProducedPlanIntent,
    facts: FreshKernelFacts,
) -> AddressedCase:
    """Join actual post-constructor risk/execution facts; no gate answer is supplied."""
    source.checkpoint()
    event = _current_fire(source, produced.fire)
    intent = produced.intent
    guard = facts.policy.guard
    if (
        facts.inputs.book is not RiskBook.BACKTEST
        or facts.inputs.now_utc_ns != event.available_ns
        or facts.limits.content_hash != source.job.context.limit_set_hash
        or facts.execution.now_utc_ns != event.available_ns
        or facts.execution.now_mono_ns != source.clock.monotonic_ns()
        or facts.execution.dispatch_key.intent_id != intent.intent_id
        or facts.execution.reference_price != event.price
        or guard is None
        or guard.registered_authorities.get(produced.authority.reference)
        != produced.authority.registered
        or facts.policy.fast != intent.fast_budget
    ):
        raise ValueError(
            "fresh case retains actual original guard, limits, clocks and dispatch identity"
        )
    return AddressedCase(
        event_order_key(event),
        KernelOperands(
            intent=intent,
            inputs=facts.inputs,
            limits=facts.limits,
            state=facts.state,
            derived=facts.derived,
            policy=facts.policy,
            aggregate=facts.aggregate,
            execution=facts.execution,
            fill=facts.fill,
            deadline_mono_ns=facts.deadline_mono_ns,
            statistics=facts.statistics,
            observation=facts.observation,
        ),
    )
