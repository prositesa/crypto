"""The LE12 ingest of one Lab study result file, authenticated by running its producer again (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge" (PLAN.md:1380-1410):
    "Every evaluated candidate is a trial in the ledger, failures included", "Output: ORDERED
    proposals (priority = plateau score) for LE10" and "A Lab result never activates anything by
    itself"; PLAN.md:366 (the ``trader_lab`` process writes hashed result files only); the Phase
    12 plan (.cache/p12-design/PLAN.md:182-189, C8: core recomputes the gate statistics on
    ingest, and :378, BundleIngest: seal check, recompute, trial count = registered grid);
    .cache/ROADMAP.md:450 (LE-12).
Filled in: Phase 15 (LE12), the study result ingest slice.

"Are these bytes, written by another process, the result of this pre-registered study, and if
they are, which result?" The Lab writes a study result as a file; the core never takes the word
of that file for anything the gate decides. This module:

* ``study_result_bytes`` gives the file bytes of a result: ``canonical_bytes`` of its payload
  (``RetuneStudyResult.to_payload``).
* ``ingest_study_result`` reads such bytes for the plan and the grid the core registered, in this
  order:

  1. the exact argument types (``RetuneStudyPlan``, ``RetuneGrid``, ``bytes``, ``str``);
  2. at most ``STUDY_RESULT_BYTES_MAX`` bytes, judged before anything is parsed;
  3. strict JSON (``loads_strict``: no byte order mark, no number with a fraction or an
     exponent, no key twice in one object);
  4. exactly the keys of every record the inputs are read from: the result (``RESULT_KEYS``),
     each candidate row (``CANDIDATE_KEYS``), a LAB judgement (``LAB_KEYS``), each failure
     (``FAILURE_KEYS``), the study (``STUDY_KEYS``) and the policy (``POLICY_KEYS``);
  5. the study id and the lineage of the plan;
  6. ONLY the producer inputs, each through its record's constructor: per candidate row its cost
     multiple, paired LCB and LAB judgement, with its J from the aligned objectives (a
     ``CandidateEvaluation``); the failures (``EvaluationFailure``); the study numbers
     (``StudyNumbers``) and the policy (``RetuneGatePolicy``);
  7. the original producer again: ``reduce_study(plan, grid, evaluations, study, policy)``;
  8. acceptance only when the canonical bytes of that rebuilt result are the given bytes, byte
     for byte, and its ``result_id`` is the given id.

The derived fields of the file (each row's changes, ``is_status_quo`` and plateau score, the
outcomes and the proposals) are never read as authority: the byte equality of step 8
authenticates them against the producer's own answer. This follows AGENTS.md lesson 31: the
original selector runs again; its answer is never copied from the file.

A refusal of an argument's type is a ``TypeError``. Every other refusal is one
``RetuneIngestError`` (a ``ValueError``), chained to the error of the supplier that refused
when one did: ``CanonicalJsonError``, ``RetuneStudyError``, ``RetuneRosterError``,
``RetuneGridError``, or a record's ``ValueError`` or ``TypeError``. A grid that is not the
plan's is refused by the study reduction of step 7 and reported the same way.

What its output is: DATA only. The ``RetuneStudyResult`` it returns carries NO authority: it is
not a permission, a promotion, an activation or a configuration change, and an accepted file is
none of these either. Its proposals are only the ordered input of the forward ladder (LE10 stage
S0), which tests each of them itself.

Decisions the plans leave open, taken here (each only tightens or is neutral):

1. A file longer than ``STUDY_RESULT_BYTES_MAX`` is refused before it is parsed, so a hostile
   file costs one length read and never reaches the parser.
2. A decimal is a JSON string holding the canonical text of a Decimal inside the canonical JSON
   bounds, checked when it is read and before the producer runs: an exponent of a billion would
   otherwise reach the exact plateau arithmetic as a Fraction with a billion-digit numerator.
   A decimal is never a JSON number, and a JSON ``true`` or ``false`` is never an integer.
3. The row and the objective of a failed candidate carry no number, checked when they are read:
   a failure stands for its candidate, so a number beside it would be a second answer.
4. The key sets are written here, and a test pins each one to the fields of its record, so a
   field added to a record is a visible change of the file format.
5. The failures are evaluations of their own; a row of a failed candidate gives no evaluation.
   So a failure of an id that is not planned, or given twice, reaches ``require_full_roster``
   and is refused there.

No I/O, no clock read, no float, no randomness.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.lab_retune_gate import LabJudgement, LabVerdict, RetuneGatePolicy, StudyNumbers
from trader_domain.lab_retune_grid import RetuneGrid
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_study import (
    CandidateEvaluation,
    Evaluation,
    EvaluationFailure,
    RetuneStudyResult,
    reduce_study,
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


def _check_arguments(plan: object, grid: object, data: object, result_id: object) -> None:
    if type(plan) is not RetuneStudyPlan:
        raise TypeError("plan must be a RetuneStudyPlan")
    if type(grid) is not RetuneGrid:
        raise TypeError("grid must be a RetuneGrid")
    if type(data) is not bytes:
        raise TypeError(f"data must be bytes, not {type(data).__name__}")
    if type(result_id) is not str:
        raise TypeError(f"result_id must be a str, not {type(result_id).__name__}")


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
    """Step 6: only the producer inputs, each through its record's constructor."""
    try:
        evaluations = _evaluations(shape)
        study = _study(shape.study)
        policy = _policy(shape.policy)
    except RetuneIngestError:
        raise
    except (ValueError, TypeError) as error:
        raise RetuneIngestError(f"a producer input is refused by its record: {error}") from error
    return evaluations, study, policy


def ingest_study_result(
    plan: RetuneStudyPlan, grid: RetuneGrid, data: bytes, *, result_id: str
) -> RetuneStudyResult:
    """The result of ``plan`` that ``data`` holds, when the producer gives exactly these bytes.

    The steps and their order are those of the module docstring. The result is DATA only: it
    carries no authority and activates nothing.

    Raises:
        TypeError: ``plan``, ``grid``, ``data`` or ``result_id`` is not exactly a
            ``RetuneStudyPlan``, a ``RetuneGrid``, ``bytes`` or a ``str``.
        RetuneIngestError: every other refusal (the module docstring), chained to the error of
            the supplier that refused when one did.
    """
    _check_arguments(plan, grid, data, result_id)
    shape = _shape(_parsed(data))
    _check_ids(plan, shape.result)
    evaluations, study, policy = _producer_inputs(shape)
    try:
        rebuilt = reduce_study(plan, grid, evaluations, study, policy)
    except (ValueError, TypeError) as error:
        raise RetuneIngestError(f"the study reduction refuses the inputs: {error}") from error
    if study_result_bytes(rebuilt) != data:
        raise RetuneIngestError(
            "the study result file is not the canonical bytes of the result its inputs reproduce"
        )
    if rebuilt.result_id != result_id:
        raise RetuneIngestError(
            f"the study result is {rebuilt.result_id}, not {result_id[:_SHOWN_TEXT]!r}"
        )
    return rebuilt
