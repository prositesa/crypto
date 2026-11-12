"""The LE12 study reduction: evaluations to gate inputs to one bound study result (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge" (PLAN.md:1384-1399):
    "J = the 10th percentile of path mean R_net", "plateau selection on the neighbour mean",
    "Every evaluated candidate is a trial in the ledger, failures included", "Output: ORDERED
    proposals (priority = plateau score) for LE10" and "A Lab result never activates anything by
    itself"; PLAN.md:366 (the ``trader_lab`` process writes hashed result files only); the Phase
    12 plan (.cache/p12-design/PLAN.md:179-189 and :582), C7, C8 and H-7 (every number that
    decides a gate is computed by an exact L0 kernel); .cache/ROADMAP.md:450 (LE-12).
Filled in: Phase 15 (LE12), the study reduction slice.

"Given the pre-registered plan of one re-tune, its grid, one evaluation per planned candidate and
the study numbers, what does the gate say, and which bound record holds that answer?" This module
composes the existing plan (``lab_retune_plan``), grid (``lab_retune_grid``) and gate
(``lab_retune_gate``) end to end. It adds no rule to the gate and computes no statistic:

* ``candidate_changes`` gives, for every candidate of a grid in grid order, the parameters whose
  value differs from the status quo, sorted by name, as ``ParamChange`` (``before`` the status quo
  value, ``after`` the candidate value). The status quo maps to ``()``.
* ``CandidateEvaluation`` is the evaluation of one candidate, as DATA: ``j``, the BT7 objective J
  (the 10th percentile of the CPCV path mean R_net at the stressed costs, produced upstream and
  never computed here), the paired status-quo LCB, the cost multiple its numbers were computed at
  and the BT13 LAB judgement; each may be ``None`` (not formed). ``EvaluationFailure`` is a
  candidate whose evaluation failed, with a code. A failure stays a trial: it reaches the gate with
  every number ``None``, so its verdict is INSUFFICIENT, and its missing J leaves unscored every
  plateau score whose neighbourhood holds it.
* ``reduce_study`` checks, in this order: the exact types; that the grid is the plan's (its ids in
  grid order are the plan's candidate ids, its status quo is the plan's, and it is exactly the
  grid ``retune_grid`` forms from its own axes within the design's bounds: decision 8); that the
  policy's stress multiple, when given, is the design's; that the PBO was not estimated over more
  candidates than the study has trials; and the full roster (``require_full_roster``, whose
  ``RetuneRosterError`` passes through unchanged). It then forms the J of every candidate (``None``
  for a failure), the plateau scores (``plateau_scores``), one ``CandidateNumbers`` per candidate
  in PLAN order with its changes, and the gate's answer (``evaluate_study``).
* ``RetuneStudyResult`` is the bound record: the study id and lineage of the plan, the gate inputs
  (``candidates``, ``study``, ``policy``), the J of every candidate (``objectives``), the failures
  and the gate's answer (``outcomes``, ``proposals``).

``result_id`` is ``content_id("rtr_", payload)`` (GLOSSARY 2.13). The payload (``to_payload``) is
an object whose keys are exactly the field names of the record, and every record inside it is an
object whose keys are exactly that record's field names: ``CandidateNumbers``, ``ParamChange``,
``LabJudgement``, ``EvaluationFailure``, ``StudyNumbers``, ``RetuneGatePolicy``,
``TrialOutcome`` and ``RetuneProposal``. A plateau score is written only through
``quantize_plateau_score`` (1E-12, half even); the exact ``Fraction`` is never written raw
(canonical JSON has no form for it). Enums are written as their values. A tuple is an array.

What its output is: DATA only. A ``RetuneStudyResult`` carries NO authority: it is not a
permission, a promotion, an activation or a configuration change. Its proposals are only the
ordered input of the forward ladder (LE10 stage S0), which tests each of them itself.

Decisions the plans leave open, taken here (each only tightens or is neutral):

1. The record binds the J of every candidate. The gate inputs carry the plateau scores, which
   are derived values and are written at 1E-12; two evaluations whose J differ below that, or
   whose J only feed scores that a failed neighbour leaves unscored, would otherwise give one
   result id. So ``objectives`` holds each J (``None`` for a failure), aligned with
   ``candidates``.
2. The candidates, the objectives and the failures follow the PLAN order whatever order the
   evaluations came in, so neither the result nor its id depends on that order.
3. A policy stress multiple that is not the design's is refused, never judged: the evaluations
   were computed at the design's stress. ``None`` (a missing key) is not refused here: the gate
   answers POLICY_INCOMPLETE for every candidate.
4. A PBO estimated over more candidates than the study has trials is refused: the PBO's
   candidates are trials of this study.
5. A failure code is 1 to ``FAILURE_CODE_MAX`` (64) characters without outer white space.
6. The records take keyword arguments only, so two numbers of one evaluation cannot be swapped by
   position.
7. The result checks itself on construction, so a record built by hand obeys the same rules: the
   study id has the ``rts_`` prefix; the candidates, objectives and failures are tuples; one
   objective per candidate; the failures are candidates of the record, each once and in candidate
   order, and a failed candidate carries no number at all; the outcomes and proposals are the
   gate's answer to the recorded inputs; and the payload has a canonical form (a number outside
   the canonical JSON bounds is refused when the record is built, never at a later read of its id).
8. The grid is authenticated by its own producer. Equal ids in equal order and an equal status
   quo do not prove the rest of a grid (AGENTS.md lesson 31): ``RetuneGrid`` and
   ``RetuneCandidate`` check nothing on construction, and the reduction reads the params
   (``candidate_changes``) and the offsets (``plateau_scores``), which a hand-built grid could
   change under the plan's ids. So after the id and status quo comparisons the grid step builds
   the grid again with ``retune_grid`` from the grid's own axes, under the bounds of the plan's
   design (``RetuneGridPolicy(max_params=design.max_grid_params,
   max_candidates=design.max_candidates)``), and refuses a grid that is not equal to that
   rebuild. A ``RetuneGridError`` of the rebuild (axes that form no grid within those bounds) is
   reported as a ``RetuneStudyError`` naming it, chained to it. The id and status quo comparisons
   stay first, so a genuine grid of another study keeps its own refusal. The axes are not bound
   by the plan: axes that form the same candidates form the same trials.

No I/O, no clock read, no float, no randomness.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import content_id
from trader_domain.lab_retune_gate import (
    CandidateNumbers,
    LabJudgement,
    ParamChange,
    RetuneGatePolicy,
    RetuneProposal,
    StudyNumbers,
    TrialOutcome,
    evaluate_study,
)
from trader_domain.lab_retune_grid import (
    RetuneCandidate,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    plateau_scores,
    quantize_plateau_score,
    retune_grid,
)
from trader_domain.lab_retune_plan import STUDY_ID_PREFIX, RetuneStudyPlan, require_full_roster

RESULT_ID_PREFIX: Final = "rtr_"
"""Engineering name, no document id: the prefix of a re-tune study result id."""

FAILURE_CODE_MAX: Final = 64
"""Engineering bound, no document id: the most characters of one evaluation failure code."""


class RetuneStudyError(ValueError):
    """A study reduction, a record of one, or a value of one, that this module refuses."""


def _require_id(value: object) -> str:
    if type(value) is not str:
        raise TypeError(f"candidate_id must be a str, not {type(value).__name__}")
    return value


def _optional_number(name: str, value: object) -> None:
    """Refuse ``value`` unless it is ``None`` or exactly a finite ``Decimal``."""
    if value is None:
        return
    if type(value) is not Decimal:
        raise TypeError(f"{name} must be a Decimal or None, not {type(value).__name__}")
    if not value.is_finite():
        raise RetuneStudyError(f"{name} must be finite")


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateEvaluation:
    """The evaluation of one candidate, as DATA (``None``: not formed). See the module docstring."""

    candidate_id: str
    j: Decimal | None
    paired_lcb: Decimal | None
    cost_multiple: Decimal | None
    lab: LabJudgement | None

    def __post_init__(self) -> None:
        _require_id(self.candidate_id)
        _optional_number("j", self.j)
        _optional_number("paired_lcb", self.paired_lcb)
        _optional_number("cost_multiple", self.cost_multiple)
        if self.lab is not None and type(self.lab) is not LabJudgement:
            raise TypeError(f"lab must be a LabJudgement or None, not {type(self.lab).__name__}")


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationFailure:
    """A candidate whose evaluation failed, and why: a trial all the same, with no number."""

    candidate_id: str
    code: str

    def __post_init__(self) -> None:
        _require_id(self.candidate_id)
        if type(self.code) is not str:
            raise TypeError(f"code must be a str, not {type(self.code).__name__}")
        if not self.code or self.code != self.code.strip():
            raise RetuneStudyError("a failure code must be non-empty without outer white space")
        if len(self.code) > FAILURE_CODE_MAX:
            raise RetuneStudyError(f"a failure code has at most {FAILURE_CODE_MAX} characters")


type Evaluation = CandidateEvaluation | EvaluationFailure


def _param_name(param: tuple[str, Decimal]) -> str:
    return param[0]


def _param_names(candidate: RetuneCandidate) -> tuple[str, ...]:
    return tuple(name for name, _ in candidate.params)


def candidate_changes(grid: RetuneGrid) -> Mapping[str, tuple[ParamChange, ...]]:
    """For every candidate id of ``grid`` (grid order), its changes from the status quo.

    Raises:
        TypeError: ``grid`` is not exactly a ``RetuneGrid``.
        RetuneGridError: the grid does not hold exactly one status quo.
        RetuneStudyError: a candidate does not have the status quo's parameters, or two
            candidates have the same id.
    """
    if type(grid) is not RetuneGrid:
        raise TypeError("grid must be a RetuneGrid")
    status_quo = grid.status_quo
    names = _param_names(status_quo)
    before = dict(status_quo.params)
    changes: dict[str, tuple[ParamChange, ...]] = {}
    for candidate in grid.candidates:
        if _param_names(candidate) != names:
            raise RetuneStudyError(
                f"a candidate does not have the status quo's parameters: "
                f"{candidate.candidate_id[:40]!r}"
            )
        if candidate.candidate_id in changes:
            raise RetuneStudyError("two candidates have the same id")
        changes[candidate.candidate_id] = tuple(
            ParamChange(name=name, before=before[name], after=after)
            for name, after in sorted(candidate.params, key=_param_name)
            if after != before[name]
        )
    return MappingProxyType(changes)


def _check_ids(study_id: object, lineage_id: object) -> None:
    if type(study_id) is not str:
        raise TypeError(f"study_id must be a str, not {type(study_id).__name__}")
    if not study_id.startswith(STUDY_ID_PREFIX):
        raise RetuneStudyError("study_id must be a re-tune study id")
    if type(lineage_id) is not str:
        raise TypeError(f"lineage_id must be a str, not {type(lineage_id).__name__}")


def _require_tuple(name: str, value: object) -> tuple[object, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be a tuple, not {type(value).__name__}")
    return value


def _check_trials(candidates: object, objectives: object, failures: object) -> None:
    """One objective per candidate; the failures are candidates, once each, in candidate order,
    and a failed candidate carries no number."""
    rows = _require_tuple("candidates", candidates)
    numbers = _require_tuple("objectives", objectives)
    failed = _require_tuple("failures", failures)
    if len(numbers) != len(rows):
        raise RetuneStudyError("the objectives are not aligned with the candidates")
    for objective in numbers:
        _optional_number("an objective", objective)
    failed_ids: list[str] = []
    for failure in failed:
        if type(failure) is not EvaluationFailure:
            raise TypeError(
                f"failures must hold EvaluationFailure values, not {type(failure).__name__}"
            )
        failed_ids.append(failure.candidate_id)
    # The numbers of each failed candidate, in candidate order (a row that is not exactly
    # ``CandidateNumbers`` is refused by the gate right after this check).
    carried = {
        row.candidate_id: (objective, row.plateau_score, row.paired_lcb, row.cost_multiple, row.lab)
        for row, objective in zip(rows, numbers, strict=True)
        if type(row) is CandidateNumbers and row.candidate_id in failed_ids
    }
    if failed_ids != list(carried):
        raise RetuneStudyError(
            "the failures are not candidates of the result, once each, in candidate order"
        )
    for candidate_id, values in carried.items():
        if any(value is not None for value in values):
            raise RetuneStudyError(f"the failed candidate {candidate_id[:40]!r} carries a number")


def _score_payload(score: Fraction | None) -> Decimal | None:
    """A plateau score as it is written: quantized at 1E-12, never the raw ``Fraction``."""
    return None if score is None else quantize_plateau_score(score)


def _change_payload(change: ParamChange) -> dict[str, object]:
    return {"after": change.after, "before": change.before, "name": change.name}


def _changes_payload(changes: tuple[ParamChange, ...]) -> list[object]:
    return [_change_payload(change) for change in changes]


def _lab_payload(lab: LabJudgement | None) -> dict[str, object] | None:
    if lab is None:
        return None
    return {"reasons": list(lab.reasons), "verdict": lab.verdict.value}


def _candidate_payload(row: CandidateNumbers) -> dict[str, object]:
    return {
        "candidate_id": row.candidate_id,
        "changes": _changes_payload(row.changes),
        "cost_multiple": row.cost_multiple,
        "is_status_quo": row.is_status_quo,
        "lab": _lab_payload(row.lab),
        "paired_lcb": row.paired_lcb,
        "plateau_score": _score_payload(row.plateau_score),
    }


def _outcome_payload(outcome: TrialOutcome) -> dict[str, object]:
    return {
        "candidate_id": outcome.candidate_id,
        "is_status_quo": outcome.is_status_quo,
        "lab_reasons": list(outcome.lab_reasons),
        "reasons": [reason.value for reason in outcome.reasons],
        "verdict": outcome.verdict.value,
    }


def _proposal_payload(proposal: RetuneProposal) -> dict[str, object]:
    return {
        "candidate_id": proposal.candidate_id,
        "changes": _changes_payload(proposal.changes),
        "plateau_score": _score_payload(proposal.plateau_score),
        "rank": proposal.rank,
    }


def _fields_payload(record: StudyNumbers | RetuneGatePolicy) -> dict[str, object]:
    """Every field of a study or policy record by name (a field added there enters the id)."""
    return {field.name: getattr(record, field.name) for field in fields(record)}


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneStudyResult:
    """The bound result of one re-tune study. DATA only. See the module docstring."""

    study_id: str
    lineage_id: str
    candidates: tuple[CandidateNumbers, ...]
    objectives: tuple[Decimal | None, ...]
    failures: tuple[EvaluationFailure, ...]
    study: StudyNumbers
    policy: RetuneGatePolicy
    outcomes: tuple[TrialOutcome, ...]
    proposals: tuple[RetuneProposal, ...]

    def __post_init__(self) -> None:
        _check_ids(self.study_id, self.lineage_id)
        _check_trials(self.candidates, self.objectives, self.failures)
        answer = evaluate_study(self.candidates, self.study, self.policy)
        if (self.outcomes, self.proposals) != (answer.outcomes, answer.proposals):
            raise RetuneStudyError(
                "the outcomes and proposals are not the gate's answer to the recorded inputs"
            )
        content_id(RESULT_ID_PREFIX, self.to_payload())

    @property
    def result_id(self) -> str:
        """``content_id("rtr_", ...)`` over the payload of every field (the module docstring)."""
        return content_id(RESULT_ID_PREFIX, self.to_payload())

    def to_payload(self) -> dict[str, object]:
        """The canonical-JSON-ready object of every field (the module docstring)."""
        return {
            "candidates": [_candidate_payload(row) for row in self.candidates],
            "failures": [
                {"candidate_id": failure.candidate_id, "code": failure.code}
                for failure in self.failures
            ],
            "lineage_id": self.lineage_id,
            "objectives": list(self.objectives),
            "outcomes": [_outcome_payload(outcome) for outcome in self.outcomes],
            "policy": _fields_payload(self.policy),
            "proposals": [_proposal_payload(proposal) for proposal in self.proposals],
            "study": _fields_payload(self.study),
            "study_id": self.study_id,
        }


def _checked_rows(
    plan: object, grid: object, evaluations: Iterable[Evaluation], study: object, policy: object
) -> tuple[Evaluation, ...]:
    """The evaluations as a tuple, when every argument is exactly its type."""
    if type(plan) is not RetuneStudyPlan:
        raise TypeError("plan must be a RetuneStudyPlan")
    if type(grid) is not RetuneGrid:
        raise TypeError("grid must be a RetuneGrid")
    rows = tuple(evaluations)
    for row in rows:
        if type(row) is not CandidateEvaluation and type(row) is not EvaluationFailure:
            raise TypeError(
                "an evaluation must be a CandidateEvaluation or an EvaluationFailure, "
                f"not {type(row).__name__}"
            )
    if type(study) is not StudyNumbers:
        raise TypeError(f"study must be StudyNumbers, not {type(study).__name__}")
    if type(policy) is not RetuneGatePolicy:
        raise TypeError(f"policy must be a RetuneGatePolicy, not {type(policy).__name__}")
    return rows


def _check_grid(plan: RetuneStudyPlan, grid: RetuneGrid) -> None:
    """The plan's roster in grid order, the plan's status quo, and then exactly the grid
    ``retune_grid`` forms from the grid's own axes within the design's bounds (decision 8)."""
    if tuple(candidate.candidate_id for candidate in grid.candidates) != plan.candidate_ids:
        raise RetuneStudyError(f"the grid's candidates are not the roster of {plan.study_id}")
    if grid.status_quo.candidate_id != plan.status_quo_id:
        raise RetuneStudyError(f"the grid's status quo is not the status quo of {plan.study_id}")
    bounds = RetuneGridPolicy(
        max_params=plan.design.max_grid_params, max_candidates=plan.design.max_candidates
    )
    try:
        rebuilt = retune_grid(grid.axes, bounds)
    except RetuneGridError as error:
        raise RetuneStudyError(
            f"the grid's axes form no grid within the design of {plan.study_id}: {error}"
        ) from error
    if rebuilt != grid:
        raise RetuneStudyError(f"the grid is not the grid its axes form for {plan.study_id}")


def _check_stress(plan: RetuneStudyPlan, policy: RetuneGatePolicy) -> None:
    multiple = policy.stress_multiple
    if multiple is not None and multiple != plan.design.stress_multiple:
        raise RetuneStudyError(
            f"the policy's stress multiple {multiple} is not the design's "
            f"{plan.design.stress_multiple}"
        )


def _check_pbo_count(plan: RetuneStudyPlan, study: StudyNumbers) -> None:
    if study.candidate_count > plan.trial_count:
        raise RetuneStudyError(
            f"a PBO over {study.candidate_count} candidates exceeds the {plan.trial_count} "
            f"trials of {plan.study_id}"
        )


def _objective(row: Evaluation) -> Decimal | None:
    """The J of an evaluation; a failure has none."""
    return row.j if type(row) is CandidateEvaluation else None


def _numbers(
    row: Evaluation,
    *,
    is_status_quo: bool,
    changes: tuple[ParamChange, ...],
    score: Fraction | None,
) -> CandidateNumbers:
    """The gate input of one candidate; a failure reaches the gate with every number ``None``."""
    if type(row) is CandidateEvaluation:
        return CandidateNumbers(
            candidate_id=row.candidate_id,
            is_status_quo=is_status_quo,
            changes=changes,
            plateau_score=score,
            paired_lcb=row.paired_lcb,
            cost_multiple=row.cost_multiple,
            lab=row.lab,
        )
    return CandidateNumbers(
        candidate_id=row.candidate_id,
        is_status_quo=is_status_quo,
        changes=changes,
        plateau_score=score,
        paired_lcb=None,
        cost_multiple=None,
        lab=None,
    )


def reduce_study(
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    evaluations: Iterable[Evaluation],
    study: StudyNumbers,
    policy: RetuneGatePolicy,
) -> RetuneStudyResult:
    """The bound result of one re-tune study: its gate inputs, the gate's answer and its failures.

    ``evaluations`` holds one ``CandidateEvaluation`` or ``EvaluationFailure`` per planned
    candidate, in any order.

    Raises:
        TypeError: an argument or an evaluation that is not exactly its class.
        RetuneStudyError: the grid is not the plan's (its ids or status quo differ, or it is not
            the grid ``retune_grid`` forms from its own axes within the design's bounds, a
            ``RetuneGridError`` of that rebuild included, chained), the policy's stress multiple
            is not the design's, or the PBO was estimated over more candidates than the study has
            trials; or the result has no canonical form (a ``CanonicalJsonError``, also a
            ``ValueError``).
        RetuneRosterError: the evaluated ids are not exactly the planned ids, each once
            (``require_full_roster``, unchanged).
        RetuneGridError: the grid does not hold exactly one status quo.
    """
    rows = _checked_rows(plan, grid, evaluations, study, policy)
    _check_grid(plan, grid)
    _check_stress(plan, policy)
    _check_pbo_count(plan, study)
    require_full_roster(plan, [row.candidate_id for row in rows])
    by_id = {row.candidate_id: row for row in rows}
    ordered = tuple(by_id[candidate_id] for candidate_id in plan.candidate_ids)
    objectives = tuple(_objective(row) for row in ordered)
    scores = plateau_scores(grid, dict(zip(plan.candidate_ids, objectives, strict=True)))
    changes = candidate_changes(grid)
    candidates = tuple(
        _numbers(
            row,
            is_status_quo=row.candidate_id == plan.status_quo_id,
            changes=changes[row.candidate_id],
            score=scores[row.candidate_id],
        )
        for row in ordered
    )
    answer = evaluate_study(candidates, study, policy)
    return RetuneStudyResult(
        study_id=plan.study_id,
        lineage_id=plan.lineage_id,
        candidates=candidates,
        objectives=objectives,
        failures=tuple(row for row in ordered if type(row) is EvaluationFailure),
        study=study,
        policy=policy,
        outcomes=answer.outcomes,
        proposals=answer.proposals,
    )
