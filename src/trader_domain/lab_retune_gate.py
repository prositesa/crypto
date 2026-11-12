"""The LE12 re-tune admission gate (L0): one trial outcome per evaluated candidate and the ORDERED
proposals of one re-tune study.

Owner document: the learning plan (.cache/learning-design/PLAN.md), task LE12 "Lab bridge"
    (Objective and selection: param_stability >= 0.6, 2x cost stress, paired status quo with
    LCB > 0; DSR >= 0.95; PBO <= 0.20; "Every evaluated candidate is a trial in the ledger,
    failures included"; "ORDERED proposals (priority = plateau score)"; "A Lab result never
    activates anything by itself"), its variant numbering rule (the Lab plateau score, then id)
    and the key ``lab.slip.stress_multiple`` 2.0; the Phase 12 plan (.cache/p12-design/PLAN.md),
    section 4.5 (DSR_family >= 0.95 AND DSR_global >= 0.50; PBO never read alone and with at
    least 16 candidates; NO_EDGE when CASH is the in-sample best in at least 50% of the
    combinations), C8 (gate numbers are exact Decimal, never numpy) and BT13
    (``promo.lab.param_stability`` 0.6, ``.dsr_family`` 0.95, ``.dsr_global`` 0.50, ``.pbo_max``
    0.20).
Filled in: Phase 15 (AR-P-15), task LE12, the pure L0 admission part.

What this module is: a pure function over numbers that somebody else computed. Candidates are
opaque string ids with their exact before/after parameter values and their statistics, all
supplied as DATA (``Decimal`` or ``None``; ``None`` is the BT7 convention for "the statistic could
not be formed"). It imports nothing of the statistics kernel, the splitters or the learning
records, reads no clock, no file and no setting, and has no randomness.

What its output is: DATA only. A ``RetuneGateResult`` carries NO authority: it is not a
permission, a promotion, an activation or a configuration change, and nothing may treat an
``ADMITTED`` outcome or a proposal as one. Proposals are only the ordered input of the forward
ladder (LE10 stage S0), which pre-registers and tests each of them itself.

The rules (``policy`` is ``RetuneGatePolicy``; every comparison is exact Decimal):

* Study level (applies to every candidate, the status quo included): the PBO must exist, must have
  been estimated over at least ``min_pbo_candidates`` candidates, must be ``<= pbo_max`` and its
  status must be ``ESTIMATE``. A missing PBO, too few candidates or the status
  ``INSUFFICIENT_CANDIDATES`` is INSUFFICIENT for everybody; a PBO above the limit or the status
  ``NO_EDGE`` is REJECTED for everybody, whatever the probability: a failing or missing PBO admits
  nobody.
* ``StudyNumbers.pbo_status`` is the status of the PBO producer as DATA (``PboStatus`` mirrors its
  three values ESTIMATE / NO_EDGE / INSUFFICIENT_CANDIDATES one to one, with no default). A bridge
  copies the producer's ``probability``, ``status`` and ``candidate_count`` unchanged; it never
  drops ``NO_EDGE`` (its probability can be low while CASH dominates) and never maps it to a
  missing PBO.
* ``cost_multiple`` must equal ``stress_multiple`` (the numbers were computed at 2x costs); a
  missing or different multiple is INSUFFICIENT, never a failure and never assumed.
* ``param_stability >= param_stability_min``; ``dsr_family >= dsr_family_min`` and ``dsr_global >=
  dsr_global_min``; ``paired_lcb`` strictly ``> 0``.
* ``j`` and ``plateau_score`` must exist (the objective and the priority); they have no threshold
  here (plateau selection happens before this gate).
* Any missing number is INSUFFICIENT. No number is ever replaced by a default.
* The verdict is INSUFFICIENT when any reason is of the missing/not-comparable kind, else REJECTED
  when any threshold fails, else ADMITTED. All reasons found are reported, sorted by code.
* Every supplied candidate gets exactly one outcome, in the order supplied, failures included.
* Proposals are the ADMITTED candidates that are not the status quo, ordered by plateau score
  descending and then by candidate id ascending, ranked from 1, with their exact changes.

Decisions the plans leave open, taken here (each only tightens or is neutral):

* The status quo has no pair, so its ``paired_lcb`` is not read (neither missing nor failing);
  every other rule applies to it. It gets an outcome and never a proposal.
* A candidate that is not the status quo must change at least one parameter, each named once and
  with ``after != before``; the status quo must change none; at most one status quo per study.
  A violation is a ``ValueError`` (malformed input is refused, not judged).
* Non-finite Decimals (NaN, infinities) and non-Decimal numbers are refused with a ``ValueError``
  or ``TypeError`` at construction: they are not statistics.
* The cap of 4 changed parameters and 81 candidates is ``lab.retune`` configuration of the study
  builder and is not judged here.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

__all__ = [
    "RETUNE_GATE_POLICY",
    "CandidateNumbers",
    "GateReason",
    "ParamChange",
    "PboStatus",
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


class PboStatus(StrEnum):
    """The status the PBO producer reported for the study (DATA, mirrored one to one)."""

    ESTIMATE = "ESTIMATE"
    NO_EDGE = "NO_EDGE"
    INSUFFICIENT_CANDIDATES = "INSUFFICIENT_CANDIDATES"


class GateReason(StrEnum):
    """Why a trial was not admitted. ``MISSING_*``, ``COST_MULTIPLE_NOT_STRESS`` and
    ``PBO_TOO_FEW_CANDIDATES`` are of the INSUFFICIENT kind; the others are failed thresholds."""

    COST_MULTIPLE_NOT_STRESS = "COST_MULTIPLE_NOT_STRESS"
    DSR_FAMILY_BELOW_MIN = "DSR_FAMILY_BELOW_MIN"
    DSR_GLOBAL_BELOW_MIN = "DSR_GLOBAL_BELOW_MIN"
    MISSING_COST_MULTIPLE = "MISSING_COST_MULTIPLE"
    MISSING_DSR_FAMILY = "MISSING_DSR_FAMILY"
    MISSING_DSR_GLOBAL = "MISSING_DSR_GLOBAL"
    MISSING_J = "MISSING_J"
    MISSING_PAIRED_LCB = "MISSING_PAIRED_LCB"
    MISSING_PARAM_STABILITY = "MISSING_PARAM_STABILITY"
    MISSING_PBO = "MISSING_PBO"
    MISSING_PLATEAU_SCORE = "MISSING_PLATEAU_SCORE"
    PBO_NO_EDGE = "PBO_NO_EDGE"
    PAIRED_LCB_NOT_POSITIVE = "PAIRED_LCB_NOT_POSITIVE"
    PARAM_STABILITY_BELOW_MIN = "PARAM_STABILITY_BELOW_MIN"
    PBO_ABOVE_MAX = "PBO_ABOVE_MAX"
    PBO_TOO_FEW_CANDIDATES = "PBO_TOO_FEW_CANDIDATES"


_INSUFFICIENT_REASONS: Final = frozenset(
    {
        GateReason.COST_MULTIPLE_NOT_STRESS,
        GateReason.MISSING_COST_MULTIPLE,
        GateReason.MISSING_DSR_FAMILY,
        GateReason.MISSING_DSR_GLOBAL,
        GateReason.MISSING_J,
        GateReason.MISSING_PAIRED_LCB,
        GateReason.MISSING_PARAM_STABILITY,
        GateReason.MISSING_PBO,
        GateReason.MISSING_PLATEAU_SCORE,
        GateReason.PBO_TOO_FEW_CANDIDATES,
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


@dataclass(frozen=True, slots=True)
class RetuneGatePolicy:
    """The thresholds of the gate. Frozen DATA; the plan values are ``RETUNE_GATE_POLICY``."""

    param_stability_min: Decimal
    dsr_family_min: Decimal
    dsr_global_min: Decimal
    pbo_max: Decimal
    stress_multiple: Decimal
    min_pbo_candidates: int

    def __post_init__(self) -> None:
        for name in ("param_stability_min", "dsr_family_min", "dsr_global_min", "pbo_max"):
            value = _finite(name, getattr(self, name))
            if not _ZERO <= value <= _ONE:
                raise ValueError(f"{name} must lie in [0, 1]")
        if _finite("stress_multiple", self.stress_multiple) < _ONE:
            raise ValueError("stress_multiple must be at least 1")
        if _count("min_pbo_candidates", self.min_pbo_candidates) < 1:
            raise ValueError("min_pbo_candidates must be at least 1")


RETUNE_GATE_POLICY: Final = RetuneGatePolicy(
    param_stability_min=Decimal("0.6"),
    dsr_family_min=Decimal("0.95"),
    dsr_global_min=Decimal("0.50"),
    pbo_max=Decimal("0.20"),
    stress_multiple=Decimal("2.0"),
    min_pbo_candidates=16,
)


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
    """One evaluated candidate: its id, its changes and its statistics (``None`` = not formed)."""

    candidate_id: str
    is_status_quo: bool
    changes: tuple[ParamChange, ...]
    j: Decimal | None
    plateau_score: Decimal | None
    param_stability: Decimal | None
    paired_lcb: Decimal | None
    dsr_family: Decimal | None
    dsr_global: Decimal | None
    cost_multiple: Decimal | None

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
        for name in (
            "j",
            "plateau_score",
            "param_stability",
            "paired_lcb",
            "dsr_family",
            "dsr_global",
            "cost_multiple",
        ):
            _optional(name, getattr(self, name))


@dataclass(frozen=True, slots=True)
class StudyNumbers:
    """The study-level numbers: the PBO, its producer status and the number of candidates it was
    estimated over."""

    pbo: Decimal | None
    pbo_status: PboStatus
    candidate_count: int

    def __post_init__(self) -> None:
        _optional("pbo", self.pbo)
        if type(self.pbo_status) is not PboStatus:
            raise TypeError("pbo_status must be a PboStatus")
        _count("candidate_count", self.candidate_count)


@dataclass(frozen=True, slots=True)
class TrialOutcome:
    """The outcome of one trial, for the trial ledger. DATA only."""

    candidate_id: str
    is_status_quo: bool
    verdict: TrialVerdict
    reasons: tuple[GateReason, ...]


@dataclass(frozen=True, slots=True)
class RetuneProposal:
    """One admitted candidate in priority order (``rank`` from 1). DATA only: activates nothing."""

    rank: int
    candidate_id: str
    plateau_score: Decimal
    changes: tuple[ParamChange, ...]


@dataclass(frozen=True, slots=True)
class RetuneGateResult:
    """One outcome per supplied candidate (input order) and the ordered proposals. DATA only."""

    outcomes: tuple[TrialOutcome, ...]
    proposals: tuple[RetuneProposal, ...]


def _study_reasons(study: StudyNumbers, policy: RetuneGatePolicy) -> set[GateReason]:
    reasons: set[GateReason] = set()
    if study.pbo is None:
        reasons.add(GateReason.MISSING_PBO)
    if (
        study.candidate_count < policy.min_pbo_candidates
        or study.pbo_status is PboStatus.INSUFFICIENT_CANDIDATES
    ):
        reasons.add(GateReason.PBO_TOO_FEW_CANDIDATES)
    if study.pbo_status is PboStatus.NO_EDGE:
        reasons.add(GateReason.PBO_NO_EDGE)
    if study.pbo is not None and study.pbo > policy.pbo_max:
        reasons.add(GateReason.PBO_ABOVE_MAX)
    return reasons


def _below(
    value: Decimal | None, minimum: Decimal, missing: GateReason, below: GateReason
) -> set[GateReason]:
    if value is None:
        return {missing}
    return {below} if value < minimum else set()


def _candidate_reasons(candidate: CandidateNumbers, policy: RetuneGatePolicy) -> set[GateReason]:
    reasons: set[GateReason] = set()
    if candidate.j is None:
        reasons.add(GateReason.MISSING_J)
    if candidate.plateau_score is None:
        reasons.add(GateReason.MISSING_PLATEAU_SCORE)
    if candidate.cost_multiple is None:
        reasons.add(GateReason.MISSING_COST_MULTIPLE)
    elif candidate.cost_multiple != policy.stress_multiple:
        reasons.add(GateReason.COST_MULTIPLE_NOT_STRESS)
    reasons |= _below(
        candidate.param_stability,
        policy.param_stability_min,
        GateReason.MISSING_PARAM_STABILITY,
        GateReason.PARAM_STABILITY_BELOW_MIN,
    )
    reasons |= _below(
        candidate.dsr_family,
        policy.dsr_family_min,
        GateReason.MISSING_DSR_FAMILY,
        GateReason.DSR_FAMILY_BELOW_MIN,
    )
    reasons |= _below(
        candidate.dsr_global,
        policy.dsr_global_min,
        GateReason.MISSING_DSR_GLOBAL,
        GateReason.DSR_GLOBAL_BELOW_MIN,
    )
    if not candidate.is_status_quo:
        if candidate.paired_lcb is None:
            reasons.add(GateReason.MISSING_PAIRED_LCB)
        elif candidate.paired_lcb <= _ZERO:
            reasons.add(GateReason.PAIRED_LCB_NOT_POSITIVE)
    return reasons


def _verdict(reasons: set[GateReason]) -> TrialVerdict:
    if reasons & _INSUFFICIENT_REASONS:
        return TrialVerdict.INSUFFICIENT
    if reasons:
        return TrialVerdict.REJECTED
    return TrialVerdict.ADMITTED


def _priority(entry: tuple[Decimal, CandidateNumbers]) -> tuple[Decimal, str]:
    return (-entry[0], entry[1].candidate_id)


def evaluate_study(
    candidates: Sequence[CandidateNumbers],
    study: StudyNumbers,
    policy: RetuneGatePolicy,
) -> RetuneGateResult:
    """Judge every candidate of one re-tune study and order the admitted ones.

    Returns exactly one ``TrialOutcome`` per supplied candidate, in the order supplied (rejected
    and insufficient ones included), and the proposals: the ADMITTED candidates other than the
    status quo, by plateau score descending and then candidate id. Duplicate candidate ids and a
    second status quo are refused with ``ValueError``. The result is DATA only: it carries no
    authority and activates nothing.
    """
    if type(study) is not StudyNumbers:
        raise TypeError("study must be StudyNumbers")
    if type(policy) is not RetuneGatePolicy:
        raise TypeError("policy must be RetuneGatePolicy")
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

    shared = _study_reasons(study, policy)
    outcomes: list[TrialOutcome] = []
    admitted: list[tuple[Decimal, CandidateNumbers]] = []
    for row in rows:
        reasons = shared | _candidate_reasons(row, policy)
        verdict = _verdict(reasons)
        outcomes.append(
            TrialOutcome(
                candidate_id=row.candidate_id,
                is_status_quo=row.is_status_quo,
                verdict=verdict,
                reasons=tuple(sorted(reasons)),
            )
        )
        score = row.plateau_score
        if verdict is TrialVerdict.ADMITTED and not row.is_status_quo and score is not None:
            admitted.append((score, row))

    proposals: list[RetuneProposal] = []
    for rank, (score, row) in enumerate(sorted(admitted, key=_priority), start=1):
        proposals.append(
            RetuneProposal(
                rank=rank, candidate_id=row.candidate_id, plateau_score=score, changes=row.changes
            )
        )
    return RetuneGateResult(outcomes=tuple(outcomes), proposals=tuple(proposals))
