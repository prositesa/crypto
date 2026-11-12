"""LE10 admission of one LOOSEN or TIGHTEN candidate: step caps, cooldowns, caps (pure L0).

Learning PLAN 5.5 ("Step caps", "Cooldowns and rate limits", e-LOND numbering), 5.6 (the
doubled evidence of an ESTIMATE-carried LOOSEN), 5.7 (quarantine by vector hash) and 3.3 G4
(no LOOSEN inside a loss event). This is the pure code behind the future ChangeGate admission:
a deterministic function of caller-supplied typed facts and a caller-owned policy. No clock,
entropy, I/O, storage, configuration default or trader import. A verdict is DATA; it applies,
journals and authenticates nothing. Core binds the real history, journal order and sources.
The StudyVerdict names the variant it measured: its ``variant_ref`` must be the
``new_rule_version_id`` of every ParamChange member (the version PreRegistration ties to a
registered variant), else the verdict is a DATA error. Core (ChangeGate) still binds the
verdict's ``prereg_hash`` to this candidate's registration in the trial ledger, the
``lab_pair_ref`` to the Lab record of this exact pair and a pair's joint frequency prediction
to that record: nothing here proves those three. Core (ChangeGate) also binds ``budget`` to
the candidate lineage's journaled pre-advance e-LOND state for its 90-day epoch (the state the
study was registered against). Nothing in this kernel proves that identity: a fresh
ELondBudget on every call keeps every test at j = 1, so alpha would never be split. This kernel
only rebuilds the budget it is given, so the ELondBudget invariants hold for the state it reads.

Rules (each one its own refusal, reported in the canonical order of ``AdmissionRefusal``):
* step caps: one parameter per change, or one Lab-validated pair; each new value is a
  ``learn_gate.next_variants`` neighbour of its old value (one grid step, the learn_adapt 20%
  relative cap, inside the declared bounds);
* frequency: a predicted frequency increase above the cap (min(50%, policy)) is refused, for
  each member and for a pair as a whole. A pair is always judged by the product of its member
  ratios (two +50% members compose to +125%). When it also carries an explicit typed joint
  prediction (``pair_frequency_before/after``), that prediction is judged against the cap too.
  Nothing here binds the joint prediction to the Lab record, so the pair fails closed (an owner
  decision): either bound above the cap refuses, and a joint prediction never replaces
  the composition. Equal member predictions are two independent predictions, never read as a
  joint one. The members of one base rule version predict from one base frequency, and a joint
  prediction starts from it: a candidate that disagrees with its own base is a DATA error;
* a per-symbol LOOSEN is refused; so is a LOOSEN inside a loss event (daily latch, P4 trip or
  book drawdown at or above the hold level) and a LOOSEN of a quarantined vector hash;
* rollbacks: 14 days of scope cooldown after a rollback, and only evidence rows recorded after
  it count; 3 rollbacks or demotions of the lineage in 90 days retire the lineage;
* scope cooldown max(7 days, 100 scope trades) after a LOOSEN in an overlapping scope, both
  counted from the same latest overlapping LOOSEN effect; global caps of 3 LOOSEN effects per
  UTC day, 1 per lineage per 7 days, 20% of active lineages per week (the literal PLAN rule:
  the candidate's own lineage counts, so at 20% it blocks every LOOSEN below 5 active
  lineages) and probation scopes at most 30% of trailing-7-day trades; one LOOSEN in flight
  per scope, overlapping scopes serialised;
* the LOOSEN evidence: a passed S1 study whose e-value reached 1/alpha_j, with enough paired
  EPISODES (the verdict's n_eff, never trades, LM07), twice the floor when ESTIMATE features
  carry it. The verdict is bound to the gate it claims: its min_obs must be the floor its own
  estimate share implies under ``gate``, its N_EFF_BELOW_FLOOR and NO_DISCOVERY refusals must
  agree with its measured n_eff and e-value, and its n_eff never exceeds its own count n. It is
  bound to the lineage e-LOND budget (LM08, the split alpha): alpha_j must be the budget's next
  level, j its next test number, threshold its next threshold and log_threshold
  ``learn_gate.elond_log_threshold`` of the budget (quantize(ln(next_threshold)), the one
  threshold source evaluate_study and ELondBudget.advance share), so E >= 1/alpha_j is read
  against the split level, never a level the verdict names itself. It is bound to the
  candidate's variant (above). The budget is rebuilt through its constructor
  first, so a budget mutated past its invariants (more discoveries than tests) is refused,
  never read. An inconsistent verdict is a DATA error.
* the quarantine verdict is re-derived from its measured rollback count; a flag that disagrees
  with the count is refused as an inconsistent verdict, never trusted.
TIGHTEN has no cooldown, cap, hold or evidence rule; the step caps and the frequency rule apply
to it as to a LOOSEN.

Fail closed: a fact the rule needs that is absent (None) refuses that rule and is listed in
``unknown``; it is never read as a pass. A direction that is not a clean TIGHTEN is a LOOSEN.
"""

from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import (
    MAX_CHALLENGERS,
    ParamChange,
    ParamSpec,
    SymbolChange,
    classify_change,
)
from trader_domain.learn_gate import (
    DAY_NS,
    ESTIMATE_FLOOR_MULTIPLE,
    ESTIMATE_MAJORITY,
    Count,
    GatePolicy,
    GateRefusal,
    OpenShare,
    PositiveShare,
    StudyVerdict,
    elond_log_threshold,
    next_variants,
)
from trader_domain.learn_records import LearningRawDecimal, LearningRecordDecimal, Share
from trader_domain.learn_rollback import (
    QUARANTINE_ROLLBACKS,
    QUARANTINE_WINDOW_NS,
    QuarantineVerdict,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stats import quantize
from trader_domain.learn_vocab import Direction
from trader_domain.risk_records import Sha256Hex

FREQUENCY_INCREASE_CAP: Final = Fraction(1, 2)
"""Mirrors the learn_adapt.py:591 literal Fraction(3, 2): learn_adapt refuses a predicted
frequency above 3/2 of the old one (learn_adapt is not editable here); a policy only tightens.
test_learn_admission ties 1 + this cap to learn_adapt.apply_change: exactly 3/2 is applied and
one LearningRawDecimal quantum above it is refused, by both modules."""
MAX_PAIR: Final = 2

Tally = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
"""A non-negative count of trades, lineages or setbacks (never a time)."""


class AdmissionRefusal(StrEnum):
    """Why a candidate is not admitted; the declaration order is the canonical order."""

    STEP_NOT_ONE_PARAMETER = "STEP_NOT_ONE_PARAMETER"
    STEP_CAP = "STEP_CAP"
    FREQUENCY_INCREASE = "FREQUENCY_INCREASE"
    PER_SYMBOL_LOOSEN = "PER_SYMBOL_LOOSEN"
    LOSS_HOLD = "LOSS_HOLD"
    VECTOR_QUARANTINED = "VECTOR_QUARANTINED"
    LINEAGE_RETIRED = "LINEAGE_RETIRED"
    ROLLBACK_COOLDOWN = "ROLLBACK_COOLDOWN"
    EVIDENCE_BEFORE_ROLLBACK = "EVIDENCE_BEFORE_ROLLBACK"
    SCOPE_COOLDOWN = "SCOPE_COOLDOWN"
    DAILY_CAP = "DAILY_CAP"
    LINEAGE_CAP = "LINEAGE_CAP"
    ACTIVE_LINEAGE_SHARE = "ACTIVE_LINEAGE_SHARE"
    PROBATION_SHARE = "PROBATION_SHARE"
    IN_FLIGHT = "IN_FLIGHT"
    STUDY_NOT_PASSED = "STUDY_NOT_PASSED"
    NO_DISCOVERY = "NO_DISCOVERY"
    EPISODES_BELOW_FLOOR = "EPISODES_BELOW_FLOOR"


REFUSAL_ORDER: Final = tuple(AdmissionRefusal)


def _ordered(values: tuple[AdmissionRefusal, ...]) -> bool:
    return values == tuple(x for x in AdmissionRefusal if x in values)


class AdmissionPolicy(LabModel):
    """Required caller-owned thresholds (PLAN section 7 learn.gate.* / learn.adapt.*)."""

    policy_hash: Sha256Hex
    scope_cooldown_days: Count
    scope_cooldown_trades: Count
    after_rollback_days: Count
    retire_setbacks: Count
    retire_window_days: Count
    max_loosen_per_day: Count
    lineage_cooldown_days: Count
    max_lineage_share: PositiveShare
    max_probation_share: PositiveShare
    freq_increase_max: PositiveShare
    loss_hold_drawdown: OpenShare
    max_variants: Annotated[StrictInt, Field(ge=1, le=MAX_CHALLENGERS)]


class AdmissionScope(LabModel):
    """The scope a change acts on: one lineage, a family and a regime bucket (None: all)."""

    lineage_id: Ref
    family: ContractFamily | None
    regime_bucket: RegimeBucket | None

    def overlaps(self, other: "AdmissionScope") -> bool:
        """Same lineage and, per dimension, equal values or a whole-dimension scope (None)."""
        return (
            self.lineage_id == other.lineage_id
            and (self.family is None or other.family is None or self.family is other.family)
            and (
                self.regime_bucket is None
                or other.regime_bucket is None
                or self.regime_bucket is other.regime_bucket
            )
        )


type CandidateChange = Annotated[ParamChange | SymbolChange, Field(discriminator="kind")]


class AdmissionCandidate(LabModel):
    """One proposed change: one parameter, or a Lab-validated pair (``lab_pair_ref``).

    ``vector_hash`` is the content hash of the parameter vector after the change (the
    quarantine key of PLAN 5.7). ``lab_pair_ref`` is an unauthenticated reference here: Core
    (ChangeGate) binds it to the Lab record of this exact pair. ``pair_frequency_before`` and
    ``pair_frequency_after`` are the pair's optional explicit joint frequency prediction (both
    or neither, typed as a member's): only a Lab-validated pair carries one and it starts from
    the members' one base frequency. The pair is judged by the product of its member ratios
    whether or not it carries one; a joint prediction only adds its own bound (fail closed
    until Core binds it to the Lab record). Members of one base rule version share one
    ``predicted_frequency_before``."""

    candidate_ref: Ref
    scope: AdmissionScope
    changes: Annotated[tuple[CandidateChange, ...], Field(min_length=1)]
    lab_pair_ref: Ref | None
    pair_frequency_before: Annotated[LearningRawDecimal, Field(gt=0)] | None
    pair_frequency_after: Annotated[LearningRawDecimal, Field(ge=0)] | None
    vector_hash: Sha256Hex

    @model_validator(mode="after")
    def _one_base(self) -> Self:
        if _half_joint(self):
            raise ValueError("a joint frequency prediction carries both its before and after")
        if _joint_outside_pair(self):
            raise ValueError("only a Lab-validated pair carries a joint frequency prediction")
        if _split_base(self):
            raise ValueError("the members of one base rule version predict one base frequency")
        if _joint_off_base(self):
            raise ValueError("the joint frequency prediction starts from the members' base")
        return self


def _half_joint(candidate: AdmissionCandidate) -> bool:
    return (candidate.pair_frequency_before is None) != (candidate.pair_frequency_after is None)


def _joint_outside_pair(candidate: AdmissionCandidate) -> bool:
    return candidate.pair_frequency_before is not None and (
        len(candidate.changes) != MAX_PAIR or candidate.lab_pair_ref is None
    )


def _member_bases(candidate: AdmissionCandidate) -> dict[str, set[Decimal]]:
    """The predicted base frequencies per old rule version (an absent one claims nothing)."""
    bases: dict[str, set[Decimal]] = {}
    for change in candidate.changes:
        if isinstance(change, ParamChange) and change.predicted_frequency_before is not None:
            bases.setdefault(change.rule_version_id, set()).add(change.predicted_frequency_before)
    return bases


def _split_base(candidate: AdmissionCandidate) -> bool:
    """Members of one old rule version share one base, hence one predicted base frequency."""
    return any(len(values) > 1 for values in _member_bases(candidate).values())


def _joint_off_base(candidate: AdmissionCandidate) -> bool:
    before = candidate.pair_frequency_before
    return before is not None and any(
        value != before for values in _member_bases(candidate).values() for value in values
    )


class LoosenEffect(LabModel):
    """One recorded LOOSEN effect (any lineage)."""

    change_ref: Ref
    scope: AdmissionScope
    effect_ns: Nanoseconds


class Setback(LabModel):
    """One recorded rollback or demotion."""

    kind: Literal["ROLLBACK", "DEMOTE"]
    change_ref: Ref
    scope: AdmissionScope
    at_ns: Nanoseconds


class InFlightLoosen(LabModel):
    """A LOOSEN between its proposal and the end of its probation."""

    candidate_ref: Ref
    scope: AdmissionScope


class AdmissionFacts(LabModel):
    """The caller-measured facts at ``now_ns``; None is an absent fact, never a pass.

    ``scope_trades_since_loosen`` counts the candidate scope's trades since the latest LOOSEN
    effect in an OVERLAPPING scope, the same effect the cooldown's day check starts from;
    ``scope_trades_since_ns`` is that effect's ``effect_ns`` (the anchor the count is bound to;
    None when no overlapping LOOSEN exists). ``probation_trades_7d`` counts the trailing-7-day
    trades of the scopes in probation (a scope in probation still has its LOOSEN in flight, so
    it is never the candidate's own); ``scope_trades_7d`` the candidate scope's and
    ``total_trades_7d`` all trailing-7-day trades. ``book_drawdown`` is the book drawdown from
    HWM_closed as a share."""

    now_ns: Nanoseconds
    loosen_effects: tuple[LoosenEffect, ...]
    setbacks: tuple[Setback, ...]
    in_flight: tuple[InFlightLoosen, ...]
    scope_trades_since_loosen: Tally | None
    scope_trades_since_ns: Nanoseconds | None
    active_lineages: Tally | None
    probation_trades_7d: Tally | None
    scope_trades_7d: Tally | None
    total_trades_7d: Tally | None
    daily_latch: StrictBool | None
    p4_trip: StrictBool | None
    book_drawdown: Share | None

    @model_validator(mode="after")
    def _history(self) -> Self:
        if any(x.effect_ns > self.now_ns for x in self.loosen_effects) or any(
            x.at_ns > self.now_ns for x in self.setbacks
        ):
            raise ValueError("admission history holds an event after now")
        effects = [x.change_ref for x in self.loosen_effects]
        setbacks = [(x.kind, x.change_ref, x.at_ns) for x in self.setbacks]
        flights = [x.candidate_ref for x in self.in_flight]
        if any(len(set(x)) != len(x) for x in (effects, setbacks, flights)):
            raise ValueError("admission history holds a replayed identical event")
        total = self.total_trades_7d
        for part in (self.probation_trades_7d, self.scope_trades_7d):
            if part is not None and total is not None and part > total:
                raise ValueError("a trailing-7-day part exceeds the total trades")
        return self


class AdmissionVerdict(LabModel):
    """DATA for Core (ChangeGate); never an applied effect or an authority."""

    candidate_ref: Ref
    policy_hash: Sha256Hex
    direction: Literal[Direction.LOOSEN, Direction.TIGHTEN]
    admitted: StrictBool
    refusals: tuple[AdmissionRefusal, ...]
    unknown: tuple[AdmissionRefusal, ...]
    """The refusals caused by an absent fact (a subset of ``refusals``)."""
    retire_lineage: StrictBool
    setbacks_in_window: Tally
    episodes: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    """The paired episodes of the S1 study (its n_eff); None for a TIGHTEN or unknown."""
    episode_floor: Count | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not _ordered(self.refusals) or not _ordered(self.unknown):
            raise ValueError("refusal reasons are distinct in catalogue order")
        if not set(self.unknown) <= set(self.refusals):
            raise ValueError("an unknown fact is listed among the refusals")
        if self.admitted is bool(self.refusals):
            raise ValueError("a candidate is admitted exactly when it carries no refusal")
        return self


Outcome = bool | None
"""True refuses, False passes, None is an absent fact (refuses and is listed as unknown)."""


def _direction(
    candidate: AdmissionCandidate, specs: tuple[ParamSpec, ...]
) -> Literal[Direction.LOOSEN, Direction.TIGHTEN]:
    """G1: only a candidate whose every member is a TIGHTEN is a TIGHTEN; else LOOSEN."""
    members = tuple(classify_change(change, specs) for change in candidate.changes)
    return Direction.TIGHTEN if all(x is Direction.TIGHTEN for x in members) else Direction.LOOSEN


def _not_one_parameter(candidate: AdmissionCandidate) -> bool:
    changes = candidate.changes
    if len(changes) == 1:
        return changes[0].old == changes[0].new
    params = [x for x in changes if isinstance(x, ParamChange)]
    return (
        len(changes) > MAX_PAIR
        or candidate.lab_pair_ref is None
        or len(params) != len(changes)
        or params[0].name == params[1].name
        or (params[0].rule_version_id, params[0].new_rule_version_id)
        != (params[1].rule_version_id, params[1].new_rule_version_id)
        or any(x.old == x.new for x in params)
    )


def _step_cap(
    candidate: AdmissionCandidate, specs: tuple[ParamSpec, ...], gate: GatePolicy
) -> Outcome:
    """Each parameter's new value is a learn_gate.next_variants neighbour of its old value."""
    lookup = {spec.name: spec for spec in specs}
    unknown = False
    for change in candidate.changes:
        if not isinstance(change, ParamChange):
            continue
        spec = lookup.get(change.name)
        if spec is None:
            unknown = True
            continue
        if not spec.contains(change.old) or change.new not in next_variants(
            spec, change.old, policy=gate
        ):
            return True
    return None if unknown else False


def _joint_prediction(candidate: AdmissionCandidate) -> tuple[Fraction, Fraction] | None:
    """The pair's explicit typed joint (before, after) prediction, or None. Only this field is
    a joint prediction: equal member predictions are two independent ones, never inferred to be
    one (two independent 10 -> 15 predictions compose to +125%)."""
    before, after = candidate.pair_frequency_before, candidate.pair_frequency_after
    if before is None or after is None:
        return None
    return Fraction(before), Fraction(after)


def _pair_frequency(
    candidate: AdmissionCandidate,
    predictions: Sequence[tuple[Fraction, Fraction]],
    cap: Fraction,
) -> bool:
    """A pair moves one trade frequency: the product of every member ratio must stay within
    the cap (10 -> 15 twice composes to +125%, 10 -> 13 twice to +69%; a single member's
    product is its own ratio). An explicit joint prediction is judged against the cap as well.
    It is fail closed (an owner decision): either bound above the cap refuses, because nothing
    here binds the joint prediction to the Lab record (Core binds ``lab_pair_ref``). Letting the
    Lab's joint prediction govern the pair once Core binds it is the owner's decision too."""
    product = Fraction(1)
    for before, after in predictions:
        product *= after / before
    joint = _joint_prediction(candidate)
    return product > cap or (joint is not None and joint[1] > joint[0] * cap)


def _frequency_cap(policy: AdmissionPolicy) -> Fraction:
    """1 + min(1/2, policy): the caller-owned policy can only tighten the 1/2 ceiling."""
    return 1 + min(FREQUENCY_INCREASE_CAP, Fraction(policy.freq_increase_max))


def _frequency(
    candidate: AdmissionCandidate,
    specs: tuple[ParamSpec, ...],
    policy: AdmissionPolicy,
    direction: Direction,
) -> Outcome:
    """A predicted frequency increase above min(1/2, policy) refuses, for each member and for
    a pair as a whole (its composed member ratios and, when it carries one, its explicit joint
    prediction); it applies to a TIGHTEN too. A LOOSEN or a frequency proxy needs both member
    predictions; a half prediction is never complete."""
    cap = _frequency_cap(policy)
    lookup = {spec.name: spec for spec in specs}
    unknown = False
    predictions: list[tuple[Fraction, Fraction]] = []
    for change in candidate.changes:
        if not isinstance(change, ParamChange):
            continue
        before, after = change.predicted_frequency_before, change.predicted_frequency_after
        if before is None or after is None:
            spec = lookup.get(change.name)
            needed = direction is Direction.LOOSEN or spec is None or spec.frequency_proxy
            unknown = unknown or needed or (before is None) != (after is None)
            continue
        if Fraction(after) > Fraction(before) * cap:
            return True
        predictions.append((Fraction(before), Fraction(after)))
    if _pair_frequency(candidate, predictions, cap):
        return True
    return None if unknown else False


def _per_symbol(candidate: AdmissionCandidate) -> bool:
    return any(
        isinstance(change, SymbolChange) and classify_change(change) is not Direction.TIGHTEN
        for change in candidate.changes
    )


def _loss_hold(facts: AdmissionFacts, policy: AdmissionPolicy) -> Outcome:
    """G4: the daily latch, any P4 trip or a book drawdown >= the hold level is a loss event."""
    drawdown = facts.book_drawdown
    parts = (
        facts.daily_latch,
        facts.p4_trip,
        None if drawdown is None else Fraction(drawdown) >= Fraction(policy.loss_hold_drawdown),
    )
    if any(part is True for part in parts):
        return True
    return None if any(part is None for part in parts) else False


def _quarantined(verdict: QuarantineVerdict | None, vector: str, now_ns: int) -> Outcome:
    if verdict is None:
        return None
    if type(verdict) is not QuarantineVerdict:
        raise TypeError("the quarantine fact is a native learn_rollback.QuarantineVerdict")
    if verdict.vector_hash != vector or verdict.window_start_ns != max(
        0, now_ns - QUARANTINE_WINDOW_NS
    ):
        raise ValueError("the quarantine verdict belongs to another vector or time")
    count, flag = verdict.rollbacks_in_window, verdict.quarantined
    if type(count) is not int or count < 0 or type(flag) is not bool:
        raise TypeError("the quarantine verdict holds a native count and flag")
    quarantined = count >= QUARANTINE_ROLLBACKS
    if flag is not quarantined:
        raise ValueError("the quarantine verdict is inconsistent with its rollback count")
    return quarantined


def _setbacks_in_window(
    facts: AdmissionFacts, scope: AdmissionScope, policy: AdmissionPolicy
) -> int:
    """Rollbacks and demotions of the lineage in the trailing window, both ends inclusive."""
    start = facts.now_ns - policy.retire_window_days * DAY_NS
    return sum(
        1 for x in facts.setbacks if x.scope.lineage_id == scope.lineage_id and x.at_ns >= start
    )


def _retired(setbacks: int, policy: AdmissionPolicy) -> bool:
    return setbacks >= policy.retire_setbacks


def _last_rollback(facts: AdmissionFacts, scope: AdmissionScope) -> int | None:
    times = [x.at_ns for x in facts.setbacks if x.kind == "ROLLBACK" and x.scope.overlaps(scope)]
    return max(times) if times else None


def _rollback_cooldown(
    rollback: int | None, facts: AdmissionFacts, policy: AdmissionPolicy
) -> bool:
    """After a rollback in an overlapping scope the scope waits ``after_rollback_days``."""
    return rollback is not None and facts.now_ns < rollback + policy.after_rollback_days * DAY_NS


def _evidence_before_rollback(evidence: StudyVerdict | None, rollback: int | None) -> Outcome:
    """Re-promotion uses only rows recorded after the rollback: an evidence window that starts
    at or before the rollback instant refuses."""
    if evidence is None:
        return None
    return rollback is not None and evidence.window_start_ns <= rollback


def _latest_overlapping_loosen(facts: AdmissionFacts, scope: AdmissionScope) -> int | None:
    times = [x.effect_ns for x in facts.loosen_effects if x.scope.overlaps(scope)]
    return max(times) if times else None


def _unbound_trade_count(facts: AdmissionFacts, latest: int | None) -> bool:
    """A supplied scope trade count is anchored at ``latest``, the effect the day check uses."""
    return facts.scope_trades_since_loosen is not None and facts.scope_trades_since_ns != latest


def _scope_cooldown(
    facts: AdmissionFacts, scope: AdmissionScope, policy: AdmissionPolicy
) -> Outcome:
    """After a LOOSEN in an overlapping scope: wait max(N days, M scope trades), both counted
    from the latest overlapping LOOSEN effect; a count from another effect is refused."""
    latest = _latest_overlapping_loosen(facts, scope)
    if _unbound_trade_count(facts, latest):
        raise ValueError("the scope trade count is not anchored at the latest overlapping LOOSEN")
    if latest is None:
        return False
    if facts.now_ns < latest + policy.scope_cooldown_days * DAY_NS:
        return True
    trades = facts.scope_trades_since_loosen
    return None if trades is None else trades < policy.scope_cooldown_trades


def _daily_cap(facts: AdmissionFacts, policy: AdmissionPolicy) -> bool:
    today = facts.now_ns // DAY_NS
    count = sum(1 for x in facts.loosen_effects if x.effect_ns // DAY_NS == today)
    return count >= policy.max_loosen_per_day


def _lineage_cap(facts: AdmissionFacts, scope: AdmissionScope, policy: AdmissionPolicy) -> bool:
    return any(
        x.scope.lineage_id == scope.lineage_id
        and facts.now_ns < x.effect_ns + policy.lineage_cooldown_days * DAY_NS
        for x in facts.loosen_effects
    )


def _lineage_share(
    facts: AdmissionFacts, scope: AdmissionScope, policy: AdmissionPolicy
) -> Outcome:
    """Distinct lineages changed in the trailing week, this one included, over the active.

    The literal PLAN rule: the candidate's own lineage always counts, so with the PLAN's 20%
    it blocks every LOOSEN below 5 active lineages (1/4 > 20%). A reading such as at most
    max(1, floor(20% x active)) lineages is an owner decision, not this kernel's."""
    active = facts.active_lineages
    if active is None or active == 0:
        return None
    week = {
        x.scope.lineage_id for x in facts.loosen_effects if facts.now_ns < x.effect_ns + 7 * DAY_NS
    } | {scope.lineage_id}
    return Fraction(len(week), active) > Fraction(policy.max_lineage_share)


def _probation_share(facts: AdmissionFacts, policy: AdmissionPolicy) -> Outcome:
    """The probation scopes plus this one stay within the share of trailing-7-day trades."""
    probation, own, total = facts.probation_trades_7d, facts.scope_trades_7d, facts.total_trades_7d
    if probation is None or own is None or total is None or total == 0:
        return None
    return Fraction(probation + own, total) > Fraction(policy.max_probation_share)


def _in_flight(facts: AdmissionFacts, candidate: AdmissionCandidate) -> bool:
    return any(
        x.candidate_ref != candidate.candidate_ref and x.scope.overlaps(candidate.scope)
        for x in facts.in_flight
    )


def _episodes(study: StudyVerdict, _facts: AdmissionFacts) -> LearningRecordDecimal | None:
    """The paired EPISODES of the study, its n_eff (LM07): never the scope's trade count."""
    return study.n_eff


def _below_floor(episodes: LearningRecordDecimal | None, floor: int) -> bool:
    return episodes is None or episodes < floor


def _episode_floor(study: StudyVerdict, gate: GatePolicy) -> int:
    share = study.estimate_share
    estimate = share is None or Fraction(share) > ESTIMATE_MAJORITY
    return gate.s1_min_obs * (ESTIMATE_FLOOR_MULTIPLE if estimate else 1)


def _reached(study: StudyVerdict) -> bool:
    """E >= 1/alpha_j, read from the measured log e-value and its budget-bound threshold."""
    return quantize(study.log_e) >= quantize(study.log_threshold)


def _discovered(study: StudyVerdict) -> bool:
    return study.discovered and _reached(study)


def _own_budget(budget: ELondBudget, gate: GatePolicy) -> bool:
    """The lineage budget spends the gate's own FDR alpha (as learn_gate.evaluate_study)."""
    return budget.alpha == gate.fdr_alpha


def _rebuilt_budget(budget: ELondBudget) -> ELondBudget:
    """The budget rebuilt through its constructor, so ELondBudget.__post_init__ runs again: a
    frozen instance mutated past its invariants (object.__setattr__, e.g. more discoveries than
    tests) is refused, never read as an over-spent next level."""
    return ELondBudget(alpha=budget.alpha, tests=budget.tests, discoveries=budget.discoveries)


def _lineage_budget(budget: ELondBudget, gate: GatePolicy) -> ELondBudget:
    if type(budget) is not ELondBudget:
        raise TypeError("the e-LOND budget is a native learn_seq.ELondBudget")
    rebuilt = _rebuilt_budget(budget)
    if not _own_budget(rebuilt, gate):
        raise ValueError("the e-LOND budget must be the gate policy's own FDR budget")
    return rebuilt


def _log_threshold(budget: ELondBudget) -> Decimal:
    """The one e-LOND threshold source, learn_gate.elond_log_threshold: quantize(ln(the
    budget's next threshold)), the very test ELondBudget.advance and evaluate_study apply."""
    return elond_log_threshold(budget)


def _tested_at_next_level(study: StudyVerdict, budget: ELondBudget) -> None:
    """The verdict was tested at the lineage's next e-LOND level (PLAN 5.5, LM08): the budget
    splits alpha (alpha_j = alpha x gamma_j x (D_(j-1) + 1)); the verdict never names its own
    level, number, threshold or log threshold."""
    level = budget.next_level
    if level <= 0:
        raise ValueError("the lineage e-LOND budget has no testable level left")
    if study.alpha_j != level:
        raise ValueError("the S1 verdict alpha_j is not the lineage's next e-LOND level")
    if study.j != budget.tests + 1:
        raise ValueError("the S1 verdict j is not the lineage's next e-LOND test number")
    if study.threshold != budget.next_threshold:
        raise ValueError("the S1 verdict threshold is not the lineage's next e-LOND threshold")
    if study.log_threshold != _log_threshold(budget):
        raise ValueError("the S1 verdict log threshold is not ln(next_threshold) of the budget")


def _study_of_another_variant(study: StudyVerdict, candidate: AdmissionCandidate) -> bool:
    """The study measured another variant than the new rule version of some ParamChange member
    (PreRegistration ties that version to a registered variant); SymbolChanges name none."""
    return any(
        isinstance(change, ParamChange) and change.new_rule_version_id != study.variant_ref
        for change in candidate.changes
    )


def _n_eff_above_n(study: StudyVerdict) -> bool:
    """The effective sample never exceeds its own count (Kish n over deff >= 1 and hac >= 1)."""
    return study.n_eff is not None and study.n_eff > study.n


def _study(
    study: StudyVerdict | None,
    candidate: AdmissionCandidate,
    gate: GatePolicy,
    budget: ELondBudget,
    now_ns: int,
) -> StudyVerdict | None:
    if study is None:
        return None
    checked = StudyVerdict.model_validate(study)
    if checked.policy_hash != gate.policy_hash:
        raise ValueError("the S1 verdict was made under another gate policy")
    if _study_of_another_variant(checked, candidate):
        raise ValueError("the S1 verdict measured another variant than the candidate's version")
    if checked.window_end_ns > now_ns:
        raise ValueError("the S1 verdict holds evidence after now")
    _tested_at_next_level(checked, budget)
    if _n_eff_above_n(checked):
        raise ValueError("the S1 verdict n_eff exceeds its own paired count n")
    if checked.min_obs != _episode_floor(checked, gate):
        raise ValueError("the S1 verdict floor is inconsistent with its estimate share and gate")
    if _below_floor(checked.n_eff, checked.min_obs) is not (
        GateRefusal.N_EFF_BELOW_FLOOR in checked.refusals
    ):
        raise ValueError("the S1 verdict n_eff is inconsistent with its floor refusal")
    if checked.discovered is not _reached(checked):
        raise ValueError("the S1 verdict discovery is inconsistent with its e-value")
    return checked


def _loosen_rules(
    candidate: AdmissionCandidate,
    facts: AdmissionFacts,
    *,
    policy: AdmissionPolicy,
    gate: GatePolicy,
    study: StudyVerdict | None,
    quarantine: QuarantineVerdict | None,
    retire: bool,
) -> dict[AdmissionRefusal, Outcome]:
    scope = candidate.scope
    rollback = _last_rollback(facts, scope)
    evidence = study
    return {
        AdmissionRefusal.PER_SYMBOL_LOOSEN: _per_symbol(candidate),
        AdmissionRefusal.LOSS_HOLD: _loss_hold(facts, policy),
        AdmissionRefusal.VECTOR_QUARANTINED: _quarantined(
            quarantine, candidate.vector_hash, facts.now_ns
        ),
        AdmissionRefusal.LINEAGE_RETIRED: retire,
        AdmissionRefusal.ROLLBACK_COOLDOWN: _rollback_cooldown(rollback, facts, policy),
        AdmissionRefusal.EVIDENCE_BEFORE_ROLLBACK: _evidence_before_rollback(evidence, rollback),
        AdmissionRefusal.SCOPE_COOLDOWN: _scope_cooldown(facts, scope, policy),
        AdmissionRefusal.DAILY_CAP: _daily_cap(facts, policy),
        AdmissionRefusal.LINEAGE_CAP: _lineage_cap(facts, scope, policy),
        AdmissionRefusal.ACTIVE_LINEAGE_SHARE: _lineage_share(facts, scope, policy),
        AdmissionRefusal.PROBATION_SHARE: _probation_share(facts, policy),
        AdmissionRefusal.IN_FLIGHT: _in_flight(facts, candidate),
        AdmissionRefusal.STUDY_NOT_PASSED: None if evidence is None else not evidence.passed,
        AdmissionRefusal.NO_DISCOVERY: None if evidence is None else not _discovered(evidence),
        AdmissionRefusal.EPISODES_BELOW_FLOOR: (
            None
            if evidence is None
            else _below_floor(_episodes(evidence, facts), _episode_floor(evidence, gate))
        ),
    }


def evaluate_admission(  # noqa: PLR0913 - every fact, policy and verdict input is explicit
    candidate: AdmissionCandidate,
    facts: AdmissionFacts,
    *,
    policy: AdmissionPolicy,
    gate: GatePolicy,
    specs: tuple[ParamSpec, ...],
    study: StudyVerdict | None,
    budget: ELondBudget,
    quarantine: QuarantineVerdict | None,
) -> AdmissionVerdict:
    """Admission verdict of one candidate at ``facts.now_ns`` (PLAN 5.5).

    ``specs`` are the declared ParamSpecs (unique names) of the changed parameters, ``gate``
    the gate policy the step cap and the episode floor come from, ``study`` the candidate's S1
    verdict (required for a LOOSEN; its variant_ref is the new rule version of every parameter
    member, else a DATA error), ``budget`` the lineage's e-LOND budget the study was
    registered against (the same native learn_seq.ELondBudget ``number_variants`` numbers
    from; it is rebuilt through its constructor and only read, never advanced) and
    ``quarantine`` the learn_rollback verdict of the candidate's vector hash at now (required
    for a LOOSEN).

    Core (ChangeGate) binds ``budget`` to the candidate lineage's journaled pre-advance e-LOND
    state for its 90-day epoch. Nothing in this kernel proves that identity: a caller passing a
    fresh ELondBudget on every call keeps every test at j = 1, so alpha is never split."""
    checked = AdmissionCandidate.model_validate(candidate)
    known = AdmissionFacts.model_validate(facts)
    rules = AdmissionPolicy.model_validate(policy)
    gate_policy = GatePolicy.model_validate(gate)
    lineage_budget = _lineage_budget(budget, gate_policy)
    spec_list = tuple(ParamSpec.model_validate(x) for x in specs)
    if len({x.name for x in spec_list}) != len(spec_list):
        raise ValueError("ParamSpec names are unique")
    direction = _direction(checked, spec_list)
    setbacks = _setbacks_in_window(known, checked.scope, rules)
    retire = _retired(setbacks, rules)
    outcomes: dict[AdmissionRefusal, Outcome] = {
        AdmissionRefusal.STEP_NOT_ONE_PARAMETER: _not_one_parameter(checked),
        AdmissionRefusal.STEP_CAP: _step_cap(checked, spec_list, gate_policy),
        AdmissionRefusal.FREQUENCY_INCREASE: _frequency(checked, spec_list, rules, direction),
    }
    evidence = _study(study, checked, gate_policy, lineage_budget, known.now_ns)
    if direction is Direction.LOOSEN:
        outcomes |= _loosen_rules(
            checked,
            known,
            policy=rules,
            gate=gate_policy,
            study=evidence,
            quarantine=quarantine,
            retire=retire,
        )
    refusals = tuple(x for x in AdmissionRefusal if outcomes.get(x, False) is not False)
    unknown = tuple(x for x in AdmissionRefusal if x in outcomes and outcomes[x] is None)
    measured = evidence if direction is Direction.LOOSEN else None
    return AdmissionVerdict(
        candidate_ref=checked.candidate_ref,
        policy_hash=rules.policy_hash,
        direction=direction,
        admitted=not refusals,
        refusals=refusals,
        unknown=unknown,
        retire_lineage=retire,
        setbacks_in_window=setbacks,
        episodes=None if measured is None else _episodes(measured, known),
        episode_floor=None if measured is None else _episode_floor(measured, gate_policy),
    )


class StudyVariant(LabModel):
    """A variant offered for one study, with its Lab plateau score (None: unmeasured)."""

    variant_ref: Ref
    plateau_score: LearningRawDecimal | None


class NumberedVariant(LabModel):
    """A registered variant and its e-LOND test number j in the lineage's epoch."""

    j: Count
    variant_ref: Ref
    plateau_score: LearningRawDecimal


def _too_many(count: int, policy: AdmissionPolicy) -> bool:
    return count > policy.max_variants


def number_variants(
    variants: Sequence[StudyVariant], *, policy: AdmissionPolicy, budget: ELondBudget
) -> tuple[NumberedVariant, ...]:
    """At most ``policy.max_variants`` (K) variants per study, numbered for e-LOND by
    deterministic priority: the higher Lab plateau score first, then the variant id. The
    numbers continue the lineage budget (j = tests + 1, ...). An unmeasured plateau score, a
    duplicate id or more than K variants are refused; the budget is never advanced here."""
    rules = AdmissionPolicy.model_validate(policy)
    if type(budget) is not ELondBudget:
        raise TypeError("the e-LOND budget is a native learn_seq.ELondBudget")
    checked = tuple(StudyVariant.model_validate(x) for x in variants)
    if not checked:
        raise ValueError("a study registers at least one variant")
    if _too_many(len(checked), rules):
        raise ValueError("a study registers at most K variants")
    if len({x.variant_ref for x in checked}) != len(checked):
        raise ValueError("a study registers distinct variants")
    scored: list[tuple[Decimal, str]] = []
    for item in checked:
        if item.plateau_score is None:
            raise ValueError("an unmeasured plateau score never registers a variant")
        scored.append((item.plateau_score, item.variant_ref))
    ordered = sorted(scored, key=lambda pair: (-Fraction(pair[0]), pair[1]))
    return tuple(
        NumberedVariant(j=budget.tests + index, variant_ref=ref, plateau_score=score)
        for index, (score, ref) in enumerate(ordered, 1)
    )
