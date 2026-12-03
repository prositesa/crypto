"""Original generated setup/FIRE metadata capture; synthetic inputs, real producers.

These controls never supply a successful risk verdict, role, gross/cost number,
or LP5.2 observation. They prove only source retention and native-entry refusal
for a genuinely unrelated original financial case. Product runtime is separate.
"""

from dataclasses import dataclass, replace

import pytest
from pydantic import TypeAdapter

from tests.unit.lab import test_generated_intent as generated_module
from tests.unit.lab.test_generated_intent import GeneratedCase, fresh_facts, generated_case, produce
from tests.unit.lab.test_reference_finance import finance_case, runner
from tests.unit.risk.engine_support import entry_case
from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_plan import Crp3Setup, compose_crp3_plan
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.lab_input import (
    GeneratedContextPublication,
    GeneratedStrategyNamespace,
    RiskSourcePublication,
)
from trader_domain.lab_spec import RegistrationSource
from trader_domain.latency_model import Profile
from trader_domain.learn_adapt import CellKey, RuleVersion
from trader_domain.native_wire import decode_native_wire
from trader_domain.plan_eval import TriggerParams
from trader_domain.replay_events import event_order_key
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import ReplayClock
from trader_domain.risk_inputs import CoinMatch
from trader_domain.risk_records import content_hash
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venues import InstrumentKey
from trader_lab.episode_source import (
    EpisodeDecisionSource,
    EpisodeSourceMissing,
    EpisodeSourceRegistration,
    bind_episode_order,
    capture_episode_decision,
)
from trader_lab.generate import ProducedPlanIntent
from trader_lab.plan_source import GeneratedPlanFire
from trader_lab.risk_source import NativeRiskSnapshot
from trader_lab.runner import AddressedCase

SOURCE_CAP = 1_048_576


@dataclass(frozen=True, slots=True)
class SourceCase:
    original: GeneratedCase
    produced: ProducedPlanIntent
    setup: Crp3Setup
    registration: EpisodeSourceRegistration
    context: GeneratedContextPublication
    risk: NativeRiskSnapshot


def source_case(monkeypatch: pytest.MonkeyPatch) -> SourceCase:
    setups: list[Crp3Setup] = []

    def observe_setup(  # noqa: PLR0913 -- Exact original public constructor spy; no outcome replacement.
        definition: CodeRuleDefinition,
        version: RuleVersion,
        *,
        key: InstrumentKey,
        facts: ReplayMarketFacts,
        clock: ReplayClock,
        origin_id: str,
        cell: CellKey,
        family: str,
        cluster: str,
        valid_until_ms: int,
        params: TriggerParams,
    ) -> Crp3Setup:
        setup = compose_crp3_plan(
            definition,
            version,
            key=key,
            facts=facts,
            clock=clock,
            origin_id=origin_id,
            cell=cell,
            family=family,
            cluster=cluster,
            valid_until_ms=valid_until_ms,
            params=params,
        )
        setups.append(setup)
        return setup

    with monkeypatch.context() as scoped:
        scoped.setattr(generated_module, "compose_crp3_plan", observe_setup)
        original = generated_case()
    assert len(setups) == 1
    produced = produce(original)
    namespace = original.strategy
    registration = EpisodeSourceRegistration(
        job=original.source.job,
        batch_id=content_hash("independent synthetic episode-source batch"),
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
        definition=original.definition,
    )
    fire = produced.fire
    context = GeneratedContextPublication.capture(
        before_event=fire.projection.replay_boundary,
        source_ref="synthetic original context publication",
        available_ns=fire.projection.raw_event.available_ns,
        context=original.source.contexts[fire.plan.plan_id],
    )
    facts = fresh_facts(original, produced)
    publication = RiskSourcePublication.capture(
        before_event=fire.projection.replay_boundary,
        source_ref="synthetic original UNKNOWN risk publication",
        available_ns=fire.projection.raw_event.available_ns,
        inputs=facts.inputs,
        policy=facts.policy,
        observation=facts.observation,
        derived=facts.derived,
        aggregate=facts.aggregate,
    )
    risk = NativeRiskSnapshot(
        publication=publication,
        inputs=facts.inputs,
        policy=facts.policy,
        observation=facts.observation,
        derived=facts.derived,
        aggregate=facts.aggregate,
    )
    return SourceCase(original, produced, setups[0], registration, context, risk)


def capture(case: SourceCase, *, cap: int = SOURCE_CAP) -> EpisodeDecisionSource:
    return capture_episode_decision(
        case.registration,
        Profile.BASE,
        case.produced,
        case.setup,
        context_publication=case.context,
        risk=case.risk,
        pairing_ref=None,
        max_source_bytes=cap,
        checkpoint=lambda: None,
    )


def test_actual_original_setup_fire_intent_and_publication_bytes_are_retained(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = source_case(monkeypatch)
    source = capture(case)
    assert source.intent == case.produced.intent
    assert source.plan_id == case.produced.fire.plan.plan_id
    assert source.occurrence == case.produced.fire.occurrence
    assert case.setup.request is not None
    assert source.setup_origin_id == case.setup.request.origin_id
    assert decode_native_wire(TypeAdapter(Crp3Setup), source.original_setup_json) == case.setup
    assert (
        decode_native_wire(TypeAdapter(GeneratedPlanFire), source.original_fire_json)
        == case.produced.fire
    )
    assert source.context_publication == case.context
    assert source.risk_publication == case.risk.publication
    assert EpisodeDecisionSource.from_bytes(source.canonical_bytes()) == source
    event = case.produced.fire.projection.raw_event
    assert source.trigger_event_ns == event.exchange_ns
    assert source.fire_available_ns == event.available_ns
    assert source.trigger_hour_ns == (
        bucket_open_ms(event.exchange_ns // NS_PER_MS, Timeframe.H1) * NS_PER_MS
    )
    assert source.regime_v0 is None
    assert source.liquidity_tercile is None
    assert source.evidence_source is None
    assert source.pairing_ref is None
    assert EpisodeSourceMissing.PAIR in source.missing
    assert EpisodeSourceMissing.CLUSTER in source.missing
    assert EpisodeSourceMissing.REGIME in source.missing
    assert EpisodeSourceMissing.ECONOMICS in source.missing


def test_actual_p4_cluster_does_not_use_the_plan_coverage_cluster(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = source_case(monkeypatch)
    _, mapping_inputs, _, _, _, _ = entry_case()
    # Keep original synthetic mapping objects and their own stamps, not renewed flags.
    inputs = case.risk.inputs.model_copy(update={"coin_mappings": mapping_inputs.coin_mappings})
    publication = RiskSourcePublication.capture(
        before_event=case.risk.publication.before_event,
        source_ref=case.risk.publication.source_ref,
        available_ns=case.risk.publication.available_ns,
        inputs=inputs,
        policy=case.risk.policy,
        observation=case.risk.observation,
        derived=case.risk.derived,
        aggregate=case.risk.aggregate,
    )
    risk = replace(case.risk, publication=publication, inputs=inputs)
    source = capture(replace(case, risk=risk))
    assert source.plan_cluster_ref == "L1"
    assert source.p4_coin == "BTC"
    assert source.p4_cluster_ref == "BTC"
    assert EpisodeSourceMissing.CLUSTER not in source.missing
    assert source.evidence_source is None


def test_absent_original_publications_stay_missing_not_empty_healthy_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = source_case(monkeypatch)
    source = capture_episode_decision(
        case.registration,
        Profile.STRESS,
        case.produced,
        case.setup,
        context_publication=None,
        risk=None,
        pairing_ref=None,
        max_source_bytes=SOURCE_CAP,
        checkpoint=lambda: None,
    )
    assert source.context_publication is None
    assert source.risk_publication is None
    assert source.p4_cluster_ref is None
    assert EpisodeSourceMissing.CONTEXT in source.missing
    assert EpisodeSourceMissing.RISK in source.missing


@pytest.mark.parametrize("kind", ["context", "risk"])
def test_future_original_publication_is_not_attached_to_an_earlier_fire(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    case = source_case(monkeypatch)
    later = case.produced.fire.projection.raw_event.available_ns + 1
    context, risk = case.context, case.risk
    if kind == "context":
        context = context.model_copy(update={"available_ns": later})
    else:
        risk = replace(
            risk, publication=risk.publication.model_copy(update={"available_ns": later})
        )
    with pytest.raises(ValueError, match=r"publication|decision"):
        capture(replace(case, context=context, risk=risk))


def test_real_source_encoding_respects_its_external_byte_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = source_case(monkeypatch)
    original = capture(case)
    boundary = len(original.canonical_bytes())
    assert capture(case, cap=boundary) == original
    with pytest.raises(ValueError, match="byte allocation"):
        capture(case, cap=boundary - 1)
    with pytest.raises(ValueError, match="positive admitted"):
        capture(case, cap=0)


def test_a_genuine_unrelated_native_accept_cannot_be_attached_to_the_generated_fire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = source_case(monkeypatch)
    decision = capture(case)
    job, event, operands, finance = finance_case()
    result = runner(job, operands, finance).replay(
        ((event,),), (AddressedCase(event_order_key(event), operands),)
    )
    assert result.financial
    native = result.financial[0]
    assert native.accepted
    order = next(
        order
        for order in native.engine.orders
        if order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
    )
    with pytest.raises(ValueError, match="original accepted own PRIMARY"):
        bind_episode_order(
            decision,
            native.accepted[0],
            order,
            max_source_bytes=SOURCE_CAP,
            checkpoint=lambda: None,
        )


@pytest.mark.parametrize("unavailable", ["UNMAPPED", "FUTURE"])
def test_unmatched_or_future_coin_mapping_never_becomes_a_point_in_time_cluster(
    monkeypatch: pytest.MonkeyPatch, unavailable: str
) -> None:
    case = source_case(monkeypatch)
    _, original, _, _, _, _ = entry_case()
    mapping = original.coin_mappings[0]
    if unavailable == "UNMAPPED":
        mapping = mapping.model_copy(update={"match": CoinMatch.UNMAPPED})
    else:
        observed_ms = case.produced.fire.projection.raw_event.available_ns // NS_PER_MS
        mapping = mapping.model_copy(update={"as_of_ms": observed_ms + 1})
    inputs = case.risk.inputs.model_copy(update={"coin_mappings": (mapping,)})
    publication = RiskSourcePublication.capture(
        before_event=case.risk.publication.before_event,
        source_ref=case.risk.publication.source_ref,
        available_ns=case.risk.publication.available_ns,
        inputs=inputs,
        policy=case.risk.policy,
        observation=case.risk.observation,
        derived=case.risk.derived,
        aggregate=case.risk.aggregate,
    )
    source = capture(replace(case, risk=replace(case.risk, publication=publication, inputs=inputs)))
    assert source.risk_publication == publication
    assert source.p4_coin is None
    assert source.p4_cluster_ref is None
    assert EpisodeSourceMissing.COIN in source.missing
    assert EpisodeSourceMissing.CLUSTER in source.missing
