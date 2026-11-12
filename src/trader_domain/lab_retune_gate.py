"""The LE12 re-tune admission gate (L0): one trial outcome per evaluated candidate and the ORDERED
proposals of one re-tune study, judged on the LE12-only rules against explicit policy values.

Owner document: the learning plan (.cache/learning-design/PLAN.md), task LE12 "Lab bridge"
    (Objective and selection: plateau selection on the neighbour mean, 2x cost stress, paired
    status quo by stationary bootstrap with LCB > 0; PBO <= 0.20; "Every evaluated candidate is a
    trial in the ledger, failures included"; "ORDERED proposals (priority = plateau score)"; "A Lab
    result never activates anything by itself"); the Phase 12 plan (.cache/p12-design/PLAN.md),
    section 4.5 PBO (a CASH column is always included; NO_EDGE if CASH is the in-sample best in at
    least 50% of combinations; at least 16 candidates; never read alone), H-7 (LE12 uses the BT7
    and BT8 kernels) and BT13 (the ``promo.lab.*`` keys).
Filled in: Phase 15 (AR-P-15), task LE12, the pure L0 admission part.

What this module is NOT: it is not the BT13 LAB_to_PAPER evaluator. The LAB thresholds
(``param_stability``, ``dsr_family``, ``dsr_global``) are judged once, by that evaluator; their
result reaches this gate per candidate as DATA (``LabJudgement``: a verdict and opaque reason
codes) and is never judged again from numbers here. Besides the standard library, this module
imports only the inclusive stress-multiple bounds ``MIN_STRESS_MULTIPLE`` and
``MAX_STRESS_MULTIPLE`` of ``trader_domain.lab_retune_design``, the one owner of the domain of
``lab.slip.stress_multiple`` (no second copy is kept here). It imports nothing of the statistics
kernel, the splitters, the BT13 evaluator or the learning records, directly or through that
module, reads no clock, no file and no setting, holds no default policy value and has no
randomness.

What its output is: DATA only. A ``RetuneGateResult`` carries NO authority: it is not a
permission, a promotion, an activation or a configuration change, and nothing may treat an
``ADMITTED`` outcome or a proposal as one. Proposals are only the ordered input of the forward
ladder (LE10 stage S0), which pre-registers and tests each of them itself.

The policy (``RetuneGatePolicy``) arrives as an explicit typed argument whose fields may be
``None`` (a missing key). Any ``None`` field is the reason ``POLICY_INCOMPLETE``: every candidate
gets the outcome REJECTED with that single reason, no other rule is judged and nobody is admitted.
No value ever replaces a missing one.

The rules with a complete policy (every comparison is exact; no number is rounded):

* Study level (applies to every candidate, the status quo included):
  - the PBO must exist, must have been estimated over at least ``min_pbo_candidates`` candidates
    and must be ``<= pbo_max``; a missing PBO or too few candidates is INSUFFICIENT, a PBO above
    the limit is REJECTED;
  - the NO_EDGE finding of the PBO producer (CASH the in-sample best in at least 50% of the CSCV
    combinations) must be supplied: ``None`` is INSUFFICIENT, ``True`` is REJECTED;
  - the study ``cost_multiple`` (the cost multiple of the CSCV behind the PBO and NO_EDGE) must
    equal ``stress_multiple``: the PBO and NO_EDGE are read at the stressed costs only, like the
    ``stress.pbo`` metric of BT13 (Q10); a missing or different multiple is INSUFFICIENT.
  A failing or missing study input admits nobody.
* The candidate ``cost_multiple`` must equal ``stress_multiple`` (the numbers were computed at
  the stressed costs); a missing or different multiple is INSUFFICIENT, never a failure and
  never assumed.
* The LAB judgement must be supplied: ``None`` is INSUFFICIENT, ``INSUFFICIENT`` is INSUFFICIENT,
  ``FAIL`` is REJECTED, ``PASS`` adds nothing. Its reason codes are carried through verbatim.
* ``plateau_score`` must exist (it is the priority); it has no threshold here.
* ``paired_lcb`` must be strictly greater than ``paired_lcb_above`` (the plan value is 0); a
  missing LCB is INSUFFICIENT. It is not read for the status quo, which has no pair.
* The verdict is INSUFFICIENT when any reason is of the missing/not-comparable kind, else REJECTED
  when any rule fails, else ADMITTED. All reasons found are reported, sorted by code.
* Every supplied candidate gets exactly one outcome, in the order supplied, failures included.
* Proposals are the ADMITTED candidates that are not the status quo, ordered by plateau score
  descending and then by candidate id ascending, ranked from 1, with their exact changes.

The plateau score is the exact ``Fraction`` of ``lab_retune_grid.plateau_scores``: that module
ranks by the exact fractions and quantizes (``quantize_plateau_score``) only to write a record, so
the priority here compares the same exact values. A quantized ``Decimal`` would make two scores
that differ below 1E-12 tie and fall back to the id order; it is refused with ``TypeError``.

Decisions the plans leave open, taken here (each only tightens or is neutral):

* ``stress_multiple`` lies in [``MIN_STRESS_MULTIPLE``, ``MAX_STRESS_MULTIPLE``] = [2, 10], the
  bounds ``lab_retune_design`` declares for the same key: the floor 2 is the Phase 12
  ``CostPolicy.stress_multiple`` floor ``Field(ge=2)`` (mutation M12-25 is a stress multiple of 1).
  A value outside them is refused with ``ValueError``.
* ``paired_lcb_above`` must not be negative: a negative floor would admit a candidate whose paired
  LCB is not above zero, which loosens the plan rule "LCB > 0".
* A PBO is estimated over at least one candidate: a ``pbo`` with ``candidate_count`` below 1 is
  refused with ``ValueError`` (the Phase 12 ``PboEstimate.candidate_count`` is ``gt=0``). Without
  a PBO a count of 0 builds and is judged INSUFFICIENT.
* A ``PASS`` judgement carries no reason code; a ``FAIL`` or ``INSUFFICIENT`` judgement carries at
  least one, each a non-empty code without outer white space and named once. A judgement without
  that shape is refused with ``ValueError``.
* A candidate that is not the status quo must change at least one parameter, each named once and
  with ``after != before``; the status quo must change none; at most one status quo per study.
  A violation is a ``ValueError`` (malformed input is refused, not judged).
* Non-finite Decimals (NaN, infinities) and numbers of another type are refused with a
  ``ValueError`` or ``TypeError`` at construction: they are not statistics. A PBO outside
  [0, 1] is not a probability and is refused with ``ValueError`` at construction (BT13 judges
  ``stress.pbo`` in the unit domain and refuses a value outside it).
* The cap of 4 changed parameters and 81 candidates is ``lab.retune`` configuration of the study
  builder and is not judged here.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final

from trader_domain.lab_retune_design import MAX_STRESS_MULTIPLE, MIN_STRESS_MULTIPLE

__all__ = [
    "CandidateNumbers",
    "GateReason",
    "LabJudgement",
    "LabVerdict",
    "ParamChange",
    "RetuneGatePolicy",
    "RetuneGateResult",
    "RetuneProposal",
    "StudyNumbers",
    "TrialOutcome",
    "TrialVerdict",
    "evaluate_study",
]

_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)


class TrialVerdict(StrEnum):
    """The verdict of one trial. It is a label on DATA and grants nothing."""

    ADMITTED = "ADMITTED"
    REJECTED = "REJECTED"
    INSUFFICIENT = "INSUFFICIENT"


class LabVerdict(StrEnum):
    """The verdict of the BT13 LAB evaluator for one candidate, received as DATA."""

    PASS = "PASS"  # noqa: S105  a verdict word, not a credential
    FAIL = "FAIL"
    INSUFFICIENT = "INSUFFICIENT"


class GateReason(StrEnum):
    """Why a trial was not admitted. The ``MISSING_*``, ``COST_MULTIPLE_NOT_STRESS``,
    ``STUDY_COST_MULTIPLE_NOT_STRESS``, ``LAB_INSUFFICIENT`` and ``PBO_TOO_FEW_CANDIDATES``
    reasons are of the INSUFFICIENT kind; the others are failed rules."""

    COST_MULTIPLE_NOT_STRESS = "COST_MULTIPLE_NOT_STRESS"
    LAB_FAILED = "LAB_FAILED"
    LAB_INSUFFICIENT = "LAB_INSUFFICIENT"
    MISSING_COST_MULTIPLE = "MISSING_COST_MULTIPLE"
    MISSING_LAB_JUDGEMENT = "MISSING_LAB_JUDGEMENT"
    MISSING_NO_EDGE = "MISSING_NO_EDGE"
    MISSING_PAIRED_LCB = "MISSING_PAIRED_LCB"
    MISSING_PBO = "MISSING_PBO"
    MISSING_PLATEAU_SCORE = "MISSING_PLATEAU_SCORE"
    MISSING_STUDY_COST_MULTIPLE = "MISSING_STUDY_COST_MULTIPLE"
    NO_EDGE = "NO_EDGE"
    PAIRED_LCB_NOT_ABOVE = "PAIRED_LCB_NOT_ABOVE"
    PBO_ABOVE_MAX = "PBO_ABOVE_MAX"
    PBO_TOO_FEW_CANDIDATES = "PBO_TOO_FEW_CANDIDATES"
    POLICY_INCOMPLETE = "POLICY_INCOMPLETE"
    STUDY_COST_MULTIPLE_NOT_STRESS = "STUDY_COST_MULTIPLE_NOT_STRESS"


_INSUFFICIENT_REASONS: Final = frozenset(
    {
        GateReason.COST_MULTIPLE_NOT_STRESS,
        GateReason.LAB_INSUFFICIENT,
        GateReason.MISSING_COST_MULTIPLE,
        GateReason.MISSING_LAB_JUDGEMENT,
        GateReason.MISSING_NO_EDGE,
        GateReason.MISSING_PAIRED_LCB,
        GateReason.MISSING_PBO,
        GateReason.MISSING_PLATEAU_SCORE,
        GateReason.MISSING_STUDY_COST_MULTIPLE,
        GateReason.PBO_TOO_FEW_CANDIDATES,
        GateReason.STUDY_COST_MULTIPLE_NOT_STRESS,
    }
)


def _finite(name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise TypeError(f"{name} must be a Decimal")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    return value


def _optional(name: str, value: object) -> None:
    if value is not None:
        _finite(name, value)


def _text(name: str, value: object) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be a str")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty string without outer white space")
    return value


def _count(name: str, value: object) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an int")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _in_stress_bounds(value: object) -> bool:
    """True when ``value`` is a finite Decimal inside the ``lab_retune_design`` stress bounds."""
    return MIN_STRESS_MULTIPLE <= _finite("stress_multiple", value) <= MAX_STRESS_MULTIPLE


@dataclass(frozen=True, slots=True)
class RetuneGatePolicy:
    """The policy values of the gate, each explicit; ``None`` states a missing key, no default.

    ``stress_multiple`` is ``lab.slip.stress_multiple`` (inside the ``lab_retune_design`` bounds),
    ``pbo_max`` is ``promo.lab.pbo_max``, ``min_pbo_candidates`` is the PBO candidate floor and
    ``paired_lcb_above`` the value the paired status-quo LCB must strictly exceed.
    """

    stress_multiple: Decimal | None
    min_pbo_candidates: int | None
    pbo_max: Decimal | None
    paired_lcb_above: Decimal | None

    def __post_init__(self) -> None:
        if self.stress_multiple is not None and not _in_stress_bounds(self.stress_multiple):
            raise ValueError(
                f"stress_multiple must lie in [{MIN_STRESS_MULTIPLE}, {MAX_STRESS_MULTIPLE}]"
            )
        if (
            self.min_pbo_candidates is not None
            and _count("min_pbo_candidates", self.min_pbo_candidates) < 1
        ):
            raise ValueError("min_pbo_candidates must be at least 1")
        if self.pbo_max is not None and not _ZERO <= _finite("pbo_max", self.pbo_max) <= _ONE:
            raise ValueError("pbo_max must lie in [0, 1]")
        if (
            self.paired_lcb_above is not None
            and _finite("paired_lcb_above", self.paired_lcb_above) < _ZERO
        ):
            raise ValueError("paired_lcb_above must not be negative")


@dataclass(frozen=True, slots=True)
class LabJudgement:
    """The BT13 LAB judgement of one candidate (param_stability, DSR family/global), as DATA.

    From a BT13 ``LabGateResult`` (a reference only): its verdict by name, with
    ``INSUFFICIENT_DATA`` -> ``INSUFFICIENT``; its reason codes as plain ``str`` values in their
    order (an enum member is not a ``str`` here and is refused). BT13 gives PASS exactly when it
    has no finding, so the reason shape below is the shape of its result.
    """

    verdict: LabVerdict
    reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.verdict) is not LabVerdict:
            raise TypeError("verdict must be a LabVerdict")
        if type(self.reasons) is not tuple:
            raise TypeError("reasons must be a tuple")
        for code in self.reasons:
            _text("a LAB reason code", code)
        if len(set(self.reasons)) != len(self.reasons):
            raise ValueError("a LAB reason code is named more than once")
        if (self.verdict is LabVerdict.PASS) == bool(self.reasons):
            raise ValueError("a PASS carries no reason code and any other verdict carries one")


@dataclass(frozen=True, slots=True)
class ParamChange:
    """One parameter of a candidate: its name and its exact value before and after."""

    name: str
    before: Decimal
    after: Decimal

    def __post_init__(self) -> None:
        _text("name", self.name)
        _finite("before", self.before)
        _finite("after", self.after)
        if self.before == self.after:
            raise ValueError("a change must change the value")


@dataclass(frozen=True, slots=True)
class CandidateNumbers:
    """One evaluated candidate: its id, its changes, its inputs (``None`` = not formed)."""

    candidate_id: str
    is_status_quo: bool
    changes: tuple[ParamChange, ...]
    plateau_score: Fraction | None
    paired_lcb: Decimal | None
    cost_multiple: Decimal | None
    lab: LabJudgement | None

    def __post_init__(self) -> None:
        _text("candidate_id", self.candidate_id)
        if type(self.is_status_quo) is not bool:
            raise TypeError("is_status_quo must be a bool")
        if type(self.changes) is not tuple:
            raise TypeError("changes must be a tuple")
        for change in self.changes:
            if type(change) is not ParamChange:
                raise TypeError("changes must hold ParamChange values")
        names = [change.name for change in self.changes]
        if len(set(names)) != len(names):
            raise ValueError("a parameter is changed more than once")
        if self.is_status_quo and self.changes:
            raise ValueError("the status quo changes nothing")
        if not self.is_status_quo and not self.changes:
            raise ValueError("a candidate that is not the status quo must change a parameter")
        if self.plateau_score is not None and type(self.plateau_score) is not Fraction:
            raise TypeError("plateau_score must be the exact Fraction of plateau_scores")
        _optional("paired_lcb", self.paired_lcb)
        _optional("cost_multiple", self.cost_multiple)
        if self.lab is not None and type(self.lab) is not LabJudgement:
            raise TypeError("lab must be a LabJudgement")


@dataclass(frozen=True, slots=True)
class StudyNumbers:
    """The study-level inputs: the PBO, its candidate count, the NO_EDGE finding and the cost
    multiple of the CSCV they were computed at.

    How a Phase 12 ``PboEstimate`` (``trader_domain.lab_stats.pbo_cscv``) fills these fields, a
    reference only (this module imports neither):

    * ``probability`` -> ``pbo``.
    * ``candidate_count`` -> ``candidate_count``: the supplied candidates without the CASH column
      (``pbo_cscv`` adds CASH itself and counts only the supplied rows). It is declared ``gt=0``
      there, so a ``pbo`` with a count below 1 is refused here.
    * ``status`` ``NO_EDGE`` -> ``no_edge`` True; ``ESTIMATE`` -> False. ``pbo_cscv`` sets NO_EDGE
      after INSUFFICIENT_CANDIDATES, so NO_EDGE takes precedence and ``INSUFFICIENT_CANDIDATES``
      means CASH did not dominate: it maps to False as well, and the shortfall is judged here
      from ``candidate_count`` against ``min_pbo_candidates``. The producer's
      ``minimum_candidates`` is not carried, so the caller supplies the same floor
      (``lab.pbo.min_candidates``) to both.
    * ``cost_multiple`` is the cost multiple of the block scores the CSCV ran on; the estimate
      does not carry it. ``cash_selection_share`` is not read (``status`` carries its finding).
    """

    pbo: Decimal | None
    candidate_count: int
    no_edge: bool | None
    cost_multiple: Decimal | None

    def __post_init__(self) -> None:
        if self.pbo is not None and not _ZERO <= _finite("pbo", self.pbo) <= _ONE:
            raise ValueError("pbo must lie in [0, 1]")
        _count("candidate_count", self.candidate_count)
        if self.pbo is not None and self.candidate_count < 1:
            raise ValueError("a PBO is estimated over at least one candidate")
        if self.no_edge is not None and type(self.no_edge) is not bool:
            raise TypeError("no_edge must be a bool or None")
        _optional("cost_multiple", self.cost_multiple)


@dataclass(frozen=True, slots=True)
class TrialOutcome:
    """The outcome of one trial, for the trial ledger, with the LAB codes verbatim. DATA only."""

    candidate_id: str
    is_status_quo: bool
    verdict: TrialVerdict
    reasons: tuple[GateReason, ...]
    lab_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RetuneProposal:
    """One admitted candidate in priority order (``rank`` from 1). DATA only: activates nothing."""

    rank: int
    candidate_id: str
    plateau_score: Fraction
    changes: tuple[ParamChange, ...]


@dataclass(frozen=True, slots=True)
class RetuneGateResult:
    """One outcome per supplied candidate (input order) and the ordered proposals. DATA only."""

    outcomes: tuple[TrialOutcome, ...]
    proposals: tuple[RetuneProposal, ...]


def _study_reasons(
    study: StudyNumbers, pbo_max: Decimal, min_pbo_candidates: int, stress_multiple: Decimal
) -> set[GateReason]:
    reasons: set[GateReason] = set()
    if study.pbo is None:
        reasons.add(GateReason.MISSING_PBO)
    elif study.pbo > pbo_max:
        reasons.add(GateReason.PBO_ABOVE_MAX)
    if study.candidate_count < min_pbo_candidates:
        reasons.add(GateReason.PBO_TOO_FEW_CANDIDATES)
    if study.no_edge is None:
        reasons.add(GateReason.MISSING_NO_EDGE)
    elif study.no_edge:
        reasons.add(GateReason.NO_EDGE)
    if study.cost_multiple is None:
        reasons.add(GateReason.MISSING_STUDY_COST_MULTIPLE)
    elif study.cost_multiple != stress_multiple:
        reasons.add(GateReason.STUDY_COST_MULTIPLE_NOT_STRESS)
    return reasons


def _lab_reasons(lab: LabJudgement | None) -> set[GateReason]:
    if lab is None:
        return {GateReason.MISSING_LAB_JUDGEMENT}
    if lab.verdict is LabVerdict.FAIL:
        return {GateReason.LAB_FAILED}
    if lab.verdict is LabVerdict.INSUFFICIENT:
        return {GateReason.LAB_INSUFFICIENT}
    return set()


def _candidate_reasons(
    candidate: CandidateNumbers, stress_multiple: Decimal, paired_lcb_above: Decimal
) -> set[GateReason]:
    reasons = _lab_reasons(candidate.lab)
    if candidate.plateau_score is None:
        reasons.add(GateReason.MISSING_PLATEAU_SCORE)
    if candidate.cost_multiple is None:
        reasons.add(GateReason.MISSING_COST_MULTIPLE)
    elif candidate.cost_multiple != stress_multiple:
        reasons.add(GateReason.COST_MULTIPLE_NOT_STRESS)
    if not candidate.is_status_quo:
        if candidate.paired_lcb is None:
            reasons.add(GateReason.MISSING_PAIRED_LCB)
        elif candidate.paired_lcb <= paired_lcb_above:
            reasons.add(GateReason.PAIRED_LCB_NOT_ABOVE)
    return reasons


def _verdict(reasons: set[GateReason]) -> TrialVerdict:
    if reasons & _INSUFFICIENT_REASONS:
        return TrialVerdict.INSUFFICIENT
    if reasons:
        return TrialVerdict.REJECTED
    return TrialVerdict.ADMITTED


def _priority(entry: tuple[Fraction, CandidateNumbers]) -> tuple[Fraction, str]:
    return (-entry[0], entry[1].candidate_id)


def _checked_rows(candidates: Sequence[CandidateNumbers]) -> tuple[CandidateNumbers, ...]:
    rows = tuple(candidates)
    seen: set[str] = set()
    status_quo = 0
    for row in rows:
        if type(row) is not CandidateNumbers:
            raise TypeError("candidates must hold CandidateNumbers values")
        if row.candidate_id in seen:
            raise ValueError(f"duplicate candidate id: {row.candidate_id}")
        seen.add(row.candidate_id)
        status_quo += row.is_status_quo
    if status_quo > 1:
        raise ValueError("more than one status quo")
    return rows


def _judge(row: CandidateNumbers, study: StudyNumbers, policy: RetuneGatePolicy) -> set[GateReason]:
    if (
        policy.stress_multiple is None
        or policy.min_pbo_candidates is None
        or policy.pbo_max is None
        or policy.paired_lcb_above is None
    ):
        return {GateReason.POLICY_INCOMPLETE}
    study_reasons = _study_reasons(
        study, policy.pbo_max, policy.min_pbo_candidates, policy.stress_multiple
    )
    return study_reasons | _candidate_reasons(row, policy.stress_multiple, policy.paired_lcb_above)


def evaluate_study(
    candidates: Sequence[CandidateNumbers],
    study: StudyNumbers,
    policy: RetuneGatePolicy,
) -> RetuneGateResult:
    """Judge every candidate of one re-tune study and order the admitted ones.

    Returns exactly one ``TrialOutcome`` per supplied candidate, in the order supplied (rejected
    and insufficient ones included), and the proposals: the ADMITTED candidates other than the
    status quo, by plateau score descending and then candidate id. An incomplete policy gives
    every candidate REJECTED with ``POLICY_INCOMPLETE`` alone. Duplicate candidate ids and a
    second status quo are refused with ``ValueError``. The result is DATA only: it carries no
    authority and activates nothing.
    """
    if type(study) is not StudyNumbers:
        raise TypeError("study must be StudyNumbers")
    if type(policy) is not RetuneGatePolicy:
        raise TypeError("policy must be RetuneGatePolicy")
    rows = _checked_rows(candidates)

    outcomes: list[TrialOutcome] = []
    admitted: list[tuple[Fraction, CandidateNumbers]] = []
    for row in rows:
        reasons = _judge(row, study, policy)
        verdict = _verdict(reasons)
        outcomes.append(
            TrialOutcome(
                candidate_id=row.candidate_id,
                is_status_quo=row.is_status_quo,
                verdict=verdict,
                reasons=tuple(sorted(reasons)),
                lab_reasons=() if row.lab is None else row.lab.reasons,
            )
        )
        score = row.plateau_score
        if verdict is TrialVerdict.ADMITTED and not row.is_status_quo and score is not None:
            admitted.append((score, row))

    proposals = tuple(
        RetuneProposal(
            rank=rank, candidate_id=row.candidate_id, plateau_score=score, changes=row.changes
        )
        for rank, (score, row) in enumerate(sorted(admitted, key=_priority), start=1)
    )
    return RetuneGateResult(outcomes=tuple(outcomes), proposals=proposals)
