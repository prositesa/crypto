"""Bounded decoding of one registered LE12 Lab study result (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12, with the closing Phase 12
BT-P12/BT8-c and BT-DESIGN/C8 amendments. The original L0 lab computes gate statistics and
selection once. Core computes ledger-wide DSR_global once from its complete trial count;
that is a distinct computation. Ingest never repeats the gate, plateau calculation or ranking.
Filled in: Phase 15 (LE12), the study result ingest slice.

The file's policy must equal the core's ``policy`` argument. The decoder retains strict JSON,
exact record fields, canonical finite decimals, registered study/lineage/grid/roster association,
failed-trial accounting, real design bounds and typed outcome/proposal fields. It reads the
reported verdicts and proposal order directly, with no readmission or re-sorting.

Persisted plateau scores are quantized at 1E-12. They decode as Fraction values of those written
decimals; their original unquantized precision is absent from this format. Proposal ranks and
order remain the reported ones, even when written scores tie.

A file longer than STUDY_RESULT_BYTES_MAX is refused before it is parsed. Canonical-byte
comparison and result_id preserve the existing corruption/reference check:
it names the bytes and proves no origin. Genuine P12 RunSeal/job registration and executed
runtime provenance remain integration work; no signature, origin proof or executed job is
invented here.

What its output is: DATA only. A RetuneStudyResult carries NO authority and activates nothing.
It supplies ordered proposals to LE10's existing forward validation pipeline.

6. The gate policy is the core's: the returned result holds the caller's policy after equality
with the written policy. The Lab never chooses ``stress_multiple``, ``min_pbo_candidates``,
``pbo_max`` or ``paired_lcb_above``.

No I/O, no clock read, no float, no randomness.
"""

from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.lab_retune_gate import (
    CandidateNumbers,
    GateReason,
    LabJudgement,
    LabVerdict,
    ParamChange,
    RetuneGatePolicy,
    RetuneProposal,
    StudyNumbers,
    TrialOutcome,
    TrialVerdict,
)
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneGrid
from trader_domain.lab_retune_plan import RetuneStudyPlan, require_full_roster
from trader_domain.lab_retune_study import (
    CandidateEvaluation,
    Evaluation,
    EvaluationFailure,
    RetuneStudyResult,
    _check_grid,
    _check_pbo_count,
    _check_stress,
)

STUDY_RESULT_BYTES_MAX: Final = 1_048_576
"""Engineering bound, no document id: the most bytes of one study result file (1 MiB). A result
at the design cap of 81 candidates, with four parameters of 32-character names and 40-digit
values, is under a quarter of it (the ingest test measures that result)."""

RESULT_KEYS: Final = frozenset(
    {
        "candidates",
        "failures",
        "lineage_id",
        "objectives",
        "outcomes",
        "policy",
        "proposals",
        "study",
        "study_id",
    }
)
"""The keys of a result: the field names of ``RetuneStudyResult``."""

CANDIDATE_KEYS: Final = frozenset(
    {
        "candidate_id",
        "changes",
        "cost_multiple",
        "is_status_quo",
        "lab",
        "paired_lcb",
        "plateau_score",
    }
)
"""The keys of a candidate row: the field names of ``CandidateNumbers``."""

LAB_KEYS: Final = frozenset({"reasons", "verdict"})
"""The keys of a LAB judgement: the field names of ``LabJudgement``."""

FAILURE_KEYS: Final = frozenset({"candidate_id", "code"})
"""The keys of a failure: the field names of ``EvaluationFailure``."""

STUDY_KEYS: Final = frozenset({"candidate_count", "cost_multiple", "no_edge", "pbo"})
"""The keys of the study numbers: the field names of ``StudyNumbers``."""

POLICY_KEYS: Final = frozenset(
    {"min_pbo_candidates", "paired_lcb_above", "pbo_max", "stress_multiple"}
)
"""The keys of the policy: the field names of ``RetuneGatePolicy``."""

CHANGE_KEYS: Final = frozenset({"name", "before", "after"})
OUTCOME_KEYS: Final = frozenset(
    {"candidate_id", "is_status_quo", "verdict", "reasons", "lab_reasons"}
)
PROPOSAL_KEYS: Final = frozenset({"rank", "candidate_id", "plateau_score", "changes"})

_SHOWN_KEYS: Final = 3
_SHOWN_TEXT: Final = 40


class RetuneIngestError(ValueError):
    """A study result file that this module refuses (see the module docstring)."""


@dataclass(frozen=True, slots=True)
class _Shape:
    """The records of a result whose keys step 4 checked, each read once."""

    result: dict[str, object]
    rows: tuple[tuple[dict[str, object], dict[str, object] | None], ...]
    objectives: tuple[object, ...]
    failures: tuple[dict[str, object], ...]
    study: dict[str, object]
    policy: dict[str, object]


def study_result_bytes(result: RetuneStudyResult) -> bytes:
    """The file bytes of ``result``: ``canonical_bytes(result.to_payload())``.

    Raises:
        TypeError: ``result`` is not exactly a ``RetuneStudyResult``.
    """
    if type(result) is not RetuneStudyResult:
        raise TypeError("result must be a RetuneStudyResult")
    return canonical_bytes(result.to_payload())


def _check_arguments(
    plan: object, grid: object, data: object, result_id: object, policy: object
) -> None:
    if type(plan) is not RetuneStudyPlan:
        raise TypeError("plan must be a RetuneStudyPlan")
    if type(grid) is not RetuneGrid:
        raise TypeError("grid must be a RetuneGrid")
    if type(data) is not bytes:
        raise TypeError(f"data must be bytes, not {type(data).__name__}")
    if type(result_id) is not str:
        raise TypeError(f"result_id must be a str, not {type(result_id).__name__}")
    if type(policy) is not RetuneGatePolicy:
        raise TypeError(f"policy must be a RetuneGatePolicy, not {type(policy).__name__}")


def _parsed(data: bytes) -> object:
    """Steps 2 and 3: the length first, then strict JSON."""
    if len(data) > STUDY_RESULT_BYTES_MAX:
        raise RetuneIngestError(
            f"a study result file has at most {STUDY_RESULT_BYTES_MAX} bytes, not {len(data)}"
        )
    try:
        return loads_strict(data)
    except CanonicalJsonError as error:
        raise RetuneIngestError(f"the study result file is not strict JSON: {error}") from error


def _object(where: str, value: object, keys: frozenset[str]) -> dict[str, object]:
    """``value`` when it is a JSON object with exactly ``keys``."""
    if type(value) is not dict:
        raise RetuneIngestError(f"{where} must be a JSON object")
    found = frozenset(value)
    if found != keys:
        missing = sorted(keys - found)
        unknown = [key[:_SHOWN_TEXT] for key in sorted(found - keys)[:_SHOWN_KEYS]]
        raise RetuneIngestError(
            f"{where} does not have exactly its keys: missing {missing}, unknown {unknown}"
        )
    return value


def _array(where: str, value: object) -> tuple[object, ...]:
    if type(value) is not list:
        raise RetuneIngestError(f"{where} must be a JSON array")
    return tuple(value)


def _shape(payload: object) -> _Shape:
    """Step 4: exactly the keys of every record the inputs are read from."""
    result = _object("the study result", payload, RESULT_KEYS)
    rows: list[tuple[dict[str, object], dict[str, object] | None]] = []
    for index, value in enumerate(_array("candidates", result["candidates"])):
        row = _object(f"candidates[{index}]", value, CANDIDATE_KEYS)
        lab = row["lab"]
        rows.append(
            (row, None if lab is None else _object(f"candidates[{index}].lab", lab, LAB_KEYS))
        )
    failures = tuple(
        _object(f"failures[{index}]", value, FAILURE_KEYS)
        for index, value in enumerate(_array("failures", result["failures"]))
    )
    return _Shape(
        result=result,
        rows=tuple(rows),
        objectives=_array("objectives", result["objectives"]),
        failures=failures,
        study=_object("study", result["study"], STUDY_KEYS),
        policy=_object("policy", result["policy"], POLICY_KEYS),
    )


def _text(where: str, value: object) -> str:
    if type(value) is not str:
        raise RetuneIngestError(f"{where} must be a JSON string")
    return value


def _check_ids(plan: RetuneStudyPlan, result: dict[str, object]) -> None:
    """Step 5: the study id and the lineage of the plan."""
    study_id = _text("study_id", result["study_id"])
    if study_id != plan.study_id:
        raise RetuneIngestError(
            f"the study result is of the study {study_id[:_SHOWN_TEXT]!r}, not of {plan.study_id}"
        )
    lineage_id = _text("lineage_id", result["lineage_id"])
    if lineage_id != plan.lineage_id:
        raise RetuneIngestError(
            f"the study result is of the lineage {lineage_id[:_SHOWN_TEXT]!r}, "
            f"not of {plan.lineage_id}"
        )


def _decimal(where: str, value: object) -> Decimal | None:
    """``None`` for a JSON null, else the Decimal of a JSON string holding its canonical text
    inside the canonical JSON bounds (decision 2)."""
    if value is None:
        return None
    if type(value) is not str:
        raise RetuneIngestError(f"{where} must be a decimal string or null")
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise RetuneIngestError(f"{where} is not a decimal: {value[:_SHOWN_TEXT]!r}") from error
    try:
        canonical = canonical_bytes(number) == canonical_bytes(value)
    except CanonicalJsonError as error:
        raise RetuneIngestError(f"{where} has no canonical form: {error}") from error
    if not canonical:
        raise RetuneIngestError(
            f"{where} is not the canonical text of its number: {value[:_SHOWN_TEXT]!r}"
        )
    return number


def _integer(where: str, value: object) -> int:
    if type(value) is not int:
        raise RetuneIngestError(f"{where} must be a JSON integer")
    return value


def _optional_integer(where: str, value: object) -> int | None:
    return None if value is None else _integer(where, value)


def _optional_flag(where: str, value: object) -> bool | None:
    if value is None:
        return None
    if type(value) is not bool:
        raise RetuneIngestError(f"{where} must be true, false or null")
    return value


def _lab(where: str, value: dict[str, object] | None) -> LabJudgement | None:
    if value is None:
        return None
    verdict = LabVerdict(_text(f"{where}.verdict", value["verdict"]))
    reasons = tuple(
        _text(f"{where}.reasons[{index}]", reason)
        for index, reason in enumerate(_array(f"{where}.reasons", value["reasons"]))
    )
    return LabJudgement(verdict=verdict, reasons=reasons)


def _row_evaluations(shape: _Shape) -> tuple[CandidateEvaluation, ...]:
    """The producer inputs of every candidate row, with its J from the aligned objectives."""
    if len(shape.objectives) != len(shape.rows):
        raise RetuneIngestError("the objectives are not aligned with the candidates")
    return tuple(
        CandidateEvaluation(
            candidate_id=_text(f"candidates[{index}].candidate_id", row["candidate_id"]),
            j=_decimal(f"objectives[{index}]", objective),
            paired_lcb=_decimal(f"candidates[{index}].paired_lcb", row["paired_lcb"]),
            cost_multiple=_decimal(f"candidates[{index}].cost_multiple", row["cost_multiple"]),
            lab=_lab(f"candidates[{index}].lab", lab),
        )
        for index, ((row, lab), objective) in enumerate(
            zip(shape.rows, shape.objectives, strict=True)
        )
    )


def _evaluations(shape: _Shape) -> list[Evaluation]:
    """Every failure, then the evaluation of every row whose candidate did not fail (decisions 3
    and 5)."""
    rows = _row_evaluations(shape)
    failures = tuple(
        EvaluationFailure(
            candidate_id=_text(f"failures[{index}].candidate_id", failure["candidate_id"]),
            code=_text(f"failures[{index}].code", failure["code"]),
        )
        for index, failure in enumerate(shape.failures)
    )
    failed = {failure.candidate_id for failure in failures}
    evaluations: list[Evaluation] = list(failures)
    for row in rows:
        if row.candidate_id not in failed:
            evaluations.append(row)
        elif any(
            value is not None for value in (row.j, row.paired_lcb, row.cost_multiple, row.lab)
        ):
            raise RetuneIngestError(
                f"the failed candidate {row.candidate_id[:_SHOWN_TEXT]!r} carries a number"
            )
    return evaluations


def _study(raw: dict[str, object]) -> StudyNumbers:
    return StudyNumbers(
        pbo=_decimal("study.pbo", raw["pbo"]),
        candidate_count=_integer("study.candidate_count", raw["candidate_count"]),
        no_edge=_optional_flag("study.no_edge", raw["no_edge"]),
        cost_multiple=_decimal("study.cost_multiple", raw["cost_multiple"]),
    )


def _policy(raw: dict[str, object]) -> RetuneGatePolicy:
    return RetuneGatePolicy(
        stress_multiple=_decimal("policy.stress_multiple", raw["stress_multiple"]),
        min_pbo_candidates=_optional_integer(
            "policy.min_pbo_candidates", raw["min_pbo_candidates"]
        ),
        pbo_max=_decimal("policy.pbo_max", raw["pbo_max"]),
        paired_lcb_above=_decimal("policy.paired_lcb_above", raw["paired_lcb_above"]),
    )


def _producer_inputs(
    shape: _Shape,
) -> tuple[list[Evaluation], StudyNumbers, RetuneGatePolicy]:
    """Step 6: only the producer inputs, each through its record's constructor; the policy is
    the one written in the file, which step 7 compares with the core's."""
    try:
        evaluations = _evaluations(shape)
        study = _study(shape.study)
        policy = _policy(shape.policy)
    except RetuneIngestError:
        raise
    except (ValueError, TypeError) as error:
        raise RetuneIngestError(f"a producer input is refused by its record: {error}") from error
    return evaluations, study, policy


def _check_policy(written: RetuneGatePolicy, policy: RetuneGatePolicy) -> None:
    """Step 7: the policy written in the file is the core's (decision 6)."""
    if written != policy:
        differing = [
            field.name
            for field in fields(RetuneGatePolicy)
            if getattr(written, field.name) != getattr(policy, field.name)
        ]
        raise RetuneIngestError(
            f"the policy of the study result file is not the core's: it differs in {differing}"
        )


def _flag(where: str, value: object) -> bool:
    flag = _optional_flag(where, value)
    if flag is None:
        raise RetuneIngestError(f"{where} must be true or false")
    return flag


def _required_decimal(where: str, value: object) -> Decimal:
    number = _decimal(where, value)
    if number is None:
        raise RetuneIngestError(f"{where} must be a decimal string")
    return number


def _score(where: str, value: object) -> Fraction | None:
    """Read the written score; the canonical serializer preserves its record quantum."""
    number = _decimal(where, value)
    return None if number is None else Fraction(number)


def _changes(where: str, value: object) -> tuple[ParamChange, ...]:
    items = _array(where, value)
    if len(items) > RETUNE_GRID_POLICY.max_params:
        raise RetuneIngestError(f"{where} exceeds the parameter bound")
    result = []
    for index, item in enumerate(items):
        at = f"{where}[{index}]"
        raw = _object(at, item, CHANGE_KEYS)
        result.append(
            ParamChange(
                name=_text(f"{at}.name", raw["name"]),
                before=_required_decimal(f"{at}.before", raw["before"]),
                after=_required_decimal(f"{at}.after", raw["after"]),
            )
        )
    if len({change.name for change in result}) != len(result):
        raise RetuneIngestError(f"{where} changes a parameter more than once")
    return tuple(result)


def _outcomes(value: object) -> tuple[TrialOutcome, ...]:
    result = []
    for index, item in enumerate(_array("outcomes", value)):
        at = f"outcomes[{index}]"
        raw = _object(at, item, OUTCOME_KEYS)
        reasons = tuple(
            GateReason(_text(f"{at}.reasons[{i}]", reason))
            for i, reason in enumerate(_array(f"{at}.reasons", raw["reasons"]))
        )
        verdict = TrialVerdict(_text(f"{at}.verdict", raw["verdict"]))
        if len(set(reasons)) != len(reasons):
            raise RetuneIngestError(f"{at}.reasons must be unique")
        if (verdict is TrialVerdict.ADMITTED) == bool(reasons):
            raise RetuneIngestError(f"{at}.verdict and reasons have inconsistent shapes")
        result.append(
            TrialOutcome(
                candidate_id=_text(f"{at}.candidate_id", raw["candidate_id"]),
                is_status_quo=_flag(f"{at}.is_status_quo", raw["is_status_quo"]),
                verdict=verdict,
                reasons=reasons,
                lab_reasons=tuple(
                    _text(f"{at}.lab_reasons[{i}]", reason)
                    for i, reason in enumerate(_array(f"{at}.lab_reasons", raw["lab_reasons"]))
                ),
            )
        )
    return tuple(result)


def _proposals(value: object) -> tuple[RetuneProposal, ...]:
    result = []
    for index, item in enumerate(_array("proposals", value)):
        at = f"proposals[{index}]"
        raw = _object(at, item, PROPOSAL_KEYS)
        rank = _integer(f"{at}.rank", raw["rank"])
        if rank != index + 1:
            raise RetuneIngestError("proposal ranks must be contiguous in reported order")
        score = _score(f"{at}.plateau_score", raw["plateau_score"])
        if score is None:
            raise RetuneIngestError(f"{at}.plateau_score must not be null")
        changes = _changes(f"{at}.changes", raw["changes"])
        if not changes:
            raise RetuneIngestError(f"{at}.changes must not be empty")
        result.append(
            RetuneProposal(
                rank=rank,
                candidate_id=_text(f"{at}.candidate_id", raw["candidate_id"]),
                plateau_score=score,
                changes=changes,
            )
        )
    return tuple(result)


def _decoded_result(
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    shape: _Shape,
    evaluations: list[Evaluation],
    study: StudyNumbers,
    policy: RetuneGatePolicy,
) -> RetuneStudyResult:
    """Decode reported fields and associate their registered inputs without replaying the gate."""
    _check_grid(plan, grid)
    _check_stress(plan, policy)
    _check_pbo_count(plan, study)
    require_full_roster(plan, [evaluation.candidate_id for evaluation in evaluations])
    by_id = {evaluation.candidate_id: evaluation for evaluation in evaluations}
    candidates = []
    objectives = []
    for index, (raw, _) in enumerate(shape.rows):
        at = f"candidates[{index}]"
        candidate_id = _text(f"{at}.candidate_id", raw["candidate_id"])
        evaluation = by_id.get(candidate_id)
        if evaluation is None:
            raise RetuneIngestError("candidate rows must name registered trials")
        failed = type(evaluation) is EvaluationFailure
        score = _score(f"{at}.plateau_score", raw["plateau_score"])
        if failed and score is not None:
            raise RetuneIngestError(
                f"the failed candidate {candidate_id[:_SHOWN_TEXT]!r} carries a number"
            )
        candidates.append(
            CandidateNumbers(
                candidate_id=candidate_id,
                is_status_quo=_flag(f"{at}.is_status_quo", raw["is_status_quo"]),
                changes=_changes(f"{at}.changes", raw["changes"]),
                plateau_score=score,
                paired_lcb=evaluation.paired_lcb
                if type(evaluation) is CandidateEvaluation
                else None,
                cost_multiple=evaluation.cost_multiple
                if type(evaluation) is CandidateEvaluation
                else None,
                lab=evaluation.lab if type(evaluation) is CandidateEvaluation else None,
            )
        )
        objectives.append(evaluation.j if type(evaluation) is CandidateEvaluation else None)
    candidate_ids = tuple(row.candidate_id for row in candidates)
    require_full_roster(plan, candidate_ids)
    if candidate_ids != plan.candidate_ids:
        raise RetuneIngestError("candidate rows must follow the registered roster order")
    outcomes = _outcomes(shape.result["outcomes"])
    require_full_roster(plan, [outcome.candidate_id for outcome in outcomes])
    if tuple(outcome.candidate_id for outcome in outcomes) != plan.candidate_ids:
        raise RetuneIngestError("outcomes must follow the registered roster order")
    status_rows: tuple[CandidateNumbers | TrialOutcome, ...] = (*candidates, *outcomes)
    for row in status_rows:
        if row.is_status_quo != (row.candidate_id == plan.status_quo_id):
            raise RetuneIngestError("the status quo flag does not match the registered study")
    proposals = _proposals(shape.result["proposals"])
    proposed_ids = tuple(proposal.candidate_id for proposal in proposals)
    admitted = {
        outcome.candidate_id
        for outcome in outcomes
        if outcome.verdict is TrialVerdict.ADMITTED and not outcome.is_status_quo
    }
    if len(set(proposed_ids)) != len(proposed_ids) or set(proposed_ids) != admitted:
        raise RetuneIngestError("proposals must name each reported admitted variant once")
    rows_by_id = {row.candidate_id: row for row in candidates}
    for proposal in proposals:
        row = rows_by_id[proposal.candidate_id]
        if proposal.plateau_score != row.plateau_score or proposal.changes != row.changes:
            raise RetuneIngestError(
                "a proposal must carry its candidate's reported score and changes"
            )
    return RetuneStudyResult(
        study_id=plan.study_id,
        lineage_id=plan.lineage_id,
        candidates=tuple(candidates),
        objectives=tuple(objectives),
        failures=tuple(
            evaluation for evaluation in evaluations if type(evaluation) is EvaluationFailure
        ),
        study=study,
        policy=policy,
        outcomes=outcomes,
        proposals=proposals,
    )


def ingest_study_result(
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    data: bytes,
    *,
    result_id: str,
    policy: RetuneGatePolicy,
) -> RetuneStudyResult:
    """Decode bounded canonical DATA for the registered plan under the Core policy.

    The result reference detects changed bytes; it grants no origin or execution authority.
    Plateau scores retain their written quantum and proposals retain their reported order.
    """
    _check_arguments(plan, grid, data, result_id, policy)
    shape = _shape(_parsed(data))
    _check_ids(plan, shape.result)
    evaluations, study, written_policy = _producer_inputs(shape)
    _check_policy(written_policy, policy)
    try:
        decoded = _decoded_result(plan, grid, shape, evaluations, study, policy)
    except RetuneIngestError:
        raise
    except (ValueError, TypeError) as error:
        raise RetuneIngestError(f"the registered study refuses the inputs: {error}") from error
    if study_result_bytes(decoded) != data:
        raise RetuneIngestError(
            "the study result file is not the canonical bytes of its decoded record"
        )
    if decoded.result_id != result_id:
        raise RetuneIngestError(
            f"the study result is {decoded.result_id}, not {result_id[:_SHOWN_TEXT]!r}"
        )
    return decoded
