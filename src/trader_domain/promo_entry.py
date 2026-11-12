"""The L0 entry gates of the PromotionDesk: a LAB or OBSERVE version enters PAPER (LE13, r6c).

"Given the ACTIVE policy, the demotion pins, an entry gate, the evidence summary and snapshot of
one LAB or OBSERVE version and, at ``lab_to_paper``, the plan 5.9 Lab facts: does this version
enter PAPER now, is it held or rejected, and what is the record of that evaluation?" A pure
composition of the five lane kernels ``promo_pin``, ``promo_criteria``, ``promo_gate``,
``promo_alloc`` and ``promo_stage`` and of the public record types of ``promo_desk``. It reads no
clock and no file, calls no service, stores nothing, uses no float and no randomness; it imports
the standard library, those five kernels and ``promo_desk`` only. The core PromotionDesk calls
``evaluate_entry`` and adds the ``prm_`` id and the audit seq; it writes the audit row before it
acts on the verdict (LR-28).

This slice covers the two gates that ``promo_desk`` refuses with ``GATE_NOT_COVERED``:
``lab_to_paper`` (LAB to PAPER; LR-26: "LAB may enter PAPER directly") and ``observe_to_paper``
(OBSERVE to PAPER). Every other gate is refused here with ``GATE_NOT_COVERED``, and a stage that
is not the gate's held stage with ``STAGE_MISMATCH``, both before any read. An entry gate has no
champion: the request carries no challenger, champion, paired bound or e-values, and no
vs-champion row is graded.

The steps, in the order of the LEARNING_RESEARCH 8.2 flowchart:

1. Pin. ``effective_values(current_values, pins, now_ns)``: per key the tighter of the ACTIVE
   policy and every binding demotion pin (LR-44). Every policy read below reads these values.
2. Count. ``promo.eval_interval_s`` is read (``SYS.POLICY_INCOMPLETE`` when it is missing) and
   ``counts_toward_persistence`` decides the spacing; only an ``EVAL_INTERVAL`` trigger adds a
   count, a ``TRADE_COMPLETED`` or ``STRATEGY_EVALUATION`` trigger refreshes (LR-32 count rule).
3. Policies. ``policy_from_values`` (for its approval switch) and ``alloc_policy_from_values``
   are read before the dwell branch (E1).
4. Gate. ``evaluate_gate`` grades the floors at ``max(policy value, inv.evidence.min_n_floor)``,
   the ten ``promo.gate.lab_to_paper.require`` items at ``lab_to_paper``, the dwell (0 at LAB and
   OBSERVE, which have no dwell key) and the cooldown after a demotion, and advances the count.
   ``PROMO.DWELL_NOT_MET`` is HOLD with no row graded and the count kept.
5. Evidence. The rows ``evidence_present``, ``evidence_admissible`` and
   ``evidence_after_demotion``, graded as ``promo_gate`` grades them, in its order and with its
   REJECT codes, except that a HYPOTHETICAL row is admissible at ``observe_to_paper`` (E3).
6. Lab facts. At ``lab_to_paper`` the seven plan 5.9 facts that have no ``promo.*`` key are
   required rows (E5).
7. Decision. An evidence REJECT is REJECT with count 0. Any failed row (an absolute criterion, a
   ``require`` item or a Lab fact) is HOLD ``CRITERIA_FAILED`` with count 0, whatever count the
   gate returned (8.2: all criteria pass in consecutive evaluations). A pending persistence is
   HOLD ``PERSISTENCE_PENDING``.
8. Move. ``upward_move(stage, PAPER, move_facts)``; any refusal is HOLD ``MOVE_REFUSED`` listing
   them, count kept.
9. Approval. With ``promo.require_user_approval`` the move waits: HOLD ``APPROVAL_PENDING`` until
   ``user_approved``, then PROMOTE ``USER_APPROVED``; with the switch off PROMOTE
   ``CRITERIA_PASSED``.
10. Share. ``share_in_force`` gives the record's placement and c: PAPER after a PROMOTE, the held
    stage otherwise (E7).

Readings, for the integrated review:

* E1 Fail closed on every evaluation (``promo_desk`` R1, LR-25). The interval, the verdict policy
  and the allocation policy are read right after the pin, and the gate's keys by
  ``evaluate_gate`` before its own dwell check, so a missing or invalid key is refused on every
  evaluation, the DWELL_NOT_MET one included, never held. The verdict policy is read in full
  although an entry gate uses only its approval switch: the ``promo.*`` policy is one closed key
  set, and a gap in it promotes nothing.
* E2 Books (LR-25 "rows of books the gate does not name", LR-03). ``EvidenceRow`` carries no book,
  and LR-03 keeps real, PAPER, SHADOW and hypothetical results in separate tables (``book``, the
  CF ledger) without spelling a book on a row; no existing contract names the book of an evidence
  row. So the core's EvidenceSnapshot producer selects the gate's book before the rows reach this
  module (8.3 "Evidence from": the Lab jobs for ``lab_to_paper``, the OBSERVE CF marks for
  ``observe_to_paper``); this module can neither see nor check it.
* E3 Admissibility (LR-25, LR-14). LEAKY_REPLAY and QUALITY_FLAGGED rows are inadmissible at both
  gates. A HYPOTHETICAL row is admissible at ``observe_to_paper`` only (LR-25: "except for the
  OBSERVE gate"; LR-14: CF marks are evidence only for the OBSERVE to PAPER gate, operational
  readiness); at ``lab_to_paper`` it is EVIDENCE_INADMISSIBLE, as at every gate of
  ``promo_gate``. Each flag must be exactly an ``EvidenceFlag`` (``INPUT`` naming
  ``evidence_rows``): ``EvidenceRow`` checks only that its flags form a frozenset, and the text
  ``HYPOTHETICAL`` equals the member, so a look-alike text could otherwise use the exception.
* E4 Time bridge (``promo_desk`` R4, mirrored). A row must be recorded strictly after the last
  demotion: ``r * 10**6 > d`` for the row's milliseconds ``r`` and the demotion's nanoseconds
  ``d``. The module compares ``r > q`` with ``q`` the integer floor of ``d / 10**6``, which is the
  same test at every size (proof in ``promo_desk`` R4). Unlike the desk, the comparison is made
  here, so no kernel would refuse a float quotient; it would compare wrongly instead: at
  ``d = 9000000000000999999`` the float quotient rounds up to ``9000000000001.0`` and rejects a
  row recorded at ``9000000000001`` ms, which is after the demotion.
* E5 Lab facts (plan 5.9 LAB to PAPER). Their producer is LE12 (Phase 15): the Lab benchmarks of
  ratia-08, the CONCENTRATED flag of BUC-05 and the crash replays, whose ``LIQUIDATION_PATH``
  failure LEARNING_RESEARCH 6.4 defines. They have no ``promo.*`` key: they are inputs
  (``LabFacts``), each exactly a ``bool`` or ``None``, graded as required rows at
  ``lab_to_paper`` only, in plan order: beats cash, buy-and-hold and short-and-hold at matched
  volatility (one row each), not CONCENTRATED, and no LIQUIDATION_PATH on 2020-03-12, 2021-05-19
  and 2025-10-10 (one row each). ``True`` passes; ``False`` and ``None`` (not given) fail, and a
  missing fact is never read as a pass. A row records the fact as observed 1 (``True``), 0
  (``False``) or nothing (not given) against the bound 1. They are not read at
  ``observe_to_paper``.
* E6 No LAB to OBSERVE gate. LR 8.3 has no LAB_to_OBSERVE row and ``Gate`` has none. The ladder
  lists OBSERVE as the next rung of LAB (``promo_stage.next_rungs``), but no gate grades that
  move, so this module covers the entry into PAPER only and never requests OBSERVE.
* E7 Share (LR-45, LR-47). LAB, OBSERVE and PAPER are off the live tiers, so c is 1 before and
  after every entry move and no entry move raises it: the LR-47 loss-event hold never applies,
  and no ``loss_event_inactive`` row is recorded. The module checks this on every share it
  records: a move that ``raises_share`` calls a raise, a held share or a c other than 1 is refused
  (``INPUT`` naming ``applied_share``), never recorded. ``alloc_policy_in_force`` is the
  allocation policy of the effective values, since nothing is ever held.
* E8 Mirrors. ``promo_desk`` belongs to another slice and is not edited, and its private helpers
  are not imported. This module has its own equivalents of ``_refuse``, the snapshot id pattern,
  the interval read (R2), the time bridge (R4), the floor flag (R8), the gate row and the record
  builder, and mirrors ``promo_gate._evidence_rows`` and ``_graded`` with the OBSERVE exception
  of E3. The tests hold its evidence rows equal to ``promotion_verdict``'s on every input that
  the exception does not touch.
* E9 Rows and count (``promo_desk`` R5, R8 to R10). Rows are in the order evidence, absolute (the
  seven 8.3 items, then the ten ``require`` items at ``lab_to_paper``), Lab facts. A
  DWELL_NOT_MET record has no rows; every other record has all of them, a REJECT one included.
  ``required`` is false only for a waived (``NOT_REQUIRED``) absolute row, which ``waivers`` also
  names. The decision reads the rows themselves: any FAILED row resets the count to 0, so a
  criterion ``promo_criteria`` adds later holds the version through its own row. ``counted`` is
  the step 2 decision; on PROMOTE ``persistence_count`` is the count that passed the gate, and
  the core starts the next gate at 0. ``sub_state`` is always none (PAPER is not a live tier).
* E10 No stage skip (INV-13, LR-26). The held stage is checked before any read
  (``STAGE_MISMATCH``) and the move asked of ``upward_move`` starts at the request's own stage,
  so the ladder refuses a skip on its own as well (``STAGE_SKIP``).

Owner documents: the learning plan ``.cache/learning-design/PLAN.md`` 5.9 ("LAB to PAPER") and
    task LE13; ``docs/LEARNING_RESEARCH.md`` LR-03, LR-14, 6.4 (``LIQUIDATION_PATH``), 8.2
    (flowchart, LR-25, LR-26), 8.3 (the LAB_to_PAPER and OBSERVE_to_PAPER rows, LR-45, LR-47)
    and 8.5 (``PromotionRecord``, LR-44).
Filled in: Phase 16 (LE13, slice r6c, 2026-11-13).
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
from trader_domain.promo_desk import (
    ACTOR_SYSTEM,
    DeskError,
    DeskReason,
    DeskRefusal,
    DeskRow,
    DeskVerdict,
    EvaluationTrigger,
    PromotionRecord,
)
from trader_domain.promo_gate import (
    Criterion,
    CriterionRow,
    EvidenceFlag,
    EvidenceRow,
    GateRefusal,
    PromoGateError,
    RowOutcome,
    policy_from_values,
)
from trader_domain.promo_pin import (
    EVAL_INTERVAL_KEY,
    DemotionPin,
    EffectiveValues,
    PolicyValue,
    counts_toward_persistence,
    effective_values,
)
from trader_domain.promo_stage import LiveSubState, MoveFacts, MoveRefusal, Stage, upward_move

__all__ = [
    "ENTRY_GATES",
    "EntryRequest",
    "LabFact",
    "LabFacts",
    "evaluate_entry",
]

_NS_PER_MS: Final = 1_000_000
_ONE: Final = Decimal(1)
_ZERO: Final = Decimal(0)
_SNAPSHOT_ID: Final = re.compile(r"evs_[0-9A-HJKMNP-TV-Z]{26}")
"""``EvidenceSnapshot`` id: ``evs_`` and 26 Crockford base32 characters (GLOSSARY, ULID)."""

_ENTRY: Final = MappingProxyType(
    {
        Gate.LAB_TO_PAPER: (Stage.LAB, Stage.PAPER),
        Gate.OBSERVE_TO_PAPER: (Stage.OBSERVE, Stage.PAPER),
    }
)
"""Each entry gate: the stage a version holds at it and the rung it requests (LR-26)."""
ENTRY_GATES: Final = tuple(_ENTRY)

_CF_GATES: Final = frozenset({Gate.OBSERVE_TO_PAPER})
"""The gates at which a HYPOTHETICAL row (a CF mark) is admissible (LR-25, LR-14; E3)."""
_CF_FLAGS: Final = frozenset({EvidenceFlag.HYPOTHETICAL})
"""The one flag that exception admits; LEAKY_REPLAY and QUALITY_FLAGGED never are."""
_NO_FLAGS: Final[frozenset[EvidenceFlag]] = frozenset()
_LAB_FACT_GATES: Final = frozenset({Gate.LAB_TO_PAPER})
"""The gates that grade the plan 5.9 Lab facts (E5)."""
_FLOORS: Final = frozenset(
    {GateCriterion.MIN_TRADES, GateCriterion.MIN_DAYS, GateCriterion.MIN_DISTINCT_REGIMES}
)


def _refuse(code: DeskRefusal, field: str) -> NoReturn:
    raise DeskError(code, field)


# --- the Lab facts ------------------------------------------------------------------------------


class LabFact(StrEnum):
    """The plan 5.9 LAB to PAPER facts that have no ``promo.*`` key, in plan order (E5)."""

    BEATS_CASH = "beats_cash"
    BEATS_BUY_AND_HOLD = "beats_buy_and_hold"
    BEATS_SHORT_AND_HOLD = "beats_short_and_hold"
    NOT_CONCENTRATED = "not_concentrated"
    NO_LIQUIDATION_PATH_2020_03_12 = "no_liquidation_path_2020_03_12"
    NO_LIQUIDATION_PATH_2021_05_19 = "no_liquidation_path_2021_05_19"
    NO_LIQUIDATION_PATH_2025_10_10 = "no_liquidation_path_2025_10_10"


@dataclass(frozen=True, slots=True)
class LabFacts:
    """The Lab facts of one LAB version (E5), as LE12 reports them; ``None`` is not given.

    Each fact is exactly a ``bool`` or ``None``; any other value is refused (``INPUT`` naming
    ``lab_facts.<fact>``). Only ``True`` passes its row.
    """

    beats_cash: bool | None = None
    beats_buy_and_hold: bool | None = None
    beats_short_and_hold: bool | None = None
    not_concentrated: bool | None = None
    no_liquidation_path_2020_03_12: bool | None = None
    no_liquidation_path_2021_05_19: bool | None = None
    no_liquidation_path_2025_10_10: bool | None = None

    def __post_init__(self) -> None:
        for fact, value in self.items():
            if value is not None and type(value) is not bool:
                _refuse(DeskRefusal.INPUT, f"lab_facts.{fact.value}")

    def items(self) -> tuple[tuple[LabFact, bool | None], ...]:
        """Each fact and its value, in ``LabFact`` order."""
        return (
            (LabFact.BEATS_CASH, self.beats_cash),
            (LabFact.BEATS_BUY_AND_HOLD, self.beats_buy_and_hold),
            (LabFact.BEATS_SHORT_AND_HOLD, self.beats_short_and_hold),
            (LabFact.NOT_CONCENTRATED, self.not_concentrated),
            (LabFact.NO_LIQUIDATION_PATH_2020_03_12, self.no_liquidation_path_2020_03_12),
            (LabFact.NO_LIQUIDATION_PATH_2021_05_19, self.no_liquidation_path_2021_05_19),
            (LabFact.NO_LIQUIDATION_PATH_2025_10_10, self.no_liquidation_path_2025_10_10),
        )


# --- the request --------------------------------------------------------------------------------


def _is_text(value: object) -> bool:
    return type(value) is str and value != ""


def _is_optional_int(value: object) -> bool:
    return value is None or type(value) is int


def _is_evidence_row(row: object) -> bool:
    """An ``EvidenceRow`` whose every flag is exactly an ``EvidenceFlag`` (E3)."""
    return type(row) is EvidenceRow and all(type(flag) is EvidenceFlag for flag in row.flags)


@dataclass(frozen=True, slots=True)
class EntryRequest:
    """Everything one entry evaluation of one LAB or OBSERVE version reads.

    The fields are those of ``promo_desk.PromotionRequest`` without the challenger, the champion,
    the paired bound and the e-values, plus ``lab_facts`` (read at ``lab_to_paper`` only).
    ``current_values`` is copied once at construction into a read-only mapping, so a later change
    to the caller's mapping cannot change the evaluation. Each field is checked for its exact type
    (``INPUT`` naming the field); the kernels check the domains.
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
    evidence_rows: tuple[EvidenceRow, ...]
    lab_facts: LabFacts
    loss_flags: LossEventFlags
    applied_share: Decimal
    previous_alloc_policy: AllocPolicy
    move_facts: MoveFacts
    user_approved: bool

    def __post_init__(self) -> None:
        if not isinstance(self.current_values, Mapping):
            _refuse(DeskRefusal.INPUT, "current_values")
        object.__setattr__(self, "current_values", MappingProxyType(dict(self.current_values)))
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
            ("min_n_floor", type(self.min_n_floor) is int),
            ("persistence_count", type(self.persistence_count) is int),
            ("previous_counted_ns", _is_optional_int(self.previous_counted_ns)),
            ("gate_evidence", type(self.gate_evidence) is GateEvidence),
            (
                "evidence_rows",
                type(self.evidence_rows) is tuple
                and all(_is_evidence_row(row) for row in self.evidence_rows),
            ),
            ("lab_facts", type(self.lab_facts) is LabFacts),
            ("loss_flags", type(self.loss_flags) is LossEventFlags),
            ("applied_share", type(self.applied_share) is Decimal),
            ("previous_alloc_policy", type(self.previous_alloc_policy) is AllocPolicy),
            ("move_facts", type(self.move_facts) is MoveFacts),
            ("user_approved", type(self.user_approved) is bool),
        )


# --- the steps ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Evaluation:
    """What every step after the pin shares: the request, the move, the switch and the views."""

    request: EntryRequest
    source: Stage
    target: Stage
    effective: EffectiveValues
    counted: bool
    approval: bool
    before: ShareView
    after: ShareView


@dataclass(frozen=True, slots=True)
class _Decision:
    """The outcome of the decision steps, before it is written as a record."""

    verdict: DeskVerdict
    reason: DeskReason
    count: int
    share: ShareInForce
    refusals: tuple[MoveRefusal, ...] = ()
    sub_state: LiveSubState | None = None


def _target(gate: Gate, stage: Stage) -> Stage:
    """The rung an entry gate requests; ``stage`` must be the gate's held stage (E10)."""
    move = _ENTRY.get(gate)
    if move is None:
        _refuse(DeskRefusal.GATE_NOT_COVERED, "gate")
    if stage is not move[0]:
        _refuse(DeskRefusal.STAGE_MISMATCH, "stage")
    return move[1]


def _eval_interval(values: Mapping[str, PolicyValue]) -> Decimal:
    """``promo.eval_interval_s`` of the effective values, or ``SYS.POLICY_INCOMPLETE`` (E1)."""
    value = values.get(EVAL_INTERVAL_KEY)
    if type(value) is not Decimal:
        raise PromoGateError(GateRefusal.POLICY_INCOMPLETE, EVAL_INTERVAL_KEY)
    return value


def _share(evaluation: _Evaluation, view: ShareView) -> ShareInForce:
    """Step 10 (E7): the placement and c in force. Off the live tiers no move raises c and c is
    exactly 1; a share that says otherwise is refused, never recorded."""
    request = evaluation.request
    before = evaluation.before
    share = share_in_force(before, view, applied=request.applied_share, flags=request.loss_flags)
    if raises_share(before, view) or share.held or share.share != _ONE:
        _refuse(DeskRefusal.INPUT, "applied_share")
    return share


def _stay(
    evaluation: _Evaluation,
    verdict: DeskVerdict,
    reason: DeskReason,
    count: int,
    refusals: tuple[MoveRefusal, ...] = (),
) -> _Decision:
    """No move: the version at its stage under the allocation policy of the effective values."""
    stay = ShareView(evaluation.after.policy, Placement(evaluation.source))
    return _Decision(verdict, reason, count, _share(evaluation, stay), refusals)


def _move(evaluation: _Evaluation, count: int) -> _Decision:
    """Steps 8 and 9: the ladder and the approval tap."""
    request = evaluation.request
    move = upward_move(evaluation.source, evaluation.target, request.move_facts)
    if move.refusals:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.MOVE_REFUSED, count, move.refusals)
    if evaluation.approval and not request.user_approved:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.APPROVAL_PENDING, count)
    reason = DeskReason.USER_APPROVED if evaluation.approval else DeskReason.CRITERIA_PASSED
    share = _share(evaluation, evaluation.after)
    return _Decision(DeskVerdict.PROMOTE, reason, count, share, sub_state=move.sub_state)


def _decide(
    evaluation: _Evaluation,
    graded: GateEvaluation,
    rejected: DeskReason | None,
    rows: tuple[DeskRow, ...],
) -> _Decision:
    """Step 7: REJECT, the all-criteria reset and the persistence count (E9)."""
    if rejected is not None:
        return _stay(evaluation, DeskVerdict.REJECT, rejected, 0)
    if any(row.outcome is RowOutcome.FAILED for row in rows):
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED, 0)
    count = graded.persistence_count
    if graded.code is GateCode.PERSISTENCE_PENDING:
        return _stay(evaluation, DeskVerdict.HOLD, DeskReason.PERSISTENCE_PENDING, count)
    return _move(evaluation, count)


# --- the rows -----------------------------------------------------------------------------------


def _graded(criterion: Criterion, *, ok: bool) -> CriterionRow:
    return CriterionRow(criterion, RowOutcome.PASSED if ok else RowOutcome.FAILED)


def _last_demotion_ms(timing: GateTiming) -> int | None:
    """E4: the last demotion in milliseconds, by integer floor division."""
    demoted = timing.last_demotion_ns
    return None if demoted is None else demoted // _NS_PER_MS


def _evidence(request: EntryRequest) -> tuple[DeskReason | None, tuple[CriterionRow, ...]]:
    """Step 5 (E3, E4): ``promo_gate._evidence_rows`` with the OBSERVE exception; the same rows,
    order and REJECT codes."""
    rows = request.evidence_rows
    admitted = _CF_FLAGS if request.gate in _CF_GATES else _NO_FLAGS
    last_ms = _last_demotion_ms(request.timing)
    present = len(rows) > 0
    admissible = all(row.flags <= admitted for row in rows)
    fresh = last_ms is None or all(row.recorded_ms > last_ms for row in rows)
    graded = (
        _graded(Criterion.EVIDENCE_PRESENT, ok=present),
        _graded(Criterion.EVIDENCE_ADMISSIBLE, ok=admissible),
        _graded(Criterion.EVIDENCE_AFTER_DEMOTION, ok=fresh),
    )
    if not present:
        return DeskReason.EVIDENCE_EMPTY, graded
    if not admissible:
        return DeskReason.EVIDENCE_INADMISSIBLE, graded
    if not fresh:
        return DeskReason.EVIDENCE_PRE_DEMOTION, graded
    return None, graded


def _criterion_row(row: CriterionRow) -> DeskRow:
    return DeskRow(
        name=row.criterion.value,
        required=True,
        floor_applied=False,
        observed=row.observed,
        bound=row.bound,
        outcome=row.outcome,
    )


def _floor_applied(evaluation: _Evaluation, criterion: GateCriterion) -> bool:
    """The evidence floor raised the bound of a sample-size row above the policy value (R8)."""
    if criterion not in _FLOORS:
        return False
    request = evaluation.request
    key = f"promo.gate.{request.gate.value}.{criterion.value}"
    value = evaluation.effective.values.get(key)
    return type(value) is Decimal and Decimal(request.min_n_floor) > value


def _gate_row(evaluation: _Evaluation, row: GateCriterionRow) -> DeskRow:
    return DeskRow(
        name=row.criterion.value,
        required=not row.waived,
        floor_applied=_floor_applied(evaluation, row.criterion),
        observed=row.observed,
        bound=row.bound,
        outcome=row.outcome,
    )


def _fact_row(fact: LabFact, *, value: bool | None) -> DeskRow:
    """E5: only ``True`` passes; observed 1, 0 or nothing against the bound 1."""
    observed = None if value is None else (_ONE if value else _ZERO)
    outcome = RowOutcome.PASSED if value is True else RowOutcome.FAILED
    return DeskRow(
        name=fact.value,
        required=True,
        floor_applied=False,
        observed=observed,
        bound=_ONE,
        outcome=outcome,
    )


def _lab_rows(request: EntryRequest) -> tuple[DeskRow, ...]:
    """Step 6 (E5): the Lab facts, required rows of ``lab_to_paper`` only."""
    if request.gate not in _LAB_FACT_GATES:
        return ()
    return tuple(_fact_row(fact, value=value) for fact, value in request.lab_facts.items())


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
        alloc_policy_in_force=evaluation.after.policy,
    )


# --- the evaluation -----------------------------------------------------------------------------


def evaluate_entry(request: EntryRequest) -> PromotionRecord:
    """One entry evaluation of one LAB or OBSERVE version (steps 1 to 10 of the module docstring).

    Refusals promote nothing: ``DeskError`` (``GATE_NOT_COVERED``, ``STAGE_MISMATCH``, ``INPUT``)
    and every kernel refusal, which propagates unchanged (``PromoGateError`` with
    ``SYS.POLICY_INCOMPLETE`` for a policy gap, ``promo_pin``'s ``ValueError`` and ``TypeError``,
    ``StageError``).
    """
    if type(request) is not EntryRequest:
        _refuse(DeskRefusal.INPUT, "request")
    target = _target(request.gate, request.stage)
    source = request.stage
    now_ns = request.timing.now_ns
    effective = effective_values(request.current_values, request.pins, now_ns)
    values = effective.values
    spaced = counts_toward_persistence(request.previous_counted_ns, now_ns, _eval_interval(values))
    counted = request.trigger is EvaluationTrigger.EVAL_INTERVAL and spaced
    approval = policy_from_values(values).require_user_approval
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
    before = ShareView(request.previous_alloc_policy, Placement(source))
    after = ShareView(alloc, Placement(target))
    evaluation = _Evaluation(request, source, target, effective, counted, approval, before, after)
    if graded.code is GateCode.DWELL_NOT_MET:
        held = _stay(
            evaluation, DeskVerdict.HOLD, DeskReason.DWELL_NOT_MET, graded.persistence_count
        )
        return _record(evaluation, held, (), ())
    rejected, evidence = _evidence(request)
    rows = (
        *(_criterion_row(row) for row in evidence),
        *(_gate_row(evaluation, row) for row in graded.rows),
        *_lab_rows(request),
    )
    decision = _decide(evaluation, graded, rejected, rows)
    return _record(evaluation, decision, rows, graded.waived)
