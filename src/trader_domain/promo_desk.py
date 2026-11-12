"""The L0 promotion composition of the PromotionDesk: one evaluation of one version (LE13).

"Given the ACTIVE policy, the demotion pins, the gate, the evidence summary and snapshot of one
version, the champion of its niche, the loss-event flags and the GO LIVE facts: is this version
moved up one rung now, held or rejected, and what is the record of that evaluation?" A pure
composition of the five lane kernels ``promo_pin``, ``promo_criteria``, ``promo_gate``,
``promo_alloc`` and ``promo_stage``. It reads no clock and no file, calls no service, stores
nothing, uses no float and no randomness; it imports the standard library and those five kernels
only. The core PromotionDesk calls ``evaluate_promotion`` and adds the ``prm_`` id and the audit
seq; it writes the audit row before it acts on the verdict (LR-28).

This slice covers the two gates that grade a challenger against the champion of its niche:
``paper_to_shadow`` (PAPER to SHADOW) and ``shadow_to_controlled_live`` (SHADOW to
CONTROLLED_LIVE). ``lab_to_paper`` and ``observe_to_paper`` are a later slice, and
``controlled_live_to_full_live`` waits on RD-Q-49 (UNDECIDED-FIRST-LIVE); each is refused with
``GATE_NOT_COVERED``. The demotion side and the Champion-side moves are later slices too.

The steps, in the order of the LEARNING_RESEARCH 8.2 flowchart:

1. Pin. ``effective_values(current_values, pins, now_ns)``: per key the tighter of the ACTIVE
   policy and every binding demotion pin (LR-44). Every policy read below reads these values.
2. Count. ``counts_toward_persistence(previous_counted_ns, now_ns, promo.eval_interval_s)``; only
   an ``EVAL_INTERVAL`` trigger can add a count, a ``TRADE_COMPLETED`` or ``STRATEGY_EVALUATION``
   trigger refreshes the record and adds none (LR-32 count rule).
3. Gate. ``evaluate_gate`` reads the gate's keys, checks dwell and cooldown (HOLD
   ``PROMO.DWELL_NOT_MET``, count kept, no row graded), grades the absolute criteria at
   ``max(policy value, inv.evidence.min_n_floor)`` and advances the persistence count.
4. E-value. ``paper_to_shadow`` grades the version's e-value twice, as the absolute PAPER forward
   test (``gate_evidence.e_value``) and in e-BH (``e_values[version_id]``); the two must be the
   same number, else ``E_VALUE_MISMATCH``.
5. Allocation views. ``before`` is the version at its stage under the allocation policy in force
   at the previous evaluation; ``after`` is the version at the gate's target stage under the
   allocation policy read from the effective values; ``raises_share(before, after)`` says whether
   the move raises c (LR-47).
6. Verdict. ``promotion_verdict`` grades evidence, vetoes, paired primary and e-BH. REJECT gives
   REJECT with count 0. A failed absolute row, or a kernel HOLD other than ``LOSS_EVENT_ACTIVE``
   (the kernel's ``CRITERIA_FAILED``: a veto, the paired primary or e-BH failed), gives HOLD
   ``CRITERIA_FAILED`` with count 0, whatever count the gate returned: 8.2 asks that ALL
   criteria pass in consecutive evaluations. Otherwise the count is the gate's, and a pending
   persistence gives HOLD ``PERSISTENCE_PENDING``.
7. Loss hold (LR-47). ``share_in_force(before, after, ...)`` must hold the move exactly when the
   verdict says ``LOSS_EVENT_ACTIVE`` (else ``INPUT``). A held move is HOLD
   ``LOSS_EVENT_ACTIVE``: stage, count and c kept. This agreement check runs only for a verdict
   that reached the move: a REJECT, a failed criterion or a pending persistence was decided in
   step 6 and compares no move, even inside a loss event (R6, R13).
8. Move. Only a kernel PROMOTE or AWAIT_APPROVAL is moved; any other verdict here is refused
   ``INPUT`` naming ``verdict`` (R13). ``upward_move(stage, target, move_facts)``; any refusal
   gives HOLD ``MOVE_REFUSED`` listing them, count kept.
9. Approval. AWAIT_APPROVAL without ``user_approved`` gives HOLD ``APPROVAL_PENDING``; otherwise
   PROMOTE (reason ``USER_APPROVED`` after the tap, ``CRITERIA_PASSED`` without the switch).
10. When no move is made, the placement and c come from ``share_in_force(before, the version at
    its stage under the new allocation policy, ...)``.

Readings, for the integrated review:

* R1 Fail closed on every evaluation (LR-25, 8.2 "Pin PromotionPolicy"). ``promo.eval_interval_s``,
  the verdict policy (``policy_from_values``) and the allocation policy
  (``alloc_policy_from_values``) are read right after the pin, before the dwell branch, and the
  gate's keys are read by ``evaluate_gate`` before its own dwell check. A missing or invalid key
  is therefore refused on every evaluation, the DWELL_NOT_MET one included, never held.
* R2 The interval is read and the spacing is checked on every trigger; only the count needs
  ``EVAL_INTERVAL``. A missing ``promo.eval_interval_s`` is this module's own read and refusal:
  ``PromoGateError`` ``SYS.POLICY_INCOMPLETE`` naming the key, the code every lane kernel uses for
  a policy gap. Without that read ``promo_pin.counts_toward_persistence`` would get ``None`` and
  raise its untyped ``ValueError`` (measured in the tests through a source mutant).
* R3 The e-values are checked when the request is built (``INPUT`` naming ``e_values``), before
  step 4 compares anything: every key is a non-empty ``str``, every value an exact finite
  ``Decimal`` that is not negative (e-BH's own domain), and on a covered gate ``version_id`` is
  one of the keys. The check is the request's, so it holds on every evaluation of both covered
  gates, the DWELL_NOT_MET one included, which never reaches the verdict kernel: an inconsistent
  request is refused, never held. The e-value check of step 4 then runs on every
  ``paper_to_shadow`` evaluation, DWELL_NOT_MET included. Its own membership test is reached
  only when the request's is gone, so the tests measure each single mutant and the combined one
  (lesson 46). The comparison is numeric ``Decimal`` equality (``Decimal("25")`` equals
  ``Decimal("25.0")``): both kernels grade the number, never its spelling; a ``float`` never
  reaches it.
* R4 Time bridge. ``GateTiming`` holds the last demotion ``d`` in nanoseconds, an
  ``EvidenceRow`` its recording time ``r`` in milliseconds, and ``promo_gate`` admits a row iff
  ``r > last_demotion_ms``. The desk passes ``q = floor(d / 10**6)``, by integer floor division of
  a non-negative int. Claim: ``r * 10**6 > d`` iff ``r > q``. Proof: ``q * 10**6 <= d <
  (q + 1) * 10**6``. If ``r > q`` then ``r >= q + 1``, so ``r * 10**6 >= (q + 1) * 10**6 > d``. If
  ``r <= q`` then ``r * 10**6 <= q * 10**6 <= d``. So the millisecond comparison is exactly the
  nanosecond one ("rows recorded after the demotion", LR 8.5). A ceiling would reject a row one
  millisecond after a demotion that is not on a millisecond boundary; a true division would hand
  ``promo_gate`` a float, which it refuses.
* R5 A vs-champion failure resets the count to 0 even though ``evaluate_gate`` advanced it on
  the absolute rows alone (8.2: all criteria pass in consecutive evaluations). The failure is
  the verdict kernel's own HOLD (R13).
* R6 On a loss hold the count kept is the gate's count of this evaluation (LR-47: "the
  persistence count of the other criteria is not reset"), and ``alloc_policy_in_force`` is
  ``before.policy``: after a held raise the version keeps the allocation policy in force before
  it, so the caller passes it back as ``previous_alloc_policy`` (the reading of slice r5b in
  ``promo_alloc``). Without a hold it is ``after.policy``. The agreement check of step 7 runs
  only for a verdict that reached the move. A loss event with a failed criterion is the step 6
  HOLD ``CRITERIA_FAILED`` with count 0: the verdict kernel's code is ``CRITERIA_FAILED`` (it
  grades the criteria before the loss event) while its ``loss_event_inactive`` row is FAILED
  (the move would raise c), the version stays at its stage and no move is compared, so the
  request is held, never refused.
* R7 The LR 8.5 verdict set is PROMOTE, HOLD, REJECT and DEMOTE, so ``promo_gate``'s
  AWAIT_APPROVAL becomes HOLD with the reason ``APPROVAL_PENDING`` until ``user_approved``.
  DEMOTE is in ``DeskVerdict`` for the record's domain; this promotion side never returns it.
* R8 ``floor_applied`` of a row is true when ``inv.evidence.min_n_floor`` raised that row's bound
  above the policy value (a sample-size row whose floor is larger than the effective policy
  value); a policy value at or above the floor leaves it false, a floor equal to it included.
* R9 Rows are in the order evidence, absolute, vs-champion, ``loss_event_inactive``. A
  DWELL_NOT_MET record has no rows (nothing is graded); a REJECT record has the evidence and the
  absolute rows. ``required`` is false only for a waived (``NOT_REQUIRED``) absolute row; a
  NOT_APPLIED veto row without a champion is still required. Without a champion (LR-24) the
  five veto rows and ``paired_primary`` are NOT_APPLIED, the version is promoted on the absolute
  gates and e-BH, and an e-BH failure still holds it.
* R10 ``counted`` is the step 2 spacing decision: an ``EVAL_INTERVAL`` evaluation at least one
  interval after the previous counted one. It says that this evaluation could add a count, not
  that one was added: a DWELL_NOT_MET record (nothing graded, count kept) and a CRITERIA_FAILED
  record (count reset to 0) carry ``counted`` true as well. The core therefore advances
  ``previous_counted_ns`` only when ``persistence_count`` increased. ``persistence_count`` is the
  count after this evaluation; on PROMOTE it is the count that passed the gate, and the core
  starts the next gate at 0. The fields of ``PromotionRecord`` are fixed: slice r6c imports it.
* R11 ``stage_after`` is the stage of the placement that ``share_in_force`` keeps: the target
  only on PROMOTE.
* R12 No stage skip (INV-13, LR-26). The desk refuses a stage that is not the gate's held stage
  (``STAGE_MISMATCH``) before any read, and the move it asks ``upward_move`` for starts at the
  request's own stage, so the ladder kernel refuses a skip on its own as well (``STAGE_SKIP``):
  the target of a covered gate is always the next rung of its held stage.
* R13 Fail closed on the verdict kernel's own verdict (review of r5d). The decision reads
  ``promotion_verdict``'s verdict and code, never a copy of its criterion set: every kernel HOLD
  other than ``LOSS_EVENT_ACTIVE`` is HOLD ``CRITERIA_FAILED`` with count 0, so a criterion
  ``promo_gate`` adds later holds the version too, and the move of steps 8 and 9 is made only on
  a kernel PROMOTE or AWAIT_APPROVAL; any other verdict there is refused ``INPUT`` (field
  ``verdict``). The two refusals overlap: the second is reached only when the first is gone, so
  the tests measure each single mutant and the combined one (lesson 46). The agreement check of
  step 7 is reached only by a verdict that passed both: the decision of step 6 runs first, so a
  loss event never turns a failed criterion into an ``INPUT`` refusal (R6). The record's row
  groups partition ``promo_gate.Criterion``: the vs-champion group is every criterion that is
  neither an evidence row nor ``loss_event_inactive``, so no row the kernel graded is dropped
  from the record, and the tests pin each group to its reviewed members.
* R14 Timing against the pins (LR-44). A pin is the record of one demotion, so the last demotion
  of ``timing`` is at or after the demotion of every pin. Pins given without a
  ``last_demotion_ns``, or a pin demoted after it, are refused when the request is built
  (``INPUT`` naming ``timing``): the cooldown and the post-demotion evidence rule (R4) would
  otherwise be graded against a demotion older than a pin that governs the values.
* R15 Open questions, for the integrated review. (a) The desk's reasons other than
  ``PROMO.DWELL_NOT_MET`` have no ``PROMO.*`` code yet; the codes are requested through their
  owner document (``docs/GLOSSARY.md``), and the desk keeps its present spellings until the
  owner registers them. (b) ``user_approved`` is a bare flag here: binding the approval tap to
  the ``(version_id, gate, evidence_snapshot_id)`` it approved, so that a tap given for one
  evaluation cannot approve another, is the core's task, not this composition's.

Owner documents: the learning plan ``.cache/learning-design/PLAN.md`` 5.9 and task LE13;
    ``docs/LEARNING_RESEARCH.md`` 8.2 (flowchart, LR-25, LR-26), 8.3 (LR-47), 8.5
    (``PromotionRecord``, LR-44), the LR-32 count rule, LR-T01 and LR-T04; ``docs/GLOSSARY.md``
    (``PROMO.DWELL_NOT_MET``, the ``evs_`` id).
Filled in: Phase 16 (LE13, slices r5d and r6b, 2026-11-13).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from trader_domain.promo_alloc import (
    AllocPolicy,
    LossEventFlags,
    Placement,
    ShareInForce,
    ShareView,
    alloc_policy_from_values,
    raises_share,
    share_in_force,
)
from trader_domain.promo_criteria import (
    Gate,
    GateCode,
    GateCriterion,
    GateCriterionRow,
    GateEvaluation,
    GateEvidence,
    GateTiming,
    evaluate_gate,
)
from trader_domain.promo_gate import (
    Criterion,
    CriterionRow,
    EvidenceRow,
    GateRefusal,
    NicheMetrics,
    PromoGateError,
    PromotionCase,
    PromotionVerdict,
    RowOutcome,
    Verdict,
    VerdictCode,
    policy_from_values,
    promotion_verdict,
)
from trader_domain.promo_pin import (
    EVAL_INTERVAL_KEY,
    DemotionPin,
    EffectiveValues,
    PolicyValue,
    counts_toward_persistence,
    effective_values,
)
from trader_domain.promo_stage import (
    LiveSubState,
    MoveFacts,
    MoveRefusal,
    Stage,
    upward_move,
)

__all__ = [
    "ACTOR_SYSTEM",
    "COVERED_GATES",
    "DeskError",
    "DeskReason",
    "DeskRefusal",
    "DeskRow",
    "DeskVerdict",
    "EvaluationTrigger",
    "PromotionRecord",
    "PromotionRequest",
    "evaluate_promotion",
]

ACTOR_SYSTEM: Final = "SYSTEM"
"""The actor of every promotion record (LR 8.5: "actor SYSTEM")."""

_NS_PER_MS: Final = 1_000_000
_SNAPSHOT_ID: Final = re.compile(r"evs_[0-7][0-9A-HJKMNP-TV-Z]{25}")
"""``EvidenceSnapshot`` id: ``evs_`` and 26 Crockford base32 characters (GLOSSARY, ULID). A ULID
is 128 bits in 26 * 5 = 130, so its first character carries 3 bits and is ``0`` to ``7``."""

_COVERED: Final = MappingProxyType(
    {
        Gate.PAPER_TO_SHADOW: (Stage.PAPER, Stage.SHADOW),
        Gate.SHADOW_TO_CONTROLLED_LIVE: (Stage.SHADOW, Stage.CONTROLLED_LIVE),
    }
)
"""Each covered gate: the stage a version holds at it and the next rung it requests."""
COVERED_GATES: Final = tuple(_COVERED)

_E_VALUE_GATES: Final = frozenset({Gate.PAPER_TO_SHADOW})
"""The gates that grade the absolute e-value test (``promo_criteria``: PAPER forward)."""

_FLOORS: Final = frozenset(
    {GateCriterion.MIN_TRADES, GateCriterion.MIN_DAYS, GateCriterion.MIN_DISTINCT_REGIMES}
)
_EVIDENCE: Final = frozenset(
    {
        Criterion.EVIDENCE_PRESENT,
        Criterion.EVIDENCE_ADMISSIBLE,
        Criterion.EVIDENCE_AFTER_DEMOTION,
    }
)
_VS_CHAMPION: Final = frozenset(Criterion) - _EVIDENCE - {Criterion.LOSS_EVENT_INACTIVE}
"""The vs-champion rows (vetoes, paired primary, e-BH): every criterion of the verdict kernel that
is neither an evidence row nor ``loss_event_inactive``, so a graded row is never dropped from the
record (R13). It orders the record only; no decision reads it."""


class EvaluationTrigger(StrEnum):
    """What woke the evaluation (8.2): only ``EVAL_INTERVAL`` can add a persistence count."""

    EVAL_INTERVAL = "EVAL_INTERVAL"
    TRADE_COMPLETED = "TRADE_COMPLETED"
    STRATEGY_EVALUATION = "STRATEGY_EVALUATION"


class DeskRefusal(StrEnum):
    """Why the desk refused a request. Nothing is promoted on a refusal."""

    GATE_NOT_COVERED = "GATE_NOT_COVERED"
    STAGE_MISMATCH = "STAGE_MISMATCH"
    E_VALUE_MISMATCH = "E_VALUE_MISMATCH"
    INPUT = "INPUT"


class DeskError(ValueError):
    """A fixed refusal of the desk: its code and the request field (``verdict`` for a kernel
    verdict the desk cannot move on, R13). No input value is included."""

    __slots__ = ("code", "field")

    def __init__(self, code: DeskRefusal, field: str) -> None:
        self.code = code
        self.field = field
        super().__init__(f"promotion desk refused: {code.value} ({field})")


def _refuse(code: DeskRefusal, field: str) -> NoReturn:
    raise DeskError(code, field)


class DeskVerdict(StrEnum):
    """The LR 8.5 verdict set of a ``PromotionRecord``."""

    PROMOTE = "PROMOTE"
    HOLD = "HOLD"
    REJECT = "REJECT"
    DEMOTE = "DEMOTE"


class DeskReason(StrEnum):
    """The reason of a verdict. ``DWELL_NOT_MET`` is the GLOSSARY code ``PROMO.DWELL_NOT_MET``;
    the evidence reasons are ``promo_gate``'s REJECT codes, spelt the same."""

    CRITERIA_PASSED = "CRITERIA_PASSED"
    USER_APPROVED = "USER_APPROVED"
    DWELL_NOT_MET = "PROMO.DWELL_NOT_MET"
    CRITERIA_FAILED = "CRITERIA_FAILED"
    PERSISTENCE_PENDING = "PERSISTENCE_PENDING"
    LOSS_EVENT_ACTIVE = "LOSS_EVENT_ACTIVE"
    MOVE_REFUSED = "MOVE_REFUSED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    EVIDENCE_EMPTY = "EVIDENCE_EMPTY"
    EVIDENCE_INADMISSIBLE = "EVIDENCE_INADMISSIBLE"
    EVIDENCE_PRE_DEMOTION = "EVIDENCE_PRE_DEMOTION"


# --- the request --------------------------------------------------------------------------------


def _is_text(value: object) -> bool:
    return type(value) is str and value != ""


def _is_optional_int(value: object) -> bool:
    return value is None or type(value) is int


def _is_e_value(value: object) -> bool:
    """An e-value: an exact finite ``Decimal`` that is not negative (e-BH's own domain)."""
    return type(value) is Decimal and value.is_finite() and value >= 0


def _e_values_ok(e_values: Mapping[str, Decimal], version: object, gate: object) -> bool:
    """R3: every key a non-empty ``str`` and every value an e-value, and on a covered gate the
    version itself among the keys. Checked before step 4 compares anything."""
    for key, value in e_values.items():
        if not (_is_text(key) and _is_e_value(value)):
            return False
    covered = type(gate) is Gate and gate in _COVERED
    return not covered or (_is_text(version) and version in e_values)


def _timing_after_pins(timing: object, pins: object) -> bool:
    """R14: the last demotion of ``timing`` is at or after the demotion of every pin. A field of
    another type is refused on its own row, which comes first."""
    if type(timing) is not GateTiming or type(pins) is not tuple:
        return True
    pinned = tuple(pin.demoted_at_ns for pin in pins if type(pin) is DemotionPin)
    last = timing.last_demotion_ns
    return not pinned or (last is not None and max(pinned) <= last)


@dataclass(frozen=True, slots=True)
class PromotionRequest:
    """Everything one promotion evaluation of one version reads.

    ``current_values`` is the ACTIVE policy and ``pins`` the version's demotion pins.
    ``previous_alloc_policy`` is the allocation policy in force for this version at the previous
    evaluation and ``applied_share`` the c then in force, as the core persisted them from the
    previous record. Both mappings are copied once at construction into read-only mappings, so a
    later change to the caller's mapping cannot change the evaluation. Each field is checked for
    its exact type (``INPUT`` naming the field); the kernels check the domains, except the
    e-values (R3) and the timing against the pins (R14), which are checked here, so that a
    DWELL_NOT_MET evaluation, which reaches no verdict kernel, refuses them too.
    """

    version_id: str
    policy_ref: str
    evidence_snapshot_id: str
    trigger: EvaluationTrigger
    current_values: Mapping[str, PolicyValue]
    pins: tuple[DemotionPin, ...]
    gate: Gate
    stage: Stage
    timing: GateTiming
    min_n_floor: int
    persistence_count: int
    previous_counted_ns: int | None
    gate_evidence: GateEvidence
    challenger: NicheMetrics
    champion: NicheMetrics | None
    paired_lcb: Decimal | None
    e_values: Mapping[str, Decimal]
    evidence_rows: tuple[EvidenceRow, ...]
    loss_flags: LossEventFlags
    applied_share: Decimal
    previous_alloc_policy: AllocPolicy
    move_facts: MoveFacts
    user_approved: bool

    def __post_init__(self) -> None:
        if not isinstance(self.current_values, Mapping):
            _refuse(DeskRefusal.INPUT, "current_values")
        if not isinstance(self.e_values, Mapping):
            _refuse(DeskRefusal.INPUT, "e_values")
        object.__setattr__(self, "current_values", MappingProxyType(dict(self.current_values)))
        object.__setattr__(self, "e_values", MappingProxyType(dict(self.e_values)))
        for name, ok in self._checks():
            if not ok:
                _refuse(DeskRefusal.INPUT, name)

    def _checks(self) -> tuple[tuple[str, bool], ...]:
        snapshot = self.evidence_snapshot_id
        return (
            ("version_id", _is_text(self.version_id)),
            ("policy_ref", _is_text(self.policy_ref)),
            (
                "evidence_snapshot_id",
                type(snapshot) is str and _SNAPSHOT_ID.fullmatch(snapshot) is not None,
            ),
            ("trigger", type(self.trigger) is EvaluationTrigger),
            (
                "pins",
                type(self.pins) is tuple and all(type(pin) is DemotionPin for pin in self.pins),
            ),
            ("gate", type(self.gate) is Gate),
            ("stage", type(self.stage) is Stage),
            ("timing", type(self.timing) is GateTiming),
            ("timing", _timing_after_pins(self.timing, self.pins)),
            ("min_n_floor", type(self.min_n_floor) is int),
            ("persistence_count", type(self.persistence_count) is int),
            ("previous_counted_ns", _is_optional_int(self.previous_counted_ns)),
            ("gate_evidence", type(self.gate_evidence) is GateEvidence),
            ("challenger", type(self.challenger) is NicheMetrics),
            ("champion", self.champion is None or type(self.champion) is NicheMetrics),
            ("paired_lcb", self.paired_lcb is None or type(self.paired_lcb) is Decimal),
            ("e_values", _e_values_ok(self.e_values, self.version_id, self.gate)),
            (
                "evidence_rows",
                type(self.evidence_rows) is tuple
                and all(type(row) is EvidenceRow for row in self.evidence_rows),
            ),
            ("loss_flags", type(self.loss_flags) is LossEventFlags),
            ("applied_share", type(self.applied_share) is Decimal),
            ("previous_alloc_policy", type(self.previous_alloc_policy) is AllocPolicy),
            ("move_facts", type(self.move_facts) is MoveFacts),
            ("user_approved", type(self.user_approved) is bool),
        )


# --- the record ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DeskRow:
    """One criterion row of a ``PromotionRecord`` (LR 8.5: name, required, floor applied,
    observed, bound, pass)."""

    name: str
    required: bool
    floor_applied: bool
    observed: Decimal | None
    bound: Decimal | None
    outcome: RowOutcome


@dataclass(frozen=True, slots=True)
class PromotionRecord:
    """The record of one promotion evaluation (LR 8.5 ``PromotionRecord`` without the ``prm_`` id
    and the audit seq, which the core adds).

    ``counted`` is the step 2 spacing decision (R10): this evaluation could add a count. It is
    true on a DWELL_NOT_MET or CRITERIA_FAILED record too, where no count was added, so the core
    advances ``previous_counted_ns`` only when ``persistence_count`` increased. The fields are
    fixed: slice r6c imports this record.
    """

    version_id: str
    from_stage: Stage
    requested_stage: Stage
    stage_after: Stage
    trigger: EvaluationTrigger
    policy_ref: str
    pins_used: tuple[str, ...]
    overridden_keys: tuple[str, ...]
    evidence_snapshot_id: str
    rows: tuple[DeskRow, ...]
    waivers: tuple[str, ...]
    verdict: DeskVerdict
    reason: DeskReason
    move_refusals: tuple[MoveRefusal, ...]
    persistence_count: int
    counted: bool
    sub_state: LiveSubState | None
    actor: str
    allocation_applied: Decimal
    unclamped_share: Decimal
    clamped: bool
    alloc_policy_in_force: AllocPolicy


@dataclass(frozen=True, slots=True)
class _Evaluation:
    """What every step after the pin shares: the request, the move and the allocation views."""

    request: PromotionRequest
    source: Stage
    target: Stage
    effective: EffectiveValues
    counted: bool
    before: ShareView
    after: ShareView


@dataclass(frozen=True, slots=True)
class _Decision:
    """The outcome of the decision steps, before it is written as a record."""

    verdict: DeskVerdict
    reason: DeskReason
    count: int
    share: ShareInForce
    policy: AllocPolicy
    refusals: tuple[MoveRefusal, ...] = ()
    sub_state: LiveSubState | None = None


# --- the steps ----------------------------------------------------------------------------------


def _target(gate: Gate, stage: Stage) -> Stage:
    """The next rung a covered gate requests; ``stage`` must be the gate's held stage (R12)."""
    move = _COVERED.get(gate)
    if move is None:
        _refuse(DeskRefusal.GATE_NOT_COVERED, "gate")
    if stage is not move[0]:
        _refuse(DeskRefusal.STAGE_MISMATCH, "stage")
    return move[1]


def _eval_interval(values: Mapping[str, PolicyValue]) -> Decimal:
    """``promo.eval_interval_s`` of the effective values, or ``SYS.POLICY_INCOMPLETE`` (R2)."""
    value = values.get(EVAL_INTERVAL_KEY)
    if type(value) is not Decimal:
        raise PromoGateError(GateRefusal.POLICY_INCOMPLETE, EVAL_INTERVAL_KEY)
    return value


def _check_e_value(request: PromotionRequest) -> None:
    """Step 4 (R3): the e-value the gate grades is the version's e-value in e-BH."""
    if request.gate not in _E_VALUE_GATES:
        return
    e_values = request.e_values
    version = request.version_id
    if version not in e_values or e_values[version] != request.gate_evidence.e_value:
        _refuse(DeskRefusal.E_VALUE_MISMATCH, "gate_evidence.e_value")


def _case(request: PromotionRequest, *, raises: bool) -> PromotionCase:
    """The verdict kernel's case; the last demotion crosses into milliseconds exactly (R4)."""
    demoted = request.timing.last_demotion_ns
    last_demotion_ms = None if demoted is None else demoted // _NS_PER_MS
    return PromotionCase(
        candidate=request.version_id,
        challenger=request.challenger,
        champion=request.champion,
        paired_lcb=request.paired_lcb,
        e_values=request.e_values,
        evidence=request.evidence_rows,
        last_demotion_ms=last_demotion_ms,
        loss_event_active=request.loss_flags.active,
        raises_allocation=raises,
    )


def _in_force_policy(evaluation: _Evaluation, share: ShareInForce) -> AllocPolicy:
    """R6: a held raise keeps the allocation policy of ``before``."""
    return evaluation.before.policy if share.held else evaluation.after.policy


def _stay(
    evaluation: _Evaluation,
    verdict: DeskVerdict,
    reason: DeskReason,
    count: int,
    refusals: tuple[MoveRefusal, ...] = (),
) -> _Decision:
    """Step 10: no move; the version at its stage under the new allocation policy."""
    request = evaluation.request
    stay = ShareView(evaluation.after.policy, Placement(evaluation.source))
    share = share_in_force(
        evaluation.before, stay, applied=request.applied_share, flags=request.loss_flags
    )
    policy = _in_force_policy(evaluation, share)
    return _Decision(verdict, reason, count, share, policy, refusals)


def _move(evaluation: _Evaluation, verdict: PromotionVerdict, count: int) -> _Decision:
    """Steps 7 to 9: the loss hold, the ladder and the approval tap. Only a kernel PROMOTE or
    AWAIT_APPROVAL is moved (R13)."""
    request = evaluation.request
    share = share_in_force(
        evaluation.before, evaluation.after, applied=request.applied_share, flags=request.loss_flags
    )
    if share.held is not (verdict.code is VerdictCode.LOSS_EVENT_ACTIVE):
        _refuse(DeskRefusal.INPUT, "loss_flags")
    if verdict.code is VerdictCode.LOSS_EVENT_ACTIVE:
        policy = _in_force_policy(evaluation, share)
        return _Decision(DeskVerdict.HOLD, DeskReason.LOSS_EVENT_ACTIVE, count, share, policy)
    awaiting = verdict.verdict is Verdict.AWAIT_APPROVAL
    if not awaiting and verdict.verdict is not Verdict.PROMOTE:
        _refuse(DeskRefusal.INPUT, "verdict")
    move = upward_move(evaluation.source, evaluation.target, request.move_facts)
    if move.refusals:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.MOVE_REFUSED, count, move.refusals)
    if awaiting and not request.user_approved:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.APPROVAL_PENDING, count)
    reason = DeskReason.USER_APPROVED if awaiting else DeskReason.CRITERIA_PASSED
    policy = _in_force_policy(evaluation, share)
    return _Decision(DeskVerdict.PROMOTE, reason, count, share, policy, sub_state=move.sub_state)


def _decide(
    evaluation: _Evaluation, graded: GateEvaluation, verdict: PromotionVerdict
) -> _Decision:
    """Step 6: REJECT, the all-criteria reset and the persistence count (R5, R13)."""
    if verdict.verdict is Verdict.REJECT:
        reason = DeskReason(verdict.code.value)
        return _stay(evaluation, DeskVerdict.REJECT, reason, 0)
    criteria_held = (
        verdict.verdict is Verdict.HOLD and verdict.code is not VerdictCode.LOSS_EVENT_ACTIVE
    )
    if graded.code is GateCode.CRITERIA_FAILED or criteria_held:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED, 0)
    count = graded.persistence_count
    if graded.code is GateCode.PERSISTENCE_PENDING:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.PERSISTENCE_PENDING, count)
    return _move(evaluation, verdict, count)


# --- the rows -----------------------------------------------------------------------------------


def _verdict_row(row: CriterionRow) -> DeskRow:
    return DeskRow(
        name=row.criterion.value,
        required=True,
        floor_applied=False,
        observed=row.observed,
        bound=row.bound,
        outcome=row.outcome,
    )


def _floor_applied(evaluation: _Evaluation, criterion: GateCriterion) -> bool:
    """R8: the evidence floor raised the bound of a sample-size row above the policy value."""
    if criterion not in _FLOORS:
        return False
    request = evaluation.request
    key = f"promo.gate.{request.gate.value}.{criterion.value}"
    value = evaluation.effective.values.get(key)
    return type(value) is Decimal and Decimal(request.min_n_floor) > value


def _gate_row(evaluation: _Evaluation, row: GateCriterionRow) -> DeskRow:
    floor = _floor_applied(evaluation, row.criterion)
    required = not row.waived
    return DeskRow(row.criterion.value, required, floor, row.observed, row.bound, row.outcome)


def _rows(
    evaluation: _Evaluation, graded: GateEvaluation, verdict: PromotionVerdict
) -> tuple[DeskRow, ...]:
    """R9: evidence, absolute, vs-champion, then ``loss_event_inactive``."""
    graded_rows = verdict.rows
    return (
        *(_verdict_row(row) for row in graded_rows if row.criterion in _EVIDENCE),
        *(_gate_row(evaluation, row) for row in graded.rows),
        *(_verdict_row(row) for row in graded_rows if row.criterion in _VS_CHAMPION),
        *(
            _verdict_row(row)
            for row in graded_rows
            if row.criterion is Criterion.LOSS_EVENT_INACTIVE
        ),
    )


def _record(
    evaluation: _Evaluation,
    decision: _Decision,
    rows: tuple[DeskRow, ...],
    waived: tuple[GateCriterion, ...],
) -> PromotionRecord:
    request = evaluation.request
    share = decision.share
    return PromotionRecord(
        version_id=request.version_id,
        from_stage=evaluation.source,
        requested_stage=evaluation.target,
        stage_after=share.stage,
        trigger=request.trigger,
        policy_ref=request.policy_ref,
        pins_used=evaluation.effective.pins_used,
        overridden_keys=evaluation.effective.overridden_keys,
        evidence_snapshot_id=request.evidence_snapshot_id,
        rows=rows,
        waivers=tuple(criterion.value for criterion in waived),
        verdict=decision.verdict,
        reason=decision.reason,
        move_refusals=decision.refusals,
        persistence_count=decision.count,
        counted=evaluation.counted,
        sub_state=decision.sub_state,
        actor=ACTOR_SYSTEM,
        allocation_applied=share.share,
        unclamped_share=share.unclamped_share,
        clamped=share.clamped,
        alloc_policy_in_force=decision.policy,
    )


# --- the evaluation -----------------------------------------------------------------------------


def evaluate_promotion(request: PromotionRequest) -> PromotionRecord:
    """One promotion evaluation of one version (steps 1 to 10 of the module docstring).

    Refusals promote nothing: ``DeskError`` (``GATE_NOT_COVERED``, ``STAGE_MISMATCH``,
    ``E_VALUE_MISMATCH``, ``INPUT``) and every kernel refusal, which propagates unchanged
    (``PromoGateError`` with ``SYS.POLICY_INCOMPLETE`` for a policy gap, ``promo_pin``'s
    ``ValueError`` and ``TypeError``, ``StageError``).
    """
    if type(request) is not PromotionRequest:
        _refuse(DeskRefusal.INPUT, "request")
    target = _target(request.gate, request.stage)
    source = request.stage
    now_ns = request.timing.now_ns
    effective = effective_values(request.current_values, request.pins, now_ns)
    values = effective.values
    spaced = counts_toward_persistence(request.previous_counted_ns, now_ns, _eval_interval(values))
    counted = request.trigger is EvaluationTrigger.EVAL_INTERVAL and spaced
    policy = policy_from_values(values)
    alloc = alloc_policy_from_values(values)
    graded = evaluate_gate(
        request.gate,
        values,
        request.gate_evidence,
        request.timing,
        min_n_floor=request.min_n_floor,
        persistence_count=request.persistence_count,
        counted=counted,
    )
    _check_e_value(request)
    before = ShareView(request.previous_alloc_policy, Placement(source))
    after = ShareView(alloc, Placement(target))
    evaluation = _Evaluation(request, source, target, effective, counted, before, after)
    if graded.code is GateCode.DWELL_NOT_MET:
        held = _stay(
            evaluation, DeskVerdict.HOLD, DeskReason.DWELL_NOT_MET, graded.persistence_count
        )
        return _record(evaluation, held, (), ())
    verdict = promotion_verdict(policy, _case(request, raises=raises_share(before, after)))
    decision = _decide(evaluation, graded, verdict)
    return _record(evaluation, decision, _rows(evaluation, graded, verdict), graded.waived)
