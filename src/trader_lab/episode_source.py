"""Retain original generated decision DATA before its later financial lifetime.

No report, LP5.2 grouping, cost decomposition or trading authority is created.
The original trigger hour and first native fill hour remain separate. Native
codecs retain the setup/FIRE/order rather than rebuilding them from a close.
"""

from collections.abc import Callable
<<<<<<< HEAD
=======
from dataclasses import asdict
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from enum import StrEnum
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter

from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_plan import Crp3Setup
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.lab_input import (
    GeneratedContextPublication,
    GeneratedStrategyNamespace,
    RiskSourcePublication,
)
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.latency_model import Profile
from trader_domain.native_wire import native_wire
from trader_domain.plan_eval import DecisionKind
from trader_domain.replay_merge import OrderKey
from trader_domain.risk_book import BookError, instrument_coin
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import Sha256Hex, content_hash
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
from trader_domain.strategy_definition import CodeRuleDefinition
<<<<<<< HEAD
from trader_domain.venue_content import core_content
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.venue_core import CoreOrder
from trader_lab.plan_source import GeneratedPlanFire

if TYPE_CHECKING:
    from trader_lab.finance import AcceptedRiskOriginal
    from trader_lab.generate import ProducedPlanIntent
    from trader_lab.risk_source import NativeRiskSnapshot

_SETUP = TypeAdapter(Crp3Setup)
_FIRE = TypeAdapter(GeneratedPlanFire)
_ORDER = TypeAdapter(CoreOrder)


class EpisodeSourceMissing(StrEnum):
    CONTEXT = "ORIGINAL_CONTEXT_PUBLICATION_UNAVAILABLE"
    RISK = "ORIGINAL_RISK_PUBLICATION_UNAVAILABLE"
    PAIR = "ORIGINAL_DECISION_PAIR_REFERENCE_UNAVAILABLE"
    COIN = "ORIGINAL_P4_COIN_MAPPING_UNAVAILABLE"
    CLUSTER = "ORIGINAL_P4_CLUSTER_UNAVAILABLE"
    REGIME = "ORIGINAL_REGIME_V0_UNAVAILABLE"
    TERCILE = "ORIGINAL_LIQUIDITY_TERCILE_UNAVAILABLE"
    SOURCE = "ORIGINAL_LP52_EVIDENCE_SOURCE_UNAVAILABLE"
    ECONOMICS = "ORIGINAL_GROSS_COST_DECOMPOSITION_UNAVAILABLE"
    INSTRUMENT = "ORIGINAL_ACCEPTED_INSTRUMENT_UNAVAILABLE"
    ENTRY_FILL = "ORIGINAL_NATIVE_ENTRY_FILL_UNAVAILABLE"


class EpisodeSourceRegistration(LabModel):
    job: JobSpec
    batch_id: Sha256Hex
    strategy: GeneratedStrategyNamespace
    definition: CodeRuleDefinition


class EpisodeDecisionSource(LabModel):
    format: Literal["P12_EPISODE_DECISION_V1"] = "P12_EPISODE_DECISION_V1"
    registration: EpisodeSourceRegistration
    profile: Profile
    intent: TradeIntent
    plan_id: Ref
    setup_origin_id: Ref
    occurrence: Nanoseconds
    trigger_event_ns: Nanoseconds
    fire_available_ns: Nanoseconds
    trigger_hour_ns: Nanoseconds
    replay_boundary: OrderKey
    source_event_ref: Ref
    projection_kind: Literal["REPLAY_MARKET", "ORIGINAL_FEATURE", "REPLAY_CLOCK"]
    original_setup_json: str
    original_fire_json: str
    context_publication: GeneratedContextPublication | None
    risk_publication: RiskSourcePublication | None
    pairing_ref: Ref | None
    plan_cluster_ref: Ref
    p4_coin: Ref | None
    p4_cluster_ref: Ref | None
    # Neither a registered selected_cell nor a plan predicate is an observed
    # classifier/tercile or an LP5.2 BOOK/SHADOW/CF source publication.
    regime_v0: None = None
    liquidity_tercile: None = None
    evidence_source: None = None
    missing: tuple[EpisodeSourceMissing, ...]


class EpisodeAcceptedSource(LabModel):
    format: Literal["P12_EPISODE_ENTRY_V1"] = "P12_EPISODE_ENTRY_V1"
    decision: EpisodeDecisionSource
    accepted_at_ns: Nanoseconds
    equity_for_sizing: RawDecimal
    verdict: RiskVerdict
    approval: ApprovedOrderIntent
    instrument: InstrumentRiskSpec | None
    native_order_id: Ref
    native_client_id: Ref
    original_order_json: str
    first_entry_fill_sha256: Sha256Hex | None
    first_entry_fill_ns: Nanoseconds | None
    first_entry_fill_hour_ns: Nanoseconds | None
    missing: tuple[EpisodeSourceMissing, ...]


def _bounded[T: LabModel](source: T, max_source_bytes: int, checkpoint: Callable[[], None]) -> T:
    checkpoint()
    if type(max_source_bytes) is not int or max_source_bytes <= 0:
        raise ValueError("episode source has an independent positive admitted byte allocation")
    if len(source.canonical_bytes()) > max_source_bytes:
        raise ValueError("episode source exceeds its original byte allocation")
    # The caller retains this completed source before its next checkpoint.
    return source


def _hour(at_ns: int) -> int:
    return bucket_open_ms(at_ns // NS_PER_MS, Timeframe.H1) * NS_PER_MS


def _p4_cluster(
    risk: "NativeRiskSnapshot | None", intent: TradeIntent, at_ns: int
) -> tuple[str | None, str | None, tuple[EpisodeSourceMissing, ...]]:
    unavailable = (EpisodeSourceMissing.COIN, EpisodeSourceMissing.CLUSTER)
    if risk is None or risk.policy.gate_policy is None:
        return None, None, unavailable
    mapping = risk.inputs.coin_mapping(intent.instrument_key)
    instrument = risk.inputs.instrument(intent.instrument_key)
    if (
        mapping is None
        or instrument is None
        or mapping.reference_symbol != intent.reference_symbol
        or not 0
        <= at_ns - mapping.as_of_ms * NS_PER_MS
        <= risk.policy.gate_policy.instrument_max_age_ns
    ):
        return None, None, unavailable
    try:
        # Original R7 identity helper enforces MATCHED/non-null fields, the
        # supported powers-of-ten multipliers and inverse multiplier one.
        coin = instrument_coin(risk.inputs, instrument)
    except BookError:
        return None, None, unavailable
    try:
        cluster = risk.policy.book_terms.cluster_of(coin)
    except BookError:
        return coin, None, (EpisodeSourceMissing.CLUSTER,)
    return coin, cluster, ()


def capture_episode_decision(  # noqa: PLR0913 -- Independent admitted source objects/publications, not policy defaults.
    registration: EpisodeSourceRegistration,
    profile: Profile,
    produced: "ProducedPlanIntent",
    setup: Crp3Setup,
    *,
    context_publication: GeneratedContextPublication | None,
    risk: "NativeRiskSnapshot | None",
    pairing_ref: str | None,
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> EpisodeDecisionSource:
    """Capture actual FIRE/intent/setup DATA before risk/accept can fail.

    pairing_ref is the caller's already-produced decision-pair reference. It is
    retained DATA and asserts neither paired execution nor an incumbent role.
    Missing labels stay missing; this function never classifies a regime/tercile.
    """
    checkpoint()
    if type(max_source_bytes) is not int or max_source_bytes <= 0:
        raise ValueError("episode source has an independent positive admitted byte allocation")
    job, definition, strategy = (
        registration.job,
        registration.definition,
        registration.strategy,
    )
    fire, intent = produced.fire, produced.intent
    projection, request = fire.projection, setup.request
    event = projection.raw_event
    if (
        job.context.book is not RiskBook.BACKTEST
        or intent.book is not RiskBook.BACKTEST
        or strategy.job_sha256 != job.digest()
        or projection.job_sha256 != job.digest()
        or strategy.definition_sha256 != definition.content_sha256()
        or intent.strategy_version_id != strategy.strategy_version_id
        or job.parameters_sha256 != content_hash(definition.param_values)
        or job.experiment.param_spec_sha256 != content_hash(definition.param_specs)
        or fire.decision.kind is not DecisionKind.FIRE
        or fire.occurrence != produced.ids.occurrence
        or intent.trigger_ref != f"{fire.plan.plan_id}#{fire.occurrence}"
        or intent.created_utc_ns != event.available_ns
        or intent.instrument_key != setup.key
        or setup.key != event.key
        or setup.definition_sha256 != strategy.definition_sha256
        or request is None
        or request.plan != fire.plan.spec
        or request.version.rule_version_id != definition.rule_version_id
        or request.version.lineage_id != definition.lineage_id
        or request.version.params != definition.param_values
    ):
        raise ValueError("episode decision retains its original registered setup/FIRE/intent")
    boundary = projection.replay_boundary
    if context_publication is not None and (
        context_publication.before_event != boundary
        or context_publication.available_ns > event.available_ns
    ):
        raise ValueError("episode context retains its actual FIRE boundary/publication time")
    if risk is not None and (
        risk.publication.before_event > boundary
        or risk.publication.available_ns > event.available_ns
        or risk.inputs.book is not RiskBook.BACKTEST
    ):
        raise ValueError("episode risk publication cannot follow its original decision")
    coin, cluster, cluster_missing = _p4_cluster(risk, intent, event.available_ns)
    missing = tuple(
        item
        for item, absent in (
            (EpisodeSourceMissing.CONTEXT, context_publication is None),
            (EpisodeSourceMissing.RISK, risk is None),
            (EpisodeSourceMissing.PAIR, pairing_ref is None),
        )
        if absent
    )
    return _bounded(
        EpisodeDecisionSource(
            registration=registration,
            profile=profile,
            intent=intent,
            plan_id=fire.plan.plan_id,
            setup_origin_id=request.origin_id,
            occurrence=fire.occurrence,
            trigger_event_ns=event.exchange_ns,
            fire_available_ns=event.available_ns,
            trigger_hour_ns=_hour(event.exchange_ns),
            replay_boundary=boundary,
            source_event_ref=projection.source_ref,
            projection_kind=projection.source_kind,
            original_setup_json=native_wire(_SETUP, setup),
            original_fire_json=native_wire(_FIRE, fire),
            context_publication=context_publication,
            risk_publication=None if risk is None else risk.publication,
            pairing_ref=pairing_ref,
            plan_cluster_ref=request.cluster,
            p4_coin=coin,
            p4_cluster_ref=cluster,
            missing=(
                *missing,
                *cluster_missing,
                EpisodeSourceMissing.REGIME,
                EpisodeSourceMissing.TERCILE,
                EpisodeSourceMissing.SOURCE,
                EpisodeSourceMissing.ECONOMICS,
            ),
        ),
        max_source_bytes,
        checkpoint,
    )


def bind_episode_order(
    decision: EpisodeDecisionSource,
    accepted: "AcceptedRiskOriginal",
    order: CoreOrder,
    *,
    max_source_bytes: int,
    checkpoint: Callable[[], None],
) -> EpisodeAcceptedSource:
    """Retain an actual owned native ENTRY join, without claiming a filled/closed episode."""
    checkpoint()
    request, approval, verdict = order.request, accepted.approval, accepted.verdict
    if (
        accepted.intent != decision.intent
        or verdict.decision is VerdictDecision.REJECTED
        or verdict.intent_id != decision.intent.intent_id
        or approval.intent_id != decision.intent.intent_id
        or approval.verdict_hash != verdict.verdict_hash
        or approval.inputs_hash != verdict.inputs_hash
        or approval.limit_set_hash != decision.registration.job.context.limit_set_hash
        or request.dispatch_key.intent_id != decision.intent.intent_id
        or request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
        or request.scope.book is not RiskBook.BACKTEST
        or request.key != decision.intent.instrument_key
        or request.key != approval.key
        or request.side is not approval.side
        or request.quantity > approval.quantity
        or request.reduce_only
        or order.ownership is not Ownership.OWN
    ):
        raise ValueError("episode entry requires its original accepted own PRIMARY native order")
    first = None if not order.fills else order.fills[0]
    if first is not None and first.order_id != order.order_id:
        raise ValueError("original first entry fill belongs to its native order")
    return _bounded(
        EpisodeAcceptedSource(
            decision=decision,
            accepted_at_ns=accepted.at_ns,
            equity_for_sizing=accepted.equity_for_sizing,
            verdict=verdict,
            approval=approval,
            instrument=accepted.instrument,
            native_order_id=order.order_id,
            native_client_id=request.client_id,
            original_order_json=native_wire(_ORDER, order),
<<<<<<< HEAD
            first_entry_fill_sha256=None if first is None else content_hash(core_content(first)),
=======
            first_entry_fill_sha256=None if first is None else content_hash(asdict(first)),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            first_entry_fill_ns=None if first is None else first.utc_ns,
            first_entry_fill_hour_ns=None if first is None else _hour(first.utc_ns),
            missing=(
                *decision.missing,
                *((EpisodeSourceMissing.INSTRUMENT,) if accepted.instrument is None else ()),
                *((EpisodeSourceMissing.ENTRY_FILL,) if first is None else ()),
            ),
        ),
        max_source_bytes,
        checkpoint,
    )
