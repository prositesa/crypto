"""LE6 pure reducers: one slow score, execution quality, cells and recovery.

All records are DATA. Core must bind the source references, causal orders, actual
elapsed spans and existing unified setback history before publishing any effect.
Raw UTC is retained for display; it is never repaired or used as observation order.
"""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Literal, Self, cast

from pydantic import AfterValidator, Field, StrictBool, StrictInt, model_validator

from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Symbol
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import (
    STATE_FACTOR,
    SYMBOL_MAX_NS,
    CellChange,
    CellKey,
    ExecChange,
    RuleState,
    SymbolChange,
    Tercile,
)
from trader_domain.learn_admission import (
    AdmissionFacts,
    AdmissionPolicy,
    Setback,
    _loss_hold,
    _retired,
)
from trader_domain.learn_records import LearningRawDecimal, LearningRecordDecimal
from trader_domain.learn_seq import CusumState, h_for_arl0
from trader_domain.learn_stats import LEARN_CTX, bounds, quantize, shrink, winsor
from trader_domain.learn_vocab import FreezeMode, ReasonCode
from trader_domain.risk_records import Sha256Hex

D = Decimal
DAY_NS = 86_400_000_000_000
Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
Order = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
Positive = Annotated[LearningRawDecimal, Field(gt=0)]
NonNegative = Annotated[LearningRawDecimal, Field(ge=0)]
Factor = Annotated[LearningRawDecimal, Field(ge=0, le=1)]


def _level(value: Decimal) -> Decimal:
    if value not in (D(0), D("0.5"), D(1)):
        raise ValueError("learning factors use 0, 0.5 or 1")
    return value


Level = Annotated[Factor, AfterValidator(_level)]


class DecayHold(StrEnum):
    OBSERVATION_MISSING = "OBSERVATION_MISSING"
    CAUSAL_ORDER_NOT_NEW = "CAUSAL_ORDER_NOT_NEW"
    REFERENCE_MISSING = "REFERENCE_MISSING"
    SHADOW_THINNING_MISSING = "SHADOW_THINNING_MISSING"
    FREEZE_BLOCKED = "FREEZE_BLOCKED"
    LOSS_FACTS_MISSING = "LOSS_FACTS_MISSING"
    LOSS_EVENT = "LOSS_EVENT"
    SETBACK_WINDOW_MISSING = "SETBACK_WINDOW_MISSING"
    LINEAGE_RETIRED = "LINEAGE_RETIRED"
    FRESH_EVIDENCE_MISSING = "FRESH_EVIDENCE_MISSING"
    EVIDENCE_FLOOR = "EVIDENCE_FLOOR"
    ELAPSED_MISSING = "ELAPSED_MISSING"
    AGE_FLOOR = "AGE_FLOOR"
    LATEST_LOSS = "LATEST_LOSS"
    COST_VERSION_MISSING = "COST_VERSION_MISSING"
    COST_VERSION_EVIDENCE_MISSING = "COST_VERSION_EVIDENCE_MISSING"
    QUALITY_FACTS_MISSING = "QUALITY_FACTS_MISSING"
    ROLLBACK_ORIGIN_MISSING = "ROLLBACK_ORIGIN_MISSING"
    PENDING_ROLLBACK = "PENDING_ROLLBACK"


class RulePolicy(LabModel):
    policy_hash: Sha256Hex
    shift_r: Positive
    bad_floor_r: LearningRawDecimal
    sigma_floor_r: Annotated[LearningRawDecimal, Field(ge=D("0.5"))]
    winsor_r: Positive
    arl0_throttle: Positive
    arl0_off: Positive


class ExecPolicy(LabModel):
    policy_hash: Sha256Hex
    slip_k_bps: Positive
    sigma_floor_bps: Annotated[LearningRawDecimal, Field(ge=D("0.5"))]
    arl0: Positive
    min_new_cost_fills: Annotated[StrictInt, Field(ge=1)]


class RegimePolicy(LabModel):
    policy_hash: Sha256Hex
    min_n_eff: Positive
    shrink_n0: Positive
    up_step_days: Annotated[StrictInt, Field(ge=1)]


class SymbolPolicy(LabModel):
    policy_hash: Sha256Hex
    min_attempts: Annotated[StrictInt, Field(ge=1)]
    slip_cap_share: Annotated[LearningRawDecimal, Field(ge=0, le=1)]
    rejects_24h: Annotated[StrictInt, Field(ge=1)]
    throttle_days: Annotated[StrictInt, Field(ge=1)]
    max_days: Annotated[StrictInt, Field(ge=1, le=SYMBOL_MAX_NS // DAY_NS)]
    multiplier: Annotated[Level, Field(le=D("0.5"))]

    @model_validator(mode="after")
    def _duration(self) -> Self:
        if self.throttle_days > self.max_days:
            raise ValueError("symbol throttle duration exceeds its original maximum")
        return self


class RecoveryPolicy(LabModel):
    policy_hash: Sha256Hex
    arl0_throttled: Positive
    arl0_off: Positive
    min_observations: Annotated[StrictInt, Field(ge=1)]
    min_n_eff: Positive
    min_days: Annotated[StrictInt, Field(ge=1)]
    throttled_min_days: Annotated[StrictInt, Field(ge=1)]
    probation_trades: Annotated[StrictInt, Field(ge=1)]
    probation_days: Annotated[StrictInt, Field(ge=1)]


class ObservationCut(LabModel):
    order: Order
    recorded_utc_ns: Nanoseconds
    source_ref: Ref


class RuleObservation(ObservationCut):
    source: Literal["BOOK", "SHADOW"]
    value_r: LearningRecordDecimal | None
    thinning_ref: Ref | None


class FreshEvidence(LabModel):
    source_ref: Ref
    start_order: Order
    through_order: Order
    observations: Count
    n_eff: NonNegative | None
    latest_value_r: LearningRecordDecimal | None
    elapsed_ns: Nanoseconds | None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.through_order < self.start_order:
            raise ValueError("fresh evidence uses its actual ordered source cut")
        if self.n_eff is not None and self.n_eff > self.observations:
            raise ValueError("effective count cannot exceed its original observations")
        return self


class ControlFacts(LabModel):
    mode: FreezeMode | None
    admission: AdmissionFacts | None
    admission_order: Order | None
    admission_policy: AdmissionPolicy


class SetbackAge(LabModel):
    change_ref: Ref
    elapsed_ns: Nanoseconds | None


class StrikeHistory(LabModel):
    """The existing unified history, with actual owner-measured ages at this cut."""

    setbacks: tuple[Setback, ...]
    ages: tuple[SetbackAge, ...]
    through_order: Order


class SlowMonitor(LabModel):
    """ONE score. cusum.h is clip_h/throttle_h; off_h reads the same score."""

    version_ref: Ref
    reference_ref: Ref
    cusum: CusumState
    clip_h: Positive
    off_h: Positive

    @classmethod
    def register(
        cls,
        *,
        version_ref: str,
        reference_ref: str,
        mu_ref: Decimal,
        sigma_ref: Decimal,
        policy: RulePolicy,
        probation: bool,
    ) -> "SlowMonitor":
        if policy.arl0_off <= policy.arl0_throttle:
            raise ValueError("OFF ARL0 exceeds THROTTLE ARL0")
        with localcontext(LEARN_CTX):
            bad = min(mu_ref - policy.shift_r, policy.bad_floor_r)
            score = CusumState.register(
                mu_ref=mu_ref,
                mu_bad=bad,
                sigma_ref=max(sigma_ref, policy.sigma_floor_r),
                arl0=policy.arl0_throttle,
                upper=False,
                fir=probation,
            )
            return cls(
                version_ref=version_ref,
                reference_ref=reference_ref,
                cusum=score,
                clip_h=score.h,
                off_h=h_for_arl0(score.k, policy.arl0_off),
            )


class RollbackRequest(LabModel):
    change_ref: Ref
    source_ref: Ref
    order: Order
    recorded_utc_ns: Nanoseconds


class RuleSnapshot(LabModel):
    cell: CellKey
    version_ref: Ref
    state: RuleState
    slow: SlowMonitor | None
    changed_order: Count
    gate_order: Count | None
    changed_utc_ns: Nanoseconds
    last_order: Count
    origin_change_ref: Ref | None
    pending_rollback: RollbackRequest | None

    @model_validator(mode="after")
    def _version(self) -> Self:
        if self.slow is not None and self.slow.version_ref != self.version_ref:
            raise ValueError("one slow monitor belongs to its exact rule version")
        return self


class AnytimeRetirement(LabModel):
    source_ref: Ref
    start_order: Order
    through_order: Order
    upper_r: LearningRecordDecimal


class CostRaiseRequest(LabModel):
    cost_model_version: Ref
    source_ref: Ref
    order: Order
    recorded_utc_ns: Nanoseconds


class ExecSnapshot(LabModel):
    family: ContractFamily
    tercile: Tercile
    cost_model_version: Ref
    multiplier: Annotated[Level, Field(ge=D("0.5"))]
    monitor: CusumState | None
    last_order: Count
    pending_raise: CostRaiseRequest | None


class CostVersionEvidence(LabModel):
    source_ref: Ref
    old_version: Ref
    new_version: Ref
    from_order: Order
    through_order: Order
    fills: Count | None


class ExecObservation(ObservationCut):
    cost_model_version: Ref | None
    realised_slippage_bps: LearningRecordDecimal | None
    modelled_slippage_bps: LearningRecordDecimal | None
    sigma_ref_bps: NonNegative | None
    latest_value_r: LearningRecordDecimal | None
    cost_update: CostVersionEvidence | None


class RegimeSnapshot(LabModel):
    cell: CellKey
    multiplier: Level
    changed_order: Count
    changed_utc_ns: Nanoseconds
    last_order: Count


class RegimeObservation(ObservationCut):
    mean_r: LearningRecordDecimal | None
    sd_r: NonNegative | None
    parent_mean_r: LearningRecordDecimal | None
    evidence: FreshEvidence | None


class SymbolSnapshot(LabModel):
    symbol: Symbol
    multiplier: Level
    started_utc_ns: Nanoseconds | None
    until_utc_ns: Nanoseconds | None
    duration_ns: Nanoseconds | None
    max_duration_ns: Nanoseconds | None
    last_order: Count


class SymbolObservation(ObservationCut):
    attempts: Count | None
    slip_cap_hits: Count | None
    protection_incident: StrictBool | None
    rejects_24h: Count | None
    market_integrity_failed: StrictBool | None
    elapsed_since_start_ns: Nanoseconds | None


class RecoverySnapshot(LabModel):
    anchor_order: Count
    upper: CusumState | None
    last_order: Count


class RecoveryObservation(RuleObservation):
    evidence: FreshEvidence | None
    shrunk_mean_r: LearningRecordDecimal | None
    book_trades: Count | None


@dataclass(frozen=True, slots=True)
class DecayStep[T]:
    state: T
    change: CellChange | ExecChange | SymbolChange | None
    reason: ReasonCode | None
    holds: tuple[DecayHold, ...]
    cost_raise: CostRaiseRequest | None
    rollback: RollbackRequest | None


@dataclass(frozen=True, slots=True)
class RecoveryStep:
    rule: RuleSnapshot
    recovery: RecoverySnapshot
    change: CellChange | None
    reason: ReasonCode | None
    holds: tuple[DecayHold, ...]


def _step[T](
    state: T,
    *,
    change: CellChange | ExecChange | SymbolChange | None = None,
    reason: ReasonCode | None = None,
    holds: tuple[DecayHold, ...] = (),
    cost_raise: CostRaiseRequest | None = None,
    rollback: RollbackRequest | None = None,
) -> DecayStep[T]:
    return DecayStep(state, change, reason, tuple(dict.fromkeys(holds)), cost_raise, rollback)


def _frozen(control: ControlFacts) -> bool:
    return control.mode not in (FreezeMode.OFF, FreezeMode.HOLD)


def _loss_bar(
    control: ControlFacts, order: int, latest_value_r: Decimal | None
) -> tuple[DecayHold, ...]:
    holds: list[DecayHold] = []
    if control.mode is not FreezeMode.OFF:
        holds.append(DecayHold.FREEZE_BLOCKED)
    if (
        control.admission is None
        or control.admission_order is None
        or control.admission_order < order
    ):
        holds.append(DecayHold.LOSS_FACTS_MISSING)
    else:
        loss = _loss_hold(control.admission, control.admission_policy)
        if loss is None:
            holds.append(DecayHold.LOSS_FACTS_MISSING)
        elif loss:
            holds.append(DecayHold.LOSS_EVENT)
    if latest_value_r is None:
        holds.append(DecayHold.OBSERVATION_MISSING)
    elif latest_value_r < 0:
        holds.append(DecayHold.LATEST_LOSS)
    return tuple(holds)


def _retirement(
    cell: CellKey,
    observation: ObservationCut,
    control: ControlFacts,
    history: StrikeHistory | None,
) -> tuple[bool | None, tuple[DecayHold, ...]]:
    if history is not None and history.through_order >= observation.order:
        ages = {item.change_ref: item.elapsed_ns for item in history.ages}
        relevant = tuple(
            item for item in history.setbacks if item.scope.lineage_id == cell.lineage_id
        )
        if any(ages.get(item.change_ref) is None for item in relevant):
            return None, (DecayHold.SETBACK_WINDOW_MISSING,)
        window_ns = control.admission_policy.retire_window_days * DAY_NS
        count = sum(
            1
            for item in relevant
            if (age := ages[item.change_ref]) is not None and age <= window_ns
        )
        return _retired(count, control.admission_policy), ()
    return None, (DecayHold.SETBACK_WINDOW_MISSING,)


def _fresh(evidence: FreshEvidence | None, anchor: int, order: int) -> bool:
    return (
        evidence is not None
        and evidence.start_order > anchor
        and evidence.through_order >= evidence.start_order
        and evidence.through_order <= order
    )


def _rule_change(rule: RuleSnapshot, new: RuleState) -> CellChange:
    return CellChange(
        cell=rule.cell,
        field="STATE",
        old=STATE_FACTOR[rule.state],
        new=STATE_FACTOR[new],
        old_state=rule.state,
        new_state=new,
    )


def _transition(rule: RuleSnapshot, state: RuleState, observation: ObservationCut) -> RuleSnapshot:
    return rule.model_copy(
        update={
            "state": state,
            "changed_order": observation.order,
            "changed_utc_ns": observation.recorded_utc_ns,
        }
    )


def _advance_slow(
    rule: RuleSnapshot, observation: RuleObservation, policy: RulePolicy
) -> tuple[RuleSnapshot, tuple[DecayHold, ...]]:
    updated = rule.model_copy(update={"last_order": observation.order})
    if observation.value_r is None:
        return updated, (DecayHold.OBSERVATION_MISSING,)
    if observation.source == "SHADOW" and observation.thinning_ref is None:
        return updated, (DecayHold.SHADOW_THINNING_MISSING,)
    if rule.slow is None:
        return updated, (DecayHold.REFERENCE_MISSING,)
    value = winsor(observation.value_r, lower=-policy.winsor_r, upper=policy.winsor_r)
    return updated.model_copy(
        update={"slow": rule.slow.model_copy(update={"cusum": rule.slow.cusum.update(value)})}
    ), ()


def step_rule_state(
    rule: RuleSnapshot,
    observation: RuleObservation,
    *,
    policy: RulePolicy,
    control: ControlFacts,
    history: StrikeHistory | None,
    anytime: AnytimeRetirement | None,
) -> DecayStep[RuleSnapshot]:
    """Consume the one version score. Probation THROTTLE requests the original rollback."""
    if observation.order <= rule.last_order:
        return _step(rule, holds=(DecayHold.CAUSAL_ORDER_NOT_NEW,))
    if rule.state is RuleState.RETIRED:
        return _step(rule, holds=(DecayHold.LINEAGE_RETIRED,))
    retired, holds = _retirement(rule.cell, observation, control, history)
    updated, observation_holds = _advance_slow(rule, observation, policy)
    holds += observation_holds
    negative_bound = (
        anytime is not None
        and rule.gate_order is not None
        and anytime.start_order > rule.gate_order
        and anytime.through_order <= observation.order
        and anytime.through_order >= anytime.start_order
        and anytime.upper_r < 0
    )
    target: RuleState | None = RuleState.RETIRED if retired or negative_bound else None
    reason = ReasonCode.STRATEGY_RETIRED if target is not None else None
    slow = updated.slow
    rollback = updated.pending_rollback
    if target is None and slow is not None:
        if rule.state is RuleState.PROBATION and slow.cusum.alarm:
            if rollback is None and rule.origin_change_ref is None:
                holds += (DecayHold.ROLLBACK_ORIGIN_MISSING,)
            elif rollback is None:
                rollback = RollbackRequest(
                    change_ref=cast("str", rule.origin_change_ref),
                    source_ref=observation.source_ref,
                    order=observation.order,
                    recorded_utc_ns=observation.recorded_utc_ns,
                )
                updated = updated.model_copy(update={"pending_rollback": rollback})
            reason = ReasonCode.ROLLBACK_CUSUM
        elif slow.cusum.score > slow.off_h:
            target, reason = RuleState.OFF, ReasonCode.DECAY_OFF
        elif rule.state is RuleState.ACTIVE and slow.cusum.alarm:
            target, reason = RuleState.THROTTLED, ReasonCode.DECAY_THROTTLE
    if _frozen(control):
        return _step(
            updated, reason=reason, holds=(*holds, DecayHold.FREEZE_BLOCKED), rollback=rollback
        )
    if target is None or target is rule.state:
        return _step(updated, reason=reason, holds=holds, rollback=rollback)
    return _step(
        _transition(updated, target, observation),
        change=_rule_change(rule, target),
        reason=reason,
        holds=holds,
        rollback=rollback,
    )


def _exec_monitor(sigma_ref: Decimal, policy: ExecPolicy) -> CusumState:
    # Upper CUSUM reference zero; its standardized k is slip_k_bps / sigma.
    # register computes that k and solves the same LE1 Siegmund threshold.
    with localcontext(LEARN_CTX):
        return CusumState.register(
            mu_ref=2 * policy.slip_k_bps,
            mu_bad=D(0),
            sigma_ref=max(sigma_ref, policy.sigma_floor_bps),
            arl0=policy.arl0,
            upper=True,
            fir=False,
        )


def _cost_clear_holds(
    state: ExecSnapshot, observation: ExecObservation, policy: ExecPolicy, control: ControlFacts
) -> tuple[DecayHold, ...]:
    evidence = observation.cost_update
    holds = _loss_bar(control, observation.order, observation.latest_value_r)
    after = state.last_order if state.pending_raise is None else state.pending_raise.order
    if (
        evidence is None
        or evidence.old_version != state.cost_model_version
        or evidence.new_version != observation.cost_model_version
        or evidence.new_version == state.cost_model_version
        or evidence.from_order <= after
        or not evidence.from_order <= evidence.through_order <= observation.order
    ):
        return (*holds, DecayHold.COST_VERSION_EVIDENCE_MISSING)
    if evidence.fills is None:
        holds += (DecayHold.FRESH_EVIDENCE_MISSING,)
    elif evidence.fills < policy.min_new_cost_fills:
        holds += (DecayHold.EVIDENCE_FLOOR,)
    if observation.sigma_ref_bps is None:
        holds += (DecayHold.REFERENCE_MISSING,)
    return holds


def _new_cost_version(
    state: ExecSnapshot, observation: ExecObservation, policy: ExecPolicy, control: ControlFacts
) -> DecayStep[ExecSnapshot]:
    holds = _cost_clear_holds(state, observation, policy, control)
    if holds:
        retained = state.model_copy(update={"last_order": observation.order})
        return _pending_exec(retained, control, holds)
    updated = state.model_copy(
        update={
            "cost_model_version": observation.cost_model_version,
            "multiplier": D(1),
            "monitor": _exec_monitor(cast("Decimal", observation.sigma_ref_bps), policy),
            "last_order": observation.order,
            "pending_raise": None,
        }
    )
    change = (
        None
        if state.multiplier == 1
        else ExecChange(family=state.family, tercile=state.tercile, old=state.multiplier, new=D(1))
    )
    return _step(updated, change=change, reason=ReasonCode.COST_MODEL_RAISE)


def _pending_exec(
    state: ExecSnapshot, control: ControlFacts, holds: tuple[DecayHold, ...]
) -> DecayStep[ExecSnapshot]:
    request = state.pending_raise
    if request is None:
        return _step(state, holds=holds)
    if _frozen(control):
        return _step(state, holds=(*holds, DecayHold.FREEZE_BLOCKED), cost_raise=request)
    change = (
        None
        if state.multiplier == D("0.5")
        else ExecChange(
            family=state.family, tercile=state.tercile, old=state.multiplier, new=D("0.5")
        )
    )
    return _step(
        state.model_copy(update={"multiplier": D("0.5")}),
        change=change,
        reason=ReasonCode.EXEC_THROTTLE,
        holds=holds,
        cost_raise=request,
    )


def exec_step(
    state: ExecSnapshot, observation: ExecObservation, *, policy: ExecPolicy, control: ControlFacts
) -> DecayStep[ExecSnapshot]:
    """Execution quality only; retain the cost raise until a genuinely new version clears it."""
    if observation.order <= state.last_order:
        return _step(state, holds=(DecayHold.CAUSAL_ORDER_NOT_NEW,), cost_raise=state.pending_raise)
    if observation.cost_model_version is None:
        return _step(state, holds=(DecayHold.COST_VERSION_MISSING,), cost_raise=state.pending_raise)
    if observation.cost_model_version != state.cost_model_version:
        return _new_cost_version(state, observation, policy, control)
    holds: tuple[DecayHold, ...] = ()
    monitor = state.monitor
    if observation.realised_slippage_bps is None or observation.modelled_slippage_bps is None:
        holds = (DecayHold.OBSERVATION_MISSING,)
    else:
        if monitor is None and observation.sigma_ref_bps is not None:
            monitor = _exec_monitor(observation.sigma_ref_bps, policy)
        if monitor is None:
            holds = (DecayHold.REFERENCE_MISSING,)
        else:
            with localcontext(LEARN_CTX):
                monitor = monitor.update(
                    observation.realised_slippage_bps - observation.modelled_slippage_bps
                )
    request = state.pending_raise
    if monitor is not None and monitor.alarm and request is None:
        request = CostRaiseRequest(
            cost_model_version=state.cost_model_version,
            source_ref=observation.source_ref,
            order=observation.order,
            recorded_utc_ns=observation.recorded_utc_ns,
        )
    updated = state.model_copy(
        update={"monitor": monitor, "last_order": observation.order, "pending_raise": request}
    )
    return _pending_exec(updated, control, holds)


def _up_evidence_holds(
    evidence: FreshEvidence | None, anchor: int, observation: ObservationCut, *, days: int
) -> tuple[DecayHold, ...]:
    if evidence is None or not _fresh(evidence, anchor, observation.order):
        return (DecayHold.FRESH_EVIDENCE_MISSING,)
    if evidence.elapsed_ns is None:
        return (DecayHold.ELAPSED_MISSING,)
    if evidence.elapsed_ns < days * DAY_NS:
        return (DecayHold.AGE_FLOOR,)
    return ()


def _regime_input_holds(
    observation: RegimeObservation, policy: RegimePolicy
) -> tuple[DecayHold, ...]:
    evidence = observation.evidence
    if evidence is None or evidence.n_eff is None:
        return (DecayHold.FRESH_EVIDENCE_MISSING,)
    if evidence.n_eff < policy.min_n_eff:
        return (DecayHold.EVIDENCE_FLOOR,)
    if observation.mean_r is None or observation.sd_r is None or observation.parent_mean_r is None:
        return (DecayHold.OBSERVATION_MISSING,)
    return ()


def regime_level(
    state: RegimeSnapshot,
    observation: RegimeObservation,
    *,
    policy: RegimePolicy,
    control: ControlFacts,
    history: StrikeHistory | None,
) -> DecayStep[RegimeSnapshot]:
    """Existing fixed-n0 shrink/bounds; down immediately, up one level on fresh evidence."""
    if observation.order <= state.last_order:
        return _step(state, holds=(DecayHold.CAUSAL_ORDER_NOT_NEW,))
    input_holds = _regime_input_holds(observation, policy)
    if input_holds:
        return _step(state, holds=input_holds)
    evidence = cast("FreshEvidence", observation.evidence)
    estimate = shrink(
        cast("Decimal", observation.mean_r),
        cast("Decimal", observation.sd_r),
        cast("Decimal", evidence.n_eff),
        cast("Decimal", observation.parent_mean_r),
        policy.shrink_n0,
    )
    interval = bounds(estimate.mean, estimate.standard_error)
    desired = D(0) if interval.upper < 0 else D("0.5") if interval.lower < 0 else D(1)
    updated = state.model_copy(update={"last_order": observation.order})
    if desired == state.multiplier:
        return _step(updated)
    if desired < state.multiplier:
        if _frozen(control):
            return _step(updated, holds=(DecayHold.FREEZE_BLOCKED,))
        reason = ReasonCode.REGIME_DOWN
    else:
        holds = _loss_bar(control, observation.order, evidence.latest_value_r)
        holds += _up_evidence_holds(
            evidence, state.changed_order, observation, days=policy.up_step_days
        )
        retired, retirement_holds = _retirement(state.cell, observation, control, history)
        holds += retirement_holds
        if retired:
            holds += (DecayHold.LINEAGE_RETIRED,)
        if holds:
            return _step(updated, holds=holds)
        desired = D("0.5") if state.multiplier == 0 else D(1)
        reason = ReasonCode.REGIME_UP
    change = CellChange(
        cell=state.cell,
        field="REGIME",
        old=state.multiplier,
        new=desired,
        old_state=None,
        new_state=None,
    )
    return _step(
        updated.model_copy(
            update={
                "multiplier": desired,
                "changed_order": observation.order,
                "changed_utc_ns": observation.recorded_utc_ns,
            }
        ),
        change=change,
        reason=reason,
    )


def _symbol_quality(observation: SymbolObservation, policy: SymbolPolicy) -> bool | None:
    share = None
    if observation.attempts is not None and observation.slip_cap_hits is not None:
        share = observation.attempts >= policy.min_attempts and (
            Fraction(observation.slip_cap_hits, observation.attempts)
            > Fraction(policy.slip_cap_share)
            if observation.attempts
            else False
        )
    rejects = (
        None if observation.rejects_24h is None else observation.rejects_24h >= policy.rejects_24h
    )
    values = (share, rejects, observation.protection_incident, observation.market_integrity_failed)
    return True if any(value is True for value in values) else None if None in values else False


def _symbol_without_span(state: SymbolSnapshot, policy: SymbolPolicy) -> DecayStep[SymbolSnapshot]:
    holds = (DecayHold.ELAPSED_MISSING,)
    if state.until_utc_ns is None or policy.multiplier >= state.multiplier:
        return _step(state, holds=holds)
    # The original authorised expiry is known. Missing extension-age facts do
    # not prohibit this independently known reduction within the same expiry.
    change = SymbolChange(
        symbol=state.symbol,
        old=state.multiplier,
        new=policy.multiplier,
        until_ns=state.until_utc_ns,
    )
    return _step(
        state.model_copy(update={"multiplier": policy.multiplier}),
        change=change,
        reason=ReasonCode.SYMBOL_THROTTLE,
        holds=holds,
    )


def symbol_throttle_step(
    state: SymbolSnapshot,
    observation: SymbolObservation,
    *,
    policy: SymbolPolicy,
    mode: FreezeMode | None,
) -> DecayStep[SymbolSnapshot]:
    """Only quality adds/extends a throttle. Expiry is already authorised, not a learned release."""
    current = state
    if state.until_utc_ns is not None and observation.recorded_utc_ns >= state.until_utc_ns:
        current = state.model_copy(update={"multiplier": D(1)})
    if observation.order <= state.last_order:
        return _step(current, holds=(DecayHold.CAUSAL_ORDER_NOT_NEW,))
    updated = current.model_copy(update={"last_order": observation.order})
    quality = _symbol_quality(observation, policy)
    if quality is not True:
        missing = (DecayHold.QUALITY_FACTS_MISSING,) if quality is None else ()
        return _step(updated, holds=missing)
    if mode not in (FreezeMode.OFF, FreezeMode.HOLD):
        return _step(updated, holds=(DecayHold.FREEZE_BLOCKED,))
    duration, maximum = policy.throttle_days * DAY_NS, policy.max_days * DAY_NS
    started = observation.recorded_utc_ns
    holds: tuple[DecayHold, ...] = ()
    if current.multiplier < 1:
        if (
            current.started_utc_ns is None
            or current.duration_ns is None
            or current.max_duration_ns is None
        ):
            return _symbol_without_span(updated, policy)
        started, maximum = current.started_utc_ns, current.max_duration_ns
        if observation.elapsed_since_start_ns is None:
            holds = (DecayHold.ELAPSED_MISSING,)
            duration = current.duration_ns
        else:
            duration = max(
                current.duration_ns, min(maximum, observation.elapsed_since_start_ns + duration)
            )
    until = started + duration
    multiplier = min(current.multiplier, policy.multiplier)
    if multiplier == current.multiplier and until == current.until_utc_ns:
        return _step(updated, holds=holds)
    change = SymbolChange(
        symbol=state.symbol, old=current.multiplier, new=multiplier, until_ns=until
    )
    return _step(
        updated.model_copy(
            update={
                "multiplier": multiplier,
                "started_utc_ns": started,
                "until_utc_ns": until,
                "duration_ns": duration,
                "max_duration_ns": maximum,
            }
        ),
        change=change,
        reason=ReasonCode.SYMBOL_THROTTLE,
        holds=holds,
    )


def _recovery_upper(
    rule: RuleSnapshot, policy: RecoveryPolicy, rule_policy: RulePolicy
) -> CusumState:
    slow = cast("SlowMonitor", rule.slow)
    reference = slow.cusum.reference_mean
    with localcontext(LEARN_CTX):
        bad = min(reference - rule_policy.shift_r, rule_policy.bad_floor_r)
    return CusumState.register(
        mu_ref=reference,
        mu_bad=bad,
        sigma_ref=slow.cusum.sigma_ref,
        arl0=policy.arl0_off if rule.state is RuleState.OFF else policy.arl0_throttled,
        upper=True,
        fir=False,
    )


def _recovery_evidence_holds(
    rule: RuleSnapshot,
    observation: RecoveryObservation,
    policy: RecoveryPolicy,
    control: ControlFacts,
    history: StrikeHistory | None,
) -> tuple[DecayHold, ...]:
    evidence = observation.evidence
    holds = _loss_bar(control, observation.order, observation.value_r)
    retired, retirement_holds = _retirement(rule.cell, observation, control, history)
    holds += retirement_holds
    if retired:
        holds += (DecayHold.LINEAGE_RETIRED,)
    if rule.state is RuleState.OFF and observation.source != "SHADOW":
        holds += (DecayHold.FRESH_EVIDENCE_MISSING,)
    if observation.source == "SHADOW" and observation.thinning_ref is None:
        holds += (DecayHold.SHADOW_THINNING_MISSING,)
    days = (
        policy.probation_days
        if rule.state is RuleState.PROBATION
        else (policy.min_days if rule.state is RuleState.OFF else policy.throttled_min_days)
    )
    holds += _up_evidence_holds(evidence, rule.changed_order, observation, days=days)
    if evidence is None or evidence.n_eff is None:
        holds += (DecayHold.FRESH_EVIDENCE_MISSING,)
    elif evidence.n_eff < policy.min_n_eff:
        holds += (DecayHold.EVIDENCE_FLOOR,)
    latest = None if evidence is None else evidence.latest_value_r
    if latest is None:
        holds += (DecayHold.OBSERVATION_MISSING,)
    elif latest < 0:
        holds += (DecayHold.LATEST_LOSS,)
    return holds


def _advance_recovery(
    rule: RuleSnapshot,
    recovery: RecoverySnapshot,
    observation: RecoveryObservation,
    policy: RecoveryPolicy,
    rule_policy: RulePolicy,
) -> RecoverySnapshot:
    upper = recovery.upper
    if recovery.anchor_order != rule.changed_order or upper is None:
        upper = (
            None
            if rule.state is RuleState.PROBATION
            else _recovery_upper(rule, policy, rule_policy)
        )
    if (
        upper is not None
        and observation.value_r is not None
        and (observation.source != "SHADOW" or observation.thinning_ref is not None)
        and (rule.state is not RuleState.OFF or observation.source == "SHADOW")
    ):
        value = winsor(observation.value_r, lower=-rule_policy.winsor_r, upper=rule_policy.winsor_r)
        upper = upper.update(value)
    return RecoverySnapshot(
        anchor_order=rule.changed_order, upper=upper, last_order=observation.order
    )


def _recovery_floor_holds(
    rule: RuleSnapshot,
    advanced: RecoverySnapshot,
    observation: RecoveryObservation,
    policy: RecoveryPolicy,
) -> tuple[DecayHold, ...]:
    holds: tuple[DecayHold, ...] = ()
    slow = cast("SlowMonitor", rule.slow)
    if rule.state is RuleState.PROBATION:
        if observation.book_trades is None:
            holds += (DecayHold.FRESH_EVIDENCE_MISSING,)
        elif observation.book_trades < policy.probation_trades:
            holds += (DecayHold.EVIDENCE_FLOOR,)
        if slow.cusum.alarm:
            holds += (DecayHold.PENDING_ROLLBACK,)
        return holds
    upper, evidence = advanced.upper, observation.evidence
    if upper is None or not upper.alarm:
        holds += (DecayHold.EVIDENCE_FLOOR,)
    if rule.state is RuleState.THROTTLED and slow.cusum.score != 0:
        holds += (DecayHold.EVIDENCE_FLOOR,)
    if rule.state is RuleState.OFF:
        if (
            evidence is None
            or upper is None
            or (
                evidence.observations < policy.min_observations
                or upper.observations < policy.min_observations
            )
        ):
            holds += (DecayHold.EVIDENCE_FLOOR,)
        if observation.shrunk_mean_r is None:
            holds += (DecayHold.FRESH_EVIDENCE_MISSING,)
        elif observation.shrunk_mean_r <= 0:
            holds += (DecayHold.EVIDENCE_FLOOR,)
    return holds


def recovery_step(
    rule: RuleSnapshot,
    recovery: RecoverySnapshot,
    observation: RecoveryObservation,
    *,
    policy: RecoveryPolicy,
    rule_policy: RulePolicy,
    control: ControlFacts,
    history: StrikeHistory | None,
) -> RecoveryStep:
    """Restart the upper statistic at the actual down step; never infer elapsed time."""
    if observation.order <= recovery.last_order or observation.order <= rule.changed_order:
        return RecoveryStep(rule, recovery, None, None, (DecayHold.CAUSAL_ORDER_NOT_NEW,))
    if rule.state not in (RuleState.THROTTLED, RuleState.OFF, RuleState.PROBATION):
        inactive_holds = (DecayHold.LINEAGE_RETIRED,) if rule.state is RuleState.RETIRED else ()
        return RecoveryStep(rule, recovery, None, None, inactive_holds)
    if rule.slow is None:
        return RecoveryStep(rule, recovery, None, None, (DecayHold.REFERENCE_MISSING,))
    if rule.pending_rollback is not None:
        return RecoveryStep(rule, recovery, None, None, (DecayHold.PENDING_ROLLBACK,))
    holds = _recovery_evidence_holds(rule, observation, policy, control, history)
    advanced = _advance_recovery(rule, recovery, observation, policy, rule_policy)
    holds += _recovery_floor_holds(rule, advanced, observation, policy)
    if holds:
        return RecoveryStep(rule, advanced, None, None, tuple(dict.fromkeys(holds)))
    target = RuleState.PROBATION if rule.state is RuleState.OFF else RuleState.ACTIVE
    updated = _transition(rule, target, observation)
    if target is RuleState.PROBATION:
        # The same registered down monitor restarts at FIR h/2. No h is
        # re-estimated, no second down score is created, and no history is replayed.
        with localcontext(LEARN_CTX):
            fir = replace(rule.slow.cusum, score=quantize(rule.slow.cusum.h / 2), observations=0)
        updated = updated.model_copy(update={"slow": rule.slow.model_copy(update={"cusum": fir})})
    reset = RecoverySnapshot(
        anchor_order=observation.order, upper=None, last_order=observation.order
    )
    reason = (
        ReasonCode.RECOVERY_PROBATION
        if target is RuleState.PROBATION
        else ReasonCode.PROBATION_PASSED
    )
    return RecoveryStep(updated, reset, _rule_change(rule, target), reason, ())
